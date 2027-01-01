# All text here is made up.
from secrag.ingest.overlap import token_overlap


def test_all_words_present_in_any_order():
    assert token_overlap("revenue was 500 million", "million 500 was revenue") == 1.0


def test_no_words_present():
    assert token_overlap("revenue was 500 million", "table of contents") == 0.0


def test_partial():
    assert token_overlap("revenue was 500 million", "the revenue was flat") == 0.5


def test_case_and_punctuation_do_not_matter():
    assert token_overlap("Revenue: $500 million.", "REVENUE 500 MILLION") == 1.0


def test_empty_evidence_scores_zero():
    assert token_overlap("", "some page text") == 0.0


def test_numbers_stay_whole():
    assert token_overlap("1,577 and 4.5", "page 1 of 577, note 4 item 5") == 0.0
    assert token_overlap("1,577", "total 1577.") == 1.0
