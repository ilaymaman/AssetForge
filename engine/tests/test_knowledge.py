"""Milestone 8: knowledge base, feedback learning, isolation, versioning, promotion, Obsidian sync."""
import time

import pytest
from fastapi.testclient import TestClient

from assetforge_engine import blender
from assetforge_engine import providers as prov_mod
from assetforge_engine.api import create_app

HAS_BLENDER = bool(blender.detect())
PLAN = {"name": "Lamp", "category": "lantern", "design_notes": "x",
        "materials": [{"id": "m", "preset": "iron", "color": "#555555"}],
        "parts": [{"op": "cylinder", "material": "m", "params": {"radius": 0.2, "depth": 0.1}, "location": [0, 0, 0.05]}]}


class Fake(prov_mod.Provider):
    calls: list = []
    script: list = []

    def __init__(self, config=None):
        super().__init__(id="claude-code", name="Fake", kind="cli-subscription", capabilities=["text", "structured"], config=config or prov_mod.ProviderConfig())

    def problems(self):
        return []

    def structured(self, system, prompt, schema, cwd, timeout, cancel, images=None):
        Fake.calls.append({"prompt": prompt})
        return Fake.script.pop(0), {"duration_ms": 1}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    Fake.calls, Fake.script = [], []
    monkeypatch.setitem(prov_mod.PROVIDER_CLASSES, "claude-code", Fake)
    with TestClient(create_app(tmp_path)) as c:
        c.root = tmp_path
        yield c


def wait(c, jid, t=240):
    end = time.time() + t
    while time.time() < end:
        j = c.get(f"/jobs/{jid}").json()
        if j["status"] in ("succeeded", "failed", "canceled"):
            return j
        time.sleep(0.2)
    raise AssertionError("timeout")


def add(c, scope, type_, title, body, **kw):
    r = c.post("/knowledge", json={"scope": scope, "type": type_, "title": title, "body": body, **kw})
    assert r.status_code == 201, r.text
    return r.json()


def test_project_knowledge_is_isolated(client):
    add(client, "Swamp", "art_direction", "Swamp look", "Murky greens, rope bindings, rotten wood", tags=["swamp"])
    add(client, "Desert", "art_direction", "Desert look", "Sun-bleached sandstone and brass", tags=["desert"])
    add(client, "global", "technique", "Chest hinges", "Always put hinges on the back of chests", categories=["chest"], tags=["chest", "hinge"])
    swamp = {e["title"] for e in client.get("/knowledge-retrieve", params={"project": "Swamp", "prompt": "a treasure chest"}).json()}
    desert = {e["title"] for e in client.get("/knowledge-retrieve", params={"project": "Desert", "prompt": "a treasure chest"}).json()}
    assert "Swamp look" in swamp and "Desert look" not in swamp
    assert "Desert look" in desert and "Swamp look" not in desert
    assert "Chest hinges" in swamp and "Chest hinges" in desert  # global knowledge is shared


def test_knowledge_versioning_and_rollback(client):
    e = add(client, "P", "technique", "Bevels", "Use 1 cm bevels")
    e2 = client.put(f"/knowledge/{e['id']}", json={"body": "Use 2 cm bevels"}).json()
    assert e2["version"] == 2 and client.get(f"/knowledge/{e['id']}/history").json()[0]["version"] == 1
    back = client.post(f"/knowledge/{e['id']}/rollback", json={"version": 1}).json()
    assert back["body"] == "Use 1 cm bevels" and back["version"] == 3
    assert client.post("/knowledge", json={"scope": "P", "type": "nonsense", "title": "x", "body": "y"}).status_code == 422


@pytest.mark.skipif(not HAS_BLENDER, reason="Blender not installed")
def test_rejection_feedback_proposal_review_and_influence(client):
    j = client.post("/jobs", json={"prompt": "treasure chest", "style": "stylized", "quality": "Fast", "project": "Dungeon"}).json()
    aid = wait(client, j["id"])["asset_id"]
    client.patch(f"/assets/{aid}", json={"status": "rejected", "feedback": "Too realistic, needs chunkier proportions"})
    fb = client.get("/knowledge", params={"scope": "Dungeon", "type": "rejected_feedback"}).json()
    assert fb and "chunkier proportions" in fb[0]["body"]
    proposal = None
    for _ in range(50):
        props = client.get("/knowledge", params={"scope": "Dungeon", "status": "proposed"}).json()
        if props:
            proposal = props[0]
            break
        time.sleep(0.1)
    assert proposal and proposal["source"].startswith("knowledge-manager") and "chunkier" in proposal["body"]
    # proposals are NOT used before review
    Fake.script = [PLAN]
    j2 = client.post("/jobs", json={"prompt": "a lantern", "style": "stylized", "provider": "claude-code", "quality": "Fast", "project": "Dungeon"}).json()
    wait(client, j2["id"])
    assert proposal["title"] not in Fake.calls[-1]["prompt"]
    # accept -> influences the next generation in this project only
    client.post(f"/knowledge/{proposal['id']}/accept", json={})
    Fake.script = [PLAN, PLAN]
    j3 = client.post("/jobs", json={"prompt": "a treasure chest", "style": "stylized", "provider": "claude-code", "quality": "Fast", "project": "Dungeon"}).json()
    wait(client, j3["id"])
    assert "chunkier proportions" in Fake.calls[-1]["prompt"]
    j4 = client.post("/jobs", json={"prompt": "a treasure chest", "style": "stylized", "provider": "claude-code", "quality": "Fast", "project": "Other"}).json()
    wait(client, j4["id"])
    assert "chunkier proportions" not in Fake.calls[-1]["prompt"]
    # explicit promotion into a global skill creates a new skill version
    before = client.get("/skills/stylized-modeling").json()["version"]
    client.post(f"/knowledge/{proposal['id']}/promote", json={"skill_id": "stylized-modeling"})
    after = client.get("/skills/stylized-modeling").json()
    assert after["version"] != before and "Learned guideline" in after["doc"]


def test_obsidian_two_way_sync_and_optional(client, tmp_path):
    assert client.post("/knowledge/obsidian/sync").status_code == 422  # works without Obsidian; sync just needs a vault
    vault = tmp_path / "vault"
    vault.mkdir()
    assert client.put("/settings", json={"obsidian_vault": str(vault / "missing")}).status_code == 422
    client.put("/settings", json={"obsidian_vault": str(vault)})
    add(client, "Swamp", "art_direction", "Swamp look", "Murky greens")
    r = client.post("/knowledge/obsidian/sync").json()
    assert r["written"] >= 1
    notes = list((vault / "AssetForge").rglob("*.md"))
    assert any("Swamp look" in n.name for n in notes)
    inbox = vault / "AssetForge" / "Inbox"
    (inbox / "lantern tip.md").write_text('---\nscope: "global"\ntype: "technique"\ntags: ["lantern"]\n---\nAlways give lanterns a hanging ring.\n', encoding="utf-8")
    assert client.post("/knowledge/obsidian/sync").json()["imported"] == 1
    assert client.post("/knowledge/obsidian/sync").json()["imported"] == 0  # idempotent
    tip = client.get("/knowledge", params={"scope": "global", "type": "technique"}).json()
    assert tip and tip[0]["source"] == "obsidian" and "hanging ring" in tip[0]["body"]
