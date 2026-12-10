import json

import pytest

from kp.cache import Cache, request_hash
from kp.providers import Answer, ModelConfig, ProviderError, RateLimited, load_models
from kp.runner import run
from kp.schema import Item
from tests.test_schema import item

GROQ = ModelConfig(id="m1", provider="groq", model="x", key_env="K", rpm=60, trains_on_inputs=False)
OPEN = ModelConfig(id="m2", provider="openrouter", model="y", key_env="K", rpm=60, trains_on_inputs=True)


def items(n=3, split="public"):
    return [Item.model_validate(item(id=f"biz-{i:04d}", prompt_rw=f"ikibazo {i}", split=split)) for i in range(1, n + 1)]


class Fake:
    """Fake provider: answers, or raises a queued error, and counts calls."""
    def __init__(self, cfg, script=None):
        self.cfg, self.script, self.calls = cfg, list(script or []), 0

    def ask(self, system, prompt, params):
        self.calls += 1
        if self.script:
            nxt = self.script.pop(0)
            if isinstance(nxt, Exception):
                raise nxt
        return Answer(text=f"Igisubizo: {prompt}", latency_ms=5, tokens_in=10, tokens_out=3)


def go(tmp_path, its, models, fakes, **kw):
    cache = Cache(tmp_path / "c.sqlite")
    res = run(its, models, "r1", tmp_path / "runs", cache, "sys",
              make_provider=lambda cfg: fakes[cfg.id], sleep=lambda s: None, log=lambda m: None, **kw)
    lines = [json.loads(l) for l in res.responses_path.read_text(encoding="utf-8").splitlines()]
    return res, lines, cache


def test_all_answered_and_saved(tmp_path):
    fake = Fake(GROQ)
    res, lines, _ = go(tmp_path, items(), [GROQ], {"m1": fake})
    assert fake.calls == 3 and len(lines) == 3
    assert all(l["status"] == "ok" and l["params"]["temperature"] == 0 for l in lines)
    assert (tmp_path / "runs" / "r1" / "meta.json").exists()


def test_second_run_uses_cache(tmp_path):
    go(tmp_path, items(), [GROQ], {"m1": Fake(GROQ)})[2].close()
    fake = Fake(GROQ)
    res, lines, _ = go(tmp_path, items(), [GROQ], {"m1": fake})
    assert fake.calls == 0 and res.summaries[0].cached == 3 and len(lines) == 3


def test_rate_limit_stops_model_then_resume_finishes(tmp_path):
    limited = Fake(GROQ, script=[None, RateLimited("daily"), RateLimited("daily"), RateLimited("daily"), RateLimited("daily")])
    res, lines, cache = go(tmp_path, items(), [GROQ], {"m1": limited}, max_retries=3)
    s = res.summaries[0]
    assert s.called == 1 and s.failed == 1 and "again later" in s.stopped_reason
    assert limited.calls == 5  # 1 ok + 4 attempts on item 2; item 3 skipped
    cache.close()
    fresh = Fake(GROQ)
    res2, lines2, _ = go(tmp_path, items(), [GROQ], {"m1": fresh})
    assert fresh.calls == 2 and res2.summaries[0].cached == 1
    assert all(l["status"] == "ok" for l in lines2)


def test_missing_key_stops_model_but_others_continue(tmp_path):
    bad = Fake(OPEN, script=[ProviderError("K is empty in .env")])
    good = Fake(GROQ)
    res, lines, _ = go(tmp_path, items(), [OPEN, GROQ], {"m2": bad, "m1": good})
    assert bad.calls == 1 and good.calls == 3
    assert res.summaries[0].stopped_reason


def test_other_errors_skip_one_item_only(tmp_path):
    flaky = Fake(GROQ, script=[ProviderError("HTTP 500: oops")])
    res, lines, _ = go(tmp_path, items(), [GROQ], {"m1": flaky})
    assert res.summaries[0].called == 2 and res.summaries[0].failed == 1 and not res.summaries[0].stopped_reason


def test_hidden_set_blocked_for_training_providers(tmp_path):
    with pytest.raises(ValueError, match="hidden"):
        go(tmp_path, items(split="hidden"), [OPEN], {"m2": Fake(OPEN)})


