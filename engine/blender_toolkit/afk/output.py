"""Rendering and export utilities."""
from __future__ import annotations

import math
import os

import bpy
from mathutils import Vector


def _bbox(obj):
    pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return mn, mx


def setup_camera(obj, direction=(1.0, -1.25, 0.85), lens=50, ortho=False):
    scene = bpy.context.scene
    mn, mx = _bbox(obj)
    center = (mn + mx) / 2
    radius = (mx - mn).length / 2
    cam_data = bpy.data.cameras.get("AF_Camera") or bpy.data.cameras.new("AF_Camera")
    cam_data.lens = lens
    cam_data.type = "ORTHO" if ortho else "PERSP"
    cam_data.ortho_scale = radius * 2.3
    cam = bpy.data.objects.get("AF_Camera") or bpy.data.objects.new("AF_Camera", cam_data)
    if cam.name not in scene.collection.objects:
        scene.collection.objects.link(cam)
    fov = 2 * math.atan(36 / (2 * lens))
    dist = radius / math.sin(fov / 2) * 1.08
    d = Vector(direction).normalized()
    cam.location = center + d * dist
    cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam_data.clip_end = dist * 4
    scene.camera = cam
    return cam


def render_thumbnail(obj, path: str, size=512, direction=(1.0, -1.25, 0.85), wireframe=False):
    """Fast Workbench render with transparent background."""
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = size
    scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    sh = scene.display.shading
    sh.light = "STUDIO"
    sh.color_type = "MATERIAL"
    sh.show_cavity = True
    sh.cavity_type = "BOTH"
    sh.show_specular_highlight = True
    sh.show_object_outline = False
    try:
        sh.show_xray = False
    except AttributeError:
        pass
    scene.display.render_aa = "16"
    setup_camera(obj, direction)
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return path


VIEWS = {
    "three_quarter": (1.0, -1.25, 0.85),
    "front": (0.0, -1.0, 0.12),
    "side": (1.0, 0.0, 0.12),
    "back": (0.0, 1.0, 0.12),
    "top": (0.0, -0.001, 1.0),
}


def _eevee_id():
    items = bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items.keys()
    for name in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        if name in items:
            return name
    return None


def _studio_lights(obj):
    """Three-point studio rig scaled to the asset, plus a soft gray world."""
    mn, mx = _bbox(obj)
    c = (mn + mx) / 2
    r = max((mx - mn).length / 2, 0.1)
    made = []
    for name, d, energy, size, color in (("AF_Key", (-1.2, -1.6, 1.8), 380, 1.4, (1.0, 0.96, 0.9)),
                                          ("AF_Fill", (1.8, -1.0, 0.6), 110, 2.0, (0.88, 0.92, 1.0)),
                                          ("AF_Rim", (0.6, 2.0, 1.6), 320, 1.0, (1.0, 0.85, 0.65))):
        ld = bpy.data.lights.new(name, "AREA")
        ld.energy = energy * r * r
        ld.size = size * r
        ld.color = color
        lo = bpy.data.objects.new(name, ld)
        lo.location = c + Vector(d).normalized() * r * 3.2
        lo.rotation_euler = (c - lo.location).to_track_quat("-Z", "Y").to_euler()
        bpy.context.scene.collection.objects.link(lo)
        made.append(lo)
    world = bpy.data.worlds.get("AF_World") or bpy.data.worlds.new("AF_World")
    world.use_nodes = True
    bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs["Color"].default_value = (0.32, 0.33, 0.36, 1)
    bg.inputs["Strength"].default_value = 0.35
    bpy.context.scene.world = world
    return made


