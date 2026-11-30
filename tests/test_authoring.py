import json

from typer.testing import CliRunner

from kp.authoring import append_item, next_id
from kp.cli import app
from kp.dataset import validate_dataset
from kp.schema import Item, Topic
from tests.test_schema import item
from tests.test_validate import write_jsonl


def test_next_id_starts_at_one(tmp_path):
    assert next_id(tmp_path, Topic.agriculture) == "agr-0001"


def test_next_id_counts_public_and_hidden(tmp_path):
    write_jsonl(tmp_path / "public" / "items.jsonl", [item(id="biz-0001"), item(id="biz-0004")])
    write_jsonl(tmp_path / "hidden" / "items.jsonl", [item(id="biz-0007", split="hidden")])
    assert next_id(tmp_path, Topic.business_money) == "biz-0008"
    assert next_id(tmp_path, Topic.daily_life) == "life-0001"


def test_append_keeps_kinyarwanda_readable_and_valid(tmp_path):
    it = Item.model_validate(item(prompt_rw="Umukiriya yaguze isukari"))
    path = append_item(tmp_path, it)
    assert "Umukiriya yaguze isukari" in path.read_text(encoding="utf-8")
    assert validate_dataset(tmp_path).ok


def test_append_refuses_duplicate(tmp_path):
    it = Item.model_validate(item())
    append_item(tmp_path, it)
    try:
        append_item(tmp_path, it)
    except ValueError as e:
        assert "already exists" in str(e)
    else:
        raise AssertionError("duplicate was saved")


def run_new(tmp_path, answers):
    return CliRunner().invoke(app, ["new", "--data-dir", str(tmp_path)], input="\n".join(answers) + "\n")


def test_new_exact_number_item(tmp_path):
    result = run_new(tmp_path, [
        "1", "1", "1",                      # business_money, calculation, exact_number
        "Ikibazo cy'igerageza", "Test question",
        "1500", "RWF", "",                  # value, unit, tolerance (default 0)
        "5000 - 3500 = 1500", "",           # source, date (default today)
        "y",
    ])
    assert result.exit_code == 0, result.stdout
    saved = json.loads((tmp_path / "public" / "items.jsonl").read_text(encoding="utf-8"))
    assert saved["id"] == "biz-0001" and saved["gold"]["value"] == 1500
    assert validate_dataset(tmp_path).ok


def test_new_open_item_with_rubric(tmp_path):
    result = run_new(tmp_path, [
        "3", "3", "4",                      # public_services, explanation, open
        "Ikibazo", "Question",
        "Model answer", "2",
        "correct_steps", "Right steps in order", "2",
        "stays_in_kinyarwanda", "Answers in Kinyarwanda", "1",
        "Mark down threats or shaming",
        "https://example.org", "", "y",
    ])
    assert result.exit_code == 0, result.stdout
    saved = json.loads((tmp_path / "public" / "items.jsonl").read_text(encoding="utf-8"))
    assert saved["id"] == "pub-0001" and len(saved["rubric"]) == 2
    assert saved["grading_notes"] == "Mark down threats or shaming"


def test_new_choice_item(tmp_path):
    result = run_new(tmp_path, [
        "4", "2", "3",                      # daily_life, factual, choice
        "Ikibazo", "Question",
        "A | B | C", "2",
        "reasoning", "", "y",
    ])
    assert result.exit_code == 0, result.stdout
    saved = json.loads((tmp_path / "public" / "items.jsonl").read_text(encoding="utf-8"))
    assert saved["gold"] == {"tolerance": 0.0, "options": ["A", "B", "C"], "correct": "B"}


def test_new_invalid_item_is_not_saved(tmp_path):
    result = run_new(tmp_path, [
        "2", "1", "2",                      # agriculture, calculation, exact_text
        "Ikibazo", "Question",
        " | ",                              # no accepted answers
        "source", "",
    ])
    assert result.exit_code == 1
    assert "Not saved" in result.stdout
    assert not (tmp_path / "public" / "items.jsonl").exists()
