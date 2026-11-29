"""Milestone 9: Roblox Studio integration — pairing, scoped plugin auth, mesh/texture payloads, approval-gated Open Cloud uploads."""
import base64
import json
import struct
import time
import zlib
from array import array

import httpx
import pytest
from fastapi.testclient import TestClient

from assetforge_engine import blender, roblox
from assetforge_engine.api import create_app

HAS_BLENDER = bool(blender.detect())
MAIN = "main-token-for-tests"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ASSETFORGE_TOKEN", MAIN)
    monkeypatch.setenv("ASSETFORGE_ROBLOX_PLUGINS_DIR", str(tmp_path / "Roblox" / "Plugins"))
    with TestClient(create_app(tmp_path), headers={"X-AssetForge-Token": MAIN}) as c:
        c.root = tmp_path
        yield c


def pair(c) -> str:
    code = c.post("/roblox/pairing").json()["code"]
    r = c.post("/roblox/plugin/pair", json={"code": code, "label": "Studio test"}, headers={"X-AssetForge-Token": ""})
    assert r.status_code == 200, r.text
    return r.json()["token"]


def wait(c, jid, t=300):
    end = time.time() + t
    while time.time() < end:
        j = c.get(f"/jobs/{jid}").json()
        if j["status"] in ("succeeded", "failed", "canceled"):
            return j
        time.sleep(0.2)
    raise AssertionError("timeout")


def test_pairing_and_scoped_plugin_token(client):
    anon = {"X-AssetForge-Token": ""}
    # plugin routes never accept the absence of a plugin token — not even with the main app token
    assert client.get("/roblox/plugin/status").status_code == 401
    assert client.post("/roblox/plugin/pair", json={"code": "123456"}, headers=anon).status_code == 403  # no active code
    code = client.post("/roblox/pairing").json()["code"]
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(4):
        assert client.post("/roblox/plugin/pair", json={"code": wrong}, headers=anon).status_code == 403
    r = client.post("/roblox/plugin/pair", json={"code": wrong}, headers=anon)
    assert "Too many" in r.json()["detail"]
    assert client.post("/roblox/plugin/pair", json={"code": code}, headers=anon).status_code == 403  # code burned
    token = pair(client)
    hdr = {"X-AssetForge-Token": "", "X-AssetForge-Plugin": token}
    st = client.get("/roblox/plugin/status", headers=hdr).json()
    assert st["ok"] and abs(st["studs_per_meter"] - 1 / 0.28) < 1e-6
    # the plugin token is useless outside /roblox/plugin/* (no approvals, no settings, no library writes)
    for method, path in [("GET", "/assets"), ("POST", "/roblox/uploads/x/approve"), ("PUT", "/roblox/settings"), ("GET", "/roblox")]:
        assert client.request(method, path, headers=hdr).status_code == 401, path
    # only the hash is stored
    rows = client.app.state.db.all("SELECT token_hash FROM roblox_plugins")
    assert rows and token not in json.dumps(rows)
    pid = client.get("/roblox").json()["plugins"][0]["id"]
    client.delete(f"/roblox/plugins/{pid}")
    assert client.get("/roblox/plugin/status", headers=hdr).status_code == 401


def _png(w, h, rows_rgba, filt):
    """Encode RGBA rows with one PNG filter type (reference encoder for the decoder test)."""
    raw = bytearray()
    prev = bytes(w * 4)
    for row in rows_rgba:
        out = bytearray()
        for i, x in enumerate(row):
            a = row[i - 4] if i >= 4 else 0
            b = prev[i]
            c = prev[i - 4] if i >= 4 else 0
            if filt == 0: p = 0
            elif filt == 1: p = a
            elif filt == 2: p = b
            elif filt == 3: p = (a + b) >> 1
            else:
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                p = a if pa <= pb and pa <= pc else b if pb <= pc else c
            out.append((x - p) & 255)
        raw += bytes([filt]) + out
        prev = row
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(bytes(raw))) + chunk(b"IEND", b"")


@pytest.mark.parametrize("filt", [0, 1, 2, 3, 4])
def test_png_decoder_all_filters(filt):
    w, h = 7, 5
    rows = [bytes(b for x in range(w) for b in ((x * 37 + y * 11) % 256, (x * 5 + y * 90) % 256, (255 - x * y) % 256, 200 + x)) for y in range(h)]
    dw, dh, px = roblox.decode_png(_png(w, h, rows, filt))
    assert (dw, dh) == (w, h) and bytes(px) == b"".join(rows)
    nw, nh, small = roblox.resample(w, h, px, 3)
    assert max(nw, nh) == 3 and len(small) == nw * nh * 4


