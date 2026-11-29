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

## Milestone 3 — Functional AI asset generation ✅ (first real AI asset verified)
- ✅ Provider adapters behind one interface: Claude Code CLI, Antigravity CLI (Gemini), OpenAI Codex CLI, Gemini CLI (legacy), OpenRouter (DPAPI-encrypted key), Ollama — see PROVIDERS.md
- ✅ Real AI end-to-end: an Antigravity-planned lantern (25 parts) built at 15/15 checks. Claude Code still needs a re-login; Codex, Gemini, OpenRouter and Ollama are tested with mocks against their documented interfaces
- ⬜ Image-generation providers (concept stage), per-stage provider selection
- ✅ Skill library: 12 skills (manifest + Markdown), relevance retrieval, UI preview
- ✅ AI planner producing validated model plans for any prop category (validator-feedback retries, cancel, timeout)
- ✅ Interactive viewport loads generated GLB; assets saved locally; GLB/FBX export

## Milestones 4–10 ⬜
Style library & references · multi-angle QA, AI visual review & repair · versions, reskins, batch · workflow builder & agents ·
knowledge base · Roblox Studio plugin · production polish / installer.
