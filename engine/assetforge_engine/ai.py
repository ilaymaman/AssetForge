"""AI planner: turns a prompt into a validated model plan using any configured provider adapter.

The AI never writes code: it returns a model plan (data) validated against the toolkit registry; validator errors are
fed back for a bounded number of retries.
"""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Callable

from .ops import MATERIAL_PRESETS, OPS, PlanValidationError, ops_reference, validate_plan
from .planner import STYLE_PARAMS, TARGET_LIMITS, AssetSpec
from .providers import (  # noqa: F401  (re-exported for callers/tests)
    ClaudeCodeProvider, Provider, ProviderCanceled, ProviderError, extract_json, make_provider,
)
from .skills import retrieve

_NUM3 = {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3}


def plan_schema(strict: bool = False) -> dict:
    """Loose schema (free-form params objects) or strict schema (every field required; params as JSON strings)."""
    if strict:
        num_or_null = {"type": ["number", "null"]}
        mat = {"type": "object", "additionalProperties": False,
               "required": ["id", "preset", "color", "roughness", "metallic", "emission_strength", "opacity"],
               "properties": {"id": {"type": "string"}, "preset": {"type": "string", "enum": MATERIAL_PRESETS},
                              "color": {"type": "string", "description": "#rrggbb"}, "roughness": num_or_null, "metallic": num_or_null,
                              "emission_strength": num_or_null, "opacity": num_or_null}}
        part = {"type": "object", "additionalProperties": False,
                "required": ["name", "op", "material", "accent_material", "params_json", "location", "rotation", "scale", "mirror", "array_json"],
                "properties": {"name": {"type": "string"}, "op": {"type": "string", "enum": list(OPS)}, "material": {"type": "string"},
                               "accent_material": {"type": ["string", "null"]},
                               "params_json": {"type": "string", "description": "JSON object string of this op's params"},
                               "location": {"type": "array", "items": {"type": "number"}},
                               "rotation": {"type": "array", "items": {"type": "number"}},
                               "scale": {"type": "array", "items": {"type": "number"}},
                               "mirror": {"type": "array", "items": {"type": "string", "enum": ["x", "y", "z"]}},
                               "array_json": {"type": ["string", "null"], "description": "JSON object string for array, or null"}}}
        return {"type": "object", "additionalProperties": False, "required": ["name", "category", "design_notes", "materials", "parts"],
                "properties": {"name": {"type": "string"}, "category": {"type": "string"}, "design_notes": {"type": "string"},
                               "materials": {"type": "array", "items": mat}, "parts": {"type": "array", "items": part}}}
    return {
        "type": "object", "additionalProperties": False, "required": ["name", "category", "design_notes", "materials", "parts"],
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
                               "location": _NUM3, "rotation": _NUM3, "scale": _NUM3,
                               "mirror": {"type": "array", "items": {"type": "string", "enum": ["x", "y", "z"]}},
                               "array": {"type": "object"}}}},
        },
    }


def normalize_output(data: dict) -> tuple[dict, list[str]]:
    """Convert either schema variant into the registry's plan shape. Returns (plan, decode_errors)."""
    errors: list[str] = []
    mats = []
    for m in data.get("materials") or []:
        if isinstance(m, dict):
            mats.append({k: v for k, v in m.items() if v is not None})
    parts = []
    for i, p in enumerate(data.get("parts") or []):
        if not isinstance(p, dict):
            continue
        q = {k: v for k, v in p.items() if v is not None and k not in ("params_json", "array_json")}
        for src, dst in (("params_json", "params"), ("array_json", "array")):
            raw = p.get(src)
            if isinstance(raw, str) and raw.strip() and raw.strip() != "null":
                try:
                    q[dst] = json.loads(raw)
                except json.JSONDecodeError as exc:
                    errors.append(f"parts[{i}].{src}: invalid JSON ({exc.msg})")
        for key in ("location", "rotation", "scale"):
            if key in q and (not isinstance(q[key], list) or len(q[key]) != 3):
                errors.append(f"parts[{i}].{key}: must have exactly 3 numbers")
        if not q.get("mirror"):
            q.pop("mirror", None)
        parts.append(q)
    return {"materials": mats, "parts": parts}, errors


