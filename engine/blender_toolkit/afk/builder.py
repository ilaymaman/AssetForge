"""Build a validated model plan into a single Blender mesh object."""
from __future__ import annotations

import math

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

from . import materials as mats
from .components import OP_FUNCS
from .registry import validate_plan

PRESETS = {
    "wood": dict(roughness=0.78, metallic=0.0),
    "painted_wood": dict(roughness=0.6, metallic=0.0),
    "metal": dict(roughness=0.38, metallic=0.9),
    "gold": dict(roughness=0.28, metallic=1.0),
    "iron": dict(roughness=0.5, metallic=0.85),
    "plastic": dict(roughness=0.42, metallic=0.0),
    "stone": dict(roughness=0.9, metallic=0.0),
    "glass": dict(roughness=0.05, metallic=0.0, opacity=0.35, transmission=1.0),
    "liquid": dict(roughness=0.15, metallic=0.0, emission_strength=0.6),
    "gem": dict(roughness=0.08, metallic=0.1, emission_strength=0.35),
    "leather": dict(roughness=0.7, metallic=0.0),
    "fabric": dict(roughness=0.95, metallic=0.0),
    "emissive": dict(roughness=0.4, metallic=0.0, emission_strength=2.5),
    "rubber": dict(roughness=0.85, metallic=0.0),
}


def make_material(m: dict):
    base = dict(PRESETS.get(m["preset"], {}))
    base.update({k: m[k] for k in ("roughness", "metallic", "emission_strength", "opacity") if k in m})
    emission = m["color"] if base.get("emission_strength", 0) > 0 else None
    return mats.make(
        f"AF_{m['id']}", m["color"], roughness=base.get("roughness", 0.6), metallic=base.get("metallic", 0.0),
        emission=emission, emission_strength=base.get("emission_strength", 0.0),
        alpha=base.get("opacity", 1.0), transmission=base.get("transmission", 0.0),
    )


def _matrix(loc, rot_deg, scale):
    return Matrix.Translation(Vector(loc)) @ Euler([math.radians(r) for r in rot_deg], "XYZ").to_matrix().to_4x4() @ Matrix.Diagonal((*scale, 1))


def instance_matrices(part: dict) -> list[Matrix]:
    base = _matrix(part["location"], part["rotation"], part["scale"])
    mats_ = [base]
    arr = part.get("array")
    if arr:
        out = []
        for k in range(arr["count"]):
            if arr["type"] == "linear":
                out.append(Matrix.Translation(Vector(arr["offset"]) * k) @ base)
            else:
                step = arr["arc"] / arr["count"] if arr["arc"] >= 360 else arr["arc"] / max(1, arr["count"] - 1)
                out.append(Matrix.Rotation(math.radians(step * k), 4, arr["axis"].upper()) @ base)
        mats_ = out
    for axis in part.get("mirror", []):
        flip = Matrix.Diagonal((-1 if axis == "x" else 1, -1 if axis == "y" else 1, -1 if axis == "z" else 1, 1))
        mats_ = mats_ + [flip @ m for m in mats_]
    return mats_


def load_locked(blend_path: str, plan: dict, log=print):
    """Geometry-locked reskin: append the source version's mesh object (vertices, topology, UVs untouched) and replace
    only its materials with freshly built ones from `plan` (slot order = plan material order, as in build())."""
    plan = validate_plan(plan)
    with bpy.data.libraries.load(blend_path, link=False) as (src, dst):
        dst.objects = [n for n in src.objects if not n.startswith("AF_")]
    objs = [o for o in dst.objects if o is not None and o.type == "MESH"]
    if len(objs) != 1:
        raise RuntimeError(f"Expected exactly one mesh in {blend_path}, found {len(objs)}")
    obj = objs[0]
    bpy.context.scene.collection.objects.link(obj)
    me = obj.data
    if len(me.materials) != len(plan["materials"]):
        raise RuntimeError(f"Material slot count changed ({len(me.materials)} vs {len(plan['materials'])}); not a pure reskin")
    for i, m in enumerate(plan["materials"]):
        me.materials[i] = make_material(m)
    log(f"Loaded locked geometry from source ({len(me.vertices):,} verts); replaced {len(plan['materials'])} materials")
    return obj


def _auto_grain(bm, M):
    """Resolve 'auto' grain per instance from its world-space shape; turn tagged directions with the part's rotation."""
    layer = bm.faces.layers.int.get("grain")
    if layer is None:
        return
    xs = [v.co.x for v in bm.verts]; ys = [v.co.y for v in bm.verts]; zs = [v.co.z for v in bm.verts]
    if not xs:
        return
    ex, ey, ez = max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)
    auto = 2 if ez > 1.25 * max(ex, ey) else 1
    up = M.to_3x3() @ Vector((0, 0, 1))
    tipped = abs(up.normalized().z) < 0.5  # part rotated onto its side: swap tagged grain
    for f in bm.faces:
        g = f[layer]
        if g == 0:
            f[layer] = auto
        elif tipped:
            f[layer] = 1 if g == 2 else 2


def build(plan: dict, name: str, log=print):
    plan = validate_plan(plan)  # defense in depth: never trust the caller
    material_objs = {m["id"]: make_material(m) for m in plan["materials"]}
    order = list(material_objs)

    me = bpy.data.meshes.new(name)
    for mid in order:
        me.materials.append(material_objs[mid])
    out = bmesh.new()
    accent_count = 0

    for part in plan["parts"]:
        fn = OP_FUNCS[part["op"]]
        src = fn(**part["params"])
        bmesh.ops.recalc_face_normals(src, faces=src.faces[:])
        layer = src.faces.layers.int.get("accent")
        main_idx = order.index(part["material"])
        acc = part.get("accent_material")
        acc_idx = order.index(acc) if acc in material_objs else main_idx
        for f in src.faces:
            is_acc = layer is not None and f[layer] == 1
            f.material_index = acc_idx if is_acc else main_idx
            accent_count += int(is_acc)
        tmp = bpy.data.meshes.new("_tmp")
        for M in instance_matrices(part):
            cp = src.copy()
            bmesh.ops.transform(cp, matrix=M, verts=cp.verts[:])
            if M.determinant() < 0:
                bmesh.ops.reverse_faces(cp, faces=cp.faces[:])
            _auto_grain(cp, M)
            cp.to_mesh(tmp)
            cp.free()
            out.from_mesh(tmp)
        bpy.data.meshes.remove(tmp)
        src.free()

    # material indices survive from_mesh only when the temp mesh has slots; set them from a layer instead
    out.to_mesh(me)
    out.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    log(f"Built {len(plan['parts'])} parts / {sum(len(instance_matrices(p)) for p in plan['parts'])} instances, {len(order)} materials")
    return obj, plan
