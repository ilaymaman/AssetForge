"""AI usage and billing ledger.

Every AI call (plan, revise/repair, review, style analysis, knowledge proposal) is recorded with what the provider
itself reported: tokens and, where the provider reports one, a cost. Nothing is estimated from price tables.

cost_kind tells the UI how to read cost_usd:
  billed          the provider charged this amount (OpenRouter credits)
  api_equivalent  the CLI reports what the call would cost on the API; your subscription is not charged per call (Claude Code)
  subscription    a subscription CLI that reports no cost (Codex, Antigravity, Gemini): tokens only
  free            local model (Ollama)
"""
from __future__ import annotations

import contextlib
import contextvars
import time
import uuid
from typing import Any, Iterator

_ctx: contextvars.ContextVar[dict | None] = contextvars.ContextVar("af_usage_ctx", default=None)

COST_KIND = {"openrouter": "billed", "claude-code": "api_equivalent", "codex": "subscription", "antigravity": "subscription",
             "gemini": "subscription", "ollama": "free"}

_IN = ("input_tokens", "prompt_tokens", "promptTokenCount", "inputTokens", "prompt")
_OUT = ("output_tokens", "completion_tokens", "candidatesTokenCount", "outputTokens", "candidates")
_CACHED = ("cache_read_input_tokens", "cached_input_tokens", "cached_tokens", "cachedContentTokenCount", "cached")


@contextlib.contextmanager
def scope(**ctx: Any) -> Iterator[None]:
    """Attribute AI calls made inside this block (same thread) to e.g. a job."""
    token = _ctx.set({**(_ctx.get() or {}), **ctx})
    try:
        yield
    finally:
        _ctx.reset(token)


def current() -> dict:
    return dict(_ctx.get() or {})


def _num(v: Any) -> int:
    try:
        return int(v) if v is not None and not isinstance(v, bool) else 0
    except (TypeError, ValueError):
        return 0


def _walk_tokens(obj: Any) -> tuple[int, int, int]:
    """Sum token counters from a provider usage blob of unknown shape (nested per-model stats included)."""
    i = o = c = 0
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, (dict, list)):
                a, b, d = _walk_tokens(v)
                i, o, c = i + a, o + b, c + d
            elif k in _IN:
                i += _num(v)
            elif k in _OUT:
                o += _num(v)
            elif k in _CACHED:
                c += _num(v)
    elif isinstance(obj, list):
        for v in obj:
            a, b, d = _walk_tokens(v)
            i, o, c = i + a, o + b, c + d
    return i, o, c


def normalize(provider_id: str, meta: dict | None) -> dict:
    """Turn an adapter's meta dict into ledger fields. Only provider-reported numbers are used."""
    meta = meta or {}
    usage = meta.get("usage") or {}
    tin, tout, cached = _walk_tokens(usage)
    if provider_id == "claude-code":
        cached = _num(usage.get("cache_read_input_tokens")) + _num(usage.get("cache_creation_input_tokens"))
        tin = _num(usage.get("input_tokens"))
        tout = _num(usage.get("output_tokens"))
    cost = None
    if provider_id == "claude-code" and meta.get("total_cost_usd") is not None:
        cost = float(meta["total_cost_usd"])
    elif provider_id == "openrouter" and isinstance(usage, dict) and usage.get("cost") is not None:
        cost = float(usage["cost"])
    elif provider_id == "ollama":
        cost = 0.0
    kind = COST_KIND.get(provider_id, "subscription")
    if cost is None and kind in ("billed", "api_equivalent"):
        kind = "unreported"
    return {"model": meta.get("model"), "duration_ms": _num(meta.get("duration_ms")), "input_tokens": tin, "output_tokens": tout,
            "cached_tokens": cached, "cost_usd": cost, "cost_kind": kind}


def record(db, provider_id: str, purpose: str, meta: dict | None, *, model: str | None = None, agent: str | None = None,
           ok: bool = True, error: str | None = None, duration_ms: int | None = None) -> dict:
    n = normalize(provider_id, meta)
    ctx = current()
    row = {"id": uuid.uuid4().hex[:16], "ts": time.time(), "provider": provider_id, "model": n["model"] or model, "purpose": purpose,
           "agent": agent, "job_id": ctx.get("job_id"), "ok": 1 if ok else 0,
           "duration_ms": n["duration_ms"] or _num(duration_ms), "input_tokens": n["input_tokens"], "output_tokens": n["output_tokens"],
           "cached_tokens": n["cached_tokens"], "cost_usd": n["cost_usd"], "cost_kind": n["cost_kind"], "error": (error or "")[:300] or None}
    db.execute("INSERT INTO ai_usage(id, ts, provider, model, purpose, agent, job_id, ok, duration_ms, input_tokens, output_tokens, "
               "cached_tokens, cost_usd, cost_kind, error) VALUES (:id, :ts, :provider, :model, :purpose, :agent, :job_id, :ok, :duration_ms, "
               ":input_tokens, :output_tokens, :cached_tokens, :cost_usd, :cost_kind, :error)", row)
    return row


