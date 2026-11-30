"""AI planner: turns a prompt into a validated model plan using any configured provider adapter.

The AI never writes code: it returns a model plan (data) validated against the toolkit registry; validator errors are
fed back for a bounded number of retries.
"""
from __future__ import annotations

import json
import re
import threading
import time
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
    "cartoon": "Cartoon: exaggerated squash-and-stretch proportions, very rounded 2-3 cm bevels, bold saturated flat colors, playful oversized details.",
    "stylized_realism": "Stylized realism: believable proportions and materials with slightly simplified, readable forms; moderate bevels, natural palette.",
    "scifi": "Sci-fi: clean hard-surface panels, chamfered edges, white/grey plates with dark recesses, glowing cyan emissive accents, no wood.",
    "handpainted": "Hand-painted: stylized chunky forms whose detail lives in painted texture: strong painted edge highlights, soft gradients, warm palette.",
    "voxel": "Voxel: the finished model is converted to cubic voxels; design bold, simple, chunky forms with large color regions (small details disappear).",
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


REVIEW_CRITERIA = ["shape", "proportions", "silhouette", "detail", "materials", "color", "style_consistency", "polish"]


def review_schema() -> dict:
    """Strict-compatible schema for the AI visual review (scores are labelled estimates, never the technical score)."""
    return {"type": "object", "additionalProperties": False, "required": ["verdict", "summary", "scores", "issues"],
            "properties": {
                "verdict": {"type": "string", "enum": ["pass", "needs_repair"]},
                "summary": {"type": "string"},
                "scores": {"type": "object", "additionalProperties": False, "required": REVIEW_CRITERIA,
                           "properties": {k: {"type": "number", "description": "0-10 estimate"} for k in REVIEW_CRITERIA}},
                "issues": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                                      "required": ["severity", "area", "observation", "fix"],
                                                      "properties": {"severity": {"type": "string", "enum": ["low", "medium", "high"]},
                                                                     "area": {"type": "string"}, "observation": {"type": "string"},
                                                                     "fix": {"type": "string"}}}}}}


REVIEW_SYSTEM = """You are the Quality Inspector agent of AssetForge. You inspect ACTUAL rendered images of a generated 3D game prop
and judge it against the request and the selected art style. Be specific and visual: name the part, what you see, and a concrete
fix expressible as changes to the model plan (sizes, positions, counts, colors, added/removed parts). Scores are 0-10 estimates.
Use verdict "needs_repair" only for problems a player would notice (wrong/missing key features, floating or intersecting parts,
broken proportions, unreadable silhouette, materials that contradict the request or style). Return ONLY the JSON object."""

REVISE_NOTE = """# Revision rules
- Return the COMPLETE revised plan (all materials and all parts), not a diff.
- Preserve every part that the change does not affect exactly as it is (same op, params and transforms).
- Also return `change_summary` (one or two sentences) and `change_type`: geometry | material | texture | optimization | redesign.
"""


def _revision_schema(strict: bool) -> dict:
    s = plan_schema(strict)
    s = json.loads(json.dumps(s))
    s["properties"]["change_summary"] = {"type": "string"}
    s["properties"]["change_type"] = {"type": "string", "enum": ["geometry", "material", "texture", "optimization", "redesign"]}
    s["required"] = s["required"] + ["change_summary", "change_type"]
    return s


def _plan_for_prompt(plan: dict, strict: bool) -> str:
    if not strict:
        return json.dumps(plan, separators=(",", ":"))
    parts = []
    for p in plan["parts"]:
        q = {k: v for k, v in p.items() if k not in ("params", "array")}
        q["params_json"] = json.dumps(p["params"], separators=(",", ":"))
        q["array_json"] = json.dumps(p["array"], separators=(",", ":")) if p.get("array") else None
        parts.append(q)
    return json.dumps({"materials": plan["materials"], "parts": parts}, separators=(",", ":"))


def constraints_text(c: dict | None) -> str:
    if not c:
        return ""
    lines = ["\n# User asset settings (must respect)"]
    if c.get("triangles"):
        lines.append(f"- Triangle budget: at most {int(c['triangles']):,} triangles (choose segment counts accordingly).")
    if c.get("materials"):
        lines.append(f"- Use at most {int(c['materials'])} materials.")
    if c.get("size"):
        x, y, z = c["size"]
        lines.append(f"- The finished asset will be uniformly scaled to fit {x} x {y} x {z} m (X x Y x Z); design proportions for that box.")
    return "\n".join(lines) + "\n"


