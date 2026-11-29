"""Geometry utilities built on bmesh (no viewport/context-dependent operators)."""
from __future__ import annotations

import math
from typing import Sequence

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

Vec3 = Sequence[float]


def _link(name: str, bm: bmesh.types.BMesh, mat=None) -> bpy.types.Object:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    if mat is not None:
        me.materials.append(mat)
    return obj


def _transform(bm, loc: Vec3 = (0, 0, 0), rot: Vec3 = (0, 0, 0)):
    m = Matrix.Translation(Vector(loc)) @ Euler(rot, "XYZ").to_matrix().to_4x4()
    bmesh.ops.transform(bm, matrix=m, verts=bm.verts[:])


def box(name, size: Vec3, loc: Vec3 = (0, 0, 0), mat=None, bevel=0.0, segments=1, rot: Vec3 = (0, 0, 0)):
    """Axis-aligned box centered at `loc`. `bevel` is an absolute width, clamped to the smallest side."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts[:])
    _transform(bm, loc, rot)
    obj = _link(name, bm, mat)
    if bevel > 0:
        add_bevel(obj, min(bevel, 0.45 * min(size)), segments)
    return obj


def cylinder(name, radius, depth, segments=24, loc: Vec3 = (0, 0, 0), rot: Vec3 = (0, 0, 0), mat=None, radius_top=None, bevel=0.0, bevel_segments=1):
    """Capped cylinder/cone along local Z, centered at `loc`."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=max(3, int(segments)),
                          radius1=radius, radius2=radius if radius_top is None else radius_top, depth=depth)
    _transform(bm, loc, rot)
    obj = _link(name, bm, mat)
    if bevel > 0:
        add_bevel(obj, min(bevel, 0.45 * min(radius, depth)), bevel_segments)
    return obj


def lathe(name, profile: Sequence[tuple[float, float]], segments=24, loc: Vec3 = (0, 0, 0), mat=None, closed=False):
    """Revolve a (radius, z) profile around Z. Points with radius 0 become poles.

    closed=True connects the last profile point back to the first (ring/torus-like bands).
    Open profiles with non-zero end radii are capped with n-gons.
    """
    segments = max(3, int(segments))
    bm = bmesh.new()
    rings = []
    for r, z in profile:
        if r <= 1e-6:
            rings.append([bm.verts.new((0, 0, z))])
        else:
            rings.append([bm.verts.new((r * math.cos(2 * math.pi * i / segments), r * math.sin(2 * math.pi * i / segments), z)) for i in range(segments)])
    pairs = list(zip(rings, rings[1:])) + ([(rings[-1], rings[0])] if closed else [])
    for a, b in pairs:
        if len(a) == 1 and len(b) == 1:
            continue
        for i in range(segments):
            j = (i + 1) % segments
            if len(a) == 1:
                bm.faces.new((a[0], b[i], b[j]))
            elif len(b) == 1:
                bm.faces.new((a[i], a[j], b[0]))
            else:
                bm.faces.new((a[i], a[j], b[j], b[i]))
    if not closed:
        if len(rings[0]) > 1:
            bm.faces.new(list(reversed(rings[0])))
        if len(rings[-1]) > 1:
            bm.faces.new(rings[-1])
    _transform(bm, loc)
    return _link(name, bm, mat)


def prism(name, profile: Sequence[tuple[float, float]], length: float, loc: Vec3 = (0, 0, 0), mat=None):
    """Extrude a closed 2D (y, z) polygon along X, centered at `loc`."""
    bm = bmesh.new()
    a = [bm.verts.new((-length / 2, y, z)) for y, z in profile]
    b = [bm.verts.new((length / 2, y, z)) for y, z in profile]
    n = len(profile)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((a[i], a[j], b[j], b[i]))
    bm.faces.new(list(reversed(a)))
    bm.faces.new(b)
    _transform(bm, loc)
    return _link(name, bm, mat)


