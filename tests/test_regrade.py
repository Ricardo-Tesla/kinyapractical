import json
from datetime import datetime, timezone

import pytest
from typer.testing import CliRunner

from kp.cli import app
from kp.schema import Score
from kp.scoring.human import agreement, cohen_kappa, pick_regrade
from tests.test_grade_report import setup

NOW = datetime(2026, 12, 16, tzinfo=timezone.utc)


def human(item_id, model, criteria):
    return Score(item_id=item_id, model=model, method="human_rubric", points=sum(criteria.values()),
                 max_points=5, criteria=criteria, grader="richard", graded_at=NOW)


def test_pick_regrade_is_fixed_and_sized():
    first = [human(f"biz-{i:04d}", m, {"a": 1}) for i in range(1, 21) for m in ("m1", "m2")]   # 40 answers
    sample = pick_regrade(first, 0.1)
    assert len(sample) == 4
    assert sample == pick_regrade(list(reversed(first)), 0.1)      # same sample whatever the order
    assert pick_regrade(first, 0.1, seed=12) != sample              # another seed, another sample
    assert len(pick_regrade(first[:3], 0.1)) == 1                   # always at least one
    with pytest.raises(ValueError):
        pick_regrade(first, 0)


def test_cohen_kappa_known_values():
    assert cohen_kappa([(1, 1), (0, 0), (1, 1), (0, 0)]) == 1.0
    # observed 0.5, expected 0.5 -> 0
    assert cohen_kappa([(1, 1), (1, 0), (0, 1), (0, 0)]) == 0.0
    assert cohen_kappa([(1, 1), (1, 1)]) is None                     # one value only: undefined
    assert cohen_kappa([]) is None


def test_agreement_compares_matching_answers_only():
    first = [human("biz-0001", "m1", {"a": 1, "b": 1, "c": 0}), human("biz-0002", "m1", {"a": 1, "b": 0, "c": 0})]
    second = [human("biz-0001", "m1", {"a": 1, "b": 0, "c": 0}),   # one criterion differs, total differs by 1
              human("biz-0009", "m1", {"a": 1, "b": 1, "c": 1})]   # never graded first: ignored
    a = agreement(first, second)
    assert (a.answers, a.criteria, a.criteria_same, a.within_one) == (1, 3, 2, 1)
    assert a.mean_abs_diff == 1.0
    assert round(a.criteria_rate, 3) == 0.667


def test_regrade_command_and_report(tmp_path):
    args, runner = setup(tmp_path), CliRunner()
    runner.invoke(app, ["score", *args])
    # first grading of both open answers (OPEN_RUBRIC: 2 criteria), no tags, no note
    r = runner.invoke(app, ["grade", *args], input="2\n1\n\n\n2\n1\n\n\n")
    assert r.exit_code == 0, r.stdout

    r = runner.invoke(app, ["regrade", *args, "--fraction", "0.5"], input="2\n0\n\n\n")
    assert r.exit_code == 0, r.stdout
    assert "Sample: 1 of 2" in r.stdout and "Agreement on 1 answers" in r.stdout
    regrades = (tmp_path / "runs" / "r1" / "regrades.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(regrades) == 1 and json.loads(regrades[0])["points"] == 2

    # second session: nothing left, results untouched
    r = runner.invoke(app, ["regrade", *args, "--fraction", "0.5"])
    assert "0 left to regrade" in r.stdout
    scores = (tmp_path / "runs" / "r1" / "scores.jsonl").read_text(encoding="utf-8")
    assert scores.count("human_rubric") == 2

    r = runner.invoke(app, ["report", *args])
    assert r.exit_code == 0, r.stdout
    assert "## Grading consistency" in r.stdout and "1/2 (50%)" in r.stdout
    csv_rows = (tmp_path / "runs" / "r1" / "results.csv").read_text(encoding="utf-8").splitlines()
    assert csv_rows[0].startswith("model,answered") and len(csv_rows) == 4   # header + 3 models


def test_regrade_needs_first_grades(tmp_path):
    args, runner = setup(tmp_path), CliRunner()
    r = runner.invoke(app, ["regrade", *args])
    assert r.exit_code == 1 and "No graded open answers yet" in r.stdout


def test_reproduce_rebuilds_reports_and_catches_changed_scores(tmp_path):
    args, runner = setup(tmp_path), CliRunner()
    runner.invoke(app, ["score", *args])
    dirs = ["--runs-dir", str(tmp_path / "runs"), "--data-dir", str(tmp_path / "data")]
    r = runner.invoke(app, ["reproduce", *dirs])
    assert r.exit_code == 0, r.stdout
    assert "r1: report rebuilt, auto scores match" in r.stdout
    assert (tmp_path / "runs" / "r1" / "report.md").exists() and (tmp_path / "runs" / "r1" / "results.csv").exists()

    # tamper with a saved automatic score: reproduce must notice
    p = tmp_path / "runs" / "r1" / "scores.jsonl"
    rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()]
    for row in rows:
        if row["model"] == "m-bad" and row["method"] == "auto_exact":
            row["points"] = 1
    p.write_text("".join(json.dumps(x) + "\n" for x in rows), encoding="utf-8")
    r = runner.invoke(app, ["reproduce", *dirs])
    assert r.exit_code == 1 and "1 auto score(s) differ: biz-0001/m-bad" in r.stdout
