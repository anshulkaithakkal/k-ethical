"""Read text from a file, keeping track of where each piece came from.

Anything that cannot be read is reported in `problems`. A lawyer who searches and finds nothing
must be able to tell "it is not there" from "we could not read it".
"""

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree

import docx
import pypdf

# pypdf remarks on small damage that it repairs itself. `problems` says what could not be read.
logging.getLogger("pypdf").setLevel(logging.CRITICAL)

SUPPORTED = frozenset({".pdf", ".docx", ".txt", ".md"})
MIN_PAGE_CHARS = 20
FEW_CHARS = 200  # a page with a picture and less text than this may be a scan with a stamp on it
PASSAGE_CHARS = 900
OVERLAP_CHARS = 150

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_PICTURES = (
    "{http://schemas.openxmlformats.org/drawingml/2006/main}blip",
    "{urn:schemas-microsoft-com:vml}imagedata",
)
# Older Punjabi and Hindi fonts store other letters than the ones they show.
_OLD_FONTS = re.compile(
    r"asees|anmol|satluj|gurbani|drchatrik|joy(?!ce)|kruti|devlys|chanakya|shusha", re.I
)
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
    if not len(reader.pages):
        result.problems.append("has no pages")
    old_font_pages = []
    for number, page in enumerate(reader.pages, start=1):
        try:
            text = _clean(page.extract_text() or "")
        except Exception as error:
            result.problems.append(f"page {number} could not be read ({type(error).__name__})")
            continue
        characters = len(re.sub(r"\s", "", text))
        pictures, fonts = _resources(page)
        if characters < MIN_PAGE_CHARS:
            result.problems.append(f"page {number} has no readable text (scanned or blank)")
        elif characters < FEW_CHARS and pictures:
            result.problems.append(f"page {number} has a picture and little text (perhaps scanned)")
        if any(_OLD_FONTS.search(font) for font in fonts):
            old_font_pages.append(str(number))
        if text:
            result.sections.append(Section(f"page {number}", text))
    if old_font_pages:
        result.problems.append(f"{_OLD_FONT_PROBLEM} (page {', '.join(old_font_pages)})")
    return result


_OLD_FONT_PROBLEM = "uses an old Punjabi or Hindi font, so search cannot find those words"


def _resources(node, depth: int = 0) -> tuple[bool, set[str]]:
    """(whether there are pictures, the font names) of a PDF page, without decoding anything."""
    pictures, fonts = False, set()
    try:
        resources = node.get("/Resources", {}).get_object()
        for font in resources.get("/Font", {}).get_object().values():
            fonts.add(str(font.get_object().get("/BaseFont", "")))
        for item in resources.get("/XObject", {}).get_object().values():
            item = item.get_object()
            if item.get("/Subtype") == "/Image":
                pictures = True
            elif item.get("/Subtype") == "/Form" and depth < 5:
                inner_pictures, inner_fonts = _resources(item, depth + 1)
                pictures, fonts = pictures or inner_pictures, fonts | inner_fonts
    except Exception:  # damaged page: the text check above still applies
        pass
    return pictures, fonts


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
    result.sections += _other_parts(document)
    body = list(document.element.body.iter())
    if pictures := sum(node.tag in _PICTURES for node in body):
        result.problems.append(f"has pictures ({pictures}), and any text in them was not read")
    fonts = {v for node in body if node.tag == _W + "rFonts" for v in node.attrib.values()}
    if any(_OLD_FONTS.search(font) for font in fonts):
        result.problems.append(_OLD_FONT_PROBLEM)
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
            # Duplicates, a paragraph visited on its own, or text that was moved to another place.
            if child.tag in (_FALLBACK, _W + "p", _W + "moveFrom"):
                continue
            if child.tag == _W + "t":
                parts.append(child.text or "")
            elif child.tag == _W + "noBreakHyphen":  # "10-15" must not become "1015"
                parts.append("-")
            elif child.tag in (_W + "tab", _W + "br", _W + "cr"):
                parts.append(" ")
            else:
                walk(child)

    walk(paragraph)
    return "".join(parts)


def _other_parts(document) -> list[Section]:
    """Footnotes, endnotes, comments, headers and footers, which Word keeps outside the main text."""
    found: dict[str, list[str]] = {}
    for part in document.part.package.iter_parts():
        name = re.fullmatch(
            r"/word/(footnotes|endnotes|comments|header|footer)\d*\.xml", str(part.partname)
        )
        if not name:
            continue
        texts = found.setdefault(name.group(1), [])
        for paragraph in ElementTree.fromstring(part.blob).iter(_W + "p"):
            text = _clean(_xml_text(paragraph))
            if text and text not in texts:  # the same header is often stored several times
                texts.append(text)
    return [Section(where, "\n".join(texts)) for where, texts in sorted(found.items()) if texts]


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
    text = re.sub(r"[^\S\n]+", " ", text)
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
