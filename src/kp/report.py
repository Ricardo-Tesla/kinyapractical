"""Turn scores into a results table and a list of failures."""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from dataclasses import dataclass

from kp.schema import AnswerType, Item, Response, ResponseStatus, Score, ScoreMethod
from kp.scoring.human import agreement


@dataclass
class ModelSummary:
    model: str
    answered: int
    items: int
    exact_correct: int
    exact_scored: int
    exact_total: int
    open_points: float
    open_max: float
    open_graded: int
    open_total: int

    @property
    def complete(self) -> bool:
        return self.exact_scored == self.exact_total and self.open_graded == self.open_total

    @property
    def sort_key(self) -> tuple:
        return (self.complete, self.open_points / self.open_max if self.open_max else -1, self.exact_correct, self.model)


def summarise(items: dict[str, Item], responses: list[Response], scores: list[Score]) -> list[ModelSummary]:
    """One row per model, best first (sorted by the open-question score)."""
    answered = defaultdict(int)
    for r in responses:
        if r.status is ResponseStatus.ok:
            answered[r.model] += 1
    by = {(s.model, s.item_id): s for s in scores}
    exact_ids = [i for i, it in items.items() if it.answer_type is not AnswerType.open]
    open_ids = [i for i, it in items.items() if it.answer_type is AnswerType.open]
    rows = []
    for m in sorted({r.model for r in responses}):
        ex = [by[(m, i)] for i in exact_ids if (m, i) in by]
        op = [by[(m, i)] for i in open_ids if (m, i) in by]
        rows.append(ModelSummary(
            model=m, answered=answered[m], items=len(items),
            exact_correct=sum(1 for s in ex if s.points >= s.max_points), exact_scored=len(ex), exact_total=len(exact_ids),
            open_points=sum(s.points for s in op), open_max=sum(s.max_points for s in op),
            open_graded=len(op), open_total=len(open_ids)))
    return sorted(rows, key=lambda r: r.sort_key, reverse=True)


def results_csv(items: dict[str, Item], responses: list[Response], scores: list[Score]) -> str:
    """The results table as CSV, for spreadsheets and the dataset page."""
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(["model", "answered", "items", "exact_correct", "exact_total", "exact_pct",
                "open_points", "open_max", "open_pct", "open_graded", "open_total", "complete"])
    for r in summarise(items, responses, scores):
        w.writerow([r.model, r.answered, r.items, r.exact_correct, r.exact_total,
                    f"{r.exact_correct / r.exact_total:.4f}" if r.exact_total else "",
                    f"{r.open_points:g}", f"{r.open_max:g}",
                    f"{r.open_points / r.open_max:.4f}" if r.open_max else "",
                    r.open_graded, r.open_total, "yes" if r.complete else "no"])
    return out.getvalue()


def build_report(run_id: str, items: dict[str, Item], responses: list[Response], scores: list[Score],
                 regrades: list[Score] | None = None) -> str:
    models = sorted({r.model for r in responses})
    by = {(s.model, s.item_id): s for s in scores}
    n_items = len(items)
    n_exact = sum(1 for i in items.values() if i.answer_type is not AnswerType.open)
    n_open = n_items - n_exact

    lines = [f"# KinyaPractical results: {run_id}", "",
             f"{n_items} items: {n_exact} exact (scored automatically) and {n_open} open (graded by a native speaker "
             "against an English rubric, with model names hidden). The two scores are reported separately because they "
             "measure different skills; they are not combined into one number.", "",
             "| Model | Answered | Exact correct | Open (rubric) | Complete |", "|---|---|---|---|---|"]
    rows = []
    for r in summarise(items, responses, scores):
        ex_cell = f"{r.exact_correct}/{n_exact} ({r.exact_correct / n_exact:.0%})" if n_exact else "-"
        if r.open_max:
            op_cell = f"{r.open_points:g}/{r.open_max:g} ({r.open_points / r.open_max:.0%})" + (
                "" if r.open_graded == n_open else f", {r.open_graded}/{n_open} graded")
        else:
            op_cell = f"not graded (0/{n_open})"
        rows.append((r.sort_key, r.model,
                     f"| {r.model} | {r.answered}/{n_items} | {ex_cell} | {op_cell} | {'yes' if r.complete else 'incomplete'} |"))
    lines += [r[2] for r in rows]
    lines += ["", "Sorted by the open-question score, the part that best separates models. "
              "'incomplete' means some answers are missing or not graded yet.", ""]

    topics = sorted({i.topic.value for i in items.values()})
    lines += ["## Exact items by topic", "", "| Model | " + " | ".join(topics) + " |", "|---|" + "---|" * len(topics)]
    for m in models:
        cells = []
        for t in topics:
            ids = [i for i, it in items.items() if it.topic.value == t and it.answer_type is not AnswerType.open]
            got = [by[(m, i)] for i in ids if (m, i) in by]
            cells.append(f"{sum(1 for s in got if s.points >= s.max_points)}/{len(ids)}")
        lines.append(f"| {m} | " + " | ".join(cells) + " |")

    fails = [s for s in scores if s.method is ScoreMethod.auto_exact and s.points < s.max_points]
    lines += ["", "## Wrong exact answers", ""]
    if fails:
        lines += ["| Item | Model | What happened |", "|---|---|---|"]
        for s in sorted(fails, key=lambda s: (s.item_id, s.model)):
            lines.append(f"| {s.item_id} | {s.model} | {(s.note or '').replace('|', '/')} |")
    else:
        lines.append("None.")

    tags = defaultdict(int)
    for s in scores:
        for t in s.error_tags:
            tags[t.value] += 1
    if tags:
        lines += ["", "## Error tags", "", "| Tag | Count |", "|---|---|"]
        lines += [f"| {t} | {n} |" for t, n in sorted(tags.items(), key=lambda x: -x[1])]

    first = [s for s in scores if s.method is ScoreMethod.human_rubric]
    a = agreement(first, regrades or [])
    if a.answers:
        kappa = f"{a.kappa:.2f}" if a.kappa is not None else "n/a (every grade was the same)"
        lines += ["", "## Grading consistency", "",
                  f"A random sample of {a.answers} open answers was graded a second time, blind, without seeing the first grades.", "",
                  "| Measure | Value |", "|---|---|",
                  f"| Rubric criteria given the same points | {a.criteria_same}/{a.criteria} ({a.criteria_rate:.0%}) |",
                  f"| Cohen's kappa (criterion points) | {kappa} |",
                  f"| Average difference in total points per answer | {a.mean_abs_diff:.2f} |",
                  f"| Answers whose totals differ by 1 point or less | {a.within_one}/{a.answers} |", "",
                  "The results above use the first grades; the second grades only measure consistency."]
    return "\n".join(lines) + "\n"
