--!strict
-- AssetForge AI — Roblox Studio companion plugin.
-- Optional: the desktop app works on its own; this plugin adds library sync, in-Studio previews, R15 scale checks,
-- comparison, and approval-gated Open Cloud uploads.

local ChangeHistoryService = game:GetService("ChangeHistoryService")
local Selection = game:GetService("Selection")

local Api = require(script.Api)
local Builder = require(script.Builder)
local Codec = require(script.Codec)
local Ui = require(script.Ui)

local PLUGIN_VERSION = "1.0.0"
local DEFAULTS = {
	baseUrl = "http://127.0.0.1:8765",
	folder = "Workspace/AssetForge",
	namePattern = "{name}_v{version}",
	textureSize = 512,
}

local p = plugin :: Plugin

local function setting(key: string): any
	local v = p:GetSetting("AssetForge." .. key)
	if v == nil then
		return (DEFAULTS :: any)[key]
	end
	return v
end
local function setSetting(key: string, value: any)
	p:SetSetting("AssetForge." .. key, value)
end

local api = Api.new(setting("baseUrl"), p:GetSetting("AssetForge.token"))

-- ------------------------------------------------------------------------------------------------ widget
local toolbar = p:CreateToolbar("AssetForge AI")
local button = toolbar:CreateButton("AssetForge", "Open the AssetForge AI asset library", "rbxasset://textures/StudioToolbox/AssetPreview/Model.png")
button.ClickableWhenViewportHidden = true

local widget = p:CreateDockWidgetPluginGuiAsync(
	"AssetForgeLibrary",
	DockWidgetPluginGuiInfo.new(Enum.InitialDockState.Right, false, false, 380, 640, 300, 360)
)
widget.Title = "AssetForge AI"
widget.Name = "AssetForgeLibrary"
button.Click:Connect(function()
	widget.Enabled = not widget.Enabled
end)
widget:GetPropertyChangedSignal("Enabled"):Connect(function()
	button:SetActive(widget.Enabled)
end)

local colors = Ui.colors()
local root = Instance.new("Frame")
root.Size = UDim2.fromScale(1, 1)
root.BackgroundColor3 = colors.bg
root.BorderSizePixel = 0
root.Parent = widget

local tabs = Ui.row(root)
tabs.Position = UDim2.fromOffset(8, 8)
tabs.Size = UDim2.new(1, -16, 0, 28)

local status = Ui.label(root, "", { size = 11, dim = true })
status.Position = UDim2.new(0, 8, 1, -22)
status.Size = UDim2.new(1, -16, 0, 18)
status.AutomaticSize = Enum.AutomaticSize.None
status.TextTruncate = Enum.TextTruncate.AtEnd

local body = Instance.new("Frame")
body.BackgroundTransparency = 1
body.Position = UDim2.fromOffset(8, 44)
body.Size = UDim2.new(1, -16, 1, -70)
body.Parent = root
local scroll = Ui.scroll(body)
Ui.list(scroll, 8)
Ui.pad(scroll, 2)

local function setStatus(text: string, tone: string?)
	status.Text = text
	status.TextColor3 = if tone == "bad" then colors.bad elseif tone == "good" then colors.good else colors.dim
end

-- ------------------------------------------------------------------------------------------------ state
local state = {
	view = "library",
	query = "",
	project = "",
	assets = {} :: { any },
	asset = nil :: any,
	version = 1,
	compareWith = nil :: number?,
	grip = 1,
	gripOffset = 0.15,
	connected = false,
	statusInfo = nil :: any,
}
local render: () -> ()

local function show(view: string)
	state.view = view
	render()
end

-- undo-able insertion
local function recorded(name: string, fn: () -> ())
	local id = ChangeHistoryService:TryBeginRecording(name)
	local ok, err = pcall(function()
		fn()
	end)
	if id then
		ChangeHistoryService:FinishRecording(id, if ok then Enum.FinishRecordingOperation.Commit else Enum.FinishRecordingOperation.Cancel)
	end
	if not ok then
		setStatus(tostring(err), "bad")
		warn("[AssetForge] " .. tostring(err))
	end
end

