import json
from pathlib import Path

from typer.testing import CliRunner

from kp.cli import app
from kp.dataset import validate_dataset
from tests.test_schema import BASE, item


def write_jsonl(path: Path, rows: list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [r if isinstance(r, str) else json.dumps(r, ensure_ascii=False) for r in rows]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_valid_dataset(tmp_path):
    write_jsonl(tmp_path / "public" / "items.jsonl", [item(), item(id="biz-0002")])
    write_jsonl(tmp_path / "hidden" / "items.jsonl", [item(id="biz-0003", split="hidden")])
    report = validate_dataset(tmp_path)
    assert report.ok
    assert len(report.items) == 3
    assert report.counts()[("hidden", "business_money")] == 1


def test_blank_lines_are_skipped(tmp_path):
    write_jsonl(tmp_path / "public" / "items.jsonl", [item(), "", item(id="biz-0002")])
    assert validate_dataset(tmp_path).ok


def test_reports_line_number_of_bad_json(tmp_path):
    write_jsonl(tmp_path / "public" / "items.jsonl", [item(), "{not json"])
    report = validate_dataset(tmp_path)
    assert len(report.issues) == 1
    assert report.issues[0].line == 2
    assert "not valid JSON" in report.issues[0].message


def test_reports_item_id_and_reason(tmp_path):
    write_jsonl(tmp_path / "public" / "items.jsonl", [item(gold={})])
    issue = validate_dataset(tmp_path).issues[0]
    assert issue.item_id == "biz-0001"
    assert "gold.value" in issue.message


def test_duplicate_ids_across_files(tmp_path):
    write_jsonl(tmp_path / "public" / "a.jsonl", [item()])
    write_jsonl(tmp_path / "public" / "b.jsonl", [item()])
    report = validate_dataset(tmp_path)
    assert any("duplicate id" in i.message for i in report.issues)
    assert len(report.items) == 1


def test_split_must_match_folder(tmp_path):
    write_jsonl(tmp_path / "public" / "items.jsonl", [item(split="hidden")])
    report = validate_dataset(tmp_path)
    assert "hidden" in report.issues[0].message and not report.items


def test_cli_ok_and_fail_exit_codes(tmp_path):
    runner = CliRunner()
    write_jsonl(tmp_path / "public" / "items.jsonl", [item()])
    ok = runner.invoke(app, ["validate", "--data-dir", str(tmp_path)])
    assert ok.exit_code == 0 and "All items valid." in ok.stdout

    write_jsonl(tmp_path / "public" / "items.jsonl", [item(id="bad")])
    bad = runner.invoke(app, ["validate", "--data-dir", str(tmp_path)])
    assert bad.exit_code == 1 and "ERROR" in bad.stdout


def test_cli_with_no_files(tmp_path):
    result = CliRunner().invoke(app, ["validate", "--data-dir", str(tmp_path)])
    assert result.exit_code == 0 and "No .jsonl files" in result.stdout


def test_base_fixture_is_valid():
    # Guards the shared test fixture itself.
    from kp.schema import Item
    Item.model_validate(BASE)
