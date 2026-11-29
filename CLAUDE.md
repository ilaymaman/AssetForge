# AssetForge AI — notes for AI coding sessions

Read README.md first (layout, run commands, what works / what doesn't).

- Full product spec: the original prompt (milestones 1–10). We are mid Milestone 1–3: UI + engine + toolkit + rule-based planner.
- Never fake progress, scores or assets. Stage progress = `AF_STAGE` lines printed by `engine/blender_toolkit/run_job.py`.
- Toolkit code runs INSIDE Blender (`bpy`); keep it free of engine imports. Prefer bmesh over context-dependent operators;
  when operators are needed (join, export, smart_project) select the object explicitly first (export silently writes empty GLBs otherwise).
- Plans, not code: planners emit model plans validated by `blender_toolkit/afk/registry.py` (shared with the engine via `assetforge_engine/ops.py`).
  New op = registry entry + `op_<name>` in `afk/components.py`; then run `tests/test_blender_ops.py`.
- Rule-based templates: `assetforge_engine/templates.py` (+ keywords in planner.py); check looks with `engine/tools/matrix.py <dir>`.
- AI planner: `assetforge_engine/ai.py` (Claude Code CLI, tools disabled, --json-schema). Skills: `engine/skills/*` via `skills/_seed_skills.py`.
- Docs to keep current: ROADMAP.md, DEVELOPMENT_LOG.md, BLENDER_TOOLKIT.md, SKILL_SYSTEM.md, PROVIDERS.md, SECURITY.md.
- Tests: `engine\.venv\Scripts\python -m pytest engine\tests` (needs Blender for the e2e/cancel tests); frontend: `npx tsc -p apps/studio`.
- Dev servers: `.claude/launch.json` has `studio` (5173) and `engine` (8765).
- UI accent is amber (from the concept image), not the purple in the written spec — user chose the image.
