"""Parse the sampled table pages with pypdfium2 and Docling, and time both.

Reads local files only, including Docling's models. Page text goes under data/
(gitignored); results/ gets only filing names, page numbers and seconds.

Usage:
    uv run --group ingest python -m secrag.ingest.compare --pdfium-only
    uv run --group ingest --group layout python -m secrag.ingest.compare
"""

from __future__ import annotations

import csv
import json
import os
import statistics
import sys
import time

os.environ["HF_HUB_OFFLINE"] = "1"  # fail rather than fetch anything

import pypdfium2 as pdfium

from secrag.config import PROJECT_ROOT, load_config

SAMPLE_FILE = PROJECT_ROOT / "results" / "table_pages.json"
TIMING_FILE = PROJECT_ROOT / "results" / "parser_timing.json"
SCORE_SHEET = PROJECT_ROOT / "results" / "cell_scores.csv"
OUT_DIR = PROJECT_ROOT / "data" / "compare"
REVIEW_PDF = OUT_DIR / "pages.pdf"
MODELS_DIR = PROJECT_ROOT / "data" / "models" / "docling"
CELLS_PER_PAGE = 5


def write_review_files(sample: list[dict], raw_dir) -> None:
    """One PDF of the sampled pages, and an empty score sheet in the same order."""
    review = pdfium.PdfDocument.new()
    for page in sample:
        source = pdfium.PdfDocument(raw_dir / "pdfs" / f"{page['doc_name']}.pdf")
        review.import_pages(source, [page["page_index"]])
        source.close()
    review.save(REVIEW_PDF)
    review.close()

    if SCORE_SHEET.exists():
        return  # never overwrite scores
    with SCORE_SHEET.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(
            ["review_page", "doc_name", "viewer_page", "cell", "pdfium_ok", "docling_ok", "failure"]
        )
        for number, page in enumerate(sample, start=1):
            for cell in range(1, CELLS_PER_PAGE + 1):
                row = [number, page["doc_name"], page["page_index"] + 1, cell, "", "", ""]
                writer.writerow(row)


def pdfium_parse(pdf_path, page_index: int) -> tuple[str, float]:
    start = time.perf_counter()
    pdf = pdfium.PdfDocument(pdf_path)
    text = pdf[page_index].get_textpage().get_text_bounded().replace("\r\n", "\n")
    pdf.close()
    return text, time.perf_counter() - start


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args not in ([], ["--pdfium-only"]):
        print("usage: compare [--pdfium-only]")
        return 2
    cfg = load_config()
    raw_dir = PROJECT_ROOT / cfg.data.raw_dir
    sample = json.loads(SAMPLE_FILE.read_text(encoding="utf-8"))["sample"]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    write_review_files(sample, raw_dir)

    if args:
        for number, page in enumerate(sample, start=1):
            name, index = page["doc_name"], page["page_index"]
            text, _ = pdfium_parse(raw_dir / "pdfs" / f"{name}.pdf", index)
            stem = f"{number:02d}_{name}_v{index + 1}"
            (OUT_DIR / f"{stem}.pdfium.txt").write_text(text, encoding="utf-8")
        print(f"pdfium pages written: {len(sample)}")
        return 0

    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    if not MODELS_DIR.is_dir():
        print(f"missing Docling models: {MODELS_DIR}")
        return 1
    # OCR off: these pages have a text layer, and OCR is a separate question.
    options = PdfPipelineOptions(artifacts_path=MODELS_DIR, do_ocr=False, do_table_structure=True)
    converter = DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
    )
    start = time.perf_counter()
    converter.initialize_pipeline(InputFormat.PDF)  # model loading is timed separately
    load_seconds = time.perf_counter() - start

    rows, failed = [], []
    for number, page in enumerate(sample, start=1):
        name, index = page["doc_name"], page["page_index"]
        pdf_path = raw_dir / "pdfs" / f"{name}.pdf"
        stem = f"{number:02d}_{name}_v{index + 1}"
        text, pdfium_seconds = pdfium_parse(pdf_path, index)
        (OUT_DIR / f"{stem}.pdfium.txt").write_text(text, encoding="utf-8")
        start = time.perf_counter()
        try:
            # Docling counts pages from 1.
            result = converter.convert(pdf_path, page_range=(index + 1, index + 1))
            markdown = result.document.export_to_markdown()
        except Exception as error:  # noqa: BLE001 - a failed page is a finding
            failed.append(stem)
            print(f"[{number}/{len(sample)}] FAILED {stem}: {type(error).__name__}")
            continue
        docling_seconds = time.perf_counter() - start
        (OUT_DIR / f"{stem}.docling.md").write_text(markdown, encoding="utf-8")
        rows.append(
            {**page, "pdfium_seconds": pdfium_seconds, "docling_seconds": docling_seconds}
        )
        print(f"[{number}/{len(sample)}] {stem}: docling {docling_seconds:.1f}s")

    TIMING_FILE.write_text(
        json.dumps({"model_load_seconds": load_seconds, "failed": failed, "pages": rows}, indent=2)
        + "\n",
        encoding="utf-8",
    )
    print(f"pages compared: {len(rows)} of {len(sample)}, failed: {len(failed)}")
    print(f"docling model load: {load_seconds:.1f}s")
    table_pages = json.loads(SAMPLE_FILE.read_text(encoding="utf-8"))["table_pages"]
    for parser in ("pdfium", "docling"):
        seconds = [row[f"{parser}_seconds"] for row in rows]
        if seconds:
            mean = statistics.mean(seconds)
            print(
                f"{parser}: mean {mean:.2f}s, median {statistics.median(seconds):.2f}s, "
                f"max {max(seconds):.2f}s per page; {table_pages} table pages "
                f"would take {mean * table_pages / 3600:.1f}h"
            )
    return 0 if rows and not failed else 1


if __name__ == "__main__":
    sys.exit(main())
