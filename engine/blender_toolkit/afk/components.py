"""Procedural component library. Every function returns a new bmesh in the part's local space.

Faces tagged in the int face layer "accent" (value 1) receive the part's accent material.
All geometry is closed where possible so validation and normals behave.
"""
from __future__ import annotations

import math
import random

import bmesh
from mathutils import Matrix, Vector

TAU = math.tau


# ============================================================================ low-level helpers
def new_bm():
    bm = bmesh.new()
    bm.faces.layers.int.new("accent")
    bm.faces.layers.int.new("grain")  # 0 = auto (from shape), 1 = horizontal, 2 = vertical wood grain
    return bm


def _grain(bm, value):
    layer = bm.faces.layers.int.get("grain")
    for f in bm.faces:
        f[layer] = value


def _accent(bm, faces, value=1):
    layer = bm.faces.layers.int.get("accent")
    for f in faces:
        f[layer] = value


def _rx(deg):
    return Matrix.Rotation(math.radians(deg), 4, "X")


def _ry(deg):
    return Matrix.Rotation(math.radians(deg), 4, "Y")


def _rz(deg):
    return Matrix.Rotation(math.radians(deg), 4, "Z")


def _t(x, y, z):
    return Matrix.Translation((x, y, z))


def _s(x, y, z):
    return Matrix.Diagonal((x, y, z, 1))


def bevel_verts(bm, verts, offset, segments=1, angle_deg=30.0):
    """Bevel the sharp edges among `verts` (clamped so it never self-intersects)."""
    if offset <= 0:
        return
    vs = set(verts)
    limit = math.radians(angle_deg)
    edges = []
    for v in vs:
        for e in v.link_edges:
            if e.verts[0] in vs and e.verts[1] in vs and len(e.link_faces) == 2 and e.calc_face_angle(0.0) > limit:
                edges.append(e)
    bm.edges.index_update()
    edges = sorted(set(edges), key=lambda e: e.index)  # deterministic order (sets iterate by memory address)
    if edges:
        bmesh.ops.bevel(bm, geom=edges, offset=offset, segments=max(1, int(segments)), profile=0.5,
                        affect="EDGES", clamp_overlap=True)


def add_box(bm, size, M=None, bevel=0.0, segs=1, taper=0.0):
    sx, sy, sz = size
    res = bmesh.ops.create_cube(bm, size=1.0)
    verts = res["verts"]
    for v in verts:
        k = 1.0 - taper if v.co.z > 0 else 1.0
        v.co = Vector((v.co.x * sx * k, v.co.y * sy * k, v.co.z * sz))
    if M is not None:
        bmesh.ops.transform(bm, matrix=M, verts=verts)
    if bevel > 0:
        bevel_verts(bm, verts, min(bevel, 0.45 * min(sx * (1 - taper), sy * (1 - taper), sz)), segs)
    return verts


def add_cyl(bm, r1, r2, depth, segs, M=None, bevel=0.0, bsegs=1):
    res = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=max(3, int(segs)), radius1=r1, radius2=r2, depth=depth)
    verts = res["verts"]
    if M is not None:
        bmesh.ops.transform(bm, matrix=M, verts=verts)
    if bevel > 0:
        bevel_verts(bm, verts, min(bevel, 0.45 * min(max(r1, r2), depth)), bsegs, 40)
    return verts


def add_sphere(bm, r, segs, rings, M=None):
    res = bmesh.ops.create_uvsphere(bm, u_segments=max(3, segs), v_segments=max(3, rings), radius=r)
    if M is not None:
        bmesh.ops.transform(bm, matrix=M, verts=res["verts"])
    return res["verts"]


