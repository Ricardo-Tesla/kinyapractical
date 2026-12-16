"""Build the folder that is uploaded to Hugging Face: the public questions and a dataset card.

Only data/public is read. The hidden set is never touched, and any item marked hidden stops the export.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from kp.dataset import load_file
from kp.schema import AnswerType, Item, Split

CARD_HEADER = """---
pretty_name: KinyaPractical
language:
- rw
license: cc-by-4.0
task_categories:
- question-answering
- text-generation
tags:
- kinyarwanda
- benchmark
- evaluation
- africa
- llm-evaluation
size_categories:
- n<1K
configs:
- config_name: default
  data_files:
  - split: test
    path: data/test.jsonl
---

"""

ANSWER_LABELS = {
    AnswerType.exact_number: "Exact number",
    AnswerType.exact_text: "Exact text (time, date, short fact)",
    AnswerType.choice: "Multiple choice",
    AnswerType.open: "Open, graded with a rubric",
}


class ExportError(Exception):
    pass


def public_items(data_dir: Path) -> list[Item]:
    path = data_dir / "public" / "items.jsonl"
    if not path.exists():
        raise ExportError(f"{path.as_posix()} not found")
    items, issues = load_file(path, Split.public)
    if issues:
        raise ExportError("fix these first (kp validate):\n" + "\n".join(str(i) for i in issues))
    leaked = [i.id for i in items if i.split is not Split.public]
    if leaked:
        raise ExportError(f"hidden items found in the public file, export stopped: {', '.join(leaked)}")
    return items


def stats_table(items: list[Item]) -> str:
    topics = sorted({i.topic.value for i in items})
    count = Counter((i.answer_type, i.topic.value) for i in items)
    head = "| Answer type | " + " | ".join(topics) + " | Total |"
    lines = [f"{len(items)} public questions in this release.", "", head, "|---|" + "---|" * (len(topics) + 1)]
    for at in AnswerType:
        row = [count[(at, t)] for t in topics]
        if sum(row):
            lines.append(f"| {ANSWER_LABELS[at]} | " + " | ".join(map(str, row)) + f" | {sum(row)} |")
    totals = [sum(1 for i in items if i.topic.value == t) for t in topics]
    lines.append("| **Total** | " + " | ".join(map(str, totals)) + f" | {len(items)} |")
    return "\n".join(lines)


def build_card(datasheet: str, items: list[Item]) -> str:
    start, end = "<!-- stats:start -->", "<!-- stats:end -->"
    if start not in datasheet or end not in datasheet:
        raise ExportError("DATASHEET.md needs the <!-- stats:start --> and <!-- stats:end --> markers")
    before, rest = datasheet.split(start, 1)
    _, after = rest.split(end, 1)
    return CARD_HEADER + before + start + "\n" + stats_table(items) + "\n" + end + after


def export(data_dir: Path, datasheet: Path, out_dir: Path) -> list[Item]:
    items = public_items(data_dir)
    card = build_card(datasheet.read_text(encoding="utf-8"), items)
    (out_dir / "data").mkdir(parents=True, exist_ok=True)
    with (out_dir / "data" / "test.jsonl").open("w", encoding="utf-8") as f:
        for it in sorted(items, key=lambda i: i.id):
            f.write(json.dumps(it.model_dump(mode="json", exclude_none=True), ensure_ascii=False) + "\n")
    (out_dir / "README.md").write_text(card, encoding="utf-8")
    return items
