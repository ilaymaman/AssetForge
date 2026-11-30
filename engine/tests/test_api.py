import time

import pytest
from fastapi.testclient import TestClient

from assetforge_engine import blender
from assetforge_engine.api import create_app

HAS_BLENDER = bool(blender.detect())


@pytest.fixture()
def client(tmp_path):
    with TestClient(create_app(tmp_path)) as c:
        yield c


def test_health_and_migrations(client):
    r = client.get("/health").json()
    assert r["ok"] and r["schema"] >= 1


def test_rejects_foreign_host(client):
    assert client.get("/health", headers={"host": "evil.example"}).status_code == 400


def test_unsupported_prompt_returns_422(client):
    r = client.post("/jobs", json={"prompt": "a dragon", "style": "stylized"})
    assert r.status_code == 422 and "rule-based planner" in r.json()["detail"]


def test_invalid_style_rejected(client):
    assert client.post("/jobs", json={"prompt": "crate", "style": "bogus"}).status_code == 422


def test_settings_persist(client):
    client.put("/settings", json={"blender_timeout_s": 120})
    assert client.get("/settings").json()["blender_timeout_s"] == 120


def test_file_whitelist(client):
    assert client.get("/assets/x/v/1/..%2F..%2Fassetforge.db").status_code == 404


def _wait(client, job_id, timeout=120):
    end = time.time() + timeout
    while time.time() < end:
        job = client.get(f"/jobs/{job_id}").json()
        if job["status"] in ("succeeded", "failed", "canceled"):
            return job
        time.sleep(0.25)
    raise AssertionError("job did not finish")


@pytest.mark.skipif(not HAS_BLENDER, reason="Blender not installed")
def test_end_to_end_generation(client):
    job = client.post("/jobs", json={"prompt": "stylized treasure chest with gold trim", "style": "stylized"}).json()
    done = _wait(client, job["id"])
    assert done["status"] == "succeeded", done
    assert all(done["stages"][s] in ("done", "skipped") for s in done["stages"])
    asset = client.get(f"/assets/{done['asset_id']}").json()
    rep = asset["report"]
    assert rep["stats"]["triangles"] > 100
    assert next(c for c in rep["checks"] if c["id"] == "export_valid")["status"] == "pass"
    glb = client.get(asset["files"]["glb"])
    assert glb.status_code == 200 and glb.content[:4] == b"glTF"


@pytest.mark.skipif(not HAS_BLENDER, reason="Blender not installed")
def test_cancel_running_job(client):
    job = client.post("/jobs", json={"prompt": "realistic barrel", "style": "realistic"}).json()
    end = time.time() + 30
    while client.get(f"/jobs/{job['id']}").json()["status"] == "queued" and time.time() < end:
        time.sleep(0.05)
    client.post(f"/jobs/{job['id']}/cancel")
    done = _wait(client, job["id"])
    assert done["status"] in ("canceled", "succeeded")  # a very fast build can finish before the cancel lands
    if done["status"] == "canceled":
        assert done["asset_id"] is None


def test_texture_and_render_paths_whitelisted(client):
    # allowed shape, but the asset does not exist -> 404 "Version not found", not "Unknown file"
    r = client.get("/assets/nope/v/1/textures/color.png")
    assert r.status_code == 404 and r.json()["detail"] == "Version not found"
    for bad in ("textures/../../assetforge.db", "renders/x.exe", "textures/Color.PNG", "other/color.png"):
        assert client.get(f"/assets/nope/v/1/{bad}").status_code in (404, 422)


@pytest.mark.skipif(not HAS_BLENDER, reason="Blender not installed")
def test_standard_quality_bakes_maps_and_renders_views(client):
    job = client.post("/jobs", json={"prompt": "low-poly crate", "style": "lowpoly", "quality": "Standard"}).json()
    done = _wait(client, job["id"], 240)
    assert done["status"] == "succeeded", done
    asset = client.get(f"/assets/{done['asset_id']}").json()
    assert set(asset["maps"]) == {"color", "roughness", "metalness"}  # low poly: no bevel normal map
    assert set(asset["renders"]) == {"three_quarter", "front", "side", "back", "top", "wireframe"}
    tex = next(c for c in asset["report"]["checks"] if c["id"] == "textures")
    assert tex["status"] == "pass"
    png = client.get(asset["maps"]["color"])
    assert png.status_code == 200 and png.content[:4] == b"\x89PNG"


