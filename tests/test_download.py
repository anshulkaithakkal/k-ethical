"""Downloads, from a web server on this computer that behaves as badly as a real connection can."""

import hashlib
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError

import pytest

from k_ethical import install

CONTENT = bytes(range(256)) * 20
RIGHT = hashlib.sha256(CONTENT).hexdigest()
CUT = "the connection breaks"


@pytest.fixture
def server(monkeypatch):
    """`trouble` maps the start of a block to what goes wrong there, one entry for each attempt."""
    state = {"asked": [], "trouble": {}}

    class OneFile(BaseHTTPRequestHandler):
        def do_GET(self):
            start, end = map(int, re.findall(r"\d+", self.headers["Range"]))
            state["asked"].append(start)
            threading.Event().wait(0.02 if start % 1000 else 0)  # later blocks can arrive first
            problems = state["trouble"].get(start)
            problem = problems.pop(0) if problems else None
            if isinstance(problem, int):
                return self.send_error(problem)
            data = CONTENT[start : end + 1]
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(CONTENT)}")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data[:7] if problem == CUT else data)

        def log_message(self, *_):
            pass

    monkeypatch.setattr(install, "BLOCK", 500)
    monkeypatch.setattr(install.time, "sleep", lambda _: None)
    with ThreadingHTTPServer(("127.0.0.1", 0), OneFile) as web:
        threading.Thread(target=web.serve_forever, daemon=True).start()
        state["url"] = f"http://127.0.0.1:{web.server_port}/file"
        yield state
        web.shutdown()


def test_the_blocks_end_up_in_order(server, tmp_path):
    said = []
    install.download(server["url"], tmp_path / "file", said.append, RIGHT)
    assert (tmp_path / "file").read_bytes() == CONTENT
    assert [path.name for path in tmp_path.iterdir()] == ["file"]
    assert [line.split("%")[0].strip() for line in said][-1] == "100"
    assert all("MB" in line for line in said)  # a small file is never "0.0 GB"


def test_a_bad_connection_is_tried_again(server, tmp_path):
    server["trouble"] = {0: [503], 500: [CUT, CUT], 2500: [429, CUT, 500]}
    install.download(server["url"], tmp_path / "file", sha256=RIGHT)
    assert (tmp_path / "file").read_bytes() == CONTENT


def test_after_an_interruption_it_continues_where_it_stopped(server, tmp_path):
    server["trouble"] = {2000: [CUT] * install.ATTEMPTS}
    with pytest.raises(OSError, match=r"127\.0\.0\.1 could not be reached"):
        install.download(server["url"], tmp_path / "file", sha256=RIGHT)
    assert (tmp_path / "file.part").read_bytes() == CONTENT[:2000]
    server["asked"].clear()
    install.download(server["url"], tmp_path / "file", sha256=RIGHT)
    assert (tmp_path / "file").read_bytes() == CONTENT
    assert min(server["asked"]) == 1999


def test_a_complete_file_that_was_never_checked_is_checked_now(server, tmp_path):
    (tmp_path / "file.part").write_bytes(CONTENT)  # the window was closed during the check
    install.download(server["url"], tmp_path / "file", sha256=RIGHT)
    assert (tmp_path / "file").read_bytes() == CONTENT


def test_without_a_checksum_it_starts_from_the_beginning(server, tmp_path):
    (tmp_path / "file.part").write_bytes(b"something old")
    install.download(server["url"], tmp_path / "file")
    assert (tmp_path / "file").read_bytes() == CONTENT


def test_a_wrong_file_is_never_kept(server, tmp_path):
    with pytest.raises(OSError, match="not the expected file"):
        install.download(server["url"], tmp_path / "file", sha256="0" * 64)
    assert list(tmp_path.iterdir()) == []


def test_a_file_that_is_not_there_is_asked_for_once(server, tmp_path):
    server["trouble"] = {0: [404]}
    with pytest.raises(HTTPError):
        install.download(server["url"], tmp_path / "file")
    assert server["asked"] == [0]
