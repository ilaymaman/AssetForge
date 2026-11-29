"""Geometry-locked material variants (reskins) for equipment progression.

A reskin keeps every part, transform and parameter of the source plan — only material presets/colors change —
so the rebuilt mesh, topology and UVs are identical; the build verifies this with geometry/UV hashes.
"""
from __future__ import annotations

import colorsys
import copy

SURFACE = {"wood", "painted_wood", "stone", "plastic", "leather", "fabric", "rubber"}
METAL = {"metal", "gold", "iron"}
ACCENT = {"gem", "emissive", "liquid", "glass"}

# role -> (preset, color, extra)
VARIANTS: dict[str, dict[str, tuple[str, str, dict]]] = {
    "Wooden":    {"surface": ("wood", "#9a6a3a", {}), "metal": ("iron", "#6b6f76", {}), "accent": ("gem", "#7a5230", {})},
    "Stone":     {"surface": ("stone", "#8d9096", {}), "metal": ("iron", "#55595f", {}), "accent": ("gem", "#b8c2cc", {})},
    "Iron":      {"surface": ("iron", "#7c8189", {}), "metal": ("iron", "#4d5158", {}), "accent": ("gem", "#c9d1d8", {})},
    "Gold":      {"surface": ("gold", "#e8b923", {}), "metal": ("gold", "#f4cf5d", {}), "accent": ("gem", "#d0213d", {})},
    "Diamond":   {"surface": ("gem", "#9ff0ff", {"emission_strength": 0.25}), "metal": ("metal", "#e6f4ff", {}), "accent": ("gem", "#ffffff", {})},
    "Emerald":   {"surface": ("gem", "#1fbf6a", {"emission_strength": 0.2}), "metal": ("gold", "#e8c45a", {}), "accent": ("gem", "#7dffb5", {})},
    "Obsidian":  {"surface": ("stone", "#241d2e", {"roughness": 0.25}), "metal": ("metal", "#5b4a75", {}), "accent": ("emissive", "#a855f7", {})},
    "Mythical":  {"surface": ("painted_wood", "#5b2a86", {}), "metal": ("gold", "#c9a7ff", {}), "accent": ("emissive", "#3ee0ff", {"emission_strength": 2.5})},
    "Legendary": {"surface": ("painted_wood", "#c2410c", {}), "metal": ("gold", "#ffd36b", {}), "accent": ("emissive", "#ffb020", {"emission_strength": 3.0})},
}


def _lum(hex_color: str) -> float:
    r, g, b = (int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return colorsys.rgb_to_hls(r, g, b)[1]


def _with_lightness(hex_color: str, k: float) -> str:
    r, g, b = (int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    r, g, b = colorsys.hls_to_rgb(h, max(0.0, min(1.0, l * k)), s)
    return "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))


def role(preset: str) -> str:
    if preset in METAL:
        return "metal"
    if preset in ACCENT:
        return "accent"
    return "surface"


def reskin_plan(plan: dict, variant: str) -> dict:
    """Return a copy of `plan` with only materials changed. Relative darkness inside a role is preserved
    (e.g. a dark inner core stays darker than the planks)."""
    if variant not in VARIANTS:
        raise ValueError(f"Unknown variant '{variant}'. Choose from {', '.join(VARIANTS)}")
    v = VARIANTS[variant]
    out = copy.deepcopy(plan)
    brightest: dict[str, float] = {}
    for m in plan["materials"]:
        r = role(m["preset"])
        brightest[r] = max(brightest.get(r, 0.0), _lum(m["color"]))
    for m in out["materials"]:
        r = role(m["preset"])
        if m["preset"] == "glass":
            continue  # glass stays glass (transparency), liquids/gems recolor below
        preset, color, extra = v[r]
        rel = _lum(m["color"]) / brightest[r] if brightest.get(r) else 1.0
        m["preset"] = preset if r != "accent" or m["preset"] != "liquid" else "liquid"
        m["color"] = _with_lightness(color, max(0.35, min(1.0, rel)))
        for k in ("roughness", "metallic", "emission_strength"):
            m.pop(k, None)
        m.update(extra)
    return out