STYLE_BRIEF = {
    "stylized": "Stylized fantasy: chunky exaggerated proportions, soft 1-2 cm bevels, warm saturated colors, readable hand-made details.",
    "lowpoly": "Low poly: faceted, 6-8 segments on round parts, no bevels, no tiny details, flat color blocks, under ~3000 triangles.",
    "studded": "Classic studded brick: boxy forms, studs on flat tops (stud_grid), all plastic materials, small bevels, flat shading.",
    "realistic": "Realistic: real-world dimensions, thin hardware, subtle bevels, muted physically based materials, 32+ segments on round parts.",
    "simulator": "Roblox simulator: oversized, 1.3x chunky, thick bevels, saturated high-contrast colors, a focal gem/glow.",
}

SYSTEM = """You are the 3D Artist agent of AssetForge, a game-asset production tool. You design props by writing a MODEL PLAN:
structured JSON that composes parameterized, pre-built Blender toolkit operations. You never write code and never use tools.
Return ONLY the JSON object matching the schema. Every part must use a listed op and only that op's params, within the listed ranges.
Quality bar: a polished, game-ready prop with layered detail (primary forms, secondary trims, tertiary hardware), parts that touch
(no floating pieces), believable proportions for the requested style, and clear material/value contrast."""

STRICT_NOTE = """# Output encoding for this provider
- `params_json`: the op's params as a JSON object encoded in a string, e.g. "{\\"size\\": [1, 0.5, 0.2], \\"bevel\\": 0.01}".
- `array_json`: null, or an array spec encoded as a string, e.g. "{\\"type\\": \\"radial\\", \\"count\\": 6, \\"axis\\": \\"z\\", \\"arc\\": 360}".
- `location`/`rotation`/`scale`: exactly 3 numbers (use [0,0,0], [0,0,0], [1,1,1] when unchanged); `mirror`: [] when unused;
  `accent_material` and unused material fields: null.
"""


def build_prompt(prompt: str, style: str, target: str, skills_text: str, feedback: str | None, strict: bool = False) -> str:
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
    if strict:
        parts.append(STRICT_NOTE)
    if feedback:
        parts.append("# Your previous plan was rejected by the validator. Fix exactly these problems and return the full corrected plan:\n" + feedback)
    return "\n".join(parts)


class AIPlanner:
    def __init__(self, provider: Provider, max_attempts: int = 3, timeout_s: float = 300):
        self.provider = provider
        self.max_attempts = max_attempts
        self.timeout_s = timeout_s

    @property
    def id(self) -> str:
        return f"ai:{self.provider.id}"

    def plan(self, prompt: str, style: str, target: str, work: Path, cancel: threading.Event, log: Callable[[str, str], None]) -> AssetSpec:
        if style not in STYLE_PARAMS:
            raise ProviderError(f"Unknown style '{style}'.")
        problems = self.provider.problems()
        if problems:
            raise ProviderError(" ".join(problems))
        strict = bool(getattr(self.provider, "strict", False))
        picked = retrieve(prompt, style, stage="plan", target=target, limit=5)
        log("info", "Retrieved skills: " + ", ".join(f"{s.id} ({', '.join(r)})" for s, _, r in picked))
        skills_text = "\n\n".join(f"## Skill: {s.name} (v{s.manifest.get('version', '1')})\n{s.doc.strip()}" for s, _, _ in picked)
        model = f" · model {self.provider.config.model}" if self.provider.config.model else ""
        feedback = None
        for attempt in range(1, self.max_attempts + 1):
            text = build_prompt(prompt, style, target, skills_text, feedback, strict)
            (work / f"ai_prompt_{attempt}.md").write_text(SYSTEM + "\n\n" + text, encoding="utf-8")
            log("info", f"Asking {self.provider.name}{model} for a model plan (attempt {attempt}/{self.max_attempts})…")
            data, meta = self.provider.structured(SYSTEM, text, plan_schema(strict), work, self.timeout_s, cancel)
            (work / f"ai_plan_{attempt}.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
            secs = (meta.get("duration_ms") or 0) / 1000
            log("info", f"Plan received in {secs:.1f} s: {len(data.get('parts') or [])} parts, {len(data.get('materials') or [])} materials")
            raw, decode_errors = normalize_output(data)
            try:
                if decode_errors:
                    raise PlanValidationError(decode_errors)
                plan = validate_plan(raw)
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