def add_lathe(bm, profile, segs, M=None, closed=False):
    segs = max(3, int(segs))
    rings = []
    for r, z in profile:
        if r <= 1e-7:
            rings.append([bm.verts.new((0, 0, z))])
        else:
            rings.append([bm.verts.new((r * math.cos(TAU * i / segs), r * math.sin(TAU * i / segs), z)) for i in range(segs)])
    pairs = list(zip(rings, rings[1:])) + ([(rings[-1], rings[0])] if closed else [])
    faces = []
    for a, b in pairs:
        if len(a) == 1 and len(b) == 1:
            continue
        for i in range(segs):
            j = (i + 1) % segs
            if len(a) == 1:
                faces.append(bm.faces.new((a[0], b[i], b[j])))
            elif len(b) == 1:
                faces.append(bm.faces.new((a[i], a[j], b[0])))
            else:
                faces.append(bm.faces.new((a[i], a[j], b[j], b[i])))
    if not closed:
        if len(rings[0]) > 1:
            faces.append(bm.faces.new(list(reversed(rings[0]))))
        if len(rings[-1]) > 1:
            faces.append(bm.faces.new(rings[-1]))
    verts = [v for r in rings for v in r]
    if M is not None:
        bmesh.ops.transform(bm, matrix=M, verts=verts)
    return verts


def add_loft(bm, sections, M=None, closed=False, caps=True):
    """Connect sections of equal point count (1-point = pole). closed: last section joins the first."""
    rings = [[bm.verts.new(p) for p in sec] for sec in sections]
    n = max(len(r) for r in rings)
    pairs = list(zip(rings, rings[1:])) + ([(rings[-1], rings[0])] if closed else [])
    for a, b in pairs:
        for i in range(n):
            j = (i + 1) % n
            if len(a) == 1 and len(b) == 1:
                continue
            if len(a) == 1:
                bm.faces.new((a[0], b[i], b[j]))
            elif len(b) == 1:
                bm.faces.new((a[i], a[j], b[0]))
            else:
                bm.faces.new((a[i], a[j], b[j], b[i]))
    if not closed and caps:
        if len(rings[0]) > 2:
            bm.faces.new(list(reversed(rings[0])))
        if len(rings[-1]) > 2:
            bm.faces.new(rings[-1])
    verts = [v for r in rings for v in r]
    if M is not None:
        bmesh.ops.transform(bm, matrix=M, verts=verts)
    return verts


def add_extrude(bm, outline, depth, axis="y", M=None, bevel=0.0, segs=1):
    """Extrude a 2D outline. axis='y': outline is (x, z), depth along y (centered). axis='x': outline is (y, z)."""
    if axis == "y":
        a = [Vector((u, -depth / 2, w)) for u, w in outline]
        b = [Vector((u, depth / 2, w)) for u, w in outline]
    else:
        a = [Vector((-depth / 2, u, w)) for u, w in outline]
        b = [Vector((depth / 2, u, w)) for u, w in outline]
    va = [bm.verts.new(p) for p in a]
    vb = [bm.verts.new(p) for p in b]
    n = len(outline)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((va[i], va[j], vb[j], vb[i]))
    bm.faces.new(list(reversed(va)))
    bm.faces.new(vb)
    verts = va + vb
    if M is not None:
        bmesh.ops.transform(bm, matrix=M, verts=verts)
    if bevel > 0:
        bevel_verts(bm, verts, bevel, segs)
    return verts


def catmull(points, sub):
    """Catmull-Rom subdivision through points (sub extra points per span)."""
    pts = [Vector(p) for p in points]
    if sub <= 0 or len(pts) < 3:
        return pts
    out = []
    for i in range(len(pts) - 1):
        p0 = pts[i - 1] if i > 0 else pts[i] * 2 - pts[i + 1]
        p1, p2 = pts[i], pts[i + 1]
        p3 = pts[i + 2] if i + 2 < len(pts) else pts[i + 1] * 2 - pts[i]
        for k in range(sub + 1):
            t = k / (sub + 1)
            t2, t3 = t * t, t * t * t
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    out.append(pts[-1])
    return out


