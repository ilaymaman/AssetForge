"""Runs INSIDE Blender: build every registered op (defaults + random in-range params) and check mesh health.

Usage: blender -b --factory-startup --python blender_ops_smoke.py -- <toolkit_dir> <out.json>
"""
import json
import random
import sys
import traceback

argv = sys.argv[sys.argv.index("--") + 1:]
sys.path.insert(0, argv[0])

import bmesh  # noqa: E402
import bpy  # noqa: E402

from afk import builder  # noqa: E402
from afk.registry import OPS  # noqa: E402


def rand_value(spec, rng):
    t = spec["type"]
    if t == "float":
        lo, hi = spec["min"], min(spec["max"], max(spec["default"] * 3, spec["min"] + 1e-3)) if spec["default"] > 0 else spec["max"]
        return rng.uniform(lo, hi) if hi > lo else lo
    if t == "int":
        hi = min(spec["max"], max(spec["default"] * 2, spec["min"]))
        return rng.randint(spec["min"], max(spec["min"], hi))
    if t == "bool":
        return rng.random() < 0.5
    if t == "enum":
        return rng.choice(spec["choices"])
    if t == "vec3":
        return [rng.uniform(0.05, 1.5) for _ in range(3)]
    return spec["default"]


def health(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    deg = sum(1 for f in bm.faces if f.calc_area() < 1e-12)
    before = [f.normal.copy() for f in bm.faces]
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    flipped = sum(1 for f, n in zip(bm.faces, before) if f.normal.dot(n) < 0)
    nm = sum(1 for e in bm.edges if len(e.link_faces) != 2)
    tris = sum(len(f.verts) - 2 for f in bm.faces)
    mats = sorted({f.material_index for f in bm.faces})
    bm.free()
    return {"tris": tris, "degenerate": deg, "flipped": flipped, "non_manifold": nm, "material_indices": mats}


results = []
rng = random.Random(7)
for name, op in OPS.items():
    variants = [{}] + [{k: rand_value(s, rng) for k, s in op["params"].items() if s["type"] in ("float", "int", "bool", "enum")} for _ in range(6)]
    for vi, params in enumerate(variants):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        plan = {"materials": [{"id": "a", "preset": "wood", "color": "#8b5a2b"}, {"id": "b", "preset": "iron", "color": "#222222"}],
                "parts": [{"op": name, "params": params, "material": "a", "accent_material": "b"},
                          {"op": name, "params": params, "material": "a", "location": [3, 0, 0], "mirror": ["x"]}]}
        try:
            obj, _ = builder.build(plan, f"t_{name}", log=lambda *_: None)
            h = health(obj)
            results.append({"op": name, "variant": vi, "ok": h["degenerate"] == 0 and h["flipped"] == 0 and h["tris"] > 0, **h})
        except Exception as exc:  # noqa: BLE001
            results.append({"op": name, "variant": vi, "ok": False, "error": f"{type(exc).__name__}: {exc}", "trace": traceback.format_exc()[-600:]})

with open(argv[1], "w") as f:
    json.dump(results, f, indent=1)
print("AF_SMOKE_DONE", sum(r["ok"] for r in results), "/", len(results))
