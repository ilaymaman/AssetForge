# AssetForge AI — User guide

## Install

1. Run `AssetForge-AI-Setup-<version>.exe`. It installs per user, so no admin rights are needed, and you can choose the folder.
2. You need **Python 3.11+**. If it's missing, the first-run screen links to python.org. Tick "Add python.exe to PATH" in the Python installer.
3. You also need **Blender 4.2+**. AssetForge detects it automatically. You can also set its path in Settings → Blender.
4. On first launch, click **Install runtime**. AssetForge creates a private Python environment and downloads its engine packages (about 30 MB, one time only).
5. Optional: sign in to an AI CLI. Claude Code (`claude`), Codex (`codex login`) and Antigravity (`agy`) all work. You can also add an OpenRouter key, or run Ollama. Without AI, the offline planner still builds chests, crates, barrels, swords and potions in every style.

If anything looks wrong, open **Settings → Installation diagnostics → Run diagnostics**. **Copy report** gives you a shareable text that contains no keys.

## Make an asset (Studio, Ctrl+2)

1. Describe the asset. You can drop up to 6 reference images onto the prompt box.
2. Pick a style (10 built-in, or your own), a provider in the top bar, and a quality:
   - **Fast:** geometry only.
   - **Standard:** baked PBR maps, renders, and an AI review with up to 1 repair.
   - **High:** 2048 px maps and up to 2 repairs.
3. Optional: set limits in the Asset Settings tiles (triangles, materials, size). These are enforced, not just suggestions.
4. Click **Generate** (Ctrl+Enter). The Workflow panel shows the real stages, and you can Cancel at any time. A failed job shows a **Retry** button.
5. Inspect the result in the viewport:
   - Orbit, zoom and pan, and use the camera presets.
   - Wireframe, Textures, Report (every technical check), Versions and Concept (renders).
   - Stats and a material list.
6. Act on the asset with the toolbar:
   - Approve, or Reject with feedback. Your feedback teaches the project's knowledge base.
   - **Modify with words**, which creates a new version.
   - **Material variants**: geometry-locked reskins.
   - **Send to Roblox**.
   - **Tags**: add or remove tags. The Library can search and filter by them.
   - **More**: download GLB, FBX, .blend and the LOD1/LOD2 GLBs (lower-detail copies at 50% and 25% of the triangles, for distant views); duplicate; delete.

Versions are never overwritten. Restore any version from the Versions tab.

## Library (Ctrl+3)

Search, filter (style, status, tag, favourites, collection) and sort your assets. Search also matches tags. Batch generation can put new assets into a collection.

## Workflows (Ctrl+4)

Drag nodes from the palette onto the canvas and connect ports of matching types. Then save and run. Start from one of the 15 templates. Human-approval nodes pause a job until you click Approve or Reject. See WORKFLOW_SYSTEM.md.

## Agents (Ctrl+5)

Edit each AI agent: its instructions, provider and model, skills, knowledge access, permissions and retry limit. You can also edit the skill library here, with history, rollback, enable or disable, and import or export. See AGENTS.md and SKILL_SYSTEM.md.

## Styles (Ctrl+6)

Browse the built-in styles and their references. To make your own, click **New style**: add references, then optionally **Analyze with AI**, then tune the palette, budgets and strength. You can export and import styles as `.afstyle.zip` and compare two styles. See STYLE_SYSTEM.md.

## Knowledge (Ctrl+7)

Each project has its own knowledge, and some knowledge is global. Agents receive only the entries that are relevant to the prompt. The **What would agents see?** box shows exactly which entries.

When you reject an asset, the Knowledge Manager may propose a guideline. A proposal is used only after you click **Accept**. You can then promote it into a global skill.

Obsidian sync is optional. Choose a vault folder and click Sync: notes are written to `AssetForge/`, and anything in `AssetForge/Inbox` is imported.

## Billing (Settings → Billing)

See what AI costs you, exactly as each provider reports it:
- **Totals:** reported cost, what was actually billed (pay-per-use providers like OpenRouter), tokens and calls for 7, 30 or 90 days.
- **All providers:** a daily chart stacked by provider, each in its own colour. Switch between Cost, Tokens and Calls; hover a day for details.
- **Per provider:** a card for each provider with its own daily chart, models used, average per generation and how it bills.
- **Per generation:** every job that used AI. Click one to see each call (plan, review, repair, modify) with tokens, time and cost. The asset's Report tab shows the same.

Claude Code reports an *API-equivalent* cost: what the calls would cost on the API, not a charge to your subscription. Codex and Antigravity report tokens only. Offline (rule-based) generations cost nothing. Usage is recorded from this version on; older assets show no AI usage.

## Roblox (Settings → Roblox Studio)

1. **Install plugin**, then restart Studio.
2. **Pair Roblox Studio** shows a 6-digit code. Enter it in the plugin's Connection tab.
3. In Studio, use the plugin to browse your library and work with assets:
   - preview-insert assets;
   - compare versions side by side;
   - check scale next to an R15 character (handheld items go into its hand).
4. To publish, add an Open Cloud API key (Assets read + write) and your creator id. Every upload needs your click on the approval card. The plugin can only *request* an upload.
5. No key? Download the FBX and use Studio's 3D Importer with Scale Unit = Meter (1 stud = 0.28 m).

Plugin details are in `integrations/roblox-plugin/README.md`.

## Your data

Everything stays on this PC, in `%LOCALAPPDATA%\AssetForge`. **Settings → Open data folder** opens it, and you can back up the whole folder. Set `ASSETFORGE_DATA` to use another location. Uninstalling the app keeps your data.

## Known limitations

- **Concept stage:** image-generation providers are not integrated yet, so the Concept stage reports "skipped".
- **Asset types:** the offline planner covers 5 categories. Any other prop needs an AI provider.
- **Roblox:** preview inserts use in-session EditableMeshes. To keep an asset in a place, use an Open Cloud upload or a manual import. The plugin has been verified in Studio (pairing, library, preview insert, R15 preview), and a real Open Cloud upload succeeded.
- **Sandboxing:** AI CLIs and Blender run as separate processes with restricted flags, but without an OS-level sandbox. This is safe because only AssetForge's own code runs (see SECURITY.md).
- **Installer:** it is unsigned, so Windows SmartScreen may warn on first run.
- **Updates:** the installed app checks GitHub Releases and installs new versions when you close it (Settings → Updates shows status and **Restart and update**).
