"""Milestone 5/6: versions, AI review + repair loop, modify, geometry-locked reskins, batch, restore/duplicate/delete."""
import copy
import json
import time

import pytest
from fastapi.testclient import TestClient

from assetforge_engine import blender
from assetforge_engine import providers as prov_mod
from assetforge_engine.api import create_app
from assetforge_engine.variants import VARIANTS, reskin_plan

HAS_BLENDER = bool(blender.detect())
pytestmark = pytest.mark.skipif(not HAS_BLENDER, reason="Blender not installed")

LANTERN = {
    "name": "Test lantern", "category": "lantern", "design_notes": "Iron cage, glowing core.",
    "materials": [{"id": "iron", "preset": "iron", "color": "#555a60"}, {"id": "glow", "preset": "emissive", "color": "#ffb347"}],
    "parts": [
        {"op": "cylinder", "material": "iron", "params": {"radius": 0.2, "depth": 0.05, "segments": 16}, "location": [0, 0, 0.025]},
        {"op": "sphere", "material": "glow", "params": {"radius": 0.12, "segments": 16, "rings": 8}, "location": [0, 0, 0.2]},
    ],
}
FIXED = copy.deepcopy(LANTERN)
FIXED["parts"].append({"op": "torus", "material": "iron", "params": {"major_radius": 0.06, "minor_radius": 0.012}, "location": [0, 0, 0.36], "rotation": [90, 0, 0]})
FIXED["change_summary"] = "Added the missing hanging ring."
FIXED["change_type"] = "geometry"
BAD_REVIEW = {"verdict": "needs_repair", "summary": "Missing the hanging ring.", "scores": {k: 5 for k in ("shape", "proportions", "silhouette", "detail", "materials", "color", "style_consistency", "polish")},
              "issues": [{"severity": "high", "area": "top", "observation": "No hanging ring", "fix": "Add a torus ring above the body"}]}
GOOD_REVIEW = {**BAD_REVIEW, "verdict": "pass", "summary": "Reads well.", "issues": []}


class Fake(prov_mod.Provider):
    script: list = []
    calls: list = []

    def __init__(self, config=None):
        super().__init__(id="claude-code", name="Fake", kind="cli-subscription", capabilities=["text", "structured", "image-understanding"],
                         config=config or prov_mod.ProviderConfig())

    def problems(self):
        return []

    def structured(self, system, prompt, schema, cwd, timeout, cancel, images=None):
        Fake.calls.append({"prompt": prompt, "images": [str(i) for i in images or []]})
        return Fake.script.pop(0), {"duration_ms": 5}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    Fake.script, Fake.calls = [], []
    monkeypatch.setitem(prov_mod.PROVIDER_CLASSES, "claude-code", Fake)
    with TestClient(create_app(tmp_path)) as c:
        yield c


def wait(c, jid, t=240):
    end = time.time() + t
    while time.time() < end:
        j = c.get(f"/jobs/{jid}").json()
        if j["status"] in ("succeeded", "failed", "canceled"):
            return j
        time.sleep(0.2)
    raise AssertionError("timeout")


def make_chest(c, quality="Fast"):
    j = c.post("/jobs", json={"prompt": "stylized treasure chest", "style": "stylized", "quality": quality}).json()
    done = wait(c, j["id"])
    assert done["status"] == "succeeded", done
    return done["asset_id"]


def test_reskin_plan_changes_only_materials():
    from assetforge_engine.planner import RuleBasedPlanner
    plan = RuleBasedPlanner().plan("treasure chest", "stylized", "Roblox").plan
    for v in VARIANTS:
        out = reskin_plan(plan, v)
        assert out["parts"] == plan["parts"]
        assert [m["id"] for m in out["materials"]] == [m["id"] for m in plan["materials"]]
        assert out["materials"] != plan["materials"]


def test_geometry_locked_reskins_preserve_mesh_and_uvs(client):
    aid = make_chest(client)
    jobs = client.post(f"/assets/{aid}/reskin", json={"variants": ["Gold", "Obsidian"], "quality": "Fast"}).json()
    src = client.get(f"/assets/{aid}").json()
    for j in jobs:
        done = wait(client, j["id"])
        assert done["status"] == "succeeded", done
        a = client.get(f"/assets/{done['asset_id']}").json()
        lock = next(c for c in a["report"]["checks"] if c["id"] == "geometry_locked")
        assert lock["status"] == "pass", lock
        assert a["report"]["stats"]["geometry_hash"] == src["report"]["stats"]["geometry_hash"]
        assert a["report"]["stats"]["uv_hash"] == src["report"]["stats"]["uv_hash"]
        assert a["parent_id"] == aid and a["variant"] in ("Gold", "Obsidian")
    assert {c["variant"] for c in client.get(f"/assets/{aid}").json()["children"]} == {"Gold", "Obsidian"}


