"""Check the manually downloaded FinanceBench files. Reads local files only.

Prints counts, never question, answer or evidence text.

Usage:
    uv run python -m secrag.data.check --links   # write a page of PDF download links
    uv run python -m secrag.data.check           # check files and token budget
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path
from urllib.parse import quote

from tokenizers import Tokenizer

from secrag.config import PROJECT_ROOT, Config, load_config

EXPECTED_QUESTIONS = 150
# One known question exceeds the query budget. Kept on purpose, handled in SEC-09.
ALLOWED_OVER_BUDGET = 1
QUESTIONS_FILE = "data/financebench_open_source.jsonl"
DOC_INFO_FILE = "data/financebench_document_information.jsonl"
TOKENIZER_FILE = PROJECT_ROOT / "data" / "models" / "bge-small-en-v1.5" / "tokenizer.json"


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def referenced_docs(questions: list[dict]) -> list[str]:
    return sorted({q["doc_name"] for q in questions})


def missing_pdfs(doc_names: list[str], pdf_dir: Path) -> list[str]:
    """Names with no file, or with a file that is not a PDF (e.g. a saved web page)."""
    missing = []
    for name in doc_names:
        path = pdf_dir / f"{name}.pdf"
        if not path.is_file() or path.read_bytes()[:4] != b"%PDF":
            missing.append(name)
    return missing


def token_counts(texts: list[str], tokenizer_file: Path) -> list[int]:
    tokenizer = Tokenizer.from_file(str(tokenizer_file))
    tokenizer.no_truncation()  # a truncated count would hide an over-long question
    # Special tokens are excluded: the config limit checks add them separately.
    return [len(tokenizer.encode(t, add_special_tokens=False).ids) for t in texts]


def write_links_page(cfg: Config, doc_names: list[str], out_path: Path) -> None:
    base = f"https://github.com/{cfg.data.github_repo}/raw/{cfg.data.github_commit}/pdfs"
    rows = "\n".join(
        f'<li><a href="{base}/{quote(name)}.pdf">{html.escape(name)}.pdf</a></li>'
        for name in doc_names
    )
    out_path.write_text(f"<!doctype html><meta charset=utf-8><ol>\n{rows}\n</ol>\n", "utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--links", action="store_true", help="write the PDF links page")
    args = parser.parse_args(argv)

    cfg = load_config()
    raw_dir = PROJECT_ROOT / cfg.data.raw_dir

    for relative in (QUESTIONS_FILE, DOC_INFO_FILE):
        if not (raw_dir / relative).is_file():
            print(f"missing file: {raw_dir / relative}")
            return 1

    questions = read_jsonl(raw_dir / QUESTIONS_FILE)
    doc_names = referenced_docs(questions)

    if args.links:
        out_path = raw_dir / "pdf_links.html"
        write_links_page(cfg, doc_names, out_path)
        print(f"{len(doc_names)} links written to {out_path}")
        return 0

    info_names = {row["doc_name"] for row in read_jsonl(raw_dir / DOC_INFO_FILE)}
    no_info = [name for name in doc_names if name not in info_names]
    missing = missing_pdfs(doc_names, raw_dir / "pdfs")

    print(f"questions: {len(questions)} (expected {EXPECTED_QUESTIONS})")
    print(f"filings referenced: {len(doc_names)}")
    print(f"filings without document info: {len(no_info)}")
    print(f"missing or invalid PDFs: {len(missing)}")
    for name in missing:
        print(f"  {name}")

    budget = cfg.retrieval.query_token_budget
    fits = False
    if TOKENIZER_FILE.is_file():
        counts = token_counts([q["question"] for q in questions], TOKENIZER_FILE)
        over = sum(count > budget for count in counts)
        fits = over <= ALLOWED_OVER_BUDGET
        print(f"longest question: {max(counts)} tokens (budget {budget})")
        print(f"questions over budget: {over} (allowed {ALLOWED_OVER_BUDGET})")
    else:
        print(f"missing tokenizer: {TOKENIZER_FILE}")

    passed = len(questions) == EXPECTED_QUESTIONS and not no_info and not missing and fits
    print("PASS" if passed else "FAIL")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
