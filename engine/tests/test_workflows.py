"""Milestone 7: workflow engine, agents and skill management."""
import copy
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from assetforge_engine import blender
from assetforge_engine import providers as prov_mod
from assetforge_engine.api import create_app
from assetforge_engine.workflows import templates, validate_graph

HAS_BLENDER = bool(blender.detect())
PLAN = {"name": "Lamp", "category": "lantern", "design_notes": "x",
        "materials": [{"id": "m", "preset": "iron", "color": "#555555"}],
        "parts": [{"op": "cylinder", "material": "m", "params": {"radius": 0.2, "depth": 0.1}, "location": [0, 0, 0.05]}]}
FIXED = {**copy.deepcopy(PLAN), "change_summary": "Added a ring", "change_type": "geometry"}
FIXED["parts"] = PLAN["parts"] + [{"op": "torus", "material": "m", "params": {"major_radius": 0.08, "minor_radius": 0.015}, "location": [0, 0, 0.2]}]
SC = {k: 6 for k in ("shape", "proportions", "silhouette", "detail", "materials", "color", "style_consistency", "polish")}
BAD = {"verdict": "needs_repair", "summary": "No ring", "scores": SC, "issues": [{"severity": "high", "area": "top", "observation": "no ring", "fix": "add a torus"}]}
GOOD = {"verdict": "pass", "summary": "ok", "scores": SC, "issues": []}


class Fake(prov_mod.Provider):
    calls: list = []
    script: list = []

    def __init__(self, config=None):
        super().__init__(id="claude-code", name="Fake", kind="cli-subscription", capabilities=["text", "structured", "image-understanding"],
                         config=config or prov_mod.ProviderConfig())

    def problems(self):
        return []

    def structured(self, system, prompt, schema, cwd, timeout, cancel, images=None):
        Fake.calls.append({"system": system, "prompt": prompt})
        return Fake.script.pop(0), {"duration_ms": 1}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    Fake.calls, Fake.script = [], []
    monkeypatch.setitem(prov_mod.PROVIDER_CLASSES, "claude-code", Fake)
    with TestClient(create_app(tmp_path)) as c:
        c.root = tmp_path
        yield c


def wait(c, jid, t=400, until=("succeeded", "failed", "canceled")):
    end = time.time() + t
    while time.time() < end:
        j = c.get(f"/jobs/{jid}").json()
        if j["status"] in until:
            return j
        time.sleep(0.25)
    raise AssertionError("timeout")


def create_from_template(c, name):
    t = next(t for t in c.get("/workflow-templates").json() if t["name"] == name)
    return c.post("/workflows", json={"name": t["name"], "description": t["description"], "graph": t["graph"]}).json()


# ------------------------------------------------------------------ validation
def test_templates_valid_and_documented():
    ts = templates()
    assert len(ts) == 15
    for t in ts:
        assert validate_graph(t["graph"]) == [], t["name"]
        assert t["description"] and t["requires"]


def test_validation_rejects_bad_graphs():
    g = templates()[3]["graph"]
    cyc = copy.deepcopy(g)
    cyc["edges"].append({"id": "x", "source": "export", "target": "prompt"})
    assert any("cycle" in e or "port" in e for e in validate_graph(cyc))
    bad_type = copy.deepcopy(g)
    bad_type["edges"][0] = {"id": "e0", "source": "prompt", "sourceHandle": "text", "target": "build", "targetHandle": "spec"}
    errs = validate_graph(bad_type)
    assert any("cannot connect text to spec" in e for e in errs) and any("not connected" in e for e in errs)
    gen = {"nodes": [{"id": "p", "type": "prompt"}, {"id": "g", "type": "image_generation"}], "edges": [{"id": "e", "source": "p", "target": "g"}]}
    assert any("not available" in e for e in validate_graph(gen))


# ------------------------------------------------------------------ execution (real Blender)
@pytest.mark.skipif(not HAS_BLENDER, reason="Blender not installed")
def test_offline_low_poly_workflow_exports_files(client):
    w = create_from_template(client, "Low-poly asset")
    j = client.post(f"/workflows/{w['id']}/run", json={"prompt": "wooden crate", "quality": "Fast"}).json()
    done = wait(client, j["id"])
    assert done["status"] == "succeeded", done["error"]
    assert all(v in ("done",) for k, v in done["stages"].items() if k.startswith("node:")), done["stages"]
    exports = list((client.root / "exports" / j["id"]).glob("*"))
    assert any(f.suffix == ".glb" for f in exports) and any(f.suffix == ".fbx" for f in exports)
    assert client.get(f"/workflows").json()[0]["runs"][0]["id"] == j["id"]


