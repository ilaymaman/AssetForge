# Development log

## 2026-11-29 — Session 1: UI, engine, toolkit, AI planner

**Studio UI (Milestone 1).** Built the React/Vite/Tailwind/R3F Studio to match the concept: animations, responsive layout, and seven pages.
Verified in the browser at 375, 768, 1280 and 1586 px widths.

**Engine (Milestones 1–2).**
- FastAPI on 127.0.0.1:8765 with SQLite. Migration 1 holds jobs, assets and settings; migration 2 adds job provider and meta columns.
- WebSocket events, a persistent queue, crash recovery, and Blender detection (found 4.1 and 5.3, using 5.3.0).

**Toolkit v1 → v2.** v1 templates were thin primitive assemblies and the results looked plain, which the user rightly called out.
v2 adds an op registry with 29 validated, parameterized ops (procedural planks, curved plank lids, staves, bands, rivets, hinges, locks, brackets, chains, ropes, wraps, gems, crystals, bottles, liquids, blades and axe heads). It also adds a plan builder with mirrors and arrays, and rebuilds the 5 templates as component plans.

Evidence:
- Smoke test: 196/196 op builds healthy, after fixing two real bugs it found (a closed tube with 2 points, and a clipped blade whose cross-section crossed itself).
- Template matrix: all 25 category × style builds succeed in about 1.2 s each, at 270–7,300 triangles, scoring 13–14 of 14 checks. The only warnings are coincident vertices where parts touch.

**Skill system and AI planner (Milestone 3).** Added 12 skills with relevance retrieval, and a Claude Code CLI adapter using structured output, with tools disabled and validator-feedback retries.
- Tested with a fake provider: the retry path, giving up after the attempt limit, auth failure reported to the UI, cancel during planning, and an AI plan building into a real asset in Blender.
- The real CLI call reached the service but failed with "OAuth session expired". That error is surfaced in the UI as a toast with sign-in instructions.
- **The real Claude end-to-end plan is untested until the user signs in again.**

**Tests:** 83 engine tests (pytest). The frontend type-checks and builds.

## 2026-11-29 — Session 1 (cont.): texture baking and multi-angle renders

- **Baking:** `afk/bake.py` bakes the look-dev shaders described in BLENDER_TOOLKIT.md into a shared PBR set.
- **Renders:** `afk/output.render_views` renders lit EEVEE views from five angles plus a wireframe.
- **Quality modes** are passed per job, and the bake device (CPU/GPU) is an engine setting.
- **Timings on this PC** (stylized chest, 6.2k triangles):
  - Standard on CPU: bake 5.7 s, full job 8.4 s.
  - GPU: the color map drops from 3.3 s to 1.9 s once warm, but the very first GPU bake compiles kernels (~60 s, once).
- **Matrix:** all 25 category × style builds with bake and renders pass in 6.5-13 s each, scoring 14-15 of 15 checks. The only warnings are coincident vertices where parts touch.
- **Fixed along the way:** stale object references after the render cleanup (export crashed); washed-out renders (AgX replaced by Standard, lights softened); studded potion glass too opaque.
- **Tests:** 86 engine tests pass, including Standard mode producing maps and six renders, Fast mode skipping the bake, and the texture/render file whitelist.
- **UI:** a quality selector next to Generate; the Concept tab shows the render gallery and the Textures tab the baked maps; a bake-device setting.

## 2026-11-29 — Session 1 (cont.): more AI providers

- **Interface:** checked the official docs for the Codex CLI, Gemini CLI, OpenRouter and Ollama. The Gemini CLI docs say it was replaced by Antigravity CLI in June 2026, and `agy` 1.5.x is installed here, so it was added and probed locally. Its `-p` takes the prompt as a value, it ignores stdin, and `--mode plan` turns it into a coding planner, so the adapter uses a request file and no plan mode.
- **New adapters:** Codex, Antigravity, Gemini (legacy), OpenRouter and Ollama, plus a strict schema variant and `normalize_output`. OpenRouter keys are stored with DPAPI. New endpoints: `/providers`, `/providers/{id}` (configure), `/providers/{id}/models` and `/providers/{id}/test`.
- **First real AI asset:** Antigravity (default model) planned "a glowing fantasy lantern with an iron cage and a hanging ring" in 108 s. That gave 25 parts and 6 materials, valid on the first attempt. It built, baked and rendered in 11.4 s at 11,968 triangles, scoring 15/15.
- **Fixed:** `/providers` and `/system` took 7.7 s because of repeated `--version` spawns and Ollama probes. A TTL cache plus a warm-up at startup brought them to about 0.07 s.
- **Tests:** 101 pass. New: 16 provider tests covering each adapter's command or request against the docs, strict-schema compliance, DPAPI round-trip, keys never leaking, config validation and HTTP cancellation.
- **UI:** the Settings → AI Providers cards (status, model picker, key, URL, Test, Use); the top-bar dropdown lists all 7 providers with readiness dots.

## Next
1. Once the user re-authenticates, run real Claude plans across categories (lantern, pickaxe, shield, crystal, furniture) and tune the skills based on what goes wrong.
2. Milestone 1 gap: the Electron shell (contextIsolation, preload bridge, CSP, managed engine process, local auth token).
3. Milestone 5: AI visual review of the real renders, feeding plan repairs with versions.
