"""AssetForge modeling-operation registry (pure Python, no bpy).

This is the contract between planners (rule-based or AI) and the Blender toolkit. A model plan is JSON data:
a list of materials and a list of parts, each part naming one registered op with typed, range-checked params.
Plans are validated against this registry before Blender runs — AI output is treated as untrusted data,
never executed as code.

Units: meters. Axes: Z up, -Y is the asset's front. Rotations in degrees (XYZ Euler).
The finished asset is re-centered so its pivot sits at the bottom center.
"""
from __future__ import annotations

import math
from typing import Any

# ----------------------------------------------------------------------------- param specs
# type: float | int | bool | enum | vec3 | points2 | points3 | sections
F = lambda lo, hi, d, doc="": {"type": "float", "min": lo, "max": hi, "default": d, "doc": doc}  # noqa: E731
I = lambda lo, hi, d, doc="": {"type": "int", "min": lo, "max": hi, "default": d, "doc": doc}  # noqa: E731
B = lambda d, doc="": {"type": "bool", "default": d, "doc": doc}  # noqa: E731
E = lambda choices, d, doc="": {"type": "enum", "choices": choices, "default": d, "doc": doc}  # noqa: E731
V3 = lambda lo, hi, d, doc="": {"type": "vec3", "min": lo, "max": hi, "default": d, "doc": doc}  # noqa: E731
P2 = lambda lo, hi, n_min, n_max, d, doc="": {"type": "points2", "min": lo, "max": hi, "min_items": n_min, "max_items": n_max, "default": d, "doc": doc}  # noqa: E731
P3 = lambda lo, hi, n_min, n_max, d, doc="": {"type": "points3", "min": lo, "max": hi, "min_items": n_min, "max_items": n_max, "default": d, "doc": doc}  # noqa: E731

L = 10.0  # max absolute length in meters for any single dimension

