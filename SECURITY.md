# Security model

## AI output is data, never code
AI planners return a **model plan** (JSON). `validate_plan()` checks it against the op registry: known ops only, known parameters only, numeric ranges, declared materials, and limits on part and instance counts. Blender runs only AssetForge's own toolkit scripts and validates the plan a second time. **No generated Python is executed.**

## Process isolation
- Blender runs as a separate background process with `--factory-startup` (no user add-ons or preferences). It gets a minimal environment, uses the job folder as its working directory, has a hard timeout, and is killed on cancel.
- AI CLIs run inside the job folder and are killed on cancel or timeout. Claude Code runs with tools disabled. Codex runs with `--sandbox read-only`. Antigravity runs with `--sandbox` and slash commands disabled. Only their JSON answer is used.
- **Known limitation:** neither process is restricted at the operating-system level (no filesystem or network sandbox). This is acceptable for now only because the code they run is fixed, reviewed code and not generated code. Executing generated scripts would require real OS isolation first.

## Local API
- The engine binds to 127.0.0.1 only. A host allow-list (TrustedHostMiddleware) blocks DNS rebinding.
- A CORS and WebSocket origin allow-list is configured via `ASSETFORGE_ORIGINS`.
- Asset file serving uses a filename whitelist and a resolved-path containment check. Tests cover path traversal.
- **Not built yet:** a per-request auth token, planned for when the Electron shell can pass it securely.

## Credentials
- Subscription CLIs (Claude Code, Codex, Antigravity, Gemini) authenticate themselves. AssetForge never reads, copies or stores their credentials.
- **API keys (OpenRouter)** are encrypted with Windows DPAPI (CryptProtectData, current-user scope, app-specific entropy) and stored in the engine database. They are never returned by any endpoint, never logged, and never placed in prompts. Tests check that a saved key appears nowhere in `/providers` or `/system`. On non-Windows systems, storing keys is refused.
- The Ollama base URL must be a plain http(s) host:port URL.
