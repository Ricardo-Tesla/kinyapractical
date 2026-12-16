import json

from typer.testing import CliRunner

from kp.cli import app
from tests.test_schema import OPEN_RUBRIC, item
from tests.test_validate import write_jsonl

SHEET = "# Card\n\nIntro.\n\n<!-- stats:start -->\nold numbers\n<!-- stats:end -->\n\nMore text.\n"


def setup(tmp_path, public_rows):
    write_jsonl(tmp_path / "data" / "public" / "items.jsonl", public_rows)
    write_jsonl(tmp_path / "data" / "hidden" / "items.jsonl",
                [item(id="life-0099", topic="daily_life", split="hidden", gold={"value": 1, "unit": "RWF"})])
    (tmp_path / "DATASHEET.md").write_text(SHEET, encoding="utf-8")
    return ["--data-dir", str(tmp_path / "data"), "--datasheet", str(tmp_path / "DATASHEET.md"),
            "--out", str(tmp_path / "hf")]


def test_export_writes_public_items_and_card_only(tmp_path):
    rows = [item(id="biz-0001", gold={"value": 2200, "unit": "RWF"}),
            item(id="biz-0002", answer_type="open", task_type="advice", gold={}, rubric=OPEN_RUBRIC)]
    r = CliRunner().invoke(app, ["export", *setup(tmp_path, rows)])
    assert r.exit_code == 0, r.stdout
    lines = (tmp_path / "hf" / "data" / "test.jsonl").read_text(encoding="utf-8").splitlines()
    ids = [json.loads(l)["id"] for l in lines]
    assert ids == ["biz-0001", "biz-0002"]                      # the hidden item is never exported
    card = (tmp_path / "hf" / "README.md").read_text(encoding="utf-8")
    assert card.startswith("---\npretty_name: KinyaPractical") and "license: cc-by-4.0" in card
    assert "2 public questions" in card and "old numbers" not in card and "More text." in card
    assert "| Open, graded with a rubric | 1 | 1 |" in card
    sheet = (tmp_path / "DATASHEET.md").read_text(encoding="utf-8")
    assert "2 public questions" in sheet and not sheet.startswith("---")   # repo datasheet refreshed, no YAML header


def test_export_stops_if_a_hidden_item_is_in_the_public_file(tmp_path):
    rows = [item(id="biz-0001", gold={"value": 2200, "unit": "RWF"}),
            item(id="biz-0003", split="hidden", gold={"value": 5, "unit": "RWF"})]
    r = CliRunner().invoke(app, ["export", *setup(tmp_path, rows)])
    assert r.exit_code == 1 and "Export stopped" in r.stdout and "biz-0003" in r.stdout
    assert not (tmp_path / "hf" / "data" / "test.jsonl").exists()
