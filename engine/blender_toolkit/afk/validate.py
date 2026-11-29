"""Deterministic technical validation. Every number here is measured from the mesh."""
from __future__ import annotations

import bmesh
import bpy
from mathutils import kdtree


def _check(cid, label, group, status, detail, value=None):
    return {"id": cid, "label": label, "group": group, "status": status, "detail": detail, "value": value}


def mesh_stats(obj) -> dict:
    me = obj.data
    tris = sum(len(p.vertices) - 2 for p in me.polygons)
    xs = [v.co.x for v in me.vertices]; ys = [v.co.y for v in me.vertices]; zs = [v.co.z for v in me.vertices]
    return {
        "triangles": tris,
        "vertices": len(me.vertices),
        "faces": len(me.polygons),
        "edges": len(me.edges),
        "materials": len([m for m in me.materials if m]),
        "uv_layers": len(me.uv_layers),
        "dimensions": [round(max(xs) - min(xs), 4), round(max(ys) - min(ys), 4), round(max(zs) - min(zs), 4)],
        "bbox_min": [round(min(xs), 4), round(min(ys), 4), round(min(zs), 4)],
        "bbox_max": [round(max(xs), 4), round(max(ys), 4), round(max(zs), 4)],
    }


def geometry_hashes(obj) -> dict:
    """Order-independent hashes of the mesh shape+topology and of the UV layout.

    Each face is described by its sorted corner positions (and, for UVs, sorted position+uv pairs); the sorted list of
    faces is hashed. Identical geometry therefore hashes identically regardless of internal vertex/face numbering.
    """
    import hashlib
    me = obj.data
    co = [("%.4f,%.4f,%.4f" % tuple(v.co)).replace("-0.0000", "0.0000") for v in me.vertices]
    faces = sorted("|".join(sorted(co[i] for i in p.vertices)) for p in me.polygons)
    g = hashlib.sha256("\n".join(faces).encode()).hexdigest()[:16]
    uvh = None
    if me.uv_layers.active:
        uv = me.uv_layers.active.data
        corners = []
        for p in me.polygons:
            corners.append("|".join(sorted(co[me.loops[li].vertex_index] + "@" + ("%.3f,%.3f" % tuple(uv[li].uv)) for li in p.loop_indices)))
        uvh = hashlib.sha256("\n".join(sorted(corners)).encode()).hexdigest()[:16]
    return {"geometry_hash": g, "uv_hash": uvh}