def test_hash_changes_with_prompt_and_model():
    a = request_hash("groq", "x", "s", "p", {"t": 0})
    assert a == request_hash("groq", "x", "s", "p", {"t": 0})
    assert a != request_hash("groq", "x", "s", "p2", {"t": 0})
    assert a != request_hash("groq", "y", "s", "p", {"t": 0})


def test_shipped_model_config_loads():
    from pathlib import Path
    models = load_models(Path("config/models.yaml"))
    assert models and all(m.provider in {"groq", "google", "openrouter", "github", "ollama"} for m in models)


def _provider_with(handler, key="k"):
    import httpx
    from kp.providers import Provider
    cfg = ModelConfig(id="t", provider="groq", model="x", key_env="TEST_KEY")
    import os
    if key is None:
        os.environ.pop("TEST_KEY", None)
    else:
        os.environ["TEST_KEY"] = key
    return Provider(cfg, client=httpx.Client(transport=httpx.MockTransport(handler)))


def test_provider_parses_openai_format():
    import httpx
    def handler(req):
        assert req.headers["authorization"] == "Bearer k"
        assert json.loads(req.content)["messages"][1]["content"] == "p"
        return httpx.Response(200, json={"model": "x-1", "choices": [{"message": {"content": "Igisubizo: 5"}}],
                                         "usage": {"prompt_tokens": 7, "completion_tokens": 2}})
    a = _provider_with(handler).ask("s", "p", {})
    assert a.text == "Igisubizo: 5" and a.tokens_in == 7 and a.model_version == "x-1"


def test_provider_maps_errors():
    import httpx
    with pytest.raises(RateLimited):
        _provider_with(lambda r: httpx.Response(429, text="slow down")).ask("s", "p", {})
    with pytest.raises(ProviderError, match="HTTP 404"):
        _provider_with(lambda r: httpx.Response(404, text="no model")).ask("s", "p", {})
    with pytest.raises(ProviderError, match="empty in .env"):
        _provider_with(lambda r: httpx.Response(200), key=None).ask("s", "p", {})


def test_available_models_parses_each_format():
    import httpx, os
    from kp.providers import available_models
    os.environ["TEST_KEY"] = "k"
    def client(payload):
        return httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=payload)))
    groq = ModelConfig(id="a", provider="groq", model="x", key_env="TEST_KEY")
    google = ModelConfig(id="b", provider="google", model="x", key_env="TEST_KEY")
    orouter = ModelConfig(id="c", provider="openrouter", model="x", key_env="TEST_KEY")
    gh = ModelConfig(id="d", provider="github", model="x", key_env="TEST_KEY")
    assert available_models(groq, client({"data": [{"id": "b-model"}, {"id": "a-model"}]})) == ["a-model", "b-model"]
    assert available_models(google, client({"data": [{"id": "models/gemini-x"}]})) == ["gemini-x"]
    assert available_models(orouter, client({"data": [{"id": "m:free"}, {"id": "paid"}]})) == ["m:free"]
    assert available_models(gh, client([{"id": "openai/gpt-4.1"}])) == ["openai/gpt-4.1"]


def test_separate_model_runs_share_one_run_id(tmp_path):
    go(tmp_path, items(), [GROQ], {"m1": Fake(GROQ)})[2].close()
    res, lines, _ = go(tmp_path, items(), [OPEN], {"m2": Fake(OPEN)})
    assert sorted({l["model"] for l in lines}) == ["m1", "m2"] and len(lines) == 6
    meta = json.loads((tmp_path / "runs" / "r1" / "meta.json").read_text())
    assert meta["models"] == ["m1", "m2"]


def test_busy_503_is_treated_like_a_limit():
    import httpx
    with pytest.raises(RateLimited):
        _provider_with(lambda r: httpx.Response(503, text="high demand")).ask("s", "p", {})


def test_local_models_get_a_longer_timeout():
    from kp.providers import Provider
    assert Provider(ModelConfig(id="o", provider="ollama", model="g")).timeout is None  # resolved at call time
