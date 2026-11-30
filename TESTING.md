# Testing

| Suite | Command | What it covers |
|---|---|---|
| Engine (pytest) | `engine\.venv\Scripts\python -m pytest engine\tests` | Registry, every toolkit op built in Blender, QA defect detection, planners, AI planner, reviewer and reviser with fake providers, provider command lines checked against their docs, DPAPI, API security, end-to-end generation, cancel and timeout, versions, reskins, batch, styles, workflows, agents, skills, knowledge, Roblox, diagnostics and retry |
| Studio types | `npx tsc -p apps/studio` | Strict TypeScript |
| Desktop smoke | `node apps/desktop/tests/smoke.mjs` | The real Electron app: Node not reachable from the renderer, a narrow frozen bridge, CSP, path traversal, popups and navigation blocked, token enforced, engine crash and watchdog restart, engine stops with the app |
| Port conflict | `node apps/desktop/tests/port-conflict.mjs` | Another process holds the engine port: the app moves to a free port, recognises its own engine by launch id, and the setup overlay does not loop |
| Clean install | `npm --prefix apps/desktop run pack` then `node apps/desktop/tests/clean-install.mjs` | The **packaged** app with an empty profile and data folder: setup screen, first-run runtime install, engine start, diagnostics, first asset generated, data location |
| UI evidence | `node apps/desktop/tests/screens.mjs` | Screenshots of every page, plus viewport orbit, zoom, wireframe, camera presets, stats, material, report, versions and textures tabs, and phone-width overflow |
| Acceptance (spec §28) | `engine\.venv\Scripts\python engine\tools\acceptance.py [--only 1,3]` | The 18 end-to-end tests with real Blender and the first ready AI provider. Writes `docs/acceptance/REPORT.md` and its evidence images. |
| Roblox plugin | `cd integrations/roblox-plugin; selene src; rojo build …` | Lint, plus a type-check against Roblox's API definitions (luau-lsp) and the build |

Notes:
- Tests that need Blender are skipped when Blender isn't detected.
- In pytest, the fixture in `conftest.py` disables real AI providers. Tests that need a provider use fakes. Only the acceptance runner calls real providers, and those calls use your subscription.
- Do not mock Blender in end-to-end tests. They build real geometry.