@pytest.mark.skipif(not HAS_BLENDER, reason="Blender not installed")
def test_fast_quality_skips_bake(client):
    job = client.post("/jobs", json={"prompt": "barrel", "style": "lowpoly", "quality": "Fast"}).json()
    done = _wait(client, job["id"], 120)
    asset = client.get(f"/assets/{done['asset_id']}").json()
    assert asset["maps"] == {} and asset["renders"] == {}
    assert "Not requested" in next(c for c in asset["report"]["checks"] if c["id"] == "textures")["detail"]


def test_token_auth_when_configured(tmp_path, monkeypatch):
    monkeypatch.setenv("ASSETFORGE_TOKEN", "s3cret-token")
    with TestClient(create_app(tmp_path)) as c:
        h = c.get("/health")
        assert h.status_code == 200  # liveness stays open
        import hashlib
        # the desktop app recognises *its own* engine by this id (never the token itself)
        assert h.json()["launch_id"] == hashlib.sha256(b"s3cret-token").hexdigest()[:16] and "s3cret" not in h.text
        assert c.get("/jobs").status_code == 401
        assert c.get("/jobs", headers={"X-AssetForge-Token": "wrong"}).status_code == 401
        assert c.get("/jobs", headers={"X-AssetForge-Token": "s3cret-token"}).status_code == 200
        assert c.get("/assets?t=s3cret-token").status_code == 200
        import pytest as _pt
        from starlette.websockets import WebSocketDisconnect
        with _pt.raises(WebSocketDisconnect):
            with c.websocket_connect("/ws") as ws:
                ws.receive_json()
        with c.websocket_connect("/ws?t=s3cret-token") as ws:
            assert ws.receive_json()["type"] == "hello"


def test_diagnostics_and_job_retry(tmp_path):
    """Milestone 10: installation diagnostics probe the real system; failed jobs can be retried without losing history."""
    from fastapi.testclient import TestClient
    from assetforge_engine.api import create_app
    with TestClient(create_app(tmp_path)) as c:
        d = c.get("/diagnostics").json()
        ids = {x["id"]: x for x in d["checks"]}
        for k in ("python", "packages", "data_dir", "database", "recovery", "blender", "toolkit", "providers", "roblox", "network"):
            assert k in ids, k
        assert ids["python"]["status"] == "pass" and ids["packages"]["status"] == "pass" and ids["database"]["status"] == "pass"
        assert ids["data_dir"]["status"] in ("pass", "warn"), ids["data_dir"]  # writable (warn only for low disk space)
        assert not list(tmp_path.glob(".write-test-*"))
        assert ids["network"]["detail"].startswith("Listening on 127.0.0.1")
        assert "validated ops" in ids["toolkit"]["detail"]
        # simulate a crash: a job left 'running' by a previous engine process
        db = c.app.state.db
        db.execute("INSERT INTO jobs(id, project, prompt, style, export_target, status, stage, stages, spec, provider, meta, kind, created_at, updated_at) "
                   "VALUES ('crashed1','P','a crate','lowpoly','Roblox','running','model','{}',NULL,'rule-based','{}','generate',1,1)")
    with TestClient(create_app(tmp_path)) as c:  # restart = recovery
        j = c.get("/jobs/crashed1").json()
        assert j["status"] == "failed" and j["error"].startswith("Interrupted")
        assert any(x["id"] == "recovery" and x["status"] == "warn" for x in c.get("/diagnostics").json()["checks"])
        assert c.post("/jobs/nope/retry").status_code == 409
        r = c.post("/jobs/crashed1/retry")
        assert r.status_code == 201 and r.json()["id"] != "crashed1"
        assert c.get("/jobs/crashed1").json()["status"] == "failed"  # original kept in history


@pytest.mark.skipif(not HAS_BLENDER, reason="Blender not installed")
def test_lod_exports(client):
    """LOD1/LOD2 GLBs are decimated copies (~50% / ~25%) of the finished asset, downloadable and valid."""
    j = client.post("/jobs", json={"prompt": "treasure chest", "style": "stylized", "quality": "Fast"}).json()
    done = _wait(client, j["id"])
    assert done["status"] == "succeeded", done.get("error")
    a = client.get(f"/assets/{done['asset_id']}").json()
    full = a["report"]["stats"]["triangles"]
    lods = a["report"]["lods"]
    assert [l["level"] for l in lods] == [1, 2]
    assert full > lods[0]["triangles"] > lods[1]["triangles"] > 0
    assert 0.35 < lods[0]["triangles"] / full < 0.65 and 0.12 < lods[1]["triangles"] / full < 0.4
    for key in ("lod1", "lod2"):
        r = client.get(a["files"][key])
        assert r.status_code == 200 and r.content[:4] == b"glTF"
