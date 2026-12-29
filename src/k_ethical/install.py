"""One-time setup: download the public judgments and the AI models.

This is the only module that uses the internet. It sends nothing about the firm.
"""

import hashlib
import http.client
import json
import os
import shutil
import ssl
import sys
import tarfile
import tempfile
import time
import urllib.request
import zipfile
from collections import deque
from collections.abc import Callable, Iterator
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from functools import cache
from itertools import islice
from pathlib import Path, PurePosixPath
from urllib.error import HTTPError
from urllib.parse import urlsplit

import certifi
import pyarrow.parquet as pq

from k_ethical import settings
from k_ethical.cases import Cases, read_judgment
from k_ethical.llm import find_server
from k_ethical.search import load_embedder
from k_ethical.store import Store

BUCKET = "https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com"
FIRST_YEAR = 1950
FIRST_TEXT_YEAR = 2024
WINDOWS = os.name == "nt"
SYSTEM_FOLDER = Path(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32")
CONNECTIONS = 8  # one connection to a server far away is slow, even where the internet is fast
BLOCK = 8 << 20  # bytes that one request asks for
ATTEMPTS = 4
SPARE = 1.0  # GB that must stay free on the disk, also for unpacking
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
    parts = missing(with_ai)
    needed, free = sum(parts.values()) + SPARE, shutil.disk_usage(settings.home()).free / 1e9
    if parts and free < needed:
        raise OSError(f"setup needs {needed:.1f} GB of free disk space, and there is {free:.1f} GB")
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


def missing(with_ai: bool = True) -> dict[str, float]:
    """What setup still has to download, and how large each part is in GB."""
    parts = {}
    if not settings.cases_db().exists():
        parts["the public Supreme Court data"] = 0.6
    if not load_embedder():
        parts["the search model"] = 0.1
    model = settings.models_dir() / LANGUAGE_MODEL.name
    if with_ai and not model.exists():
        begun = _unfinished(model)
        done = begun.stat().st_size / 1e9 if begun.exists() else 0
        parts["the language model"] = max(0, 2.5 - done)
    if with_ai and WINDOWS and not find_server(settings.home()):
        parts["the program that runs it"] = 0.03
    return parts


def missing_runtime() -> str | None:
    """What to tell the user if Windows lacks Microsoft's C++ runtime. Both AI programs need it."""
    # Python brings some of these files for itself, but llama.cpp only finds those of the system,
    # or those that install_llama copies from the Windows download.
    needed = ("msvcp140.dll", "msvcp140_1.dll", "vcruntime140.dll", "vcruntime140_1.dll")
    folders = (SYSTEM_FOLDER, Path(sys.executable).parent)
    if not WINDOWS or any(all((folder / name).exists() for name in needed) for folder in folders):
        return None
    return "Microsoft's C++ runtime is missing. Run: winget install Microsoft.VCRedist.2015+.x64"


def _llama_folder() -> Path:
    """Inside the app's own folder, where `llm.find_server` looks first."""
    return settings.home() / "llama.cpp" / LLAMA_WINDOWS.name.removesuffix(".zip")


def install_llama(say: Say) -> None:
    """Unpack the local AI program into the app's own folder.

    One that the user installed is left alone, because it may be made for their graphics card.
    """
    folder, archive = _llama_folder(), settings.home() / LLAMA_WINDOWS.name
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
    python = Path(sys.executable).parent
    if (python / "msvcp140.dll").exists():
        # The Windows download brings Microsoft's C++ runtime. A program looks for it in its own folder.
        for dll in (*python.glob("msvcp140*.dll"), *python.glob("vcruntime140*.dll")):
            shutil.copy(dll, folder)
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
        with ThreadPoolExecutor(CONNECTIONS) as pool:
            years = range(FIRST_YEAR, this_year + 1)
            for file in pool.map(lambda year: _case_list(year, folder), years):
                if file:
                    cases.add_metadata(pq.read_table(file).to_pylist())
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


def _case_list(year: int, folder: Path) -> Path | None:
    file = folder / f"{year}.parquet"
    try:
        download(f"{BUCKET}/metadata/parquet/year={year}/metadata.parquet", file)
    except HTTPError as error:
        if year == date.today().year and error.code in (403, 404):
            return None  # nothing published yet this year
        raise
    return file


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
    """Download a file. It gets its final name only when it is complete and has the right checksum.

    Several connections fetch one block each. The blocks are written in order, so an unfinished file
    is always a correct beginning, and a file with a checksum is continued from there.
    """
    part = _unfinished(target)
    before = part.stat().st_size if sha256 and part.exists() else 0
    before = max(0, before - 1)  # one byte again, because a server refuses to start after the last
    data, total = _block(url, before)
    began, done, told = time.monotonic(), before, 10 * before // total
    pool = ThreadPoolExecutor(CONNECTIONS)
    try:
        with part.open("r+b" if before else "wb") as file:
            file.seek(before)
            starts = iter(range(before + len(data), total, BLOCK))
            coming = deque(pool.submit(_block, url, start) for start in islice(starts, CONNECTIONS))
            while data:
                file.write(data)
                done += len(data)
                if say and total > BLOCK and 10 * done // total > told:
                    told = 10 * done // total
                    left = (total - done) * (time.monotonic() - began) / (done - before)
                    size = f"{total / 1e9:.1f} GB" if total >= 1e9 else f"{total / 1e6:.0f} MB"
                    say(f"  {told * 10}% of {size}{_time_left(left)}")
                data = coming.popleft().result()[0] if coming else b""
                if (start := next(starts, None)) is not None:
                    coming.append(pool.submit(_block, url, start))
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    if sha256 and not _has_checksum(part, sha256):
        part.unlink()
        raise OSError(f"{target.name} is not the expected file. Please start setup again")
    part.replace(target)


def _unfinished(target: Path) -> Path:
    return target.with_name(target.name + ".part")


def _has_checksum(file: Path, sha256: str) -> bool:
    with file.open("rb") as content:
        return hashlib.file_digest(content, "sha256").hexdigest() == sha256


def _block(url: str, start: int) -> tuple[bytes, int]:
    """Up to BLOCK bytes of a file from `start`, and the size of the whole file."""
    request = urllib.request.Request(url, headers={"Range": f"bytes={start}-{start + BLOCK - 1}"})
    for attempt in range(1, ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(request, context=_certificates(), timeout=60) as response:
                if response.status != 206:
                    raise OSError("the server sends only whole files")
                data = response.read()
                total = int(response.headers["Content-Range"].rpartition("/")[2])
            if len(data) == min(BLOCK, total - start):
                return data, total
        except HTTPError as error:
            if error.code < 500 and error.code != 429:
                raise  # the server understood and says no, so asking again does not help
        except (OSError, http.client.HTTPException):
            pass
        if attempt < ATTEMPTS:
            time.sleep(2**attempt)
    raise OSError(
        f"{urlsplit(url).hostname} could not be reached. Check the internet connection and start"
        " setup again. Finished parts are kept"
    )


@cache
def _certificates() -> ssl.SSLContext:
    return ssl.create_default_context(cafile=certifi.where())


def _time_left(seconds: float) -> str:
    if seconds < 1:
        return ""
    minutes = round(seconds / 60)
    return f", about {minutes} min left" if minutes else ", less than a minute left"
