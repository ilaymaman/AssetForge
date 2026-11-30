# AssetForge AI — Roadmap and status

Status key: ✅ done and tested · 🟡 partial · ⬜ not started. DEVELOPMENT_LOG.md has the evidence, and `docs/acceptance/REPORT.md` has the end-to-end results.

## Milestone 1 — Application foundation ✅
- ✅ Studio UI matched to the concept: 8 pages, responsive down to 390 px, animated, reduced-motion aware, visible keyboard focus.
- ✅ FastAPI engine with SQLite (versioned migrations v1–v8) and WebSocket events.
- ✅ Blender and provider detection; settings persist.
- ✅ Electron shell:
  - context isolation, sandbox, CSP and a frozen preload bridge;
  - engine process management with a per-launch token;
  - first-run runtime setup and a crash watchdog.

## Milestone 2 — Blender toolkit ✅
- ✅ Isolated background Blender with timeout and cancel, plus a validated op registry (28 ops) and a procedural component library.
- ✅ Category templates, UVs, materials, Cycles PBR baking, EEVEE multi-angle renders, technical QA, and GLB/FBX/BLEND export with a re-import check.
- ✅ Quality modes (Fast / Standard / High) on CPU or GPU.
- ✅ Automatic LODs: LOD1 (50%) and LOD2 (25%) GLBs per asset, made with Blender Decimate (collapse) on a copy, keeping materials and UVs.
- ⬜ Booleans, turntables, and high-to-low-poly normal baking.

## Milestone 3 — AI asset generation ✅
- ✅ 7 planners behind one interface: Claude Code, Codex, Antigravity, Gemini (legacy), OpenRouter, Ollama and rule-based.
- ✅ Real AI plans verified with Antigravity and Claude Code; skill retrieval; validator-feedback retries.
- ⬜ Image-generation providers for the Concept stage, which reports "skipped" (never faked).

## Milestone 4 — Style library ✅
- ✅ 10 built-in styles with structured metadata and 50 original CC0 reference renders; voxel and hand-painted looks.
- ✅ Custom styles: editor, references, AI analysis, zip import/export, comparison.
- ✅ Reference-guided generation; project art direction.

## Milestone 5 — Visual QA and repair ✅
- ✅ AI review of the real renders (image input for each provider), a bounded review → repair loop, and a preserved version for every repair.

## Milestone 6 — Versions, reskins, batch ✅
- ✅ Modify with words, restore, duplicate, approve/reject with feedback.
- ✅ Geometry-locked reskins, verified by hashes.
- ✅ Batch generation, collections, enforced asset constraints.

## Milestone 7 — Workflows and agents ✅
- ✅ 23 typed node types, conditionals, bounded repair, human approval, 15 templates, React Flow builder with run history.
- ✅ Configurable agents, with enforced action permissions and activity logs.
- ✅ Editable, versioned skill library.

## Milestone 8 — Knowledge base ✅
- ✅ Project and global knowledge with isolation, versioning and rollback; relevance retrieval into plan and review prompts.
- ✅ Feedback learning: Knowledge Manager proposals, used only after you accept them; promotion to skills.
- ✅ Optional two-way Obsidian sync.

## Milestone 9 — Roblox Studio integration ✅
- ✅ Luau companion plugin: authenticated pairing, library, previews, versions, comparison, R15 scale and grip preview, insertion settings, manual-import guide.
- ✅ Roblox payloads (1 stud = 0.28 m, front −Z, bottom-centre pivot).
- ✅ Approval-gated Open Cloud Model uploads with operation polling and moderation state; DPAPI-encrypted key.
- ✅ Verified in Roblox Studio by the user (2026-11-30): pairing, library, preview insert, R15 grip preview. Real Open Cloud upload done (asset 136018971478541).

## Milestone 10 — Production polish ✅
- ✅ Windows installer (electron-builder NSIS, per-user), first-run Python runtime setup, clean-install test on the packaged app.
- ✅ Crash recovery: engine watchdog, interrupted-job recovery, job retry, graceful shutdown.
- ✅ Installation diagnostics (UI and API), accessibility pass, responsive overflow fixes.
- ✅ Acceptance runner for the 18 tests in spec §28: 18 of 18 pass (Test 11 confirmed in Studio by the user). Evidence is recorded, and there's a user guide and system docs.
- ✅ Top-bar selectors usable at every width; heavy pages code-split (main bundle 1.88 MB → 446 KB).
- ⬜ Code signing for the installer; auto-update.

## Next
1. Exercise an Open Cloud upload with a real API key, then insert the uploaded asset in Studio.
2. An image-generation provider for the Concept stage.
3. Toolkit: booleans.

## Auto-update (done 2026-11-30)
- `electron-updater` checks GitHub Releases (`ilaymaman/AssetForge`) 10 s after launch and every 6 h, downloads in the background and installs on quit, or now via Settings → Updates → **Restart and update**. Verified in the packaged app against the real GitHub API.
- Publish a release: bump `version` in `apps/desktop/package.json`, set `GH_TOKEN` (a GitHub token with `repo` scope) in your own shell, run `npm --prefix apps/desktop run release`.
