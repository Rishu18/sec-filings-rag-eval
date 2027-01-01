"""Turn the referenced PDFs into one record per page, and report on the result.

Reads local files only. Prints counts and filing names, never page text.

Usage:
    uv run --group ingest python -m secrag.ingest.parse
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

import pypdfium2 as pdfium
from tokenizers import Tokenizer

from secrag.config import PROJECT_ROOT, load_config
from secrag.data.check import (
    DOC_INFO_FILE,
    QUESTIONS_FILE,
    TOKENIZER_FILE,
    read_jsonl,
    referenced_docs,
)

PAGES_FILE = "pages.jsonl"
REPORT_FILE = PROJECT_ROOT / "results" / "parse_report.json"
# Rough cut-offs for the share of dark pixels on a page with no text.
BLANK_BELOW = 0.001
CONTENT_ABOVE = 0.02


def page_texts(pdf_path: Path) -> list[str]:
    """Text of every page; list position is the zero-based page_index."""
    pdf = pdfium.PdfDocument(pdf_path)
    try:
        texts = []
        for index in range(len(pdf)):
            page = pdf[index]
            textpage = page.get_textpage()
            # get_text_bounded, not get_text_range: the latter is limited to UCS-2.
            texts.append(textpage.get_text_bounded().replace("\r\n", "\n"))
            textpage.close()
            page.close()
        return texts
    finally:
        pdf.close()


def ink_share(page: pdfium.PdfPage) -> float:
    """Share of dark pixels when the page is drawn as a small grey image."""
    bitmap = page.render(scale=0.5, grayscale=True)
    pixels = bytes(bitmap.buffer)
    dark = sum(
        pixels[row * bitmap.stride + column] < 200
        for row in range(bitmap.height)
        for column in range(bitmap.width)
    )
    return dark / (bitmap.width * bitmap.height)


def ink_label(share: float) -> str:
    if share < BLANK_BELOW:
        return "blank"
    return "content" if share > CONTENT_ABOVE else "little"


def classify_empty_pages(pdf_path: Path, indices: list[int]) -> dict[str, list[int]]:
    """Group pages that have no text by how much is visible on them."""
    groups: dict[str, list[int]] = {"blank": [], "little": [], "content": []}
    pdf = pdfium.PdfDocument(pdf_path)
    try:
        for index in indices:
            groups[ink_label(ink_share(pdf[index]))].append(index)
    finally:
        pdf.close()
    return groups


def page_records(info: dict, texts: list[str]) -> list[dict]:
    return [
        {
            "doc_name": info["doc_name"],
            "company": info["company"],
            "period": info["doc_period"],
            "filing_type": info["doc_type"],
            "page_index": index,
            "text": text,
        }
        for index, text in enumerate(texts)
    ]


def main() -> int:
    cfg = load_config()
    raw_dir = PROJECT_ROOT / cfg.data.raw_dir
    parsed_dir = PROJECT_ROOT / cfg.data.parsed_dir
    parsed_dir.mkdir(parents=True, exist_ok=True)

    doc_names = referenced_docs(read_jsonl(raw_dir / QUESTIONS_FILE))
    info = {row["doc_name"]: row for row in read_jsonl(raw_dir / DOC_INFO_FILE)}
    tokenizer = Tokenizer.from_file(str(TOKENIZER_FILE))
    tokenizer.no_truncation()

    filings: list[dict] = []
    failed: list[str] = []
    # Write to a temporary file so a crash cannot leave a half-written corpus.
    tmp_path = parsed_dir / f"{PAGES_FILE}.tmp"
    with tmp_path.open("w", encoding="utf-8") as out:
        for number, name in enumerate(doc_names, start=1):
            try:
                texts = page_texts(raw_dir / "pdfs" / f"{name}.pdf")
            except (pdfium.PdfiumError, FileNotFoundError) as error:
                failed.append(name)
                print(f"[{number}/{len(doc_names)}] FAILED {name}: {error}")
                continue
            for record in page_records(info[name], texts):
                out.write(json.dumps(record) + "\n")
            tokens = sum(len(tokenizer.encode(t, add_special_tokens=False).ids) for t in texts)
            empty = [i for i, t in enumerate(texts) if not t.strip()]
            filings.append(
                {
                    "doc_name": name,
                    "pages": len(texts),
                    "empty_pages": empty,
                    "empty_by_ink": classify_empty_pages(raw_dir / "pdfs" / f"{name}.pdf", empty),
                    "tokens": tokens,
                }
            )
            print(f"[{number}/{len(doc_names)}] {name}: {len(texts)} pages, {len(empty)} empty")
    tmp_path.replace(parsed_dir / PAGES_FILE)

    totals = {
        "filings": len(filings),
        "failed": failed,
        "pages": sum(f["pages"] for f in filings),
        "empty_pages": sum(len(f["empty_pages"]) for f in filings),
        "tokens": sum(f["tokens"] for f in filings),
        "empty_by_ink": {
            label: sum(len(f["empty_by_ink"][label]) for f in filings)
            for label in ("blank", "little", "content")
        },
    }
    REPORT_FILE.parent.mkdir(exist_ok=True)
    REPORT_FILE.write_text(
        json.dumps({"totals": totals, "filings": filings}, indent=2) + "\n", encoding="utf-8"
    )

    if filings:
        pages = [f["pages"] for f in filings]
        print(
            f"pages per filing: min {min(pages)}, median {statistics.median(pages)}, "
            f"max {max(pages)}"
        )
    print(f"filings parsed: {totals['filings']} of {len(doc_names)}")
    print(f"total pages: {totals['pages']}")
    print(f"empty pages: {totals['empty_pages']}")
    print(f"total tokens: {totals['tokens']}")
    print(f"empty pages by ink: {totals['empty_by_ink']}")
    passed = not failed and len(filings) == len(doc_names)
    print("PASS" if passed else "FAIL")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
