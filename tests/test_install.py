import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import zipfile
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from k_ethical import cli, install, llm, search, settings

RUNTIME = "Microsoft's C++ runtime is missing"


def quiet(line):
    pass


@pytest.fixture
def downloads(monkeypatch, tmp_path):
    """No download is real: each one gives a small zip. Returns the files that were asked for."""
    asked, small = [], tmp_path / "small.zip"
    with zipfile.ZipFile(small, "w") as files:
        for name in ("llama-server", "llama-server.exe", "ggml.dll"):
            files.writestr(name, name)
    checksum = hashlib.sha256(small.read_bytes()).hexdigest()

    def download(url, target, say=None, sha256=None):
        asked.append((url, sha256))
        target.write_bytes(small.read_bytes())

    monkeypatch.setattr(install, "download", download)
    monkeypatch.setattr(install, "LLAMA_WINDOWS", replace(install.LLAMA_WINDOWS, sha256=checksum))
    monkeypatch.setattr(install.shutil, "which", lambda name: None)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python" / "python.exe"))
    return asked


@pytest.fixture
def no_runtime(monkeypatch, tmp_path):
    """A Windows PC without Microsoft's C++ runtime. Returns its system folder."""
    folder = tmp_path / "System32"
    folder.mkdir()
    monkeypatch.setattr(install, "WINDOWS", True)
    monkeypatch.setattr(install, "SYSTEM_FOLDER", folder)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python" / "python.exe"))
    return folder


def test_the_ai_program_lands_where_the_app_looks_first(downloads):
    install.install_llama(quiet)
    assert Path(llm.find_server(settings.home())).is_relative_to(settings.home())
    assert downloads == [(install.LLAMA_WINDOWS.url, install.LLAMA_WINDOWS.sha256)]
    install.install_llama(quiet)
    assert len(downloads) == 1  # a second setup has nothing to do


def test_an_interrupted_unpacking_is_finished_by_the_next_setup(downloads, monkeypatch):
    def stops_halfway(archive, folder):
        archive.extract("llama-server", folder)
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(zipfile.ZipFile, "extractall", stops_halfway)
        with pytest.raises(KeyboardInterrupt):
            install.install_llama(quiet)
    install.install_llama(quiet)
    folder = Path(llm.find_server(settings.home())).parent
    assert {file.name for file in folder.iterdir()} == {
        "llama-server",
        "llama-server.exe",
        "ggml.dll",
    }
    assert len(downloads) == 1  # the finished download was used again
    assert not list(settings.home().glob("*.zip"))


def test_a_damaged_archive_is_downloaded_again(downloads):
    (settings.home() / install.LLAMA_WINDOWS.name).write_bytes(b"half a zip")
    install.install_llama(quiet)
    assert llm.find_server(settings.home())
    assert len(downloads) == 1


def test_setup_brings_back_a_program_that_was_deleted(downloads):
    install.install_llama(quiet)
    for file in (settings.home() / "llama.cpp").rglob("llama-server*"):
        file.unlink()
    install.install_llama(quiet)
    assert llm.find_server(settings.home())


def test_a_program_that_the_user_installed_is_left_alone(downloads, monkeypatch):
    monkeypatch.setattr(install.shutil, "which", lambda name: "C:/own/llama-server.exe")
    said = []
    install.install_llama(said.append)
    assert downloads == []
    assert "C:/own/llama-server.exe" in said[0]


def test_a_half_unpacked_program_is_finished_even_if_there_is_another(downloads, monkeypatch):
    folder = install._llama_folder()
    folder.mkdir(parents=True)
    (folder / "llama-server.exe").touch()
    (settings.home() / install.LLAMA_WINDOWS.name).touch()
    monkeypatch.setattr(install.shutil, "which", lambda name: "C:/own/llama-server.exe")
    install.install_llama(quiet)
    assert (folder / "ggml.dll").exists()


def test_the_ai_program_gets_the_runtime_of_the_windows_download(downloads, monkeypatch, tmp_path):
    install.install_llama(quiet)
    folder = install._llama_folder()
    assert not (folder / "msvcp140.dll").exists()  # an ordinary Python does not bring it
    shutil.rmtree(folder)
    for name in (
        "python.exe",
        "msvcp140.dll",
        "msvcp140_1.dll",
        "vcruntime140_1.dll",
        "python3.dll",
    ):
        (tmp_path / name).write_text(name)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python.exe"))
    install.install_llama(quiet)
    copied = {file.name for file in folder.iterdir()} & {file.name for file in tmp_path.iterdir()}
    assert copied == {"msvcp140.dll", "msvcp140_1.dll", "vcruntime140_1.dll"}


@pytest.mark.parametrize("windows", [True, False])
def test_only_windows_gets_the_program_from_setup(downloads, monkeypatch, windows):
    monkeypatch.setattr(install, "WINDOWS", windows)
    monkeypatch.setattr(install, "missing_runtime", lambda: None)
    monkeypatch.setattr(install, "build_cases", quiet)
    monkeypatch.setattr(install, "load_embedder", lambda download=False: None)
    install.setup(quiet)
    asked = [url for url, _ in downloads]
    assert asked == [install.LLAMA_WINDOWS.url] * windows + [install.LANGUAGE_MODEL.url]