def frames(pts, closed=False):
    """Parallel-transport frames (tangent, normal, binormal) along a polyline."""
    n = len(pts)
    tans = []
    for i in range(n):
        if closed:
            d = pts[(i + 1) % n] - pts[i - 1]
        else:
            d = pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]
        tans.append(d.normalized() if d.length > 1e-9 else Vector((0, 0, 1)))
    ref = Vector((0, 0, 1)) if abs(tans[0].z) < 0.9 else Vector((1, 0, 0))
    nrm = tans[0].cross(ref).normalized()
    out = []
    for i in range(n):
        if i > 0:
            axis = tans[i - 1].cross(tans[i])
            if axis.length > 1e-9:
                ang = tans[i - 1].angle(tans[i])
                nrm = (Matrix.Rotation(ang, 3, axis.normalized()) @ nrm).normalized()
        b = tans[i].cross(nrm).normalized()
        out.append((tans[i], nrm, b))
    return out


def add_tube(bm, points, radius, radius_end=-1, segs=12, smooth=3, closed=False, caps=True, M=None):
    uniq = {tuple(round(c, 6) for c in p) for p in points}
    if closed and len(uniq) < 3:
        closed = False  # a closed loop needs at least 3 distinct points
    pts = catmull(points + ([points[0]] if closed else []), smooth)
    if closed and (pts[0] - pts[-1]).length < 1e-6:
        pts = pts[:-1]
    if len(pts) < 2:
        return []
    fr = frames(pts, closed)
    r_end = radius if radius_end is None or radius_end < 0 else radius_end
    sections = []
    for i, (p, (t, nn, b)) in enumerate(zip(pts, fr)):
        r = radius + (r_end - radius) * (i / max(1, len(pts) - 1))
        sections.append([p + (math.cos(TAU * k / segs) * nn + math.sin(TAU * k / segs) * b) * r for k in range(segs)])
    return add_loft(bm, sections, M, closed=closed, caps=caps and not closed)


def _rivet_into(bm, radius, height, style="dome", segs=10, M=None):
    if style == "hex":
        verts = add_cyl(bm, radius, radius * 0.92, height, 6, _t(0, 0, height / 2))
    elif style == "flat":
        verts = add_cyl(bm, radius, radius, height, segs, _t(0, 0, height / 2))
    else:
        prof = [(radius, 0), (radius * 0.97, height * 0.35), (radius * 0.8, height * 0.75), (radius * 0.45, height * 0.97), (0, height)]
        verts = add_lathe(bm, prof, segs)
    if M is not None:
        bmesh.ops.transform(bm, matrix=M, verts=verts)
    return verts


# ============================================================================ ops
def op_box(size, bevel, bevel_segments, taper):
    bm = new_bm()
    add_box(bm, size, bevel=bevel, segs=bevel_segments, taper=taper)
    return bm


def op_cylinder(radius, radius_top, depth, segments, bevel, bevel_segments):
    bm = new_bm()
    add_cyl(bm, radius, radius if radius_top < 0 else radius_top, depth, segments, bevel=bevel, bsegs=bevel_segments)
    return bm


def op_sphere(radius, segments, rings):
    bm = new_bm()
    add_sphere(bm, radius, segments, rings)
    return bm


def op_torus(major_radius, minor_radius, major_segments, minor_segments):
    bm = new_bm()
    sections = []
    for i in range(major_segments):
        a = TAU * i / major_segments
        c = Vector((math.cos(a), math.sin(a), 0))
        sections.append([c * (major_radius + minor_radius * math.cos(TAU * k / minor_segments)) + Vector((0, 0, minor_radius * math.sin(TAU * k / minor_segments))) for k in range(minor_segments)])
    add_loft(bm, sections, closed=True)
    return bm


def op_lathe(profile, segments, closed):
    bm = new_bm()
    add_lathe(bm, profile, segments, closed=closed)
    return bm


def op_prism(profile, length):
    bm = new_bm()
    add_extrude(bm, profile, length, axis="x")
    return bm


def op_loft(sections):
    bm = new_bm()
    add_loft(bm, sections)
    return bm


