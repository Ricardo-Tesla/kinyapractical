"""Load dataset files and report every problem with its file and line number."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from kp.schema import Item, Split


@dataclass(frozen=True)
class Issue:
    file: str
    line: int
    item_id: str | None
    message: str

    def __str__(self) -> str:
        where = f"{self.file}:{self.line}"
        who = f" [{self.item_id}]" if self.item_id else ""
        return f"{where}{who} {self.message}"


@dataclass
class ValidationReport:
    items: list[Item]
    issues: list[Issue]
    files: list[Path]

    @property
    def ok(self) -> bool:
        return not self.issues

    def counts(self) -> Counter:
        return Counter((i.split.value, i.topic.value) for i in self.items)


def _clean_error(err: ValidationError) -> list[str]:
    messages = []
    for e in err.errors():
        loc = ".".join(str(p) for p in e["loc"])
        msg = e["msg"].removeprefix("Value error, ")
        messages.append(f"{loc}: {msg}" if loc else msg)
    return messages


def load_file(path: Path, expected_split: Split | None = None) -> tuple[list[Item], list[Issue]]:
    """Parse one JSONL file. Blank lines are allowed and skipped."""
    items: list[Item] = []
    issues: list[Issue] = []
    name = path.as_posix()

    with path.open(encoding="utf-8") as f:
        for n, raw in enumerate(f, start=1):
            if not raw.strip():
                continue
            try:
                data = json.loads(raw)
            except json.JSONDecodeError as e:
                issues.append(Issue(name, n, None, f"not valid JSON: {e.msg}"))
                continue
            item_id = data.get("id") if isinstance(data, dict) else None
            try:
                item = Item.model_validate(data)
            except ValidationError as e:
                for m in _clean_error(e):
                    issues.append(Issue(name, n, item_id, m))
                continue
            if expected_split is not None and item.split is not expected_split:
                issues.append(Issue(name, n, item.id, f"split is '{item.split.value}' but the file is in the {expected_split.value} folder"))
                continue
            items.append(item)
    return items, issues


def validate_dataset(data_dir: Path) -> ValidationReport:
    """Validate every *.jsonl file in data/public and data/hidden, plus cross-file rules."""
    all_items: list[Item] = []
    issues: list[Issue] = []
    files: list[Path] = []
    first_seen: dict[str, str] = {}

    for split in (Split.public, Split.hidden):
        folder = data_dir / split.value
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.jsonl")):
            files.append(path)
            items, file_issues = load_file(path, expected_split=split)
            issues.extend(file_issues)
            for item in items:
                where = path.as_posix()
                if item.id in first_seen:
                    issues.append(Issue(where, 0, item.id, f"duplicate id (first seen in {first_seen[item.id]})"))
                    continue
                first_seen[item.id] = where
                all_items.append(item)

    return ValidationReport(items=all_items, issues=issues, files=files)