# ---------------------------------------------------------------------------------------------- queries
def _totals(rows: list[dict]) -> dict:
    cost = [r["cost_usd"] for r in rows if r["cost_usd"] is not None]
    return {"calls": len(rows), "failed": sum(1 for r in rows if not r["ok"]),
            "input_tokens": sum(r["input_tokens"] or 0 for r in rows), "output_tokens": sum(r["output_tokens"] or 0 for r in rows),
            "cached_tokens": sum(r["cached_tokens"] or 0 for r in rows),
            "cost_usd": round(sum(cost), 6) if cost else None,
            "billed_usd": round(sum(r["cost_usd"] or 0 for r in rows if r["cost_kind"] == "billed"), 6),
            "seconds": round(sum(r["duration_ms"] or 0 for r in rows) / 1000, 1)}


def summary(db, days: int = 30, now: float | None = None) -> dict:
    """Totals, per-provider totals and a per-day series per provider for the last `days` days (local dates)."""
    now = now or time.time()
    since = now - days * 86400
    rows = db.all("SELECT * FROM ai_usage WHERE ts >= ? ORDER BY ts", (since,))
    day = lambda ts: time.strftime("%Y-%m-%d", time.localtime(ts))  # noqa: E731
    dates = [day(now - (days - 1 - i) * 86400) for i in range(days)]
    providers = sorted({r["provider"] for r in rows})
    series = {p: {d: {"cost_usd": 0.0, "tokens": 0, "calls": 0} for d in dates} for p in providers}
    for r in rows:
        d = day(r["ts"])
        if d in series[r["provider"]]:
            s = series[r["provider"]][d]
            s["cost_usd"] = round(s["cost_usd"] + (r["cost_usd"] or 0), 6)
            s["tokens"] += (r["input_tokens"] or 0) + (r["output_tokens"] or 0)
            s["calls"] += 1
    per = []
    for p in providers:
        pr = [r for r in rows if r["provider"] == p]
        models = sorted({r["model"] for r in pr if r["model"]})
        kinds = sorted({r["cost_kind"] for r in pr})
        jobs = {r["job_id"] for r in pr if r["job_id"]}
        per.append({"provider": p, "models": models, "cost_kinds": kinds, "generations": len(jobs), **_totals(pr),
                    "daily": [{"date": d, **series[p][d]} for d in dates]})
    all_time = db.one("SELECT COUNT(*) AS calls, MIN(ts) AS first FROM ai_usage") or {}
    return {"days": days, "dates": dates, "totals": _totals(rows), "providers": per,
            "all_time_calls": all_time.get("calls") or 0, "tracking_since": all_time.get("first")}


def generations(db, limit: int = 100) -> list[dict]:
    """One entry per job that made AI calls (newest first), with its calls and totals."""
    jobs = db.all("SELECT j.id, j.prompt, j.style, j.provider, j.status, j.kind, j.asset_id, j.created_at, a.name AS asset_name "
                  "FROM jobs j LEFT JOIN assets a ON a.id = j.asset_id "
                  "WHERE j.id IN (SELECT DISTINCT job_id FROM ai_usage WHERE job_id IS NOT NULL) ORDER BY j.created_at DESC LIMIT ?", (limit,))
    out = []
    for j in jobs:
        calls = db.all("SELECT * FROM ai_usage WHERE job_id = ? ORDER BY ts", (j["id"],))
        out.append({**j, "entries": calls, **_totals(calls), "providers": sorted({c["provider"] for c in calls})})
    return out


def for_job(db, job_id: str) -> dict:
    calls = db.all("SELECT * FROM ai_usage WHERE job_id = ? ORDER BY ts", (job_id,))
    return {"job_id": job_id, "entries": calls, **_totals(calls)}


def for_asset(db, asset_id: str) -> dict:
    """All AI usage for an asset across its jobs (generation, modifications, repairs, reviews)."""
    calls = db.all("SELECT u.*, j.kind AS job_kind FROM ai_usage u JOIN jobs j ON j.id = u.job_id WHERE j.asset_id = ? ORDER BY u.ts", (asset_id,))
    return {"asset_id": asset_id, "entries": calls, **_totals(calls)}


def other_usage(db, limit: int = 50) -> list[dict]:
    """AI calls made outside generation jobs (style analysis, knowledge proposals)."""
    return db.all("SELECT * FROM ai_usage WHERE job_id IS NULL ORDER BY ts DESC LIMIT ?", (limit,))
