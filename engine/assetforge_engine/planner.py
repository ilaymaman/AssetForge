"""Asset planning.

`RuleBasedPlanner` is a deterministic keyword planner. It is NOT AI: it maps a prompt to one of the
supported procedural templates and derives parameters from explicit words (colors, size, gems).
An AI planner (e.g. Claude Code CLI) will produce the same `AssetSpec` schema later.
"""
from __future__ import annotations

import colorsys
import re
from typing import Literal

from pydantic import BaseModel, Field

Category = Literal["chest", "crate", "barrel", "sword", "potion"]
StyleId = Literal["stylized", "lowpoly", "studded", "realistic", "simulator", "cartoon", "stylized_realism", "scifi", "handpainted", "voxel"]

CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "chest": ["chest", "treasure", "loot box", "coffer"],
    "crate": ["crate", "supply box", "wooden box", "box"],
    "barrel": ["barrel", "keg", "cask"],
    "sword": ["sword", "blade", "saber", "sabre", "katana", "longsword"],
    "potion": ["potion", "flask", "elixir", "vial", "bottle"],
}

COLOR_WORDS: dict[str, str] = {
    "gold": "#e8b923", "golden": "#e8b923", "silver": "#c0c6cc", "iron": "#7a7f86", "steel": "#9aa3ab",
    "bronze": "#b0793a", "copper": "#c06a3a", "red": "#c8322b", "crimson": "#a3162c", "ruby": "#d0213d",
    "blue": "#2e6fd8", "sapphire": "#2350c8", "cyan": "#2ec4d6", "diamond": "#8fe9ff", "ice": "#a7e3ff",
    "green": "#2fa84f", "emerald": "#1fbf6a", "poison": "#7bd13a", "purple": "#8e44ad", "amethyst": "#9b59d0",
    "pink": "#e85d9e", "orange": "#ef7d22", "yellow": "#f2c53d", "black": "#26232b", "obsidian": "#2a2238",
    "dark": "#3a2c22", "white": "#eceae4", "dark oak": "#4e3420", "oak": "#9a6a3a", "wood": "#8b5a2b",
    "wooden": "#8b5a2b",
}
METAL_WORDS = {"gold", "golden", "silver", "iron", "steel", "bronze", "copper"}
GEM_WORDS = {"gem", "gems", "jewel", "jewels", "jeweled", "ruby", "sapphire", "emerald", "diamond", "amethyst", "crystal"}

