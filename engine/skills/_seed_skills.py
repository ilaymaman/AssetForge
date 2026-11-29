"""Seeds the built-in skill library (manifest + SKILL.md per skill). Re-run to regenerate built-ins.

Usage: python skills/_seed_skills.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent

SKILLS = [
    ({"id": "plan-fundamentals", "name": "Model plan fundamentals", "version": "1.0.0",
      "description": "How to compose any prop from AssetForge toolkit ops: coordinates, scale, layering, materials.",
      "use_cases": ["any asset"], "categories": ["*"], "styles": ["*"], "stages": ["plan"], "tags": ["core"], "always": True,
      "toolkit_ops": ["box", "cylinder", "lathe", "prism", "loft", "tube", "plank_panel", "metal_band", "curved_band", "rivet"],
      "common_mistakes": ["Parts floating or intersecting the wrong way", "Everything one material", "Primitive-only blocky results"],
      "validation_criteria": ["Silhouette reads at thumbnail size", "Every part touches the assembly", "2-6 materials"]},
     """# Model plan fundamentals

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
"""),
    ({"id": "stylized-modeling", "name": "Stylized prop modeling", "version": "1.0.0",
      "description": "Chunky hand-crafted stylized props: exaggerated proportions, soft bevels, readable shapes.",
      "use_cases": ["fantasy props", "cartoon game assets"], "categories": ["*"], "styles": ["stylized"], "stages": ["plan"], "tags": ["style"],
      "toolkit_ops": ["plank_panel", "curved_plank_lid", "metal_band", "curved_band", "corner_bracket", "rivet"],
      "common_mistakes": ["Realistic thin proportions", "Sharp unbeveled edges", "Many tiny details that vanish at game distance"],
      "validation_criteria": ["Bevels visible at thumbnail size", "Exaggerated key features (thick bands, big lock)", "Slight irregularity (jitter) on wood"]},
     """# Stylized modeling

- Exaggerate: metal bands 1.2-1.6x thicker than real, locks and gems oversized, handles chunky. Proportions slightly squat and wide.
- Bevel everything (about 1-2 cm on a 1 m prop, 2 segments) so edges catch light. Never leave hard box corners on primary forms.
- Add hand-made irregularity: plank_panel `jitter` 0.2-0.3, varied plank counts, small rotations (2-4 degrees) on secondary parts.
- Few, large, readable details: 3-5 rivets per band, not 20. Gaps between planks about 1 cm.
- Warm saturated palette, strong value contrast between wood (mid) and metal (light gold or dark iron).
"""),
    ({"id": "low-poly-modeling", "name": "Low-poly modeling", "version": "1.0.0",
      "description": "Faceted low-poly props: minimal segments, flat shading, bold color blocks.",
      "use_cases": ["mobile games", "low-poly art style"], "categories": ["*"], "styles": ["lowpoly"], "stages": ["plan"], "tags": ["style"],
      "toolkit_ops": ["box", "cylinder", "lathe", "prism", "loft"],
      "common_mistakes": ["High segment counts", "Bevels (they add triangles and soften facets)", "Tiny details like rivets"],
      "validation_criteria": ["Round parts use 6-8 segments", "Under about 3000 triangles", "No bevels"]},
     """# Low-poly modeling

- Round parts: 6-8 segments (cylinders, lathes, bottles). Spheres: segments 8, rings 5.
- No bevels, no rivets, no rope; 1-3 planks per panel; arc_segments 1 on curved lids.
- The silhouette is read through big planar facets; color does the detailing: 3-5 flat, distinct colors.
- Budget: 300-2500 triangles for a hand prop or container.
"""),
    ({"id": "roblox-studded-modeling", "name": "Classic studded brick style", "version": "1.0.0",
      "description": "Blocky toy-brick look: boxy forms, studs on top surfaces, smooth plastic materials.",
      "use_cases": ["classic Roblox look"], "categories": ["*"], "styles": ["studded"], "stages": ["plan"], "tags": ["style", "roblox"],
      "toolkit_ops": ["box", "stud_grid", "cylinder"],
      "common_mistakes": ["Curved organic forms", "Wood/metal PBR materials", "Studs on vertical faces"],
      "validation_criteria": ["Flat lids/tops carry stud_grid", "All materials preset plastic", "Boxy silhouette"]},
     """# Studded brick style

