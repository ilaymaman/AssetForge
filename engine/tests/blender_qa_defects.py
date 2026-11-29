"""Runs INSIDE Blender: introduce deliberate mesh defects and confirm technical QA reports each one (acceptance test 6)."""
import json
import sys

argv = sys.argv[sys.argv.index("--") + 1:]
sys.path.insert(0, argv[0])

import bmesh  # noqa: E402
import bpy  # noqa: E402

from afk import validate  # noqa: E402

SPEC = {"max_triangles": 20000, "recommended_triangles": 8000, "export_target": "Roblox", "style": "stylized"}


def fresh_cube():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    me = bpy.data.meshes.new("c")
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new("c", me)
    bpy.context.scene.collection.objects.link(obj)
    me.materials.append(bpy.data.materials.new("m"))
    me.uv_layers.new()
    return obj


def status(obj, cid):
    return next(c for c in validate.validate(obj, SPEC)["checks"] if c["id"] == cid)


results = {}
o = fresh_cube()
results["clean_normals"] = status(o, "normals")["status"]

o = fresh_cube()
o.data.polygons[0].flip()
results["flipped_face"] = status(o, "normals")

o = fresh_cube()
bm = bmesh.new(); bm.from_mesh(o.data)
v = bm.verts[:3]
bm.faces.new((bm.verts.new(v[0].co), bm.verts.new(v[0].co), bm.verts.new(v[0].co)))
bm.to_mesh(o.data); bm.free()
results["degenerate_face"] = status(o, "degenerate_faces")

o = fresh_cube()
bm = bmesh.new(); bm.from_mesh(o.data)
bm.faces.ensure_lookup_table()
bm.faces.remove(bm.faces[0])
bm.to_mesh(o.data); bm.free()
results["hole"] = status(o, "non_manifold_edges")

o = fresh_cube()
bm = bmesh.new(); bm.from_mesh(o.data)
bm.edges.ensure_lookup_table()
bm.verts.ensure_lookup_table()
v0 = bm.verts[0]
bmesh.ops.split_edges(bm, edges=list(v0.link_edges)[:2], verts=[v0])  # seam path through v0: unwelded, piece stays connected
bm.to_mesh(o.data); bm.free()
results["unwelded_seam"] = status(o, "duplicate_vertices")

o = fresh_cube()
bm = bmesh.new(); bm.from_mesh(o.data)
bmesh.ops.create_cube(bm, size=1.0, matrix=__import__("mathutils").Matrix.Translation((1.0, 0, 0)))  # separate cube touching face-to-face
bm.to_mesh(o.data); bm.free()
results["touching_parts"] = status(o, "duplicate_vertices")

o = fresh_cube()
o.data.materials.clear()
results["no_material"] = status(o, "materials_assigned")

o = fresh_cube()
o.data.uv_layers.remove(o.data.uv_layers[0])
results["no_uvs"] = status(o, "uv_present")

o = fresh_cube()
o.scale = (2, 2, 2)
results["unapplied_scale"] = status(o, "transforms")

with open(argv[1], "w") as f:
    json.dump(results, f, indent=1)
print("AF_QA_DONE")
