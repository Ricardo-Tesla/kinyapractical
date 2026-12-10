"""Send items to models, through the cache, respecting free-tier limits.

Only successful answers are cached. Failed and rate-limited calls are written to
the run's responses file but retried on the next run, so a run can be resumed
day after day with the same --run-id.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from kp.cache import Cache, request_hash
from kp.providers import ModelConfig, Provider, ProviderError, RateLimited
from kp.schema import Item, Response, ResponseStatus, Split

PARAMS = {"temperature": 0, "max_tokens": 1024}
SYSTEM_PROMPT_VERSION = "v1"


@dataclass
class ModelSummary:
    model: str
    cached: int = 0
    called: int = 0
    failed: int = 0
    stopped_reason: str | None = None


@dataclass
class RunResult:
    run_id: str
    summaries: list[ModelSummary] = field(default_factory=list)
    responses_path: Path | None = None


def check_hidden_allowed(items: list[Item], models: list[ModelConfig]) -> None:
    if any(i.split is Split.hidden for i in items):
        blocked = [m.id for m in models if m.trains_on_inputs]
        if blocked:
            raise ValueError("the hidden set cannot be sent to models that may train on inputs: " + ", ".join(blocked))


def run(
    items: list[Item],
    models: list[ModelConfig],
    run_id: str,
    runs_dir: Path,
    cache: Cache,
    system_prompt: str,
    make_provider: Callable[[ModelConfig], Provider] = Provider,
    sleep: Callable[[float], None] = time.sleep,
    max_retries: int = 3,
    log: Callable[[str], None] = print,
) -> RunResult:
    check_hidden_allowed(items, models)
    out_dir = runs_dir / run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict] = []
    result = RunResult(run_id=run_id)

    for cfg in models:
        summary = ModelSummary(model=cfg.id)
        result.summaries.append(summary)
        provider = make_provider(cfg)
        gap = 60.0 / max(cfg.rpm, 1)
        last_call = None

        for item in items:
            key = request_hash(cfg.provider, cfg.model, system_prompt, item.prompt_rw, PARAMS)
            cached = cache.get(key)
            if cached:
                summary.cached += 1
                records.append({**cached, "run_id": run_id})
                continue
            if summary.stopped_reason:
                continue

            answer, error, status = None, None, ResponseStatus.ok
            for attempt in range(max_retries + 1):
                if last_call is not None:
                    wait = gap - (time.monotonic() - last_call)
                    if wait > 0:
                        sleep(wait)
                last_call = time.monotonic()
                try:
                    answer = provider.ask(system_prompt, item.prompt_rw, PARAMS)
                    break
                except RateLimited as e:
                    status, error = ResponseStatus.rate_limited, f"rate limited: {e}"
                    if attempt < max_retries:
                        sleep(min(60.0, 10.0 * 2 ** attempt))
                except ProviderError as e:
                    status, error = ResponseStatus.failed, str(e)
                    break

            record = Response(
                run_id=run_id, item_id=item.id, provider=cfg.provider, model=cfg.id,
                model_version=answer.model_version if answer else None,
                params={**PARAMS, "model_name": cfg.model, "system_prompt": SYSTEM_PROMPT_VERSION},
                request_hash=key,
                output_text=answer.text if answer else None,
                latency_ms=answer.latency_ms if answer else None,
                tokens_in=answer.tokens_in if answer else None,
                tokens_out=answer.tokens_out if answer else None,
                status=ResponseStatus.ok if answer else status,
                error=None if answer else error,
                timestamp=datetime.now(timezone.utc),
            ).model_dump(mode="json")
            records.append(record)

            if answer:
                summary.called += 1
                cache.put(key, record)
                log(f"  {cfg.id:<22} {item.id:<10} ok ({record['latency_ms']} ms)")
            else:
                summary.failed += 1
                log(f"  {cfg.id:<22} {item.id:<10} {status.value}: {error[:120]}")
                if status is ResponseStatus.rate_limited:
                    summary.stopped_reason = "limit reached or service busy - run the same command again later"
                elif "is empty in .env" in error or "HTTP 401" in error or "HTTP 403" in error or "HTTP 404" in error:
                    summary.stopped_reason = error[:160]

    # Keep answers saved earlier in this run by models not included this time,
    # so fast and slow models can be run separately under the same --run-id.
    path = out_dir / "responses.jsonl"
    this_time = {m.id for m in models}
    kept: list[dict] = []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                old = json.loads(line)
                if old.get("model") not in this_time:
                    kept.append(old)
    records = kept + records
    with path.open("w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    meta_path = out_dir / "meta.json"
    earlier = json.loads(meta_path.read_text(encoding="utf-8")).get("models", []) if meta_path.exists() else []
    meta = {
        "run_id": run_id, "items": len(items),
        "models": sorted(set(earlier) | this_time),
        "params": PARAMS, "system_prompt": SYSTEM_PROMPT_VERSION,
        "dataset_version": sorted({i.version for i in items}),
        "finished_at": datetime.now(timezone.utc).isoformat(),
    }
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    result.responses_path = path
    return result