-- ------------------------------------------------------------------------------------------------ data
local thumbCache: { [string]: EditableImage } = {}

local function loadThumb(image: ImageLabel, asset: any)
	local key = asset.id .. ":" .. asset.current_version
	if thumbCache[key] then
		image.ImageContent = Content.fromObject(thumbCache[key])
		return
	end
	task.spawn(function()
		local res = api:image(asset.id, asset.current_version, "thumbnail", 96)
		if res.ok and image.Parent then
			local ok, img = pcall(Builder.editableImage, res.data)
			if ok then
				thumbCache[key] = img
				image.ImageContent = Content.fromObject(img)
			end
		end
	end)
end

local function refreshStatus(): boolean
	if not api.token then
		state.connected = false
		return false
	end
	local res = api:status()
	state.connected = res.ok
	state.statusInfo = if res.ok then res.data else nil
	if res.ok then
		setStatus(string.format("Connected · engine %s · %d ms", res.data.engine_version, res.ms), "good")
	else
		setStatus(res.error or "Not connected", "bad")
		if res.status == 401 then
			api.token = nil
			p:SetSetting("AssetForge.token", nil)
		end
	end
	return res.ok
end

local function loadLibrary()
	local res = api:assets(state.query, state.project)
	if res.ok then
		state.assets = res.data
		setStatus(string.format("%d assets · %d ms", #res.data, res.ms), "good")
	else
		setStatus(res.error or "Failed to load library", "bad")
	end
end

local function fetchMaps(asset: any, version: any): Builder.Maps
	local maps: Builder.Maps = {}
	local size = setting("textureSize")
	for _, name in version.maps or {} do
		local res = api:image(asset.id, version.version, name, size)
		if res.ok then
			(maps :: any)[name] = res.data
		end
	end
	return maps
end

local function versionOf(asset: any, n: number): any
	for _, v in asset.versions do
		if v.version == n then
			return v
		end
	end
	return asset.versions[#asset.versions]
end

local function buildPreview(asset: any, n: number): Model
	local v = versionOf(asset, n)
	setStatus(string.format("Downloading v%d mesh…", n))
	local res = api:mesh(asset.id, n)
	if not res.ok then
		error(res.error or "mesh download failed", 0)
	end
	setStatus(string.format("Building %d triangles…", res.data.triangle_count))
	local maps = if res.data.textured then fetchMaps(asset, v) else {}
	local model, warnings = Builder.buildPreview(asset, n, res.data, maps, Builder.formatName(setting("namePattern"), asset, n))
	for _, w in warnings do
		warn("[AssetForge] " .. w)
	end
	return model
end

local function insertPreview(asset: any, n: number)
	recorded("AssetForge: insert " .. asset.name, function()
		local model = buildPreview(asset, n)
		Builder.place(model, Builder.resolveFolder(setting("folder")), Builder.insertionCFrame())
		Selection:Set({ model })
		setStatus(string.format("Inserted %s (preview geometry — upload for permanent use)", model.Name), "good")
	end)
end

local function insertUploaded(asset: any, v: any)
	recorded("AssetForge: insert uploaded " .. asset.name, function()
		setStatus("Loading Roblox asset " .. v.roblox_asset_id .. "…")
		local model, note = Builder.loadUploaded(v.roblox_asset_id, v.size_studs)
		model.Name = Builder.formatName(setting("namePattern"), asset, v.version)
		Builder.tag(model, asset, v.version, "open-cloud", v.roblox_asset_id)
		Builder.place(model, Builder.resolveFolder(setting("folder")), Builder.insertionCFrame())
		Selection:Set({ model })
		setStatus(note or ("Inserted Roblox asset " .. v.roblox_asset_id), if note then nil else "good")
	end)
end

local function compare(asset: any, a: number, b: number)
	recorded("AssetForge: compare versions", function()
		local folder = Builder.resolveFolder(setting("folder") .. "/Comparisons")
		local base = Builder.insertionCFrame()
		local ma = buildPreview(asset, a)
		local mb = buildPreview(asset, b)
		local _, sa = ma:GetBoundingBox()
		local _, sb = mb:GetBoundingBox()
		local gap = math.max(sa.X, sb.X) / 2 + math.max(sa.X, sb.X) / 2 + 2
		Builder.place(ma, folder, base * CFrame.new(-gap / 2, 0, 0))
		Builder.place(mb, folder, base * CFrame.new(gap / 2, 0, 0))
		Builder.label(ma, string.format("v%d · %d tris", a, versionOf(asset, a).triangles))
		Builder.label(mb, string.format("v%d · %d tris", b, versionOf(asset, b).triangles))
		Selection:Set({ ma, mb })
		setStatus(string.format("Comparing v%d and v%d side by side", a, b), "good")
	end)
end

local function r15Preview(asset: any, n: number)
	recorded("AssetForge: R15 scale preview", function()
		local folder = Builder.resolveFolder(setting("folder") .. "/ScalePreview")
		folder:ClearAllChildren()
		local base = Builder.insertionCFrame()
		local rig, real = Builder.r15Rig()
		local rigHeight = Builder.characterHeight(rig)
		-- stand the rig on the ground at the insertion point
		rig:PivotTo(base * CFrame.new(0, rigHeight / 2 + 0.05, 0))
		rig.Parent = folder
		local item = buildPreview(asset, n)
		item.Parent = folder
		local _, size = item:GetBoundingBox()
		if Builder.isHandheld(asset.category) then
			Builder.holdInHand(rig, item, state.grip, state.gripOffset)
		else
			Builder.place(item, folder, base * CFrame.new(-(size.X / 2 + 2.5), 0, 0))
		end
		Builder.label(item, string.format("%.1f × %.1f × %.1f studs", size.X, size.Y, size.Z))
		Selection:Set({ item })
		setStatus(string.format("%s R15 · character %.1f studs, asset %.1f studs tall (%.0f%%)",
			if real then "Default" else "Mannequin", rigHeight, size.Y, size.Y / rigHeight * 100), "good")
	end)
end

local function requestUpload(asset: any, v: any)
	local res = api:requestUpload(asset.id, v.version)
	if not res.ok then
		setStatus(res.error or "Upload request failed", "bad")
		return
	end
	local uploadId = res.data.id
	setStatus("Waiting for approval in the AssetForge desktop app…")
	task.spawn(function()
		local deadline = os.clock() + 900
		while os.clock() < deadline do
			task.wait(2)
			local u = api:upload(uploadId)
			if not u.ok then
				setStatus(u.error or "Lost the upload status", "bad")
				return
			end
			local s = u.data.status
			if s == "done" then
				setStatus(string.format("Uploaded as asset %s (%s)", u.data.roblox_asset_id, u.data.moderation or "moderation pending"), "good")
				local fresh = api:asset(asset.id)
				if fresh.ok and state.asset and state.asset.id == asset.id then
					state.asset = fresh.data
					render()
				end
				return
			elseif s == "failed" then
				setStatus("Upload failed: " .. tostring(u.data.error), "bad")
				return
			elseif s == "rejected" then
				setStatus("Upload was declined in AssetForge.", "bad")
				return
			elseif s == "uploading" or s == "processing" then
				setStatus("Roblox is processing the upload…")
			end
		end
	end)
end

-- ------------------------------------------------------------------------------------------------ views
local function renderConnection()
	local card = Ui.card(scroll, 1)
	Ui.label(card, "Connection", { bold = true, size = 15 })
	Ui.label(card, "Pair this plugin with the AssetForge desktop app: Settings → Roblox → <b>Pair Roblox Studio</b>, then enter the 6-digit code.", { dim = true, size = 12 })
	local url = Ui.input(card, "Engine URL", api.baseUrl)
	url.FocusLost:Connect(function()
		local value = string.gsub(url.Text, "/+$", "")
		if string.match(value, "^http://127%.0%.0%.1:%d+$") or string.match(value, "^http://localhost:%d+$") then
			api.baseUrl = value
			setSetting("baseUrl", value)
		else
			url.Text = api.baseUrl
			setStatus("Only local addresses are allowed (http://127.0.0.1:<port>).", "bad")
		end
	end)
	if api.token then
		Ui.label(card, if state.connected then "● Paired and connected" else "● Paired — engine not reachable", { color = if state.connected then colors.good else colors.bad })
		Ui.button(card, "Unpair this Studio", function()
			api.token = nil
			p:SetSetting("AssetForge.token", nil)
			state.connected = false
			setStatus("Unpaired. Revoke it in AssetForge too if you no longer trust this machine.")
			render()
		end)
	else
		local code = Ui.input(card, "Pairing code (6 digits)")
		Ui.button(card, "Pair", function()
			local res = api:pair(code.Text, "Roblox Studio · " .. tostring(game.Name))
			if res.ok then
				api.token = res.data.token
				p:SetSetting("AssetForge.token", res.data.token)
				refreshStatus()
				show("library")
			else
				setStatus(res.error or "Pairing failed", "bad")
			end
		end, { primary = true })
	end

	local diag = Ui.card(scroll, 2)
	Ui.label(diag, "Diagnostics", { bold = true, size = 15 })
	local lines = {
		"Plugin " .. PLUGIN_VERSION .. " · codec " .. (if Codec.selfTest() then "OK" else "FAILED"),
		"Engine URL: " .. api.baseUrl,
		"Paired: " .. (if api.token then "yes (scoped token: library read + upload requests)" else "no"),
	}
	if state.statusInfo then
		table.insert(lines, string.format("Engine %s · %d assets · %d projects", state.statusInfo.engine_version, state.statusInfo.asset_count, #state.statusInfo.projects))
		table.insert(lines, "Open Cloud uploads: " .. (if state.statusInfo.open_cloud then "configured in the desktop app" else "not configured (manual import still works)"))
		table.insert(lines, string.format("Scale: 1 m = %.2f studs (Roblox: 1 stud = 28 cm)", state.statusInfo.studs_per_meter))
	end
	if api.lastLatency then
		table.insert(lines, string.format("Last request: %d ms", api.lastLatency))
	end
	if api.lastError then
		table.insert(lines, "<font color=\"#f87171\">Last error: " .. api.lastError .. "</font>")
	end
	Ui.label(diag, table.concat(lines, "\n"), { size = 12 })
	Ui.button(diag, "Test connection", function()
		refreshStatus()
		render()
	end)
end

local function renderSettings()
	local card = Ui.card(scroll, 1)
	Ui.label(card, "Insertion", { bold = true, size = 15 })
	Ui.label(card, "Folder (created if missing). Workspace/…, ReplicatedStorage/… or ServerStorage/…", { dim = true, size = 12 })
	local folder = Ui.input(card, "Workspace/AssetForge", setting("folder"))
	folder.FocusLost:Connect(function()
		setSetting("folder", folder.Text ~= "" and folder.Text or DEFAULTS.folder)
	end)
	Ui.label(card, "Object naming — {name} {version} {style} {category} {project}", { dim = true, size = 12 })
	local pattern = Ui.input(card, "{name}_v{version}", setting("namePattern"))
	pattern.FocusLost:Connect(function()
		setSetting("namePattern", pattern.Text ~= "" and pattern.Text or DEFAULTS.namePattern)
	end)
	Ui.label(card, "Preview texture size", { dim = true, size = 12 })
	local row = Ui.row(card)
	for _, size in { 256, 512, 1024 } do
		Ui.button(row, tostring(size), function()
			setSetting("textureSize", size)
			render()
		end, { width = 70, primary = setting("textureSize") == size })
	end
end

local function renderHelp()
	local card = Ui.card(scroll, 1)
	Ui.label(card, "Three ways to bring assets in", { bold = true, size = 15 })
	Ui.label(card, table.concat({
		"<b>1. Preview insert</b> — builds MeshParts in Studio from the AssetForge mesh (EditableMesh). Instant, great for scale checks, comparisons and blockouts. In-session geometry: use 2 or 3 for anything you publish.",
		"<b>2. Open Cloud upload</b> — request an upload here; approve it in the AssetForge desktop app (nothing is uploaded without that approval). Roblox processes and moderates it; then insert the uploaded asset. The plugin verifies the imported size against AssetForge's and rescales if the importer used a different unit.",
		"<b>3. Manual import</b> — always works: export model.fbx/glb from AssetForge and use Studio's 3D Importer (steps on each asset's page here).",
	}, "\n\n"), { size = 12 })
end

local function renderLibrary()
	local bar = Ui.row(scroll, 1)
	local search = Ui.input(bar, "Search assets…", state.query)
	search.Size = UDim2.new(1, -76, 0, 28)
	search.FocusLost:Connect(function(enter)
		state.query = search.Text
		if enter then
			loadLibrary()
			render()
		end
	end)
	Ui.button(bar, "Search", function()
		state.query = search.Text
		loadLibrary()
		render()
	end, { width = 70, primary = true })

	if state.statusInfo and #state.statusInfo.projects > 1 then
		local projects = Ui.row(scroll, 2)
		local function chip(name: string, label: string)
			Ui.button(projects, label, function()
				state.project = name
				loadLibrary()
				render()
			end, { width = 100, primary = state.project == name })
		end
		chip("", "All projects")
		for i, name in state.statusInfo.projects do
			if i <= 2 then
				chip(name, name)
			end
		end
	end

	if #state.assets == 0 then
		Ui.label(scroll, "No assets yet — generate one in AssetForge, then press Search.", { dim = true, order = 3 })
	end
	for i, asset in state.assets do
		local item = Instance.new("TextButton")
		item.Text = ""
		item.AutoButtonColor = true
		item.Size = UDim2.new(1, 0, 0, 64)
		item.BackgroundColor3 = colors.panel
		item.LayoutOrder = 10 + i
		local c = Instance.new("UICorner")
		c.CornerRadius = UDim.new(0, 8)
		c.Parent = item
		item.Parent = scroll
		local thumb = Instance.new("ImageLabel")
		thumb.BackgroundColor3 = colors.input
		thumb.Size = UDim2.fromOffset(56, 56)
		thumb.Position = UDim2.fromOffset(4, 4)
		thumb.Parent = item
		Instance.new("UICorner").Parent = thumb
		loadThumb(thumb, asset)
		local text = Ui.label(item, string.format("<b>%s</b>\n<font size=\"11\">%s · %s · v%d · %s tris</font>\n<font size=\"11\">%s</font>",
			asset.name, asset.category, asset.style, asset.current_version, tostring(asset.triangles or "?"),
			if asset.size_studs then string.format("%.1f × %.1f × %.1f studs", asset.size_studs[1], asset.size_studs[2], asset.size_studs[3]) else ""), { size = 13 })
		text.Position = UDim2.fromOffset(68, 6)
		text.Size = UDim2.new(1, -74, 0, 52)
		text.AutomaticSize = Enum.AutomaticSize.None
		item.Activated:Connect(function()
			local res = api:asset(asset.id)
			if res.ok then
				state.asset = res.data
				state.version = res.data.current_version
				state.compareWith = nil
				show("asset")
			else
				setStatus(res.error or "Failed to load asset", "bad")
			end
		end)
	end
end

local function renderAsset()
	local asset = state.asset
	if not asset then
		show("library")
		return
	end
	local v = versionOf(asset, state.version)
	Ui.button(scroll, "← Library", function()
		show("library")
	end, { width = 90, order = 0 })

	local head = Ui.card(scroll, 1)
	Ui.label(head, asset.name, { bold = true, size = 16 })
	Ui.label(head, string.format("%s · %s · project %s · status %s", asset.category, asset.style, asset.project, asset.status or "draft"), { dim = true, size = 12 })
	Ui.label(head, string.format("v%d · %d triangles · %.1f × %.1f × %.1f studs · technical score %s",
		v.version, v.triangles, v.size_studs[1], v.size_studs[2], v.size_studs[3], tostring(v.technical_score)), { size = 12 })
	if v.change_summary then
		Ui.label(head, v.change_summary, { dim = true, size = 12 })
	end
	if v.roblox_asset_id then
		Ui.label(head, string.format("Roblox asset %s · %s", v.roblox_asset_id, v.moderation or "moderation pending"), { color = colors.good, size = 12 })
	elseif v.upload_status then
		Ui.label(head, "Upload: " .. v.upload_status, { dim = true, size = 12 })
	end

	if #asset.versions > 1 then
		local vcard = Ui.card(scroll, 2)
		Ui.label(vcard, "Versions", { bold = true })
		local row = Ui.row(vcard)
		for _, ver in asset.versions do
			Ui.button(row, "v" .. ver.version, function()
				state.version = ver.version
				render()
			end, { width = 44, primary = ver.version == state.version })
		end
		Ui.label(vcard, "Compare with:", { dim = true, size = 12 })
		local crow = Ui.row(vcard)
		for _, ver in asset.versions do
			if ver.version ~= state.version then
				Ui.button(crow, "v" .. ver.version, function()
					compare(asset, state.version, ver.version)
				end, { width = 44 })
			end
		end
	end

	local actions = Ui.card(scroll, 3)
	Ui.label(actions, "Insert", { bold = true })
	Ui.button(actions, "Insert preview into " .. setting("folder"), function()
		insertPreview(asset, state.version)
	end, { primary = true })
	if v.roblox_asset_id then
		Ui.button(actions, "Insert uploaded Roblox asset", function()
			insertUploaded(asset, v)
		end, { primary = true })
	end
	Ui.button(actions, if v.upload_status == "awaiting_approval" then "Upload requested — approve in AssetForge" else "Request Open Cloud upload…", function()
		requestUpload(asset, v)
	end)

	local scale = Ui.card(scroll, 4)
	Ui.label(scale, "R15 scale preview", { bold = true })
	local handheld = Builder.isHandheld(asset.category)
	Ui.label(scale, if handheld then "Places the item in an R15 character's right hand to check proportions, grip and orientation."
		else "Stands the asset next to an R15 character to check its scale.", { dim = true, size = 12 })
	if handheld then
		local grow = Ui.row(scale)
		for i, name in Builder.GRIP_NAMES do
			Ui.button(grow, name, function()
				state.grip = i
				render()
			end, { width = 78, primary = state.grip == i })
		end
		local orow = Ui.row(scale)
		Ui.label(orow, string.format("Grip at %d%% of length", math.floor(state.gripOffset * 100)), { size = 12 }).Size = UDim2.fromOffset(150, 28)
		Ui.button(orow, "−", function()
			state.gripOffset = math.max(0, state.gripOffset - 0.05)
			render()
		end, { width = 32 })
		Ui.button(orow, "+", function()
			state.gripOffset = math.min(1, state.gripOffset + 0.05)
			render()
		end, { width = 32 })
	end
	Ui.button(scale, "Show with R15 character", function()
		r15Preview(asset, state.version)
	end)

	local manual = Ui.card(scroll, 5)
	Ui.label(manual, "Manual import (always available)", { bold = true })
	local steps = {}
	for i, s in asset.import_instructions do
		table.insert(steps, string.format("%d. %s", i, s))
	end
	Ui.label(manual, table.concat(steps, "\n"), { size = 12 })
end

local TABS = { { "library", "Library" }, { "connection", "Connection" }, { "settings", "Settings" }, { "help", "Help" } }

render = function()
	Ui.clear(tabs)
	for _, t in TABS do
		local active = state.view == t[1] or (t[1] == "library" and state.view == "asset")
		Ui.button(tabs, t[2], function()
			if t[1] == "library" and api.token then
				loadLibrary()
			end
			show(t[1])
		end, { width = 84, primary = active })
	end
	Ui.clear(scroll)
	if not api.token and state.view ~= "help" then
		state.view = "connection"
	end
	if state.view == "connection" then
		renderConnection()
	elseif state.view == "settings" then
		renderSettings()
	elseif state.view == "help" then
		renderHelp()
	elseif state.view == "asset" then
		renderAsset()
	else
		renderLibrary()
	end
end

widget:GetPropertyChangedSignal("Enabled"):Connect(function()
	if widget.Enabled and api.token then
		task.spawn(function()
			if refreshStatus() then
				loadLibrary()
			end
			render()
		end)
	end
end)

render()
if widget.Enabled and api.token then
	task.spawn(function()
		if refreshStatus() then
			loadLibrary()
		end
		render()
	end)
end
