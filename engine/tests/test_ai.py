"""AI planner tests with a fake provider (never calls the real CLI)."""
import threading
import time

import pytest
from fastapi.testclient import TestClient

from assetforge_engine import ai, blender
from assetforge_engine import providers as prov_mod
from assetforge_engine.api import create_app

HAS_BLENDER = bool(blender.detect())

GOOD = {
    "name": "Test lantern", "category": "lantern", "design_notes": "Iron cage, glowing core.",
    "materials": [{"id": "iron", "preset": "iron", "color": "#555a60"}, {"id": "glow", "preset": "emissive", "color": "#ffb347"}],
    "parts": [
        {"op": "cylinder", "material": "iron", "params": {"radius": 0.2, "depth": 0.05, "segments": 16}, "location": [0, 0, 0.025]},
        {"op": "sphere", "material": "glow", "params": {"radius": 0.12, "segments": 16, "rings": 8}, "location": [0, 0, 0.2]},
        {"op": "box", "material": "iron", "params": {"size": [0.03, 0.03, 0.35]}, "location": [0.17, 0, 0.2], "array": {"type": "radial", "count": 4, "axis": "z"}},
        {"op": "torus", "material": "iron", "params": {"major_radius": 0.06, "minor_radius": 0.012}, "location": [0, 0, 0.42], "rotation": [90, 0, 0]},
    ],
}
BAD = {**GOOD, "parts": [{"op": "box", "material": "nope", "params": {"size": [1, 1, 99]}}]}


class FakeProvider(prov_mod.Provider):
    calls = []
    script = []

    def __init__(self, config=None):
        super().__init__(id="claude-code", name="Fake", kind="cli-subscription", config=config or prov_mod.ProviderConfig())

    def problems(self):
        return []

    def structured(self, system, prompt, schema, cwd, timeout, cancel, images=None):
        FakeProvider.calls.append(prompt)
        step = FakeProvider.script.pop(0)
        if step == "hang":
            while not cancel.wait(0.05):
                pass
            raise ai.ProviderCanceled("Canceled while waiting for the AI provider.")
        if isinstance(step, Exception):
            raise step
        return step, {"duration_ms": 10}


@pytest.fixture()
def fake(monkeypatch):
    FakeProvider.calls, FakeProvider.script = [], []
    monkeypatch.setitem(prov_mod.PROVIDER_CLASSES, "claude-code", FakeProvider)
    return FakeProvider


def test_planner_retries_with_validator_feedback(tmp_path, fake):
    fake.script = [BAD, GOOD]
    logs = []
    spec = ai.AIPlanner(FakeProvider(), max_attempts=3).plan("a hanging lantern", "stylized", "Roblox", tmp_path, threading.Event(), lambda l, m: logs.append(m))
    assert spec.category == "lantern" and len(spec.plan["parts"]) == 4
    assert len(fake.calls) == 2
    assert "rejected by the validator" in fake.calls[1] and "not a declared material" in fake.calls[1]
    assert any("Retrieved skills" in m for m in logs)
    assert "plan-fundamentals" in spec.skills


def test_planner_gives_up_after_max_attempts(tmp_path, fake):
    fake.script = [BAD, BAD]
    with pytest.raises(ai.ProviderError, match="after 2 attempts"):
        ai.AIPlanner(FakeProvider(), max_attempts=2).plan("x", "lowpoly", "Roblox", tmp_path, threading.Event(), lambda *_: None)


def test_prompt_contains_only_retrieved_skills(tmp_path, fake):
    fake.script = [GOOD]
    ai.AIPlanner(FakeProvider()).plan("stylized treasure chest", "stylized", "Roblox", tmp_path, threading.Event(), lambda *_: None)
    p = fake.calls[0]
    assert "Treasure chest" in p and "Potions and glass" not in p and "Low-poly modeling" not in p


def _wait(client, jid, timeout=120):
    end = time.time() + timeout
    while time.time() < end:
        j = client.get(f"/jobs/{jid}").json()
        if j["status"] in ("succeeded", "failed", "canceled"):
            return j
        time.sleep(0.1)
    raise AssertionError("timeout")


@pytest.mark.skipif(not HAS_BLENDER, reason="Blender not installed")
def test_provider_auth_failure_reported(tmp_path, fake):
    fake.script = [ai.ProviderError("Claude Code: OAuth session expired — run `claude` and sign in again.")]
    with TestClient(create_app(tmp_path)) as c:
        job = c.post("/jobs", json={"prompt": "a lantern", "style": "stylized", "provider": "claude-code"}).json()
        done = _wait(c, job["id"])
        assert done["status"] == "failed" and "sign in" in done["error"] and done["stages"]["plan"] == "failed"
        assert c.get("/assets").json() == []


@pytest.mark.skipif(not HAS_BLENDER, reason="Blender not installed")
def test_cancel_during_ai_planning(tmp_path, fake):
    fake.script = ["hang"]
    with TestClient(create_app(tmp_path)) as c:
        job = c.post("/jobs", json={"prompt": "a lantern", "style": "stylized", "provider": "claude-code"}).json()
        end = time.time() + 10
        while c.get(f"/jobs/{job['id']}").json()["stages"]["plan"] != "running" and time.time() < end:
            time.sleep(0.05)
        c.post(f"/jobs/{job['id']}/cancel")
        done = _wait(c, job["id"], 20)
        assert done["status"] == "canceled" and done["stages"]["plan"] == "canceled"


@pytest.mark.skipif(not HAS_BLENDER, reason="Blender not installed")
def test_ai_plan_builds_real_asset(tmp_path, fake):
    fake.script = [GOOD]
    with TestClient(create_app(tmp_path)) as c:
        job = c.post("/jobs", json={"prompt": "a hanging lantern", "style": "stylized", "provider": "claude-code"}).json()
        done = _wait(c, job["id"])
        assert done["status"] == "succeeded", done
        asset = c.get(f"/assets/{done['asset_id']}").json()
        assert asset["category"] == "lantern" and asset["report"]["stats"]["materials"] == 2
