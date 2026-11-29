# Crates and barrels

**Crate (size S):** dark core box S-2t; plank_panel on each face (width/height S - 2f, frame f about 0.11S); 4 vertical posts (f x f x H, mirror [x,y]);
8 rails using mirror plus a linear array (offset z = H - f); diagonal braces rotated by atan2(H-2f, S-2f); nails = `rivet` style flat rotated [90,0,0].
Use a darker "frame" wood for posts and rails so the structure reads.

**Barrel (R, H, bulge b):** `staves` radius R, height H, bulge 0.12-0.18, 14-22 staves, gap 5-6 mm.
Stave outer radius at height z: r(z) = R * (1 - b + b * sin(pi * z / H)). Hoops: `curved_band` axis z, arc 360, radius r(z) - 2 mm at z = 0.1H, 0.32H, 0.68H, 0.9H.
Optional bung (small dark cylinder rotated [90,0,0]) on the front at mid height. Buckets: staves with bulge 0 and a `tube` handle arc.
