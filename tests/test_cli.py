import sys

import pytest

from k_ethical import chat, cli, install


@pytest.fixture
def started(monkeypatch):
    """Records what would run as a program of its own."""
    runs = []
    monkeypatch.setattr(cli.subprocess, "run", lambda command, **how: runs.append((command, how)))
    monkeypatch.setattr(install, "missing_runtime", lambda: None)
    monkeypatch.setattr(install, "missing", lambda with_ai: {"the data": 0.6, "the model": 2.5})
    return runs


def answer(monkeypatch, *lines):
    typed = iter(lines)
    monkeypatch.setattr("builtins.input", lambda prompt: next(typed))


def test_the_first_start_offers_the_download(started, monkeypatch, capsys):
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")  # as main() does for everything but setup
    answer(monkeypatch, "perhaps", "y")
    cli._offer_download(with_ai=True)
    assert "the data and the model. That is one download of 3.1 GB" in capsys.readouterr().out
    [(command, how)] = started
    assert command == [sys.executable, "-m", "k_ethical.cli", "setup"]
    assert "HF_HUB_OFFLINE" not in how["env"]


def test_without_ai_the_download_leaves_out_the_ai(started, monkeypatch):
    answer(monkeypatch, "y")
    cli._offer_download(with_ai=False)
    assert started[0][0][-1] == "--no-ai"


def test_no_download_without_a_yes(started, monkeypatch):
    answer(monkeypatch, "n")
    cli._offer_download(with_ai=True)
    assert started == []


def test_nothing_is_asked_when_nothing_is_missing(started, monkeypatch, capsys):
    monkeypatch.setattr(install, "missing", lambda with_ai: {})
    cli._offer_download(with_ai=True)
    assert capsys.readouterr().out == ""


def test_ctrl_c_ends_without_a_page_of_errors(monkeypatch, capsys):
    def stopped(_):
        raise KeyboardInterrupt

    monkeypatch.setattr(sys, "argv", ["k-ethical"])
    monkeypatch.setattr(cli, "_chat", stopped)
    assert cli.main() == 1
    assert capsys.readouterr().err == "\nStopped.\n"


def test_yes_needs_a_clear_answer():
    typed = iter(["", "maybe", "YES"])
    assert chat.yes("Read them?", lambda _: next(typed)) is True