- Replace curves with boxes where possible (flat lid instead of a curved one). Keep small bevels (3-5 mm) only.
- Put `stud_grid` on every upward-facing flat top: spacing about 0.2 x scale, radius 0.055, height 0.045, starting exactly at the top surface z.
- Every material uses preset `plastic` with saturated colors. Glass becomes semi-opaque plastic.
- Shading is flat; avoid tubes and ropes.
"""),
    ({"id": "realistic-modeling", "name": "Realistic prop modeling", "version": "1.0.0",
      "description": "Believable real-world proportions, thinner hardware, subtle bevels, physically based materials.",
      "use_cases": ["realistic games"], "categories": ["*"], "styles": ["realistic"], "stages": ["plan"], "tags": ["style"],
      "toolkit_ops": ["plank_panel", "rivet", "metal_band", "curved_band", "hinge"],
      "common_mistakes": ["Cartoon proportions", "Over-saturated colors", "Huge bevels"],
      "validation_criteria": ["Real-world dimensions", "Bevels 3-8 mm", "Muted palette, iron rather than gold unless asked"]},
     """# Realistic modeling

- Real dimensions: chest about 1.0 x 0.6 x 0.6 m, sword blade 0.8-1.0 m, barrel 0.9-1.1 m tall.
- Thin hardware: bands 1-1.5 cm thick, 5-7 cm wide; more, smaller rivets and nails (flat style).
- More planks (4-6) with low jitter (0.1); 32+ segments on round parts; subtle bevels 3-8 mm.
- Muted, desaturated colors; iron/steel unless the prompt asks for precious metals.
"""),
    ({"id": "simulator-modeling", "name": "Simulator game props", "version": "1.0.0",
      "description": "Bright oversized props for progression-based simulator games; readable at a glance, tier-friendly.",
      "use_cases": ["simulator games", "equipment tiers"], "categories": ["*"], "styles": ["simulator"], "stages": ["plan"], "tags": ["style", "roblox"],
      "toolkit_ops": ["curved_band", "gem", "crystal_cluster", "metal_band"],
      "common_mistakes": ["Muted colors", "Thin parts that disappear when scaled down", "Detail that does not survive tiny icons"],
      "validation_criteria": ["Chunky (1.3x proportions)", "Thick bevels (2+ cm)", "Saturated colors and a focal gem or glow"]},
     """# Simulator props

- 1.3x chunkier than stylized; very thick bevels (2-3 cm, 3 segments); bands about 1.6x normal.
- Always give one focal element: gem, glowing liquid, crystal cluster (emissive or gem preset).
- Saturated, high-contrast palettes so tiers (wood, iron, gold, diamond, emerald) are instantly distinguishable.
- Keep part counts modest; detail should read on a 64 px icon.
"""),
    ({"id": "treasure-chest-modeling", "name": "Treasure chest modeling", "version": "1.1.0",
      "description": "Strategy for chests, coffers and loot boxes: plank body, curved or flat lid, bands, lock, hinges.",
      "use_cases": ["treasure chest", "loot box", "coffer"], "categories": ["chest"], "styles": ["*"], "stages": ["plan"],
      "tags": ["container", "chest", "treasure", "loot", "coffer"],
      "toolkit_ops": ["plank_panel", "curved_plank_lid", "curved_band", "metal_band", "lock_plate", "hinge", "corner_bracket", "gem", "prism", "box"],
      "common_mistakes": ["Lid narrower than the body", "Bands floating off the curved lid", "Lock on the side or back", "Missing hinges"],
      "validation_criteria": ["Lid sits exactly on the body top", "Lid bands share the lid radius and height_ratio", "Lock centered front, hasp overlaps lid"]},
     """# Treasure chest