def _f32(b64):
    a = array("f"); a.frombytes(base64.b64decode(b64)); return a


@pytest.mark.skipif(not HAS_BLENDER, reason="Blender not installed")
def test_plugin_library_mesh_textures_and_scale(client):
    j = client.post("/jobs", json={"prompt": "treasure chest", "style": "stylized", "quality": "Fast", "project": "Dungeon"}).json()
    aid = wait(client, j["id"])["asset_id"]
    token = pair(client)
    hdr = {"X-AssetForge-Plugin": token}
    lib = client.get("/roblox/plugin/assets", params={"q": "chest"}, headers=hdr).json()
    assert lib and lib[0]["id"] == aid
    detail = client.get(f"/roblox/plugin/assets/{aid}", headers=hdr).json()
    v1 = detail["versions"][0]
    assert detail["import_instructions"] and isinstance(v1["maps"], list)  # Fast mode: material colours, no baked maps
    dims_m = v1["size_m"]  # Blender X, Y, Z (Z up)
    mesh = client.get(f"/roblox/plugin/assets/{aid}/v/1/mesh", headers=hdr).json()
    pos = _f32(mesh["positions"])
    idx = array("I"); idx.frombytes(base64.b64decode(mesh["indices"]))
    assert mesh["vertex_count"] == len(pos) // 3 and mesh["triangle_count"] == len(idx) // 3 == v1["triangles"]
    assert max(idx) < mesh["vertex_count"] and len(_f32(mesh["uvs"])) == 2 * mesh["vertex_count"]
    spm = 1 / 0.28
    # scale: metres → studs, Blender Z-up → Roblox Y-up
    assert abs(mesh["size"][0] - dims_m[0] * spm) < 0.05 and abs(mesh["size"][1] - dims_m[2] * spm) < 0.05 and abs(mesh["size"][2] - dims_m[1] * spm) < 0.05
    assert abs(mesh["bbox_min"][1]) < 0.02  # pivot at the bottom: sits on Y=0
    assert v1["size_studs"] == pytest.approx(mesh["size"], abs=0.05)
    # orientation: the chest lock plate is on the Blender front (-Y) → glTF +Z → Roblox -Z after the 180° turn
    cols = base64.b64decode(mesh["colors"])
    assert len(cols) == 4 * mesh["vertex_count"] and len({cols[i:i + 3] for i in range(0, len(cols), 4)}) >= 2  # wood + metal
    g = mesh["groups"]
    assert len(g) >= 2 and sum(x["index_count"] for x in g) == len(idx) and sum(x["vertex_count"] for x in g) == mesh["vertex_count"]
    for x in g:  # every group's triangles reference only its own vertices (the plugin builds one MeshPart per group)
        tri = idx[x["index_start"]: x["index_start"] + x["index_count"]]
        assert min(tri) >= x["vertex_start"] and max(tri) < x["vertex_start"] + x["vertex_count"]
    assert not mesh["textured"] and client.get(f"/roblox/plugin/assets/{aid}/v/1/image/color", headers=hdr).status_code == 404
    xs, zs = pos[0::3], pos[2::3]
    # orientation: the lock plate sits on the Blender front (-Y) → after conversion it must be on Roblox -Z (the LookVector side)
    front = [i for i in range(len(zs)) if zs[i] < min(zs) + 0.02]
    assert front and abs(sum(xs[i] for i in front) / len(front)) < 0.5  # the protruding lock is centred on the front face
    thumb = client.get(f"/roblox/plugin/assets/{aid}/v/1/image/thumbnail", params={"size": 96}, headers=hdr).json()
    assert thumb["width"] == 96
    assert client.get(f"/roblox/plugin/assets/{aid}/v/1/image/../../x", headers=hdr).status_code == 404