def op_tube(points, radius, radius_end, segments, smooth, closed, caps):
    bm = new_bm()
    add_tube(bm, points, radius, radius_end, segments, smooth, closed, caps)
    return bm


def op_plank_panel(width, height, thickness, planks, gap, direction, bevel, bevel_segments, jitter, seed):
    bm = new_bm()
    rng = random.Random(seed)
    span = height if direction == "horizontal" else width
    weights = [1 + rng.uniform(-jitter, jitter) * 0.6 for _ in range(planks)]
    usable = span - gap * (planks - 1)
    sizes = [usable * w / sum(weights) for w in weights]
    pos = -span / 2
    for sz in sizes:
        t = thickness * (1 + rng.uniform(-jitter, jitter) * 0.35)
        dy = rng.uniform(-jitter, jitter) * thickness * 0.15
        c = pos + sz / 2
        if direction == "horizontal":
            add_box(bm, (width * (1 - rng.uniform(0, jitter) * 0.02), t, sz), _t(0, dy, c), bevel, bevel_segments)
        else:
            add_box(bm, (sz, t, height * (1 - rng.uniform(0, jitter) * 0.02)), _t(c, dy, 0), bevel, bevel_segments)
        pos += sz + gap
    _grain(bm, 1 if direction == "horizontal" else 2)
    return bm


def op_curved_plank_lid(length, radius, thickness, planks, gap, height_ratio, arc_segments, bevel, end_caps):
    bm = new_bm()
    gap_ang = gap / max(radius, 1e-4)
    for p in range(planks):
        a0 = math.pi * p / planks + gap_ang / 2
        a1 = math.pi * (p + 1) / planks - gap_ang / 2
        outer = [(radius * math.cos(a0 + (a1 - a0) * k / arc_segments), radius * math.sin(a0 + (a1 - a0) * k / arc_segments) * height_ratio) for k in range(arc_segments + 1)]
        ri = max(radius - thickness, radius * 0.2)
        inner = [(ri * math.cos(a1 - (a1 - a0) * k / arc_segments), ri * math.sin(a1 - (a1 - a0) * k / arc_segments) * height_ratio) for k in range(arc_segments + 1)]
        outline = outer + inner
        # outline is (y, z); ensure counter-clockwise for consistent normals (recalc later anyway)
        add_extrude(bm, outline, length, axis="x", bevel=bevel, segs=1)
    if end_caps:
        n = max(8, planks * arc_segments * 2)
        cap = [(radius * 0.97 * math.cos(math.pi * k / n), radius * 0.97 * math.sin(math.pi * k / n) * height_ratio) for k in range(n + 1)]
        for sx in (-1, 1):
            add_extrude(bm, cap, thickness, axis="x", M=_t(sx * (length / 2 - thickness / 2), 0, 0), bevel=bevel * 0.6)
    _grain(bm, 1)
    return bm


def op_staves(radius, height, bulge, staves, gap, thickness, rings, top_bottom):
    bm = new_bm()

    def r_at(z):
        return radius * (1 - bulge + bulge * math.sin(math.pi * z / height))

    gap_ang = gap / radius
    for s in range(staves):
        a0 = TAU * s / staves + gap_ang / 2
        a1 = TAU * (s + 1) / staves - gap_ang / 2
        angs = [a0, (a0 + a1) / 2, a1]
        sections = []
        for k in range(rings + 1):
            z = height * k / rings
            ro, ri = r_at(z), r_at(z) - thickness
            outer = [Vector((ro * math.cos(a), ro * math.sin(a), z)) for a in angs]
            inner = [Vector((ri * math.cos(a), ri * math.sin(a), z)) for a in reversed(angs)]
            sections.append(outer + inner)
        add_loft(bm, sections)
    _grain(bm, 2)
    if top_bottom:
        before = set(bm.faces)
        for z in (height * 0.05, height * 0.95):
            add_cyl(bm, r_at(z) - thickness * 0.6, r_at(z) - thickness * 0.6, thickness * 0.8, max(12, staves * 2), _t(0, 0, z))
        layer = bm.faces.layers.int.get("grain")
        for f in set(bm.faces) - before:
            f[layer] = 1
    return bm


