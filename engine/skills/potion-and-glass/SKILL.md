# Potions and glass

- `bottle` shapes: round (classic potion), flask (conical), tall (vial), square. Body radius 0.3-0.4, body height 0.6-0.8, neck radius about 0.1, neck height about 0.24.
- `liquid` with IDENTICAL shape/body_radius/body_height, fill 0.5-0.75, inset 0.02, so it sits inside the glass. Liquid preset with emission for magic potions.
- Cork: `cylinder` radius neck x 0.95, radius_top neck x 1.15, depth 0.15, centered at z = body_height + neck_height + 0.035.
- Rope around the neck: `rope` with about 10 points on a circle of radius neck + 0.012, closed true, at z = body_height + 0.45 x neck_height.
- Optional label: thin `box` on the front; magical variants can use a `gem` or `crystal_cluster` stopper.
