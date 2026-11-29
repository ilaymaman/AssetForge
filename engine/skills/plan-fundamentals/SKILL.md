# Model plan fundamentals

**Space:** meters, Z up, the asset FRONT faces -Y. Build standing on z = 0; the engine re-centers the pivot to bottom-center.
Typical prop size 0.5-2 m. Keep every part touching or slightly embedded in its neighbour (2-5 mm overlap). No floating parts.

**Build in layers (this is what separates a game-ready prop from a blockout):**
1. *Primary forms*: the silhouette (body, lid, blade, bottle). Prefer purpose-built components (plank_panel, staves, bottle, blade) over plain boxes.
2. *Secondary forms*: trims, bands, frames, handles, guards. They sit slightly proud of the surface (offset by half their thickness).
3. *Tertiary detail*: rivets, hinges, keyholes, studs, gems, rope. Small and repeated. Use `array` and `mirror` instead of listing copies.

**Hidden core trick:** behind planks with gaps add a slightly smaller box/prism in a darker shade of the wood so gaps read as depth, not holes.

**Materials:** declare 2-6 materials with ids, presets and hex colors. Use a darker shade of the main color for cores/insets and an
`accent_material` for keyholes. Presets: wood, painted_wood, metal, gold, iron, plastic, stone, glass, liquid, gem, leather, fabric, emissive, rubber.

**Transforms:** `location` [x,y,z], `rotation` degrees XYZ, `scale` [x,y,z]. `mirror: ["x"]` duplicates across the plane x = 0 of the asset,
so model the left/front instance and mirror it. `array: {"type":"linear","count":n,"offset":[dx,dy,dz]}` or `{"type":"radial","count":n,"axis":"z","arc":360}`.

**Orientation helpers:** to point a part's local +Z toward the front (-Y) use rotation [90,0,0]. metal_band runs along X; rotate [0,90,0] for a
vertical strap. plank_panel lies in XZ facing -Y; rotate [0,0,90] for a side panel and [90,0,0] to lie flat as a top.

```json
{"op": "metal_band", "material": "iron", "params": {"length": 0.58, "width": 0.08, "thickness": 0.016, "rivets": 3},
 "location": [0.42, -0.458, 0.3], "rotation": [0, 90, 0], "mirror": ["x", "y"]}
```
