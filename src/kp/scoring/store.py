"""Read and write a run's responses and scores."""

from __future__ import annotations

import json
from pathlib import Path

from kp.schema import Response, Score, ScoreMethod


def load_responses(run_dir: Path) -> list[Response]:
    path = run_dir / "responses.jsonl"
    if not path.exists():
        raise FileNotFoundError(f"{path.as_posix()} not found - run `kp run` first")
    return [Response.model_validate_json(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def load_scores(run_dir: Path, name: str = "scores.jsonl") -> list[Score]:
    path = run_dir / name
    if not path.exists():
        return []
    return [Score.model_validate_json(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def save_scores(run_dir: Path, scores: list[Score], name: str = "scores.jsonl") -> None:
    scores = sorted(scores, key=lambda s: (s.model, s.item_id, s.method.value))
    with (run_dir / name).open("w", encoding="utf-8") as f:
        for s in scores:
            f.write(json.dumps(s.model_dump(mode="json"), ensure_ascii=False) + "\n")


def human_scores(scores: list[Score]) -> list[Score]:
    return [s for s in scores if s.method is ScoreMethod.human_rubric]


REGRADES = "regrades.jsonl"   # second-pass grades of a sample, used only to measure consistency
