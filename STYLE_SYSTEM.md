# Style system (spec §9)

The style system lives in `engine/assetforge_engine/styles.py`. The built-in styles are in `engine/styles/<id>/style.json` plus `references/*.png`. Custom styles are kept in `<data>/styles/`.

## Built-in styles (10)

The ten styles are Stylized, Low Poly, Studded (Roblox brick), Realistic, Simulator, Cartoon, Stylized Realism, Sci-Fi, Hand-Painted and Voxel.

A style changes geometry and materials, not just colours. In `planner.py`:

- **`STYLE_PARAMS`** sets bevel size and segments, flat or smooth shading, round-part resolution, studs, rivets, plank count, band scale, lid ratio, proportion jitter, chunkiness, saturation and triangle budget.
- **Voxel** rebuilds the mesh on a voxel grid.
- **`STYLE_LOOK`** sets the bake look: edge wear, edge highlights, gradients, AO, grain scale and posterised hand-painted ramps.
- **`ai.STYLE_BRIEF`** gives the AI planner a short art brief for each style.

Each built-in style has structured metadata in `_definitions.py`: shape language, silhouette, proportions, bevels, materials, textures, palette, do's and don'ts, common mistakes, budgets and suitable categories. Each also has five original CC0 reference renders (chest, crate, barrel, sword and potion). `engine/tools/build_style_library.py` renders these with AssetForge's own toolkit.

## Custom styles

- **Create:** Styles → New. A custom style copies a base style, which keeps driving the toolkit parameters. It then gets its own art direction, palette (up to 12 hex colours), triangle budget, texture resolution and *strength* (0–1).
- **References:** upload images up to 15 MB each. Each one gets a category and tags.
- **AI analysis:** the Art Director agent looks at the reference images and extracts shape language, silhouette, proportions, bevels, materials, textures, palette and do's and don'ts. You can apply the result, and its values come back clamped and validated.
- **Import/export:** a style travels as an `.afstyle.zip` containing `style.json` and its references. Zip paths are checked on import.
- **Compare:** the Styles page compares two styles field by field and shows their references side by side.

## How a style reaches a generation

1. The rule-based planner uses the base style's parameters. The custom palette replaces the template colours (`palette_override`).
2. The AI planner gets three things. The first is the style's art direction (`styles.art_direction`). The second is the category-matched reference images: `select_references` picks up to 3, and user uploads come first. The third is the project palette and art direction, which are isolated per project.
3. The AI reviewer gets the same references and judges how consistent the asset is with the style.

Tests: `engine/tests/test_styles.py`. Acceptance Test 3 checks style differentiation and Test 4 checks a custom style (`docs/acceptance/REPORT.md`).
