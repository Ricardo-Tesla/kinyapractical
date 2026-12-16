import pytest

from kp.schema import Item
from kp.scoring.auto import answer_segment, parse_number, score_item
from tests.test_schema import item


@pytest.mark.parametrize("raw,expected", [
    ("2,200", 2200), ("2.200", 2200), ("2 200", 2200), ("7900", 7900), ("9.600", 9600),
    ("7.5", 7.5), ("1,450.25", 1450.25), ("1.450,25", 1450.25), ("224,000", 224000), ("18", 18),
])
def test_parse_number(raw, expected):
    assert parse_number(raw) == expected


def num_item(value, **kw):
    return Item.model_validate(item(gold={"value": value, "unit": "RWF", **kw}))


@pytest.mark.parametrize("text", [
    "Igisubizo: 2,200 RWF", "Igisubizo: 2200", "igisubizo : 2.200 Frw",
    "Ukuramo 10,000 - 7,800.\n\n**Igisubizo:** 2,200 RWF",
    "Bara: 10,000 - 7,800 = 2,200",                                  # no marker: last number
])
def test_exact_number_correct(text):
    assert score_item(num_item(2200), text).correct


def test_exact_number_uses_last_marker_line():
    text = "Igisubizo: reka tubare\n10,000 - 7,800\nIgisubizo: 2,200 RWF"
    assert score_item(num_item(2200), text).correct


def test_exact_number_wrong_is_tagged():
    r = score_item(num_item(2200), "Igisubizo: 2,000 RWF")
    assert not r.correct and r.tag.value == "wrong_number" and "expected 2,200, got 2,000" in r.note


def test_exact_number_no_number():
    r = score_item(num_item(2200), "Simbizi.")
    assert not r.correct and r.tag.value == "incomplete"


def test_tolerance():
    assert score_item(num_item(7.5, tolerance=0.5), "Igisubizo: 8").correct


def test_percent():
    assert score_item(num_item(18), "Igisubizo: 18%").correct


def test_choice():
    it = Item.model_validate(item(answer_type="choice", gold={"options": ["A", "B", "C", "D"], "correct": "C"}))
    assert score_item(it, "Igisubizo: C").correct
    assert score_item(it, "Igisubizo: C) Kutohereza PIN").correct
    assert not score_item(it, "Igisubizo: A").correct
    assert score_item(it, "Nahitamo... ni C.").correct          # no marker: last letter


def test_exact_text():
    it = Item.model_validate(item(answer_type="exact_text", gold={"accepted": ["10:20", "10h20"]}))
    assert score_item(it, "Igisubizo: 10:20").correct
    assert score_item(it, "Igisubizo: Izagerayo saa 10h20.").correct
    assert not score_item(it, "Igisubizo: 10:35").correct
    assert not score_item(it, "Igisubizo: 110:20").correct       # whole words only


def test_exact_text_matches_whole_words_only():
    it = Item.model_validate(item(answer_type="exact_text", task_type="factual",
                                  gold={"accepted": ["1 May", "1 Gicurasi", "*182#"]}))
    assert score_item(it, "Igisubizo: ku itariki ya 1 Gicurasi.").correct
    assert score_item(it, "Igisubizo: May 1st is not it, it is 1 May").correct
    assert score_item(it, "Igisubizo: kanda *182#").correct
    assert not score_item(it, "Igisubizo: 11 Gicurasi").correct
    assert not score_item(it, "Igisubizo: 21 May").correct


def test_answer_segment_flags_missing_marker():
    assert answer_segment("Igisubizo: 5") == ("5", True)
    assert answer_segment("5")[1] is False


SODA = "Inyungu ni angahe?\nA) 2.400 Frw\nB) 2.000 Frw\nC) 12.000 Frw\nD) 10.000 Frw"


def soda_item():
    return Item.model_validate(item(answer_type="choice", prompt_rw=SODA,
                                    gold={"options": ["A", "B", "C", "D"], "correct": "B"}))


def test_choice_answered_with_value_instead_of_letter():
    r = score_item(soda_item(), "Inyungu yawe izaba 2 000 Frw.\nIgisubizo: 2000")
    assert r.correct and r.extracted == "B" and "value" in r.note


def test_choice_value_matching_wrong_option_is_wrong():
    assert not score_item(soda_item(), "Igisubizo: 12,000").correct


def test_choice_value_matching_no_option():
    r = score_item(soda_item(), "Igisubizo: 3,000")
    assert not r.correct and r.tag.value == "incomplete"


def test_large_negative_number_shown_readably():
    r = score_item(num_item(9500), "Igisubizo: -1,950,500 RWF")
    assert not r.correct and "got -1,950,500" in r.note
