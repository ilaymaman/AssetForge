"""Category modeling strategies expressed as toolkit model plans (pure data, no Blender).

Each function receives the planned spec (style params, palette, scale) and returns
{"materials": [...], "parts": [...]} using ops from blender_toolkit/afk/registry.py.
Coordinates: meters, Z up, front = -Y, ground at z = 0.
"""
from __future__ import annotations

import colorsys
import math


def shade(hex_color: str, k: float) -> str:
    r, g, b = (int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    r, g, b = colorsys.hls_to_rgb(h, max(0, min(1, l * k)), s)
    return "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))


def _metal_preset(color: str) -> str:
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return "gold" if r > 150 and g > 110 and b < 110 else "iron"


def P(op, material, params=None, loc=(0, 0, 0), rot=(0, 0, 0), name=None, mirror=None, array=None, accent=None, scale=None):
    part = {"op": op, "material": material, "params": params or {}, "location": [round(v, 5) for v in loc], "rotation": list(rot)}
    if name:
        part["name"] = name
    if mirror:
        part["mirror"] = mirror
    if array:
        part["array"] = array
    if accent:
        part["accent_material"] = accent
    if scale:
        part["scale"] = list(scale)
    return part


def _mats(spec, wood_preset="wood"):
    pal, style = spec["palette"], spec["style"]
    studded = style == "studded"
    metal_color = pal["secondary"]
    return [
        {"id": "wood", "preset": "plastic" if studded else wood_preset, "color": pal["primary"]},
        {"id": "inner", "preset": "plastic" if studded else "wood", "color": shade(pal["primary"], 0.45)},
        {"id": "metal", "preset": "plastic" if studded else _metal_preset(metal_color), "color": metal_color},
        {"id": "dark", "preset": "iron", "color": shade(pal.get("accent", "#2a1d14"), 0.6), "roughness": 0.8, "metallic": 0.2},
    ]


# ============================================================================ chest
def chest(spec):
    sp, s = spec["style_params"], spec["scale"]
    style = spec["style"]
    W = 1.4 * s * sp["chunk"]
    D = 0.9 * s * sp["chunk"]
    Hb = 0.6 * s * spec["height_scale"]
    t = 0.06 * s
    bev = sp["bevel_abs"] * s
    bs = sp["band_scale"]
    planks = max(2, round(3 * sp["plank_mult"]))
    riv = sp["rivets"]
    th = 0.016 * s * bs
    bw = 0.085 * s * bs
    mats = _mats(spec)
    if spec["gem"]:
        mats.append({"id": "gem", "preset": "gem", "color": spec["palette"].get("gem", "#d0213d")})
    parts = [
        P("box", "inner", {"size": [W - 2 * t * 0.7, D - 2 * t * 0.7, Hb * 0.98]}, (0, 0, Hb / 2), name="core"),
        P("box", "wood", {"size": [W, D, 0.05 * s], "bevel": bev * 0.5}, (0, 0, 0.025 * s), name="bottom"),
        P("plank_panel", "wood", {"width": W, "height": Hb, "thickness": t, "planks": planks, "gap": 0.012 * s if style != "lowpoly" else 0.008 * s,
                                  "bevel": bev, "bevel_segments": sp["bevel_segments"], "jitter": sp["jitter"], "seed": 3},
          (0, -D / 2 + t / 2, Hb / 2), name="front_back", mirror=["y"]),
        P("plank_panel", "wood", {"width": D - 2 * t, "height": Hb, "thickness": t, "planks": planks, "gap": 0.012 * s,
                                  "bevel": bev, "bevel_segments": sp["bevel_segments"], "jitter": sp["jitter"], "seed": 8},
          (W / 2 - t / 2, 0, Hb / 2), (0, 0, 90), name="sides", mirror=["x"]),
    ]
    # lid
    if style == "studded":
        lid_h = 0.24 * s
        parts += [
            P("box", "wood", {"size": [W, D, lid_h], "bevel": bev}, (0, 0, Hb + lid_h / 2 + 0.005 * s), name="lid"),
            P("stud_grid", "wood", {"width": W * 0.92, "depth": D * 0.9, "spacing": 0.2 * s, "radius": 0.055 * s, "height": 0.045 * s}, (0, 0, Hb + lid_h + 0.005 * s), name="studs"),
        ]
        lid_top = Hb + lid_h
    else:
        hr = sp["lid_ratio"]
        lid_planks = max(3, round(5 * sp["plank_mult"]))
        parts += [
            P("prism", "inner", {"profile": [[(D / 2 - t * 0.9) * math.cos(math.pi * k / 12), (D / 2 - t * 0.9) * math.sin(math.pi * k / 12) * hr] for k in range(13)], "length": W - 2 * t},
              (0, 0, Hb + 0.005 * s), name="lid_core"),
            P("curved_plank_lid", "wood", {"length": W, "radius": D / 2, "thickness": t, "planks": lid_planks, "gap": 0.01 * s, "height_ratio": hr,
                                           "arc_segments": sp["arc_segments"], "bevel": bev * 0.8, "end_caps": True}, (0, 0, Hb + 0.005 * s), name="lid"),
            P("curved_band", "metal", {"radius": D / 2 + 0.002 * s, "arc": 180, "width": bw, "thickness": th, "segments": 8 * sp["arc_segments"] * 2, "axis": "x",
                                       "height_ratio": hr, "rivets": 5 if riv else 0, "rivet_radius": 0.013 * s * bs}, (W * 0.3, 0, Hb + 0.005 * s), name="lid_bands", mirror=["x"]),
        ]
        lid_top = Hb + D / 2 * hr
    # bands, rims, brackets
    parts += [
        P("metal_band", "metal", {"length": Hb - 0.02 * s, "width": bw, "thickness": th, "rivets": 3 if riv else 0, "rivet_radius": 0.013 * s * bs, "bevel": th * 0.3},
          (W * 0.3, -D / 2 - th / 2, Hb / 2), (0, 90, 0), name="body_bands", mirror=["x", "y"]),
        P("metal_band", "metal", {"length": W + 2 * th, "width": bw * 0.8, "thickness": th, "rivets": 0, "bevel": th * 0.3},
          (0, -D / 2 - th / 2, Hb - bw * 0.4), name="rim_fb", mirror=["y"]),
        P("metal_band", "metal", {"length": D, "width": bw * 0.8, "thickness": th, "rivets": 0, "bevel": th * 0.3},
          (W / 2 + th / 2, 0, Hb - bw * 0.4), (0, 0, 90), name="rim_sides", mirror=["x"]),
    ]
    if style != "lowpoly":
        parts += [
            P("corner_bracket", "metal", {"arm": 0.13 * s * bs, "height": 0.17 * s, "thickness": th, "rivets": riv}, (-W / 2, -D / 2, 0.0), name="brackets_low", mirror=["x", "y"]),
        ]
    lock_w, lock_h = 0.2 * s * bs, 0.24 * s * bs
    parts += [
        P("lock_plate", "metal", {"width": lock_w, "height": lock_h, "thickness": 0.025 * s, "shape": "rect" if style in ("lowpoly", "studded") else "shield",
                                  "keyhole": True, "hasp": style != "lowpoly", "bevel": bev * 0.4},
          (0, -D / 2 - th - 0.0125 * s, Hb - lock_h * 0.45), name="lock", accent="dark"),
        P("hinge", "metal", {"width": 0.12 * s, "leaf_length": 0.16 * s, "thickness": th * 0.8, "knuckle_radius": 0.018 * s, "rivets": 2 if riv else 0},
          (W * 0.17, D / 2 + 0.018 * s, Hb), (0, 0, 180), name="hinges", mirror=["x"]),
    ]
    if spec["gem"]:
        g = 0.055 * s * bs
        parts.append(P("gem", "gem", {"radius": g, "height": g * 1.2, "facets": 8 if style != "lowpoly" else 6}, (0, -D / 2 - th - 0.03 * s - g * 0.4, Hb + 0.05 * s * bs + g), (90, 0, 0), name="gem"))
    return {"materials": mats, "parts": parts}, lid_top


# ============================================================================ crate
def crate(spec):
    sp, s = spec["style_params"], spec["scale"]
    S = 1.1 * s * sp["chunk"]
    H = S * spec["height_scale"]
    f = 0.11 * S
    t = 0.045 * S
    bev = sp["bevel_abs"] * s
    planks = max(2, round(4 * sp["plank_mult"]))
    mats = _mats(spec)
    mats[2] = {"id": "metal", "preset": "plastic" if spec["style"] == "studded" else "iron", "color": shade(spec["palette"]["accent"], 1.0)}
    mats.append({"id": "frame", "preset": "plastic" if spec["style"] == "studded" else "wood", "color": shade(spec["palette"]["primary"], 0.72)})
    pp = {"thickness": t, "planks": planks, "gap": 0.01 * S, "bevel": bev, "bevel_segments": sp["bevel_segments"], "jitter": sp["jitter"]}
    parts = [
        P("box", "inner", {"size": [S - 2 * t, S - 2 * t, H - 2 * t]}, (0, 0, H / 2), name="core"),
        P("plank_panel", "wood", {**pp, "width": S - 2 * f, "height": H - 2 * f, "seed": 1}, (0, -S / 2 + t / 2 + 0.002 * S, H / 2), name="faces_fb", mirror=["y"]),
        P("plank_panel", "wood", {**pp, "width": S - 2 * f, "height": H - 2 * f, "seed": 2}, (S / 2 - t / 2 - 0.002 * S, 0, H / 2), (0, 0, 90), name="faces_lr", mirror=["x"]),
        P("plank_panel", "wood", {**pp, "width": S - 2 * f, "height": S - 2 * f, "seed": 4, "direction": "vertical"}, (0, 0, H - t / 2 - 0.002 * S), (90, 0, 0), name="top"),
        # frame: 4 vertical posts, 8 horizontal rails
        P("box", "frame", {"size": [f, f, H], "bevel": bev * 1.5, "bevel_segments": sp["bevel_segments"]}, (S / 2 - f / 2, S / 2 - f / 2, H / 2), name="posts", mirror=["x", "y"]),
        P("box", "frame", {"size": [S - 2 * f, f, f], "bevel": bev * 1.5, "bevel_segments": sp["bevel_segments"]}, (0, -S / 2 + f / 2, f / 2), name="rails_x",
          mirror=["y"], array={"type": "linear", "count": 2, "offset": [0, 0, H - f]}),
        P("box", "frame", {"size": [f, S - 2 * f, f], "bevel": bev * 1.5, "bevel_segments": sp["bevel_segments"]}, (S / 2 - f / 2, 0, f / 2), name="rails_y",
          mirror=["x"], array={"type": "linear", "count": 2, "offset": [0, 0, H - f]}),
    ]
    if spec["style"] != "lowpoly":
        diag = math.hypot(S - 2 * f, H - 2 * f)
        ang = math.degrees(math.atan2(H - 2 * f, S - 2 * f))
        parts += [
            P("box", "frame", {"size": [diag, t * 1.2, f * 0.75], "bevel": bev, "bevel_segments": sp["bevel_segments"]}, (0, -S / 2 - t * 0.1, H / 2), (0, -ang, 0), name="brace_fb", mirror=["y"]),
            P("box", "frame", {"size": [t * 1.2, diag, f * 0.75], "bevel": bev, "bevel_segments": sp["bevel_segments"]}, (S / 2 + t * 0.1, 0, H / 2), (ang, 0, 0), name="brace_lr", mirror=["x"]),
        ]
    if sp["rivets"]:
        parts.append(P("rivet", "metal", {"radius": 0.018 * S, "height": 0.008 * S, "style": "flat" if spec["style"] == "realistic" else "dome"},
                       (S / 2 - f / 2, -S / 2, f / 2), (90, 0, 0), name="nails", mirror=["x", "y"], array={"type": "linear", "count": 2, "offset": [0, 0, H - f]}))
    if spec["style"] == "studded":
        parts.append(P("stud_grid", "wood", {"width": S * 0.9, "depth": S * 0.9, "spacing": 0.22 * S, "radius": 0.06 * S, "height": 0.045 * S}, (0, 0, H)))
    return {"materials": mats, "parts": parts}, H


# ============================================================================ barrel
def barrel(spec):
    sp, s = spec["style_params"], spec["scale"]
    R = 0.45 * s * sp["chunk"]
    H = 1.2 * s * spec["height_scale"]
    bulge = 0.13 if spec["style"] != "simulator" else 0.18
    staves = max(8, round(16 * sp["plank_mult"]))
    mats = _mats(spec)

    def r_at(z):
        return R * (1 - bulge + bulge * math.sin(math.pi * z / H))

    parts = [P("staves", "wood", {"radius": R, "height": H, "bulge": bulge, "staves": staves, "gap": 0.006 * s if spec["style"] != "lowpoly" else 0.0,
                                  "thickness": 0.045 * s, "rings": 3 if spec["style"] == "lowpoly" else 10, "top_bottom": True}, name="staves")]
    hoops = (0.1, 0.32, 0.68, 0.9) if spec["style"] != "lowpoly" else (0.15, 0.85)
    for i, fz in enumerate(hoops):
        z = H * fz
        parts.append(P("curved_band", "metal", {"radius": r_at(z) - 0.002 * s, "arc": 360, "width": 0.06 * s * sp["band_scale"], "thickness": 0.014 * s * sp["band_scale"],
                                                "segments": sp["circle"] * 2, "axis": "z", "rivets": 8 if sp["rivets"] else 0, "rivet_radius": 0.011 * s}, (0, 0, z), name=f"hoop{i}"))
    if spec["style"] != "lowpoly":
        parts.append(P("cylinder", "dark", {"radius": 0.045 * s, "depth": 0.03 * s, "segments": 12, "bevel": 0.005 * s}, (0, -r_at(H * 0.5) - 0.005 * s, H * 0.5), (90, 0, 0), name="bung"))
    if spec["style"] == "studded":
        parts.append(P("stud_grid", "wood", {"width": R * 0.9, "depth": R * 0.9, "spacing": 0.2 * s, "radius": 0.05 * s, "height": 0.04 * s}, (0, 0, H * 0.95 + 0.018 * s)))
    return {"materials": mats, "parts": parts}, H


# ============================================================================ sword
def sword(spec):
    sp, s, pal = spec["style_params"], spec["scale"], spec["palette"]
    sim = spec["style"] == "simulator"
    k = sp["chunk"]
    blade_w = 0.16 * s * (1.4 if sim else 1.0)
    studded = spec["style"] == "studded"
    mats = [
        {"id": "blade", "preset": "plastic" if studded else "metal", "color": pal["primary"], "roughness": 0.3},
        {"id": "guard", "preset": "plastic" if studded else _metal_preset(pal["secondary"]), "color": pal["secondary"]},
        {"id": "grip", "preset": "leather", "color": pal["accent"]},
        {"id": "gem", "preset": "gem", "color": pal.get("gem", "#2350c8")},
    ]
    pr = 0.055 * s * k
    grip_len = 0.36 * s
    z_grip = pr * 1.7
    gw, gh, gt = 0.5 * s * (1.25 if sim else 1.0), 0.07 * s * k, 0.09 * s * k
    gz = z_grip + grip_len
    curve = 0.04 * s if spec["style"] in ("stylized", "simulator") else 0.015 * s
    n = 7
    sections = []
    for i in range(n):
        x = -gw / 2 + gw * i / (n - 1)
        u = 2 * x / gw
        taper = 1 - 0.35 * abs(u)
        zc = gz + gh / 2 + curve * u * u
        sections.append([[x, -gt / 2 * taper, zc - gh / 2 * taper], [x, gt / 2 * taper, zc - gh / 2 * taper], [x, gt / 2 * taper, zc + gh / 2 * taper], [x, -gt / 2 * taper, zc + gh / 2 * taper]])
    parts = [
        P("gem" if spec["gem"] else "sphere", "gem" if spec["gem"] else "guard",
          {"radius": pr, "height": pr * 1.6, "facets": 8} if spec["gem"] else {"radius": pr, "segments": sp["circle"], "rings": max(6, sp["circle"] // 2)},
          (0, 0, pr * 0.85), name="pommel"),
        P("cylinder", "guard", {"radius": pr * 0.65, "depth": pr * 0.5, "segments": max(8, sp["circle"] // 2), "bevel": pr * 0.1}, (0, 0, pr * 1.6), name="pommel_neck"),
        P("wrap" if spec["style"] not in ("lowpoly", "studded") else "cylinder", "grip",
          {"radius": 0.036 * s * k, "length": grip_len, "band_radius": 0.009 * s, "turns": 7, "segments": 6} if spec["style"] not in ("lowpoly", "studded")
          else {"radius": 0.04 * s * k, "depth": grip_len, "segments": sp["circle"] // 2},
          (0, 0, z_grip) if spec["style"] not in ("lowpoly", "studded") else (0, 0, z_grip + grip_len / 2), name="grip"),
        P("loft", "guard", {"sections": sections}, name="guard"),
        P("sphere", "guard", {"radius": gh * 0.62, "segments": max(8, sp["circle"] // 2), "rings": 6}, (gw / 2, 0, gz + gh / 2 + curve), name="guard_knobs", mirror=["x"]),
        P("blade", "blade", {"length": 1.05 * s * spec["height_scale"], "width": blade_w, "thickness": 0.032 * s * k, "tip": "point", "tip_length": 0.2,
                             "fuller": spec["style"] not in ("lowpoly", "studded"), "taper": 0.12, "segments": 2 if spec["style"] == "lowpoly" else 8}, (0, 0, gz + gh), name="blade"),
    ]
    if spec["gem"]:
        parts.append(P("gem", "gem", {"radius": gh * 0.5, "height": gh * 0.55, "facets": 8}, (0, -gt / 2 - gh * 0.1, gz + gh / 2), (90, 0, 0), name="guard_gem", mirror=["y"]))
    return {"materials": mats, "parts": parts}, None


# ============================================================================ potion
def potion(spec):
    sp, s, pal = spec["style_params"], spec["scale"], spec["palette"]
    text = spec["prompt"].lower()
    shape = "flask" if "flask" in text else "tall" if ("vial" in text or "tall" in text) else "square" if "square" in text else "round"
    R = 0.36 * s * sp["chunk"]
    Hb = (0.62 if shape == "round" else 0.75) * s * spec["height_scale"]
    neck_r, neck_h = 0.1 * s, 0.24 * s
    segs = sp["circle"]
    mats = [
        {"id": "glass", "preset": "glass" if spec["style"] != "studded" else "plastic", "color": pal["primary"], **({"opacity": 0.3} if spec["style"] == "studded" else {})},
        {"id": "liquid", "preset": "liquid", "color": pal["secondary"], "emission_strength": 1.2 if spec["style"] in ("stylized", "simulator") else 0.4},
        {"id": "cork", "preset": "wood", "color": pal["accent"]},
        {"id": "rope", "preset": "fabric", "color": shade(pal["accent"], 1.25)},
    ]
    parts = [
        P("bottle", "glass", {"shape": shape, "body_radius": R, "body_height": Hb, "neck_radius": neck_r, "neck_height": neck_h, "lip": 0.025 * s, "segments": segs}, name="bottle"),
        P("liquid", "liquid", {"shape": shape, "body_radius": R, "body_height": Hb, "fill": 0.62, "inset": 0.022 * s, "segments": segs}, name="liquid"),
        P("cylinder", "cork", {"radius": neck_r * 0.95, "radius_top": neck_r * 1.15, "depth": 0.15 * s, "segments": max(6, segs // 2), "bevel": 0.01 * s, "bevel_segments": 2},
          (0, 0, Hb + neck_h + 0.035 * s), name="cork"),
    ]
    if spec["style"] not in ("lowpoly", "studded"):
        rr = neck_r + 0.012 * s
        parts.append(P("rope", "rope", {"points": [[rr * math.cos(math.tau * i / 10), rr * math.sin(math.tau * i / 10), 0] for i in range(10)], "radius": 0.012 * s,
                                        "strands": 3, "twists_per_meter": 60, "segments": 5, "closed": True}, (0, 0, Hb + neck_h * 0.45), name="neck_rope"))
    return {"materials": mats, "parts": parts}, None


BUILDERS = {"chest": chest, "crate": crate, "barrel": barrel, "sword": sword, "potion": potion}


def build_plan(spec: dict) -> dict:
    plan, _ = BUILDERS[spec["category"]](spec)
    remap = spec["style_params"].get("material_remap") or {}
    for m in plan["materials"]:
        if m["preset"] in remap:
            m["preset"] = remap[m["preset"]]
    return plan