OPS: dict[str, dict[str, Any]] = {
    # ---------------------------------------------------------------- primitives
    "box": {
        "kind": "primitive", "doc": "Box centered on its origin.",
        "params": {"size": V3(0.002, L, [1, 1, 1], "x y z size"), "bevel": F(0, 1, 0, "edge bevel width"), "bevel_segments": I(1, 6, 1), "taper": F(0, 0.95, 0, "shrink top face (0 = none)")},
    },
    "cylinder": {
        "kind": "primitive", "doc": "Capped cylinder/cone along local Z, centered.",
        "params": {"radius": F(0.002, L, 0.5), "radius_top": F(-1, L, -1, "-1 = same as radius"), "depth": F(0.002, L, 1), "segments": I(3, 96, 24), "bevel": F(0, 1, 0), "bevel_segments": I(1, 6, 1)},
    },
    "sphere": {
        "kind": "primitive", "doc": "UV sphere centered on origin. Use transform scale for ellipsoids.",
        "params": {"radius": F(0.002, L, 0.5), "segments": I(4, 96, 24), "rings": I(3, 48, 12)},
    },
    "torus": {
        "kind": "primitive", "doc": "Ring around local Z.",
        "params": {"major_radius": F(0.005, L, 0.5), "minor_radius": F(0.001, L, 0.08), "major_segments": I(3, 128, 32), "minor_segments": I(3, 48, 10)},
    },
    "lathe": {
        "kind": "primitive", "doc": "Revolve a [radius, z] profile (bottom to top) around Z. radius 0 = pole. closed joins last->first point (rings).",
        "params": {"profile": P2(0, L, 2, 64, [[0, 0], [0.4, 0], [0.5, 0.5], [0.3, 1], [0, 1]]), "segments": I(3, 96, 24), "closed": B(False)},
    },
    "prism": {
        "kind": "primitive", "doc": "Extrude a closed 2D [y, z] polygon along X (length), centered.",
        "params": {"profile": P2(-L, L, 3, 64, [[-0.5, 0], [0.5, 0], [0.5, 0.5], [-0.5, 0.5]]), "length": F(0.002, L, 1)},
    },
    "loft": {
        "kind": "primitive", "doc": "Connect cross-sections (lists of [x,y,z]) with equal point counts; a 1-point section is a pole/tip.",
        "params": {"sections": {"type": "sections", "min": -L, "max": L, "min_items": 2, "max_items": 48, "default": [[[-0.1, -0.1, 0], [0.1, -0.1, 0], [0.1, 0.1, 0], [-0.1, 0.1, 0]], [[0, 0, 1]]]}},
    },
    "tube": {
        "kind": "primitive", "doc": "Sweep a circle along a path of [x,y,z] points (handles, pipes, wires, wraps). smooth adds Catmull-Rom subdivision.",
        "params": {"points": P3(-L, L, 2, 128, [[0, 0, 0], [0, 0, 1]]), "radius": F(0.001, 2, 0.03), "radius_end": F(-1, 2, -1, "-1 = same"), "segments": I(3, 48, 12), "smooth": I(0, 8, 3, "subdivisions between points"), "closed": B(False), "caps": B(True)},
    },
    # ---------------------------------------------------------------- procedural components
    "plank_panel": {
        "kind": "component", "doc": "Panel of individual beveled planks with gaps, lying in the XZ plane (front faces -Y). Varied widths/thickness for hand-made feel.",
        "params": {"width": F(0.02, L, 1.2), "height": F(0.02, L, 0.8), "thickness": F(0.004, 1, 0.06), "planks": I(1, 24, 4), "gap": F(0, 0.1, 0.012), "direction": E(["horizontal", "vertical"], "horizontal"), "bevel": F(0, 0.1, 0.012), "bevel_segments": I(1, 4, 2), "jitter": F(0, 0.5, 0.15, "random width/depth variation"), "seed": I(0, 9999, 1)},
    },
    "curved_plank_lid": {
        "kind": "component", "doc": "Half-cylinder lid (axis along X) made of separate curved planks. Use for chest lids.",
        "params": {"length": F(0.05, L, 1.2), "radius": F(0.02, L, 0.4), "thickness": F(0.005, 1, 0.06), "planks": I(2, 16, 5), "gap": F(0, 0.1, 0.01), "height_ratio": F(0.2, 1.2, 0.75, "vertical squash"), "arc_segments": I(1, 8, 2, "segments per plank"), "bevel": F(0, 0.05, 0.01), "end_caps": B(True)},
    },
    "staves": {
        "kind": "component", "doc": "Barrel body made of separate bulging staves around Z (bottom at z=0).",
        "params": {"radius": F(0.02, L, 0.5), "height": F(0.05, L, 1.3), "bulge": F(0, 0.5, 0.12), "staves": I(5, 48, 14), "gap": F(0, 0.05, 0.006), "thickness": F(0.005, 0.5, 0.05), "rings": I(2, 24, 8), "top_bottom": B(True, "add end discs")},
    },
    "metal_band": {
        "kind": "component", "doc": "Straight metal strap along X with optional dome rivets on its front (-Y) face.",
        "params": {"length": F(0.02, L, 1.0), "width": F(0.005, 1, 0.08), "thickness": F(0.002, 0.2, 0.015), "rivets": I(0, 40, 4), "rivet_radius": F(0.002, 0.1, 0.012), "bevel": F(0, 0.05, 0.004)},
    },
    "curved_band": {
        "kind": "component", "doc": "Arc-shaped strap around the X axis (wraps a curved lid) or a full ring when arc=360 around Z (barrel hoop) — see axis.",
        "params": {"radius": F(0.01, L, 0.42), "arc": F(10, 360, 180, "degrees"), "width": F(0.005, 1, 0.08), "thickness": F(0.002, 0.2, 0.015), "segments": I(4, 128, 24), "axis": E(["x", "z"], "x"), "height_ratio": F(0.2, 1.5, 1.0, "vertical squash (x axis only)"), "rivets": I(0, 64, 0), "rivet_radius": F(0.002, 0.1, 0.012)},
    },
    "rivet": {
        "kind": "component", "doc": "Single rivet/bolt head pointing +Z.",
        "params": {"radius": F(0.002, 0.3, 0.015), "height": F(0.001, 0.3, 0.01), "style": E(["dome", "hex", "flat"], "dome"), "segments": I(4, 32, 10)},
    },
    "hinge": {
        "kind": "component", "doc": "Strap hinge: leaf plate + knuckle barrel along X. Leaf extends -Z from the knuckle.",
        "params": {"width": F(0.01, 1, 0.12), "leaf_length": F(0.01, 1, 0.16), "thickness": F(0.002, 0.1, 0.012), "knuckle_radius": F(0.003, 0.1, 0.018), "rivets": I(0, 6, 2)},
    },
    "lock_plate": {
        "kind": "component", "doc": "Front lock plate in XZ plane (face -Y) with optional keyhole and hasp.",
        "params": {"width": F(0.02, 1, 0.22), "height": F(0.02, 1, 0.26), "thickness": F(0.003, 0.2, 0.025), "shape": E(["shield", "rect", "round"], "shield"), "keyhole": B(True), "hasp": B(True), "bevel": F(0, 0.05, 0.008)},
    },
    "corner_bracket": {
        "kind": "component", "doc": "L-shaped metal corner guard wrapping a box corner (corner at origin, arms along +X and +Y, height along +Z).",
        "params": {"arm": F(0.01, 1, 0.12), "height": F(0.01, 2, 0.14), "thickness": F(0.002, 0.1, 0.012), "rivets": B(True)},
    },
    "chain": {
        "kind": "component", "doc": "Chain of alternating torus links along +Z.",
        "params": {"links": I(1, 60, 6), "link_length": F(0.01, 1, 0.08), "link_width": F(0.005, 1, 0.045), "wire_radius": F(0.002, 0.1, 0.009), "segments": I(4, 24, 10)},
    },
    "rope": {
        "kind": "component", "doc": "Twisted rope of 2–4 strands following a path of [x,y,z] points.",
        "params": {"points": P3(-L, L, 2, 64, [[0, 0, 0], [0, 0, 1]]), "radius": F(0.003, 0.5, 0.02), "strands": I(2, 4, 3), "twists_per_meter": F(1, 80, 18), "segments": I(4, 16, 6), "closed": B(False)},
    },
    "wrap": {
        "kind": "component", "doc": "Leather/cloth wrap spiraling around a Z-axis cylinder (grips, handles).",
        "params": {"radius": F(0.005, 1, 0.05), "length": F(0.01, L, 0.4), "band_radius": F(0.002, 0.1, 0.012), "turns": F(1, 60, 8), "segments": I(4, 16, 6)},
    },
    "gem": {
        "kind": "component", "doc": "Faceted gem along +Z, centered.",
        "params": {"radius": F(0.003, 1, 0.08), "height": F(0.003, 1, 0.1), "facets": I(4, 24, 8), "cut": E(["brilliant", "emerald", "round"], "brilliant")},
    },
    "crystal_cluster": {
        "kind": "component", "doc": "Cluster of pointed hexagonal crystals growing from z=0.",
        "params": {"count": I(1, 24, 5), "height": F(0.02, L, 0.6), "radius": F(0.005, 1, 0.08), "spread": F(0, 2, 0.15), "tilt": F(0, 60, 22, "max lean in degrees"), "seed": I(0, 9999, 3)},
    },
    "bottle": {
        "kind": "component", "doc": "Glass bottle shell (bottom at z=0) with neck and lip.",
        "params": {"shape": E(["round", "flask", "tall", "square"], "round"), "body_radius": F(0.01, 2, 0.4), "body_height": F(0.01, 3, 0.75), "neck_radius": F(0.005, 1, 0.11), "neck_height": F(0.005, 2, 0.28), "lip": F(0, 0.1, 0.03), "segments": I(4, 64, 24)},
    },
    "liquid": {
        "kind": "component", "doc": "Liquid fill matching a 'bottle' with the same shape params; fill 0..1 of the body.",
        "params": {"shape": E(["round", "flask", "tall", "square"], "round"), "body_radius": F(0.01, 2, 0.4), "body_height": F(0.01, 3, 0.75), "fill": F(0.05, 1, 0.65), "inset": F(0.002, 0.2, 0.025), "segments": I(4, 64, 24)},
    },
    "blade": {
        "kind": "component", "doc": "Sword/knife blade along +Z from z=0 with diamond cross-section, optional fuller groove.",
        "params": {"length": F(0.05, 4, 1.1), "width": F(0.01, 1, 0.16), "thickness": F(0.003, 0.2, 0.035), "tip": E(["point", "clipped", "rounded", "leaf"], "point"), "tip_length": F(0.02, 0.6, 0.18, "fraction of length"), "fuller": B(True), "taper": F(0, 0.8, 0.15, "width loss before the tip"), "segments": I(2, 32, 8)},
    },
    "axe_head": {
        "kind": "component", "doc": "Axe head in XZ plane: eye at origin, blade extending +X with curved edge.",
        "params": {"length": F(0.05, 2, 0.32), "edge_height": F(0.05, 2, 0.34), "neck_height": F(0.02, 1, 0.1), "thickness": F(0.005, 0.3, 0.05), "edge_curve": F(0, 0.5, 0.18), "double": B(False), "segments": I(4, 32, 10)},
    },
    "stud_grid": {
        "kind": "component", "doc": "Grid of classic toy-brick studs on a flat top (studs start at z=0).",
        "params": {"width": F(0.05, L, 1.0), "depth": F(0.05, L, 1.0), "spacing": F(0.05, 1, 0.25), "radius": F(0.01, 0.3, 0.07), "height": F(0.005, 0.3, 0.05), "segments": I(6, 32, 12)},
    },
    "trim_frame": {
        "kind": "component", "doc": "Rectangular raised frame in XZ plane (face -Y) for panels, doors, signs.",
        "params": {"width": F(0.02, L, 1.0), "height": F(0.02, L, 0.8), "border": F(0.004, 1, 0.06), "depth": F(0.002, 0.5, 0.03), "bevel": F(0, 0.05, 0.006)},
    },
}

