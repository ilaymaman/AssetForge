"""FastAPI application: REST + WebSocket. Binds to localhost only (see __main__)."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import re
import os
import shutil
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import billing
from . import __version__, blender, secrets_store
from . import providers as prov_mod
from .config import ALLOWED_ORIGINS, BLENDER_TIMEOUT_S, data_dir
from .db import Database
from .jobs import JobManager, STAGES
from .planner import QUALITY_MODES, STYLE_PARAMS, TARGET_LIMITS, PlanError, RuleBasedPlanner, supported_categories

STYLE_PATTERN = "^(stylized|lowpoly|studded|realistic|simulator|cartoon|stylized_realism|scifi|handpainted|voxel|custom_[a-z0-9]{8})$"
ASSET_FILES = {"model.glb", "model.fbx", "model.blend", "thumbnail.png", "report.json", "model_lod1.glb", "model_lod2.glb"}
SUBDIR_FILE = re.compile(r"(textures|renders)/[a-z_]{1,32}\.png")


class TokenAuth:
    """ASGI middleware: when a per-launch token is configured (desktop app), every request must carry it
    (X-AssetForge-Token header, or ?t= for URLs the browser loads directly: images, GLB files, WebSocket)."""

    def __init__(self, app, token: str):
        self.app = app
        self.token = token

    async def __call__(self, scope, receive, send):
        # /roblox/plugin/* is authenticated separately with scoped, revocable plugin tokens (see roblox_api.py)
        path = scope.get("path") or ""
        if scope["type"] in ("http", "websocket") and path != "/health" and not path.startswith("/roblox/plugin/") and scope.get("method") != "OPTIONS":
            from urllib.parse import parse_qs
            headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
            supplied = headers.get("x-assetforge-token") or (parse_qs(scope.get("query_string", b"").decode()).get("t") or [""])[0]
            if not hmac.compare_digest(supplied, self.token):
                if scope["type"] == "websocket":
                    await send({"type": "websocket.close", "code": 1008})
                    return
                body = b'{"detail":"Missing or invalid AssetForge token"}'
                await send({"type": "http.response.start", "status": 401, "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
                await send({"type": "http.response.body", "body": body})
                return
        await self.app(scope, receive, send)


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
    style: str = Field(pattern=STYLE_PATTERN)
    export_target: str = Field(default="Roblox", max_length=40)
    project: str = Field(default="Untitled Project", min_length=1, max_length=120)
    provider: str = Field(default="rule-based", pattern="^(rule-based|claude-code|codex|antigravity|gemini|openrouter|ollama)$")
    quality: str = Field(default="Standard", pattern="^(Fast|Standard|High Quality)$")
    references: list[str] = Field(default_factory=list, max_length=6)
    triangles: int | None = Field(default=None, ge=100, le=200000)
    materials: int | None = Field(default=None, ge=1, le=12)
    size: list[float] | None = Field(default=None, min_length=3, max_length=3)


class SettingsIn(BaseModel):
    blender_path: str | None = Field(default=None, max_length=1024)
    blender_timeout_s: int | None = Field(default=None, ge=30, le=3600)
    render_device: str | None = Field(default=None, pattern="^(CPU|GPU)$")
    review_provider: str | None = Field(default=None, max_length=40)
    obsidian_vault: str | None = Field(default=None, max_length=500)


class ProviderConfigIn(BaseModel):
    model: str | None = Field(default=None, max_length=200)
    base_url: str | None = Field(default=None, max_length=200)
    api_key: str | None = Field(default=None, max_length=500)


class AssetPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    favorite: bool | None = None
    status: str | None = Field(default=None, pattern="^(draft|approved|rejected)$")
    feedback: str | None = Field(default=None, max_length=2000)
    tags: list[str] | None = Field(default=None, max_length=20)
    collection: str | None = Field(default=None, max_length=80)


class ModifyIn(BaseModel):
    instruction: str = Field(min_length=3, max_length=1000)
    provider: str = Field(default="claude-code", pattern="^(claude-code|codex|antigravity|gemini|openrouter|ollama)$")
    quality: str = Field(default="Standard", pattern="^(Fast|Standard|High Quality)$")


class ReskinIn(BaseModel):
    variants: list[str] = Field(min_length=1, max_length=12)
    quality: str = Field(default="Standard", pattern="^(Fast|Standard|High Quality)$")
    collection: str | None = Field(default=None, max_length=80)


class BatchIn(BaseModel):
    prompts: list[str] = Field(min_length=1, max_length=50)
    style: str = Field(pattern=STYLE_PATTERN)
    export_target: str = Field(default="Roblox", max_length=40)
    project: str = Field(default="Untitled Project", min_length=1, max_length=120)
    provider: str = Field(default="rule-based", pattern="^(rule-based|claude-code|codex|antigravity|gemini|openrouter|ollama)$")
    quality: str = Field(default="Standard", pattern="^(Fast|Standard|High Quality)$")
    collection: str | None = Field(default=None, max_length=80)


class StyleCreateIn(BaseModel):
    base: str = Field(max_length=40)
    name: str = Field(min_length=1, max_length=60)
    copy_references: bool = True


class StyleRefIn(BaseModel):
    data_base64: str = Field(max_length=21_000_000)
    category: str = Field(default="general", max_length=30)
    tags: list[str] = Field(default_factory=list, max_length=10)


class AnalyzeIn(BaseModel):
    provider: str | None = Field(default=None, max_length=40)
    apply: bool = False


class UploadIn(BaseModel):
    name: str = Field(default="reference", max_length=120)
    data_base64: str = Field(max_length=21_000_000)


class ProjectIn(BaseModel):
    art_direction: dict


class SkillIn(BaseModel):
    manifest: dict
    doc: str = Field(max_length=60000)
    note: str | None = Field(default=None, max_length=200)


class EnabledIn(BaseModel):
    enabled: bool


class RollbackIn(BaseModel):
    stamp: str = Field(max_length=40)


class WorkflowIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=600)
    graph: dict


class WorkflowRunIn(BaseModel):
    prompt: str = Field(default="", max_length=2000)
    style: str | None = Field(default=None, max_length=40)
    asset_id: str | None = Field(default=None, max_length=40)
    uploads: list[str] = Field(default_factory=list, max_length=6)
    project: str = Field(default="Untitled Project", max_length=120)
    provider: str = Field(default="claude-code", max_length=40)
    quality: str = Field(default="Standard", pattern="^(Fast|Standard|High Quality)$")


class ApprovalIn(BaseModel):
    approve: bool
    note: str = Field(default="", max_length=500)


class KnowledgeIn(BaseModel):
    scope: str = Field(min_length=1, max_length=120)
    type: str = Field(max_length=40)
    title: str = Field(min_length=1, max_length=160)
    body: str = Field(max_length=50000)
    tags: list[str] = Field(default_factory=list, max_length=20)
    categories: list[str] = Field(default_factory=list, max_length=20)
    styles: list[str] = Field(default_factory=list, max_length=20)


class RestoreIn(BaseModel):
    version: int = Field(ge=1)


def create_app(data: Path | None = None) -> FastAPI:
    root = data or data_dir()
    for sub in ("assets", "jobs", "exports", "uploads"):
        (root / sub).mkdir(parents=True, exist_ok=True)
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

    def planner_factory(provider_id: str, role: str = "3d_artist"):
        """An AI planner acting as the agent configured for `role` (its instructions, skills, retry limit and
        optional provider/model override)."""
        from .ai import AIPlanner
        agent = agents.by_role(role) or {}
        pid = agent.get("provider") or provider_id
        prov = load_provider(pid)
        if agent.get("model"):
            prov.config.model = agent["model"]
        planner = AIPlanner(prov, max_attempts=3, timeout_s=float(db.get_setting("ai_timeout_s", 300)), agent=agent, skills=skill_store.all())
        planner.on_usage = lambda pid_, purpose, meta, **kw: billing.record(db, pid_, purpose, meta, **kw)
        return planner

    from .agents import AgentError, AgentStore
    from .skill_store import SkillError, SkillStore
    from .styles import StyleError, StyleLibrary
    styles = StyleLibrary(root)
    agents = AgentStore(db)
    skill_store = SkillStore(root)
    from .knowledge import KnowledgeError, KnowledgeStore
    kb = KnowledgeStore(db)
    jobs = JobManager(db, root, hub.publish, selected_blender, lambda: int(db.get_setting("blender_timeout_s", BLENDER_TIMEOUT_S)), planner_factory)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        hub.loop = asyncio.get_running_loop()
        jobs.start(workers=1)  # one Blender at a time: sized for modest GPUs (6 GB VRAM)
        import threading
        def warm():
            try:
                for pid in prov_mod.PROVIDER_CLASSES:
                    prov_mod.describe(load_provider(pid))
            except Exception:  # noqa: BLE001 — best effort; the app may already be shutting down
                pass
        threading.Thread(target=warm, daemon=True).start()  # warm detection cache
        yield
        jobs.stop()
        db.close()

    app = FastAPI(title="AssetForge Engine", version=__version__, lifespan=lifespan)
    token = os.environ.get("ASSETFORGE_TOKEN")
    if token:
        app.add_middleware(TokenAuth, token=token)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])
    app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Content-Type", "X-AssetForge-Token"])
    app.state.db, app.state.jobs, app.state.hub = db, jobs, hub
    from . import roblox_api
    from .roblox import RobloxBridge
    roblox_bridge = RobloxBridge(db, root / "exports", hub.publish)
    app.state.roblox = roblox_bridge
    roblox_api.register(app, db, roblox_bridge, hub.publish)

    # ---------------------------------------------------------------- system
    # identifies *this* engine process to the desktop app without revealing the token (sha256 prefix)
    launch_id = hashlib.sha256(token.encode()).hexdigest()[:16] if token else None

    @app.get("/health")
    def health():
        return {"ok": True, "version": __version__, "schema": db.schema_version(), "launch_id": launch_id}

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
                "render_device": db.get_setting("render_device", "CPU"), "review_provider": db.get_setting("review_provider"),
                "obsidian_vault": db.get_setting("obsidian_vault"), "obsidian_last_sync": db.get_setting("obsidian_last_sync")}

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
        if body.obsidian_vault is not None:
            if body.obsidian_vault and not Path(body.obsidian_vault).is_dir():
                raise HTTPException(422, "That folder does not exist")
            db.set_setting("obsidian_vault", body.obsidian_vault or None)
        if body.review_provider is not None:
            if body.review_provider and body.review_provider not in prov_mod.PROVIDER_CLASSES:
                raise HTTPException(422, "Unknown provider")
            db.set_setting("review_provider", body.review_provider or None)
        return get_settings()

    # ---------------------------------------------------------------- jobs
    @app.post("/jobs", status_code=201)
    def create_job(body: JobIn):
        constraints = {k: v for k, v in (("triangles", body.triangles), ("materials", body.materials), ("size", body.size)) if v}
        if body.size and not all(0.05 <= x <= 50 for x in body.size):
            raise HTTPException(422, "Size must be between 0.05 and 50 m per axis.")
        return submit_generate(body.prompt, body.style, body.export_target, body.project, body.provider, body.quality, None, constraints, body.references)

    def quality_for(mode: str) -> dict:
        return {**QUALITY_MODES[mode], "mode": mode, "device": db.get_setting("render_device", "CPU")}

    def pick_review_provider(job_provider: str | None) -> str | None:
        """Image-capable, ready provider: explicit setting, else the job's own provider, else the first ready one."""
        order = [db.get_setting("review_provider")] if db.get_setting("review_provider") else []
        if job_provider and job_provider != "rule-based":
            order.append(job_provider)
        order += [p for p in ("claude-code", "antigravity", "openrouter", "codex", "gemini", "ollama") if p not in order]
        for pid in order:
            if pid in prov_mod.PROVIDER_CLASSES:
                p = load_provider(pid)
                if p.sees_images() and not p.problems():
                    return pid
        return None

    def submit_generate(prompt, style, target, project, provider, quality_mode, collection, constraints=None, references=None):
        quality = quality_for(quality_mode)
        constraints = dict(constraints or {})
        # ---- style library + project art direction (spec §9.5-9.7)
        try:
            style_ref = style if style.startswith("custom_") else None
            base_style = styles.base_of(style)
            art = styles.art_direction(style)
            palette_override = styles.palette_override(style) if style_ref else {}
            refs = [str(p) for p in styles.select_references(style, prompt, k=3)]
        except StyleError as exc:
            raise HTTPException(422, str(exc)) from exc
        proj = project_art(project)
        if proj.get("guidelines"):
            art += "\n# Project art direction\n" + str(proj["guidelines"])[:2000] + "\n"
        if proj.get("palette") and not palette_override:
            palette_override = {k: c for k, c in zip(["primary", "secondary", "accent", "gem"], proj["palette"])}
            art += "- Project palette: " + ", ".join(proj["palette"]) + "\n"
        if proj.get("triangle_budget") and not constraints.get("triangles"):
            constraints["triangles"] = int(proj["triangle_budget"])
        km_access = (agents.by_role("3d_artist") or {}).get("knowledge") or {"project": True, "global": True}
        art += kb.as_prompt(kb.retrieve(project, prompt, style=base_style, stage="plan", access=km_access))
        review_knowledge = kb.as_prompt(kb.retrieve(project, prompt, style=base_style, stage="review",
                                                    access=(agents.by_role("quality_inspector") or {}).get("knowledge")))
        user_refs = []
        for uid in references or []:
            p = upload_path(uid)
            if not p:
                raise HTTPException(422, f"Unknown reference upload '{uid}'")
            user_refs.append(str(p))
        style = base_style
        extra = {"kind": "generate", "collection": collection, "constraints": constraints, "style_ref": style_ref,
                 "art_direction": art, "references": user_refs + refs, "review_knowledge": review_knowledge,
                 "review_provider": pick_review_provider(provider) if quality.get("review") else None}
        if provider != "rule-based":
            problems = load_provider(provider).problems()
            if problems:
                raise HTTPException(422, " ".join(problems))
            return jobs.submit(None, project, provider=provider, prompt=prompt, style=style, export_target=target, quality=quality, extra=extra)
        try:
            spec = planner.plan(prompt, style, target, palette_override=palette_override or None)
        except PlanError as exc:
            raise HTTPException(422, str(exc)) from exc
        if user_refs:
            spec.notes.append("Reference images are only used by AI providers; the rule-based planner ignores them.")
        return jobs.submit(spec, project, quality=quality, extra=extra)

    # ---------------------------------------------------------------- uploads (user reference images)
    upload_dir = root / "uploads"
    upload_dir.mkdir(exist_ok=True)

    def upload_path(uid: str) -> Path | None:
        if not re.fullmatch(r"[a-f0-9]{16}\.(png|jpg|webp)", uid):
            return None
        p = upload_dir / uid
        return p if p.is_file() else None

    @app.post("/uploads", status_code=201)
    def upload(body: UploadIn):
        import base64 as _b64
        from .styles import _image_kind
        try:
            data = _b64.b64decode(body.data_base64.split(",")[-1], validate=True)
        except ValueError as exc:
            raise HTTPException(422, "Invalid base64 image data") from exc
        kind = _image_kind(data)
        if not kind or len(data) > 15 * 1024 * 1024:
            raise HTTPException(422, "Only PNG, JPEG or WebP images up to 15 MB")
        uid = f"{uuid.uuid4().hex[:16]}.{kind}"
        (upload_dir / uid).write_bytes(data)
        return {"id": uid, "url": f"/uploads/{uid}"}

    @app.get("/uploads/{uid}")
    def get_upload(uid: str):
        p = upload_path(uid)
        if not p:
            raise HTTPException(404, "Upload not found")
        return FileResponse(p)

    # ---------------------------------------------------------------- styles (spec §9)
    def style_out(s: dict) -> dict:
        return {**s, "references": [{**r, "url": f"/styles/{s['id']}/files/{r['file']}"} for r in s.get("references", [])]}

    @app.get("/styles")
    def list_styles():
        return [style_out(s) for s in styles.list()]

    @app.get("/styles/{sid}")
    def get_style(sid: str):
        try:
            return style_out(styles.get(sid))
        except StyleError as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.get("/styles/{sid}/files/{rel:path}")
    def style_file(sid: str, rel: str):
        try:
            return FileResponse(styles.ref_path(sid, rel))
        except StyleError as exc:
            raise HTTPException(404, str(exc)) from exc

    def _style_call(fn, *a, status=422):
        try:
            return style_out(fn(*a))
        except StyleError as exc:
            raise HTTPException(status, str(exc)) from exc

    @app.post("/styles", status_code=201)
    def create_style(body: StyleCreateIn):
        return _style_call(styles.create, body.base, body.name, body.copy_references)

    @app.patch("/styles/{sid}")
    def patch_style(sid: str, fields: dict):
        return _style_call(styles.update, sid, fields)

    @app.delete("/styles/{sid}")
    def delete_style(sid: str):
        try:
            styles.delete(sid)
        except StyleError as exc:
            raise HTTPException(422, str(exc)) from exc
        return {"deleted": sid}

    @app.post("/styles/{sid}/references", status_code=201)
    def add_style_ref(sid: str, body: StyleRefIn):
        import base64 as _b64
        try:
            data = _b64.b64decode(body.data_base64.split(",")[-1], validate=True)
        except ValueError as exc:
            raise HTTPException(422, "Invalid base64 image data") from exc
        return _style_call(styles.add_reference, sid, data, body.category, body.tags)

    @app.delete("/styles/{sid}/references/{rel:path}")
    def remove_style_ref(sid: str, rel: str):
        return _style_call(styles.remove_reference, sid, rel)

    @app.get("/styles/{sid}/export")
    def export_style(sid: str):
        from fastapi.responses import Response
        try:
            data = styles.export_zip(sid)
        except StyleError as exc:
            raise HTTPException(404, str(exc)) from exc
        return Response(data, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{sid}.afstyle.zip"'})

    @app.post("/styles/import", status_code=201)
    def import_style(body: UploadIn):
        import base64 as _b64
        try:
            data = _b64.b64decode(body.data_base64.split(",")[-1], validate=True)
        except ValueError as exc:
            raise HTTPException(422, "Invalid base64 data") from exc
        return _style_call(styles.import_zip, data)

    @app.post("/styles/{sid}/analyze")
    def analyze_style(sid: str, body: AnalyzeIn):
        """Vision-AI extraction of a style's characteristics from its references (user-triggered; uses the provider's quota)."""
        import tempfile
        import threading
        try:
            style = styles.get(sid)
        except StyleError as exc:
            raise HTTPException(404, str(exc)) from exc
        pid = body.provider or pick_review_provider(None)
        if not pid:
            raise HTTPException(422, "No image-capable AI provider is ready.")
        from .ai import AIPlanner, ProviderCanceled, ProviderError
        images = [styles.ref_path(sid, r["file"]) for r in style.get("references", [])][:6]
        with tempfile.TemporaryDirectory(dir=root / "jobs") as tmp:
            try:
                result = planner_factory(pid, "art_director").analyze_style(images, Path(tmp), threading.Event())
            except (ProviderError, ProviderCanceled) as exc:
                raise HTTPException(422, str(exc)) from exc
        out = {"provider": pid, "analysis": result}
        if body.apply and sid.startswith("custom_"):
            fields = {k: result[k] for k in ("shape_language", "silhouette", "proportions", "bevels", "materials", "textures", "positive", "negative") if result.get(k)}
            if result.get("palette"):
                fields["palette"] = result["palette"]
            out["style"] = _style_call(styles.update, sid, fields)
        return out

    # ---------------------------------------------------------------- projects + art direction (spec §9.5)
    def project_art(name: str) -> dict:
        row = db.one("SELECT art_direction FROM projects WHERE name=?", (name,))
        return json.loads(row["art_direction"]) if row else {}

    @app.get("/projects")
    def list_projects():
        names = {r["name"] for r in db.all("SELECT name FROM projects")} | {r["project"] for r in db.all("SELECT DISTINCT project FROM assets")}
        return [{"name": n, "art_direction": project_art(n), "assets": db.one("SELECT COUNT(*) AS c FROM assets WHERE project=?", (n,))["c"]} for n in sorted(names)]

    @app.put("/projects/{name}")
    def put_project(name: str, body: ProjectIn):
        ad = body.art_direction
        allowed = {"style", "guidelines", "palette", "triangle_budget", "notes"}
        if set(ad) - allowed:
            raise HTTPException(422, f"Unknown fields: {sorted(set(ad) - allowed)}")
        if "palette" in ad and (not isinstance(ad["palette"], list) or not all(isinstance(c, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", c) for c in ad["palette"])):
            raise HTTPException(422, "Palette must be a list of #rrggbb colors")
        if ad.get("triangle_budget") is not None and not (isinstance(ad["triangle_budget"], int) and 100 <= ad["triangle_budget"] <= 200000):
            raise HTTPException(422, "Triangle budget must be 100-200000")
        if len(json.dumps(ad)) > 8000:
            raise HTTPException(422, "Art direction is too large")
        if not 1 <= len(name) <= 120:
            raise HTTPException(422, "Invalid project name")
        db.execute("INSERT INTO projects(name, created_at, art_direction) VALUES (?, ?, ?) ON CONFLICT(name) DO UPDATE SET art_direction=excluded.art_direction",
                   (name, time.time(), json.dumps(ad)))
        return {"name": name, "art_direction": ad}

    @app.post("/batch", status_code=201)
    def batch(body: BatchIn):
        """Queue several generations sharing style, target, quality and collection. Each is validated individually."""
        out, errors = [], []
        for i, prompt in enumerate(body.prompts):
            try:
                out.append(submit_generate(prompt, body.style, body.export_target, body.project, body.provider, body.quality,
                                           body.collection or f"Batch {time.strftime('%Y-%m-%d %H:%M')}"))
            except HTTPException as exc:
                errors.append({"index": i, "prompt": prompt, "error": exc.detail})
        return {"jobs": out, "errors": errors}

    @app.get("/variants")
    def list_variants():
        from .variants import VARIANTS
        return list(VARIANTS)

    @app.post("/assets/{asset_id}/reskin", status_code=201)
    def reskin(asset_id: str, body: ReskinIn):
        from .variants import VARIANTS
        src = db.one("SELECT * FROM assets WHERE id=?", (asset_id,))
        if not src:
            raise HTTPException(404, "Asset not found")
        bad = [v for v in body.variants if v not in VARIANTS]
        if bad:
            raise HTTPException(422, f"Unknown variants: {', '.join(bad)}")
        quality = quality_for(body.quality)
        quality["review"] = False  # geometry is locked: a reskin is verified by hashes, not by an AI review
        out = []
        for v in body.variants:
            out.append(jobs.submit(None, src["project"], provider="rule-based", prompt=f"{v} reskin of {src['name']}", style=src["style"],
                                   export_target=src["export_target"], quality=quality,
                                   extra={"kind": "reskin", "asset_id": asset_id, "variant": v, "collection": body.collection}))
        return out

    @app.post("/assets/{asset_id}/modify", status_code=201)
    def modify(asset_id: str, body: ModifyIn):
        src = db.one("SELECT * FROM assets WHERE id=?", (asset_id,))
        if not src:
            raise HTTPException(404, "Asset not found")
        problems = load_provider(body.provider).problems()
        if problems:
            raise HTTPException(422, " ".join(problems))
        quality = quality_for(body.quality)
        return jobs.submit(None, src["project"], provider=body.provider, prompt=body.instruction, style=src["style"], export_target=src["export_target"],
                           quality=quality, extra={"kind": "modify", "asset_id": asset_id, "instruction": body.instruction,
                                                   "review_provider": pick_review_provider(body.provider) if quality.get("review") else None})

    @app.post("/assets/{asset_id}/restore")
    def restore(asset_id: str, body: RestoreIn):
        if not db.one("SELECT 1 AS x FROM asset_versions WHERE asset_id=? AND version=?", (asset_id, body.version)):
            raise HTTPException(404, "Version not found")
        db.execute("UPDATE assets SET current_version=? WHERE id=?", (body.version, asset_id))
        hub.publish({"type": "asset", "asset_id": asset_id})
        return get_asset(asset_id)

    @app.post("/assets/{asset_id}/duplicate", status_code=201)
    def duplicate(asset_id: str):
        src = db.one("SELECT * FROM assets WHERE id=?", (asset_id,))
        if not src:
            raise HTTPException(404, "Asset not found")
        v = db.one("SELECT * FROM asset_versions WHERE asset_id=? AND version=?", (asset_id, src["current_version"]))
        new_id = uuid.uuid4().hex[:12]
        dst = root / "assets" / new_id / "v1"
        shutil.copytree(v["dir"], dst)
        now = time.time()
        db.execute("INSERT INTO assets(id, project, name, category, style, prompt, export_target, current_version, created_at, parent_id, collection, tags) "
                   "VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?)",
                   (new_id, src["project"], (src["name"] + " (copy)")[:80], src["category"], src["style"], src["prompt"], src["export_target"], now,
                    asset_id, src["collection"], src["tags"]))
        db.execute("INSERT INTO asset_versions(asset_id, version, job_id, dir, spec, report, created_at, kind, change_summary) VALUES (?, 1, NULL, ?, ?, ?, ?, 'duplicate', ?)",
                   (new_id, str(dst), v["spec"], v["report"], now, f"Duplicated from {asset_id} v{src['current_version']}"))
        hub.publish({"type": "asset", "asset_id": new_id})
        return get_asset(new_id)

    @app.delete("/assets/{asset_id}")
    def delete_asset(asset_id: str):
        if not db.one("SELECT id FROM assets WHERE id=?", (asset_id,)):
            raise HTTPException(404, "Asset not found")
        db.execute("DELETE FROM asset_versions WHERE asset_id=?", (asset_id,))
        db.execute("DELETE FROM assets WHERE id=?", (asset_id,))
        shutil.rmtree(root / "assets" / asset_id, ignore_errors=True)
        hub.publish({"type": "asset_deleted", "asset_id": asset_id})
        return {"deleted": asset_id}

    # ---------------------------------------------------------------- skills / ops / providers
    @app.get("/skills")
    def list_skills():
        return [skill_store.describe(s) for s in skill_store.all()]

    @app.get("/skills/retrieve")
    def preview_retrieval(prompt: str = Query(..., max_length=500), style: str = "stylized", target: str = "Roblox"):
        from .skills import retrieve
        return [{"id": s.id, "name": s.name, "score": sc, "reasons": r} for s, sc, r in retrieve(prompt, styles.base_of(style) if style.startswith("custom_") else style,
                                                                                            target=target, skills=skill_store.all())]

    def _skill(fn, *a):
        try:
            return skill_store.describe(fn(*a))
        except SkillError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get("/skills/{sid}")
    def get_skill(sid: str):
        return _skill(skill_store.get, sid)

    @app.put("/skills/{sid}")
    def put_skill(sid: str, body: SkillIn):
        return _skill(skill_store.save, sid, body.manifest, body.doc, body.note or "edit")

    @app.post("/skills/{sid}/enabled")
    def skill_enabled(sid: str, body: EnabledIn):
        return _skill(skill_store.set_enabled, sid, body.enabled)

    @app.post("/skills/{sid}/rollback")
    def skill_rollback(sid: str, body: RollbackIn):
        return _skill(skill_store.rollback, sid, body.stamp)

    @app.post("/skills/{sid}/reset")
    def skill_reset(sid: str):
        return _skill(skill_store.reset_builtin, sid)

    @app.delete("/skills/{sid}")
    def skill_delete(sid: str):
        try:
            skill_store.delete(sid)
        except SkillError as exc:
            raise HTTPException(422, str(exc)) from exc
        return {"deleted": sid}

    @app.get("/skills/{sid}/export")
    def skill_export(sid: str):
        from fastapi.responses import Response
        try:
            return Response(skill_store.export_zip(sid), media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{sid}.afskill.zip"'})
        except SkillError as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.post("/skills/import", status_code=201)
    def skill_import(body: UploadIn):
        import base64 as _b64
        try:
            data = _b64.b64decode(body.data_base64.split(",")[-1], validate=True)
        except ValueError as exc:
            raise HTTPException(422, "Invalid base64 data") from exc
        return _skill(skill_store.import_zip, data)

    # ---------------------------------------------------------------- knowledge (spec §18)
    def learn_from_feedback(asset_id: str, status: str, feedback: str | None):
        a = db.one("SELECT * FROM assets WHERE id=?", (asset_id,))
        if not a:
            return
        kb.record_feedback(a, status, feedback)
        if status != "rejected" or not feedback:
            return
        existing = [e["title"] for e in kb.list(scope=a["project"], type_="generation_preference")]

        def propose():
            km = agents.by_role("knowledge_manager")
            pid = (km or {}).get("provider") or pick_review_provider(None)
            if km and pid:
                import tempfile
                import threading
                try:
                    with tempfile.TemporaryDirectory(dir=root / "jobs") as tmp:
                        d = planner_factory(pid, "knowledge_manager").propose_guideline(dict(a), feedback, existing, Path(tmp), threading.Event())
                    kb.propose_guideline(a["project"], str(d.get("guideline", ""))[:600] or f"Avoid: {feedback}", str(d.get("rationale", ""))[:600],
                                         categories=[c for c in d.get("categories", []) if isinstance(c, str)] or [a["category"]], styles=[a["style"]],
                                         promote_to_global=bool(d.get("promote_to_global")), target_skill=d.get("target_skill"), source=f"knowledge-manager:{pid}")
                    hub.publish({"type": "knowledge"})
                    return
                except Exception:  # noqa: BLE001 — fall back to a deterministic proposal
                    pass
            kb.propose_guideline(a["project"], f"For {a['style']} {a['category']} assets in this project, avoid: {feedback}",
                                 "Derived directly from explicit user feedback (no AI provider was available).",
                                 categories=[a["category"]], styles=[a["style"]], source="knowledge-manager:rules")
            hub.publish({"type": "knowledge"})

        import threading
        threading.Thread(target=propose, daemon=True).start()

    def _kb(fn, *a):
        try:
            return fn(*a)
        except KnowledgeError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get("/knowledge")
    def list_knowledge(scope: str | None = None, status: str | None = "active", type: str | None = None, q: str | None = Query(None, max_length=200)):
        return kb.list(scope, None if status == "all" else status, type, q)

    @app.post("/knowledge", status_code=201)
    def add_knowledge(body: KnowledgeIn):
        return _kb(kb.add, body.scope, body.type, body.title, body.body, body.tags, body.categories, body.styles, "active", "user")

    @app.put("/knowledge/{eid}")
    def update_knowledge(eid: str, body: dict):
        return _kb(kb.update, eid, body, "edited in UI")

    @app.delete("/knowledge/{eid}")
    def delete_knowledge(eid: str):
        _kb(kb.delete, eid)
        return {"deleted": eid}

    @app.get("/knowledge/{eid}/history")
    def knowledge_history(eid: str):
        return kb.history(eid)

    @app.post("/knowledge/{eid}/rollback")
    def knowledge_rollback(eid: str, body: dict):
        return _kb(kb.rollback, eid, int(body.get("version", 0)))

    @app.post("/knowledge/{eid}/accept")
    def accept_knowledge(eid: str, body: dict | None = None):
        fields = {"status": "active", **{k: v for k, v in (body or {}).items() if k in ("title", "body", "categories", "styles", "tags")}}
        return _kb(kb.update, eid, fields, "accepted proposal")

    @app.post("/knowledge/{eid}/reject")
    def reject_knowledge(eid: str):
        return _kb(kb.update, eid, {"status": "archived"}, "rejected proposal")

    @app.post("/knowledge/{eid}/promote")
    def promote_knowledge(eid: str, body: dict):
        """Explicit, reviewed promotion of a project guideline into a global skill (new skill version, rollback available)."""
        e = _kb(kb.get, eid)
        if e["status"] != "active":
            raise HTTPException(422, "Accept the guideline before promoting it")
        sid = str(body.get("skill_id") or "")
        try:
            s = skill_store.get(sid)
            skill_store.save(sid, s.manifest, s.doc.rstrip() + f"\n\n## Learned guideline (promoted from {e['scope']})\n- {e['title']}\n", note=f"promoted knowledge {eid}")
        except SkillError as exc:
            raise HTTPException(422, str(exc)) from exc
        return _kb(kb.update, eid, {"meta": {**e["meta"], "promoted_to": sid}}, f"promoted to skill {sid}")

    @app.get("/knowledge-retrieve")
    def preview_knowledge(project: str, prompt: str = "", style: str | None = None, category: str | None = None, stage: str = "plan"):
        return [{**e, "score": sc, "reasons": r} for e, sc, r in kb.retrieve(project, prompt, category, style, stage)]

    @app.post("/knowledge/obsidian/sync")
    def obsidian_sync():
        vault = db.get_setting("obsidian_vault")
        if not vault:
            raise HTTPException(422, "Set your Obsidian vault folder first")
        assets_out = []
        for a in db.all("SELECT * FROM assets"):
            v = db.one("SELECT dir, report, review FROM asset_versions WHERE asset_id=? AND version=?", (a["id"], a["current_version"]))
            if v:
                assets_out.append({**a, "report": json.loads(v["report"]), "review": json.loads(v["review"]) if v["review"] else None,
                                   "_thumbnail": str(Path(v["dir"]) / "thumbnail.png")})
        r = _kb(kb.obsidian_sync, Path(vault), assets_out)
        db.set_setting("obsidian_last_sync", time.time())
        return r

    # ---------------------------------------------------------------- workflows (spec §6.4)
    from . import workflows as wf

    def _wf_out(r: dict) -> dict:
        g = json.loads(r["graph"])
        runs = db.all("SELECT id, status, created_at, error FROM jobs WHERE kind='workflow' AND meta LIKE ? ORDER BY created_at DESC LIMIT 10", (f'%"workflow_id": "{r["id"]}"%',))
        return {"id": r["id"], "name": r["name"], "description": r["description"], "graph": g, "version": r["version"], "updated_at": r["updated_at"],
                "errors": wf.validate_graph(g), "runs": runs}

    @app.get("/workflow-nodes")
    def workflow_nodes():
        return wf.NODE_TYPES

    @app.get("/workflow-templates")
    def workflow_templates():
        return [{**t, "errors": wf.validate_graph(t["graph"])} for t in wf.templates()]

    @app.get("/workflows")
    def list_workflows():
        return [_wf_out(r) for r in db.all("SELECT * FROM workflows ORDER BY updated_at DESC")]

    def _check_graph_size(g: dict):
        if len(json.dumps(g)) > 200_000:
            raise HTTPException(422, "Workflow is too large")

    @app.post("/workflows", status_code=201)
    def create_workflow(body: WorkflowIn):
        _check_graph_size(body.graph)
        wid = "wf_" + uuid.uuid4().hex[:10]
        now = time.time()
        db.execute("INSERT INTO workflows(id, name, description, graph, version, created_at, updated_at) VALUES (?, ?, ?, ?, 1, ?, ?)",
                   (wid, body.name, body.description, json.dumps(body.graph), now, now))
        return _wf_out(db.one("SELECT * FROM workflows WHERE id=?", (wid,)))

    @app.put("/workflows/{wid}")
    def save_workflow(wid: str, body: WorkflowIn):
        _check_graph_size(body.graph)
        if not db.one("SELECT id FROM workflows WHERE id=?", (wid,)):
            raise HTTPException(404, "Workflow not found")
        db.execute("UPDATE workflows SET name=?, description=?, graph=?, version=version+1, updated_at=? WHERE id=?",
                   (body.name, body.description, json.dumps(body.graph), time.time(), wid))
        return _wf_out(db.one("SELECT * FROM workflows WHERE id=?", (wid,)))

    @app.post("/workflows/{wid}/duplicate", status_code=201)
    def duplicate_workflow(wid: str):
        r = db.one("SELECT * FROM workflows WHERE id=?", (wid,))
        if not r:
            raise HTTPException(404, "Workflow not found")
        return create_workflow(WorkflowIn(name=(r["name"] + " (copy)")[:80], description=r["description"], graph=json.loads(r["graph"])))

    @app.delete("/workflows/{wid}")
    def delete_workflow(wid: str):
        db.execute("DELETE FROM workflows WHERE id=?", (wid,))
        return {"deleted": wid}

    @app.post("/workflows/{wid}/run", status_code=201)
    def run_workflow(wid: str, body: WorkflowRunIn):
        r = db.one("SELECT * FROM workflows WHERE id=?", (wid,))
        if not r:
            raise HTTPException(404, "Workflow not found")
        g = json.loads(r["graph"])
        errs = wf.validate_graph(g)
        if errs:
            raise HTTPException(422, "Workflow is invalid: " + "; ".join(errs[:6]))
        for uid in body.uploads:
            if not upload_path(uid):
                raise HTTPException(422, f"Unknown upload {uid}")
        meta = {"kind": "workflow", "workflow_id": wid, "workflow": {"name": r["name"], "graph": g, "version": r["version"]},
                "inputs": {"prompt": body.prompt, "style": body.style, "asset_id": body.asset_id, "uploads": body.uploads},
                "quality_mode": body.quality, "provider": body.provider}
        job = jobs.submit(None, body.project, provider=body.provider, prompt=body.prompt or f"Workflow: {r['name']}", style=body.style or "stylized",
                          quality={"review": False}, extra=meta)
        return job

    @app.post("/jobs/{job_id}/approval")
    def approve_job(job_id: str, body: ApprovalIn):
        if not jobs.approve(job_id, body.approve, body.note):
            raise HTTPException(409, "This job is not waiting for approval")
        return {"ok": True}

    def project_knowledge(project: str, prompt: str) -> str:
        ad = project_art(project)
        parts = [f"# Project art direction ({project})\n{ad.get('guidelines', '')}" if ad.get("guidelines") else ""]
        if ad.get("palette"):
            parts.append("Project palette: " + ", ".join(ad["palette"]))
        parts.append(kb.as_prompt(kb.retrieve(project, prompt, stage="plan")))
        return "\n".join(p for p in parts if p)

    jobs.workflow_ctx.update({"styles": styles, "rule_planner": planner, "upload_path": lambda u: upload_path(u), "quality_for": quality_for,
                              "pick_review_provider": pick_review_provider, "project_knowledge": project_knowledge})

    # ---------------------------------------------------------------- agents (spec §6.5)
    def _agent_out(a: dict) -> dict:
        act = db.all("SELECT job_id, action, provider, ok, seconds, error, ts FROM agent_activity WHERE agent_id=? ORDER BY ts DESC LIMIT 20", (a["id"],))
        return {**a, "activity": act}

    @app.get("/agents")
    def list_agents():
        return [_agent_out(a) for a in agents.list()]

    @app.put("/agents/{aid}")
    def put_agent(aid: str, body: dict):
        try:
            return _agent_out(agents.save({**body, "id": aid}))
        except AgentError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.post("/agents", status_code=201)
    def create_agent(body: dict):
        try:
            return _agent_out(agents.save(body, create=True))
        except (AgentError, KeyError) as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.post("/agents/{aid}/reset")
    def reset_agent(aid: str):
        try:
            return _agent_out(agents.reset(aid))
        except AgentError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.delete("/agents/{aid}")
    def delete_agent(aid: str):
        try:
            agents.delete(aid)
        except AgentError as exc:
            raise HTTPException(422, str(exc)) from exc
        return {"deleted": aid}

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
        billing.record(db, provider_id, "connection_test", meta, model=prov.config.model, duration_ms=int((time.time() - t0) * 1000))
        return {"ok": bool(data.get("ok")), "seconds": round(time.time() - t0, 1), "meta": {k: v for k, v in meta.items() if k != "usage"}}

    # ---------------------------------------------------------------- billing (AI usage ledger)
    @app.get("/billing/summary")
    def billing_summary(days: int = Query(30, ge=1, le=365)):
        return billing.summary(db, days)

    @app.get("/billing/generations")
    def billing_generations(limit: int = Query(100, ge=1, le=500)):
        return billing.generations(db, limit)

    @app.get("/billing/other")
    def billing_other(limit: int = Query(50, ge=1, le=500)):
        return billing.other_usage(db, limit)

    @app.get("/jobs/{job_id}/usage")
    def job_usage(job_id: str):
        if not jobs.get(job_id):
            raise HTTPException(404, "Job not found")
        return billing.for_job(db, job_id)

    @app.get("/assets/{asset_id}/usage")
    def asset_usage(asset_id: str):
        if not db.one("SELECT id FROM assets WHERE id=?", (asset_id,)):
            raise HTTPException(404, "Asset not found")
        return billing.for_asset(db, asset_id)

    @app.get("/jobs")
    def list_jobs(limit: int = Query(50, ge=1, le=500)):
        return jobs.list(limit)

    @app.get("/jobs/{job_id}")
    def get_job(job_id: str):
        job = jobs.get(job_id)
        if not job:
            raise HTTPException(404, "Job not found")
        return {**job, "logs": jobs.logs(job_id)}

    @app.post("/jobs/{job_id}/retry", status_code=201)
    def retry_job(job_id: str):
        job = jobs.retry(job_id)
        if not job:
            raise HTTPException(409, "Only failed or canceled jobs can be retried")
        return job

    @app.get("/diagnostics")
    def run_diagnostics():
        from . import diagnostics
        return diagnostics.run(db, root, lambda: blender.detect(db.get_setting("blender_path")),
                               lambda: [prov_mod.describe(load_provider(pid), secrets_store.has_secret(db, pid)) for pid in prov_mod.PROVIDER_CLASSES],
                               lambda: app.state.roblox_config())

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
        vrow = db.one("SELECT review, kind, change_summary FROM asset_versions WHERE asset_id=? AND version=?", (row["id"], row["current_version"])) or {}
        return {**row, "favorite": bool(row["favorite"]), "report": report, "tags": json.loads(row.get("tags") or "[]"),
                "review": json.loads(vrow["review"]) if vrow.get("review") else None, "version_kind": vrow.get("kind"),
                "change_summary": vrow.get("change_summary"),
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
        versions = []
        for v in db.all("SELECT version, job_id, created_at, kind, change_summary, review, report FROM asset_versions WHERE asset_id=? ORDER BY version", (asset_id,)):
            rep = json.loads(v["report"])
            base = f"/assets/{asset_id}/v/{v['version']}"
            versions.append({"version": v["version"], "job_id": v["job_id"], "created_at": v["created_at"], "kind": v["kind"],
                             "change_summary": v["change_summary"], "review": json.loads(v["review"]) if v["review"] else None,
                             "triangles": rep["stats"]["triangles"], "technical_score": rep["summary"]["technical_score"],
                             "geometry_hash": rep["stats"].get("geometry_hash"),
                             "thumbnail": f"{base}/thumbnail.png", "glb": f"{base}/model.glb"})
        children = db.all("SELECT id, name, variant FROM assets WHERE parent_id=? ORDER BY created_at", (asset_id,))
        return {**asset_out(row), "versions": versions, "children": children}

    @app.patch("/assets/{asset_id}")
    def patch_asset(asset_id: str, body: AssetPatch):
        if not db.one("SELECT id FROM assets WHERE id=?", (asset_id,)):
            raise HTTPException(404, "Asset not found")
        if body.name is not None:
            db.execute("UPDATE assets SET name=? WHERE id=?", (body.name, asset_id))
        if body.favorite is not None:
            db.execute("UPDATE assets SET favorite=? WHERE id=?", (int(body.favorite), asset_id))
        if body.status is not None:
            db.execute("UPDATE assets SET status=? WHERE id=?", (body.status, asset_id))
            if body.status in ("approved", "rejected"):
                learn_from_feedback(asset_id, body.status, body.feedback)
        if body.feedback is not None:
            db.execute("UPDATE assets SET feedback=? WHERE id=?", (body.feedback.strip() or None, asset_id))
        if body.tags is not None:
            db.execute("UPDATE assets SET tags=? WHERE id=?", (json.dumps([t.strip()[:30] for t in body.tags if t.strip()]), asset_id))
        if body.collection is not None:
            db.execute("UPDATE assets SET collection=? WHERE id=?", (body.collection.strip() or None, asset_id))
        hub.publish({"type": "asset", "asset_id": asset_id})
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