def test_setup_stops_before_the_downloads_without_the_runtime(downloads, no_runtime):
    with pytest.raises(OSError, match=re.escape(RUNTIME)):
        install.setup(quiet)
    assert downloads == []


def test_setup_stops_before_the_downloads_without_room_on_the_disk(downloads, monkeypatch):
    monkeypatch.setattr(install, "missing_runtime", lambda: None)
    monkeypatch.setattr(shutil, "disk_usage", lambda _: SimpleNamespace(free=2e9))
    with pytest.raises(OSError, match=r"needs 4\.\d GB of free disk space, and there is 2\.0 GB"):
        install.setup(quiet)
    assert downloads == []


def test_what_is_already_downloaded_needs_no_room_on_the_disk(tmp_path):
    before = sum(install.missing().values())
    with install._unfinished(settings.models_dir() / install.LANGUAGE_MODEL.name).open(
        "wb"
    ) as part:
        part.truncate(1_000_000)
    assert before - sum(install.missing().values()) == pytest.approx(0.001)


def test_only_what_is_missing_is_announced(downloads, monkeypatch):
    monkeypatch.setattr(install, "WINDOWS", True)
    assert len(install.missing()) == 4
    assert len(install.missing(with_ai=False)) == 2
    monkeypatch.setattr(install, "load_embedder", lambda: "a model")
    settings.cases_db().touch()
    (settings.models_dir() / install.LANGUAGE_MODEL.name).touch()
    assert list(install.missing()) == ["the program that runs it"]
    install.install_llama(quiet)
    assert install.missing() == {}


def test_the_app_names_the_missing_runtime_and_not_the_model(no_runtime, monkeypatch, capsys):
    monkeypatch.setattr(search, "load_embedder", lambda: None)
    assert cli._search_model() is None
    printed = capsys.readouterr().out
    assert RUNTIME in printed
    assert "model is missing" not in printed


def test_an_old_runtime_is_not_enough(no_runtime):
    for name in ("msvcp140.dll", "msvcp140_1.dll", "vcruntime140.dll"):
        (no_runtime / name).touch()
    assert RUNTIME in install.missing_runtime()
    (no_runtime / "vcruntime140_1.dll").touch()
    assert install.missing_runtime() is None


def test_the_runtime_of_the_windows_download_is_enough(no_runtime, monkeypatch, tmp_path):
    for name in ("msvcp140.dll", "msvcp140_1.dll", "vcruntime140.dll", "vcruntime140_1.dll"):
        (tmp_path / name).touch()
    assert install.missing_runtime()
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python.exe"))
    assert install.missing_runtime() is None


def test_ai_answers_are_off_without_the_runtime(downloads, no_runtime, monkeypatch, capsys):
    install.install_llama(quiet)
    monkeypatch.setattr(cli.signal, "signal", lambda *_: None)
    monkeypatch.setattr(search, "load_embedder", lambda: None)
    assert cli._start(argparse.Namespace(no_ai=False)) == (None, None)
    assert f"AI answers are off: {RUNTIME}" in capsys.readouterr().out


def test_onnx_runtime_is_told_not_to_report_before_a_model_is_loaded(monkeypatch):
    done = []
    runtime = SimpleNamespace(disable_telemetry_events=lambda: done.append("reports off"))
    models = SimpleNamespace(TextEmbedding=lambda *_, **__: done.append("model loaded"))
    monkeypatch.setitem(sys.modules, "onnxruntime", runtime)
    monkeypatch.setitem(sys.modules, "fastembed", models)
    search._model.__wrapped__(download=False)
    assert done == ["reports off", "model loaded"]


@pytest.mark.skipif(os.name != "nt", reason="only Windows has this runtime")
def test_the_runtime_is_found_where_it_is_installed():
    assert install.missing_runtime() is None


def test_onnx_runtime_is_told_not_to_report_before_it_is_loaded():
    code = "import os, sys, k_ethical.search; print(os.environ['ORT_DISABLE_TELEMETRY'], 'onnxruntime' in sys.modules)"
    asks_for_reports = {**os.environ, "ORT_DISABLE_TELEMETRY": "0"}
    done = subprocess.run(
        [sys.executable, "-c", code], env=asks_for_reports, capture_output=True, text=True
    )
    assert done.stdout.split() == ["1", "False"], done.stderr


def test_the_ai_program_is_started_for_this_computer_only_and_with_little_memory(monkeypatch):
    command = []

    class Process:
        def __init__(self, arguments, **_):
            command.extend(arguments)

        def poll(self):
            return None

        def terminate(self):
            pass

    monkeypatch.setattr(llm.subprocess, "Popen", Process)
    monkeypatch.setattr(llm.LocalModel, "ready", lambda self: True)
    llm.start("llama-server", Path("model.gguf"))
    assert command[command.index("--host") + 1] == "127.0.0.1"
    assert command[command.index("--cache-ram") + 1] == "512"
    assert "--no-repack" in command
