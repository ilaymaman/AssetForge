"""Blender installation detection and isolated background execution."""
from __future__ import annotations

import glob
import os
import re
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Callable, Iterable

_VERSION_RE = re.compile(r"Blender\s+(\d+)\.(\d+)(?:\.(\d+))?")


@dataclass
class BlenderInstall:
    path: str
    version: str
    major: int
    minor: int

    def to_dict(self) -> dict:
        return asdict(self)


def _candidate_paths() -> Iterable[str]:
    on_path = shutil.which("blender")
    if on_path:
        yield on_path
    roots = [os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), os.environ.get("LOCALAPPDATA")]
    for root in filter(None, roots):
        yield from glob.glob(os.path.join(root, "Blender Foundation", "*", "blender.exe"))
        yield from glob.glob(os.path.join(root, "Programs", "Blender Foundation", "*", "blender.exe"))
    for steam in (r"C:\Program Files (x86)\Steam\steamapps\common\Blender\blender.exe",):
        if os.path.exists(steam):
            yield steam
    # Linux / macOS conventions
    for p in ("/usr/bin/blender", "/Applications/Blender.app/Contents/MacOS/Blender"):
        if os.path.exists(p):
            yield p


def probe(path: str, timeout: float = 30) -> BlenderInstall | None:
    """Run `blender --version` to confirm the executable works. Returns None if it does not."""
    if not path or not Path(path).is_file():
        return None
    try:
        out = subprocess.run(
            [path, "--factory-startup", "--version"],
            capture_output=True, text=True, timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = _VERSION_RE.search(out or "")
    if not m:
        return None
    major, minor, patch = int(m[1]), int(m[2]), int(m[3] or 0)
    return BlenderInstall(path=str(Path(path).resolve()), version=f"{major}.{minor}.{patch}", major=major, minor=minor)


_cache: dict[str, BlenderInstall | None] = {}
_cache_lock = threading.Lock()


def detect(preferred: str | None = None, refresh: bool = False) -> list[BlenderInstall]:
    """All working installations, newest first. `preferred` (user setting) is listed first if valid."""
    seen: dict[str, BlenderInstall] = {}
    paths = ([preferred] if preferred else []) + list(_candidate_paths())
    for p in paths:
        key = os.path.normcase(os.path.abspath(p))
        with _cache_lock:
            if refresh or key not in _cache:
                _cache[key] = probe(p)
            inst = _cache[key]
        if inst and key not in seen:
            seen[key] = inst
    installs = sorted(seen.values(), key=lambda i: (i.major, i.minor), reverse=True)
    if preferred:
        pk = os.path.normcase(os.path.abspath(preferred))
        installs.sort(key=lambda i: os.path.normcase(i.path) != pk)
    return installs


class BlenderRunError(RuntimeError):
    pass


class Canceled(RuntimeError):
    pass


def run_script(
    blender: str,
    script: Path,
    args: list[str],
    *,
    cwd: Path,
    timeout: float,
    on_line: Callable[[str], None],
    cancel: threading.Event,
) -> int:
    """Run a toolkit script in a fresh background Blender process.

    Isolation: --factory-startup (no user add-ons/prefs), separate process, minimal env, working directory
    confined to the job folder, hard timeout, killable on cancel. Only AssetForge's own toolkit scripts
    are executed; specs are data validated before reaching Blender, never code.
    """
    env = {k: v for k, v in os.environ.items() if k.upper() in {"SYSTEMROOT", "TEMP", "TMP", "PATH", "WINDIR", "LOCALAPPDATA", "APPDATA", "USERPROFILE", "HOME"}}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONNOUSERSITE"] = "1"
    cmd = [blender, "--background", "--factory-startup", "--python-exit-code", "3", "--python", str(script), "--", *args]
    proc = subprocess.Popen(
        cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", bufsize=1,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    timed_out = threading.Event()
    canceled = threading.Event()
    done = threading.Event()

    def watchdog() -> None:
        deadline = time.monotonic() + timeout
        while not done.is_set():
            if cancel.wait(0.25):
                canceled.set()
                break
            if time.monotonic() > deadline:
                timed_out.set()
                break
        if proc.poll() is None:
            proc.kill()

    threading.Thread(target=watchdog, daemon=True).start()
    assert proc.stdout is not None
    for line in proc.stdout:
        on_line(line.rstrip("\r\n"))
    code = proc.wait()
    done.set()
    if canceled.is_set():
        raise Canceled('Job canceled; Blender process terminated.')
    if timed_out.is_set():
        raise BlenderRunError(f'Blender exceeded the {int(timeout)} s timeout and was terminated.')
    return code
