"""Blender entry point for one asset build.

Usage (run by the engine):
  blender --background --factory-startup --python run_job.py -- <spec.json> <out_dir>

Prints `AF_STAGE <name>` markers that the engine turns into real progress events,
and `AF_LOG <message>` lines for the job log. Writes report.json on success.
"""
import json
import shutil
import os
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402

from afk import bake, builder, geometry, output, uv, validate  # noqa: E402

DEFAULT_LOOK = {"edge_radius": 0.012, "edge_sharpness": 4.0, "edge_highlight": 0.4, "metal_wear": 0.7, "gradient": 0.3,
                "ao": 0.8, "grain_scale": 6.0, "bevel_normals": True}


def stage(name):
    print(f"AF_STAGE {name}", flush=True)


def log(msg):
    print(f"AF_LOG {msg}", flush=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    spec_path, out_dir = argv[0], argv[1]
    with open(spec_path, encoding="utf-8") as f:
        spec = json.load(f)
    os.makedirs(out_dir, exist_ok=True)
    t0 = time.time()
    timings = {}

    bpy.ops.wm.read_factory_settings(use_empty=True)
    stage("model")
    t = time.time()
    source_blend = (spec.get("geometry_lock") or {}).get("source_blend")
    if source_blend:
        obj = builder.load_locked(source_blend, spec["plan"], log=log)
    else:
        obj, _plan = builder.build(spec["plan"], spec["category"].capitalize()[:40] or "Asset", log=log)
        geometry.origin_to_bottom_center(obj)
        geometry.shade(obj, flat=bool(spec["style_params"]["flat"]), sharp_angle_deg=float(spec["style_params"].get("sharp_angle", 40)))
        if spec["style_params"].get("voxel"):
            n = geometry.voxelize(obj, int(spec["style_params"]["voxel"]))
            log(f"Voxelized into {n:,} voxels")
    cons = spec.get("constraints") or {}
    if cons.get("size") and not source_blend:
        factor = geometry.fit_to_size(obj, cons["size"])
        log(f"Scaled uniformly by {factor:.3f} to fit {cons['size']} m")
    timings["model"] = round(time.time() - t, 3)

    stage("texture")
    t = time.time()
    method = "kept from source (geometry locked)" if source_blend else uv.smart_unwrap(obj)
    log(f"UV unwrap: {method}; materials: {', '.join(m.name for m in obj.data.materials if m)}")
    quality = spec.get("quality") or {}
    bake_info = None
    if quality.get("bake", True):
        look = spec["style_params"].get("look") or {}
        look = {**DEFAULT_LOOK, **look}
        info = {}
        for m in spec["plan"]["materials"]:
            eff = dict(builder.PRESETS.get(m["preset"], {}))
            eff.update({k: m[k] for k in ("roughness", "metallic") if k in m})
            info[f"AF_{m['id']}"] = {"preset": m["preset"], "color": m["color"], "roughness": eff.get("roughness", 0.6), "metallic": eff.get("metallic", 0.0)}
        bake_info = bake.bake_textures(obj, info, look, os.path.join(out_dir, "textures"), int(quality.get("resolution", 1024)),
                                       int(quality.get("samples", 24)), quality.get("device", "CPU"), log=log)
    timings["texture"] = round(time.time() - t, 3)

    stage("qa")
    t = time.time()
    result = validate.validate(obj, spec)
    result["checks"].append(validate.check_textures(obj, bake_info, os.path.join(out_dir)))
    if cons.get("materials"):
        n = len([m for m in obj.data.materials if m])
        result["checks"].append({"id": "material_budget", "label": "Material budget", "group": "materials",
                                 "status": "pass" if n <= int(cons["materials"]) else "warn",
                                 "detail": f"{n} / {cons['materials']} materials", "value": n})
    if cons.get("size"):
        dims = result["stats"]["dimensions"]
        fits = all(d <= s + 1e-3 for d, s in zip(dims, cons["size"]))
        result["checks"].append({"id": "size_fit", "label": "Fits requested size", "group": "target", "status": "pass" if fits else "fail",
                                 "detail": f"{' x '.join(f'{d:.2f}' for d in dims)} m within {' x '.join(str(s) for s in cons['size'])} m", "value": int(fits)})
    lock = spec.get("geometry_lock")
    if lock:
        st = result["stats"]
        same_geo = st["geometry_hash"] == lock.get("geometry_hash")
        same_uv = st.get("uv_hash") == lock.get("uv_hash")
        result["checks"].append({
            "id": "geometry_locked", "label": "Geometry locked to source", "group": "target",
            "status": "pass" if same_geo and same_uv else "fail",
            "detail": f"geometry {'identical' if same_geo else 'CHANGED'} ({st['geometry_hash']}), UVs {'identical' if same_uv else 'CHANGED'} ({st.get('uv_hash')})",
            "value": int(same_geo and same_uv)})
        log(f"Geometry lock: geometry {'identical' if same_geo else 'changed'}, UVs {'identical' if same_uv else 'changed'}")
    summary = validate.summarize(result["checks"])
    log(f"Technical checks: {summary['passed']} passed, {summary['warnings']} warnings, {summary['failed']} failed")
    timings["qa"] = round(time.time() - t, 3)

    stage("render")
    t = time.time()
    renders = None
    if quality.get("renders", True):
        renders = output.render_views(obj, os.path.join(out_dir, "renders"), int(quality.get("render_size", 512)), log=log)
        shutil.copyfile(os.path.join(out_dir, "renders", "three_quarter.png"), os.path.join(out_dir, "thumbnail.png"))
        log(f"Rendered {len(renders['files'])} views with {renders['engine']}")
    else:
        output.render_thumbnail(obj, os.path.join(out_dir, "thumbnail.png"))
    timings["render"] = round(time.time() - t, 3)

    stage("export")
    t = time.time()
    files = {}
    files["glb"] = os.path.basename(output.export_glb(obj, os.path.join(out_dir, "model.glb")))
    files["fbx"] = os.path.basename(output.export_fbx(obj, os.path.join(out_dir, "model.fbx")))
    files["blend"] = os.path.basename(output.save_blend(os.path.join(out_dir, "model.blend")))
    files["thumbnail"] = "thumbnail.png"
    lods = []
    if quality.get("lods", True) and result["stats"]["triangles"] >= 500:
        lods = output.export_lods(obj, out_dir, log=log)
        for lod in lods:
            files[f"lod{lod['level']}"] = lod["file"]
    export_check = output.verify_glb(os.path.join(out_dir, "model.glb"), result["stats"]["triangles"])
    log(f"Export verification: {export_check['detail']}")
    result["checks"].append({
        "id": "export_valid", "label": "GLB export re-imports", "group": "target",
        "status": "pass" if export_check["ok"] else "fail", "detail": export_check["detail"], "value": export_check.get("reimported_triangles"),
    })
    summary = validate.summarize(result["checks"])
    timings["export"] = round(time.time() - t, 3)

    report = {
        "blender_version": bpy.app.version_string,
        "stats": result["stats"],
        "checks": result["checks"],
        "summary": summary,
        "files": files,
        "lods": lods,
        "uv_method": method,
        "textures": bake_info,
        "renders": renders,
        "timings_s": timings,
        "total_s": round(time.time() - t0, 3),
    }
    with open(os.path.join(out_dir, "report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    stage("done")


try:
    main()
except Exception:  # noqa: BLE001
    traceback.print_exc()
    sys.stdout.flush()
    sys.exit(2)
