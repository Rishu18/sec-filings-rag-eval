"""Which of pages n-1, n, n+1 matches each evidence passage best?

Prints counts and IDs only, never evidence text.

Usage:
    uv run python -m secrag.ingest.page_check
"""

from __future__ import annotations

import json
import math
import sys

from secrag.config import PROJECT_ROOT, load_config
from secrag.data.check import QUESTIONS_FILE, read_jsonl
from secrag.ingest.overlap import token_overlap

OFFSETS = (-1, 0, 1)
TARGET = 0.95


def best_offsets(evidence: str, pages: dict[int, str], n: int) -> list[int]:
    """Offsets with the highest score; empty if no neighbouring page shares a word."""
    scores = {d: token_overlap(evidence, pages[n + d]) for d in OFFSETS if n + d in pages}
    top = max(scores.values(), default=0.0)
    return [d for d, score in scores.items() if score == top] if top > 0 else []


def wilson_interval(hits: int, n: int, z: float = 1.96) -> tuple[float, float]:
    p = hits / n
    centre = p + z * z / (2 * n)
    spread = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    scale = 1 + z * z / n
    return (centre - spread) / scale, (centre + spread) / scale


def main() -> int:
    cfg = load_config()
    pages: dict[str, dict[int, str]] = {}
    for record in read_jsonl(PROJECT_ROOT / cfg.data.parsed_dir / "pages.jsonl"):
        pages.setdefault(record["doc_name"], {})[record["page_index"]] = record["text"]

    counts = {"n-1": 0, "n": 0, "n+1": 0, "tied": 0, "no match": 0}
    to_read = []
    questions = read_jsonl(PROJECT_ROOT / cfg.data.raw_dir / QUESTIONS_FILE)
    for question in questions:
        for number, item in enumerate(question["evidence"]):
            n = int(item["evidence_page_num"])
            best = best_offsets(item["evidence_text"], pages.get(item["doc_name"], {}), n)
            if best == [0]:
                counts["n"] += 1
                continue
            if not best:
                label = "no match"
            elif len(best) > 1:
                label = "tied"
            else:
                label = "n-1" if best == [-1] else "n+1"
            counts[label] += 1
            to_read.append((question["financebench_id"], number, item["doc_name"], n, label))

    total = sum(counts.values())
    low, high = wilson_interval(counts["n"], total)
    share = counts["n"] / total
    print(f"evidence items: {total}")
    print("best page:", ", ".join(f"{key} {value}" for key, value in counts.items()))
    print(f"best at n (ties not counted): {share:.1%} (95% CI {low:.1%} to {high:.1%})")
    print(f"to read by hand: {len(to_read)} (id, evidence number, filing, page_index, result)")
    for row in to_read:
        print("  ", json.dumps(row))
    print("PASS" if share >= TARGET else "FAIL")
    return 0 if share >= TARGET else 1


if __name__ == "__main__":
    sys.exit(main())
