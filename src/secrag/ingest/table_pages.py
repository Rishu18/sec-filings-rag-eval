"""Pick table-heavy pages for the parser comparison, from page text alone.

Never reads the questions or evidence: choosing pages by evidence would tune
ingestion to the answers.

Usage:
    uv run python -m secrag.ingest.table_pages
"""

from __future__ import annotations

import json
import random
import re
import sys

from secrag.config import PROJECT_ROOT, load_config
from secrag.data.check import read_jsonl

SAMPLE_SIZE = 20
# A page has a table if this many consecutive lines each hold two or more numbers.
MIN_CONSECUTIVE_LINES = 3
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
OUT_FILE = PROJECT_ROOT / "results" / "table_pages.json"


def is_table_page(text: str) -> bool:
    run = 0
    for line in text.splitlines():
        run = run + 1 if len(NUMBER.findall(line)) >= 2 else 0
        if run >= MIN_CONSECUTIVE_LINES:
            return True
    return False


def pick_pages(flagged: dict[str, list[int]], size: int, seed: int) -> list[dict]:
    """One random flagged page from each of `size` random filings."""
    rng = random.Random(seed)
    names = rng.sample(sorted(flagged), min(size, len(flagged)))
    return [
        {"doc_name": name, "page_index": rng.choice(sorted(flagged[name]))}
        for name in sorted(names)
    ]


def main() -> int:
    cfg = load_config()
    flagged: dict[str, list[int]] = {}
    total = 0
    for record in read_jsonl(PROJECT_ROOT / cfg.data.parsed_dir / "pages.jsonl"):
        total += 1
        if is_table_page(record["text"]):
            flagged.setdefault(record["doc_name"], []).append(record["page_index"])

    count = sum(len(pages) for pages in flagged.values())
    sample = pick_pages(flagged, SAMPLE_SIZE, cfg.seed)
    summary = {"seed": cfg.seed, "total_pages": total, "table_pages": count, "sample": sample}
    OUT_FILE.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    print(f"table-heavy pages: {count} of {total} ({count / total:.0%})")
    print(f"sampled: {len(sample)} pages from {len({p['doc_name'] for p in sample})} filings")
    for page in sample:
        print(f"  {page['doc_name']}  viewer page {page['page_index'] + 1}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
