# AssetForge AI — notes for AI coding sessions

Read README.md first (layout, run commands, what works and what doesn't). ARCHITECTURE.md maps the codebase.

- Full product spec: the original prompt (milestones 1–10). All ten milestones have been implemented. Open items are listed in ROADMAP.md and in "Known limitations" in USER_GUIDE.md.
- Never fake progress, scores, assets or test evidence. Stage progress = `AF_STAGE` lines printed by `engine/blender_toolkit/run_job.py`. Acceptance evidence comes only from `engine/tools/acceptance.py`.
- Toolkit code runs INSIDE Blender (`bpy`); keep it free of engine imports. Prefer bmesh over context-dependent operators. When an operator is needed (join, export, smart_project), select the object explicitly first; otherwise export silently writes an empty GLB.
- Plans, not code: planners emit model plans that `blender_toolkit/afk/registry.py` validates (the engine shares it through `assetforge_engine/ops.py`).
  A new op is a registry entry plus `op_<name>` in `afk/components.py`; then run `tests/test_blender_ops.py`.
- Rule-based templates: `assetforge_engine/templates.py` (keywords in planner.py). Check how they look with `engine/tools/matrix.py <dir>`.
- AI: `ai.py` (planner, reviser, reviewer, style analyst; agent permissions are enforced there) and `providers.py` (7 adapters).
  Skills come from `engine/skills/*`, seeded by `skills/_seed_skills.py`.
- Subsystems: styles.py, workflows.py, agents.py, skill_store.py, knowledge.py, roblox.py with roblox_api.py, and diagnostics.py.
  The Luau plugin lives in `integrations/roblox-plugin`. Lint it with selene, type-check it with luau-lsp, then rebuild `build/AssetForge.rbxm` with rojo.
- Desktop: `apps/desktop/main.cjs` handles the first-run runtime, the engine watchdog, the token and IPC. Any new IPC needs `trusted(event)` and must be added to the preload and to the smoke test key list.
- Docs to keep current: ROADMAP.md, DEVELOPMENT_LOG.md, ARCHITECTURE.md, USER_GUIDE.md, TESTING.md, SECURITY.md, PROVIDERS.md, BLENDER_TOOLKIT.md, SKILL_SYSTEM.md, STYLE_SYSTEM.md, WORKFLOW_SYSTEM.md and AGENTS.md.
- Tests (see TESTING.md):
  - Engine: `engine\.venv\Scripts\python -m pytest engine\tests`.
  - Frontend: `npx tsc -p apps/studio`.
  - Desktop: `node apps/desktop/tests/smoke.mjs`.
  - Packaged app: `npm --prefix apps/desktop run pack`, then `node apps/desktop/tests/clean-install.mjs`.
- Dev servers: `.claude/launch.json` defines `studio` (5173) and `engine` (8765). Restart the engine after changing engine code.
- The UI accent is amber, taken from the concept image, not the purple in the written spec. The user chose the image.
