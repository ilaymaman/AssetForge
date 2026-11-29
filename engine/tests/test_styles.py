"""Milestone 4: style library, custom styles, packages, reference-guided generation, project art direction."""
import base64
import io
import json
import time
import zipfile

import pytest
from fastapi.testclient import TestClient

from assetforge_engine import blender
from assetforge_engine import providers as prov_mod
from assetforge_engine.api import create_app

HAS_BLENDER = bool(blender.detect())
# 1x1 PNG
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGD4DwABBAEAwS2OUAAAAABJRU5ErkJggg==")
B64 = base64.b64encode(PNG).decode()
PLAN = {"name": "Lamp", "category": "lantern", "design_notes": "x",
        "materials": [{"id": "m", "preset": "iron", "color": "#555555"}],
        "parts": [{"op": "cylinder", "material": "m", "params": {"radius": 0.2, "depth": 0.1}, "location": [0, 0, 0.05]}]}
ANALYSIS = {"summary": "Chunky", "shape_language": "Rounded", "silhouette": "Bold", "proportions": "Squat", "bevels": "Soft",
            "materials": "Painted wood", "textures": "Painted", "palette": ["#112233", "#445566", "nothex"], "positive": ["bold"], "negative": ["thin"]}


class Fake(prov_mod.Provider):
    calls: list = []
    script: list = []

    def __init__(self, config=None):
        super().__init__(id="claude-code", name="Fake", kind="cli-subscription", capabilities=["text", "structured", "image-understanding"],
                         config=config or prov_mod.ProviderConfig())

    def problems(self):
        return []

    def structured(self, system, prompt, schema, cwd, timeout, cancel, images=None):
        Fake.calls.append({"prompt": prompt, "images": [str(i) for i in images or []]})
        return Fake.script.pop(0), {"duration_ms": 1}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    Fake.calls, Fake.script = [], []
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


def test_ten_builtin_styles_with_metadata_and_licensed_references(client):
    styles = {s["id"]: s for s in client.get("/styles").json() if s["builtin"]}
    assert set(styles) == {"stylized", "lowpoly", "studded", "realistic", "simulator", "cartoon", "stylized_realism", "scifi", "handpainted", "voxel"}
    for s in styles.values():
        for field in ("shape_language", "silhouette", "proportions", "geometry", "bevels", "materials", "textures", "palette", "lighting",
                      "rendering", "triangle_budget", "texture_resolution", "positive", "negative", "common_mistakes", "categories", "platforms"):
            assert s.get(field), (s["id"], field)
        assert 5 <= len(s["references"]) <= 10, s["id"]
        assert all(r["license"] and r["source"] for r in s["references"])
        assert client.get(s["references"][0]["url"]).content[:8] == PNG[:8]


def test_custom_style_lifecycle_and_package_roundtrip(client):
    s = client.post("/styles", json={"base": "stylized", "name": "Dungeon Crawl"}).json()
    sid = s["id"]
    assert sid.startswith("custom_") and s["base"] == "stylized" and len(s["references"]) == 5
    assert client.patch("/styles/stylized", json={"name": "x"}).status_code == 422  # built-ins are read-only
    assert client.patch(f"/styles/{sid}", json={"palette": ["red"]}).status_code == 422
    s = client.patch(f"/styles/{sid}", json={"palette": ["#123456", "#abcdef"], "artistic_direction": "Grim and mossy", "strength": 0.8}).json()
    assert s["palette"] == ["#123456", "#abcdef"] and s["version"] == "1.0.1"
    s = client.post(f"/styles/{sid}/references", json={"data_base64": B64, "category": "door", "tags": ["moss"]}).json()
    assert len(s["references"]) == 6
    assert client.post(f"/styles/{sid}/references", json={"data_base64": base64.b64encode(b"MZ not an image").decode()}).status_code == 422
    z = client.get(f"/styles/{sid}/export").content
    imp = client.post("/styles/import", json={"data_base64": base64.b64encode(z).decode()}).json()
    assert imp["id"] != sid and imp["palette"] == ["#123456", "#abcdef"] and len(imp["references"]) == 6
    assert client.delete(f"/styles/{sid}").json()["deleted"] == sid
    assert client.delete("/styles/stylized").status_code == 422


