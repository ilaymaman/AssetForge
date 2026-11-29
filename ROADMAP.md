# AssetForge AI — Roadmap & status

Status key: ✅ done & tested · 🟡 partial · ⬜ not started. Updated as work lands; see DEVELOPMENT_LOG.md for evidence.

## Milestone 1 — Application foundation 🟡
- ✅ React/TS/Vite/Tailwind Studio UI matching the concept; navigation; responsive; animations
- ✅ Python FastAPI engine, SQLite with versioned migrations, WebSocket events
- ✅ Blender detection (runs `--version` on candidates), provider detection, settings persist (UI: localStorage, engine: DB)
- ⬜ Electron desktop shell (context isolation, preload bridge, CSP, engine process management, local auth token)

## Milestone 2 — Original Blender toolkit foundation ✅ (foundation)
- ✅ Isolated background Blender execution (factory startup, minimal env, timeout, cancel/kill)
- ✅ Technical validation, Workbench rendering, GLB/FBX/BLEND export + GLB re-import check
- ✅ Structured modeling-operation interface (`afk/registry.py`): 29 ops, validated JSON plans, no generated code executed
- ✅ Procedural component library (196/196 smoke builds healthy): planks, curved plank lids, staves, bands, rivets, hinges, locks, brackets, chains, ropes, wraps, gems, crystals, bottles, liquids, blades, axe heads, studs, trims, tubes
- ✅ Category templates (chest, crate, barrel, sword, potion) rebuilt on components; 25/25 style builds pass
- ✅ Texture baking: color (AO multiplied in), roughness, metalness and normal maps, styled per style; PNGs plus embedded in the GLB
- ✅ Multi-angle EEVEE renders (three-quarter, front, side, back, top) plus wireframe; texture-map check in QA
- ✅ Quality modes: Fast (no bake), Standard (1024px), High (2048px, 64 samples); CPU or GPU bake device
- ⬜ Booleans, decimation, turntable renders, normal baking from high-poly

## Milestone 3 — Functional AI asset generation 🟡 (built; real-provider run blocked on CLI sign-in)
- 🟡 Claude Code CLI adapter (subscription auth, `--json-schema` structured output, tools disabled, bounded retries) — tested with a fake provider; real call blocked by expired CLI login
- ✅ Skill library: 12 skills (manifest + Markdown), relevance retrieval, UI preview
- 🟡 AI planner producing validated model plans for any prop category (validator-feedback retries, cancel, timeout)
- ✅ Interactive viewport loads generated GLB; assets saved locally; GLB/FBX export

## Milestones 4–10 ⬜
Style library & references · multi-angle QA, AI visual review & repair · versions, reskins, batch · workflow builder & agents ·
knowledge base · Roblox Studio plugin · production polish / installer.
