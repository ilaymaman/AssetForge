"""Material utilities (Principled BSDF, glTF-compatible)."""
from __future__ import annotations

import bpy


def hex_rgba(hex_color: str, alpha: float = 1.0):
    h = hex_color.lstrip("#")
    srgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb]
    return (*lin, alpha)


def _set(bsdf, names, value):
    for n in names if isinstance(names, (list, tuple)) else [names]:
        sock = bsdf.inputs.get(n)
        if sock is not None:
            sock.default_value = value
            return True
    return False


def make(name: str, color: str, roughness: float = 0.6, metallic: float = 0.0, emission: str | None = None,
         emission_strength: float = 0.0, alpha: float = 1.0, transmission: float = 0.0):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    rgba = hex_rgba(color)
    _set(bsdf, "Base Color", rgba)
    _set(bsdf, "Roughness", roughness)
    _set(bsdf, "Metallic", metallic)
    _set(bsdf, "Alpha", alpha)
    _set(bsdf, ["Transmission Weight", "Transmission"], transmission)
    if emission:
        _set(bsdf, ["Emission Color", "Emission"], hex_rgba(emission))
        _set(bsdf, "Emission Strength", emission_strength)
    mat.diffuse_color = rgba[:3] + (alpha,)  # viewport / workbench color
    mat.roughness = roughness
    mat.metallic = metallic
    if alpha < 1.0:
        for attr, val in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND")):
            if hasattr(mat, attr):
                try:
                    setattr(mat, attr, val)
                except (TypeError, ValueError):
                    pass
    return mat


def wood(name, color, style):
    return make(name, color, roughness=min(1.0, style["roughness"] + 0.15), metallic=0.0)


def metal(name, color, style):
    realistic = style.get("circle", 0) >= 40
    return make(name, color, roughness=0.32 if realistic else 0.38, metallic=1.0 if realistic else 0.85)


def plastic(name, color, style):
    return make(name, color, roughness=style["roughness"], metallic=0.0)


def glass(name, color):
    return make(name, color, roughness=0.05, metallic=0.0, alpha=0.35, transmission=1.0)


def emissive(name, color, strength=1.5):
    return make(name, color, roughness=0.3, emission=color, emission_strength=strength)


def gemstone(name, color):
    return make(name, color, roughness=0.08, metallic=0.1, emission=color, emission_strength=0.4)
