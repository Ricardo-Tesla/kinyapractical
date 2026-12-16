"""Blind human grading of open answers against the item's rubric."""

from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from kp.schema import AnswerType, ErrorTag, Item, Response, ResponseStatus, Score, ScoreMethod

TAGS = [t.value for t in ErrorTag]


def to_grade(items: dict[str, Item], responses: list[Response], done: set[tuple[str, str]], seed: int = 7) -> list[Response]:
    """Open-item answers not graded yet, in a fixed shuffled order so models are mixed."""
    todo = [r for r in responses
            if r.status is ResponseStatus.ok and r.item_id in items
            and items[r.item_id].answer_type is AnswerType.open
            and (r.item_id, r.model) not in done]
    todo.sort(key=lambda r: (r.item_id, r.model))
    random.Random(seed).shuffle(todo)
    return todo


def grade_one(item: Item, response: Response, ask: Callable[[str], str], show: Callable[[str], None],
              grader: str) -> Score | None:
    """Ask for points per criterion. Returns None if the grader skips; raises KeyboardInterrupt to quit."""
    show("=" * 70)
    show(f"Item {item.id}  ({item.topic.value})")
    show(f"\nQUESTION (rw):\n{item.prompt_rw}\n\nQUESTION (en):\n{item.prompt_en}")
    if item.gold.reference:
        show(f"\nMODEL ANSWER (reference):\n{item.gold.reference}")
    if item.grading_notes:
        show(f"\nGRADING NOTES:\n{item.grading_notes}")
    show("\n" + "-" * 70 + "\nRESPONSE TO GRADE (model hidden):\n" + "-" * 70)
    show(response.output_text or "")
    show("-" * 70)

    criteria: dict[str, float] = {}
    for c in item.rubric:
        while True:
            raw = ask(f"{c.name} [0-{c.points}] {c.description}\n  points (s = skip answer, q = quit): ").strip().lower()
            if raw == "q":
                raise KeyboardInterrupt
            if raw == "s":
                return None
            try:
                val = float(raw)
            except ValueError:
                show("  type a number")
                continue
            if 0 <= val <= c.points:
                criteria[c.name] = val
                break
            show(f"  between 0 and {c.points}")

    tags: list[ErrorTag] = []
    while True:
        raw = ask(f"error tags, comma-separated (Enter for none) [{', '.join(TAGS)}]: ").strip()
        names = [t.strip() for t in raw.split(",") if t.strip()]
        bad = [n for n in names if n not in TAGS]
        if bad:
            show(f"  unknown tag(s): {', '.join(bad)}")
            continue
        tags = [ErrorTag(n) for n in names]
        break
    note = ask("short note (Enter to skip): ").strip() or None

    return Score(item_id=item.id, model=response.model, method=ScoreMethod.human_rubric,
                 points=sum(criteria.values()), max_points=item.max_points, criteria=criteria,
                 error_tags=tags, grader=grader, graded_at=datetime.now(timezone.utc), note=note)


# --- Second-pass grading: is the grading consistent? ---------------------------------

def pick_regrade(first_pass: list[Score], fraction: float, seed: int = 11) -> list[tuple[str, str]]:
    """A fixed random sample of already graded open answers, as (item_id, model) pairs.

    The same first-pass grades and seed always give the same sample, so a regrading
    session can be stopped and continued.
    """
    if not 0 < fraction <= 1:
        raise ValueError("fraction must be between 0 and 1, e.g. 0.1 for 10%")
    keys = sorted({(s.item_id, s.model) for s in first_pass})
    if not keys:
        return []
    n = max(1, round(len(keys) * fraction))
    return sorted(random.Random(seed).sample(keys, n))


@dataclass
class Agreement:
    answers: int            # answers graded twice
    criteria: int           # rubric criteria compared
    criteria_same: int      # criteria given the same points both times
    kappa: float | None     # Cohen's kappa over criterion points (None if it cannot be computed)
    mean_abs_diff: float    # average difference in total points per answer
    within_one: int         # answers whose two totals differ by at most 1 point

    @property
    def criteria_rate(self) -> float:
        return self.criteria_same / self.criteria if self.criteria else 0.0


def cohen_kappa(pairs: list[tuple[float, float]]) -> float | None:
    """Agreement between two gradings beyond what chance would give (1 = perfect, 0 = chance level)."""
    if not pairs:
        return None
    n = len(pairs)
    observed = sum(a == b for a, b in pairs) / n
    first, second = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    expected = sum(first[v] * second[v] for v in set(first) | set(second)) / (n * n)
    if expected >= 1:
        return None  # every grade was the same value: kappa is undefined
    return (observed - expected) / (1 - expected)


def agreement(first_pass: list[Score], second_pass: list[Score]) -> Agreement:
    """Compare two gradings of the same answers, criterion by criterion."""
    first = {(s.item_id, s.model): s for s in first_pass}
    pairs: list[tuple[float, float]] = []
    diffs: list[float] = []
    for s2 in second_pass:
        s1 = first.get((s2.item_id, s2.model))
        if s1 is None:
            continue
        diffs.append(abs(s1.points - s2.points))
        for name in sorted(set(s1.criteria) & set(s2.criteria)):
            pairs.append((s1.criteria[name], s2.criteria[name]))
    return Agreement(
        answers=len(diffs),
        criteria=len(pairs),
        criteria_same=sum(a == b for a, b in pairs),
        kappa=cohen_kappa(pairs),
        mean_abs_diff=sum(diffs) / len(diffs) if diffs else 0.0,
        within_one=sum(d <= 1 for d in diffs),
    )
