"""Measure the table detector against pages labelled by eye.

`sample` writes a sheet of random pages without the detector's guess, so the
labels are blind. Fill the has_table column with y or n, then run `score`.

Usage:
    uv run python -m secrag.ingest.table_labels sample
    uv run python -m secrag.ingest.table_labels score
"""

from __future__ import annotations

import csv
import random
import sys

from secrag.config import PROJECT_ROOT, load_config
from secrag.data.check import read_jsonl
from secrag.ingest.page_check import wilson_interval
from secrag.ingest.table_pages import is_table_page

SAMPLE_SIZE = 50
SHEET = PROJECT_ROOT / "results" / "table_labels.csv"
FIELDS = ["doc_name", "viewer_page", "has_table"]


def rate(hits: int, total: int) -> str:
    if total == 0:
        return "not defined (n=0)"
    low, high = wilson_interval(hits, total)
    return f"{hits}/{total} = {hits / total:.0%} (95% CI {low:.0%} to {high:.0%})"


def confusion(labels: list[bool], guesses: list[bool]) -> tuple[int, int, int]:
    """(true positives, false positives, false negatives)."""
    pairs = list(zip(labels, guesses, strict=True))
    return (
        sum(label and guess for label, guess in pairs),
        sum(guess and not label for label, guess in pairs),
        sum(label and not guess for label, guess in pairs),
    )


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args not in (["sample"], ["score"]):
        print("usage: table_labels sample|score")
        return 2
    cfg = load_config()
    records = read_jsonl(PROJECT_ROOT / cfg.data.parsed_dir / "pages.jsonl")

    if args == ["sample"]:
        if SHEET.exists():
            print(f"{SHEET} already exists; not overwriting your labels")
            return 1
        sample = random.Random(cfg.seed).sample(records, SAMPLE_SIZE)
        sample.sort(key=lambda r: (r["doc_name"], r["page_index"]))
        with SHEET.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(FIELDS)
            for record in sample:
                writer.writerow([record["doc_name"], record["page_index"] + 1, ""])
        for record in sample:
            print(f"{record['doc_name']}  viewer page {record['page_index'] + 1}")
        return 0

    text = {(r["doc_name"], r["page_index"] + 1): r["text"] for r in records}
    with SHEET.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    marks = [row["has_table"].strip().lower() for row in rows]
    unlabelled = sum(mark not in ("y", "n") for mark in marks)
    if unlabelled:
        print(f"{unlabelled} rows are not labelled y or n")
        return 1
    labels = [mark == "y" for mark in marks]
    keys = [(row["doc_name"], int(row["viewer_page"])) for row in rows]
    guesses = [is_table_page(text[key]) for key in keys]
    tp, fp, fn = confusion(labels, guesses)
    print(f"pages labelled: {len(rows)}, with a table: {sum(labels)}")
    print(f"recall: {rate(tp, tp + fn)}")
    print(f"precision: {rate(tp, tp + fp)}")
    for key, label, guess in zip(keys, labels, guesses, strict=True):
        if label != guess:
            print(f"  {'missed' if label else 'false alarm'}: {key[0]} viewer page {key[1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
