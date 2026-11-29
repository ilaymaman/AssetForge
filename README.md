# AssetForge AI

Local-first 3D asset production studio. It targets Roblox first, with Unity, Unreal, Godot and Blender to follow.

```
apps/studio        React 19 + TS + Vite + Tailwind v4 + React Three Fiber — the Studio UI
engine/            Python FastAPI engine (127.0.0.1:8765) — jobs, SQLite, Blender orchestration
engine/blender_toolkit/afk   Blender toolkit (runs inside Blender): geometry, materials, UVs, validation, render, export
```

## Run

```powershell
# 1. Engine (first time: create the venv)
py -3.12 -m venv engine\.venv
engine\.venv\Scripts\python -m pip install -r engine\requirements.txt
engine\.venv\Scripts\python engine\run_engine.py

# 2. Studio
npm --prefix apps/studio install
npm --prefix apps/studio run dev     # http://localhost:5173
```

User data is stored in `%LOCALAPPDATA%\AssetForge`. To use a different folder, set `ASSETFORGE_DATA`. It holds the SQLite database, the job working folders and the assets (`assets/<id>/v1/`).

## What works (tested)

- **Planners:** Claude Code CLI (any prop, AI-designed plan with retrieved skills; needs `claude` signed in) or the offline rule-based planner (5 templates).
- **Generation pipeline:** prompt → structured `AssetSpec` + validated model plan → background Blender build → UVs, materials and baked PBR textures (color/roughness/metal/normal) → five lit renders plus wireframe → deterministic validation → Workbench thumbnail → GLB/FBX/.blend export → GLB re-import check → saved asset.
- **Supported asset types:** chest, crate, barrel, sword and potion, each in 5 styles (stylized, low poly, studded, realistic, simulator). The styles change the geometry (bevels, round-part resolution, flat/smooth shading, proportions, studs, curved or blocky lids) as well as the materials.
- **Technical QA (measured):** degenerate faces, non-manifold edges, loose and duplicate vertices, normal consistency, UV presence/bounds/collapsed faces, material assignment, target triangle limit, style triangle budget, pivot, applied transforms, and a GLB round-trip. The score is (passed + 0.5 × warnings) ÷ total.
- **Jobs:** persistent SQLite job queue (versioned migrations), live WebSocket stage and log events, cancellation and a timeout (both kill the Blender process), and crash recovery (interrupted jobs are marked failed and queued jobs are re-queued).
- **Studio UI:** the Generate/Cancel button and the live workflow stepper use real stage events. The viewport loads the generated GLB, with wireframe and material inspection, and you can download GLB/FBX/.blend. The library shows thumbnails, favorites, search and sort. The dashboard and settings show live Blender and provider detection.
- **Tests:** `engine\.venv\Scripts\python -m pytest engine\tests` runs 83 tests: op registry, all 29 ops built in Blender (196 variants), 25 template plans, planner, AI planner (fake provider), API, host and file-path security, end-to-end Blender generation, and cancel/timeout of real Blender processes.

## Not done yet (honest state)

- **Concept stage:** skipped, because no image provider is configured.
- **Settings tiles:** the Asset Settings tiles (Triangles/Materials/Size) are UI preferences only and are not sent to the engine yet.
- **AI planner:** built and tested with a fake provider; the real Claude call has not run yet because the CLI login is expired.
- **Not started:** versions/repair, reskins, batch jobs, the workflow editor, the other agents, the knowledge base, the Roblox plugin and the Electron shell.
- **Local auth:** the engine binds to localhost and enforces a host allow-list and a CORS/WebSocket origin allow-list, but there is no per-request token yet. A token is planned for when Electron can pass it securely.