def op_metal_band(length, width, thickness, rivets, rivet_radius, bevel):
    bm = new_bm()
    add_box(bm, (length, thickness, width), bevel=bevel, segs=1)
    for i in range(rivets):
        x = -length / 2 + length * (i + 0.5) / rivets
        _rivet_into(bm, rivet_radius, rivet_radius * 0.7, "dome", 8, _t(x, -thickness / 2, 0) @ _rx(90))
    return bm


def op_curved_band(radius, arc, width, thickness, segments, axis, height_ratio, rivets, rivet_radius):
    bm = new_bm()
    full = arc >= 359.9
    a_start = math.radians(90 - arc / 2)
    span = math.radians(arc)
    n = segments if full else segments + 1
    sections = []
    for k in range(n):
        a = a_start + span * k / segments
        if axis == "x":
            def P(r, x, a=a):
                return Vector((x, r * math.cos(a), r * math.sin(a) * height_ratio))
            sections.append([P(radius, -width / 2), P(radius, width / 2), P(radius + thickness, width / 2), P(radius + thickness, -width / 2)])
        else:
            def P(r, z, a=a):
                return Vector((r * math.cos(a), r * math.sin(a), z))
            sections.append([P(radius, -width / 2), P(radius + thickness, -width / 2), P(radius + thickness, width / 2), P(radius, width / 2)])
    add_loft(bm, sections, closed=full)
    for i in range(rivets):
        frac = (i + 0.5) / rivets if not full else i / rivets
        a = a_start + span * frac
        if axis == "x":
            pos = Vector((0, (radius + thickness) * math.cos(a), (radius + thickness) * math.sin(a) * height_ratio))
            normal = Vector((0, math.cos(a), math.sin(a) * height_ratio)).normalized()
        else:
            pos = Vector(((radius + thickness) * math.cos(a), (radius + thickness) * math.sin(a), 0))
            normal = Vector((math.cos(a), math.sin(a), 0))
        rot = Vector((0, 0, 1)).rotation_difference(normal).to_matrix().to_4x4()
        _rivet_into(bm, rivet_radius, rivet_radius * 0.7, "dome", 8, Matrix.Translation(pos) @ rot)
    return bm


def op_rivet(radius, height, style, segments):
    bm = new_bm()
    _rivet_into(bm, radius, height, style, segments)
    return bm


def op_hinge(width, leaf_length, thickness, knuckle_radius, rivets):
    bm = new_bm()
    add_cyl(bm, knuckle_radius, knuckle_radius, width, 12, _ry(90))
    add_box(bm, (width * 0.82, thickness, leaf_length), _t(0, -knuckle_radius + thickness / 2, -leaf_length / 2), bevel=thickness * 0.3)
    for i in range(rivets):
        z = -leaf_length * (i + 1) / (rivets + 1)
        _rivet_into(bm, thickness * 0.9, thickness * 0.6, "dome", 8, _t(0, -knuckle_radius, z) @ _rx(90))
    return bm


def op_lock_plate(width, height, thickness, shape, keyhole, hasp, bevel):
    bm = new_bm()
    w, h = width / 2, height / 2
    if shape == "rect":
        outline = [(-w, -h), (w, -h), (w, h), (-w, h)]
    elif shape == "round":
        outline = [(w * math.cos(TAU * k / 24), h * math.sin(TAU * k / 24)) for k in range(24)]
    else:
        outline = [(-w, h), (-w, -h * 0.25), (-w * 0.55, -h * 0.75), (0, -h), (w * 0.55, -h * 0.75), (w, -h * 0.25), (w, h)]
        outline.reverse()
    add_extrude(bm, outline, thickness, axis="y", bevel=bevel, segs=2)
    if keyhole:
        kr = min(width, height) * 0.09
        before = set(bm.faces)
        add_cyl(bm, kr, kr, thickness * 0.3, 12, _t(0, -thickness / 2 - thickness * 0.1, h * 0.05) @ _rx(90))
        add_box(bm, (kr * 0.9, thickness * 0.3, kr * 2.2), _t(0, -thickness / 2 - thickness * 0.1, h * 0.05 - kr * 1.3), taper=0)
        _accent(bm, set(bm.faces) - before)
    if hasp:
        add_box(bm, (width * 0.28, thickness * 1.6, height * 0.4), _t(0, -thickness * 0.4, h + height * 0.12), bevel=thickness * 0.4)
        before = set(bm.faces)
        add_box(bm, (width * 0.12, thickness * 1.8, height * 0.1), _t(0, -thickness * 0.5, h + height * 0.2))
        _accent(bm, set(bm.faces) - before)
    return bm