def render_views(obj, out_dir: str, size=512, views=None, log=print) -> dict:
    """Lit renders from standard angles + a wireframe overlay render. EEVEE when available, else Workbench."""
    scene = bpy.context.scene
    os.makedirs(out_dir, exist_ok=True)
    views = views or list(VIEWS)
    scene.render.resolution_x = scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    try:
        scene.view_settings.view_transform = "Standard"
    except TypeError:
        pass
    engine = _eevee_id()
    lights = []
    files = {}
    if engine:
        try:
            scene.render.engine = engine
            if hasattr(scene, "eevee"):
                for attr, val in (("taa_render_samples", 32), ("use_gtao", True), ("use_shadows", True)):
                    if hasattr(scene.eevee, attr):
                        setattr(scene.eevee, attr, val)
            lights = _studio_lights(obj)
        except Exception as exc:  # noqa: BLE001
            log(f"EEVEE unavailable ({exc}); using Workbench")
            engine = None
    if not engine:
        _workbench(scene, "TEXTURE")
    for v in views:
        setup_camera(obj, VIEWS[v])
        path = os.path.join(out_dir, f"{v}.png")
        scene.render.filepath = path
        try:
            bpy.ops.render.render(write_still=True)
        except RuntimeError as exc:
            if engine:
                log(f"EEVEE render failed ({exc}); falling back to Workbench")
                engine = None
                _workbench(scene, "TEXTURE")
                bpy.ops.render.render(write_still=True)
            else:
                raise
        files[v] = f"renders/{v}.png"
    # wireframe overlay: Workbench, object colors, wireframe-modifier copy on top of the solid mesh
    _workbench(scene, "OBJECT")
    obj.color = (0.42, 0.43, 0.47, 1)
    wire = obj.copy()
    wire.data = obj.data
    scene.collection.objects.link(wire)
    mod = wire.modifiers.new("AF_Wire", "WIREFRAME")
    mod.thickness = max(obj.dimensions) * 0.004
    mod.use_replace = True
    wire.color = (1.0, 0.62, 0.12, 1)
    setup_camera(obj, VIEWS["three_quarter"])
    scene.render.filepath = os.path.join(out_dir, "wireframe.png")
    bpy.ops.render.render(write_still=True)
    files["wireframe"] = "renders/wireframe.png"
    bpy.data.objects.remove(wire)
    for lo in lights:
        bpy.data.objects.remove(lo)
    bpy.context.view_layer.update()
    return {"files": files, "engine": engine or "BLENDER_WORKBENCH", "size": size}


def _workbench(scene, color_type):
    scene.render.engine = "BLENDER_WORKBENCH"
    sh = scene.display.shading
    sh.light = "STUDIO"
    sh.color_type = color_type
    sh.show_cavity = True
    sh.cavity_type = "BOTH"
    sh.show_specular_highlight = True
    scene.display.render_aa = "16"
    try:
        scene.view_settings.view_transform = "Standard"
    except TypeError:
        pass


def _select_only(obj):
    bpy.context.view_layer.update()
    for o in bpy.context.scene.objects:
        if o is not None and o != obj:
            o.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def export_glb(obj, path: str):
    _select_only(obj)
    with bpy.context.temp_override(active_object=obj, selected_objects=[obj], selected_editable_objects=[obj]):
        bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_apply=True,
                                  export_yup=True, export_materials="EXPORT")
    return path


def export_fbx(obj, path: str):
    _select_only(obj)
    with bpy.context.temp_override(active_object=obj, selected_objects=[obj], selected_editable_objects=[obj]):
        bpy.ops.export_scene.fbx(filepath=path, use_selection=True, apply_unit_scale=True,
                                 axis_forward="-Z", axis_up="Y", mesh_smooth_type="FACE", path_mode="COPY", embed_textures=True)
    return path


def save_blend(path: str):
    bpy.ops.wm.save_as_mainfile(filepath=path, check_existing=False, compress=True)
    return path


def verify_glb(path: str, expected_triangles: int) -> dict:
    """Validate an exported GLB: header magic, then re-import into an empty scene and count triangles."""
    result = {"file": os.path.basename(path), "ok": False, "bytes": 0, "detail": ""}
    if not os.path.isfile(path):
        result["detail"] = "File missing"
        return result
    result["bytes"] = os.path.getsize(path)
    with open(path, "rb") as f:
        if f.read(4) != b"glTF":
            result["detail"] = "Invalid GLB header"
            return result
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=path)
    tris = 0
    for o in bpy.context.scene.objects:
        if o.type == "MESH":
            tris += sum(len(p.vertices) - 2 for p in o.data.polygons)
    result["reimported_triangles"] = tris
    result["ok"] = tris == expected_triangles
    result["detail"] = f"Re-imported {tris:,} triangles (expected {expected_triangles:,})"
    return result


def _tri_count(obj) -> int:
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    mesh = ev.to_mesh()
    try:
        return sum(len(p.vertices) - 2 for p in mesh.polygons)
    finally:
        ev.to_mesh_clear()


def export_lods(obj, out_dir: str, ratios=(0.5, 0.25), log=print) -> list:
    """Level-of-detail GLBs: a Decimate (collapse) copy of the finished asset per ratio. Materials, UVs and baked
    textures are kept; the source object is never modified."""
    lods = []
    for level, ratio in enumerate(ratios, start=1):
        dup = obj.copy()
        dup.data = obj.data.copy()
        bpy.context.scene.collection.objects.link(dup)
        mod = dup.modifiers.new("AF_LOD", "DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = ratio
        mod.use_collapse_triangulate = True
        tris = _tri_count(dup)
        name = f"model_lod{level}.glb"
        export_glb(dup, os.path.join(out_dir, name))
        mesh = dup.data
        bpy.data.objects.remove(dup)
        bpy.data.meshes.remove(mesh)
        lods.append({"level": level, "ratio": ratio, "triangles": tris, "file": name})
        log(f"LOD{level}: {tris} triangles ({int(ratio * 100)}%)")
    return lods