MATERIAL_PRESETS = ["wood", "painted_wood", "metal", "gold", "iron", "plastic", "stone", "glass", "liquid", "gem", "leather", "fabric", "emissive", "rubber"]

LIMITS = {"max_parts": 160, "max_materials": 12, "max_array_count": 64, "max_total_instances": 600}


# ----------------------------------------------------------------------------- validation
class PlanValidationError(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors[:12]) + (f" (+{len(errors) - 12} more)" if len(errors) > 12 else ""))
        self.errors = errors


def _num(v, lo, hi, path, errs, integer=False):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or (isinstance(v, float) and not math.isfinite(v)):
        errs.append(f"{path}: expected number, got {type(v).__name__}")
        return None
    if integer:
        v = int(round(v))
    if v < lo or v > hi:
        errs.append(f"{path}: {v} outside [{lo}, {hi}]")
        return None
    return v


def _validate_param(spec, v, path, errs):
    t = spec["type"]
    if t == "float":
        return _num(v, spec["min"], spec["max"], path, errs)
    if t == "int":
        return _num(v, spec["min"], spec["max"], path, errs, integer=True)
    if t == "bool":
        if not isinstance(v, bool):
            errs.append(f"{path}: expected true/false")
            return None
        return v
    if t == "enum":
        if v not in spec["choices"]:
            errs.append(f"{path}: '{v}' not in {spec['choices']}")
            return None
        return v
    if t == "vec3":
        if not isinstance(v, list) or len(v) != 3:
            errs.append(f"{path}: expected [x, y, z]")
            return None
        out = [_num(x, spec["min"], spec["max"], f"{path}[{i}]", errs) for i, x in enumerate(v)]
        return None if None in out else out
    if t in ("points2", "points3"):
        n = 2 if t == "points2" else 3
        if not isinstance(v, list) or not (spec["min_items"] <= len(v) <= spec["max_items"]):
            errs.append(f"{path}: expected {spec['min_items']}–{spec['max_items']} points")
            return None
        out = []
        for i, p in enumerate(v):
            if not isinstance(p, list) or len(p) != n:
                errs.append(f"{path}[{i}]: expected {n} numbers")
                return None
            q = [_num(x, spec["min"], spec["max"], f"{path}[{i}]", errs) for x in p]
            if None in q:
                return None
            out.append(q)
        return out
    if t == "sections":
        if not isinstance(v, list) or not (spec["min_items"] <= len(v) <= spec["max_items"]):
            errs.append(f"{path}: expected {spec['min_items']}–{spec['max_items']} sections")
            return None
        counts = {len(s) for s in v if isinstance(s, list) and len(s) > 1}
        if len(counts) > 1:
            errs.append(f"{path}: all multi-point sections must have the same point count")
            return None
        out = []
        for i, sec in enumerate(v):
            if not isinstance(sec, list) or not sec or len(sec) > 64:
                errs.append(f"{path}[{i}]: expected 1–64 points")
                return None
            pts = _validate_param({"type": "points3", "min": spec["min"], "max": spec["max"], "min_items": 1, "max_items": 64}, sec, f"{path}[{i}]", errs)
            if pts is None:
                return None
            out.append(pts)
        return out
    errs.append(f"{path}: unknown param type {t}")
    return None


