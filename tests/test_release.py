"""The version stands in several places, and a release takes its text from the changelog."""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import release_notes

ROOT = release_notes.ROOT
VERSION = release_notes.version()
README = (ROOT / "README.md").read_text("utf-8")


def test_the_newest_entry_in_the_changelog_is_this_version():
    newest = re.search(r"^## (\d\S+)", (ROOT / "CHANGELOG.md").read_text("utf-8"), re.M)
    assert newest[1] == VERSION


def test_the_release_gets_the_text_of_this_version_only():
    notes = release_notes.notes()
    assert "### Known limits" in notes
    assert "\n## " not in notes


def test_the_readme_names_this_version_everywhere():
    assert f"early version ({VERSION.rpartition('.')[0]})" in README
    assert f"/releases/tag/v{VERSION})" in README
    assert re.findall(r"k-ethical-(\S+)-windows\.zip", README) == [VERSION]
