"""FastAPI application: REST + WebSocket. Binds to localhost only (see __main__)."""
from __future__ import annotations

import asyncio
import json
import re
import os
import shutil
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import __version__, blender, secrets_store
from . import providers as prov_mod
from .config import ALLOWED_ORIGINS, BLENDER_TIMEOUT_S, data_dir
from .db import Database
from .jobs import JobManager, STAGES
from .planner import QUALITY_MODES, STYLE_PARAMS, TARGET_LIMITS, PlanError, RuleBasedPlanner, supported_categories

ASSET_FILES = {"model.glb", "model.fbx", "model.blend", "thumbnail.png", "report.json"}
SUBDIR_FILE = re.compile(r"(textures|renders)/[a-z_]{1,32}\.png")


class Hub:
    """Fan-out of engine events to WebSocket clients (thread-safe publish)."""

    def __init__(self) -> None:
        self.loop: asyncio.AbstractEventLoop | None = None
        self.queues: set[asyncio.Queue] = set()

    def publish(self, event: dict) -> None:
        if not self.loop:
            return
        for q in list(self.queues):
            self.loop.call_soon_threadsafe(q.put_nowait, event)


class JobIn(BaseModel):
    prompt: str = Field(min_length=1, max_length=2000)
    style: str = Field(pattern="^(stylized|lowpoly|studded|realistic|simulator)$")
    export_target: str = Field(default="Roblox", max_length=40)
    project: str = Field(default="Untitled Project", min_length=1, max_length=120)
    provider: str = Field(default="rule-based", pattern="^(rule-based|claude-code|codex|antigravity|gemini|openrouter|ollama)$")
    quality: str = Field(default="Standard", pattern="^(Fast|Standard|High Quality)$")


class SettingsIn(BaseModel):
    blender_path: str | None = Field(default=None, max_length=1024)
    blender_timeout_s: int | None = Field(default=None, ge=30, le=3600)
    render_device: str | None = Field(default=None, pattern="^(CPU|GPU)$")


class ProviderConfigIn(BaseModel):
    model: str | None = Field(default=None, max_length=200)
    base_url: str | None = Field(default=None, max_length=200)
    api_key: str | None = Field(default=None, max_length=500)


class AssetPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    favorite: bool | None = None