STYLE_PARAMS: dict[str, dict] = {
    # bevel_abs: bevel width (m) at scale 1 · plank_mult scales plank/stave counts · band_scale scales metalwork
    "stylized":  {"bevel_abs": 0.012, "bevel_segments": 2, "flat": False, "sharp_angle": 40, "circle": 24, "studs": False, "rivets": True,  "plank_mult": 1.0, "band_scale": 1.2, "arc_segments": 2, "lid_ratio": 0.72, "jitter": 0.25, "chunk": 1.1,  "saturation": 1.15, "budget": 20000},
    "lowpoly":   {"bevel_abs": 0.0,   "bevel_segments": 1, "flat": True,  "sharp_angle": 40, "circle": 8,  "studs": False, "rivets": False, "plank_mult": 0.6, "band_scale": 1.0, "arc_segments": 1, "lid_ratio": 0.6,  "jitter": 0.0,  "chunk": 1.0,  "saturation": 1.0,  "budget": 3000},
    "studded":   {"bevel_abs": 0.004, "bevel_segments": 1, "flat": True,  "sharp_angle": 40, "circle": 12, "studs": True,  "rivets": False, "plank_mult": 0.7, "band_scale": 1.1, "arc_segments": 1, "lid_ratio": 0.6,  "jitter": 0.0,  "chunk": 1.05, "saturation": 1.1,  "budget": 12000},
    "realistic": {"bevel_abs": 0.006, "bevel_segments": 2, "flat": False, "sharp_angle": 35, "circle": 32, "studs": False, "rivets": True,  "plank_mult": 1.4, "band_scale": 0.85, "arc_segments": 3, "lid_ratio": 0.6, "jitter": 0.12, "chunk": 0.95, "saturation": 0.8,  "budget": 40000},
    "simulator": {"bevel_abs": 0.02,  "bevel_segments": 3, "flat": False, "sharp_angle": 45, "circle": 20, "studs": False, "rivets": True,  "plank_mult": 0.8, "band_scale": 1.6, "arc_segments": 2, "lid_ratio": 0.85, "jitter": 0.2,  "chunk": 1.3,  "saturation": 1.3,  "budget": 15000},
    "cartoon":   {"bevel_abs": 0.03,  "bevel_segments": 3, "flat": False, "sharp_angle": 50, "circle": 24, "studs": False, "rivets": True,  "plank_mult": 0.7, "band_scale": 1.5, "arc_segments": 2, "lid_ratio": 1.0,  "jitter": 0.35, "chunk": 1.35, "saturation": 1.5, "budget": 12000,
                  "palette_override": {"primary": "#d98a3d", "secondary": "#ffd23f", "accent": "#5a2d14", "gem": "#ff3b6b"}},
    "stylized_realism": {"bevel_abs": 0.009, "bevel_segments": 2, "flat": False, "sharp_angle": 38, "circle": 32, "studs": False, "rivets": True, "plank_mult": 1.2, "band_scale": 1.0, "arc_segments": 3, "lid_ratio": 0.68, "jitter": 0.15, "chunk": 1.0, "saturation": 0.9, "budget": 20000,
                         "palette_override": {"primary": "#6e4a2c", "secondary": "#8d939b", "accent": "#2a1c12"}},
    "scifi":     {"bevel_abs": 0.006, "bevel_segments": 1, "flat": False, "sharp_angle": 30, "circle": 32, "studs": False, "rivets": False, "plank_mult": 0.8, "band_scale": 1.1, "arc_segments": 3, "lid_ratio": 0.55, "jitter": 0.0,  "chunk": 1.0,  "saturation": 0.9,  "budget": 20000,
                  "material_remap": {"wood": "plastic", "painted_wood": "plastic", "leather": "rubber", "fabric": "rubber"},
                  "palette_override": {"primary": "#d9dde3", "secondary": "#4a5260", "accent": "#1b2430", "gem": "#38e1ff"}},
    "handpainted": {"bevel_abs": 0.015, "bevel_segments": 2, "flat": False, "sharp_angle": 40, "circle": 20, "studs": False, "rivets": True, "plank_mult": 1.0, "band_scale": 1.2, "arc_segments": 2, "lid_ratio": 0.75, "jitter": 0.3, "chunk": 1.1, "saturation": 1.25, "budget": 12000,
                    "palette_override": {"primary": "#a4542e", "secondary": "#e2b347", "accent": "#3b1d10"}},
    "voxel":     {"bevel_abs": 0.0,   "bevel_segments": 1, "flat": True,  "sharp_angle": 40, "circle": 12, "studs": False, "rivets": False, "plank_mult": 0.6, "band_scale": 1.2, "arc_segments": 1, "lid_ratio": 0.6,  "jitter": 0.0,  "chunk": 1.0,  "saturation": 1.15, "budget": 20000, "voxel": 26},
}

