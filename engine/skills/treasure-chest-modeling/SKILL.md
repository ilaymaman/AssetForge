# Treasure chest

Body W x D x Hb (stylized about 1.4 x 0.9 x 0.6). t = plank thickness about 0.06.
1. Dark inner core box (W-0.08, D-0.08, Hb) plus a bottom slab.
2. Front plank_panel (width W, height Hb, planks 3) at y = -D/2 + t/2, mirror y. Side panels width D-2t rotated [0,0,90] at x = W/2 - t/2, mirror x.
3. Lid: `curved_plank_lid` length W, radius D/2, height_ratio 0.6-0.85, at z = Hb (+5 mm). Add a dark `prism` half-disc core behind it.
4. Lid bands: `curved_band` axis x, arc 180, radius D/2 + 2 mm, SAME height_ratio as the lid, at x = +/-0.3W (mirror x).
5. Body bands: `metal_band` rotated [0,90,0] at x = +/-0.3W, y = -D/2 - th/2, mirror [x, y]. Rim bands along the top edge.
6. `corner_bracket` at (-W/2, -D/2, 0) mirror [x, y].
7. `lock_plate` centered front at y = -D/2 - th - plate_thickness/2, top near Hb so the hasp crosses onto the lid; accent_material = dark.
8. `hinge` x2 on the back at z = Hb, rotated [0,0,180], mirror x. Optional gem above the lock (rotation [90,0,0]).
