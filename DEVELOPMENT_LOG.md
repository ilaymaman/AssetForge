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

## 2026-11-29/30 — Milestones 5–9 (see commits 4e6e504, ee85606, 6e4b348, 9bd4a5f, 65921a3)
- **M5/6:** AI visual review of the real renders, a bounded repair loop that keeps every version, modify-by-words, geometry-locked reskins verified by hashes, batch generation, and enforced asset constraints. A real AI review found a wood-grain direction bug, and the fix is per-face grain direction.
- **M1 gap:** the Electron shell (sandboxed renderer, `app://` with CSP, per-launch engine token, 13-check smoke test).
- **M4/7:** 10 styles with 50 original reference renders, custom styles with AI analysis, a workflow engine (23 node types, 15 templates, React Flow builder), configurable agents, and an editable versioned skill library.
- **M8:** knowledge base with project isolation, feedback proposals that are used only after you accept them, promotion to skills, and Obsidian sync.
- **M9:** Roblox Studio plugin (Luau/Rojo; selene, luau-lsp and rojo build pass), scoped pairing tokens, stud-scale mesh/texture payloads, and approval-gated Open Cloud uploads. It has **not** been run inside Studio yet because the agent had no Studio access.

## 2026-11-30 — Milestone 10: production polish
- **Recovery:** an Electron watchdog restarts a crashed engine (3 tries in 2 minutes). The smoke test kills the engine and checks that it comes back. Failed jobs can be retried through `POST /jobs/{id}/retry`, which keeps the original job. Graceful shutdown joins the worker threads before closing the database. A test exposed the race where a job wrote to the database after it had closed.
- **Installation:** first-run runtime setup in the UI creates a venv in the profile and pip-installs the runtime requirements once the user clicks. The electron-builder NSIS installer `AssetForge-AI-Setup-0.1.0.exe` is 127 MB and unsigned. The clean-install test on the packaged app passes 12/12: setup, engine start, diagnostics, first asset, and the data location.
- **Diagnostics:** an engine `/diagnostics` endpoint and a Settings panel. The first run caught a Windows bug in the writability probe (a file was deleted while still open), which is now fixed with a regression test.
- **Agents:** action permissions are now enforced. Previously they were only stored.
- **UI:**
  - Fixed grid overflow at phone width.
  - Fixed a stale "AI planning not wired yet" status on the Dashboard.
  - Added global `:focus-visible` rings and `MotionConfig reducedMotion="user"`.
  - Added a Retry button on failed jobs.
  - Code-splitting the heavy pages is started; the rebuild still needs verifying.
- **Acceptance runner (`engine/tools/acceptance.py`, Claude Code as the AI provider):**
  - 15 pass, 1 partial (11, Roblox in Studio) and 2 fail.
  - Test 8 compared reskins against v1 after Test 7 had added v2. The script is fixed to use the current version; a rerun is pending.
  - Test 13 hit Claude Code's 5-hour usage limit and needs a rerun.
- **UI evidence:** `apps/desktop/tests/screens.mjs` passes its 12 viewport and page checks.
- **Docs:** new ARCHITECTURE, USER_GUIDE, TESTING, STYLE_SYSTEM, WORKFLOW_SYSTEM and AGENTS docs. README, ROADMAP, SECURITY, PROVIDERS, SKILL_SYSTEM and CLAUDE.md were rewritten or updated.
- **Teaser video:** a 49 s Remotion teaser in `marketing/teaser`, built from real screenshots and GLBs.
- **Top bar fix (reported by the user):** the provider, style and export selectors were cut off and couldn't be used.
  - Cause: the unlayered `.panel` CSS (`position: relative`) overrode Tailwind's `absolute`, so every dropdown list was laid out in flow. That stretched the trigger, and the header centred it off-screen. Toolbar popovers and the camera menu had the same bug.
  - Fix: component classes now live in `@layer components`.
  - The selectors show full labels at xl and above, compact icons from md to xl, and sit in the mobile drawer (opening upwards) below md. Lists scroll.
  - Checked at 1600, 1280, 1100, 900 and 390 px: nothing clipped and no overflow.
