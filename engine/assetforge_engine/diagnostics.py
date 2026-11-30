"""Installation diagnostics (Milestone 10): every check actually probes the system — nothing is assumed."""
from __future__ import annotations

import importlib.metadata as md
import os
import platform
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable

from . import __version__
from .db import Database

REQUIRED = ["fastapi", "uvicorn", "pydantic", "httpx"]


def _check(cid: str, label: str, status: str, detail: str, fix: str | None = None) -> dict:
    return {"id": cid, "label": label, "status": status, "detail": detail, "fix": fix}


def run(db: Database, root: Path, blender_installs: Callable[[], list], providers: Callable[[], list[dict]],
        roblox_cfg: Callable[[], dict]) -> dict:
    started = time.time()
    checks: list[dict] = []

    v = sys.version_info
    checks.append(_check("python", "Python runtime", "pass" if v >= (3, 11) else "fail",
                         f"Python {platform.python_version()} ({sys.executable})", None if v >= (3, 11) else "Install Python 3.11 or newer and re-run setup."))

    missing, versions = [], []
    for pkg in REQUIRED:
        try:
            versions.append(f"{pkg} {md.version(pkg)}")
        except md.PackageNotFoundError:
            missing.append(pkg)
    checks.append(_check("packages", "Engine packages", "fail" if missing else "pass",
                         ("Missing: " + ", ".join(missing)) if missing else ", ".join(versions),
                         "Re-run the runtime setup (Settings → Diagnostics) or pip install -r requirements.txt." if missing else None))

    try:
        fd, name = tempfile.mkstemp(dir=root, prefix=".write-test-")
        os.write(fd, b"ok")
        os.close(fd)  # Windows cannot delete a file that is still open
        Path(name).unlink()
        free = shutil.disk_usage(root).free / 1e9
        checks.append(_check("data_dir", "Data folder", "pass" if free > 2 else "warn", f"{root} — writable, {free:.1f} GB free",
                             None if free > 2 else "Less than 2 GB free: renders, bakes and versions need space."))
    except OSError as exc:
        checks.append(_check("data_dir", "Data folder", "fail", f"{root} is not writable: {exc}", "Set ASSETFORGE_DATA to a writable folder."))

    try:
        ok = db.one("PRAGMA quick_check")
        ok_val = list(ok.values())[0] if ok else "?"
        checks.append(_check("database", "Project database", "pass" if ok_val == "ok" else "fail",
                             f"SQLite {ok_val}, schema v{db.schema_version()}, {db.one('SELECT COUNT(*) AS n FROM assets')['n']} assets, "
                             f"{db.one('SELECT COUNT(*) AS n FROM jobs')['n']} jobs",
                             None if ok_val == "ok" else "Restore assetforge.db from a backup."))
    except Exception as exc:  # noqa: BLE001
        checks.append(_check("database", "Project database", "fail", str(exc)))

    interrupted = db.one("SELECT COUNT(*) AS n FROM jobs WHERE error LIKE 'Interrupted:%'")["n"]
    checks.append(_check("recovery", "Crash recovery", "pass" if not interrupted else "warn",
                         "No interrupted jobs" if not interrupted else f"{interrupted} job(s) were interrupted by an engine stop — retry them from the job list.",
                         None))

    installs = blender_installs()
    if installs:
        b = installs[0]
        good = (b.major, b.minor) >= (4, 2)
        checks.append(_check("blender", "Blender", "pass" if good else "warn", f"Blender {b.version} — {b.path}",
                             None if good else "Blender 4.2 LTS or newer is recommended."))
    else:
        checks.append(_check("blender", "Blender", "fail", "No working Blender found", "Install Blender 4.2+ or set its path in Settings → Blender."))

    toolkit = Path(__file__).resolve().parents[1] / "blender_toolkit" / "run_job.py"
    try:
        from . import ops
        n_ops = len(ops.OPS)
    except Exception as exc:  # noqa: BLE001
        n_ops = 0
        checks.append(_check("toolkit_ops", "Modeling op registry", "fail", str(exc)))
    checks.append(_check("toolkit", "Blender toolkit", "pass" if toolkit.is_file() else "fail",
                         f"{toolkit.parent}" + (f" · {n_ops} validated ops" if n_ops else ""), None if toolkit.is_file() else "Reinstall AssetForge."))

    provs = providers()
    ready = [p["name"] for p in provs if p.get("ready")]
    checks.append(_check("providers", "AI providers", "pass" if ready else "warn",
                         ("Ready: " + ", ".join(ready)) if ready else "No AI provider ready — the rule-based planner still works.",
                         None if ready else "Sign in to an AI CLI (Claude Code, Codex, Antigravity…) or add an OpenRouter key in Settings."))

    try:
        rc = roblox_cfg()
        status = "pass" if rc["plugin_installed"] else "info"
        detail = ("Studio plugin installed" if rc["plugin_installed"] else "Studio plugin not installed (optional)") + \
                 f" · {len(rc['plugins'])} paired · Open Cloud {'configured' if rc['has_api_key'] and rc['creator_id'] else 'not configured'}"
        checks.append(_check("roblox", "Roblox integration", status, detail))
    except Exception as exc:  # noqa: BLE001
        checks.append(_check("roblox", "Roblox integration", "warn", str(exc)))

    vault = db.get_setting("obsidian_vault")
    if vault:
        checks.append(_check("obsidian", "Obsidian vault", "pass" if Path(vault).is_dir() else "warn", vault,
                             None if Path(vault).is_dir() else "The configured vault folder no longer exists."))

    from .config import HOST as host
    checks.append(_check("network", "Local-only engine", "pass" if host in ("127.0.0.1", "localhost") else "warn",
                         f"Listening on {host}; per-launch token {'on' if os.environ.get('ASSETFORGE_TOKEN') else 'off (dev mode)'}"))

    summary = {s: sum(1 for c in checks if c["status"] == s) for s in ("pass", "warn", "fail", "info")}
    return {"engine_version": __version__, "platform": platform.platform(), "ran_at": started,
            "seconds": round(time.time() - started, 2), "summary": summary, "checks": checks}
