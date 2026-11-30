"""HTTP routes for the Roblox Studio integration (Milestone 9).

Two audiences:
- /roblox/plugin/*  → the Studio plugin, authenticated with a scoped plugin token (X-AssetForge-Plugin header).
                      Read-only library access plus *requesting* uploads. Never approves or publishes.
- /roblox/*         → the desktop app (main per-launch token): settings, pairing, approvals, plugin install.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Query
from pydantic import BaseModel, Field

from . import secrets_store
from .db import Database
from .roblox import METERS_PER_STUD, OpenCloud, RobloxBridge, RobloxError, image_payload, mesh_payload

PLUGIN_SOURCE_DIR = Path(__file__).resolve().parents[2] / "integrations" / "roblox-plugin"
MAPS = {"thumbnail": "thumbnail.png", "color": "textures/color.png", "normal": "textures/normal.png",
        "roughness": "textures/roughness.png", "metalness": "textures/metalness.png"}


def plugin_file() -> Path:
    return Path(os.environ.get("ASSETFORGE_PLUGIN_FILE") or PLUGIN_SOURCE_DIR / "build" / "AssetForge.rbxm")


def roblox_plugins_dir() -> Path:
    override = os.environ.get("ASSETFORGE_ROBLOX_PLUGINS_DIR")
    if override:
        return Path(override)
    base = os.environ.get("LOCALAPPDATA") if sys.platform == "win32" else str(Path.home() / "Documents")
    return Path(base or Path.home()) / "Roblox" / "Plugins"


class PairIn(BaseModel):
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")
    label: str = Field(default="Roblox Studio", max_length=60)


class RobloxSettingsIn(BaseModel):
    api_key: str | None = Field(default=None, max_length=4000)
    creator_type: str | None = Field(default=None, pattern="^(user|group)$")
    creator_id: str | None = Field(default=None, pattern=r"^\d{0,20}$")


class UploadIn(BaseModel):
    asset_id: str = Field(max_length=40)
    version: int = Field(ge=1)
    approve: bool = False  # the app's confirm dialog = explicit approval


def register(app: FastAPI, db: Database, bridge: RobloxBridge, publish) -> None:
    def cloud() -> OpenCloud:
        try:
            key = secrets_store.get_secret(db, "roblox-open-cloud")
        except secrets_store.SecretStoreError as exc:
            raise RobloxError(str(exc)) from exc
        if not key:
            raise RobloxError("Add a Roblox Open Cloud API key in Settings → Roblox first.")
        return OpenCloud(key, db.get_setting("roblox_creator_type", "user"), db.get_setting("roblox_creator_id", ""))

    if bridge.cloud_factory is None:
        bridge.cloud_factory = cloud

    def spm() -> float:
        return 1 / METERS_PER_STUD

    def version_row(asset_id: str, version: int) -> dict:
        v = db.one("SELECT * FROM asset_versions WHERE asset_id=? AND version=?", (asset_id, version))
        if not v:
            raise HTTPException(404, "Version not found")
        return v

    def asset_row(asset_id: str) -> dict:
        a = db.one("SELECT * FROM assets WHERE id=?", (asset_id,))
        if not a:
            raise HTTPException(404, "Asset not found")
        return a

    def studs(report: dict) -> list[float]:
        d = (report.get("stats") or {}).get("dimensions") or [0, 0, 0]  # Blender X, Y(depth), Z(up) in metres
        return [round(d[0] * spm(), 3), round(d[2] * spm(), 3), round(d[1] * spm(), 3)]  # Roblox X, Y(up), Z

    def summary(a: dict) -> dict:
        v = db.one("SELECT report FROM asset_versions WHERE asset_id=? AND version=?", (a["id"], a["current_version"]))
        rep = json.loads(v["report"]) if v else {}
        return {"id": a["id"], "name": a["name"], "project": a["project"], "category": a["category"], "style": a["style"],
                "status": a["status"], "current_version": a["current_version"], "created_at": a["created_at"],
                "tags": json.loads(a.get("tags") or "[]"), "triangles": (rep.get("stats") or {}).get("triangles"),
                "size_studs": studs(rep) if rep else None}

    def plugin_auth(token: str | None) -> dict:
        p = bridge.verify(token)
        if not p:
            raise HTTPException(401, "Not paired — enter a pairing code from AssetForge (Settings → Roblox).")
        return p

    # ------------------------------------------------------------------------------------------ plugin routes
    @app.post("/roblox/plugin/pair")
    def plugin_pair(body: PairIn):
        try:
            return bridge.pair(body.code, body.label)
        except RobloxError as exc:
            raise HTTPException(403, str(exc)) from exc

    @app.get("/roblox/plugin/status")
    def plugin_status(x_assetforge_plugin: str | None = Header(default=None)):
        from . import __version__
        p = plugin_auth(x_assetforge_plugin)
        projects = [r["project"] for r in db.all("SELECT DISTINCT project FROM assets ORDER BY project")]
        return {"ok": True, "engine_version": __version__, "plugin_id": p["id"], "label": p["label"],
                "studs_per_meter": spm(), "projects": projects, "asset_count": db.one("SELECT COUNT(*) AS n FROM assets")["n"],
                "open_cloud": secrets_store.has_secret(db, "roblox-open-cloud") and bool(db.get_setting("roblox_creator_id"))}

    @app.get("/roblox/plugin/assets")
    def plugin_assets(x_assetforge_plugin: str | None = Header(default=None), q: str | None = Query(None, max_length=120),
                      project: str | None = Query(None, max_length=120), status: str | None = Query(None, max_length=20),
                      limit: int = Query(60, ge=1, le=200)):
        plugin_auth(x_assetforge_plugin)
        sql, params = "SELECT * FROM assets WHERE 1=1", []
        if project:
            sql += " AND project=?"; params.append(project)
        if status:
            sql += " AND status=?"; params.append(status)
        if q:
            sql += " AND (name LIKE ? OR prompt LIKE ? OR category LIKE ? OR tags LIKE ?)"; params += [f"%{q}%"] * 4
        rows = db.all(sql + " ORDER BY created_at DESC LIMIT ?", (*params, limit))
        return [summary(a) for a in rows]

    @app.get("/roblox/plugin/assets/{asset_id}")
    def plugin_asset(asset_id: str, x_assetforge_plugin: str | None = Header(default=None)):
        plugin_auth(x_assetforge_plugin)
        a = asset_row(asset_id)
        uploaded = bridge.latest_roblox_ids(asset_id)
        versions = []
        for v in db.all("SELECT version, kind, change_summary, created_at, report, dir FROM asset_versions WHERE asset_id=? ORDER BY version", (asset_id,)):
            rep = json.loads(v["report"])
            maps = sorted(k for k, f in MAPS.items() if k != "thumbnail" and (Path(v["dir"]) / f).is_file())
            versions.append({"version": v["version"], "kind": v["kind"], "change_summary": v["change_summary"], "created_at": v["created_at"],
                             "triangles": rep["stats"]["triangles"], "size_studs": studs(rep), "size_m": rep["stats"].get("dimensions"),
                             "technical_score": rep["summary"]["technical_score"], "maps": maps, **uploaded.get(v["version"], {})})
        return {**summary(a), "prompt": a["prompt"], "description": a.get("description"), "versions": versions,
                "import_instructions": manual_steps(a["name"])}

    @app.get("/roblox/plugin/assets/{asset_id}/v/{version}/mesh")
    def plugin_mesh(asset_id: str, version: int, x_assetforge_plugin: str | None = Header(default=None)):
        plugin_auth(x_assetforge_plugin)
        v = version_row(asset_id, version)
        glb = Path(v["dir"]) / "model.glb"
        if not glb.is_file():
            raise HTTPException(404, "This version has no GLB")
        try:
            return mesh_payload(glb, spm())
        except RobloxError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get("/roblox/plugin/assets/{asset_id}/v/{version}/image/{map_name}")
    def plugin_image(asset_id: str, version: int, map_name: str, size: int = Query(512, ge=16, le=1024),
                     x_assetforge_plugin: str | None = Header(default=None)):
        plugin_auth(x_assetforge_plugin)
        if map_name not in MAPS:
            raise HTTPException(404, "Unknown map")
        v = version_row(asset_id, version)
        base = Path(v["dir"]).resolve()
        png = (base / MAPS[map_name]).resolve()
        if base not in png.parents or not png.is_file():
            raise HTTPException(404, "This version has no such map")
        try:
            return image_payload(png, size, base / "roblox_cache")
        except RobloxError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.post("/roblox/plugin/assets/{asset_id}/v/{version}/upload-request", status_code=201)
    def plugin_upload_request(asset_id: str, version: int, x_assetforge_plugin: str | None = Header(default=None)):
        p = plugin_auth(x_assetforge_plugin)
        a = asset_row(asset_id)
        version_row(asset_id, version)
        return bridge.request_upload(asset_id, version, f"{a['name']} v{version}", f"plugin:{p['label']}")

    @app.get("/roblox/plugin/uploads/{uid}")
    def plugin_upload_status(uid: str, x_assetforge_plugin: str | None = Header(default=None)):
        plugin_auth(x_assetforge_plugin)
        u = bridge.upload(uid)
        if not u:
            raise HTTPException(404, "Upload not found")
        return u

    # ------------------------------------------------------------------------------------------ app routes
    def config() -> dict:
        pf = plugin_file()
        installed = roblox_plugins_dir() / "AssetForge.rbxm"
        return {"has_api_key": secrets_store.has_secret(db, "roblox-open-cloud"),
                "creator_type": db.get_setting("roblox_creator_type", "user"), "creator_id": db.get_setting("roblox_creator_id"),
                "studs_per_meter": spm(), "plugins": bridge.plugins(), "pending": bridge.uploads(status="awaiting_approval"),
                "plugin_available": pf.is_file(), "plugin_installed": installed.is_file(), "plugins_dir": str(roblox_plugins_dir())}

    app.state.roblox_config = config

    @app.get("/roblox")
    def roblox_config():
        return config()

    @app.put("/roblox/settings")
    def roblox_settings(body: RobloxSettingsIn):
        if body.api_key is not None:
            try:
                secrets_store.set_secret(db, "roblox-open-cloud", body.api_key.strip() or None)
            except secrets_store.SecretStoreError as exc:
                raise HTTPException(422, str(exc)) from exc
        if body.creator_type is not None:
            db.set_setting("roblox_creator_type", body.creator_type)
        if body.creator_id is not None:
            db.set_setting("roblox_creator_id", body.creator_id or None)
        return config()

    @app.post("/roblox/pairing")
    def roblox_pairing():
        return bridge.new_pairing_code()

    @app.delete("/roblox/plugins/{pid}")
    def roblox_revoke(pid: str):
        bridge.revoke(pid)
        return config()

    @app.get("/roblox/uploads")
    def roblox_uploads(asset_id: str | None = Query(None, max_length=40), status: str | None = Query(None, max_length=30)):
        return bridge.uploads(asset_id, status)

    def do_approve(uid: str) -> dict:
        u = bridge.upload(uid)
        if not u:
            raise HTTPException(404, "Upload not found")
        v = version_row(u["asset_id"], u["version"])
        a = asset_row(u["asset_id"])
        glb = Path(v["dir"]) / "model.glb"
        try:
            return bridge.approve(uid, glb, f"{a['prompt'][:400]}\n\nGenerated with AssetForge AI ({a['style']}).")
        except RobloxError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.post("/roblox/uploads", status_code=201)
    def roblox_upload(body: UploadIn):
        a = asset_row(body.asset_id)
        version_row(body.asset_id, body.version)
        u = bridge.request_upload(body.asset_id, body.version, f"{a['name']} v{body.version}", "app")
        return do_approve(u["id"]) if body.approve and u["status"] == "awaiting_approval" else u

    @app.post("/roblox/uploads/{uid}/approve")
    def roblox_approve(uid: str):
        return do_approve(uid)

    @app.post("/roblox/uploads/{uid}/reject")
    def roblox_reject(uid: str):
        u = bridge.reject(uid)
        if not u:
            raise HTTPException(404, "Upload not found")
        return u

    @app.post("/roblox/install-plugin")
    def roblox_install_plugin():
        src = plugin_file()
        if not src.is_file():
            raise HTTPException(422, "The plugin has not been built (integrations/roblox-plugin: rojo build).")
        dest = roblox_plugins_dir()
        if not dest.parent.is_dir():
            raise HTTPException(422, f"Roblox Studio does not seem to be installed ({dest.parent} missing).")
        dest.mkdir(exist_ok=True)
        shutil.copyfile(src, dest / "AssetForge.rbxm")
        publish({"type": "roblox", "event": "plugin_installed"})
        return config()

    def manual_steps(name: str) -> list[str]:
        return [
            "In AssetForge open the asset and click Export → model.fbx (or model.glb) and the textures folder.",
            "In Roblox Studio: Home → Import 3D (File → Import 3D), choose the file.",
            "In the importer set File Dimensions → Scale Unit to Meter so 1 m = 3.57 studs (Roblox: 1 stud = 28 cm).",
            "Keep 'Anchored' on, leave 'Insert using scene position' off, then Import.",
            f"Rename the model to “{name}”, move it into your insertion folder and set its pivot to the bottom centre if needed.",
            "If the importer did not create a SurfaceAppearance, add one to the MeshPart and upload color/normal/roughness/metalness PNGs as Images.",
        ]