- **Performance:** the heavy pages are code-split, and idle prefetch loads the rest in the background. The main bundle went from 1.88 MB to 446 KB; the viewport chunk is 1.12 MB and React Flow is 267 KB. `AssetCard` moved out of `StudioPage`, so the Library doesn't pull in Three.js.
- **Final results:**
  - Engine: 139 passed.
  - Desktop smoke: 15/15. The library check now opens the Library page itself, because the app restores the last page.
  - Clean install on the packaged app: 12/12.
  - UI evidence: 12/12.
  - Acceptance: 17 PASS and 1 PARTIAL. Test 8 passes after the script fix. Test 13 passed with Antigravity: the triangle gate sent the asset to the repair branch, and the AI cut it from 6,192 to 1,876 triangles.
- **Still open:** run the Roblox plugin inside Studio by hand (Test 11), and code-sign the installer.

## 2026-11-30 — Fix: "Starting the engine…" overlay kept coming back (reported by the user)
- **Cause:** another engine already held port 8765. Here it was the dev engine I had started for UI checks.
  1. The desktop app's own engine couldn't bind the port and exited.
  2. The health check got a 200 from the *other* engine, so the app showed "ready".
  3. The watchdog then restarted the dead engine, which showed "starting" again.
- **Fix:**
  - The engine's `/health` now returns a `launch_id` (the first 16 hex characters of the SHA-256 of the per-launch token, never the token itself). The app accepts only its own engine.
  - At startup the app picks the first free port from 8765 upwards, and the CSP and bridge follow that port.
  - The smoke test and the new port-conflict test use isolated profiles, so they also run while the installed app is open.
- **Tests:**
  - New `tests/port-conflict.mjs`: 5/5, with an impostor server on the preferred port.
  - Smoke: 15/15.
  - Engine auth test: checks the launch id and that the token never leaks.

## 2026-11-30 — Test 11 verified in Roblox Studio
- The user installed the plugin, paired it ("Roblox Studio · Place1") and ran Library, **Insert preview** and **Show with R15 character** on a generated weapon. The user reports that it all works. Engine record: paired at 12:41:40, authenticated plugin requests until 12:43:02.
- The evidence is recorded in `docs/acceptance/manual.json` and the acceptance runner reads it. **Acceptance: 18/18 PASS.**
- Not yet exercised: an Open Cloud upload with a real API key.

- 2026-11-30: a real Open Cloud upload, approved by the user, succeeded: Roblox asset 136018971478541.

## 2026-11-30 — Polish: asset tags and LODs
- **Tag editor:** a Tags button on the asset toolbar adds and removes tags (normalised, at most 20, saved immediately). The Library search matches tags, and there's a tag filter.
- **LODs:** every asset of at least 500 triangles gets `model_lod1.glb` (50%) and `model_lod2.glb` (25%). These are Blender Decimate copies with their materials and UVs, downloadable from **More**. On the stylized chest that gives 6,160 → 3,080 → 1,540 triangles, and LOD2 is visually near-identical in a test render.

## 2026-11-30 — Auto-update
- Added `electron-updater` with a GitHub publish target, IPC `af:update-status/check/install` (all `trusted()`), preload methods, Settings → Updates panel and an app-wide "update ready" toast. "No published versions" is shown as up to date. Smoke 15/15; packaged app reached GitHub and reported status correctly.

## 2026-11-30 — Billing tab
- `billing.py` + migration 9 (`ai_usage`): every AI call goes through `AIPlanner._call`, which records provider-reported tokens and cost (failures included), attributed to the running job via a context variable. Codex now runs with `--json` to read token usage; OpenRouter requests `usage.include`; Claude Code usage/model are kept.
- API: `/billing/summary`, `/billing/generations`, `/billing/other`, `/jobs/{id}/usage`, `/assets/{id}/usage`.
- Studio: Settings → General / Billing tabs. Stacked daily chart by provider (validated categorical palette for the dark surface), per-provider small multiples on a shared scale, per-generation table with expandable calls, and AI usage on the asset's Report tab.
- Fixed during verification: stacked bar segments used raw values as flex-grow, which under-fills when they sum below 1; weights are now normalised.
- Tests: `tests/test_billing.py` (normalisation per provider, Codex JSON usage, failures recorded, per-day series, end-to-end job → asset usage).