def test_import_rejects_path_traversal(client):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("style.json", json.dumps({"name": "Evil", "base": "lowpoly", "references": [{"file": "../../evil.png"}, {"file": "references/ok.png"}]}))
        zf.writestr("../../evil.png", PNG)
        zf.writestr("references/ok.png", PNG)
    s = client.post("/styles/import", json={"data_base64": base64.b64encode(buf.getvalue()).decode()}).json()
    assert len(s["references"]) == 1 and s["base"] == "lowpoly"


@pytest.mark.skipif(not HAS_BLENDER, reason="Blender not installed")
def test_custom_style_palette_used_exactly_by_rule_based_generation(client):
    sid = client.post("/styles", json={"base": "lowpoly", "name": "Teal", "copy_references": False}).json()["id"]
    client.patch(f"/styles/{sid}", json={"palette": ["#00aa88", "#ff00ff", "#101010"]})
    j = client.post("/jobs", json={"prompt": "crate", "style": sid, "quality": "Fast"}).json()
    assert j["style"] == "lowpoly"
    assert j["spec"]["palette"]["primary"] == "#00aa88" and j["spec"]["palette"]["secondary"] == "#ff00ff"
    assert wait(client, j["id"])["status"] == "succeeded"


def test_ai_planning_gets_art_direction_style_refs_and_user_refs(client):
    sid = client.post("/styles", json={"base": "stylized", "name": "Mossy"}).json()["id"]
    client.patch(f"/styles/{sid}", json={"artistic_direction": "Everything is overgrown with moss", "negative": ["clean surfaces"]})
    up = client.post("/uploads", json={"data_base64": B64}).json()
    assert client.post("/uploads", json={"data_base64": base64.b64encode(b"<svg/>").decode()}).status_code == 422
    client.put("/projects/Swamp", json={"art_direction": {"guidelines": "Murky swamp palette, rope bindings", "triangle_budget": 3000}})
    Fake.script = [PLAN]
    j = client.post("/jobs", json={"prompt": "a treasure chest", "style": sid, "provider": "claude-code", "quality": "Fast",
                                   "project": "Swamp", "references": [up["id"]]}).json()
    wait(client, j["id"])
    call = Fake.calls[0]
    assert "overgrown with moss" in call["prompt"] and "Avoid: clean surfaces" in call["prompt"]
    assert "Murky swamp palette" in call["prompt"] and "at most 3,000 triangles" in call["prompt"]
    assert any(p.endswith(up["id"]) for p in call["images"])  # user reference
    assert any("chest.png" in p for p in call["images"])  # category-matched style reference ranked in
    # another project must not receive the Swamp guidelines (knowledge isolation)
    Fake.script = [PLAN]
    j2 = client.post("/jobs", json={"prompt": "a treasure chest", "style": "stylized", "provider": "claude-code", "quality": "Fast", "project": "Desert"}).json()
    wait(client, j2["id"])
    assert "Murky swamp" not in Fake.calls[1]["prompt"]


def test_style_analysis_applies_to_custom_style(client):
    sid = client.post("/styles", json={"base": "cartoon", "name": "Analyzed"}).json()["id"]
    Fake.script = [ANALYSIS]
    r = client.post(f"/styles/{sid}/analyze", json={"provider": "claude-code", "apply": True}).json()
    assert r["analysis"]["palette"] == ["#112233", "#445566"]
    assert len(Fake.calls[0]["images"]) == 5
    assert r["style"]["shape_language"] == "Rounded" and r["style"]["palette"] == ["#112233", "#445566"]