Body W x D x Hb (stylized about 1.4 x 0.9 x 0.6). t = plank thickness about 0.06.
1. Dark inner core box (W-0.08, D-0.08, Hb) plus a bottom slab.
2. Front plank_panel (width W, height Hb, planks 3) at y = -D/2 + t/2, mirror y. Side panels width D-2t rotated [0,0,90] at x = W/2 - t/2, mirror x.
3. Lid: `curved_plank_lid` length W, radius D/2, height_ratio 0.6-0.85, at z = Hb (+5 mm). Add a dark `prism` half-disc core behind it.
4. Lid bands: `curved_band` axis x, arc 180, radius D/2 + 2 mm, SAME height_ratio as the lid, at x = +/-0.3W (mirror x).
5. Body bands: `metal_band` rotated [0,90,0] at x = +/-0.3W, y = -D/2 - th/2, mirror [x, y]. Rim bands along the top edge.
6. `corner_bracket` at (-W/2, -D/2, 0) mirror [x, y].
7. `lock_plate` centered front at y = -D/2 - th - plate_thickness/2, top near Hb so the hasp crosses onto the lid; accent_material = dark.
8. `hinge` x2 on the back at z = Hb, rotated [0,0,180], mirror x. Optional gem above the lock (rotation [90,0,0]).
"""),
    ({"id": "container-props", "name": "Crates, barrels and boxes", "version": "1.0.0",
      "description": "Framed crates, stave barrels, boxes, casks and buckets.",
      "use_cases": ["crate", "barrel", "keg", "box", "cask", "bucket", "tub"], "categories": ["crate", "barrel", "container"], "styles": ["*"], "stages": ["plan"],
      "tags": ["container", "crate", "barrel", "box", "keg", "bucket", "cask"],
      "toolkit_ops": ["plank_panel", "staves", "curved_band", "box", "rivet", "stud_grid"],
      "common_mistakes": ["A single box for a crate", "Barrel hoops not following the bulge radius", "Frame same color as panels"],
      "validation_criteria": ["Crate frame (posts + rails) reads separately", "Hoop radius equals stave radius at that height", "Gaps show a dark core"]},
     """# Crates and barrels

**Crate (size S):** dark core box S-2t; plank_panel on each face (width/height S - 2f, frame f about 0.11S); 4 vertical posts (f x f x H, mirror [x,y]);
8 rails using mirror plus a linear array (offset z = H - f); diagonal braces rotated by atan2(H-2f, S-2f); nails = `rivet` style flat rotated [90,0,0].
Use a darker "frame" wood for posts and rails so the structure reads.

**Barrel (R, H, bulge b):** `staves` radius R, height H, bulge 0.12-0.18, 14-22 staves, gap 5-6 mm.
Stave outer radius at height z: r(z) = R * (1 - b + b * sin(pi * z / H)). Hoops: `curved_band` axis z, arc 360, radius r(z) - 2 mm at z = 0.1H, 0.32H, 0.68H, 0.9H.
Optional bung (small dark cylinder rotated [90,0,0]) on the front at mid height. Buckets: staves with bulge 0 and a `tube` handle arc.
"""),
    ({"id": "weapon-modeling", "name": "Melee weapon and tool modeling", "version": "1.0.0",
      "description": "Swords, daggers, axes, hammers, pickaxes and tools: grip, guard, head or blade, pommel.",
      "use_cases": ["sword", "dagger", "axe", "hammer", "pickaxe", "mace", "spear", "tool", "shovel"], "categories": ["sword", "axe", "hammer", "tool", "weapon"],
      "styles": ["*"], "stages": ["plan"], "tags": ["weapon", "sword", "axe", "hammer", "pickaxe", "tool", "blade", "handle", "dagger", "spear", "mace", "shovel"],
      "toolkit_ops": ["blade", "axe_head", "wrap", "cylinder", "loft", "gem", "sphere", "tube", "box"],
      "common_mistakes": ["Blade not starting at the guard top", "Grip too short for a hand (< 0.3 m on a one-handed sword)", "Handle and head not overlapping"],
      "validation_criteria": ["Stands vertically along +Z with pommel at z=0", "Handle about 30-40% of total length for tools", "Head overlaps the shaft"]},
     """# Melee weapons and tools

Build vertically along +Z, pommel or handle end at z = 0.
- **Sword:** pommel (sphere or gem) -> `wrap` grip (radius 0.035, length 0.35) -> guard as a `loft` of rectangular sections along X with ends curving up,
  plus sphere knobs (mirror x) -> `blade` (length 0.9-1.1, width 0.14-0.2, fuller true) starting exactly at the guard top. Optional gem in the guard (rotation [90,0,0], mirror y).
- **Axe / pickaxe / hammer:** shaft `cylinder` or slightly curved `tube` (radius 0.03-0.045, length 0.8-1.1) with a `wrap` grip near the bottom.
  Axe: `axe_head` near the top, eye on the shaft (z about 0.9 x length), double true for battle axes. Pickaxe: a curved `tube` with radius_end small
  crossing the shaft top, or two `blade` spikes rotated +/-90 degrees. Hammer: beveled `box` head. Add a metal collar (`cylinder`) where head meets shaft.
