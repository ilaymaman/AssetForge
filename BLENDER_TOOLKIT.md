# Blender toolkit (`engine/blender_toolkit/afk`)

The toolkit runs **inside Blender**. Planners (rule-based or AI) never write Blender code. They produce a **model plan**, which is JSON data, and the toolkit builds it.

| Module | Purpose |
|---|---|
| `registry.py` | **Contract.** Every op, its typed parameters with ranges and defaults, material presets, limits, and `validate_plan()`. It is pure Python and shared by the engine (`assetforge_engine/ops.py`) and Blender. |
| `components.py` | bmesh implementations of every op. Each returns a bmesh in local space. Faces tagged `accent` get the part's `accent_material`. |
| `builder.py` | Validates the plan again, creates materials from presets, applies transforms, mirrors and linear/radial arrays, and merges everything into one mesh. |
| `geometry.py` | Shading (flat, or smooth with sharp edges by angle), pivot to bottom-center, join and merge helpers. |
| `materials.py` | Principled BSDF materials that are glTF-compatible (base color, roughness, metallic, emission, alpha, transmission). |
| `uv.py` | Smart UV Project, with a deterministic box projection as fallback. |
| `validate.py` | Deterministic technical checks (topology, normals, UVs, materials, budgets, pivot, transforms) and the score formula. |
| `bake.py` | Cycles texture baking. Per material preset it builds a look-dev shader: wood grain, edge wear and highlights (Bevel-node edge mask), cavity ambient occlusion, a stylized vertical gradient, and rounded-edge normals from the Bevel node. These are baked into one shared set (color with AO multiplied in, roughness, metalness, tangent-space normal), and the materials are swapped to image-based Principled BSDFs. |
| `output.py` | EEVEE studio renders (key/fill/rim area lights) from five angles plus a wireframe render, falling back to Workbench if needed. Also GLB/FBX/BLEND export and GLB re-import verification. |
| `run_job.py` | Entry point. Prints `AF_STAGE` / `AF_LOG` lines that become real progress events. |

## Ops (29)
**Primitives:** box (bevel, taper), cylinder/cone, sphere, torus, lathe (radius/z profile), prism (2D profile along X), loft (cross-sections to a tip), tube (sweep along a Catmull-Rom path).

**Procedural components:** plank_panel, curved_plank_lid, staves, metal_band, curved_band (arc or full hoop, with rivets), rivet (dome/hex/flat), hinge, lock_plate (shield/rect/round, keyhole, hasp), corner_bracket, chain, rope (multi-strand twist along a path), wrap (spiral grip), gem (brilliant/emerald/round), crystal_cluster, bottle (round/flask/tall/square), liquid (matches the bottle), blade (diamond section, fuller, point/clipped/rounded/leaf tips), axe_head (single or double), stud_grid, trim_frame.

See `registry.ops_reference()` or `GET /ops` for every parameter and range.

## Plan format
```json
{"materials": [{"id": "wood", "preset": "wood", "color": "#8b5a2b"}],
 "parts": [{"op": "plank_panel", "material": "wood", "params": {"width": 1.4, "height": 0.6, "planks": 3},
            "location": [0, -0.42, 0.3], "rotation": [0, 0, 0], "scale": [1, 1, 1],
            "mirror": ["y"], "array": {"type": "linear", "count": 2, "offset": [0, 0, 0.5]}, "accent_material": "dark"}]}
```
Units are meters. Z is up and the front faces -Y. Rotations are in degrees. Mirroring happens across the asset's origin planes.
Limits: 160 parts, 12 materials, 600 instances after arrays and mirrors.

## Tests
- `tests/test_registry.py`: every op's defaults validate and re-validate to the same result, and every template plan is valid.
- `tests/test_blender_ops.py`: builds every op in Blender at its defaults plus 6 random in-range parameter sets (196 builds), mirrored, and checks for degenerate faces and inconsistent normals.
- `engine/tools/matrix.py <out>`: builds all 25 template category × style combinations and prints their reports.

## LODs
After export, `output.export_lods()` makes a Decimate (collapse, triangulated) copy of the finished object for each ratio. The defaults are LOD1 = 50% and LOD2 = 25%. It exports each copy as `model_lod<n>.glb` and records `{level, ratio, triangles, file}` in `report.lods`. The source object is never modified, and materials, UVs and baked textures are kept. Assets under 500 triangles get no LODs. To switch LODs off, set `quality.lods = false`. Test: `tests/test_api.py::test_lod_exports`.
