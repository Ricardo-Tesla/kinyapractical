"""Blind human grading of open answers against the item's rubric."""

from __future__ import annotations

import random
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
