"""UV utilities."""
from __future__ import annotations

import math

import bmesh
import bpy


def smart_unwrap(obj, angle_deg: float = 66.0, margin: float = 0.02) -> str:
    """Smart UV Project + pack into 0..1. Falls back to box projection if the operator is unavailable."""
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    try:
        with bpy.context.temp_override(active_object=obj, object=obj, selected_objects=[obj], selected_editable_objects=[obj]):
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.select_all(action="SELECT")
            bpy.ops.uv.smart_project(angle_limit=math.radians(angle_deg), island_margin=margin, scale_to_bounds=False)
            bpy.ops.uv.select_all(action="SELECT")
            bpy.ops.uv.pack_islands(rotate=True, margin=margin)
            bpy.ops.object.mode_set(mode="OBJECT")
        return "smart_project"
    except Exception as exc:  # noqa: BLE001 — fall back to deterministic projection
        print(f"AF_LOG smart_project unavailable ({exc}); using box projection", flush=True)
        try:
            bpy.ops.object.mode_set(mode="OBJECT")
        except Exception:  # noqa: BLE001
            pass
        box_project(obj)
        return "box_project"


def box_project(obj, scale: float = 1.0):
    """Per-face projection on the dominant normal axis, normalized into 0..1."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    uv = bm.loops.layers.uv.verify()
    coords = []
    for f in bm.faces:
        n = f.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        u_i, v_i = [(1, 2), (0, 2), (0, 1)][ax]
        for loop in f.loops:
            loop[uv].uv = (loop.vert.co[u_i] * scale, loop.vert.co[v_i] * scale)
            coords.append(loop[uv].uv.copy())
    if coords:
        mn_u = min(c.x for c in coords); mx_u = max(c.x for c in coords)
        mn_v = min(c.y for c in coords); mx_v = max(c.y for c in coords)
        span = max(mx_u - mn_u, mx_v - mn_v, 1e-6)
        for f in bm.faces:
            for loop in f.loops:
                c = loop[uv].uv
                loop[uv].uv = ((c.x - mn_u) / span, (c.y - mn_v) / span)
    bm.to_mesh(obj.data)
    bm.free()