def validate(obj, spec: dict) -> dict:
    me = obj.data
    stats = mesh_stats(obj)
    stats.update(geometry_hashes(obj))
    checks = []

    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()

    # --- topology
    degenerate = sum(1 for f in bm.faces if f.calc_area() < 1e-10)
    checks.append(_check("degenerate_faces", "Degenerate faces", "topology",
                         "pass" if degenerate == 0 else "fail", f"{degenerate} zero-area faces", degenerate))

    non_manifold = sum(1 for e in bm.edges if len(e.link_faces) != 2)
    checks.append(_check("non_manifold_edges", "Non-manifold edges", "topology",
                         "pass" if non_manifold == 0 else "warn", f"{non_manifold} edges not shared by exactly two faces", non_manifold))

    loose = sum(1 for v in bm.verts if not v.link_faces)
    checks.append(_check("loose_vertices", "Loose vertices", "topology",
                         "pass" if loose == 0 else "warn", f"{loose} vertices without faces", loose))

    # connected pieces: coincident vertices are only a defect inside ONE piece (an unwelded seam);
    # separate parts that merely touch (a rail resting on a post) are legitimate and not counted.
    bm.verts.ensure_lookup_table()
    piece = [-1] * len(bm.verts)
    n_pieces = 0
    for start in range(len(bm.verts)):
        if piece[start] != -1:
            continue
        stack = [start]
        piece[start] = n_pieces
        while stack:
            v = bm.verts[stack.pop()]
            for e in v.link_edges:
                o = e.other_vert(v).index
                if piece[o] == -1:
                    piece[o] = n_pieces
                    stack.append(o)
        n_pieces += 1
    kd = kdtree.KDTree(len(bm.verts))
    for i, v in enumerate(bm.verts):
        kd.insert(v.co, i)
    kd.balance()
    dup = 0
    for i, v in enumerate(bm.verts):
        dup += sum(1 for (_, j, _) in kd.find_range(v.co, 1e-6) if j > i and piece[j] == piece[i])
    checks.append(_check("duplicate_vertices", "Duplicate vertices", "topology",
                         "pass" if dup == 0 else "warn", f"{dup} unwelded coincident vertex pairs within a piece ({n_pieces} pieces)", dup))

    # normals: compare against recalculated outward normals
    copy = bm.copy()
    before = [f.normal.copy() for f in copy.faces]
    bmesh.ops.recalc_face_normals(copy, faces=copy.faces[:])
    flipped = sum(1 for f, n in zip(copy.faces, before) if f.normal.dot(n) < 0)
    copy.free()
    checks.append(_check("normals", "Consistent normals", "topology",
                         "pass" if flipped == 0 else "fail", f"{flipped} faces point inward", flipped))

    # --- UVs
    uv_layer = bm.loops.layers.uv.active
    if uv_layer is None:
        checks.append(_check("uv_present", "UV map present", "uvs", "fail", "No UV map", 0))
    else:
        checks.append(_check("uv_present", "UV map present", "uvs", "pass", "UV map found", 1))
        out_of_range = 0
        zero_area = 0
        for f in bm.faces:
            uvs = [l[uv_layer].uv for l in f.loops]
            if any(u.x < -1e-4 or u.x > 1.0001 or u.y < -1e-4 or u.y > 1.0001 for u in uvs):
                out_of_range += 1
            area = 0.0
            for k in range(len(uvs)):
                a, b = uvs[k], uvs[(k + 1) % len(uvs)]
                area += a.x * b.y - b.x * a.y
            if abs(area) < 1e-12:
                zero_area += 1
        checks.append(_check("uv_bounds", "UVs inside 0–1", "uvs", "pass" if out_of_range == 0 else "warn",
                             f"{out_of_range} faces outside 0–1", out_of_range))
        checks.append(_check("uv_zero_area", "No collapsed UV faces", "uvs", "pass" if zero_area == 0 else "warn",
                             f"{zero_area} faces with zero UV area", zero_area))

    # --- materials
    slots = len(me.materials)
    empty_slots = sum(1 for m in me.materials if m is None)
    bad_index = sum(1 for f in bm.faces if f.material_index >= max(slots, 1))
    checks.append(_check("materials_assigned", "Materials assigned", "materials",
                         "pass" if slots > 0 and empty_slots == 0 and bad_index == 0 else "fail",
                         f"{slots} slots, {empty_slots} empty, {bad_index} faces with invalid index", slots))
    bm.free()

    # --- target readiness
    max_tris = int(spec["max_triangles"])
    rec = int(spec["recommended_triangles"])
    tris = stats["triangles"]
    checks.append(_check("triangle_limit", f"{spec['export_target']} triangle limit", "target",
                         "pass" if tris <= max_tris else "fail", f"{tris:,} / {max_tris:,} triangles", tris))
    checks.append(_check("style_budget", "Style triangle budget", "target",
                         "pass" if tris <= rec else "warn", f"{tris:,} / {rec:,} recommended for {spec['style']}", tris))
    mn, mx = stats["bbox_min"], stats["bbox_max"]
    pivot_ok = abs(mn[2]) < 1e-3 and abs((mn[0] + mx[0]) / 2) < 1e-3 and abs((mn[1] + mx[1]) / 2) < 1e-3
    checks.append(_check("pivot", "Pivot at bottom center", "target", "pass" if pivot_ok else "warn",
                         "Origin at bounding-box bottom center" if pivot_ok else f"bbox min {mn}", None))
    applied = tuple(obj.location) == (0, 0, 0) and tuple(obj.rotation_euler) == (0, 0, 0) and tuple(obj.scale) == (1, 1, 1)
    checks.append(_check("transforms", "Transforms applied", "target", "pass" if applied else "fail",
                         "Location/rotation zero, scale one" if applied else "Unapplied transforms", None))

    return {"stats": stats, "checks": checks}


def check_textures(obj, bake_info: dict | None, out_dir: str) -> dict:
    """Texture availability: every baked map exists, loads, has the expected size, and every material samples it."""
    import os
    if not bake_info:
        return _check("textures", "Texture maps", "materials", "pass", "Not requested (Fast mode): flat PBR materials", 0)
    res = bake_info["resolution"]
    problems = []
    for name, rel in bake_info["files"].items():
        path = os.path.join(out_dir, rel)
        if not os.path.isfile(path):
            problems.append(f"{name} missing")
            continue
        img = bpy.data.images.load(path, check_existing=True)
        if tuple(img.size) != (res, res):
            problems.append(f"{name} is {img.size[0]}x{img.size[1]}")
    for m in obj.data.materials:
        if m is None or not m.use_nodes:
            problems.append("material without nodes")
            continue
        imgs = {n.image.name for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image}
        if not any(i.startswith("AF_color") for i in imgs):
            problems.append(f"{m.name} does not use the color map")
    if problems:
        return _check("textures", "Texture maps", "materials", "fail", "; ".join(problems[:5]), len(problems))
    return _check("textures", "Texture maps", "materials", "pass", f"{len(bake_info['files'])} maps at {res}px, used by all {len(obj.data.materials)} materials", len(bake_info["files"]))


def summarize(checks: list[dict]) -> dict:
    groups = {}
    for c in checks:
        g = groups.setdefault(c["group"], {"pass": 0, "warn": 0, "fail": 0})
        g[c["status"]] += 1
    status = {g: ("fail" if v["fail"] else "warn" if v["warn"] else "pass") for g, v in groups.items()}
    total = len(checks)
    passed = sum(1 for c in checks if c["status"] == "pass")
    warned = sum(1 for c in checks if c["status"] == "warn")
    return {
        "groups": status,
        "passed": passed,
        "warnings": warned,
        "failed": total - passed - warned,
        "total": total,
        # Derived, not subjective: pass = 1, warning = 0.5, fail = 0.
        "technical_score": round(100 * (passed + 0.5 * warned) / total) if total else 0,
    }
