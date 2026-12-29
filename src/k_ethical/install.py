"""One-time setup: download the public judgments and the AI models.

This is the only module that uses the internet. It sends nothing about the firm.
"""

import hashlib
import json
import os
import shutil
import ssl
import tarfile
import tempfile
import urllib.request
import zipfile
from collections.abc import Callable, Iterator
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import date
from pathlib import Path, PurePosixPath
from urllib.error import HTTPError

import certifi
import pyarrow.parquet as pq

from k_ethical import settings
from k_ethical.cases import Cases, read_judgment
from k_ethical.search import load_embedder
from k_ethical.store import Store

BUCKET = "https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com"
FIRST_YEAR = 1950
FIRST_TEXT_YEAR = 2024
WINDOWS = os.name == "nt"
SYSTEM_FOLDER = Path(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32")
Say = Callable[[str], None]


@dataclass(frozen=True)
class PinnedFile:
    """One version with its checksum, so that every firm runs the file that was tested."""

    name: str
    url: str
    sha256: str


# Apache-2.0.
LANGUAGE_MODEL = PinnedFile(
    "Qwen3-4B-Q4_K_M.gguf",
    "https://huggingface.co/Qwen/Qwen3-4B-GGUF/resolve/"
    "bc640142c66e1fdd12af0bd68f40445458f3869b/Qwen3-4B-Q4_K_M.gguf",
    "7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5",
)

# llama.cpp, MIT. This build uses only the processor, so it runs on an office PC without a graphics card.
LLAMA_WINDOWS = PinnedFile(
    "llama-b13793-bin-win-cpu-x64.zip",
    "https://github.com/ggml-org/llama.cpp/releases/download/b13793/llama-b13793-bin-win-cpu-x64.zip",
    "e99a7a8c4a5e202fc4e6f50c5aee971fbec8d798e76e8627b721b955b195ed08",
)


def setup(say: Say = print, with_ai: bool = True) -> None:
    """Download whatever is missing. Safe to run again after an interruption."""
    if problem := missing_runtime():
        raise OSError(problem)
    if settings.cases_db().exists():
        say("Supreme Court data: already here")
    else:
        build_cases(say)
    say("Search model (about 70 MB)")
    load_embedder(download=True)
    if with_ai:
        if WINDOWS:
            install_llama(say)
        path = settings.models_dir() / LANGUAGE_MODEL.name
        if path.exists():
            say("Language model: already here")
        else:
            say("Language model (2.5 GB)")
            download(LANGUAGE_MODEL.url, path, say, LANGUAGE_MODEL.sha256)


def missing_runtime() -> str | None:
    """What to tell the user if Windows lacks Microsoft's C++ runtime. Both AI programs need it."""
    # Python brings some of these files for itself, but llama.cpp only finds those of the system.
    needed = ("msvcp140.dll", "msvcp140_1.dll", "vcruntime140.dll", "vcruntime140_1.dll")
    if not WINDOWS or all((SYSTEM_FOLDER / name).exists() for name in needed):
        return None
    return "Microsoft's C++ runtime is missing. Run: winget install Microsoft.VCRedist.2015+.x64"


def install_llama(say: Say) -> None:
    """Unpack the local AI program into the app's own folder, where `llm.find_server` looks first.

    One that the user installed is left alone, because it may be made for their graphics card.
    """
    folder = settings.home() / "llama.cpp" / LLAMA_WINDOWS.name.removesuffix(".zip")
    archive = settings.home() / LLAMA_WINDOWS.name
    if (folder / "llama-server.exe").exists() and not archive.exists():
        say("Local AI program: already here")
        return
    if not archive.exists() and (installed := shutil.which("llama-server")):
        say(f"Local AI program: using {installed}")
        return
    if archive.exists() and not _has_checksum(archive, LLAMA_WINDOWS.sha256):
        archive.unlink()  # damaged on this computer, so it is downloaded again
    if not archive.exists():
        say("Local AI program (27 MB)")
        download(LLAMA_WINDOWS.url, archive, sha256=LLAMA_WINDOWS.sha256)
    with zipfile.ZipFile(archive) as files:
        files.extractall(folder)
    archive.unlink()  # last, so that the next setup notices an interruption and unpacks again


def build_cases(say: Say) -> None:
    """Build the case index beside its final place, so that an interruption leaves no half index."""
    this_year = date.today().year
    unfinished = settings.home() / "cases.unfinished.db"
    for leftover in settings.home().glob("cases.unfinished.db*"):
        leftover.unlink()
    with tempfile.TemporaryDirectory(dir=settings.home()) as name, Store(unfinished) as store:
        folder, cases = Path(name), Cases(store)
        say("Supreme Court case list, 1950 to today (about 50 MB)")
        for year in range(FIRST_YEAR, this_year + 1):
            file = folder / "metadata.parquet"
            try:
                download(f"{BUCKET}/metadata/parquet/year={year}/metadata.parquet", file)
            except HTTPError as error:
                if year == this_year and error.code in (403, 404):
                    continue  # nothing published yet this year
                raise
            cases.add_metadata(pq.read_table(file).to_pylist())
            file.unlink()
        for year in range(FIRST_TEXT_YEAR, this_year + 1):
            say(f"Supreme Court judgments of {year}")
            for archive in _archives(year, folder, say):
                failed = add_archive(cases, archive)
                archive.unlink()
                if failed:
                    say(f"  {failed} judgments could not be read")
        coverage = cases.coverage()
        store.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    unfinished.replace(settings.cases_db())
    say(f"  {coverage['cases']:,} cases, {coverage['texts']:,} with full text")


def _archives(year: int, folder: Path, say: Say) -> Iterator[Path]:

    index = folder / "index.json"
    try:
        download(f"{BUCKET}/data/tar/year={year}/english/english.index.json", index)
    except HTTPError as error:
        if year == date.today().year and error.code in (403, 404):
            return
        raise
    for number, part in enumerate(json.loads(index.read_text("utf-8"))["parts"]):
        archive = folder / f"{year}-{number}.tar"
        download(f"{BUCKET}/data/tar/year={year}/english/{part['name']}", archive, say)
        yield archive


def add_archive(cases: Cases, archive: Path) -> int:
    """Add the judgments in a tar file. Returns how many could not be read."""
    failed = 0
    with ProcessPoolExecutor(min(6, os.cpu_count() or 1)) as pool, cases.db:
        for path, pages, start in pool.map(_read, _pdfs(archive), chunksize=8):
            if pages is None or not cases.add_judgment(path, pages, start):
                failed += 1
    return failed


def _pdfs(archive: Path) -> Iterator[tuple[str, bytes]]:
    with tarfile.open(archive) as tar:
        for member in tar:
            name = PurePosixPath(member.name).name
            file = tar.extractfile(member) if name.endswith("_EN.pdf") else None
            if file:
                yield name.removesuffix("_EN.pdf"), file.read()


def _read(item: tuple[str, bytes]) -> tuple[str, list[str] | None, int | None]:
    path, raw = item
    try:
        return path, *read_judgment(raw)
    except Exception:  # a damaged PDF can raise many different types
        return path, None, None


def download(url: str, target: Path, say: Say | None = None, sha256: str | None = None) -> None:
    """Download a file. It gets its final name only when it is complete and has the right checksum."""
    part = target.with_name(target.name + ".part")
    done = part.stat().st_size if sha256 and part.exists() else 0
    request = urllib.request.Request(url, headers={"Range": f"bytes={done}-"} if done else {})
    context = ssl.create_default_context(cafile=certifi.where())
    with urllib.request.urlopen(request, context=context, timeout=60) as response:
        if done and response.status != 206:
            done = 0
        total, reported = done + int(response.headers.get("Content-Length") or 0), done
        with part.open("ab" if done else "wb") as file:
            while block := response.read(1 << 20):
                file.write(block)
                done += len(block)
                if say and done - reported >= 250_000_000:
                    say(f"  {done / 1e9:.1f} of {total / 1e9:.1f} GB")
                    reported = done
    if done < total:
        raise OSError(f"the download of {target.name} stopped early; run setup again")
    if sha256 and not _has_checksum(part, sha256):
        part.unlink()
        raise OSError(f"{target.name} is not the expected file; run setup again")
    part.replace(target)


def _has_checksum(file: Path, sha256: str) -> bool:
    with file.open("rb") as content:
        return hashlib.file_digest(content, "sha256").hexdigest() == sha256