def create_app(data: Path | None = None) -> FastAPI:
    root = data or data_dir()
    db = Database(root / "assetforge.db")
    hub = Hub()
    planner = RuleBasedPlanner()

    def selected_blender() -> str | None:
        installs = blender.detect(db.get_setting("blender_path"))
        return installs[0].path if installs else None

    def load_provider(provider_id: str):
        cfg = db.get_setting(f"provider:{provider_id}", {}) or {}
        cls = prov_mod.PROVIDER_CLASSES[provider_id]
        key = None
        if cls().needs_key:
            try:
                key = secrets_store.get_secret(db, provider_id)
            except secrets_store.SecretStoreError:
                key = None
        return prov_mod.make_provider(provider_id, prov_mod.ProviderConfig(model=cfg.get("model"), base_url=cfg.get("base_url"), api_key=key))

    def planner_factory(provider_id: str):
        from .ai import AIPlanner
        return AIPlanner(load_provider(provider_id), max_attempts=3, timeout_s=float(db.get_setting("ai_timeout_s", 300)))

    jobs = JobManager(db, root, hub.publish, selected_blender, lambda: int(db.get_setting("blender_timeout_s", BLENDER_TIMEOUT_S)), planner_factory)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        hub.loop = asyncio.get_running_loop()
        jobs.start(workers=1)  # one Blender at a time: sized for modest GPUs (6 GB VRAM)
        import threading
        threading.Thread(target=lambda: [prov_mod.describe(load_provider(pid)) for pid in prov_mod.PROVIDER_CLASSES], daemon=True).start()  # warm detection cache
        yield
        jobs.stop()
        db.close()

    app = FastAPI(title="AssetForge Engine", version=__version__, lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])
    app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_methods=["GET", "POST", "PUT", "PATCH"], allow_headers=["Content-Type"])
    app.state.db, app.state.jobs, app.state.hub = db, jobs, hub

    # ---------------------------------------------------------------- system
    @app.get("/health")
    def health():
        return {"ok": True, "version": __version__, "schema": db.schema_version()}

    @app.get("/system")
    def system(refresh: bool = False):
        installs = blender.detect(db.get_setting("blender_path"), refresh=refresh)
        return {
            "engine": {"version": __version__, "schema": db.schema_version(), "data_dir": str(root), "pid": os.getpid()},
            "blender": {"installs": [i.to_dict() for i in installs], "selected": installs[0].to_dict() if installs else None},
            "providers": [prov_mod.describe(load_provider(pid), secrets_store.has_secret(db, pid)) for pid in prov_mod.PROVIDER_CLASSES],
            "cpu_count": os.cpu_count(),
            "disk_free_gb": round(shutil.disk_usage(root).free / 1e9, 1),
        }

    @app.get("/planner")
    def planner_info():
        return {"id": planner.id, "ai": False, "categories": supported_categories(), "styles": list(STYLE_PARAMS),
                "targets": TARGET_LIMITS, "stages": STAGES}

    @app.get("/settings")
    def get_settings():
        return {"blender_path": db.get_setting("blender_path"), "blender_timeout_s": db.get_setting("blender_timeout_s", BLENDER_TIMEOUT_S),
                "render_device": db.get_setting("render_device", "CPU")}

    @app.put("/settings")
    def put_settings(body: SettingsIn):
        if body.blender_path is not None:
            if body.blender_path and not blender.probe(body.blender_path):
                raise HTTPException(422, "That path is not a working Blender executable.")
            db.set_setting("blender_path", body.blender_path or None)
        if body.blender_timeout_s is not None:
            db.set_setting("blender_timeout_s", body.blender_timeout_s)
        if body.render_device is not None:
            db.set_setting("render_device", body.render_device)
        return get_settings()

    # ---------------------------------------------------------------- jobs
    @app.post("/jobs", status_code=201)
    def create_job(body: JobIn):
        quality = {**QUALITY_MODES[body.quality], "mode": body.quality, "device": db.get_setting("render_device", "CPU")}
        if body.provider != "rule-based":
            problems = load_provider(body.provider).problems()
            if problems:
                raise HTTPException(422, " ".join(problems))
            return jobs.submit(None, body.project, provider=body.provider, prompt=body.prompt, style=body.style, export_target=body.export_target, quality=quality)
        try:
            spec = planner.plan(body.prompt, body.style, body.export_target)
        except PlanError as exc:
            raise HTTPException(422, str(exc)) from exc
        return jobs.submit(spec, body.project, quality=quality)

    # ---------------------------------------------------------------- skills / ops / providers
    @app.get("/skills")
    def list_skills():
        from .skills import load_skills
        return [s.summary() for s in load_skills()]

    @app.get("/skills/retrieve")
    def preview_retrieval(prompt: str = Query(..., max_length=500), style: str = "stylized", target: str = "Roblox"):
        from .skills import retrieve
        return [{"id": s.id, "name": s.name, "score": sc, "reasons": r} for s, sc, r in retrieve(prompt, style, target=target)]

    @app.get("/ops")
    def list_ops():
        from .ops import LIMITS, MATERIAL_PRESETS, OPS
        return {"ops": OPS, "material_presets": MATERIAL_PRESETS, "limits": LIMITS}

    @app.get("/providers")
    def list_providers():
        return [prov_mod.describe(load_provider(pid), secrets_store.has_secret(db, pid)) for pid in prov_mod.PROVIDER_CLASSES]

    @app.put("/providers/{provider_id}")
    def configure_provider(provider_id: str, body: ProviderConfigIn):
        if provider_id not in prov_mod.PROVIDER_CLASSES:
            raise HTTPException(404, "Unknown provider")
        cfg = dict(db.get_setting(f"provider:{provider_id}", {}) or {})
        if body.model is not None:
            cfg["model"] = body.model.strip() or None
        if body.base_url is not None:
            url = body.base_url.strip().rstrip("/")
            if url and not re.fullmatch(r"https?://(127\.0\.0\.1|localhost|\[::1\]|[a-zA-Z0-9.-]+)(:\d{1,5})?", url):
                raise HTTPException(422, "Base URL must look like http://127.0.0.1:11434")
            cfg["base_url"] = url or None
        db.set_setting(f"provider:{provider_id}", cfg)
        if body.api_key is not None:
            if not prov_mod.PROVIDER_CLASSES[provider_id]().needs_key:
                raise HTTPException(422, "This provider does not use an API key (it uses its own sign-in).")
            try:
                secrets_store.set_secret(db, provider_id, body.api_key.strip())
            except secrets_store.SecretStoreError as exc:
                raise HTTPException(422, str(exc)) from exc
        return prov_mod.describe(load_provider(provider_id), secrets_store.has_secret(db, provider_id))

    @app.get("/providers/{provider_id}/models")
    def provider_models(provider_id: str):
        if provider_id not in prov_mod.PROVIDER_CLASSES:
            raise HTTPException(404, "Unknown provider")
        return load_provider(provider_id).list_models()

    @app.post("/providers/{provider_id}/test")
    def test_provider(provider_id: str):
        """Explicit, user-triggered connection test: sends one tiny structured request through the provider."""
        if provider_id not in prov_mod.PROVIDER_CLASSES:
            raise HTTPException(404, "Unknown provider")
        import tempfile
        import threading
        prov = load_provider(provider_id)
        problems = prov.problems()
        if problems:
            return {"ok": False, "error": " ".join(problems), "seconds": 0}
        schema = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"], "additionalProperties": False}
        t0 = time.time()
        with tempfile.TemporaryDirectory(dir=root / "jobs") as tmp:
            try:
                data, meta = prov.structured("You are a connection test. Reply with ok = true.", "Connection test: return {\"ok\": true}.",
                                             schema, Path(tmp), 120, threading.Event())
            except (prov_mod.ProviderError, prov_mod.ProviderCanceled) as exc:
                return {"ok": False, "error": str(exc), "seconds": round(time.time() - t0, 1)}
        return {"ok": bool(data.get("ok")), "seconds": round(time.time() - t0, 1), "meta": {k: v for k, v in meta.items() if k != "usage"}}

    @app.get("/jobs")
    def list_jobs(limit: int = Query(50, ge=1, le=500)):
        return jobs.list(limit)

    @app.get("/jobs/{job_id}")
    def get_job(job_id: str):
        job = jobs.get(job_id)
        if not job:
            raise HTTPException(404, "Job not found")
        return {**job, "logs": jobs.logs(job_id)}

    @app.post("/jobs/{job_id}/cancel")
    def cancel_job(job_id: str):
        job = jobs.cancel(job_id)
        if not job:
            raise HTTPException(404, "Job not found")
        return job

    # ---------------------------------------------------------------- assets
    def asset_out(row: dict) -> dict:
        v = db.one("SELECT version, report, created_at FROM asset_versions WHERE asset_id=? AND version=?", (row["id"], row["current_version"]))
        report = json.loads(v["report"]) if v else None
        base = f"/assets/{row['id']}/v/{row['current_version']}"
        rep = report or {}
        return {**row, "favorite": bool(row["favorite"]), "report": report,
                "files": {k: f"{base}/{f}" for k, f in rep.get("files", {}).items()},
                "maps": {k: f"{base}/{f}" for k, f in ((rep.get("textures") or {}).get("files") or {}).items()},
                "renders": {k: f"{base}/{f}" for k, f in ((rep.get("renders") or {}).get("files") or {}).items()}}

    @app.get("/assets")
    def list_assets(project: str | None = None, q: str | None = Query(None, max_length=200)):
        sql, params = "SELECT * FROM assets WHERE 1=1", []
        if project:
            sql += " AND project = ?"; params.append(project)
        if q:
            sql += " AND (name LIKE ? OR prompt LIKE ? OR category LIKE ?)"; params += [f"%{q}%"] * 3
        sql += " ORDER BY created_at DESC"
        return [asset_out(r) for r in db.all(sql, tuple(params))]

    @app.get("/assets/{asset_id}")
    def get_asset(asset_id: str):
        row = db.one("SELECT * FROM assets WHERE id=?", (asset_id,))
        if not row:
            raise HTTPException(404, "Asset not found")
        versions = db.all("SELECT version, job_id, created_at FROM asset_versions WHERE asset_id=? ORDER BY version", (asset_id,))
        return {**asset_out(row), "versions": versions}

    @app.patch("/assets/{asset_id}")
    def patch_asset(asset_id: str, body: AssetPatch):
        if not db.one("SELECT id FROM assets WHERE id=?", (asset_id,)):
            raise HTTPException(404, "Asset not found")
        if body.name is not None:
            db.execute("UPDATE assets SET name=? WHERE id=?", (body.name, asset_id))
        if body.favorite is not None:
            db.execute("UPDATE assets SET favorite=? WHERE id=?", (int(body.favorite), asset_id))
        return get_asset(asset_id)

    @app.get("/assets/{asset_id}/v/{version}/{name:path}")
    def asset_file(asset_id: str, version: int, name: str):
        if name not in ASSET_FILES and not SUBDIR_FILE.fullmatch(name):
            raise HTTPException(404, "Unknown file")
        v = db.one("SELECT dir FROM asset_versions WHERE asset_id=? AND version=?", (asset_id, version))
        if not v:
            raise HTTPException(404, "Version not found")
        base = Path(v["dir"]).resolve()
        path = (base / name).resolve()
        if base not in path.parents or not path.is_file():
            raise HTTPException(404, "File not found")
        inline = name == "thumbnail.png" or name.endswith(".png")
        return FileResponse(path, filename=None if inline else f"{asset_id}-v{version}-{name}")

    # ---------------------------------------------------------------- websocket
    @app.websocket("/ws")
    async def ws(socket: WebSocket):
        origin = socket.headers.get("origin")
        if origin and origin not in ALLOWED_ORIGINS:
            await socket.close(code=1008)
            return
        await socket.accept()
        q: asyncio.Queue = asyncio.Queue()
        hub.queues.add(q)
        try:
            await socket.send_json({"type": "hello", "version": __version__, "ts": time.time()})
            while True:
                event = await q.get()
                await socket.send_json(event)
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            hub.queues.discard(q)

    return app
