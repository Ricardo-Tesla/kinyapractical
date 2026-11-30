"""Import a batch of draft items from a YAML or JSON file.

Drafts may leave out id (assigned automatically), split (default public),
version (default 0.1) and valid_as_of (default today). Every draft is
validated first; nothing is saved unless the whole batch is valid.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import yaml
from pydantic import ValidationError

from kp.authoring import append_item, existing_ids
from kp.schema import TOPIC_PREFIX, Item, Topic


def read_drafts(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    data = json.loads(text) if path.suffix.lower() == ".json" else yaml.safe_load(text)
    if isinstance(data, dict) and "items" in data:
        data = data["items"]
    if not isinstance(data, list) or not all(isinstance(d, dict) for d in data):
        raise ValueError("the file must contain a list of items (or a key 'items' holding that list)")
    return data


def prepare(drafts: list[dict], data_dir: Path) -> tuple[list[Item], list[str]]:
    """Fill defaults, assign ids, validate. Returns (items, problems)."""
    taken = existing_ids(data_dir)
    counters: dict[str, int] = {}
    items: list[Item] = []
    problems: list[str] = []

    for n, raw in enumerate(drafts, start=1):
        d = dict(raw)
        label = d.pop("draft", None) or f"draft {n}"
        d.setdefault("split", "public")
        d.setdefault("version", "0.1")
        d.setdefault("valid_as_of", date.today().isoformat())
        d.setdefault("rubric", [])

        if "id" not in d:
            try:
                prefix = TOPIC_PREFIX[Topic(d.get("topic"))]
            except ValueError:
                problems.append(f"{label}: unknown topic {d.get('topic')!r}")
                continue
            if prefix not in counters:
                nums = [int(i.split("-")[1]) for i in taken if i.startswith(prefix + "-") and i.split("-")[1].isdigit()]
                counters[prefix] = max(nums, default=0)
            counters[prefix] += 1
            d["id"] = f"{prefix}-{counters[prefix]:04d}"

        try:
            item = Item.model_validate(d)
        except ValidationError as e:
            for err in e.errors():
                loc = ".".join(str(p) for p in err["loc"])
                msg = err["msg"].removeprefix("Value error, ")
                problems.append(f"{label}: {loc + ': ' if loc else ''}{msg}")
            continue
        if item.id in taken or any(i.id == item.id for i in items):
            problems.append(f"{label}: id {item.id} already exists")
            continue
        items.append(item)

    return items, problems


def import_file(path: Path, data_dir: Path, dry_run: bool = False) -> tuple[list[Item], list[str]]:
    items, problems = prepare(read_drafts(path), data_dir)
    if problems or dry_run:
        return items, problems
    for item in items:
        append_item(data_dir, item)
    return items, problems