def op_corner_bracket(arm, height, thickness, rivets):
    bm = new_bm()
    t = thickness
    add_box(bm, (arm, t, height), _t(arm / 2, -t / 2, height / 2), bevel=t * 0.3)
    add_box(bm, (t, arm, height), _t(-t / 2, arm / 2, height / 2), bevel=t * 0.3)
    add_box(bm, (t * 1.02, t * 1.02, height), _t(-t / 2, -t / 2, height / 2), bevel=t * 0.3)
    if rivets:
        rr = min(arm, height) * 0.11
        for z in (height * 0.3, height * 0.72):
            _rivet_into(bm, rr, rr * 0.7, "dome", 8, _t(arm * 0.6, -t, z) @ _rx(90))
            _rivet_into(bm, rr, rr * 0.7, "dome", 8, _t(-t, arm * 0.6, z) @ _ry(-90))
    return bm


def op_chain(links, link_length, link_width, wire_radius, segments):
    bm = new_bm()
    R = max(link_width / 2 - wire_radius, wire_radius * 1.2)
    stretch = max(1.0, (link_length / 2 - wire_radius) / R)
    pitch = link_length - 2.2 * wire_radius
    for i in range(links):
        sections = []
        ms = 16
        for k in range(ms):
            a = TAU * k / ms
            c = Vector((R * math.cos(a), 0, R * math.sin(a) * stretch))
            radial = Vector((math.cos(a), 0, math.sin(a) * stretch)).normalized()
            sections.append([c + (radial * math.cos(TAU * j / segments) + Vector((0, 1, 0)) * math.sin(TAU * j / segments)) * wire_radius for j in range(segments)])
        verts = add_loft(bm, sections, closed=True)
        bmesh.ops.transform(bm, matrix=_t(0, 0, link_length / 2 + i * pitch) @ _rz(90 * (i % 2)), verts=verts)
    return bm


def op_rope(points, radius, strands, twists_per_meter, segments, closed):
    bm = new_bm()
    base = catmull(points + ([points[0]] if closed else []), 6)
    fr = frames(base, closed)
    dist = [0.0]
    for a, b in zip(base, base[1:]):
        dist.append(dist[-1] + (b - a).length)
    sr = radius * 0.52
    for s in range(strands):
        pts = []
        for p, (t, nn, b), d in zip(base, fr, dist):
            ang = TAU * s / strands + TAU * twists_per_meter * d
            pts.append(list(p + (math.cos(ang) * nn + math.sin(ang) * b) * (radius - sr)))
        add_tube(bm, pts, sr, -1, segments, 0, closed=False, caps=True)
    return bm


def op_wrap(radius, length, band_radius, turns, segments):
    bm = new_bm()
    R = radius + band_radius * 0.55
    n = max(16, int(turns * 16))
    pts = [[R * math.cos(TAU * turns * i / n), R * math.sin(TAU * turns * i / n), band_radius + (length - 2 * band_radius) * i / n] for i in range(n + 1)]
    add_tube(bm, pts, band_radius, -1, segments, 0)
    add_cyl(bm, radius, radius, length, max(8, segments * 2), _t(0, 0, length / 2))
    return bm


