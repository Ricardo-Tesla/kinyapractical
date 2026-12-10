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
             f"{n_items} items ({n_exact} exact, {n_open} open). Exact items are scored automatically; "
             "open items are graded by a native speaker against an English rubric, with model names hidden.", "",
             "| Model | Answered | Exact correct | Open (rubric) | Overall |", "|---|---|---|---|---|"]
    rows = []
    for m in models:
        ex = [by[(m, i)] for i, it in items.items() if it.answer_type is not AnswerType.open and (m, i) in by]
        op = [by[(m, i)] for i, it in items.items() if it.answer_type is AnswerType.open and (m, i) in by]
        ex_ok = sum(1 for s in ex if s.points >= s.max_points)
        op_pts, op_max = sum(s.points for s in op), sum(s.max_points for s in op)
        graded = len(ex) + len(op)
        overall = (ex_ok / n_exact if n_exact else 0) * (n_exact / n_items) + \
                  (op_pts / op_max if op_max else 0) * (n_open / n_items) if graded else 0
        complete = len(ex) == n_exact and len(op) == n_open
        rows.append((overall if complete else -1, m,
                     f"| {m} | {answered[m]}/{n_items} | {ex_ok}/{n_exact} | "
                     f"{f'{op_pts:g}/{op_max:g} ({op_pts / op_max:.0%})' if op_max else f'not graded (0/{n_open})'} | "
                     f"{f'{overall:.0%}' if complete else 'incomplete'} |"))
    lines += [r[2] for r in sorted(rows, key=lambda r: (-r[0], r[1]))]
    lines += ["", "Overall weights exact and open items by how many of each there are. "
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
