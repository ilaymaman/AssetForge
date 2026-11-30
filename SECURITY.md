# Security model

## AI output is data, never code

AI planners return a **model plan** (JSON). `validate_plan()` checks it against the op registry:
- known ops and known parameters only;
- numeric ranges;
- declared materials and presets;
- limits on part and instance counts.

Blender runs only AssetForge's own toolkit scripts, and it validates the plan a second time. **No generated Python is ever executed.** Reviews, style analyses and knowledge proposals are JSON too, checked against a schema, clamped, and shown to you.

Acceptance Test 17 feeds in malicious plans: an unknown `exec` op, a file-path parameter, out-of-range values, and a path-like preset. Every one is rejected. The test also scans the toolkit for network, process and `eval` imports.

## Process isolation

- **Blender** runs as a separate background process with `--factory-startup`, so no user add-ons or preferences load. It gets a minimal environment, uses the job folder as its working directory, has a hard timeout, and is killed on cancel or shutdown.
- **AI CLIs** run inside the job folder and are killed on cancel or timeout:
  - Claude Code runs with tools disabled.
  - Codex runs with `--sandbox read-only`.
  - Antigravity runs with `--sandbox` and slash commands disabled.

  Only their JSON answer is used.
- **Agents** can be restricted, because the engine enforces each step's permission. See AGENTS.md.
- **Known limitation:** there is no OS-level filesystem or network sandbox around Blender or the CLIs. This is acceptable only because the code they run is fixed and reviewed, not generated. Executing generated scripts would require real OS isolation first.

## Desktop app (Electron)

- The renderer runs with `contextIsolation`, `sandbox: true` and `nodeIntegration: false`. A frozen preload bridge exposes a few validated IPC calls, and the sender of each call is checked.
- The UI is served from `app://assetforge` with a strict CSP (`script-src 'self'`).
- Path traversal is blocked, and so are new windows and navigation outside the app. Permission requests (camera, microphone and so on) are denied.
- **Per-launch token:** the app generates a random 256-bit token and passes it to both the engine and the renderer. The engine rejects any request without it (`X-AssetForge-Token`, or `?t=` for media and WebSocket URLs).
- The first-run runtime setup asks you before it downloads anything (pip packages from PyPI). The runtime goes into your profile, not the install folder.

## Local API

- **Network exposure:** the engine binds to 127.0.0.1 only, and a host allow-list blocks DNS rebinding. Origins are restricted for both CORS and WebSocket.
- **File access:** asset file serving uses a filename whitelist and a resolved-path containment check. Uploads are size-limited, and zip imports (styles, skills) check their paths.
- **Roblox plugin:** the plugin gets a **scoped, revocable token** through a single-use 6-digit pairing code, which expires after 5 minutes and is burned after 5 wrong attempts.
  - The engine stores only the token's SHA-256 hash.
  - The token reaches only `/roblox/plugin/*`: reading the library and requesting uploads.
  - It cannot approve uploads, change settings or touch anything else, and the main app token does not unlock plugin routes.
  - The plugin refuses non-local engine URLs.

## Credentials

- **Subscription CLIs** (Claude Code, Codex, Antigravity, Gemini) authenticate themselves. AssetForge never reads, copies or stores their credentials.
- **API keys** (OpenRouter and Roblox Open Cloud) are encrypted with **Windows DPAPI** and stored in the engine database. The encryption uses the current-user scope and app-specific entropy. Keys are never returned by any endpoint, never logged, never put in prompts and never sent to the Roblox plugin. Tests check that saved keys appear nowhere in API responses. On non-Windows systems, storing keys is refused.
- **Diagnostics:** "Copy report" contains no keys or tokens.

## Publishing

Nothing is uploaded or published without an explicit user action. A Roblox Open Cloud upload happens only after you click **Approve upload** on the approval card, or confirm **Upload** in the asset toolbar. A request from the Studio plugin alone never uploads anything. Roblox moderation and permissions are respected; nothing tries to bypass them.
