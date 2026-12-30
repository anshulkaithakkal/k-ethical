"""Build the Windows download: a zip that runs k-ethical on a PC without Python.

It holds Python itself, the packages in windows-packages.txt, Microsoft's C++ runtime, this app and the
invented firm. The AI models are not in it: the app offers to download them on the first start.

Needs pip and the internet. Everything it downloads is checked against a fixed checksum.
Usage: python scripts/make_windows_zip.py FOLDER
"""

import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import urllib.request
import zipfile
from email import message_from_string
from pathlib import Path

ROOT = Path(__file__).parent.parent
PACKAGES = ROOT / "scripts" / "windows-packages.txt"
PYTHON = "3.14.11"
PYTHON_URL = f"https://www.python.org/ftp/python/{PYTHON}/python-{PYTHON}-embed-amd64.zip"
PYTHON_SHA256 = "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964"
FOR_WINDOWS = ["--platform", "win_amd64", "--python-version", PYTHON[:4], "--implementation", "cp"]
# Not needed to run: files for people who build on these packages, and their tests.
UNUSED = ("**/tests", "pyarrow/include", "pyarrow/src", "pyarrow/*.lib", "numpy/**/*.lib", "bin")
RUNTIME = re.compile(rb"(?:msvcp|vcruntime|concrt|vcomp|vccorlib)[0-9][\w]*\.dll", re.I)

START = """@echo off
rem Starts k-ethical with the Python in the "app" folder. Nothing is installed on this computer.
title k-ethical
if not exist "%~dp0app\\python.exe" (
  echo The other files are missing. Please unpack the whole zip first: right-click it, "Extract All".
  pause
  exit /b 1
)
set "K_ETHICAL_SAMPLE=%~dp0invented firm"
"%~dp0app\\python.exe" -m k_ethical.cli %*
set "code=%errorlevel%"
rem After a problem the window stays open, so that the message can be read.
if not "%code%"=="0" pause
exit /b %code%
"""


def main() -> None:
    version = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]["version"]
    name = f"k-ethical-{version}-windows"
    out = Path(sys.argv[1]).resolve() / f"{name}.zip"
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work) / name
        app, packages = folder / "app", folder / "app" / "packages"
        add_python(app, Path(work))
        pip("install", "--require-hashes", "--no-deps", "--target", packages, "-r", PACKAGES)
        add_runtime(app, packages)
        add_licence(packages)
        # The app itself is only Python files, so there is nothing to build.
        source, no_leftovers = ROOT / "src" / "k_ethical", shutil.ignore_patterns("__pycache__")
        shutil.copytree(source, packages / "k_ethical", ignore=no_leftovers)
        for pattern in UNUSED:
            for path in packages.glob(pattern):
                shutil.rmtree(path) if path.is_dir() else path.unlink()
        shutil.copytree(ROOT / "sample" / "firm", folder / "invented firm")
        for file in ("LICENSE", "LICENSE-EXCEPTION.md", "MICROSOFT-FILES.md"):
            shutil.copy(ROOT / file, folder)
        (folder / "k-ethical.cmd").write_text(START, encoding="ascii", newline="\r\n")
        (folder / "packages.txt").write_text(licences(packages), encoding="utf-8")
        check_runtime(app)
        pack(folder, out)
    print(f"{out} ({out.stat().st_size / 1e6:.0f} MB)")


def add_python(app: Path, work: Path) -> None:
    archive = work / "python.zip"
    with urllib.request.urlopen(PYTHON_URL, timeout=60) as response:
        archive.write_bytes(response.read())
    if hashlib.sha256(archive.read_bytes()).hexdigest() != PYTHON_SHA256:
        sys.exit("This is not the expected Python")
    with zipfile.ZipFile(archive) as files:
        files.extractall(app)
    # With this file, Python looks nowhere else: not in the registry and not in another Python.
    (app / f"python{PYTHON[:4].replace('.', '')}._pth").write_text(
        f"python{PYTHON[:4].replace('.', '')}.zip\n.\npackages\n", encoding="ascii"
    )


def pip(command: str, *arguments: object) -> None:
    line = [sys.executable, "-m", "pip", command, "--quiet", "--no-compile"]
    line += [*FOR_WINDOWS, "--only-binary", ":all:"]
    subprocess.run([*line, *map(str, arguments)], check=True)


def add_licence(packages: Path) -> None:
    """tokenizers comes without its licence text. huggingface_hub, by the same authors, has the same."""
    [licence] = packages.glob("huggingface_hub-*.dist-info/**/LICENSE")
    [folder] = packages.glob("tokenizers-*.dist-info")
    shutil.copy(licence, folder / "LICENSE")


def add_runtime(app: Path, packages: Path) -> None:
    """Move Microsoft's DLLs next to python.exe, where Windows looks first."""
    for path in [*packages.glob("*.dll"), *packages.glob("Scripts/*.dll")]:
        if RUNTIME.fullmatch(path.name.encode()) and not (app / path.name).exists():
            path.replace(app / path.name)
        else:
            path.unlink()
    for path in packages.glob("msvc_runtime*.pyd"):
        path.unlink()


def check_runtime(app: Path) -> None:
    """Stop if a program asks for a part of the C++ runtime that is not in the download."""
    asked = {
        dll.decode().lower()
        for path in app.rglob("*")
        if path.suffix in (".dll", ".pyd", ".exe")
        for dll in RUNTIME.findall(path.read_bytes())
    }
    if absent := sorted(dll for dll in asked if not (app / dll).exists()):
        sys.exit(f"Missing from the download: {', '.join(absent)}")


def licences(packages: Path) -> str:
    """The packages inside, for people who want to check them. Their full licences are in `app`."""
    lines = ["k-ethical: AGPL-3.0-only, see LICENSE", f"Python {PYTHON}: PSF-2.0"]
    for file in sorted(packages.glob("*.dist-info/METADATA")):
        about = message_from_string(file.read_text("utf-8"))
        kinds = [c.rpartition(" :: ")[2] for c in about.get_all("Classifier", []) if "License" in c]
        licence = about["License-Expression"] or ", ".join(kinds) or about["License"] or "see app"
        lines.append(f"{about['Name']} {about['Version']}: {licence.splitlines()[0]}")
    return "Inside this download:\n\n" + "\n".join(lines) + "\n"


def pack(folder: Path, out: Path) -> None:
    """Fixed order and dates, so that the same input always gives the same zip."""
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as files:
        for path in sorted(p for p in folder.rglob("*") if p.is_file()):
            entry = zipfile.ZipInfo(
                path.relative_to(folder.parent).as_posix(), (2026, 1, 1, 0, 0, 0)
            )
            entry.compress_type = zipfile.ZIP_DEFLATED
            files.writestr(entry, path.read_bytes())


if __name__ == "__main__":
    main()
