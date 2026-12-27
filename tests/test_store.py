import os

import numpy as np
import pytest

from k_ethical.store import UNFILED, Store, cloud_service


@pytest.fixture
def store():
    with Store(":memory:") as store:
        yield store


def texts(store):
    return [r[0] for r in store.db.execute("SELECT text FROM passages ORDER BY text")]


def test_each_subfolder_is_a_matter(store, firm):
    report = store.index_folder(firm)
    assert report.added == 4
    assert [(name, count) for _, name, count in store.matters()] == [
        ("Alpha", 2), ("Beta", 1), (UNFILED, 1),
    ]  # fmt: skip


def test_only_changed_files_are_read_again(store, firm):
    store.index_folder(firm)
    (firm / "Beta/cheque.txt").write_text("The cheque was honoured.")
    (firm / "Alpha/lease.txt").unlink()
    report = store.index_folder(firm)
    assert (report.added, report.unchanged, report.removed) == (1, 2, 1)
    assert "The cheque was honoured." in texts(store)
    assert not any("zebra" in t or "insufficient" in t for t in texts(store))
    match = "SELECT COUNT(*) FROM passages_fts WHERE passages_fts MATCH ?"
    assert store.db.execute(match, ("zebra",)).fetchone() == (0,)


def test_another_folder_replaces_the_first(store, firm, tmp_path):
    store.index_folder(firm)
    other = tmp_path / "other"
    (other / "Gamma").mkdir(parents=True)
    (other / "Gamma/a.txt").write_text("Something else entirely.")
    store.index_folder(other)
    assert [name for _, name, _ in store.matters()] == ["Gamma"]
    assert texts(store) == ["Something else entirely."]


def test_gaps_are_listed(store, firm):
    (firm / "Alpha/photo.jpg").write_bytes(b"x")
    assert store.index_folder(firm).problems == [("Alpha/photo.jpg", ".jpg files are not read")]


def test_links_out_of_the_folder_and_hidden_files_are_listed_but_not_read(store, firm, tmp_path):
    (tmp_path / "secret.txt").write_text("outside the firm folder")
    try:
        (firm / "Alpha/link.txt").symlink_to(tmp_path / "secret.txt")
    except OSError:
        pytest.skip("this account cannot create links")
    (firm / "Alpha/~$lease.docx").write_text("lock file")
    (firm / ".hidden").write_text("hidden")
    gaps = dict(store.index_folder(firm).problems)
    assert set(gaps) == {"Alpha/link.txt", ".hidden"}
    assert not any("outside the firm" in t or "hidden" in t for t in texts(store))
    assert store.index_folder(firm).added == 0


@pytest.mark.skipif(
    not hasattr(os, "geteuid") or os.geteuid() == 0, reason="needs file permissions"
)
def test_a_folder_that_cannot_be_opened_is_listed(store, firm):
    (firm / "Alpha/old").chmod(0)
    try:
        assert "Alpha/old" in dict(store.index_folder(firm).problems)
    finally:
        (firm / "Alpha/old").chmod(0o700)


def test_the_number_of_a_removed_matter_is_never_used_again(store, firm):
    store.index_folder(firm)
    old = {name: i for i, name, _ in store.matters()}
    (firm / "Beta/cheque.txt").unlink()
    store.index_folder(firm)
    (firm / "Gamma").mkdir()
    (firm / "Gamma/a.txt").write_text("privileged")
    store.index_folder(firm)
    new = {name: i for i, name, _ in store.matters()}
    assert new["Alpha"] == old["Alpha"]
    assert new["Gamma"] not in old.values()


def test_passages_are_limited_to_the_matters_too(store, firm):
    store.index_folder(firm)
    matters = {name: i for i, name, _ in store.matters()}
    every = [r[0] for r in store.db.execute("SELECT id FROM passages")]
    assert {p.matter for p in store.passages(every, [matters["Beta"]])} == {"Beta"}


def test_the_firms_files_are_never_changed(store, firm):
    before = {f: (f.read_bytes(), f.stat().st_mtime_ns) for f in firm.rglob("*") if f.is_file()}
    store.index_folder(firm)
    assert before == {
        f: (f.read_bytes(), f.stat().st_mtime_ns) for f in firm.rglob("*") if f.is_file()
    }


def test_only_new_passages_are_embedded(store, firm):
    calls = []

    def embed(batch):
        calls.extend(batch)
        return np.ones((len(batch), 3))

    store.index_folder(firm, embed)
    assert len(calls) == 4
    (firm / "Alpha/new.txt").write_text("One more file here.")
    store.index_folder(firm, embed)
    assert calls[4:] == ["One more file here."]


def test_folders_that_a_cloud_service_copies(tmp_path):
    (tmp_path / "Documents/firm").mkdir(parents=True)
    assert cloud_service(tmp_path / "Documents/firm", tmp_path) is None
    assert cloud_service(tmp_path / "OneDrive - Law Firm/files", tmp_path) == "OneDrive"
    assert cloud_service(tmp_path / "Dropbox/files", tmp_path) == "Dropbox"
    (tmp_path / "Library/Mobile Documents/com~apple~CloudDocs/Documents").mkdir(parents=True)
    assert cloud_service(tmp_path / "Documents/firm", tmp_path) == "iCloud"
    assert cloud_service(tmp_path / "Work", tmp_path) is None
