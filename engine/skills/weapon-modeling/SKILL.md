# Melee weapons and tools

Build vertically along +Z, pommel or handle end at z = 0.
- **Sword:** pommel (sphere or gem) -> `wrap` grip (radius 0.035, length 0.35) -> guard as a `loft` of rectangular sections along X with ends curving up,
  plus sphere knobs (mirror x) -> `blade` (length 0.9-1.1, width 0.14-0.2, fuller true) starting exactly at the guard top. Optional gem in the guard (rotation [90,0,0], mirror y).
- **Axe / pickaxe / hammer:** shaft `cylinder` or slightly curved `tube` (radius 0.03-0.045, length 0.8-1.1) with a `wrap` grip near the bottom.
  Axe: `axe_head` near the top, eye on the shaft (z about 0.9 x length), double true for battle axes. Pickaxe: a curved `tube` with radius_end small
  crossing the shaft top, or two `blade` spikes rotated +/-90 degrees. Hammer: beveled `box` head. Add a metal collar (`cylinder`) where head meets shaft.
- Roblox tools are held at the grip: total length 1-1.6 m at scale 1.
