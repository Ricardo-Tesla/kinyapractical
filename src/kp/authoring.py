"""Helpers for writing new items: next free ID and saving a validated item."""

from __future__ import annotations

import json
import re
from pathlib import Path

from kp.schema import TOPIC_PREFIX, Item, Split, Topic


def existing_ids(data_dir: Path) -> set[str]:
    """Every id found in any JSONL file under data_dir (public and hidden), valid or not."""
    ids: set[str] = set()
    for path in data_dir.glob("*/*.jsonl"):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                value = json.loads(line).get("id")
            except (json.JSONDecodeError, AttributeError):
                continue
            if isinstance(value, str):
                ids.add(value)
    return ids


def next_id(data_dir: Path, topic: Topic) -> str:
    """Next unused id for a topic, counting across public and hidden so ids never collide."""
    prefix = TOPIC_PREFIX[topic]
    pattern = re.compile(rf"^{prefix}-(\d{{4}})$")
    numbers = [int(m.group(1)) for i in existing_ids(data_dir) if (m := pattern.match(i))]
    return f"{prefix}-{max(numbers, default=0) + 1:04d}"


def item_file(data_dir: Path, split: Split) -> Path:
    return data_dir / split.value / "items.jsonl"


def append_item(data_dir: Path, item: Item) -> Path:
    """Append one validated item as a JSON line, keeping Kinyarwanda characters readable."""
    if item.id in existing_ids(data_dir):
        raise ValueError(f"id {item.id} already exists")
    path = item_file(data_dir, item.split)
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(item.model_dump(mode="json", exclude_none=True), ensure_ascii=False)
    with path.open("a", encoding="utf-8") as f:
        f.write(line + "\n")
    return path