@pytest.mark.skipif(not HAS_BLENDER, reason="Blender not installed")
def test_chest_progression_tiers_are_geometry_locked(client):
    w = create_from_template(client, "Treasure chest progression")
    j = client.post(f"/workflows/{w['id']}/run", json={"quality": "Fast"}).json()
    done = wait(client, j["id"], 900)
    assert done["status"] == "succeeded", done["error"]
    assets = client.get("/assets").json()
    tiers = [a for a in assets if a.get("variant")]
    assert {a["variant"] for a in tiers} == {"Wooden", "Iron", "Gold", "Legendary"}
    base = next(a for a in assets if not a.get("variant"))
    for a in tiers:
        assert a["report"]["stats"]["geometry_hash"] == base["report"]["stats"]["geometry_hash"]
        assert next(c for c in a["report"]["checks"] if c["id"] == "geometry_locked")["status"] == "pass"


@pytest.mark.skipif(not HAS_BLENDER, reason="Blender not installed")
def test_human_approval_pauses_and_resumes(client):
    g = {"nodes": [{"id": "p", "type": "prompt", "params": {"text": "barrel", "style": "lowpoly"}}, {"id": "proc", "type": "procedural_geometry"},
                   {"id": "b", "type": "blender_modeling", "params": {"bake": False, "renders": False}}, {"id": "ok", "type": "human_approval"},
                   {"id": "x", "type": "export", "params": {"formats": ["glb"]}}],
         "edges": [{"id": "1", "source": "p", "target": "proc"}, {"id": "2", "source": "proc", "target": "b"}, {"id": "3", "source": "b", "target": "ok"},
                   {"id": "4", "source": "ok", "target": "x"}]}
    w = client.post("/workflows", json={"name": "approve", "graph": g}).json()
    j = client.post(f"/workflows/{w['id']}/run", json={}).json()
    waiting = wait(client, j["id"], until=("waiting", "failed"))
    assert waiting["status"] == "waiting" and waiting["stage"] == "node:ok"
    assert client.post(f"/jobs/{j['id']}/approval", json={"approve": True, "note": "looks good"}).json()["ok"]
    done = wait(client, j["id"])
    assert done["status"] == "succeeded"
    assert client.get(f"/assets/{done['asset_id']}").json()["status"] == "approved"
    j2 = client.post(f"/workflows/{w['id']}/run", json={}).json()
    wait(client, j2["id"], until=("waiting",))
    client.post(f"/jobs/{j2['id']}/approval", json={"approve": False, "note": "too plain"})
    d2 = wait(client, j2["id"])
    assert d2["status"] == "failed" and "too plain" in d2["error"]
    assert client.post(f"/jobs/{j2['id']}/approval", json={"approve": True}).status_code == 409


@pytest.mark.skipif(not HAS_BLENDER, reason="Blender not installed")
def test_conditional_routes_to_repair_and_loop_converges(client):
    Fake.script = [PLAN, BAD, FIXED, GOOD]
    w = create_from_template(client, "Text-to-3D prop")
    j = client.post(f"/workflows/{w['id']}/run", json={"prompt": "hanging lantern", "quality": "Fast"}).json()
    done = wait(client, j["id"], 600)
    assert done["status"] == "succeeded", done["error"]
    st = done["stages"]
    assert st["node:repair"] == "done" and st["node:export"] == "done"
    a = client.get(f"/assets/{done['asset_id']}").json()
    assert [v["kind"] for v in a["versions"]] == ["workflow", "repair"] and a["versions"][-1]["review"]["verdict"] == "pass"


