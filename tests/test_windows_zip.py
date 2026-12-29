"""The script that builds the Windows download. CI builds and starts the real one."""

import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import make_windows_zip as maker


def test_a_missing_part_of_the_runtime_stops_the_build(tmp_path):
    (tmp_path / "packages").mkdir()
    (tmp_path / "packages" / "search.pyd").write_bytes(b"\0KERNEL32.dll\0MSVCP140_1.dll\0")
    with pytest.raises(SystemExit, match=r"msvcp140_1\.dll"):
        maker.check_runtime(tmp_path)
    (tmp_path / "msvcp140_1.dll").touch()
    maker.check_runtime(tmp_path)


def test_microsofts_files_move_next_to_python_and_no_copy_stays(tmp_path):
    packages = tmp_path / "packages"
    for name in (
        "msvcp140.dll",
        "vcruntime140.dll",
        "Scripts/msvcp140.dll",
        "numpy.libs/other.dll",
    ):
        (packages / name).parent.mkdir(parents=True, exist_ok=True)
        (packages / name).write_text(name)
    (tmp_path / "vcruntime140.dll").write_text("from Python")
    maker.add_runtime(tmp_path, packages)
    assert (tmp_path / "msvcp140.dll").exists()
    assert (tmp_path / "vcruntime140.dll").read_text() == "from Python"
    assert [path.name for path in packages.rglob("*.dll")] == ["other.dll"]


@pytest.mark.skipif(sys.platform != "win32", reason="a Windows batch file")
def test_started_from_inside_the_zip_it_says_what_to_do(tmp_path):
    (tmp_path / "k-ethical.cmd").write_text(maker.START, encoding="ascii", newline="\r\n")
    done = subprocess.run(
        ["cmd.exe", "/d", "/c", str(tmp_path / "k-ethical.cmd")],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
    )
    assert "unpack the whole zip first" in done.stdout
    assert done.returncode == 1


def test_the_same_files_always_give_the_same_zip(tmp_path):
    folder = tmp_path / "k-ethical"
    folder.mkdir()
    for name in ("b.txt", "a.txt"):
        (folder / name).write_text(name)
    maker.pack(folder, tmp_path / "1.zip")
    (folder / "a.txt").touch()
    maker.pack(folder, tmp_path / "2.zip")
    assert (tmp_path / "1.zip").read_bytes() == (tmp_path / "2.zip").read_bytes()
    assert zipfile.ZipFile(tmp_path / "1.zip").namelist() == ["k-ethical/a.txt", "k-ethical/b.txt"]
