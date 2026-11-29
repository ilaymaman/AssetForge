# Security model

## AI output is data, never code
AI planners return a **model plan** (JSON). `validate_plan()` checks it against the op registry: known ops only, known parameters only, numeric ranges, declared materials, and limits on part and instance counts. Blender runs only AssetForge's own toolkit scripts and validates the plan a second time. **No generated Python is executed.**

## Process isolation
- Blender runs as a separate background process with `--factory-startup` (no user add-ons or preferences). It gets a minimal environment, uses the job folder as its working directory, has a hard timeout, and is killed on cancel.
- Claude Code runs with all tools disabled (`--tools ""`), with no session persistence, inside the job folder, and is killed on cancel or timeout.
- **Known limitation:** neither process is restricted at the operating-system level (no filesystem or network sandbox). This is acceptable for now only because the code they run is fixed, reviewed code and not generated code. Executing generated scripts would require real OS isolation first.

## Local API
- The engine binds to 127.0.0.1 only. A host allow-list (TrustedHostMiddleware) blocks DNS rebinding.
- A CORS and WebSocket origin allow-list is configured via `ASSETFORGE_ORIGINS`.
- Asset file serving uses a filename whitelist and a resolved-path containment check. Tests cover path traversal.
- **Not built yet:** a per-request auth token, planned for when the Electron shell can pass it securely.

## Credentials
None are stored. Provider authentication stays inside each CLI.
