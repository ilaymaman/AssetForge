"""Persistent job queue. Progress comes only from real events emitted by Blender."""
from __future__ import annotations

import json
import shutil
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from . import billing
from . import blender
from .config import TOOLKIT_DIR
from .db import Database
from .planner import AssetSpec

STAGES = ["plan", "concept", "model", "texture", "qa", "render", "export", "review"]
BLENDER_STAGES = {"model", "texture", "qa", "render", "export"}


class JobManager:
    def __init__(self, db: Database, data_dir: Path, publish: Callable[[dict], None], blender_path: Callable[[], str | None], timeout_s: Callable[[], int],
                 planner_factory: Callable[[str], Any] | None = None):
        self.planner_factory = planner_factory
        self._approvals: dict = {}
        self.workflow_ctx: dict = {}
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
        # graceful shutdown: let running jobs observe the cancel (kills Blender) before the database closes
        deadline = time.time() + 15
        for t in self._threads:
            if t is not threading.current_thread():
                t.join(max(0.0, deadline - time.time()))

    # ------------------------------------------------------------------ public api
    def submit(self, spec: AssetSpec | None, project: str, *, provider: str = "rule-based", prompt: str = "", style: str = "", export_target: str = "Roblox",
               quality: dict | None = None, extra: dict | None = None) -> dict:
        """Queue a job. Rule-based jobs arrive already planned; AI jobs (spec=None) are planned by the worker."""
        job_id = uuid.uuid4().hex[:12]
        now = time.time()
        stages = {s: "pending" for s in STAGES}
        stages["plan"] = "done" if spec else "pending"
        stages["concept"] = "skipped"
        if not (quality or {}).get("review"):
            stages["review"] = "skipped"
        self.db.execute(
            "INSERT INTO jobs(id, project, prompt, style, export_target, status, stage, stages, spec, provider, meta, kind, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, 'queued', 'plan', ?, ?, ?, ?, ?, ?, ?)",
            (job_id, project, spec.prompt if spec else prompt, spec.style if spec else style, spec.export_target if spec else export_target,
             json.dumps(stages), spec.model_dump_json() if spec else None, provider, json.dumps({"quality": quality or {}, **(extra or {})}), (extra or {}).get("kind", "generate"), now, now),
        )
        if spec:
            self.log(job_id, "info", f"Planned with {spec.planner}: category={spec.category}, style={spec.style}, {len(spec.plan.get('parts', []))} parts")
            for n in spec.notes:
                self.log(job_id, "info", n)
        elif (extra or {}).get("kind", "generate") == "generate":
            self.log(job_id, "info", f"Queued for AI planning with provider '{provider}'.")
        else:
            self.log(job_id, "info", f"Queued {extra['kind']} of asset {extra.get('asset_id')}: {extra.get('instruction') or extra.get('variant')}")
        self.log(job_id, "info", "Concept stage skipped: no image generation provider is configured.")
        with self._cv:
            self._queue.append(job_id)
            self._cv.notify()
        job = self.get(job_id)
        self._emit(job)
        return job

    def retry(self, job_id: str) -> dict | None:
        """Re-queue a failed/canceled job as a new job with the same inputs (the original stays in history)."""
        old = self.get(job_id)
        if not old or old["status"] not in ("failed", "canceled"):
            return None
        row = self.db.one("SELECT * FROM jobs WHERE id=?", (job_id,))
        new_id = uuid.uuid4().hex[:12]
        now = time.time()
        meta = json.loads(row.get("meta") or "{}")
        meta["retry_of"] = job_id
        stages = {s: "pending" for s in STAGES}
        stages["plan"] = "done" if row["spec"] else "pending"
        stages["concept"] = "skipped"
        if not (meta.get("quality") or {}).get("review"):
            stages["review"] = "skipped"
        self.db.execute(
            "INSERT INTO jobs(id, project, prompt, style, export_target, status, stage, stages, spec, provider, meta, kind, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, 'queued', 'plan', ?, ?, ?, ?, ?, ?, ?)",
            (new_id, row["project"], row["prompt"], row["style"], row["export_target"], json.dumps(stages), row["spec"], row["provider"],
             json.dumps(meta), row.get("kind") or "generate", now, now))
        self.log(new_id, "info", f"Retry of job {job_id} (previous error: {old.get('error') or old['status']}).")
        with self._cv:
            self._queue.append(new_id)
            self._cv.notify()
        job = self.get(new_id)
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
            elif job["status"] in ("running", "waiting"):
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
                with billing.scope(job_id=job_id):
                    self._run(job_id)
            except _Stop:
                pass
            except Exception as exc:  # noqa: BLE001 — never leave a job stuck in 'running'
                if self._stop:
                    return  # shutting down: startup recovery marks the job interrupted
                import traceback
                try:
                    self.log(job_id, "error", "Internal error: " + traceback.format_exc()[-1500:])
                    self._update(job_id, status="failed", error=f"Internal error: {type(exc).__name__}: {exc}")
                except Exception:  # noqa: BLE001
                    pass
            finally:
                self._cancel.pop(job_id, None)

    # ------------------------------------------------------------------ job execution
    def _fail(self, job_id: str, stages: dict, stage: str, msg: str, status: str = "failed") -> None:
        stages[stage] = "canceled" if status == "canceled" else "failed"
        self._update(job_id, status=status, error=msg, stages=stages)
        self.log(job_id, "warn" if status == "canceled" else "error", msg)

    def _run(self, job_id: str) -> None:
        row = self.db.one("SELECT * FROM jobs WHERE id=?", (job_id,))
        if not row or row["status"] != "queued":
            return
        row = dict(row)
        stages = json.loads(row["stages"])
        meta = json.loads(row.get("meta") or "{}")
        kind = meta.get("kind", "generate")
        if not self.blender_path():
            self._fail(job_id, stages, "model", "Blender was not found. Set its path in Settings.")
            return
        work = self.data_dir / "jobs" / job_id
        work.mkdir(parents=True, exist_ok=True)
        log = lambda level, msg: self.log(job_id, level, msg)  # noqa: E731
        change_summary = None
        if kind == "workflow":
            self._run_workflow(job_id, row, meta)
            return

        # ---------------- plan
        if kind == "generate":
            if row["spec"]:
                spec = json.loads(row["spec"])
            else:
                spec = self._ai_step(job_id, stages, "plan", lambda p: p.plan(row["prompt"], row["style"], row["export_target"], work,
                                                                             self._cancel[job_id], log, constraints=meta.get("constraints"),
                                                                             art_direction=meta.get("art_direction"),
                                                                             references=[Path(p) for p in meta.get("references") or []]).model_dump(),
                                     row["provider"])
                if spec is None:
                    return
            asset_id, version, asset_row = uuid.uuid4().hex[:12], 1, {"collection": meta.get("collection")}
        else:
            src = self.db.one("SELECT * FROM assets WHERE id=?", (meta.get("asset_id"),))
            if not src:
                self._fail(job_id, stages, "plan", "Source asset no longer exists.")
                return
            parent = self.db.one("SELECT * FROM asset_versions WHERE asset_id=? AND version=?", (src["id"], src["current_version"]))
            parent_spec, parent_report = json.loads(parent["spec"]), json.loads(parent["report"])
            if kind == "modify":
                stages["plan"] = "running"
                res = self._ai_step(job_id, stages, "plan", lambda p: p.revise(parent_spec, meta["instruction"], work, self._cancel[job_id], log,
                                                                              mode="modify", tag="modify"), row["provider"], raw=True)
                if res is None:
                    return
                new_spec, change_summary, ctype = res
                spec = new_spec.model_dump()
                change_summary = f"[{ctype}] {change_summary}"
                asset_id = src["id"]
                version = (self.db.one("SELECT MAX(version) AS v FROM asset_versions WHERE asset_id=?", (asset_id,))["v"] or 0) + 1
                asset_row = None
            else:  # reskin
                from .variants import reskin_plan
                spec = dict(parent_spec)
                spec["plan"] = reskin_plan(parent_spec["plan"], meta["variant"])
                spec["name"] = f"{src['name']} — {meta['variant']}"[:80]
                spec["geometry_lock"] = {"geometry_hash": parent_report["stats"].get("geometry_hash"), "uv_hash": parent_report["stats"].get("uv_hash"),
                                         "source_blend": str(Path(parent["dir"]) / "model.blend")}
                stages["plan"] = "done"
                change_summary = f"[material] {meta['variant']} reskin of {src['name']} v{src['current_version']} (geometry locked)"
                log("info", change_summary)
                asset_id, version = uuid.uuid4().hex[:12], 1
                asset_row = {"parent_id": src["id"], "variant": meta["variant"], "collection": meta.get("collection") or f"{src['name']} variants"}
        spec["quality"] = meta.get("quality") or {}
        if meta.get("style_ref"):
            spec["style_ref"] = meta["style_ref"]
        cons = meta.get("constraints") or spec.get("constraints") or {}
        if cons:
            spec["constraints"] = cons
            if cons.get("triangles"):
                spec["recommended_triangles"] = int(cons["triangles"])
            log("info", "Asset settings: " + ", ".join(f"{k}={v}" for k, v in cons.items()))
        q = spec["quality"]
        self.log(job_id, "info", f"Quality: {q.get('mode', 'Standard')} (bake {'on ' + str(q.get('resolution')) + 'px' if q.get('bake', True) else 'off'}, "
                                 f"renders {'on' if q.get('renders', True) else 'off'}, review {'on' if q.get('review') else 'off'}, {q.get('device', 'CPU')})")

        # ---------------- build + save
        report, out_dir = self._build(job_id, spec, stages, work, asset_id, version)
        if report is None:
            return
        self._save_version(job_id, asset_id, version, out_dir, spec, report, kind, change_summary, row, asset_row)

        # ---------------- review -> repair loop
        review_pid = meta.get("review_provider") if q.get("review") else None
        if not review_pid:
            stages["review"] = "skipped"
            if q.get("review"):
                log("info", "AI visual review skipped: no image-capable AI provider is ready.")
        else:
            max_repairs = int(q.get("max_repairs", 1))
            repair_pid = row["provider"] if row["provider"] != "rule-based" else review_pid
            for attempt in range(max_repairs + 1):
                images = [out_dir / "renders" / f"{v}.png" for v in ("three_quarter", "front", "side", "top") if (out_dir / "renders" / f"{v}.png").exists()]
                if not images:
                    images = [out_dir / "thumbnail.png"]
                review = self._ai_step(job_id, stages, "review", lambda p: p.review(spec, report, images, work, self._cancel[job_id], log, tag=f"review_v{version}",
                                                                                 context=meta.get("review_knowledge")),
                                       review_pid, soft=True)
                if review is None:
                    break
                self.db.execute("UPDATE asset_versions SET review=? WHERE asset_id=? AND version=?", (json.dumps(review), asset_id, version))
                self.publish({"type": "asset", "asset_id": asset_id})
                if review["verdict"] == "pass":
                    break
                if attempt == max_repairs:
                    log("warn", f"Repair limit reached ({max_repairs}). Remaining issues are listed in the review for human follow-up.")
                    break
                issues = "\n".join(f"- [{i['severity']}] {i['area']}: {i['observation']} → {i['fix']}" for i in review["issues"])
                res = self._ai_step(job_id, stages, "plan", lambda p: p.revise(spec, issues, work, self._cancel[job_id], log, mode="repair",
                                                                              tag=f"repair_v{version + 1}"), repair_pid, raw=True, soft=True)
                if res is None:
                    break
                new_spec, summary, ctype = res
                spec = {**new_spec.model_dump(), "quality": q}
                version += 1
                for s_ in ("model", "texture", "qa", "render", "export"):
                    stages[s_] = "pending"
                report, out_dir = self._build(job_id, spec, stages, work, asset_id, version)
                if report is None:
                    return
                self._save_version(job_id, asset_id, version, out_dir, spec, report, "repair", f"[{ctype}] repair: {summary}", row, None)
        self._update(job_id, status="succeeded", stage="done", stages=stages, asset_id=asset_id)
        self.publish({"type": "asset", "asset_id": asset_id})

    def _run_workflow(self, job_id: str, row: dict, meta: dict) -> None:
        from .workflows import WorkflowError, WorkflowRunner
        runner = WorkflowRunner(self, job_id, row, meta, self.workflow_ctx)
        self._update(job_id, status="running", stages=runner.state)
        self.log(job_id, "info", f"Workflow '{meta['workflow'].get('name', 'untitled')}' started ({len(runner.graph['nodes'])} nodes)")
        try:
            runner.run()
        except WorkflowError as exc:
            canceled = self._cancel[job_id].is_set()
            self._update(job_id, status="canceled" if canceled else "failed", error=str(exc), stages=runner.state)
            self.log(job_id, "warn" if canceled else "error", str(exc))
            return
        last = next((v.get("asset") for v in reversed(list(runner.values.values())) if isinstance(v.get("asset"), dict)), None)
        meta["exports"] = runner.exports
        self._update(job_id, status="succeeded", stage="done", stages=runner.state, meta=json.dumps(meta),
                     asset_id=(last or {}).get("asset_id") or self.get(job_id).get("asset_id"))
        self.log(job_id, "info", f"Workflow finished · {len(runner.exports)} exported files")

    def approve(self, job_id: str, decision: bool, note: str = "") -> bool:
        appr = self._approvals.get(job_id)
        if not appr:
            return False
        appr.decision, appr.note = decision, note
        appr.event.set()
        return True

    def _ai_step(self, job_id: str, stages: dict, stage: str, call, provider_id: str, raw: bool = False, soft: bool = False):
        """Run one AI call as a real, cancellable stage. soft=True: failures don't fail the job (asset already exists)."""
        from .ai import ProviderCanceled, ProviderError
        if self.planner_factory is None:
            self._fail(job_id, stages, stage, "No AI planner configured.")
            return None
        stages[stage] = "running"
        self._update(job_id, status="running", stage=stage, stages=stages)
        try:
            role = {"plan": "3d_artist", "review": "quality_inspector"}.get(stage, "3d_artist")
            try:
                planner = self.planner_factory(provider_id, role)
            except TypeError:  # factories that do not take a role (tests)
                planner = self.planner_factory(provider_id)
            t0 = time.time()
            result = call(planner)
            self._agent_activity(job_id, planner, stage, True, time.time() - t0)
        except ProviderCanceled as exc:
            self._fail(job_id, stages, stage, str(exc), status="canceled")
            if soft:
                raise _Stop() from exc
            return None
        except ProviderError as exc:
            self._agent_activity(job_id, None, stage, False, 0, str(exc))
            if soft:
                stages[stage] = "failed"
                self._update(job_id, stages=stages)
                self.log(job_id, "warn", f"{stage} step failed (the asset is kept): {exc}")
                return None
            self._fail(job_id, stages, stage, str(exc))
            return None
        stages[stage] = "done"
        if stage == "plan" and isinstance(result, dict) and not raw:
            self._update(job_id, spec=json.dumps(result), stages=stages)
            for n in result.get("notes") or []:
                self.log(job_id, "info", f"Design notes: {n}")
            self.log(job_id, "info", f"AI plan validated: category={result['category']}, {len(result['plan']['parts'])} parts, {len(result['plan']['materials'])} materials")
        else:
            self._update(job_id, stages=stages)
        return result

    def _agent_activity(self, job_id: str, planner, stage: str, ok: bool, seconds: float, error: str | None = None) -> None:
        agent = getattr(planner, "agent", None) or {}
        aid = agent.get("id") or {"plan": "3d_artist", "review": "quality_inspector"}.get(stage, "3d_artist")
        prov = getattr(getattr(planner, "provider", None), "id", None)
        try:
            self.db.execute("INSERT INTO agent_activity(agent_id, job_id, action, provider, ok, seconds, error, ts) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                            (aid, job_id, stage, prov, int(ok), round(seconds, 2), (error or "")[:500], time.time()))
        except Exception:  # noqa: BLE001 — activity logging must never break a job
            pass

    def _build(self, job_id: str, spec: dict, stages: dict, work: Path, asset_id: str, version: int):
        exe = self.blender_path()
        out_dir = self.data_dir / "assets" / asset_id / f"v{version}"
        spec_path = work / f"spec_v{version}.json"
        spec_path.write_text(json.dumps(spec, indent=2), encoding="utf-8")
        stages["model"] = "running"
        self._update(job_id, status="running", stage="model", stages=stages)
        self.log(job_id, "info", f"Building v{version} in Blender: {exe}")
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
            code = blender.run_script(exe, TOOLKIT_DIR / "run_job.py", [str(spec_path), str(out_dir)],
                                      cwd=work, timeout=self.timeout_s(), on_line=on_line, cancel=self._cancel[job_id])
        except blender.Canceled as exc:
            shutil.rmtree(out_dir, ignore_errors=True)
            self._fail(job_id, stages, current["stage"], str(exc), status="canceled")
            return None, out_dir
        except (blender.BlenderRunError, OSError) as exc:
            shutil.rmtree(out_dir, ignore_errors=True)
            self._fail(job_id, stages, current["stage"], str(exc))
            return None, out_dir
        report_path = out_dir / "report.json"
        if code != 0 or not report_path.exists():
            shutil.rmtree(out_dir, ignore_errors=True)
            self._fail(job_id, stages, current["stage"], f"Blender exited with code {code} during '{current['stage']}'. See the job log.")
            return None, out_dir
        for s_ in BLENDER_STAGES:
            if stages.get(s_) in ("running", "pending"):
                stages[s_] = "done"
        self._update(job_id, stages=stages)
        return json.loads(report_path.read_text(encoding="utf-8")), out_dir

    def _save_version(self, job_id: str, asset_id: str, version: int, out_dir: Path, spec: dict, report: dict, kind: str,
                      change_summary: str | None, row: dict, asset_row: dict | None) -> None:
        now = time.time()
        if asset_row is not None:
            self.db.execute(
                "INSERT INTO assets(id, project, name, category, style, prompt, export_target, current_version, created_at, parent_id, variant, collection) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (asset_id, row["project"], spec["name"], spec["category"], spec["style"], spec["prompt"], spec["export_target"], version, now,
                 asset_row.get("parent_id"), asset_row.get("variant"), asset_row.get("collection")))
        else:
            self.db.execute("UPDATE assets SET current_version=?, status='draft' WHERE id=?", (version, asset_id))
        self.db.execute(
            "INSERT INTO asset_versions(asset_id, version, job_id, dir, spec, report, created_at, kind, change_summary) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (asset_id, version, job_id, str(out_dir), json.dumps(spec), json.dumps(report), now, kind, change_summary))
        s = report["summary"]
        self.log(job_id, "info", f"Saved {asset_id} v{version} ({report['stats']['triangles']:,} triangles, {s['passed']}/{s['total']} checks passed) in {report['total_s']} s")
        self._update(job_id, asset_id=asset_id)
        self.publish({"type": "asset", "asset_id": asset_id})


class _Stop(Exception):
    """Internal: a soft AI step was canceled after the job was already marked canceled."""


def _job_out(row: dict) -> dict:
    out = dict(row)
    out["stages"] = json.loads(out.get("stages") or "{}")
    out["spec"] = json.loads(out["spec"]) if out.get("spec") else None
    return out
