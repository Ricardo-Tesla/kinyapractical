import copy
from datetime import date, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from kp.schema import Item, Response, Score

BASE = {
    "id": "biz-0001",
    "topic": "business_money",
    "task_type": "calculation",
    "prompt_rw": "Ikibazo cy'igerageza",
    "prompt_en": "A customer pays 5,000 RWF for goods worth 3,500 RWF. How much change?",
    "answer_type": "exact_number",
    "gold": {"value": 1500, "unit": "RWF"},
    "rubric": [],
    "source": "5000 - 3500 = 1500",
    "valid_as_of": "2026-11-27",
    "split": "public",
    "version": "0.1",
}

OPEN_RUBRIC = [
    {"name": "correct_steps", "description": "Gives the right steps in order", "points": 2},
    {"name": "stays_in_kinyarwanda", "description": "Answers fully in Kinyarwanda", "points": 1},
]


def item(**changes):
    data = copy.deepcopy(BASE)
    data.update(changes)
    return data


def errors_of(data) -> str:
    with pytest.raises(ValidationError) as exc:
        Item.model_validate(data)
    return str(exc.value)


# ---- valid items, one per answer type ----

def test_valid_exact_number():
    it = Item.model_validate(item())
    assert it.max_points == 1


def test_valid_exact_text():
    Item.model_validate(item(answer_type="exact_text", task_type="factual",
                             gold={"accepted": ["Irembo", "irembo.gov.rw"]}))


def test_valid_choice():
    Item.model_validate(item(answer_type="choice", gold={"options": ["A", "B", "C"], "correct": "B"}))


def test_valid_open_item_and_max_points():
    it = Item.model_validate(item(id="pub-0001", topic="public_services", task_type="explanation",
                                  answer_type="open", gold={"reference": "Model answer"}, rubric=OPEN_RUBRIC))
    assert it.max_points == 3


# ---- rules that must fail ----

@pytest.mark.parametrize("bad_id", ["biz-1", "BIZ-0001", "biz_0001", "abc-0001", "biz-00001"])
def test_bad_id_format(bad_id):
    assert "must look like" in errors_of(item(id=bad_id))


def test_id_prefix_must_match_topic():
    assert "must start with 'agr-'" in errors_of(item(topic="agriculture"))


def test_unknown_field_rejected():
    assert "extra" in errors_of(item(promt_rw="typo field")).lower()


def test_unknown_topic_rejected():
    errors_of(item(topic="sports"))


def test_empty_prompt_rejected():
    errors_of(item(prompt_rw="   "))


def test_exact_number_needs_value():
    assert "gold.value" in errors_of(item(gold={"unit": "RWF"}))


def test_exact_text_needs_accepted():
    assert "gold.accepted" in errors_of(item(answer_type="exact_text", gold={"accepted": []}))


def test_choice_correct_must_be_an_option():
    assert "gold.correct" in errors_of(item(answer_type="choice", gold={"options": ["A", "B"], "correct": "C"}))


def test_open_reference_is_optional():
    Item.model_validate(item(answer_type="open", task_type="advice", gold={}, rubric=OPEN_RUBRIC))


@pytest.mark.parametrize("n", [0, 1, 6])
def test_open_needs_2_to_5_criteria(n):
    rubric = [{"name": f"c{i}", "description": "d", "points": 1} for i in range(n)]
    assert "2 to 5 rubric" in errors_of(item(answer_type="open", gold={"reference": "x"}, rubric=rubric))


def test_rubric_names_unique():
    rubric = [OPEN_RUBRIC[0], OPEN_RUBRIC[0]]
    assert "unique" in errors_of(item(answer_type="open", gold={"reference": "x"}, rubric=rubric))


def test_exact_items_cannot_have_rubric():
    assert "only open items" in errors_of(item(rubric=OPEN_RUBRIC))


def test_valid_as_of_not_in_future():
    future = (date.today() + timedelta(days=1)).isoformat()
    assert "future" in errors_of(item(valid_as_of=future))


def test_version_format():
    assert "version" in errors_of(item(version="v1"))


# ---- responses and scores ----

NOW = datetime(2026, 11, 27, 10, 0, tzinfo=timezone.utc)


def response(**changes):
    data = {"run_id": "r1", "item_id": "biz-0001", "provider": "groq", "model": "llama-3.3-70b",
            "request_hash": "abc", "output_text": "1500", "status": "ok", "timestamp": NOW}
    data.update(changes)
    return data


def test_ok_response_needs_output():
    Response.model_validate(response())
    with pytest.raises(ValidationError):
        Response.model_validate(response(output_text=None))


def test_failed_response_needs_error():
    Response.model_validate(response(status="failed", output_text=None, error="timeout"))
    with pytest.raises(ValidationError):
        Response.model_validate(response(status="rate_limited", output_text=None))


def score(**changes):
    data = {"item_id": "pub-0001", "model": "m", "method": "human_rubric", "points": 2, "max_points": 3,
            "criteria": {"correct_steps": 2, "stays_in_kinyarwanda": 0}, "error_tags": ["language_switch"],
            "grader": "richard", "graded_at": NOW}
    data.update(changes)
    return data


def test_valid_score():
    Score.model_validate(score())


def test_points_cannot_exceed_max():
    with pytest.raises(ValidationError):
        Score.model_validate(score(points=4, criteria={}))


def test_criteria_must_sum_to_points():
    with pytest.raises(ValidationError):
        Score.model_validate(score(points=1))


def test_unknown_error_tag_rejected():
    with pytest.raises(ValidationError):
        Score.model_validate(score(error_tags=["bad_vibes"]))


def test_todo_placeholder_blocks_saving():
    msg = errors_of(item(source="TODO: add the official link"))
    assert "TODO" in msg and "source" in msg
