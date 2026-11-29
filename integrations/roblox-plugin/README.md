# AssetForge AI — Roblox Studio companion plugin

You don't need this plugin. AssetForge works on its own. The plugin adds deeper Roblox integration (spec §19, Milestone 9).

## Install

There are two ways:

- **From the desktop app:** go to Settings → Roblox Studio → **Install plugin**. This copies `build/AssetForge.rbxm` into `%LOCALAPPDATA%\Roblox\Plugins`.
- **By hand:** copy `build/AssetForge.rbxm` into that same folder.

Then restart Studio. An **AssetForge AI** toolbar button appears.

The first request asks for permission to talk to `127.0.0.1`. Allow it. You can change this later in Plugin Management.

## Pair the plugin (authenticated local connection)

1. In AssetForge, go to Settings → Roblox Studio → **Pair Roblox Studio**. A 6-digit code appears, valid for 5 minutes and usable once.
2. In the plugin, open **Connection**, enter the code and click **Pair**.

The plugin receives a **scoped plugin token**:

- **What it allows:** only `/roblox/plugin/*`, which covers reading the library, downloading mesh and texture payloads, and requesting uploads.
- **What it doesn't allow:** approving uploads, changing settings, or touching anything else in the engine.

Other protections:

- The engine stores only a SHA-256 hash of the token.
- You can revoke a pairing at any time from the app.
- Five wrong codes burn the active code.
- The engine listens on 127.0.0.1 only. The plugin refuses non-local engine URLs.

## What it does

| Feature | How |
|---|---|
| Library, search, project filter, thumbnails | `/roblox/plugin/assets`. Thumbnails arrive as RGBA buffers and are shown via `EditableImage`. |
| Asset metadata and versions | Shows category, style, project, triangles, size in studs, technical score, change summary and Roblox upload state. |
| Preview insert | `EditableMesh` → `AssetService:CreateMeshPartAsync`. One MeshPart per material (colour plus a matching `Enum.Material`, plus vertex colours). Baked PBR maps become a `SurfaceAppearance` built from `EditableImage`s. |
| Side-by-side comparison | Inserts two versions next to each other with labels, into `<folder>/Comparisons`. |
| R15 scale preview | Uses a default R15 rig (`Players:CreateHumanoidModelFromDescription`) or a proportional mannequin. Handheld categories are welded into the right hand. You can choose the grip orientation (Forward, Upright, Reversed, Flat) and the grip position. |
| Configurable insertion | Folder path (`Workspace/…`, `ReplicatedStorage/…`, `ServerStorage/…`) and a naming pattern (`{name}_v{version}`, plus `{style}`, `{category}`, `{project}`). Each insert is a single undo step. |
| Open Cloud upload | The plugin *requests* it. The desktop app shows an approval card. Only your click there uploads the GLB as a **Model** through Open Cloud (`POST /assets/v1/assets`), then the app polls the operation. |
| Insert uploaded asset | `InsertService:LoadAsset` (falling back to `game:GetObjects`). The extents are checked against AssetForge's size in studs and the model is rescaled if the importer used another unit. |
| Manual import fallback | Step-by-step instructions on every asset page (Studio's 3D Importer, Scale Unit = Meter). |

## Scale and orientation

- **Scale:** 1 stud = 0.28 m (Roblox creator docs, *Units*), so 1 m = 3.571 studs.
- **Axes:** AssetForge models are built Z-up with the front facing −Y. The engine converts them to Roblox Y-up and rotates them 180° about Y, so the asset's front faces −Z (a part's `LookVector`).
- **Pivot:** the pivot is the bottom centre, so inserted models sit on the surface you're looking at.

## Develop

```powershell
rojo build default.project.json -o build/AssetForge.rbxm
```

```powershell
selene src
```

```powershell
rojo sourcemap default.project.json -o sourcemap.json; luau-lsp analyze --definitions=<globalTypes.PluginSecurity.d.luau> --sourcemap=sourcemap.json src
```

The engine side of the contract is covered by `engine/tests/test_roblox.py`:

- Pairing, scoped auth and revocation.
- Mesh payload counts, scale, axes, pivot and material groups.
- The PNG decoder, tested against all five filter types.
- Approval-gated Open Cloud uploads with a mocked Roblox API.
- Plugin install.

## Known limits

- **Preview geometry:** `EditableMesh` content is generated inside the session. Roblox doesn't document it as saved with the place. For anything you publish, use an Open Cloud upload or a manual import.
- **Mesh/Image APIs:** if Studio blocks them, enable Game Settings → Security → *Allow Mesh / Image APIs*.
- **Open Cloud:** you need an API key with **Assets** read + write, and a user or group creator id. Models must be 20 MB or smaller, and uploads are subject to Roblox moderation.