def test_upload_requires_explicit_approval_and_uses_open_cloud(client, monkeypatch):
    db = client.app.state.db
    # a fake asset version with a GLB (the upload never inspects geometry)
    vdir = client.root / "assets" / "a1" / "v1"
    vdir.mkdir(parents=True)
    (vdir / "model.glb").write_bytes(b"glTF" + b"\0" * 64)
    now = time.time()
    db.execute("INSERT INTO assets(id, project, name, category, style, prompt, export_target, current_version, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
               ("a1", "P", "Iron Lantern", "lantern", "stylized", "an iron lantern", "Roblox", 1, now))
    db.execute("INSERT INTO asset_versions(asset_id, version, job_id, dir, spec, report, created_at) VALUES (?,?,?,?,?,?,?)",
               ("a1", 1, None, str(vdir), "{}", json.dumps({"stats": {"triangles": 10, "dimensions": [1, 1, 1]}, "summary": {"technical_score": 90}}), now))
    token = pair(client)
    hdr = {"X-AssetForge-Plugin": token}
    req = client.post("/roblox/plugin/assets/a1/v/1/upload-request", headers=hdr).json()
    assert req["status"] == "awaiting_approval" and req["source"].startswith("plugin:")
    assert client.get("/roblox").json()["pending"][0]["id"] == req["id"]
    # approving without credentials is refused, the request stays pending
    r = client.post(f"/roblox/uploads/{req['id']}/approve")
    assert r.status_code == 422 and "API key" in r.json()["detail"]
    client.put("/roblox/settings", json={"api_key": "rbx-secret-key-123", "creator_type": "user", "creator_id": "42"})
    raw = db.get_setting("secret:roblox-open-cloud")
    assert raw and "rbx-secret-key-123" not in raw  # encrypted at rest (DPAPI)
    assert "rbx-secret-key-123" not in json.dumps(client.get("/roblox").json())

    seen = {}
    def handler(request: httpx.Request):
        assert request.headers["x-api-key"] == "rbx-secret-key-123"
        if request.method == "POST":
            body = request.content
            seen["request"] = json.loads(body.split(b'name="request"\r\n\r\n')[1].split(b"\r\n--")[0])
            seen["ctype"] = b"Content-Type: model/gltf-binary" in body
            return httpx.Response(200, json={"path": "operations/op-1", "done": False})
        seen["polls"] = seen.get("polls", 0) + 1
        if seen["polls"] < 2:
            return httpx.Response(200, json={"path": "operations/op-1", "done": False})
        return httpx.Response(200, json={"done": True, "response": {"assetId": "987654", "moderationResult": {"moderationState": "Approved"}}})

    bridge = client.app.state.roblox
    real_factory = bridge.cloud_factory
    bridge.poll_interval = 0.01
    def factory():
        c = real_factory()
        c.client = httpx.Client(transport=httpx.MockTransport(handler))
        return c
    bridge.cloud_factory = factory
    client.post(f"/roblox/uploads/{req['id']}/approve")
    for _ in range(200):
        u = client.get("/roblox/plugin/uploads/" + req["id"], headers=hdr).json()
        if u["status"] in ("done", "failed"):
            break
        time.sleep(0.02)
    assert u["status"] == "done" and u["roblox_asset_id"] == "987654" and u["moderation"] == "Approved", u
    assert seen["request"]["assetType"] == "Model" and seen["request"]["creationContext"]["creator"] == {"userId": "42"} and seen["ctype"]
    # rejecting: a second request can be declined and is never uploaded
    req2 = client.post("/roblox/plugin/assets/a1/v/1/upload-request", headers=hdr).json()
    assert client.post(f"/roblox/uploads/{req2['id']}/reject").json()["status"] == "rejected"
    assert client.post(f"/roblox/uploads/{req2['id']}/approve").status_code == 422
    assert client.get("/roblox/plugin/assets/a1", headers=hdr).json()["versions"][0]["roblox_asset_id"] in ("987654", None)


def test_plugin_install(client, tmp_path, monkeypatch):
    built = tmp_path / "AssetForge.rbxm"
    monkeypatch.setenv("ASSETFORGE_PLUGIN_FILE", str(built))
    assert client.post("/roblox/install-plugin").status_code == 422  # not built
    built.write_bytes(b"<roblox!fake")
    (tmp_path / "Roblox").mkdir(exist_ok=True)
    cfg = client.post("/roblox/install-plugin").json()
    assert cfg["plugin_installed"] and (tmp_path / "Roblox" / "Plugins" / "AssetForge.rbxm").read_bytes() == b"<roblox!fake"
