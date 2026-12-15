import json
from datetime import datetime, timezone

from typer.testing import CliRunner

from kp.cli import app
from kp.schema import Response
from tests.test_schema import OPEN_RUBRIC, item
from tests.test_validate import write_jsonl

NOW = datetime(2026, 12, 10, tzinfo=timezone.utc)


def setup(tmp_path):
    items = [
        item(id="biz-0001", gold={"value": 2200, "unit": "RWF"}),
        item(id="biz-0002", answer_type="open", task_type="advice", gold={}, rubric=OPEN_RUBRIC),
    ]
    write_jsonl(tmp_path / "data" / "public" / "items.jsonl", items)
    rows = []
    for model, num, essay in [("m-good", "Igisubizo: 2,200", "Igisubizo cyiza"), ("m-bad", "Igisubizo: 2,000", "Not Kinyarwanda")]:
        for iid, text in [("biz-0001", num), ("biz-0002", essay)]:
            rows.append(Response(run_id="r1", item_id=iid, provider="p", model=model, request_hash=f"{model}{iid}",
                                 output_text=text, status="ok", timestamp=NOW).model_dump(mode="json"))
    rows.append(Response(run_id="r1", item_id="biz-0001", provider="p", model="m-down", request_hash="x",
                         status="failed", error="timeout", timestamp=NOW).model_dump(mode="json"))
    write_jsonl(tmp_path / "runs" / "r1" / "responses.jsonl", rows)
    return ["--run-id", "r1", "--runs-dir", str(tmp_path / "runs"), "--data-dir", str(tmp_path / "data")]


def scores(tmp_path):
    p = tmp_path / "runs" / "r1" / "scores.jsonl"
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()]


def test_score_grade_report_flow(tmp_path):
    args, runner = setup(tmp_path), CliRunner()
    r = runner.invoke(app, ["score", *args])
    assert r.exit_code == 0 and "1 correct, 1 wrong" in r.stdout

    # grade both open answers: 2+1 points for one, 0+0 with a tag for the other
    answers = "\n".join(["2", "1", "", "", "0", "0", "language_switch", "switched to English"]) + "\n"
    r = runner.invoke(app, ["grade", *args], input=answers)
    assert r.exit_code == 0, r.stdout
    assert "m-good" not in r.stdout and "m-bad" not in r.stdout          # blind
    human = [s for s in scores(tmp_path) if s["method"] == "human_rubric"]
    assert len(human) == 2 and sorted(s["points"] for s in human) == [0, 3]

    # re-scoring keeps human grades
    runner.invoke(app, ["score", *args])
    assert len([s for s in scores(tmp_path) if s["method"] == "human_rubric"]) == 2

    r = runner.invoke(app, ["report", *args])
    assert r.exit_code == 0
    assert "| m-down | 0/2 |" in r.stdout and "incomplete" in r.stdout
    assert "expected 2,200, got 2,000" in r.stdout
    assert "Overall" not in r.stdout                       # no combined score
    assert "| m-good | 2/2 | 1/1 (100%) |" in r.stdout and "| m-bad | 2/2 | 0/1 (0%) |" in r.stdout
    assert (tmp_path / "runs" / "r1" / "report.md").exists()


def test_grade_can_quit_and_resume(tmp_path):
    args, runner = setup(tmp_path), CliRunner()
    runner.invoke(app, ["score", *args])
    r = runner.invoke(app, ["grade", *args], input="2\n1\n\n\nq\n")
    assert "Stopped" in r.stdout
    assert len([s for s in scores(tmp_path) if s["method"] == "human_rubric"]) == 1
    r = runner.invoke(app, ["grade", *args], input="1\n1\n\n\n")
    assert "1 open answers to grade" in r.stdout
