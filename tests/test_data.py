"""Data checks. All text here is made up; the leak test reads real data only if present."""

import subprocess
from pathlib import Path

import pytest

from secrag.config import PROJECT_ROOT, load_config
from secrag.data.check import QUESTIONS_FILE, missing_pdfs, read_jsonl


def _normalise(text: str) -> str:
    return " ".join(text.split()).casefold()


def _leaks(questions: dict[str, str], files: list[Path]) -> list[tuple[str, str]]:
    """(file, question id) pairs. Never returns the text, so failures cannot print it."""
    found = []
    for path in files:
        if not path.is_file():
            continue
        content = _normalise(path.read_text(encoding="utf-8", errors="ignore"))
        found += [(path.name, qid) for qid, q in questions.items() if _normalise(q) in content]
    return found


def _committable_files() -> list[Path]:
    """Tracked files plus untracked files that git does not ignore."""
    out = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        check=True,
    ).stdout.decode()
    return [PROJECT_ROOT / name for name in out.split("\0") if name]


def test_missing_pdfs_flags_absent_and_non_pdf_files(tmp_path):
    (tmp_path / "good.pdf").write_bytes(b"%PDF-1.7 made up")
    (tmp_path / "webpage.pdf").write_bytes(b"<!doctype html>")
    assert missing_pdfs(["good", "webpage", "absent"], tmp_path) == ["webpage", "absent"]


def test_leak_finder_ignores_case_and_line_breaks(tmp_path):
    leaky = tmp_path / "notes.md"
    leaky.write_text("Intro. WHAT was the made up\nfigure for Acme?", encoding="utf-8")
    assert _leaks({"q1": "What was the made up figure for Acme?"}, [leaky]) == [("notes.md", "q1")]


def test_no_question_text_in_committable_files():
    path = PROJECT_ROOT / load_config().data.raw_dir / QUESTIONS_FILE
    if not path.is_file():
        pytest.skip("dataset not downloaded, leak check NOT run")
    questions = {row["financebench_id"]: row["question"] for row in read_jsonl(path)}
    assert questions, "no questions loaded"
    assert _leaks(questions, _committable_files()) == []
