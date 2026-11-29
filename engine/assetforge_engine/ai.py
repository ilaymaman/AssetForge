"""AI provider adapters and the AI planner.

ClaudeCodeProvider drives the user's installed, already-authenticated Claude Code CLI in print mode:
  - subscription auth handled entirely by the CLI (we never read or touch credentials)
  - all tools disabled (--tools ""), no session persistence, structured output via --json-schema
  - runs in the job folder, killable on cancel/timeout
The AI never writes code: it returns a model plan (data) that is validated against the toolkit registry.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable

from .ops import MATERIAL_PRESETS, OPS, PlanValidationError, ops_reference, validate_plan
from .planner import STYLE_PARAMS, TARGET_LIMITS, AssetSpec
from .skills import retrieve


class ProviderError(RuntimeError):
    pass


class ProviderCanceled(RuntimeError):
    pass


def _run(cmd: list[str], stdin: str, cwd: Path, timeout: float, cancel: threading.Event) -> tuple[int, str, str]:
    proc = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out: dict[str, str] = {}

    def comm():
        o, e = proc.communicate(stdin)
        out["o"], out["e"] = o, e

    th = threading.Thread(target=comm, daemon=True)
    th.start()
    deadline = time.monotonic() + timeout
    while th.is_alive():
        if cancel.wait(0.25):
            proc.kill(); th.join(5)
            raise ProviderCanceled("Canceled while waiting for the AI provider.")
        if time.monotonic() > deadline:
            proc.kill(); th.join(5)
            raise ProviderError(f"AI provider did not answer within {int(timeout)} s.")
    return proc.returncode, out.get("o", ""), out.get("e", "")


class ClaudeCodeProvider:
    id = "claude-code"
    name = "Claude Code CLI"
    capabilities = ["text", "code", "structured", "image-understanding", "long-context"]

    def __init__(self, model: str | None = None):
        self.exe = shutil.which("claude")
        self.model = model

    def available(self) -> bool:
        return self.exe is not None

    def structured(self, system: str, prompt: str, schema: dict, cwd: Path, timeout: float, cancel: threading.Event) -> tuple[dict, dict]:
        if not self.exe:
            raise ProviderError("Claude Code CLI is not installed (command `claude` not found).")
        cmd = [self.exe, "-p", "--output-format", "json", "--tools", "", "--no-session-persistence",
               "--json-schema", json.dumps(schema, separators=(",", ":")), "--system-prompt", system]
        if self.model:
            cmd += ["--model", self.model]
        code, out, err = _run(cmd, prompt, cwd, timeout, cancel)
        try:
            env = json.loads(out)
        except json.JSONDecodeError:
            raise ProviderError(f"Claude Code returned non-JSON output (exit {code}): {(err or out)[:300]}") from None
        meta = {k: env.get(k) for k in ("duration_ms", "num_turns", "session_id", "total_cost_usd", "terminal_reason")}
        meta["usage"] = {k: (env.get("usage") or {}).get(k) for k in ("input_tokens", "output_tokens", "cache_read_input_tokens")}
        if env.get("is_error"):
            msg = str(env.get("result") or env.get("terminal_reason") or "unknown error")
            if re.search(r"auth|login|oauth|credential", msg, re.I):
                msg += " — open a terminal, run `claude`, and sign in again (AssetForge never handles your credentials)."
            raise ProviderError(f"Claude Code: {msg}")
        data = env.get("structured_output")
        if data is None:
            data = _extract_json(str(env.get("result", "")))
        if not isinstance(data, dict):
            raise ProviderError("Claude Code did not return a JSON object.")
        return data, meta


def _extract_json(text: str):
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    raw = m.group(1) if m else text[text.find("{"): text.rfind("}") + 1]
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


# --------------------------------------------------------------------------- plan schema for structured output
def plan_schema() -> dict:
    num3 = {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3}
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["name", "category", "design_notes", "materials", "parts"],
        "properties": {
            "name": {"type": "string", "maxLength": 60},
            "category": {"type": "string", "maxLength": 40, "description": "one lowercase word, e.g. chest, lantern, pickaxe"},
            "design_notes": {"type": "string", "maxLength": 600, "description": "2-4 sentences: silhouette, proportions, key details"},
            "materials": {"type": "array", "minItems": 1, "maxItems": 12, "items": {
                "type": "object", "required": ["id", "preset", "color"], "additionalProperties": False,
                "properties": {"id": {"type": "string"}, "preset": {"type": "string", "enum": MATERIAL_PRESETS}, "color": {"type": "string", "pattern": "^#[0-9a-fA-F]{6}$"},
                               "roughness": {"type": "number"}, "metallic": {"type": "number"}, "emission_strength": {"type": "number"}, "opacity": {"type": "number"}}}},
            "parts": {"type": "array", "minItems": 1, "maxItems": 160, "items": {
                "type": "object", "required": ["op", "material", "params"], "additionalProperties": False,
                "properties": {"name": {"type": "string"}, "op": {"type": "string", "enum": list(OPS)}, "material": {"type": "string"},
                               "accent_material": {"type": "string"}, "params": {"type": "object"},
                               "location": num3, "rotation": num3, "scale": num3,
                               "mirror": {"type": "array", "items": {"type": "string", "enum": ["x", "y", "z"]}},
                               "array": {"type": "object"}}}},
        },
    }


STYLE_BRIEF = {
    "stylized": "Stylized fantasy: chunky exaggerated proportions, soft 1-2 cm bevels, warm saturated colors, readable hand-made details.",
    "lowpoly": "Low poly: faceted, 6-8 segments on round parts, no bevels, no tiny details, flat color blocks, under ~3000 triangles.",
    "studded": "Classic studded brick: boxy forms, studs on flat tops (stud_grid), all plastic materials, small bevels, flat shading.",
    "realistic": "Realistic: real-world dimensions, thin hardware, subtle bevels, muted physically based materials, 32+ segments on round parts.",
    "simulator": "Roblox simulator: oversized, 1.3x chunky, thick bevels, saturated high-contrast colors, a focal gem/glow.",
}

SYSTEM = """You are the 3D Artist agent of AssetForge, a game-asset production tool. You design props by writing a MODEL PLAN:
structured JSON that composes parameterized, pre-built Blender toolkit operations. You never write code.
Return ONLY the JSON object matching the schema. Every part must use a listed op and only that op's params, within the listed ranges.
Quality bar: a polished, game-ready prop with layered detail (primary forms, secondary trims, tertiary hardware), parts that touch
(no floating pieces), believable proportions for the requested style, and clear material/value contrast."""


def build_prompt(prompt: str, style: str, target: str, skills_text: str, feedback: str | None) -> str:
    limit = TARGET_LIMITS.get(target, 20000)
    budget = STYLE_PARAMS[style]["budget"]
    parts = [
        f"# Asset request\n{prompt.strip()}\n",
        f"# Style: {style}\n{STYLE_BRIEF[style]}\nShading: {'flat' if STYLE_PARAMS[style]['flat'] else 'smooth with sharp edges by angle'}.\n",
        f"# Target: {target}\nHard limit {limit:,} triangles; aim for <= {budget:,}. Keep part instances (after mirror/array) under 400.\n",
        "# Toolkit ops (name, purpose, params with [min..max]=default)\n" + ops_reference() + "\n",
        "# Material presets\n" + ", ".join(MATERIAL_PRESETS) + "\n",
        "# Retrieved skills (follow these techniques)\n" + skills_text,
    ]
    if feedback:
        parts.append("# Your previous plan was rejected by the validator. Fix exactly these problems and return the full corrected plan:\n" + feedback)
    return "\n".join(parts)


class AIPlanner:
    def __init__(self, provider: ClaudeCodeProvider, max_attempts: int = 3, timeout_s: float = 300):
        self.provider = provider
        self.max_attempts = max_attempts
        self.timeout_s = timeout_s

    @property
    def id(self) -> str:
        return f"ai:{self.provider.id}"

    def plan(self, prompt: str, style: str, target: str, work: Path, cancel: threading.Event, log: Callable[[str, str], None]) -> AssetSpec:
        if style not in STYLE_PARAMS:
            raise ProviderError(f"Unknown style '{style}'.")
        picked = retrieve(prompt, style, stage="plan", target=target, limit=5)
        log("info", "Retrieved skills: " + ", ".join(f"{s.id} ({', '.join(r)})" for s, _, r in picked))
        skills_text = "\n\n".join(f"## Skill: {s.name} (v{s.manifest.get('version', '1')})\n{s.doc.strip()}" for s, _, _ in picked)
        feedback = None
        total_meta = []
        for attempt in range(1, self.max_attempts + 1):
            text = build_prompt(prompt, style, target, skills_text, feedback)
            (work / f"ai_prompt_{attempt}.md").write_text(SYSTEM + "\n\n" + text, encoding="utf-8")
            log("info", f"Asking {self.provider.name} for a model plan (attempt {attempt}/{self.max_attempts})…")
            data, meta = self.provider.structured(SYSTEM, text, plan_schema(), work, self.timeout_s, cancel)
            total_meta.append(meta)
            (work / f"ai_plan_{attempt}.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
            secs = (meta.get("duration_ms") or 0) / 1000
            log("info", f"Plan received in {secs:.1f} s: {len(data.get('parts', []))} parts, {len(data.get('materials', []))} materials")
            try:
                plan = validate_plan({"materials": data.get("materials"), "parts": data.get("parts")})
            except PlanValidationError as exc:
                feedback = "\n".join(f"- {e}" for e in exc.errors[:25])
                log("warn", f"Plan failed validation ({len(exc.errors)} problems): {str(exc)[:300]}")
                continue
            sp = dict(STYLE_PARAMS[style])
            category = re.sub(r"[^a-z0-9_-]", "", str(data.get("category", "prop")).lower())[:40] or "prop"
            notes = [str(data.get("design_notes", ""))[:600]] if data.get("design_notes") else []
            return AssetSpec(
                name=(str(data.get("name") or prompt)[:60]).strip() or "Asset", category=category, style=style, export_target=target,
                prompt=prompt, scale=1.0, height_scale=1.0, gem=False, palette={}, style_params=sp,
                max_triangles=TARGET_LIMITS.get(target, 20000), recommended_triangles=sp["budget"],
                planner=self.id, notes=notes, plan=plan, skills=[s.id for s, _, _ in picked],
            )
        raise ProviderError(f"The AI plan still failed validation after {self.max_attempts} attempts. Last problems:\n{feedback}")