def op_gem(radius, height, facets, cut):
    bm = new_bm()
    if cut == "emerald":
        prof = [(radius * 0.55, 0), (radius, height * 0.35), (radius, height * 0.6), (radius * 0.7, height), (0, height)]
        prof.insert(0, (0, 0))
    elif cut == "round":
        prof = [(0, 0), (radius, 0)] + [(radius * math.cos(math.pi / 2 * k / 5), height * math.sin(math.pi / 2 * k / 5)) for k in range(1, 5)] + [(0, height)]
    else:
        prof = [(0, 0), (radius, height * 0.55), (radius * 0.62, height), (0, height)]
    add_lathe(bm, prof, facets, _t(0, 0, -height / 2))
    return bm


def op_crystal_cluster(count, height, radius, spread, tilt, seed):
    bm = new_bm()
    rng = random.Random(seed)
    for i in range(count):
        k = 1.0 if i == 0 else rng.uniform(0.45, 0.85)
        h, r = height * k, radius * (0.75 + 0.35 * k)
        ang = rng.uniform(0, TAU)
        d = 0 if i == 0 else rng.uniform(0.3, 1.0) * spread
        lean = 0 if i == 0 else rng.uniform(0.4, 1.0) * tilt
        prof = [(0, -h * 0.05), (r, -h * 0.05), (r, h * 0.72), (0, h)]
        M = _t(d * math.cos(ang), d * math.sin(ang), 0) @ _rz(math.degrees(ang)) @ _ry(lean) @ _rz(rng.uniform(0, 60))
        add_lathe(bm, prof, 6, M)
    return bm


def _body_r(shape, R, H, z, neck):
    if shape == "round":
        return R * math.sqrt(max(0.0, 1 - ((z - H / 2) / (H / 2 * 1.06)) ** 2))
    if shape == "flask":
        return max(neck, R * (1 - 0.72 * (z / H) ** 1.1))
    t = max(0.0, (z - 0.78 * H) / (0.22 * H))
    return R + (neck - R) * (t * t * (3 - 2 * t))


def _bottle_profile(shape, R, H, neck_r, neck_h, lip, rings=14):
    prof = [(0, 0)]
    for i in range(rings + 1):
        z = H * i / rings
        prof.append((max(_body_r(shape, R, H, z, neck_r), 1e-3 if i in (0, rings) else 1e-3), z))
    prof[1] = (max(prof[1][0], R * 0.35), 0)
    prof.append((neck_r, H + neck_h * 0.08))
    prof.append((neck_r, H + neck_h - lip * 1.4))
    if lip > 0:
        prof.append((neck_r + lip, H + neck_h - lip * 1.2))
        prof.append((neck_r + lip, H + neck_h))
    prof.append((0, H + neck_h))
    # drop any interior points that collapsed to ~0 radius (keeps the mesh manifold)
    return [prof[0]] + [p for p in prof[1:-1] if p[0] > 2e-3] + [prof[-1]]


def op_bottle(shape, body_radius, body_height, neck_radius, neck_height, lip, segments):
    bm = new_bm()
    R = body_radius * (1.0 / math.cos(math.pi / 4) if shape == "square" else 1.0)
    segs = 4 if shape == "square" else segments
    prof = _bottle_profile(shape, R, body_height, min(neck_radius, body_radius * 0.9), neck_height, lip)
    add_lathe(bm, prof, segs, _rz(45) if shape == "square" else None)
    return bm


def op_liquid(shape, body_radius, body_height, fill, inset, segments):
    bm = new_bm()
    R = body_radius * (1.0 / math.cos(math.pi / 4) if shape == "square" else 1.0)
    segs = 4 if shape == "square" else segments
    top = max(inset * 2, body_height * fill)
    rings = 10
    prof = [(0, inset)]
    for i in range(rings + 1):
        z = inset + (top - inset) * i / rings
        r = _body_r(shape, R, body_height, z, body_radius * 0.3) - inset
        if r > 2e-3:
            prof.append((r, z))
    prof.append((0, prof[-1][1]))
    add_lathe(bm, prof, segs, _rz(45) if shape == "square" else None)
    return bm


