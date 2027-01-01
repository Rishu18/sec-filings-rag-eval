"""Word overlap between an evidence passage and a parsed page."""

import re

# A word is a run of letters and digits; a decimal such as 4.5 stays whole.
WORD = re.compile(r"[a-z0-9]+(?:\.[0-9]+)*")
# The comma in 1,577: a comma with a digit on both sides.
THOUSANDS_COMMA = re.compile(r"(?<=\d),(?=\d)")


def words(text: str) -> set[str]:
    return set(WORD.findall(THOUSANDS_COMMA.sub("", text.lower())))


def token_overlap(evidence: str, page: str) -> float:
    """Share of the evidence's words that also appear on the page, from 0.0 to 1.0."""
    evidence_words = words(evidence)
    if not evidence_words:
        return 0.0
    return len(evidence_words & words(page)) / len(evidence_words)
