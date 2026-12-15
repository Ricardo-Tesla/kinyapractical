"""Turn scores into a results table and a list of failures."""

from __future__ import annotations

from collections import defaultdict

from kp.schema import AnswerType, Item, Response, ResponseStatus, Score, ScoreMethod


def build_report(run_id: str, items: dict[str, Item], responses: list[Response], scores: list[Score]) -> str:
    models = sorted({r.model for r in responses})
    answered = defaultdict(int)
    for r in responses:
        if r.status is ResponseStatus.ok:
            answered[r.model] += 1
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
    for m in models:
        ex = [by[(m, i)] for i, it in items.items() if it.answer_type is not AnswerType.open and (m, i) in by]
        op = [by[(m, i)] for i, it in items.items() if it.answer_type is AnswerType.open and (m, i) in by]
        ex_ok = sum(1 for s in ex if s.points >= s.max_points)
        op_pts, op_max = sum(s.points for s in op), sum(s.max_points for s in op)
        complete = len(ex) == n_exact and len(op) == n_open
        ex_cell = f"{ex_ok}/{n_exact} ({ex_ok / n_exact:.0%})" if n_exact else "-"
        if op_max:
            op_cell = f"{op_pts:g}/{op_max:g} ({op_pts / op_max:.0%})" + ("" if len(op) == n_open else f", {len(op)}/{n_open} graded")
        else:
            op_cell = f"not graded (0/{n_open})"
        sort_key = (complete, op_pts / op_max if op_max else -1, ex_ok)
        rows.append((sort_key, m, f"| {m} | {answered[m]}/{n_items} | {ex_cell} | {op_cell} | {'yes' if complete else 'incomplete'} |"))
    lines += [r[2] for r in sorted(rows, key=lambda r: (r[0], r[1]), reverse=True)]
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
    return "\n".join(lines) + "\n"