def op_blade(length, width, thickness, tip, tip_length, fuller, taper, segments):
    bm = new_bm()
    tl = length * tip_length
    body = length - tl

    def section(z, w, groove):
        hw, ht = w / 2, thickness / 2
        g = ht * (0.25 if groove else 1.0)
        return [(-hw, 0, z), (-hw * 0.3, -ht, z), (0, -g, z), (hw * 0.3, -ht, z), (hw, 0, z), (hw * 0.3, ht, z), (0, g, z), (-hw * 0.3, ht, z)]

    secs = []
    for i in range(segments + 1):
        f = i / segments
        z = body * f
        w = width * (1 - taper * f)
        if tip == "leaf":
            w = width * (1 + 0.25 * math.sin(math.pi * f) - taper * f)
        secs.append(section(z, w, fuller and 0.04 < f < 0.96))
    w_end = width * (1 - taper)
    for k in (1, 2, 3):
        f = k / 4
        z = body + tl * f
        if tip == "rounded":
            wk = w_end * math.sqrt(max(0.0, 1 - f * f))
        elif tip == "clipped":
            wk = w_end * (1 - f * 0.85)
        else:
            wk = w_end * (1 - f) ** 1.15
        sec = section(z, max(wk, width * 0.02), False)
        if tip == "clipped":
            sec = [(x + w_end * 0.3 * f, y, zz) for x, y, zz in sec]
        secs.append(sec)
    tip_x = w_end * 0.3 if tip == "clipped" else 0
    secs.append([(tip_x, 0, length)])
    add_loft(bm, secs)
    return bm


def op_axe_head(length, edge_height, neck_height, thickness, edge_curve, double, segments):
    bm = new_bm()

    def wing(sign):
        rows = 4
        secs = []
        for i in range(segments + 1):
            f = i / segments
            h = neck_height + (edge_height - neck_height) * f ** 1.6
            t = thickness * (1 - 0.85 * f ** 1.3)
            sec = []
            zs = [(-h / 2 + h * k / (rows - 1)) for k in range(rows)]
            for side, order in ((-1, zs), (1, list(reversed(zs)))):
                for z in order:
                    bulge = edge_curve * length * (1 - (2 * z / max(h, 1e-6)) ** 2) * f ** 3
                    sec.append((sign * (length * f + bulge), side * t / 2, z))
            secs.append(sec)
        v = add_loft(bm, secs)
        if sign < 0:
            pass
        return v

    wing(1)
    if double:
        wing(-1)
    add_cyl(bm, thickness * 0.75, thickness * 0.75, neck_height * 1.25, 10, _rx(90) @ _s(1, 1, 1))
    return bm


def op_stud_grid(width, depth, spacing, radius, height, segments):
    bm = new_bm()
    nx = max(1, int(width / spacing))
    ny = max(1, int(depth / spacing))
    for ix in range(nx):
        for iy in range(ny):
            x = -width / 2 + (ix + 0.5) * width / nx
            y = -depth / 2 + (iy + 0.5) * depth / ny
            add_cyl(bm, radius, radius, height, segments, _t(x, y, height / 2), bevel=height * 0.25)
    return bm


def op_trim_frame(width, height, border, depth, bevel):
    bm = new_bm()
    b = border
    add_box(bm, (width, depth, b), _t(0, 0, height / 2 - b / 2), bevel=bevel)
    add_box(bm, (width, depth, b), _t(0, 0, -height / 2 + b / 2), bevel=bevel)
    add_box(bm, (b, depth, height - 2 * b), _t(-width / 2 + b / 2, 0, 0), bevel=bevel)
    add_box(bm, (b, depth, height - 2 * b), _t(width / 2 - b / 2, 0, 0), bevel=bevel)
    return bm


OP_FUNCS = {name[3:]: fn for name, fn in globals().items() if name.startswith("op_") and callable(fn)}
