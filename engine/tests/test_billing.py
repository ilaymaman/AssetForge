"""Billing ledger: provider-reported tokens/costs per AI call, per generation, per provider and per day."""
import json
import threading
import time

import pytest
from fastapi.testclient import TestClient

from assetforge_engine import ai, billing, blender
from assetforge_engine import providers as prov_mod
from assetforge_engine.api import create_app
from assetforge_engine.db import Database

from test_ai import GOOD, _wait

HAS_BLENDER = bool(blender.detect())


def test_normalize_uses_only_provider_reported_numbers():
    c = billing.normalize("claude-code", {"total_cost_usd": 0.0421, "duration_ms": 1200, "model": "claude-sonnet",
                                          "usage": {"input_tokens": 10, "output_tokens": 900, "cache_read_input_tokens": 5000, "cache_creation_input_tokens": 300}})
    assert (c["input_tokens"], c["output_tokens"], c["cached_tokens"], c["cost_usd"], c["cost_kind"]) == (10, 900, 5300, 0.0421, "api_equivalent")
    o = billing.normalize("openrouter", {"usage": {"prompt_tokens": 1200, "completion_tokens": 800, "cost": 0.0031, "prompt_tokens_details": {"cached_tokens": 100}}})
    assert (o["input_tokens"], o["output_tokens"], o["cached_tokens"], o["cost_usd"], o["cost_kind"]) == (1200, 800, 100, 0.0031, "billed")
    assert billing.normalize("openrouter", {"usage": {"prompt_tokens": 5}})["cost_kind"] == "unreported"  # never guessed
    l = billing.normalize("ollama", {"usage": {"input_tokens": 50, "output_tokens": 60}})
    assert (l["cost_usd"], l["cost_kind"], l["input_tokens"]) == (0.0, "free", 50)
    x = billing.normalize("codex", {"usage": {"input_tokens": 3000, "cached_input_tokens": 1000, "output_tokens": 400}})
    assert (x["input_tokens"], x["output_tokens"], x["cached_tokens"], x["cost_usd"], x["cost_kind"]) == (3000, 400, 1000, None, "subscription")
    g = billing.normalize("gemini", {"usage": {"models": {"gemini-2.5-pro": {"tokens": {"prompt": 700, "candidates": 90, "cached": 10, "total": 800}}}}})
    assert (g["input_tokens"], g["output_tokens"], g["cached_tokens"]) == (700, 90, 10)
    assert billing.normalize("antigravity", {})["input_tokens"] == 0


def test_codex_reports_token_usage_from_json_events(tmp_path, monkeypatch):
    events = "\n".join(json.dumps(e) for e in [{"type": "thread.started"}, {"type": "turn.completed", "usage": {"input_tokens": 2400, "cached_input_tokens": 600, "output_tokens": 350}}])
    seen = {}

    def run(cmd, stdin, cwd, timeout, cancel):
        seen["cmd"] = cmd
        (tmp_path / "codex_last_message.json").write_text('{"ok": true}', encoding="utf-8")
        return 0, events, ""
    monkeypatch.setattr(prov_mod, "run_process", run)
    p = prov_mod.CodexCliProvider()
    monkeypatch.setattr(p, "exe", lambda: "codex")
    data, meta = p.structured("sys", "prompt", {"type": "object"}, tmp_path, 10, threading.Event())
    assert data == {"ok": True} and "--json" in seen["cmd"]
    assert meta["usage"] == {"input_tokens": 2400, "cached_input_tokens": 600, "output_tokens": 350}


class PricedProvider(prov_mod.Provider):
    script: list = []

    def __init__(self, config=None):
        super().__init__(id="claude-code", name="Fake Claude", kind="cli-subscription", config=config or prov_mod.ProviderConfig(model="sonnet"))

    def problems(self):
        return []

    def structured(self, system, prompt, schema, cwd, timeout, cancel, images=None):
        step = PricedProvider.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step, {"duration_ms": 1500, "total_cost_usd": 0.0125, "model": "claude-sonnet-x",
                      "usage": {"input_tokens": 1000, "output_tokens": 2000, "cache_read_input_tokens": 300}}


