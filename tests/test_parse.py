import pytest

pdfium = pytest.importorskip("pypdfium2")

from secrag.ingest.parse import (
    classify_empty_pages,
    ink_label,
    page_records,
    page_texts,
)


def test_one_record_per_page_zero_based_including_empty(tmp_path):
    pdf = pdfium.PdfDocument.new()
    for _ in range(3):
        pdf.new_page(200, 200)
    path = tmp_path / "blank.pdf"
    pdf.save(path)
    pdf.close()

    info = {"doc_name": "blank", "company": "Acme", "doc_period": 2022, "doc_type": "10k"}
    records = page_records(info, page_texts(path))

    assert [r["page_index"] for r in records] == [0, 1, 2]
    assert all(r["text"] == "" for r in records)
    assert records[0]["period"] == 2022


def test_ink_separates_blank_pages_from_pages_with_content(tmp_path):
    pdf = pdfium.PdfDocument.new()
    pdf.new_page(200, 200)
    drawn = pdf.new_page(200, 200)
    # A black square drawn as a shape: visible, but no extractable text.
    square = pdfium.raw.FPDFPageObj_CreateNewRect(20, 20, 100, 100)
    pdfium.raw.FPDFPageObj_SetFillColor(square, 0, 0, 0, 255)
    pdfium.raw.FPDFPath_SetDrawMode(square, pdfium.raw.FPDF_FILLMODE_WINDING, False)
    pdfium.raw.FPDFPage_InsertObject(drawn, square)
    drawn.gen_content()
    path = tmp_path / "shapes.pdf"
    pdf.save(path)
    pdf.close()

    assert classify_empty_pages(path, [0, 1]) == {"blank": [0], "little": [], "content": [1]}
    assert ink_label(0.01) == "little"
