# Roblox optimization

- Hard limit: 20,000 triangles per imported mesh. Target the style budget (lowpoly 3k, studded 12k, simulator 15k, stylized 20k).
- Small parts (rivets, knobs, cork) use 6-12 segments; only the main silhouette deserves 24-32.
- Prefer arrays/mirrors of a few well-made parts over many unique parts. Keep tiny hardware under about 60 instances.