def loft(name, sections: Sequence[Sequence[Vec3]], mat=None, loc: Vec3 = (0, 0, 0)):
    """Connect cross-sections with equal point counts. A 1-point section is a pole (e.g. a blade tip)."""
    bm = bmesh.new()
    rings = [[bm.verts.new(p) for p in sec] for sec in sections]
    n = max(len(r) for r in rings)
    for a, b in zip(rings, rings[1:]):
        for i in range(n):
            j = (i + 1) % n
            if len(a) == 1:
                bm.faces.new((a[0], b[i], b[j]))
            elif len(b) == 1:
                bm.faces.new((a[i], a[j], b[0]))
            else:
                bm.faces.new((a[i], a[j], b[j], b[i]))
    if len(rings[0]) > 1:
        bm.faces.new(list(reversed(rings[0])))
    if len(rings[-1]) > 1:
        bm.faces.new(rings[-1])
    _transform(bm, loc)
    return _link(name, bm, mat)


def gem(name, radius, height, facets=8, loc: Vec3 = (0, 0, 0), rot: Vec3 = (0, 0, 0), mat=None):
    """Faceted brilliant-style gem along local Z."""
    obj = lathe(name, [(0, 0), (radius, height * 0.55), (radius * 0.62, height), (0, height)], segments=facets, mat=mat)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    _transform(bm, (0, 0, -height * 0.5))
    _transform(bm, loc, rot)
    bm.to_mesh(obj.data)
    bm.free()
    return obj


def radial_array(make, count: int, radius: float, z: float = 0.0):
    """Call make(index, location, angle) `count` times around Z."""
    return [make(i, (radius * math.cos(2 * math.pi * i / count), radius * math.sin(2 * math.pi * i / count), z), 2 * math.pi * i / count) for i in range(count)]


def studs(prefix, x_range, y_range, z, spacing, radius, height, segments=12, mat=None):
    """Grid of classic studs on a flat top surface."""
    objs = []
    nx = max(1, int((x_range[1] - x_range[0]) / spacing))
    ny = max(1, int((y_range[1] - y_range[0]) / spacing))
    for ix in range(nx):
        for iy in range(ny):
            x = x_range[0] + (ix + 0.5) * (x_range[1] - x_range[0]) / nx
            y = y_range[0] + (iy + 0.5) * (y_range[1] - y_range[0]) / ny
            objs.append(cylinder(f"{prefix}_{ix}_{iy}", radius, height, segments, (x, y, z + height / 2), mat=mat))
    return objs


def add_bevel(obj, width: float, segments: int = 1, angle_deg: float = 40.0):
    if width <= 0:
        return obj
    mod = obj.modifiers.new("AF_Bevel", "BEVEL")
    mod.width = width
    mod.segments = max(1, int(segments))
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(angle_deg)
    mod.miter_outer = "MITER_ARC" if segments > 1 else "MITER_SHARP"
    apply_modifiers(obj)
    return obj


