"""Response cache: every model answer is stored once, keyed by a hash of the request."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path


def request_hash(provider: str, model: str, system: str, prompt: str, params: dict) -> str:
    payload = json.dumps([provider, model, system, prompt, params], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class Cache:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS responses (hash TEXT PRIMARY KEY, record TEXT NOT NULL)")

    def get(self, key: str) -> dict | None:
        row = self.db.execute("SELECT record FROM responses WHERE hash = ?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, key: str, record: dict) -> None:
        self.db.execute("INSERT OR REPLACE INTO responses VALUES (?, ?)", (key, json.dumps(record, ensure_ascii=False)))
        self.db.commit()

    def close(self) -> None:
        self.db.close()
