"""Texture baking (Cycles): procedural look-dev shaders baked into a shared PBR texture set.

Per material preset we build a bake-only shader (wood grain, edge wear, cavity AO, stylized vertical gradient, rounded-edge
normals via the Bevel node), bake it to one UV-shared texture set, then swap every material to an image-based Principled BSDF:
  color.png (sRGB, AO multiplied in — Roblox SurfaceAppearance has no AO slot), roughness.png, metalness.png, normal.png (tangent)
"""
from __future__ import annotations

import os
import time

import bpy

from .materials import hex_rgba

WOODY = {"wood", "painted_wood"}
METALS = {"metal", "gold", "iron"}


def _n(nt, kind, loc=(0, 0), **props):
    node = nt.nodes.new(kind)
    node.location = loc
    for k, v in props.items():
        setattr(node, k, v)
    return node


def _scaled(rgba, k):
    return (min(rgba[0] * k, 1.0), min(rgba[1] * k, 1.0), min(rgba[2] * k, 1.0), 1.0)


class LookDev:
    """Builds shader sub-graphs inside one material's node tree."""

    def __init__(self, mat, info: dict, look: dict, size: float):
        self.mat = mat
        self.nt = mat.node_tree
        self.info = info
        self.look = look
        self.size = max(size, 0.2)
        self.preset = info.get("preset", "plastic")
        self.base = hex_rgba(info.get("color", "#808080"))
        L = self.nt.links
        self.L = L
        tc = _n(self.nt, "ShaderNodeTexCoord", (-1400, 0))
        self.obj = tc.outputs["Object"]
        geo = _n(self.nt, "ShaderNodeNewGeometry", (-1400, -300))
        self.geo_n = geo.outputs["Normal"]
        bev = _n(self.nt, "ShaderNodeBevel", (-1400, -500), samples=8)
        bev.inputs["Radius"].default_value = look["edge_radius"] * self.size
        self.bev_n = bev.outputs["Normal"]

    def link(self, a, b):
        self.L.new(a, b)

    def math(self, op, a, b=None, loc=(0, 0), clamp=False):
        m = _n(self.nt, "ShaderNodeMath", loc, operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                m.inputs[i].default_value = v
            else:
                self.link(v, m.inputs[i])
        return m.outputs[0]

    def edge_mask(self):
        dot = _n(self.nt, "ShaderNodeVectorMath", (-1150, -400), operation="DOT_PRODUCT")
        self.link(self.bev_n, dot.inputs[0])
        self.link(self.geo_n, dot.inputs[1])
        inv = self.math("SUBTRACT", 1.0, dot.outputs["Value"], (-950, -400))
        return self.math("MULTIPLY", inv, self.look["edge_sharpness"], (-800, -400), clamp=True)

    def cavity(self):
        ao = _n(self.nt, "ShaderNodeAmbientOcclusion", (-1150, -650), samples=16, only_local=False)
        ao.inputs["Distance"].default_value = 0.12 * self.size
        return ao.outputs["AO"]

    def noise(self, scale, stretch=(1, 1, 1), detail=4.0, loc=(-1100, 200)):
        mp = _n(self.nt, "ShaderNodeMapping", (loc[0] - 200, loc[1]))
        mp.inputs["Scale"].default_value = stretch
        self.link(self.obj, mp.inputs["Vector"])
        nz = _n(self.nt, "ShaderNodeTexNoise", loc)
        nz.inputs["Scale"].default_value = scale / self.size
        nz.inputs["Detail"].default_value = detail
        self.link(mp.outputs["Vector"], nz.inputs["Vector"])
        return nz.outputs["Fac"]

    def ramp(self, fac, c0, c1, loc=(-700, 200), p0=0.3, p1=0.7):
        r = _n(self.nt, "ShaderNodeValToRGB", loc)
        r.color_ramp.elements[0].position, r.color_ramp.elements[0].color = p0, c0
        r.color_ramp.elements[1].position, r.color_ramp.elements[1].color = p1, c1
        if self.look.get("posterize"):
            # painted look: flat bands of tone instead of smooth noise (hand-painted brush shading)
            r.color_ramp.interpolation = "CONSTANT"
            mid = r.color_ramp.elements.new((p0 + p1) / 2)
            mid.color = tuple((a_ + b_) / 2 for a_, b_ in zip(c0, c1))
        self.link(fac, r.inputs["Fac"])
        return r.outputs["Color"]

    def mix(self, a, b, fac, blend="MIX", loc=(-400, 0)):
        m = _n(self.nt, "ShaderNodeMix", loc, data_type="RGBA", blend_type=blend)
        for sock, v in (("Factor", fac), ("A", a), ("B", b)):
            target = m.inputs[sock] if sock == "Factor" else m.inputs[6 if sock == "A" else 7]
            if isinstance(v, (int, float)):
                target.default_value = v
            elif isinstance(v, tuple):
                target.default_value = v
            else:
                self.link(v, target)
        return m.outputs[2]

    # ------------------------------------------------------------------ passes
    def color(self):
        lk, base, p = self.look, self.base, self.preset
        if p in WOODY:
            # grain streaks follow each face's tagged direction: attribute 'grain' 1 = horizontal, 2 = vertical
            g_h = self.noise(lk["grain_scale"], (1.0, 1.0, 14.0), 6.0, (-1100, 300))
            g_v = self.noise(lk["grain_scale"], (14.0, 14.0, 1.0), 6.0, (-1100, 450))
            attr = _n(self.nt, "ShaderNodeAttribute", (-1300, 650), attribute_name="grain", attribute_type="GEOMETRY")
            is_v = self.math("SUBTRACT", attr.outputs["Fac"], 1.0, (-1150, 650), clamp=True)
            mixg = _n(self.nt, "ShaderNodeMix", (-900, 380), data_type="FLOAT")
            self.link(is_v, mixg.inputs[0])
            self.link(g_h, mixg.inputs[2])
            self.link(g_v, mixg.inputs[3])
            grain = mixg.outputs[0]
            col = self.ramp(grain, _scaled(base, 0.68), _scaled(base, 1.18), (-750, 300), 0.25, 0.75)
            f_h = self.noise(90, (1, 1, 30), 2.0, (-1100, 100))
            f_v = self.noise(90, (30, 30, 1), 2.0, (-1100, -50))
            mixf = _n(self.nt, "ShaderNodeMix", (-900, 80), data_type="FLOAT")
            self.link(is_v, mixf.inputs[0])
            self.link(f_h, mixf.inputs[2])
            self.link(f_v, mixf.inputs[3])
            fine = mixf.outputs[0]
            col = self.mix(col, _scaled(base, 0.8), self.math("MULTIPLY", fine, 0.35, (-750, 100)), "MULTIPLY", (-500, 250))
        elif p == "stone":
            n = self.noise(18, (1, 1, 1), 8.0)
            col = self.ramp(n, _scaled(base, 0.7), _scaled(base, 1.15))
        elif p in ("leather", "fabric", "rubber"):
            n = self.noise(60, (1, 1, 1), 5.0)
            col = self.ramp(n, _scaled(base, 0.8), _scaled(base, 1.08))
        else:
            n = self.noise(25, (1, 1, 1), 3.0)
            col = self.ramp(n, _scaled(base, 0.92), _scaled(base, 1.05))
        # edge wear / highlight
        edge = self.edge_mask()
        wear = lk["metal_wear"] if p in METALS else lk["edge_highlight"]
        col = self.mix(col, _scaled(base, 1.6 if p in METALS else 1.3), self.math("MULTIPLY", edge, wear, (-600, -350)), "MIX", (-250, 100))
        # stylized vertical gradient (darker toward the ground)
        if lk["gradient"] > 0:
            sep = _n(self.nt, "ShaderNodeSeparateXYZ", (-900, 550))
            self.link(self.obj, sep.inputs[0])
            z = self.math("DIVIDE", sep.outputs["Z"], self.size, (-700, 550))
            g = self.math("ADD", self.math("MULTIPLY", z, lk["gradient"], (-550, 550)), 1.0 - lk["gradient"] * 0.6, (-400, 550), clamp=True)
            col = self._mul_value(col, g)
        # cavity / ambient occlusion
        if lk["ao"] > 0:
            ao = self.cavity()
            aof = self.math("ADD", self.math("MULTIPLY", self.math("SUBTRACT", ao, 1.0, (-900, -700)), lk["ao"], (-750, -700)), 1.0, (-600, -700))
            col = self._mul_value(col, aof)
        return col

    def _mul_value(self, col, value):
        comb = _n(self.nt, "ShaderNodeCombineXYZ", (-200, -100))
        for i in range(3):
            self.link(value, comb.inputs[i])
        mul = _n(self.nt, "ShaderNodeVectorMath", (0, 0), operation="MULTIPLY")
        self.link(col, mul.inputs[0])
        self.link(comb.outputs[0], mul.inputs[1])
        return mul.outputs["Vector"]

    def roughness(self):
        r = self.info.get("roughness", 0.6)
        n = self.noise(30, (1, 1, 4 if self.preset in WOODY else 1), 3.0, (-1100, 0))
        val = self.math("ADD", r - 0.08, self.math("MULTIPLY", n, 0.16, (-800, 0)), (-600, 0), clamp=True)
        if self.preset in METALS:
            val = self.math("SUBTRACT", val, self.math("MULTIPLY", self.edge_mask(), 0.25, (-600, -300)), (-400, 0), clamp=True)
        return val

    def metalness(self):
        return self.info.get("metallic", 0.0)


def _emit(nt, value, loc=(200, 0)):
    for n in [n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"]:
        nt.nodes.remove(n)
    em = _n(nt, "ShaderNodeEmission", loc)
    out = _n(nt, "ShaderNodeOutputMaterial", (loc[0] + 250, loc[1]))
    if isinstance(value, (int, float)):
        em.inputs["Color"].default_value = (value, value, value, 1)
    elif isinstance(value, tuple):
        em.inputs["Color"].default_value = value
    else:
        nt.links.new(value, em.inputs["Color"])
    nt.links.new(em.outputs[0], out.inputs["Surface"])


def _normal_shader(nt, normal_socket):
    for n in [n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"]:
        nt.nodes.remove(n)
    bsdf = _n(nt, "ShaderNodeBsdfDiffuse", (200, -300))
    out = _n(nt, "ShaderNodeOutputMaterial", (450, -300))
    if normal_socket is not None:
        nt.links.new(normal_socket, bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])


def _target(nt, image):
    for n in [n for n in nt.nodes if n.type == "TEX_IMAGE" and n.label == "AF_TARGET"]:
        nt.nodes.remove(n)
    node = _n(nt, "ShaderNodeTexImage", (600, 400), label="AF_TARGET")
    node.image = image
    for n in nt.nodes:
        n.select = False
    node.select = True
    nt.nodes.active = node


def setup_cycles(samples: int, device: str = "CPU"):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    if device == "GPU":
        try:
            prefs = bpy.context.preferences.addons["cycles"].preferences
            for kind in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
                try:
                    prefs.compute_device_type = kind
                except TypeError:
                    continue
                prefs.get_devices()
                devs = [d for d in prefs.devices if d.type == kind]
                if devs:
                    for d in prefs.devices:
                        d.use = d.type == kind
                    scene.cycles.device = "GPU"
                    break
        except Exception:  # noqa: BLE001 — fall back to CPU
            scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = False
    scene.render.bake.margin = 6
    scene.render.bake.use_clear = True
    return scene.cycles.device


def bake_textures(obj, material_info: dict, look: dict, out_dir: str, resolution: int, samples: int, device: str = "CPU", log=print) -> dict:
    """Bake color/roughness/metalness/normal for all materials of `obj` into one texture set. Returns file names + timings."""
    os.makedirs(out_dir, exist_ok=True)
    used_device = setup_cycles(samples, device)
    dims = obj.dimensions
    size = max(dims.x, dims.y, dims.z)
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    originals = list(obj.data.materials)
    work = []
    for m in originals:
        info = material_info.get(m.name, {})
        wm = m.copy()
        wm.name = m.name + "_bake"
        wm.use_nodes = True
        for n in list(wm.node_tree.nodes):
            wm.node_tree.nodes.remove(n)
        work.append((m, wm, info))
    for i, (_, wm, _) in enumerate(work):
        obj.data.materials[i] = wm

    images = {}
    timings = {}
    passes = [("color", "sRGB", "EMIT"), ("roughness", "Non-Color", "EMIT"), ("metalness", "Non-Color", "EMIT")]
    if look["bevel_normals"]:
        passes.append(("normal", "Non-Color", "NORMAL"))
    for name, cs, bake_type in passes:
        img = bpy.data.images.new(f"AF_{name}", resolution, resolution, alpha=False, float_buffer=False)
        img.colorspace_settings.name = cs
        if name == "normal":
            img.generated_color = (0.5, 0.5, 1.0, 1.0)
        for _, wm, info in work:
            nt = wm.node_tree
            for n in list(nt.nodes):
                nt.nodes.remove(n)
            ld = LookDev(wm, info, look, size)
            if name == "color":
                _emit(nt, ld.color())
            elif name == "roughness":
                _emit(nt, ld.roughness())
            elif name == "metalness":
                _emit(nt, ld.metalness())
            else:
                _normal_shader(nt, ld.bev_n)
            _target(nt, img)
        t = time.time()
        scene = bpy.context.scene
        scene.cycles.samples = 1 if name == "metalness" else samples
        kwargs = {"type": bake_type, "margin": 6, "use_clear": True}
        if bake_type == "NORMAL":
            kwargs.update(normal_space="TANGENT")
        bpy.ops.object.bake(**kwargs)
        timings[name] = round(time.time() - t, 2)
        path = os.path.join(out_dir, f"{name}.png")
        img.filepath_raw = path
        img.file_format = "PNG"
        img.save()
        images[name] = img
        log(f"Baked {name} {resolution}px in {timings[name]} s ({used_device})")

    # final image-based materials (keep each material's alpha/transmission/emission)
    for i, (orig, wm, info) in enumerate(work):
        fm = bpy.data.materials.new(orig.name)
        fm.use_nodes = True
        nt = fm.node_tree
        bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        obsdf = next((n for n in orig.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        for sock in ("Alpha", "Transmission Weight", "Emission Color", "Emission Strength", "IOR"):
            if obsdf and sock in obsdf.inputs and sock in bsdf.inputs:
                bsdf.inputs[sock].default_value = obsdf.inputs[sock].default_value
        uvmap = _n(nt, "ShaderNodeUVMap", (-900, 0))
        for key, sock, cs, loc in (("color", "Base Color", "sRGB", (-500, 300)), ("roughness", "Roughness", "Non-Color", (-500, 0)), ("metalness", "Metallic", "Non-Color", (-500, -250))):
            tex = _n(nt, "ShaderNodeTexImage", loc)
            tex.image = images[key]
            nt.links.new(uvmap.outputs["UV"], tex.inputs["Vector"])
            if key == "color":
                nt.links.new(tex.outputs["Color"], bsdf.inputs[sock])
            else:
                sep = _n(nt, "ShaderNodeSeparateColor", (loc[0] + 250, loc[1]))
                nt.links.new(tex.outputs["Color"], sep.inputs[0])
                nt.links.new(sep.outputs[0], bsdf.inputs[sock])
        if "normal" in images:
            tex = _n(nt, "ShaderNodeTexImage", (-500, -550))
            tex.image = images["normal"]
            nt.links.new(uvmap.outputs["UV"], tex.inputs["Vector"])
            nm = _n(nt, "ShaderNodeNormalMap", (-200, -550))
            nt.links.new(tex.outputs["Color"], nm.inputs["Color"])
            nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
        for attr in ("surface_render_method", "blend_method"):
            if hasattr(orig, attr) and hasattr(fm, attr):
                try:
                    setattr(fm, attr, getattr(orig, attr))
                except (TypeError, ValueError, AttributeError):
                    pass
        fm.diffuse_color = orig.diffuse_color
        obj.data.materials[i] = fm
        bpy.data.materials.remove(wm)
        bpy.data.materials.remove(orig)
        fm.name = fm.name.replace(".001", "")

    return {"files": {k: f"textures/{k}.png" for k in images}, "resolution": resolution, "samples": samples, "device": used_device, "timings_s": timings}