# Texture look-dev per style (used by the Blender bake): edge wear/highlights, cavity AO, vertical gradient, grain, rounded-edge normals.
STYLE_LOOK: dict[str, dict] = {
    "stylized":  {"edge_radius": 0.012, "edge_sharpness": 4.0, "edge_highlight": 0.45, "metal_wear": 0.7, "gradient": 0.35, "ao": 0.8, "grain_scale": 6.0, "bevel_normals": True},
    "lowpoly":   {"edge_radius": 0.004, "edge_sharpness": 3.0, "edge_highlight": 0.0,  "metal_wear": 0.2, "gradient": 0.25, "ao": 0.45, "grain_scale": 4.0, "bevel_normals": False},
    "studded":   {"edge_radius": 0.006, "edge_sharpness": 4.0, "edge_highlight": 0.2,  "metal_wear": 0.2, "gradient": 0.15, "ao": 0.6, "grain_scale": 4.0, "bevel_normals": True},
    "realistic": {"edge_radius": 0.006, "edge_sharpness": 5.0, "edge_highlight": 0.15, "metal_wear": 0.55, "gradient": 0.08, "ao": 1.0, "grain_scale": 10.0, "bevel_normals": True},
    "simulator": {"edge_radius": 0.02,  "edge_sharpness": 3.5, "edge_highlight": 0.55, "metal_wear": 0.8, "gradient": 0.45, "ao": 0.7, "grain_scale": 5.0, "bevel_normals": True},
    "cartoon":   {"edge_radius": 0.03,  "edge_sharpness": 3.0, "edge_highlight": 0.2,  "metal_wear": 0.4, "gradient": 0.35, "ao": 0.3, "grain_scale": 2.0, "bevel_normals": True},
    "stylized_realism": {"edge_radius": 0.008, "edge_sharpness": 4.5, "edge_highlight": 0.25, "metal_wear": 0.6, "gradient": 0.15, "ao": 0.9, "grain_scale": 8.0, "bevel_normals": True},
    "scifi":     {"edge_radius": 0.006, "edge_sharpness": 5.0, "edge_highlight": 0.35, "metal_wear": 0.3, "gradient": 0.1,  "ao": 0.8, "grain_scale": 6.0, "bevel_normals": True},
    "handpainted": {"edge_radius": 0.035, "edge_sharpness": 2.2, "edge_highlight": 1.0, "metal_wear": 1.0, "gradient": 0.85, "ao": 1.0, "grain_scale": 3.0, "bevel_normals": False, "posterize": True},
    "voxel":     {"edge_radius": 0.004, "edge_sharpness": 3.0, "edge_highlight": 0.15, "metal_wear": 0.2, "gradient": 0.3,  "ao": 0.6, "grain_scale": 3.0, "bevel_normals": False},
}
for _k, _v in STYLE_PARAMS.items():
    _v["look"] = STYLE_LOOK[_k]

# Quality modes (spec §13). Measured on a 6k-triangle chest baking on CPU: Standard ≈ 10 s for the whole job.
QUALITY_MODES: dict[str, dict] = {
    "Fast": {"bake": False, "renders": False, "review": False, "max_repairs": 0},
    "Standard": {"bake": True, "resolution": 1024, "samples": 24, "renders": True, "render_size": 512, "review": True, "max_repairs": 1},
    "High Quality": {"bake": True, "resolution": 2048, "samples": 64, "renders": True, "render_size": 1024, "review": True, "max_repairs": 2},
}

TARGET_LIMITS = {"Roblox": 20000, "Unity": 65000, "Unreal Engine": 100000, "Godot": 65000, "Blender": 1_000_000}

DEFAULT_PALETTES: dict[str, dict[str, str]] = {
    "chest": {"primary": "#8b5a2b", "secondary": "#d4a72c", "accent": "#2a1d14"},
    "crate": {"primary": "#a9773f", "secondary": "#7a5230", "accent": "#5c5f66"},
    "barrel": {"primary": "#93602f", "secondary": "#5f6369", "accent": "#5a3a1d"},
    "sword": {"primary": "#c9d1d8", "secondary": "#d4a72c", "accent": "#4a2c1d"},
    "potion": {"primary": "#d6eef5", "secondary": "#d0213d", "accent": "#b48a5a"},
}


class PlanError(ValueError):
    pass


class AssetSpec(BaseModel):
    name: str = Field(max_length=80)
    category: str = Field(max_length=40)
    style: StyleId
    export_target: str
    prompt: str = Field(max_length=2000)
    scale: float = Field(ge=0.4, le=2.5)
    height_scale: float = Field(ge=0.5, le=2.0)
    gem: bool
    palette: dict[str, str]
    style_params: dict
    max_triangles: int
    recommended_triangles: int
    planner: str = "rule-based-v2"
    notes: list[str] = []
    plan: dict = {}
    skills: list[str] = []
    constraints: dict = {}