def apply_modifiers(obj):
    """Bake the modifier stack into the mesh without operators."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    new = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=True, depsgraph=dg)
    old = obj.data
    mats = list(old.materials)
    obj.modifiers.clear()
    obj.data = new
    if not new.materials and mats:
        for m in mats:
            new.materials.append(m)
    bpy.data.meshes.remove(old)


def join(objs, name: str):
    """Join meshes into one object, keeping per-part materials."""
    objs = [o for o in objs if o is not None]
    target = objs[0]
    with bpy.context.temp_override(active_object=target, selected_editable_objects=objs, selected_objects=objs):
        bpy.ops.object.join()
    target.name = name
    target.data.name = name
    return target


def shade(obj, flat: bool, sharp_angle_deg: float = 40.0):
    """Flat shading, or smooth shading with sharp edges marked by angle (exported as split normals)."""
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    limit = math.radians(sharp_angle_deg)
    for f in bm.faces:
        f.smooth = not flat
    for e in bm.edges:
        if flat:
            e.smooth = True
        elif len(e.link_faces) == 2:
            e.smooth = e.calc_face_angle(0.0) < limit
        else:
            e.smooth = False
    bm.to_mesh(me)
    bm.free()


def origin_to_bottom_center(obj):
    """Move mesh so its bounding-box bottom-center sits at the object origin, and the object at world origin."""
    me = obj.data
    xs = [v.co.x for v in me.vertices]
    ys = [v.co.y for v in me.vertices]
    zs = [v.co.z for v in me.vertices]
    offset = Vector(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, min(zs)))
    me.transform(Matrix.Translation(-offset))
    obj.location = (0, 0, 0)
    obj.rotation_euler = (0, 0, 0)
    obj.scale = (1, 1, 1)
    me.update()


def fit_to_size(obj, size) -> float:
    """Uniformly scale the mesh (applied, pivot stays bottom-center) so its bounding box fits inside `size` (x, y, z)."""
    me = obj.data
    dims = [max(v.co[i] for v in me.vertices) - min(v.co[i] for v in me.vertices) for i in range(3)]
    factor = min(s / d for s, d in zip(size, dims) if d > 1e-9)
    me.transform(Matrix.Diagonal((factor, factor, factor, 1)))
    me.update()
    origin_to_bottom_center(obj)
    return factor


def voxelize(obj, resolution: int = 24):
    """Replace the mesh with axis-aligned voxel cubes (voxel art style).

    Each grid cell center is classified inside/outside by the nearest surface normal; only faces between filled and
    empty cells are emitted (no hidden interior faces), and each voxel takes the material of the nearest surface.
    """
    from mathutils.bvhtree import BVHTree
    me = obj.data
    bm_src = bmesh.new()
    bm_src.from_mesh(me)
    bm_src.faces.ensure_lookup_table()
    tree = BVHTree.FromBMesh(bm_src)
    xs = [v.co.x for v in me.vertices]; ys = [v.co.y for v in me.vertices]; zs = [v.co.z for v in me.vertices]
    lo = Vector((min(xs), min(ys), min(zs)))
    size = max(max(xs) - lo.x, max(ys) - lo.y, max(zs) - lo.z)
    step = size / max(4, int(resolution))
    nx, ny, nz = (max(1, int((mx - mn) / step) + 1) for mn, mx in ((lo.x, max(xs)), (lo.y, max(ys)), (lo.z, max(zs))))
    filled: dict[tuple[int, int, int], int] = {}
    for i in range(nx):
        for j in range(ny):
            for k in range(nz):
                p = lo + Vector(((i + 0.5) * step, (j + 0.5) * step, (k + 0.5) * step))
                loc, normal, index, dist = tree.find_nearest(p)
                if loc is None:
                    continue
                if dist < step * 0.5 or (p - loc).dot(normal) < 0:
                    filled[(i, j, k)] = bm_src.faces[index].material_index
    bm_src.free()
    bm = bmesh.new()
    verts: dict[tuple[int, int, int], bmesh.types.BMVert] = {}

    def V(a, b, c):
        key = (a, b, c)
        if key not in verts:
            verts[key] = bm.verts.new(lo + Vector((a * step, b * step, c * step)))
        return verts[key]

    sides = [((1, 0, 0), [(1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)]), ((-1, 0, 0), [(0, 0, 0), (0, 0, 1), (0, 1, 1), (0, 1, 0)]),
             ((0, 1, 0), [(0, 1, 0), (0, 1, 1), (1, 1, 1), (1, 1, 0)]), ((0, -1, 0), [(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)]),
             ((0, 0, 1), [(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]), ((0, 0, -1), [(0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0)])]
    for (i, j, k), mat in filled.items():
        for (dx, dy, dz), quad in sides:
            if (i + dx, j + dy, k + dz) in filled:
                continue
            f = bm.faces.new([V(i + a, j + b, k + c) for a, b, c in quad])
            f.material_index = mat
            f.smooth = False
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(me)
    bm.free()
    me.update()
    origin_to_bottom_center(obj)
    return len(filled)


def merge_by_distance(obj, dist: float = 1e-5) -> int:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    before = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=dist)
    removed = before - len(bm.verts)
    bm.to_mesh(obj.data)
    bm.free()
    return removed
