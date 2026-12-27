"""Read text from a file, keeping track of where each piece came from.

Anything that cannot be read is reported in `problems`. A lawyer who searches and finds nothing
must be able to tell "it is not there" from "we could not read it".
"""

import re
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree

import docx
import pypdf

SUPPORTED = frozenset({".pdf", ".docx", ".txt", ".md"})
MIN_PAGE_CHARS = 20
PASSAGE_CHARS = 900
OVERLAP_CHARS = 150

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"


@dataclass(frozen=True)
class Section:
    """A stretch of text and where a person can find it, e.g. "page 3"."""

    locator: str
    text: str


@dataclass
class Extraction:
    sections: list[Section] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def extract(path: Path) -> Extraction:
    """Read a file. Never raises for a bad file: the reason goes into `problems`."""
    kind = path.suffix.lower()
    if kind not in SUPPORTED:
        return Extraction(problems=[f"{kind or 'this file type'} files are not read"])
    try:
        if kind == ".pdf":
            return _pdf(path)
        if kind == ".docx":
            return _docx(path)
        return _text(path)
    except Exception as error:  # damaged files raise many different types
        return Extraction(problems=[f"could not be opened ({type(error).__name__})"])


def _pdf(path: Path) -> Extraction:
    reader = pypdf.PdfReader(path)
    if reader.is_encrypted and not reader.decrypt(""):
        return Extraction(problems=["is password protected"])
    result = Extraction()
    for number, page in enumerate(reader.pages, start=1):
        try:
            text = _clean(page.extract_text() or "")
        except Exception as error:
            result.problems.append(f"page {number} could not be read ({type(error).__name__})")
            continue
        if len(re.sub(r"\s", "", text)) < MIN_PAGE_CHARS:
            result.problems.append(f"page {number} has no readable text (scanned or blank)")
        if text:
            result.sections.append(Section(f"page {number}", text))
    return result


def _docx(path: Path) -> Extraction:
    document = docx.Document(str(path))
    paragraphs = [_clean(_xml_text(p)) for p in document.element.body.iter(_W + "p")]
    paragraphs = [p for p in paragraphs if p]
    result = Extraction()
    # Word files have no fixed pages, so point to paragraph numbers instead.
    start, group, size = 1, [], 0
    for number, paragraph in enumerate(paragraphs, start=1):
        if group and size + len(paragraph) > PASSAGE_CHARS:
            result.sections.append(_paragraphs(start, group))
            start, group, size = number, [], 0
        group.append(paragraph)
        size += len(paragraph)
    if group:
        result.sections.append(_paragraphs(start, group))
    else:
        result.problems.append("has no readable text")
    if any("footnotes" in str(part.partname) for part in document.part.package.iter_parts()):
        notes = _footnotes(document)
        if notes:
            result.sections.append(Section("footnotes", "\n".join(notes)))
    return result


def _paragraphs(start: int, group: list[str]) -> Section:
    end = start + len(group) - 1
    where = f"paragraph {start}" if start == end else f"paragraphs {start}-{end}"
    return Section(where, "\n".join(group))


def _xml_text(paragraph) -> str:
    """Text of one paragraph, including tracked insertions, which python-docx leaves out."""
    parts: list[str] = []

    def walk(node) -> None:
        for child in node:
            if child.tag in (_FALLBACK, _W + "p"):  # duplicates, or a paragraph visited on its own
                continue
            if child.tag == _W + "t":
                parts.append(child.text or "")
            elif child.tag in (_W + "tab", _W + "br"):
                parts.append(" ")
            else:
                walk(child)

    walk(paragraph)
    return "".join(parts)


def _footnotes(document) -> list[str]:
    for part in document.part.package.iter_parts():
        if str(part.partname).endswith("/footnotes.xml"):
            root = ElementTree.fromstring(part.blob)
            return [t for p in root.iter(_W + "p") if (t := _clean(_xml_text(p)))]
    return []


def _text(path: Path) -> Extraction:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    text = _clean(text)
    if not text:
        return Extraction(problems=["has no readable text"])
    return Extraction(sections=[Section("text", text)])


def _clean(text: str) -> str:
    text = text.replace("\x00", "").replace("\xa0", " ").replace("\r\n", "\n")
    # PDF extraction can produce half characters that SQLite refuses to store.
    text = text.encode("utf-8", errors="ignore").decode("utf-8")
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def split(section: Section) -> list[Section]:
    """Cut a section into passages that overlap, preferring to cut at the end of a sentence."""
    text, passages, start = section.text, [], 0
    while start < len(text):
        end = min(start + PASSAGE_CHARS, len(text))
        if end < len(text):
            window = text[start + PASSAGE_CHARS // 2 : end]
            breaks = [m.end() for m in re.finditer(r"[.;:?!]\s|\n", window)]
            end = start + PASSAGE_CHARS // 2 + breaks[-1] if breaks else end
        passages.append(Section(section.locator, text[start:end].strip()))
        if end == len(text):
            break
        start = max(end - OVERLAP_CHARS, start + 1)
        # Begin at a word, not in the middle of one.
        while start < end and not text[start - 1].isspace():
            start += 1
    return [p for p in passages if p.text]