def _vec(v, path, errs, lo=-L, hi=L, default=(0, 0, 0)):
    if v is None:
        return list(default)
    return _validate_param({"type": "vec3", "min": lo, "max": hi}, v, path, errs)


def validate_plan(plan: dict) -> dict:
    """Return a normalized plan (defaults filled, ints rounded) or raise PlanValidationError."""
    errs: list[str] = []
    if not isinstance(plan, dict):
        raise PlanValidationError(["plan must be an object"])
    mats_in = plan.get("materials")
    parts_in = plan.get("parts")
    if not isinstance(mats_in, list) or not mats_in:
        errs.append("materials: need at least one material")
        mats_in = []
    if not isinstance(parts_in, list) or not parts_in:
        errs.append("parts: need at least one part")
        parts_in = []
    if len(mats_in) > LIMITS["max_materials"]:
        errs.append(f"materials: at most {LIMITS['max_materials']}")
    if len(parts_in) > LIMITS["max_parts"]:
        errs.append(f"parts: at most {LIMITS['max_parts']}")

    materials = []
    ids = set()
    for i, m in enumerate(mats_in[: LIMITS["max_materials"]]):
        p = f"materials[{i}]"
        if not isinstance(m, dict):
            errs.append(f"{p}: expected object"); continue
        mid = m.get("id")
        if not isinstance(mid, str) or not mid or len(mid) > 40:
            errs.append(f"{p}.id: required short string"); continue
        if mid in ids:
            errs.append(f"{p}.id: duplicate '{mid}'")
        ids.add(mid)
        preset = m.get("preset", "plastic")
        if preset not in MATERIAL_PRESETS:
            errs.append(f"{p}.preset: '{preset}' not in {MATERIAL_PRESETS}")
        color = m.get("color", "#808080")
        if not (isinstance(color, str) and len(color) == 7 and color[0] == "#" and all(c in "0123456789abcdefABCDEF" for c in color[1:])):
            errs.append(f"{p}.color: expected #rrggbb")
            color = "#808080"
        out = {"id": mid, "preset": preset, "color": color.lower()}
        for k, lo, hi in (("roughness", 0, 1), ("metallic", 0, 1), ("emission_strength", 0, 20), ("opacity", 0.05, 1)):
            if k in m and m[k] is not None:
                v = _num(m[k], lo, hi, f"{p}.{k}", errs)
                if v is not None:
                    out[k] = v
        materials.append(out)

    parts = []
    instances = 0
    for i, part in enumerate(parts_in[: LIMITS["max_parts"]]):
        p = f"parts[{i}]"
        if not isinstance(part, dict):
            errs.append(f"{p}: expected object"); continue
        op = part.get("op")
        if op not in OPS:
            errs.append(f"{p}.op: unknown op '{op}'"); continue
        spec = OPS[op]["params"]
        raw = part.get("params") or {}
        if not isinstance(raw, dict):
            errs.append(f"{p}.params: expected object"); continue
        unknown = set(raw) - set(spec)
        if unknown:
            errs.append(f"{p}.params: unknown {sorted(unknown)} for op '{op}'")
        params = {}
        for name, ps in spec.items():
            if name in raw:
                v = _validate_param(ps, raw[name], f"{p}.params.{name}", errs)
                params[name] = v if v is not None else ps["default"]
            else:
                params[name] = ps["default"]
        mat = part.get("material")
        if mat not in ids:
            errs.append(f"{p}.material: '{mat}' is not a declared material id")
        accent = part.get("accent_material")
        if accent is not None and accent not in ids:
            errs.append(f"{p}.accent_material: '{accent}' is not a declared material id")
        name = part.get("name") or f"{op}_{i}"
        if not isinstance(name, str) or len(name) > 60:
            name = f"{op}_{i}"
        loc = _vec(part.get("location"), f"{p}.location", errs)
        rot = _vec(part.get("rotation"), f"{p}.rotation", errs, -720, 720)
        scl = _vec(part.get("scale"), f"{p}.scale", errs, 0.01, 50, (1, 1, 1))
        mirror = part.get("mirror", [])
        if isinstance(mirror, str):
            mirror = [mirror]
        if not isinstance(mirror, list) or any(a not in ("x", "y", "z") for a in mirror):
            errs.append(f"{p}.mirror: list of 'x'/'y'/'z'")
            mirror = []
        array = part.get("array")
        arr = None
        if array is not None:
            if not isinstance(array, dict):
                errs.append(f"{p}.array: expected object")
            else:
                kind = array.get("type", "linear")
                count = _num(array.get("count", 1), 1, LIMITS["max_array_count"], f"{p}.array.count", errs, integer=True) or 1
                if kind == "linear":
                    off = _vec(array.get("offset"), f"{p}.array.offset", errs, -L, L, (0.1, 0, 0))
                    arr = {"type": "linear", "count": count, "offset": off}
                elif kind == "radial":
                    axis = array.get("axis", "z")
                    if axis not in ("x", "y", "z"):
                        errs.append(f"{p}.array.axis: x/y/z"); axis = "z"
                    arc = _num(array.get("arc", 360), 1, 360, f"{p}.array.arc", errs) or 360
                    arr = {"type": "radial", "count": count, "axis": axis, "arc": arc}
                else:
                    errs.append(f"{p}.array.type: 'linear' or 'radial'")
        copies = (arr["count"] if arr else 1) * (2 ** len(set(mirror)))
        instances += copies
        parts.append({"name": name, "op": op, "params": params, "material": mat, "accent_material": accent, "location": loc, "rotation": rot, "scale": scl,
                      "mirror": sorted(set(mirror)), "array": arr})
    if instances > LIMITS["max_total_instances"]:
        errs.append(f"too many part instances after arrays/mirrors ({instances} > {LIMITS['max_total_instances']})")
    if errs:
        raise PlanValidationError(errs)
    return {"materials": materials, "parts": parts}


def ops_reference(names: list[str] | None = None) -> str:
    """Compact human/AI-readable reference of ops and their params."""
    lines = []
    for name, op in OPS.items():
        if names and name not in names:
            continue
        ps = []
        for pn, s in op["params"].items():
            if s["type"] in ("float", "int"):
                ps.append(f"{pn}:{s['type']}[{s['min']}..{s['max']}]={s['default']}")
            elif s["type"] == "enum":
                ps.append(f"{pn}:{'|'.join(s['choices'])}={s['default']}")
            elif s["type"] == "bool":
                ps.append(f"{pn}:bool={str(s['default']).lower()}")
            else:
                ps.append(f"{pn}:{s['type']}")
        lines.append(f"- {name} ({op['kind']}): {op['doc']}\n    params: {', '.join(ps)}")
    return "\n".join(lines)