- Roblox tools are held at the grip: total length 1-1.6 m at scale 1.
"""),
    ({"id": "potion-and-glass", "name": "Potions, bottles and glass", "version": "1.0.0",
      "description": "Bottles, flasks, vials and jars with liquid, corks and rope.",
      "use_cases": ["potion", "flask", "bottle", "vial", "jar", "elixir"], "categories": ["potion", "bottle"], "styles": ["*"], "stages": ["plan"],
      "tags": ["potion", "glass", "bottle", "liquid", "flask", "jar", "vial", "elixir"],
      "toolkit_ops": ["bottle", "liquid", "cylinder", "rope", "gem", "lathe"],
      "common_mistakes": ["Liquid params not matching the bottle (pokes through glass)", "Opaque glass", "Cork floating above the neck"],
      "validation_criteria": ["liquid uses the same shape/body_radius/body_height as bottle", "glass preset", "cork overlaps the neck top"]},
     """# Potions and glass

- `bottle` shapes: round (classic potion), flask (conical), tall (vial), square. Body radius 0.3-0.4, body height 0.6-0.8, neck radius about 0.1, neck height about 0.24.
- `liquid` with IDENTICAL shape/body_radius/body_height, fill 0.5-0.75, inset 0.02, so it sits inside the glass. Liquid preset with emission for magic potions.
- Cork: `cylinder` radius neck x 0.95, radius_top neck x 1.15, depth 0.15, centered at z = body_height + neck_height + 0.035.
- Rope around the neck: `rope` with about 10 points on a circle of radius neck + 0.012, closed true, at z = body_height + 0.45 x neck_height.
- Optional label: thin `box` on the front; magical variants can use a `gem` or `crystal_cluster` stopper.
"""),
    ({"id": "roblox-optimization", "name": "Roblox mesh optimization", "version": "1.0.0",
      "description": "Keeping assets inside Roblox mesh limits and performant.",
      "use_cases": ["Roblox export"], "categories": ["*"], "styles": ["*"], "stages": ["plan", "qa"], "targets": ["Roblox"], "tags": ["roblox", "optimization"],
      "toolkit_ops": [],
      "common_mistakes": ["Tens of thousands of triangles on a hand prop", "Hundreds of tiny parts", "High segment counts on small cylinders"],
      "validation_criteria": ["At most 20,000 triangles per MeshPart", "Small parts use at most 12 segments"]},
     """# Roblox optimization

- Hard limit: 20,000 triangles per imported mesh. Target the style budget (lowpoly 3k, studded 12k, simulator 15k, stylized 20k).
- Small parts (rivets, knobs, cork) use 6-12 segments; only the main silhouette deserves 24-32.
- Prefer arrays/mirrors of a few well-made parts over many unique parts. Keep tiny hardware under about 60 instances.
"""),
    ({"id": "wood-and-metal-materials", "name": "Wood and metal material choices", "version": "1.0.0",
      "description": "Palettes and material presets for wooden props with metal hardware.",
      "use_cases": ["wood", "metal", "iron", "gold", "materials"], "categories": ["chest", "crate", "barrel", "container", "furniture"], "styles": ["*"],
      "stages": ["plan", "texture"], "tags": ["wood", "metal", "material", "iron", "gold", "wooden"],
      "toolkit_ops": [],
      "common_mistakes": ["Wood and metal with the same value", "Pure black metal", "Gold that looks like yellow plastic"],
      "validation_criteria": ["Clear value contrast between wood and hardware", "Cores darker than surfaces"]},
     """# Wood and metal

- Wood: warm browns (#8b5a2b mid, #5c3a1e dark oak, #b07a45 light). Core/inset = same hue at about 45% lightness.
- Iron: #5f646b-#7a7f86 (preset iron). Gold: #d4a72c-#f2c14e (preset gold). Bronze: #b0793a.
- Keep a value gap: dark wood with bright gold, or light wood with dark iron. Keyholes/insets: near-black accent (#1c1410).
- Painted wood (painted_wood preset) for colored props: saturated color plus gold or iron trim.
"""),
]

if __name__ == "__main__":
    for manifest, doc in SKILLS:
        d = ROOT / manifest["id"]
        d.mkdir(exist_ok=True)
        (d / "skill.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        (d / "SKILL.md").write_text(doc, encoding="utf-8")
    print(f"wrote {len(SKILLS)} skills")
