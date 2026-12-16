"""SA-44: extraction of text, pages and sections from PDF and DOCX, and reporting of unreadable files."""
import io

import pytest
from docx import Document as WordDocument
from pypdf import PdfWriter
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.api.routers.documents import get_storage
from app.documents.extraction import ExtractionError, extract_blocks, looks_like_title
from app.documents.storage import DOCX_MIME, PDF_MIME, LocalFileStorage
from app.main import app
from app.rag.chunking import chunk_blocks

BASE = "/api/v1/admin/documents"
LONG = "Les candidats doivent deposer leur dossier complet avant la date limite fixee par la commission."


def make_pdf(pages: list[list[str]]) -> bytes:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    for lines in pages:
        y = 800
        for line in lines:
            pdf.drawString(60, y, line)
            y -= 22
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def make_docx() -> bytes:
    document = WordDocument()
    document.add_heading("Admission", level=1)
    document.add_paragraph(LONG)
    document.add_heading("Frais de scolarite", level=1)
    table = document.add_table(rows=3, cols=2)
    for row, (label, amount) in zip(table.rows, [("Annee", "Montant"), ("Licence", "4500 TND"), ("Master", "6000 TND")]):
        row.cells[0].text, row.cells[1].text = label, amount
    document.add_paragraph("Le paiement se fait en trois tranches.")
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def test_pdf_keeps_pages_and_section_titles():
    data = make_pdf([["ADMISSION", LONG, LONG], ["2. Frais de scolarite", LONG, LONG]])
    result = extract_blocks(data, PDF_MIME)
    assert result.status == "OK" and result.pages == 2 and result.warnings == []
    assert [(b.page, b.section) for b in result.blocks] == [(1, "ADMISSION"), (2, "2. Frais de scolarite")]
    assert "date limite" in result.blocks[0].text


def test_blocks_feed_the_indexing_chunker_directly():
    result = extract_blocks(make_pdf([["ADMISSION", LONG * 4]]), PDF_MIME)
    passages = chunk_blocks(result.blocks)
    assert passages and passages[0].page_number == 1 and passages[0].section_title == "ADMISSION"


def test_scanned_pdf_is_reported_not_indexed_empty():
    blank = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    writer.write(blank)
    with pytest.raises(ExtractionError, match="scan"):
        extract_blocks(blank.getvalue(), PDF_MIME)


def test_partial_pdf_lists_the_pages_without_text():
    blank = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    writer.write(blank)
    from pypdf import PdfReader
    merged = PdfWriter()
    merged.append(PdfReader(io.BytesIO(make_pdf([["ADMISSION", LONG]]))))
    merged.append(PdfReader(io.BytesIO(blank.getvalue())))
    out = io.BytesIO()
    merged.write(out)
    result = extract_blocks(out.getvalue(), PDF_MIME)
    assert result.status == "PARTIAL" and result.warnings == ["Page 2: no text found (scanned image or empty page?)"]
    assert len(result.blocks) == 1


def test_password_protected_pdf_is_refused_with_a_clear_message():
    writer = PdfWriter(clone_from=io.BytesIO(make_pdf([["ADMISSION", LONG]])))
    writer.encrypt("secret")
    out = io.BytesIO()
    writer.write(out)
    with pytest.raises(ExtractionError, match="password"):
        extract_blocks(out.getvalue(), PDF_MIME)


@pytest.mark.parametrize("data", [b"%PDF-1.4 truncated garbage", b"%PDF-"])
def test_damaged_pdf_is_refused(data):
    with pytest.raises(ExtractionError):
        extract_blocks(data, PDF_MIME)


def test_docx_headings_become_sections_and_tables_stay_together():
    result = extract_blocks(make_docx(), DOCX_MIME)
    assert result.status == "OK" and result.pages is None
    sections = [b.section for b in result.blocks]
    assert sections[0] == "Admission" and "Frais de scolarite" in sections
    grid = next(b for b in result.blocks if "Licence" in b.text)
    assert grid.text.splitlines() == ["Annee | Montant", "Licence | 4500 TND", "Master | 6000 TND"]
    assert grid.page is None


def test_damaged_or_empty_docx_is_refused():
    with pytest.raises(ExtractionError):
        extract_blocks(b"PK\x03\x04 broken", DOCX_MIME)
    empty = io.BytesIO()
    WordDocument().save(empty)
    with pytest.raises(ExtractionError, match="no text"):
        extract_blocks(empty.getvalue(), DOCX_MIME)


def test_unknown_type_is_refused():
    with pytest.raises(ExtractionError):
        extract_blocks(b"hello", "text/plain")


@pytest.mark.parametrize("line,expected", [
    ("ADMISSION ET INSCRIPTION", True), ("2. Frais de scolarite", True), ("1.2 Conditions", True),
    (LONG, False), ("Le candidat doit fournir un dossier.", False), ("OK", False)])
def test_title_heuristic(line, expected):
    assert looks_like_title(line) is expected


def test_preview_route_reports_ok_partial_and_failed(client, headers, institution, tmp_path):
    storage = LocalFileStorage(tmp_path)
    app.dependency_overrides[get_storage] = lambda: storage

    def post(data, name):
        return client.post(BASE, data={"title": "Document de test", "institution_id": institution["id"]},
                           files={"file": (name, data)}, headers=headers).json()

    good = post(make_pdf([["ADMISSION", LONG]]), "a.pdf")
    preview = client.get(f"{BASE}/{good['id']}/versions/1/extraction", headers=headers).json()
    assert preview["status"] == "OK" and preview["pages"] == 1 and preview["block_count"] == 1
    assert preview["sample"][0].startswith("ADMISSION") and preview["error"] is None

    blank = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    writer.write(blank)
    scan = post(blank.getvalue(), "scan.pdf")
    failed = client.get(f"{BASE}/{scan['id']}/versions/1/extraction", headers=headers).json()
    assert failed["status"] == "FAILED" and "scan" in failed["error"] and failed["block_count"] == 0
    assert client.get(f"{BASE}/{good['id']}/versions/9/extraction", headers=headers).status_code == 404
    assert client.get(f"{BASE}/{good['id']}/versions/1/extraction").status_code == 401