def test_review_then_repair_creates_new_version(client):
    # plan -> review (fails) -> repair plan -> review (passes)
    Fake.script = [LANTERN, BAD_REVIEW, FIXED, GOOD_REVIEW]
    j = client.post("/jobs", json={"prompt": "hanging lantern", "style": "stylized", "provider": "claude-code", "quality": "Standard"}).json()
    done = wait(client, j["id"], 400)
    assert done["status"] == "succeeded", done
    assert done["stages"]["review"] == "done"
    a = client.get(f"/assets/{done['asset_id']}").json()
    assert a["current_version"] == 2
    kinds = [v["kind"] for v in a["versions"]]
    assert kinds == ["generate", "repair"]
    assert a["versions"][0]["review"]["verdict"] == "needs_repair" and a["versions"][1]["review"]["verdict"] == "pass"
    assert a["versions"][0]["geometry_hash"] != a["versions"][1]["geometry_hash"]
    review_calls = [c for c in Fake.calls if "# Renders attached" in c["prompt"]]
    assert len(review_calls) == 2 and all(any(p.endswith("three_quarter.png") for p in c["images"]) for c in review_calls)
    assert "Add a torus ring" in Fake.calls[2]["prompt"]  # repair prompt carries the review's fix


def test_modify_creates_version_and_restore(client):
    aid = make_chest(client)
    before = client.get(f"/assets/{aid}").json()
    spec = json.loads(json.dumps(LANTERN))
    spec.update({"change_summary": "Rebuilt as requested.", "change_type": "redesign"})
    Fake.script = [spec]
    j = client.post(f"/assets/{aid}/modify", json={"instruction": "turn it into a lantern", "provider": "claude-code", "quality": "Fast"}).json()
    done = wait(client, j["id"])
    assert done["status"] == "succeeded", done
    a = client.get(f"/assets/{aid}").json()
    assert a["current_version"] == 2 and a["versions"][1]["kind"] == "modify" and "redesign" in a["versions"][1]["change_summary"]
    assert "Current model plan" in Fake.calls[0]["prompt"] and "turn it into a lantern" in Fake.calls[0]["prompt"]
    r = client.post(f"/assets/{aid}/restore", json={"version": 1}).json()
    assert r["current_version"] == 1 and r["report"]["stats"]["geometry_hash"] == before["report"]["stats"]["geometry_hash"]


def test_status_feedback_tags_duplicate_delete(client):
    aid = make_chest(client)
    r = client.patch(f"/assets/{aid}", json={"status": "rejected", "feedback": "Too realistic", "tags": ["loot", " chest "], "collection": "Dungeon"}).json()
    assert r["status"] == "rejected" and r["feedback"] == "Too realistic" and r["tags"] == ["loot", "chest"] and r["collection"] == "Dungeon"
    dup = client.post(f"/assets/{aid}/duplicate").json()
    assert dup["id"] != aid and dup["parent_id"] == aid and client.get(dup["files"]["glb"]).content[:4] == b"glTF"
    assert client.delete(f"/assets/{dup['id']}").json()["deleted"] == dup["id"]
    assert client.get(f"/assets/{dup['id']}").status_code == 404


def test_batch_queues_each_prompt_and_reports_errors(client):
    r = client.post("/batch", json={"prompts": ["wooden crate", "a dragon", "small barrel"], "style": "lowpoly", "quality": "Fast", "collection": "Props"}).json()
    assert len(r["jobs"]) == 2 and r["errors"][0]["index"] == 1
    for j in r["jobs"]:
        done = wait(client, j["id"])
        assert done["status"] == "succeeded"
        assert client.get(f"/assets/{done['asset_id']}").json()["collection"] == "Props"


def test_asset_settings_constraints_are_enforced(client):
    j = client.post("/jobs", json={"prompt": "wooden crate", "style": "stylized", "quality": "Fast", "triangles": 500, "materials": 2, "size": [0.5, 0.5, 0.5]}).json()
    done = wait(client, j["id"])
    a = client.get(f"/assets/{done['asset_id']}").json()
    checks = {c["id"]: c for c in a["report"]["checks"]}
    assert checks["size_fit"]["status"] == "pass" and max(a["report"]["stats"]["dimensions"]) <= 0.501
    assert checks["style_budget"]["status"] == "warn"  # 4.5k tris > 500 budget: reported, not hidden
    assert checks["material_budget"]["status"] == "warn"  # crate uses more than 2 materials
    assert client.post("/jobs", json={"prompt": "crate", "style": "stylized", "size": [0, 1, 1]}).status_code == 422
