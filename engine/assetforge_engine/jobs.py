"""Persistent job queue. Progress comes only from real events emitted by Blender."""
from __future__ import annotations

import json
import shutil
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from . import blender
from .config import TOOLKIT_DIR
from .db import Database
from .planner import AssetSpec

STAGES = ["plan", "concept", "model", "texture", "qa", "render", "export"]
BLENDER_STAGES = {"model", "texture", "qa", "render", "export"}


class JobManager:
    def __init__(self, db: Database, data_dir: Path, publish: Callable[[dict], None], blender_path: Callable[[], str | None], timeout_s: Callable[[], int],
                 planner_factory: Callable[[str], Any] | None = None):
        self.planner_factory = planner_factory
        self.db = db
        self.data_dir = data_dir
        self.publish = publish
        self.blender_path = blender_path
        self.timeout_s = timeout_s
        self._queue: list[str] = []
        self._cv = threading.Condition()
        self._cancel: dict[str, threading.Event] = {}
        self._stop = False
        self._threads: list[threading.Thread] = []
        self._recover()

    # ------------------------------------------------------------------ lifecycle
    def _recover(self) -> None:
        """Crash recovery: interrupted jobs are marked failed; queued jobs are re-queued."""
        now = time.time()
        for row in self.db.all("SELECT id FROM jobs WHERE status = 'running'"):
            self.db.execute("UPDATE jobs SET status='failed', error=?, updated_at=? WHERE id=?",
                            ("Interrupted: the engine stopped while this job was running.", now, row["id"]))
        self._queue = [r["id"] for r in self.db.all("SELECT id FROM jobs WHERE status='queued' ORDER BY created_at")]

    def start(self, workers: int = 1) -> None:
        for i in range(max(1, workers)):
            t = threading.Thread(target=self._worker, name=f"af-worker-{i}", daemon=True)
            t.start()
            self._threads.append(t)

    def stop(self) -> None:
        with self._cv:
            self._stop = True
            for ev in self._cancel.values():
                ev.set()
            self._cv.notify_all()

    # ------------------------------------------------------------------ public api
    def submit(self, spec: AssetSpec | None, project: str, *, provider: str = "rule-based", prompt: str = "", style: str = "", export_target: str = "Roblox",
               quality: dict | None = None) -> dict:
        """Queue a job. Rule-based jobs arrive already planned; AI jobs (spec=None) are planned by the worker."""
        job_id = uuid.uuid4().hex[:12]
        now = time.time()
        stages = {s: "pending" for s in STAGES}
        stages["plan"] = "done" if spec else "pending"
        stages["concept"] = "skipped"
        self.db.execute(
            "INSERT INTO jobs(id, project, prompt, style, export_target, status, stage, stages, spec, provider, meta, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, 'queued', 'plan', ?, ?, ?, ?, ?, ?)",
            (job_id, project, spec.prompt if spec else prompt, spec.style if spec else style, spec.export_target if spec else export_target,
             json.dumps(stages), spec.model_dump_json() if spec else None, provider, json.dumps({"quality": quality or {}}), now, now),
        )
        if spec:
            self.log(job_id, "info", f"Planned with {spec.planner}: category={spec.category}, style={spec.style}, {len(spec.plan.get('parts', []))} parts")
            for n in spec.notes:
                self.log(job_id, "info", n)
        else:
            self.log(job_id, "info", f"Queued for AI planning with provider '{provider}'.")
        self.log(job_id, "info", "Concept stage skipped: no image generation provider is configured.")
        with self._cv:
            self._queue.append(job_id)
            self._cv.notify()
        job = self.get(job_id)
        self._emit(job)
        return job

    def cancel(self, job_id: str) -> dict | None:
        job = self.get(job_id)
        if not job:
            return None
        with self._cv:
            if job["status"] == "queued":
                if job_id in self._queue:
                    self._queue.remove(job_id)
                self._update(job_id, status="canceled", error="Canceled before start.")
            elif job["status"] == "running":
                ev = self._cancel.get(job_id)
                if ev:
                    ev.set()
                self.log(job_id, "warn", "Cancellation requested.")
        return self.get(job_id)

    def get(self, job_id: str) -> dict | None:
        row = self.db.one("SELECT * FROM jobs WHERE id=?", (job_id,))
        return _job_out(row) if row else None

    def list(self, limit: int = 50) -> list[dict]:
        return [_job_out(r) for r in self.db.all("SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,))]

    def logs(self, job_id: str) -> list[dict]:
        return self.db.all("SELECT ts, level, message FROM job_logs WHERE job_id=? ORDER BY id", (job_id,))

    def log(self, job_id: str, level: str, message: str) -> None:
        ts = time.time()
        self.db.execute("INSERT INTO job_logs(job_id, ts, level, message) VALUES (?, ?, ?, ?)", (job_id, ts, level, message[:2000]))
        self.publish({"type": "log", "job_id": job_id, "ts": ts, "level": level, "message": message[:2000]})

    # ------------------------------------------------------------------ internals
    def _emit(self, job: dict | None) -> None:
        if job:
            self.publish({"type": "job", "job": job})

    def _update(self, job_id: str, **fields: Any) -> None:
        fields["updated_at"] = time.time()
        if "stages" in fields:
            fields["stages"] = json.dumps(fields["stages"])
        cols = ", ".join(f"{k}=?" for k in fields)
        self.db.execute(f"UPDATE jobs SET {cols} WHERE id=?", (*fields.values(), job_id))
        self._emit(self.get(job_id))

    def _worker(self) -> None:
        while True:
            with self._cv:
                while not self._queue and not self._stop:
                    self._cv.wait()
                if self._stop:
                    return
                job_id = self._queue.pop(0)
                self._cancel[job_id] = threading.Event()
            try:
                self._run(job_id)
            finally:
                self._cancel.pop(job_id, None)

    def _run(self, job_id: str) -> None:
        row = self.db.one("SELECT * FROM jobs WHERE id=?", (job_id,))
        if not row or row["status"] != "queued":
            return
        row = dict(row)
        stages = json.loads(row["stages"])
        exe = self.blender_path()
        if not exe:
            self._update(job_id, status="failed", error="Blender was not found. Set its path in Settings.")
            self.log(job_id, "error", "Blender was not found.")
            return
        work = self.data_dir / "jobs" / job_id
        work.mkdir(parents=True, exist_ok=True)

        if row["spec"]:
            spec = json.loads(row["spec"])
        else:
            spec = self._ai_plan(job_id, row, stages, work)
            if spec is None:
                return

        asset_id = uuid.uuid4().hex[:12]
        out_dir = self.data_dir / "assets" / asset_id / "v1"
        spec["quality"] = json.loads(row.get("meta") or "{}").get("quality") or {}
        q = spec["quality"]
        self.log(job_id, "info", f"Quality: {q.get('mode', 'Standard')} (bake {'on ' + str(q.get('resolution')) + 'px' if q.get('bake', True) else 'off'}, renders {'on' if q.get('renders', True) else 'off'}, {q.get('device', 'CPU')})")
        (work / "spec.json").write_text(json.dumps(spec, indent=2), encoding="utf-8")
        self._update(job_id, status="running", stage="model", stages={**stages, "model": "running"})
        self.log(job_id, "info", f"Starting Blender: {exe}")

        current = {"stage": "model"}

        def on_line(line: str) -> None:
            if line.startswith("AF_STAGE "):
                name = line.split(" ", 1)[1].strip()
                prev = current["stage"]
                if prev in stages and stages[prev] == "running":
                    stages[prev] = "done"
                if name in stages:
                    stages[name] = "running"
                    current["stage"] = name
                    self._update(job_id, stage=name, stages=stages)
            elif line.startswith("AF_LOG "):
                self.log(job_id, "info", line[7:])
            elif "Error" in line or "Traceback" in line or line.startswith("  File "):
                self.log(job_id, "error", line)

        try:
            code = blender.run_script(exe, TOOLKIT_DIR / "run_job.py", [str(work / "spec.json"), str(out_dir)],
                                      cwd=work, timeout=self.timeout_s(), on_line=on_line, cancel=self._cancel[job_id])
        except blender.Canceled as exc:
            stages[current["stage"]] = "canceled"
            shutil.rmtree(out_dir.parent, ignore_errors=True)
            self._update(job_id, status="canceled", error=str(exc), stages=stages)
            self.log(job_id, "warn", str(exc))
            return
        except (blender.BlenderRunError, OSError) as exc:
            stages[current["stage"]] = "failed"
            shutil.rmtree(out_dir.parent, ignore_errors=True)
            self._update(job_id, status="failed", error=str(exc), stages=stages)
            self.log(job_id, "error", str(exc))
            return

        report_path = out_dir / "report.json"
        if code != 0 or not report_path.exists():
            stages[current["stage"]] = "failed"
            shutil.rmtree(out_dir.parent, ignore_errors=True)
            msg = f"Blender exited with code {code} during '{current['stage']}'. See the job log."
            self._update(job_id, status="failed", error=msg, stages=stages)
            self.log(job_id, "error", msg)
            return

        report = json.loads(report_path.read_text(encoding="utf-8"))
        for s in BLENDER_STAGES:
            if stages.get(s) in ("running", "pending"):
                stages[s] = "done"
        now = time.time()
        self.db.execute(
            "INSERT INTO assets(id, project, name, category, style, prompt, export_target, current_version, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)",
            (asset_id, row["project"], spec["name"], spec["category"], spec["style"], spec["prompt"], spec["export_target"], now),
        )
        self.db.execute(
            "INSERT INTO asset_versions(asset_id, version, job_id, dir, spec, report, created_at) VALUES (?, 1, ?, ?, ?, ?, ?)",
            (asset_id, job_id, str(out_dir), json.dumps(spec), json.dumps(report), now),
        )
        s = report["summary"]
        self.log(job_id, "info", f"Asset saved ({report['stats']['triangles']:,} triangles, {s['passed']}/{s['total']} checks passed) in {report['total_s']} s")
        self._update(job_id, status="succeeded", stage="done", stages=stages, asset_id=asset_id)
        self.publish({"type": "asset", "asset_id": asset_id})


    def _ai_plan(self, job_id: str, row: dict, stages: dict, work: Path) -> dict | None:
        """Run the AI planner as a real, cancellable 'plan' stage. Returns the spec dict or None on failure."""
        from .ai import AIPlanner, ProviderCanceled, ProviderError
        if self.planner_factory is None:
            self._update(job_id, status="failed", error="No AI planner configured.")
            return None
        stages["plan"] = "running"
        self._update(job_id, status="running", stage="plan", stages=stages)
        planner: AIPlanner = self.planner_factory(row["provider"])
        try:
            spec = planner.plan(row["prompt"], row["style"], row["export_target"], work, self._cancel[job_id],
                                lambda level, msg: self.log(job_id, level, msg))
        except ProviderCanceled as exc:
            stages["plan"] = "canceled"
            self._update(job_id, status="canceled", error=str(exc), stages=stages)
            self.log(job_id, "warn", str(exc))
            return None
        except ProviderError as exc:
            stages["plan"] = "failed"
            self._update(job_id, status="failed", error=str(exc), stages=stages)
            self.log(job_id, "error", str(exc))
            return None
        stages["plan"] = "done"
        spec_json = spec.model_dump_json()
        self._update(job_id, spec=spec_json, stages=stages)
        for n in spec.notes:
            self.log(job_id, "info", f"Design notes: {n}")
        self.log(job_id, "info", f"AI plan validated: category={spec.category}, {len(spec.plan['parts'])} parts, {len(spec.plan['materials'])} materials")
        # job row must look 'queued' for the build step's guard
        return json.loads(spec_json)


def _job_out(row: dict) -> dict:
    out = dict(row)
    out["stages"] = json.loads(out.get("stages") or "{}")
    out["spec"] = json.loads(out["spec"]) if out.get("spec") else None
    return out