# ------------------------------------------------------------------ agents + skills
def test_agents_defaults_edit_and_planner_uses_instructions(client):
    agents = {a["id"]: a for a in client.get("/agents").json()}
    assert set(agents) >= {"art_director", "concept_artist", "3d_artist", "texture_artist", "technical_artist", "quality_inspector", "knowledge_manager", "workflow_supervisor"}
    a = agents["3d_artist"]
    a["instructions"] = "CUSTOM-3D-ARTIST-INSTRUCTIONS. Return only JSON."
    a["retry_limit"] = 2
    assert client.put("/agents/3d_artist", json=a).json()["instructions"].startswith("CUSTOM")
    assert client.delete("/agents/3d_artist").status_code == 422
    assert client.put("/agents/3d_artist", json={**a, "retry_limit": 9}).status_code == 422
    Fake.script = [PLAN]
    j = client.post("/jobs", json={"prompt": "a lantern", "style": "stylized", "provider": "claude-code", "quality": "Fast"}).json()
    if HAS_BLENDER:
        wait(client, j["id"])
    else:
        time.sleep(1)
    assert Fake.calls[0]["system"].startswith("CUSTOM-3D-ARTIST")
    act = next(x for x in client.get("/agents").json() if x["id"] == "3d_artist")["activity"]
    assert act and act[0]["action"] == "plan" and act[0]["ok"] == 1
    new = client.post("/agents", json={"name": "Prop Polisher", "role": "custom", "instructions": "Polish props", "tools": ["toolkit_ops", "bogus"]}).json()
    assert new["id"].startswith("agent_") and new["tools"] == ["toolkit_ops"]
    assert client.delete(f"/agents/{new['id']}").json()["deleted"] == new["id"]
    assert client.post("/agents/3d_artist/reset").json()["instructions"].startswith("You are the 3D Artist")


def test_skill_edit_history_rollback_disable_and_packages(client):
    s = client.get("/skills/treasure-chest-modeling").json()
    assert s["builtin"] and not s["modified"]
    edited = client.put("/skills/treasure-chest-modeling", json={"manifest": s["manifest"], "doc": s["doc"] + "\n- Always add a hasp.", "note": "hasp"}).json()
    assert edited["modified"] and edited["version"] == "1.1.1" and len(edited["history"]) == 1
    rolled = client.post("/skills/treasure-chest-modeling/rollback", json={"stamp": edited["history"][0]["stamp"]}).json()
    assert "Always add a hasp" not in rolled["doc"] and len(rolled["history"]) == 2
    client.post("/skills/treasure-chest-modeling/enabled", json={"enabled": False})
    ids = [r["id"] for r in client.get("/skills/retrieve", params={"prompt": "treasure chest", "style": "stylized"}).json()]
    assert "treasure-chest-modeling" not in ids
    client.post("/skills/treasure-chest-modeling/reset")
    ids = [r["id"] for r in client.get("/skills/retrieve", params={"prompt": "treasure chest", "style": "stylized"}).json()]
    assert "treasure-chest-modeling" in ids
    new = client.put("/skills/lantern-modeling", json={"manifest": {"name": "Lantern modeling", "categories": ["lantern"], "styles": ["*"], "tags": ["lantern"]},
                                                       "doc": "# Lanterns\nCage + glowing core."}).json()
    assert new["version"] == "1.0.0" and not new["builtin"]
    import base64
    z = client.get("/skills/lantern-modeling/export").content
    client.delete("/skills/lantern-modeling")
    back = client.post("/skills/import", json={"data_base64": base64.b64encode(z).decode()}).json()
    assert back["id"] == "lantern-modeling"
    assert client.delete("/skills/plan-fundamentals").status_code == 422
    assert client.put("/skills/Bad Id", json={"manifest": {}, "doc": "x"}).status_code in (404, 422)


def test_agent_permissions_are_enforced(client):
    """Agents are data, and their permissions are real: removing 'plan_models' stops the 3D Artist from planning."""
    a = client.get("/agents").json()
    artist = next(x for x in a if x["id"] == "3d_artist")
    r = client.put("/agents/3d_artist", json={**artist, "permissions": [p for p in artist["permissions"] if p != "plan_models"]})
    assert r.status_code == 200, r.text
    Fake.script = [PLAN]
    j = client.post("/jobs", json={"prompt": "a lamp", "style": "stylized", "provider": "claude-code", "quality": "Fast"}).json()
    done = wait(client, j["id"])
    assert done["status"] == "failed" and "plan_models" in done["error"] and not Fake.calls
    client.post("/agents/3d_artist/reset")
    j2 = client.post("/jobs", json={"prompt": "a lamp", "style": "stylized", "provider": "claude-code", "quality": "Fast"}).json()
    assert wait(client, j2["id"])["status"] == "succeeded"