STYLE_ANALYSIS_SYSTEM = """You are the Art Director agent of AssetForge. Study the attached reference images of game props and extract the
shared visual style so other agents can reproduce it. Be concrete (shapes, proportions, bevel sizes, materials, texture treatment).
Palette: 3-8 dominant colors as #rrggbb. Return ONLY the JSON object."""


def style_analysis_schema() -> dict:
    lst = {"type": "array", "items": {"type": "string"}}
    keys = ["summary", "shape_language", "silhouette", "proportions", "bevels", "materials", "textures", "palette", "positive", "negative"]
    return {"type": "object", "additionalProperties": False, "required": keys,
            "properties": {"summary": {"type": "string"}, "shape_language": {"type": "string"}, "silhouette": {"type": "string"},
                           "proportions": {"type": "string"}, "bevels": {"type": "string"}, "materials": {"type": "string"},
                           "textures": {"type": "string"}, "palette": lst, "positive": lst, "negative": lst}}


class AIPlanner:
    def __init__(self, provider: Provider, max_attempts: int = 3, timeout_s: float = 300, agent: dict | None = None, skills: list | None = None):
        self.provider = provider
        self.agent = agent or {}
        self.max_attempts = int(self.agent.get("retry_limit") or max_attempts)
        self.timeout_s = timeout_s
        self.skills = skills  # None = built-in library
        self.on_usage: Callable[..., None] | None = None  # set by the engine: records every call in the billing ledger

    def _call(self, purpose: str, system: str, text: str, schema: dict, work: Path, cancel: threading.Event, images=None):
        """provider.structured + a ledger entry (tokens/cost exactly as the provider reports them; failures too)."""
        t0 = time.time()
        try:
            data, meta = self.provider.structured(system, text, schema, work, self.timeout_s, cancel, images=images)
        except ProviderCanceled:
            raise
        except ProviderError as exc:
            self._usage(purpose, {}, ok=False, error=str(exc), duration_ms=int((time.time() - t0) * 1000))
            raise
        self._usage(purpose, meta, duration_ms=int((time.time() - t0) * 1000))
        return data, meta

    def _usage(self, purpose: str, meta: dict, **kw) -> None:
        if self.on_usage:
            try:
                self.on_usage(self.provider.id, purpose, meta, model=self.provider.config.model, agent=self.agent.get("id"), **kw)
            except Exception:  # noqa: BLE001 — accounting must never break generation
                pass

    def _require(self, permission: str, action: str) -> None:
        """Agents are data, and their permissions are enforced: a step runs only if the agent configured for it may do it."""
        if self.agent and permission not in (self.agent.get("permissions") or []):
            raise ProviderError(f"Agent '{self.agent.get('name', self.agent.get('id'))}' is not allowed to {action} "
                                f"(missing permission '{permission}'). Enable it on the Agents page.")

    def _system(self, default: str) -> str:
        return (self.agent.get("instructions") or "").strip() or default

    def _retrieve(self, prompt, style, target, category=None):
        from .skills import retrieve as _retrieve
        picked = _retrieve(prompt, style, stage="plan", target=target, category=category, limit=5, skills=self.skills)
        forced = [sid for sid in self.agent.get("skills", []) if sid not in {s.id for s, _, _ in picked}]
        if forced and self.skills is not None:
            by_id = {s.id: s for s in self.skills}
            picked += [(by_id[sid], 0.0, ["assigned to agent"]) for sid in forced if sid in by_id and by_id[sid].manifest.get("enabled", True)]
        return picked

    @property
    def id(self) -> str:
        return f"ai:{self.provider.id}"

    def plan(self, prompt: str, style: str, target: str, work: Path, cancel: threading.Event, log: Callable[[str, str], None],
             constraints: dict | None = None, art_direction: str | None = None, references: list[Path] | None = None) -> AssetSpec:
        self._require("plan_models", "plan models")
        if style not in STYLE_PARAMS:
            raise ProviderError(f"Unknown style '{style}'.")
        problems = self.provider.problems()
        if problems:
            raise ProviderError(" ".join(problems))
        strict = bool(getattr(self.provider, "strict", False))
        picked = self._retrieve(prompt, style, target)
        log("info", "Retrieved skills: " + ", ".join(f"{s.id} ({', '.join(r)})" for s, _, r in picked))
        skills_text = "\n\n".join(f"## Skill: {s.name} (v{s.manifest.get('version', '1')})\n{s.doc.strip()}" for s, _, _ in picked)
        model = f" · model {self.provider.config.model}" if self.provider.config.model else ""
        feedback = None
        for attempt in range(1, self.max_attempts + 1):
            text = build_prompt(prompt, style, target, skills_text, feedback, strict) + constraints_text(constraints) + (art_direction or "")
            imgs = [p for p in (references or []) if Path(p).is_file()] if self.provider.sees_images() else []
            if imgs:
                text += ("\n# Reference images attached\nMatch the design shown in user references and the look of style references: "
                         + ", ".join(Path(p).name for p in imgs) + "\n")
            (work / f"ai_prompt_{attempt}.md").write_text(self._system(SYSTEM) + "\n\n" + text, encoding="utf-8")
            log("info", f"Asking {self.provider.name}{model} for a model plan (attempt {attempt}/{self.max_attempts}"
                        + (f", {len(imgs)} reference images" if imgs else "") + ")…")
            data, meta = self._call("plan", self._system(SYSTEM), text, plan_schema(strict), work, cancel, images=imgs or None)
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

    # ------------------------------------------------------------------ modification / repair
    def revise(self, spec: dict, change: str, work: Path, cancel: threading.Event, log: Callable[[str, str], None],
               mode: str = "modify", tag: str = "rev") -> tuple[AssetSpec, str, str]:
        """Edit an existing plan for a natural-language change (modify) or review issues (repair)."""
        self._require("revise_models", "revise models")
        problems = self.provider.problems()
        if problems:
            raise ProviderError(" ".join(problems))
        strict = bool(getattr(self.provider, "strict", False))
        style, target = spec["style"], spec["export_target"]
        picked = self._retrieve(f"{spec['prompt']} {change}", style, target, spec.get("category"))
        skills_text = "\n\n".join(f"## Skill: {s.name}\n{s.doc.strip()}" for s, _, _ in picked)
        base = (f"# Original request\n{spec['prompt']}\n\n# Current model plan\n{_plan_for_prompt(spec['plan'], strict)}\n\n"
                + (f"# Requested change\n{change}\n" if mode == "modify" else f"# Visual review problems to fix\n{change}\n") + REVISE_NOTE)
        feedback = None
        for attempt in range(1, self.max_attempts + 1):
            text = build_prompt(base, style, target, skills_text, feedback, strict)
            (work / f"ai_{tag}_prompt_{attempt}.md").write_text(self._system(SYSTEM) + "\n\n" + text, encoding="utf-8")
            log("info", f"Asking {self.provider.name} to revise the plan ({mode}, attempt {attempt}/{self.max_attempts})…")
            data, meta = self._call(mode, self._system(SYSTEM), text, _revision_schema(strict), work, cancel)
            (work / f"ai_{tag}_plan_{attempt}.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
            raw, decode_errors = normalize_output(data)
            try:
                if decode_errors:
                    raise PlanValidationError(decode_errors)
                plan = validate_plan(raw)
            except PlanValidationError as exc:
                feedback = "\n".join(f"- {e}" for e in exc.errors[:25])
                log("warn", f"Revised plan failed validation ({len(exc.errors)} problems): {str(exc)[:300]}")
                continue
            new = AssetSpec(**{**{k: v for k, v in spec.items() if k in AssetSpec.model_fields}, "plan": plan, "planner": self.id,
                               "skills": [s.id for s, _, _ in picked]})
            summary = str(data.get("change_summary") or change)[:400]
            ctype = data.get("change_type") if data.get("change_type") in ("geometry", "material", "texture", "optimization", "redesign") else "geometry"
            log("info", f"Revision ({ctype}): {summary}")
            return new, summary, ctype
        raise ProviderError(f"The revised plan still failed validation after {self.max_attempts} attempts. Last problems:\n{feedback}")

    # ------------------------------------------------------------------ style analysis (spec §9.4)
    def analyze_style(self, images: list[Path], work: Path, cancel: threading.Event) -> dict:
        self._require("analyze_styles", "analyze styles")
        if not self.provider.sees_images():
            raise ProviderError(f"{self.provider.name} cannot inspect images.")
        if not images:
            raise ProviderError("The style has no reference images to analyze.")
        text = f"Analyze these {len(images)} reference images ({', '.join(Path(i).name for i in images)}) and describe their shared style."
        data, _ = self._call("style_analysis", self._system(STYLE_ANALYSIS_SYSTEM), text, style_analysis_schema(), work, cancel, images=images)
        data["palette"] = [c for c in data.get("palette") or [] if isinstance(c, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", c)][:8]
        return data

    # ------------------------------------------------------------------ knowledge manager (spec §18)
    def propose_guideline(self, asset: dict, feedback: str, existing: list[str], work: Path, cancel: threading.Event) -> dict:
        self._require("write_knowledge", "propose knowledge")
        schema = {"type": "object", "additionalProperties": False,
                  "required": ["guideline", "rationale", "categories", "promote_to_global", "target_skill"],
                  "properties": {"guideline": {"type": "string"}, "rationale": {"type": "string"},
                                 "categories": {"type": "array", "items": {"type": "string"}}, "promote_to_global": {"type": "boolean"},
                                 "target_skill": {"type": ["string", "null"]}}}
        text = (f"A user rejected a generated {asset.get('style')} {asset.get('category')} ('{asset.get('name')}').\n"
                f"Their feedback: {feedback}\nOriginal prompt: {asset.get('prompt')}\n"
                f"Existing project guidelines: {'; '.join(existing) or 'none'}\n"
                "Propose ONE concise, actionable guideline (max 2 sentences) for future assets in THIS project. "
                "Set promote_to_global true only if it is a general modeling technique rather than this project's taste.")
        data, _ = self._call("knowledge", self._system("You are the Knowledge Manager agent. Return ONLY the JSON object."), text, schema, work, cancel)
        return data

    # ------------------------------------------------------------------ visual review
    def review(self, spec: dict, report: dict, images: list[Path], work: Path, cancel: threading.Event,
               log: Callable[[str, str], None], tag: str = "review", context: str | None = None) -> dict:
        self._require("review_assets", "review assets")
        if not self.provider.sees_images():
            raise ProviderError(f"{self.provider.name} cannot inspect images.")
        s = report.get("summary", {})
        tech = f"{report['stats']['triangles']:,} triangles, {s.get('passed')}/{s.get('total')} technical checks passed"
        failing = [f"{c['label']}: {c['detail']}" for c in report.get("checks", []) if c["status"] != "pass"]
        names = ", ".join(p.stem.replace("_", " ") for p in images)
        text = (f"# Request\n{spec['prompt']}\n\n# Style\n{spec['style']}: {STYLE_BRIEF.get(spec['style'], '')}\n\n"
                f"# Design intent\n{' '.join(spec.get('notes') or [])}\nParts: {', '.join(sorted({p.get('name') or p['op'] for p in spec['plan']['parts']}))[:1500]}\n\n"
                f"# Technical validation (deterministic, already measured)\n{tech}\n" + ("\n".join(f"- {f}" for f in failing) + "\n" if failing else "")
                + f"\n# Renders attached\n{names}. The wireframe render (if present) shows topology only.\n" + (context or ""))
        (work / f"ai_{tag}_prompt.md").write_text(self._system(REVIEW_SYSTEM) + "\n\n" + text, encoding="utf-8")
        log("info", f"{self.provider.name} is inspecting {len(images)} renders…")
        data, meta = self._call("review", self._system(REVIEW_SYSTEM), text, review_schema(), work, cancel, images=images)
        (work / f"ai_{tag}.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
        issues = [i for i in data.get("issues") or [] if isinstance(i, dict)]
        scores = {k: max(0.0, min(10.0, float((data.get("scores") or {}).get(k, 0) or 0))) for k in REVIEW_CRITERIA}
        blocking = [i for i in issues if i.get("severity") == "high"]
        passed = data.get("verdict") == "pass" and not blocking
        out = {"provider": self.provider.id, "verdict": "pass" if passed else "needs_repair", "summary": str(data.get("summary", ""))[:800],
               "scores": scores, "estimate_avg": round(sum(scores.values()) / len(scores), 1), "issues": issues[:20],
               "seconds": round((meta.get("duration_ms") or 0) / 1000, 1)}
        log("info" if passed else "warn", f"AI review ({out['estimate_avg']}/10 est.): {out['verdict']} — {out['summary'][:200]}")
        return out
