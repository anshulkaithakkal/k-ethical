import socket

import pytest

LOCAL = {"127.0.0.1", "::1", "localhost", "testserver"}


@pytest.fixture(autouse=True)
def office_only(monkeypatch, tmp_path):
    """No test may reach another machine, and none may touch the user's real index."""
    connect, lookup = socket.socket.connect, socket.getaddrinfo

    def guarded_connect(self, address):
        if isinstance(address, tuple) and address[0] not in LOCAL:
            raise AssertionError(f"tried to connect to {address}")
        return connect(self, address)

    def guarded_lookup(host, *args, **kwargs):
        if host not in LOCAL and host is not None:
            raise AssertionError(f"tried to look up {host}")
        return lookup(host, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket, "getaddrinfo", guarded_lookup)
    monkeypatch.setenv("K_ETHICAL_HOME", str(tmp_path / "home"))


@pytest.fixture
def firm(tmp_path):
    """A small firm folder with two matters and one loose file."""
    root = tmp_path / "firm"
    for name, text in {
        "Alpha/lease.txt": "The monthly rent is Rs. 85,000. The zebra clause covers sub-letting.",
        "Alpha/old/notes.txt": "Client met the landlord in March.",
        "Beta/cheque.txt": "The cheque was returned for insufficient funds. Monthly instalments.",
        "loose.txt": "A file outside any matter.",
    }.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return root
