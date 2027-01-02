# All text here is made up.
from secrag.ingest.table_labels import confusion
from secrag.ingest.table_pages import is_table_page, pick_pages


def test_table_rows_are_flagged_and_prose_is_not():
    table = "\n".join(["Revenue 500 450"] * 10)
    prose = "\n".join(["In 2022 we opened a new office."] * 10)
    assert is_table_page(table)
    assert not is_table_page(prose)


def test_numeric_lines_must_be_consecutive():
    row, prose = "Revenue 500 450", "Notes follow."
    assert is_table_page("\n".join([row] * 3))
    assert not is_table_page(f"{row}\n{row}\n{prose}\n{row}\n{row}")


def test_pick_is_repeatable_with_one_page_per_filing():
    flagged = {f"doc{i}": [1, 2, 3] for i in range(30)}
    first = pick_pages(flagged, 20, seed=13)
    assert first == pick_pages(flagged, 20, seed=13)
    assert len({p["doc_name"] for p in first}) == 20


def test_confusion_counts_hits_false_alarms_and_misses():
    assert confusion([True, True, False, False], [True, False, True, False]) == (1, 1, 1)