def test_planner_records_every_call_including_failures(tmp_path):
    rows = []
    p = ai.AIPlanner(PricedProvider(), max_attempts=2)
    p.on_usage = lambda pid, purpose, meta, **kw: rows.append(billing.normalize(pid, meta) | {"purpose": purpose, **kw})
    PricedProvider.script = [ai.ProviderError("rate limited"), GOOD]
    with pytest.raises(ai.ProviderError):
        p.plan("a lantern", "stylized", "Roblox", tmp_path, threading.Event(), lambda *_: None)
    PricedProvider.script = [GOOD]
    p.plan("a lantern", "stylized", "Roblox", tmp_path, threading.Event(), lambda *_: None)
    assert [r["ok"] if "ok" in r else True for r in rows] == [False, True]
    assert rows[1]["purpose"] == "plan" and rows[1]["cost_usd"] == 0.0125 and rows[1]["output_tokens"] == 2000


def test_summary_series_per_provider_and_day(tmp_path):
    db = Database(tmp_path / "t.db")
    now = time.time()
    for days_ago, pid, meta in [(0, "openrouter", {"usage": {"prompt_tokens": 100, "completion_tokens": 50, "cost": 0.01}}),
                                (0, "openrouter", {"usage": {"prompt_tokens": 100, "completion_tokens": 50, "cost": 0.02}}),
                                (2, "claude-code", {"total_cost_usd": 0.5, "usage": {"input_tokens": 10, "output_tokens": 20}}),
                                (40, "claude-code", {"total_cost_usd": 9.0})]:
        r = billing.record(db, pid, "plan", meta)
        db.execute("UPDATE ai_usage SET ts=? WHERE id=?", (now - days_ago * 86400, r["id"]))
    s = billing.summary(db, 30, now=now)
    assert len(s["dates"]) == 30 and s["totals"]["calls"] == 3 and s["all_time_calls"] == 4
    by = {p["provider"]: p for p in s["providers"]}
    assert by["openrouter"]["cost_usd"] == pytest.approx(0.03) and by["openrouter"]["billed_usd"] == pytest.approx(0.03)
    assert by["openrouter"]["daily"][-1] == {"date": s["dates"][-1], "cost_usd": pytest.approx(0.03), "tokens": 300, "calls": 2}
    assert by["claude-code"]["cost_usd"] == 0.5 and by["claude-code"]["billed_usd"] == 0  # API-equivalent, not billed
    assert by["claude-code"]["daily"][-3]["cost_usd"] == 0.5


@pytest.mark.skipif(not HAS_BLENDER, reason="Blender not installed")
def test_generation_billing_end_to_end(tmp_path, monkeypatch):
    monkeypatch.setitem(prov_mod.PROVIDER_CLASSES, "claude-code", PricedProvider)
    PricedProvider.script = [GOOD]
    with TestClient(create_app(tmp_path)) as c:
        job = c.post("/jobs", json={"prompt": "a hanging lantern", "style": "stylized", "provider": "claude-code", "quality": "Fast"}).json()
        done = _wait(c, job["id"])
        assert done["status"] == "succeeded", done
        u = c.get(f"/jobs/{job['id']}/usage").json()
        assert u["calls"] == 1 and u["cost_usd"] == 0.0125 and len(u["entries"]) == 1 and u["entries"][0]["cost_kind"] == "api_equivalent"
        gens = c.get("/billing/generations").json()
        assert gens[0]["id"] == job["id"] and gens[0]["asset_name"] and gens[0]["providers"] == ["claude-code"]
        assert gens[0]["entries"][0]["purpose"] == "plan" and gens[0]["entries"][0]["model"] == "claude-sonnet-x"
        a = c.get(f"/assets/{done['asset_id']}/usage").json()
        assert a["cost_usd"] == 0.0125 and a["output_tokens"] == 2000
        s = c.get("/billing/summary?days=7").json()
        assert s["totals"]["cost_usd"] == 0.0125 and s["providers"][0]["generations"] == 1
        # rule-based generations make no AI calls and cost nothing
        j2 = c.post("/jobs", json={"prompt": "crate", "style": "lowpoly", "quality": "Fast"}).json()
        _wait(c, j2["id"])
        assert c.get(f"/jobs/{j2['id']}/usage").json()["calls"] == 0
