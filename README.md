# AssetForge AI

AssetForge AI is a local-first studio for producing game-ready 3D assets with AI. You describe an asset, and real Blender geometry is planned, built, textured, rendered, inspected, reviewed, repaired and exported. Roblox comes first; GLB, FBX and .blend exports also work for Unity, Unreal, Godot and Blender.

```
apps/studio                 React 19 + TS + Vite + Tailwind v4 + React Three Fiber — the Studio UI
apps/desktop                Electron shell: app:// + CSP, engine process, token, first-run setup, installer
engine/                     Python FastAPI engine (127.0.0.1:8765) — jobs, SQLite, AI, styles, workflows, knowledge, Roblox
engine/blender_toolkit/afk  Blender toolkit (runs inside Blender): ops, components, materials, bake, render, QA, export
integrations/roblox-plugin  Roblox Studio companion plugin (Luau, Rojo)
docs/acceptance             Acceptance evidence for spec §28 (REPORT.md, renders, UI screenshots)
```

## Install (users)

Run `AssetForge-AI-Setup-<version>.exe`, start AssetForge AI, and click **Install runtime** on first launch. You need Python 3.11+ and Blender 4.2+. See [USER_GUIDE.md](USER_GUIDE.md).

## Develop

1. Set up the engine (first time only):

```powershell
py -3.12 -m venv engine\.venv
```

```powershell
engine\.venv\Scripts\python -m pip install -r engine\requirements-dev.txt
```

2. Run the engine and the Studio in the browser:

```powershell
engine\.venv\Scripts\python engine\run_engine.py
```

```powershell
npm --prefix apps/studio install; npm --prefix apps/studio run dev
```

The Studio opens at `http://localhost:5173`.

3. Desktop app: build the Studio, then launch Electron:

```powershell
npm --prefix apps/desktop install; npm --prefix apps/desktop start
```

4. Installer (written to `apps/desktop/dist/`):

```powershell
npm --prefix apps/desktop run dist
```

User data lives in `%LOCALAPPDATA%\AssetForge`; set `ASSETFORGE_DATA` to change it.

## What it does (all tested — see TESTING.md and docs/acceptance/REPORT.md)

- **Generation:** prompt → validated model plan → Blender build → UVs → materials → Cycles-baked PBR maps → 5 renders plus a wireframe → technical QA (15 measured checks) → AI visual review → bounded repair → GLB/FBX/.blend export with a re-import check → automatic LOD1/LOD2 GLBs (50% / 25% triangles).
- **Planners:** Claude Code, Codex, Antigravity, Gemini, OpenRouter and Ollama, plus an offline rule-based planner (5 categories × 10 styles). AI output is always validated data, never code.
- **Styles:** 10 built-in styles that change geometry, not just colour; custom styles from your own references, with AI analysis; import and export.
- **Assets:** tags (searchable and filterable in the Library), versions, modify by words, restore, approve or reject with feedback, geometry-locked reskins (hash-verified), batch generation, collections and enforced constraints.
- **Workflows:** a node editor with 23 node types, conditionals, controlled repair, human approval and 15 templates.
- **Agents and skills:** configurable agents with enforced permissions, plus an editable, versioned skill library.
- **Knowledge:** project and global knowledge with relevance retrieval, learning from feedback (you accept or reject each proposal), and Obsidian sync.
- **Roblox:** a Studio plugin with scoped pairing, previews, R15 scale and grip checks, and comparison. Open Cloud uploads happen only with your approval.
- **Desktop:**
  - security: sandboxed renderer, CSP, per-launch token;
  - setup and recovery: first-run setup, crash watchdog, job recovery and retry;
  - support: diagnostics, an installer and auto-update from GitHub Releases.

## Known limitations

- **Concept stage:** no image-generation provider yet, so the stage is reported as skipped.
- **Sandboxing:** Blender and the AI CLIs are not OS-sandboxed. Only AssetForge's own code runs; see SECURITY.md.
- **Installer:** unsigned.

## Docs

[ARCHITECTURE](ARCHITECTURE.md) · [USER_GUIDE](USER_GUIDE.md) · [TESTING](TESTING.md) · [SECURITY](SECURITY.md) · [PROVIDERS](PROVIDERS.md) ·
[BLENDER_TOOLKIT](BLENDER_TOOLKIT.md) · [STYLE_SYSTEM](STYLE_SYSTEM.md) · [WORKFLOW_SYSTEM](WORKFLOW_SYSTEM.md) · [AGENTS](AGENTS.md) ·
[SKILL_SYSTEM](SKILL_SYSTEM.md) · [ROADMAP](ROADMAP.md) · [DEVELOPMENT_LOG](DEVELOPMENT_LOG.md)