def _adjust_saturation(hex_color: str, factor: float) -> str:
    r, g, b = (int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    s = max(0.0, min(1.0, s * factor))
    r, g, b = colorsys.hls_to_rgb(h, l, s)
    return "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))


def _find_words(text: str, words) -> list[str]:
    found = []
    for w in sorted(words, key=len, reverse=True):
        m = re.search(rf"\b{re.escape(w)}\b", text)
        if m:
            found.append((m.start(), w))
            text = text[: m.start()] + " " * len(w) + text[m.end():]
    return [w for _, w in sorted(found)]


def supported_categories() -> list[str]:
    return list(CATEGORY_KEYWORDS)


class RuleBasedPlanner:
    id = "rule-based-v2"

    def plan(self, prompt: str, style: str, export_target: str, palette_override: dict | None = None) -> AssetSpec:
        text = prompt.lower().strip()
        if not text:
            raise PlanError("Prompt is empty.")
        if style not in STYLE_PARAMS:
            raise PlanError(f"Unknown style '{style}'.")

        category = None
        best = None
        for cat, kws in CATEGORY_KEYWORDS.items():
            for kw in kws:
                m = re.search(rf"\b{re.escape(kw)}", text)
                if m and (best is None or m.start() < best):
                    best, category = m.start(), cat
        if category is None:
            raise PlanError(
                "The rule-based planner only knows these asset types: "
                + ", ".join(supported_categories())
                + ". AI planning for other assets needs a connected provider (not wired up yet)."
            )

        sp = dict(STYLE_PARAMS[style])
        palette = dict(DEFAULT_PALETTES[category])
        notes: list[str] = []

        gems = _find_words(text, GEM_WORDS & set(COLOR_WORDS))
        colors = [c for c in _find_words(text, COLOR_WORDS) if c not in gems]
        if gems:
            palette["gem"] = COLOR_WORDS[gems[0]]
        metals = [c for c in colors if c in METAL_WORDS]
        others = [c for c in colors if c not in METAL_WORDS]
        if category in ("chest", "barrel", "crate"):
            if metals:
                palette["secondary"] = COLOR_WORDS[metals[0]]
            if others:
                palette["primary"] = COLOR_WORDS[others[0]]
        elif category == "sword":
            if others:
                palette["primary"] = COLOR_WORDS[others[0]]
            if metals:
                palette["secondary"] = COLOR_WORDS[metals[0]]
        elif category == "potion":
            if others:
                palette["secondary"] = COLOR_WORDS[others[0]]
        if colors:
            notes.append("Colors from prompt: " + ", ".join(colors))

        scale = 1.0
        if re.search(r"\b(small|tiny|mini)\b", text):
            scale = 0.75
        if re.search(r"\b(large|big|huge|giant)\b", text):
            scale = 1.35
        height = 1.3 if re.search(r"\btall\b", text) else (0.8 if re.search(r"\b(short|squat|flat)\b", text) else 1.0)
        gem = bool(_find_words(text, GEM_WORDS)) or category == "chest" and "legendary" in text

        palette.update(sp.get("palette_override") or {})
        palette = {k: _adjust_saturation(v, sp["saturation"]) for k, v in palette.items()}
        if palette_override:  # explicit art-direction colors are used exactly as given
            palette.update(palette_override)
            notes.append("Palette from style/project art direction")
        title = re.sub(r"\s+", " ", prompt.strip())[:60]

        spec = AssetSpec(
            name=title[:1].upper() + title[1:],
            category=category,
            style=style,
            export_target=export_target,
            prompt=prompt,
            scale=scale,
            height_scale=height,
            gem=gem,
            palette=palette,
            style_params=sp,
            max_triangles=TARGET_LIMITS.get(export_target, 20000),
            recommended_triangles=sp["budget"],
            notes=notes,
        )
        from .ops import validate_plan  # local import keeps planner importable without the toolkit
        from .templates import build_plan

        spec.plan = validate_plan(build_plan(spec.model_dump()))
        return spec
