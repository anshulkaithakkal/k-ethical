import docx
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from reportlab.pdfgen.canvas import Canvas

from k_ethical.extract import PASSAGE_CHARS, Section, extract, split


def make_pdf(path, pages):
    canvas = Canvas(str(path))
    for text in pages:
        if text:
            canvas.drawString(72, 700, text)
        canvas.showPage()
    canvas.save()


def test_pdf_keeps_page_numbers_and_reports_empty_pages(tmp_path):
    make_pdf(tmp_path / "a.pdf", ["The first page of the deed", None, "The third page of the deed"])
    result = extract(tmp_path / "a.pdf")
    assert [s.locator for s in result.sections] == ["page 1", "page 3"]
    assert "third page" in result.sections[1].text
    assert result.problems == ["page 2 has no readable text (scanned or blank)"]


def test_docx_reads_tables_and_tracked_insertions_but_not_deletions(tmp_path):
    document = docx.Document()
    paragraph = document.add_paragraph("Rent is ")
    ns = nsdecls("w")
    paragraph._p.append(parse_xml(f"<w:ins {ns}><w:r><w:t>eighty</w:t></w:r></w:ins>"))
    paragraph._p.append(parse_xml(f"<w:del {ns}><w:r><w:delText>ten</w:delText></w:r></w:del>"))
    document.add_table(1, 1).cell(0, 0).text = "in the table"
    document.save(str(tmp_path / "a.docx"))
    result = extract(tmp_path / "a.docx")
    text = "\n".join(s.text for s in result.sections)
    assert "Rent is eighty" in text
    assert "ten" not in text
    assert "in the table" in text
    assert result.sections[0].locator == "paragraphs 1-2"


def test_bad_files_are_reported_and_never_raise(tmp_path):
    for name, raw in {
        "a.pdf": b"nonsense",
        "a.docx": b"nonsense",
        "a.jpg": b"x",
        "a.txt": b"",
    }.items():
        (tmp_path / name).write_bytes(raw)
        result = extract(tmp_path / name)
        assert not result.sections
        assert len(result.problems) == 1, name


def test_text_encodings(tmp_path):
    for encoding in ("utf-8", "utf-8-sig", "utf-16", "cp1252"):
        (tmp_path / "a.txt").write_bytes("Fee of £500".encode(encoding))
        assert extract(tmp_path / "a.txt").sections[0].text == "Fee of £500"


def test_split_loses_nothing_and_keeps_the_place():
    words = [f"word{i}." for i in range(600)]
    passages = split(Section("page 4", " ".join(words)))
    assert all(p.locator == "page 4" and len(p.text) <= PASSAGE_CHARS for p in passages)
    seen = {w for p in passages for w in p.text.split()}
    assert set(words) <= seen


def test_split_handles_text_without_spaces():
    passages = split(Section("page 1", "x" * 5000))
    assert sum(len(p.text) for p in passages) >= 5000
