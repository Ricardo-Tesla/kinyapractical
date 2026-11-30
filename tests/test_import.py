import json

import yaml
from typer.testing import CliRunner

from kp.cli import app
from kp.dataset import validate_dataset
from tests.test_schema import BASE
from tests.test_validate import write_jsonl


def draft(**changes):
    d = {k: v for k, v in BASE.items() if k not in ("id", "split", "version", "valid_as_of")}
    d.update(changes)
    return d


def run(tmp_path, drafts, *extra, suffix=".yaml"):
    f = tmp_path / f"drafts{suffix}"
    if suffix == ".json":
        f.write_text(json.dumps(drafts, ensure_ascii=False), encoding="utf-8")
    else:
        f.write_text(yaml.safe_dump(drafts, allow_unicode=True), encoding="utf-8")
    return CliRunner().invoke(app, ["import", str(f), "--data-dir", str(tmp_path / "data"), *extra])


def saved(tmp_path):
    p = tmp_path / "data" / "public" / "items.jsonl"
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


def test_import_assigns_ids_per_topic_after_existing(tmp_path):
    write_jsonl(tmp_path / "data" / "public" / "items.jsonl", [dict(BASE)])  # biz-0001 exists
    result = run(tmp_path, [draft(), draft(), draft(topic="agriculture")])
    assert result.exit_code == 0, result.stdout
    ids = [d["id"] for d in saved(tmp_path)]
    assert ids == ["biz-0001", "biz-0002", "biz-0003", "agr-0001"]
    assert validate_dataset(tmp_path / "data").ok


def test_import_fills_defaults(tmp_path):
    run(tmp_path, [draft()])
    d = saved(tmp_path)[0]
    assert d["split"] == "public" and d["version"] == "0.1" and d["valid_as_of"]


def test_import_is_all_or_nothing(tmp_path):
    result = run(tmp_path, [draft(), draft(gold={}, draft="bad one")])
    assert result.exit_code == 1
    assert "bad one" in result.stdout and "Nothing saved" in result.stdout
    assert saved(tmp_path) == []


def test_import_blocks_todo(tmp_path):
    result = run(tmp_path, [draft(source="TODO add link")])
    assert result.exit_code == 1 and "TODO" in result.stdout


def test_check_mode_saves_nothing(tmp_path):
    result = run(tmp_path, [draft()], "--check")
    assert result.exit_code == 0 and "would save" in result.stdout
    assert saved(tmp_path) == []


def test_import_json_file(tmp_path):
    assert run(tmp_path, [draft()], suffix=".json").exit_code == 0


def test_bad_yaml_is_reported(tmp_path):
    f = tmp_path / "bad.yaml"
    f.write_text("- id: [unclosed", encoding="utf-8")
    result = CliRunner().invoke(app, ["import", str(f), "--data-dir", str(tmp_path / "data")])
    assert result.exit_code == 1 and "Could not" in result.stdout
