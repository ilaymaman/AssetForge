# Architecture

AssetForge AI is a local-first desktop studio. Four processes cooperate. Each one runs only code that ships with AssetForge. AI output is always *data*: validated plans, reviews and analyses.

```
┌──────────────────────── Electron (apps/desktop) ────────────────────────┐
│ main.cjs: window, app:// protocol + CSP, first-run runtime setup,        │
│           engine process + watchdog, per-launch token, narrow IPC         │
│ preload.cjs → window.assetforge (frozen bridge)                          │
│  ┌──────────── Studio UI (apps/studio, React 19 + R3F) ───────────────┐  │
│  │ pages: Dashboard · Studio · Library · Workflows · Agents · Styles  │  │
│  │        · Knowledge · Settings      (HTTP + WebSocket, token)       │  │
│  └────────────────────────────────────────────────────────────────────┘  │
└──────────────────────────────┬───────────────────────────────────────────┘
                               │ http://127.0.0.1:8765  (X-AssetForge-Token)
┌──────────────────────────────▼───────── Engine (engine/, FastAPI) ───────┐
│ api.py          routes, validation, auth middleware, settings             │
│ jobs.py         persistent queue (SQLite), stages, cancel/timeout, crash  │
│                 recovery, retry, review→repair loop, workflows            │
│ planner.py      rule-based planner (5 categories × 10 styles)             │
│ ai.py           AI planner / reviser / reviewer / style analyst           │
│ providers.py    Claude Code · Codex · Antigravity · Gemini · OpenRouter · │
│                 Ollama adapters (one interface, strict schemas)           │
│ skills.py, skill_store.py   skill library + retrieval + versioning        │
│ styles.py       style library (10 built-in + custom, references, zip)     │
│ agents.py       configurable agents (instructions, provider, skills…)     │
│ workflows.py    node graph validation, topological runner                 │
│ knowledge.py    project/global knowledge, feedback learning, Obsidian     │
│ roblox*.py      plugin pairing, mesh/texture payloads, Open Cloud uploads │
│ diagnostics.py  installation checks       secrets_store.py  DPAPI         │
│ db.py           SQLite + versioned migrations (v1…v8)                     │
└──────────────┬─────────────────────────────────────────┬─────────────────┘
               │ subprocess (background, factory-startup) │ subprocess / HTTPS
┌──────────────▼──────────── Blender ─────────┐   ┌───────▼──────── AI CLIs / APIs ─┐
│ blender_toolkit/run_job.py + afk/*          │   │ claude, codex, agy, gemini,     │
│ registry (ops) · components · builder ·     │   │ OpenRouter, Ollama              │
│ materials · bake · output · validate        │   │ tools disabled / read-only      │
└─────────────────────────────────────────────┘   └─────────────────────────────────┘
                     ▲
                     │ http://127.0.0.1:8765/roblox/plugin/* (scoped plugin token)
          Roblox Studio plugin (integrations/roblox-plugin, Luau)
```

## Generation pipeline

`prompt → plan → (concept: skipped) → model → UV → texture/bake → render → validate → review → repair* → export`

1. **Plan.** The rule-based planner fills a category template, or an AI provider returns a *model plan*: a JSON list of toolkit ops with parameters. The planner gets only the retrieved skills, style references, project art direction and relevant knowledge. `afk/registry.py` validates the plan, and validation errors are sent back for up to 3 attempts.
2. **Build.** `run_job.py` runs inside Blender. It validates the plan again, builds it with the procedural component library, then unwraps UVs, assigns materials, bakes PBR maps with Cycles, renders EEVEE views and runs technical QA. It exports GLB, FBX and .blend files, and checks the GLB by re-importing it. Progress is reported as `AF_STAGE` lines.
3. **Review and repair.** In Standard or High quality, an AI reviewer looks at the real renders, the technical report and the knowledge base. If it finds problems, the reviser patches the plan, a new *version* is built, and the loop stops after `max_repairs`.
4. **Persist.** Each version lives in `assets/<id>/v<n>/`, and its row in SQLite holds the report, review and geometry/UV hashes.

## Data

`%LOCALAPPDATA%\AssetForge` (or `ASSETFORGE_DATA`) contains:

- `assetforge.db`: assets, versions, jobs, logs, settings, projects, workflows, agents, knowledge, Roblox and AI usage (billing) tables.
- `assets/<id>/v<n>/`: model files, textures, renders, report.json.
- `jobs/<id>/`: scratch space for running jobs.
- `exports/`: outputs of workflow export nodes.
- `uploads/`: user reference images.
- `styles/`: custom styles.
- `skills/`: user skill edits.

The Electron per-user runtime (Python venv) lives in `%APPDATA%\AssetForge AI\runtime`.

## Process lifecycle and recovery

- **Startup:** Electron checks for a runtime. If there is none, the UI offers first-run setup, which creates a venv and pip-installs `requirements.txt`. Electron then starts the engine with a random token and waits for `/health`.
- **Crashes:** a watchdog restarts a crashed engine, up to 3 times in 2 minutes, then reports it. On startup the engine marks interrupted `running` jobs as failed and re-queues `queued` jobs. Any failed job can be retried as a new job, and the original stays in the history.
- **Shutdown:** the engine sets cancel events (which kill Blender), then joins its worker threads before closing the database.

## Extension points

- **Op:** a registry entry plus `op_<name>` in `afk/components.py`.
- **Provider:** a `Provider` subclass plus an entry in `PROVIDER_CLASSES`.
- **Workflow node type:** an entry in `NODE_TYPES` plus a runner method.
- **Built-in style:** `engine/styles/_definitions.py` plus a rebuild with `tools/build_style_library.py`.
- **Skill:** a folder with `skill.json` and `SKILL.md`.

See BLENDER_TOOLKIT.md, PROVIDERS.md, WORKFLOW_SYSTEM.md, STYLE_SYSTEM.md, AGENTS.md, SKILL_SYSTEM.md and SECURITY.md.
