--!strict
-- Turns AssetForge payloads into Roblox instances.
--   * Preview insertion: EditableMesh → MeshPart (one per material group), vertex colours, and a SurfaceAppearance
--     built from EditableImages when the version has baked PBR maps.
--   * Uploaded insertion: InsertService:LoadAsset on the Open Cloud asset id, then scale-checked against the
--     expected size in studs (the importer's unit handling is verified, not assumed).
--   * R15 scale preview and side-by-side comparison.

local AssetService = game:GetService("AssetService")
local InsertService = game:GetService("InsertService")
local Players = game:GetService("Players")

local Codec = require(script.Parent.Codec)

local Builder = {}

local HANDHELD = {
	sword = true, axe = true, pickaxe = true, hammer = true, staff = true, wand = true, tool = true, weapon = true,
	dagger = true, spear = true, mace = true, scythe = true, shovel = true, sickle = true, torch = true, gun = true,
	blaster = true, bow = true, key = true, harvesting_tool = true,
}

function Builder.isHandheld(category: string?): boolean
	if not category then
		return false
	end
	local c = string.lower(category)
	if HANDHELD[c] then
		return true
	end
	for word in pairs(HANDHELD) do
		if string.find(c, word, 1, true) then
			return true
		end
	end
	return false
end

-- ------------------------------------------------------------------------------------------------ folders/naming
function Builder.resolveFolder(path: string): Instance
	local current: Instance = workspace
	local segments = string.split(path, "/")
	local first = segments[1]
	if first == "Workspace" or first == "workspace" or first == "" then
		table.remove(segments, 1)
	elseif first == "ReplicatedStorage" or first == "ServerStorage" then
		current = game:FindService(first) or current
		table.remove(segments, 1)
	end
	for _, name in segments do
		if name ~= "" then
			local existing = current:FindFirstChild(name)
			if existing then
				current = existing
			else
				local folder = Instance.new("Folder")
				folder.Name = name
				folder.Parent = current
				current = folder
			end
		end
	end
	return current
end

function Builder.formatName(pattern: string, asset: any, version: number): string
	local name = pattern
	name = string.gsub(name, "{name}", (string.gsub(asset.name or "Asset", "%%", "")))
	name = string.gsub(name, "{version}", tostring(version))
	name = string.gsub(name, "{style}", tostring(asset.style or ""))
	name = string.gsub(name, "{category}", tostring(asset.category or ""))
	name = string.gsub(name, "{project}", tostring(asset.project or ""))
	return string.sub(name, 1, 100)
end

-- Where to drop new models: on whatever the camera looks at, or in front of it.
function Builder.insertionCFrame(): CFrame
	local camera = workspace.CurrentCamera
	local origin = camera.CFrame.Position
	local direction = camera.CFrame.LookVector * 200
	local hit = workspace:Raycast(origin, direction)
	local position = if hit then hit.Position else origin + camera.CFrame.LookVector * 12
	local flat = Vector3.new(camera.CFrame.LookVector.X, 0, camera.CFrame.LookVector.Z)
	if flat.Magnitude < 1e-3 then
		flat = Vector3.new(0, 0, -1)
	end
	-- face the camera: the asset's front (-Z) looks back at the viewer
	return CFrame.lookAt(position, position - flat.Unit)
end

-- ------------------------------------------------------------------------------------------------ images
function Builder.editableImage(payload: any): EditableImage
	local pixels = Codec.decode(payload.pixels)
	local size = Vector2.new(payload.width, payload.height)
	local image = AssetService:CreateEditableImage({ Size = size })
	image:WritePixelsBuffer(Vector2.zero, size, pixels)
	return image
end

-- ------------------------------------------------------------------------------------------------ meshes
local function readGroup(group: any, positions: buffer, normals: buffer, uvs: buffer, colors: buffer, indices: buffer)
	local vs = group.vertex_start
	local vc = group.vertex_count
	local minV = Vector3.new(math.huge, math.huge, math.huge)
	local maxV = Vector3.new(-math.huge, -math.huge, -math.huge)
	for v = vs, vs + vc - 1 do
		local p = Vector3.new(buffer.readf32(positions, v * 12), buffer.readf32(positions, v * 12 + 4), buffer.readf32(positions, v * 12 + 8))
		minV = minV:Min(p)
		maxV = maxV:Max(p)
	end
	local center = (minV + maxV) / 2
	local size = maxV - minV

	local em = AssetService:CreateEditableMesh({})
	local vIds, nIds, uvIds, cIds = table.create(vc), table.create(vc), table.create(vc), table.create(vc)
	for k = 0, vc - 1 do
		local v = vs + k
		local p = Vector3.new(buffer.readf32(positions, v * 12), buffer.readf32(positions, v * 12 + 4), buffer.readf32(positions, v * 12 + 8))
		vIds[k + 1] = em:AddVertex(p - center) -- centred: the MeshPart origin is the group's box centre
		nIds[k + 1] = em:AddNormal(Vector3.new(buffer.readf32(normals, v * 12), buffer.readf32(normals, v * 12 + 4), buffer.readf32(normals, v * 12 + 8)))
		uvIds[k + 1] = em:AddUV(Vector2.new(buffer.readf32(uvs, v * 8), buffer.readf32(uvs, v * 8 + 4)))
		cIds[k + 1] = em:AddColor(
			Color3.fromRGB(buffer.readu8(colors, v * 4), buffer.readu8(colors, v * 4 + 1), buffer.readu8(colors, v * 4 + 2)),
			buffer.readu8(colors, v * 4 + 3) / 255
		)
	end
	local is = group.index_start
	for t = 0, group.index_count // 3 - 1 do
		local a = buffer.readu32(indices, (is + t * 3) * 4) - vs + 1
		local b = buffer.readu32(indices, (is + t * 3 + 1) * 4) - vs + 1
		local c = buffer.readu32(indices, (is + t * 3 + 2) * 4) - vs + 1
		local face = em:AddTriangle(vIds[a], vIds[b], vIds[c])
		em:SetFaceNormals(face, { nIds[a], nIds[b], nIds[c] })
		em:SetFaceUVs(face, { uvIds[a], uvIds[b], uvIds[c] })
		em:SetFaceColors(face, { cIds[a], cIds[b], cIds[c] })
	end
	return em, center, size
end

local function robloxMaterial(group: any): Enum.Material
	local name = string.lower(group.material or "")
	if group.metallic and group.metallic > 0.5 then
		return Enum.Material.Metal
	elseif string.find(name, "wood") then
		return Enum.Material.Wood
	elseif string.find(name, "stone") or string.find(name, "rock") then
		return Enum.Material.Slate
	elseif string.find(name, "glass") or string.find(name, "gem") or string.find(name, "crystal") then
		return Enum.Material.Glass
	elseif string.find(name, "fabric") or string.find(name, "cloth") or string.find(name, "leather") then
		return Enum.Material.Fabric
	end
	return Enum.Material.SmoothPlastic
end

export type Maps = { color: any?, normal: any?, roughness: any?, metalness: any? }

-- Build a Model from a mesh payload. Returns model, list of warnings.
function Builder.buildPreview(asset: any, version: number, mesh: any, maps: Maps, name: string): (Model, { string })
	local warnings = {}
	local positions = Codec.decode(mesh.positions)
	local normals = Codec.decode(mesh.normals)
	local uvs = Codec.decode(mesh.uvs)
	local colors = Codec.decode(mesh.colors)
	local indices = Codec.decode(mesh.indices)

	local surface: SurfaceAppearance? = nil
	if maps.color then
		local ok, err = pcall(function()
			local sa = Instance.new("SurfaceAppearance")
			sa.ColorMapContent = Content.fromObject(Builder.editableImage(maps.color))
			if maps.normal then
				sa.NormalMapContent = Content.fromObject(Builder.editableImage(maps.normal))
			end
			if maps.roughness then
				sa.RoughnessMapContent = Content.fromObject(Builder.editableImage(maps.roughness))
			end
			if maps.metalness then
				sa.MetalnessMapContent = Content.fromObject(Builder.editableImage(maps.metalness))
			end
			surface = sa
		end)
		if not ok then
			table.insert(warnings, "SurfaceAppearance from EditableImage failed (" .. tostring(err) .. "); using vertex colours.")
		end
	end

	local model = Instance.new("Model")
	model.Name = name
	for i, group in mesh.groups do
		local em, center, size = readGroup(group, positions, normals, uvs, colors, indices)
		local ok, part = pcall(function()
			return AssetService:CreateMeshPartAsync(Content.fromObject(em))
		end)
		if not ok then
			model:Destroy()
			error("Could not create a MeshPart from the generated mesh: " .. tostring(part)
				.. " — if Studio blocks mesh APIs, enable Game Settings → Security → Allow Mesh / Image APIs, or use an Open Cloud upload / manual import.", 0)
		end
		local mp = part :: MeshPart
		mp.Name = if #mesh.groups == 1 then name else string.format("%s_%s", name, group.material or tostring(i))
		mp.Anchored = true
		mp.Size = Vector3.new(math.max(size.X, 0.01), math.max(size.Y, 0.01), math.max(size.Z, 0.01))
		mp.CFrame = CFrame.new(center)
		if group.textured and surface then
			mp.Color = Color3.new(1, 1, 1)
			surface:Clone().Parent = mp
		else
			mp.Color = Color3.fromRGB(group.color[1], group.color[2], group.color[3])
			mp.Material = robloxMaterial(group)
		end
		mp.Parent = model
	end
	model.WorldPivot = CFrame.new() -- AssetForge pivots: bottom centre of the asset
	Builder.tag(model, asset, version, "preview", nil)
	return model, warnings
end

function Builder.tag(model: Model, asset: any, version: number, source: string, robloxAssetId: string?)
	model:SetAttribute("AssetForgeId", asset.id)
	model:SetAttribute("AssetForgeVersion", version)
	model:SetAttribute("AssetForgeStyle", asset.style)
	model:SetAttribute("AssetForgeCategory", asset.category)
	model:SetAttribute("AssetForgeSource", source)
	if robloxAssetId then
		model:SetAttribute("RobloxAssetId", robloxAssetId)
	end
end

-- ------------------------------------------------------------------------------------------------ uploaded assets
-- Loads an Open Cloud asset and verifies its size against AssetForge's expected size in studs.
function Builder.loadUploaded(assetId: string, expected: { number }?): (Model, string?)
	local ok, result = pcall(function()
		return InsertService:LoadAsset(tonumber(assetId) :: number)
	end)
	local root: Instance
	if ok then
		root = result
	else
		local ok2, objects = pcall(function()
			return game:GetObjects("rbxassetid://" .. assetId)
		end)
		if not ok2 or #objects == 0 then
			error("Could not load Roblox asset " .. assetId .. " (still in moderation, or not owned by you): " .. tostring(result), 0)
		end
		root = objects[1]
	end
	local model: Model
	if root:IsA("Model") and #root:GetChildren() == 1 and root:GetChildren()[1]:IsA("Model") then
		model = root:GetChildren()[1] :: Model
		model.Parent = nil
		root:Destroy()
	elseif root:IsA("Model") then
		model = root
	else
		model = Instance.new("Model")
		root.Parent = model
	end
	for _, d in model:GetDescendants() do
		if d:IsA("BasePart") then
			d.Anchored = true
		end
	end
	local note = nil
	if expected and expected[2] and expected[2] > 0 then
		local actual = model:GetExtentsSize()
		local factor = math.max(expected[1], expected[2], expected[3]) / math.max(actual.X, actual.Y, actual.Z)
		if math.abs(factor - 1) > 0.02 then
			model:ScaleTo(model:GetScale() * factor)
			note = string.format("Importer scale differed by ×%.2f — rescaled to the AssetForge size.", factor)
		end
	end
	-- bottom-centre pivot like the source asset
	local cf, size = model:GetBoundingBox()
	model.WorldPivot = CFrame.new(cf.Position - Vector3.new(0, size.Y / 2, 0))
	return model, note
end

function Builder.place(model: Model, folder: Instance, at: CFrame)
	model:PivotTo(at)
	model.Parent = folder
end

-- ------------------------------------------------------------------------------------------------ comparison
function Builder.label(model: Model, text: string)
	local _, size = model:GetBoundingBox()
	local attach = Instance.new("Attachment")
	local primary = model:FindFirstChildWhichIsA("BasePart", true)
	if not primary then
		return
	end
	attach.Name = "AssetForgeLabel"
	attach.WorldPosition = model:GetPivot().Position + Vector3.new(0, size.Y + 1, 0)
	attach.Parent = primary
	local gui = Instance.new("BillboardGui")
	gui.Size = UDim2.fromOffset(160, 28)
	gui.AlwaysOnTop = true
	gui.Adornee = attach
	gui.Parent = attach
	local t = Instance.new("TextLabel")
	t.Size = UDim2.fromScale(1, 1)
	t.BackgroundColor3 = Color3.fromRGB(28, 24, 20)
	t.BackgroundTransparency = 0.15
	t.TextColor3 = Color3.fromRGB(255, 196, 102)
	t.Font = Enum.Font.GothamBold
	t.TextSize = 14
	t.Text = text
	t.Parent = gui
	Instance.new("UICorner").Parent = t
end

-- ------------------------------------------------------------------------------------------------ R15 preview
local R15_PARTS: { { name: string, size: Vector3, offset: Vector3 } } = {
	-- name, size, offset (from HumanoidRootPart centre), roughly matching the default R15 proportions
	{ name = "Head", size = Vector3.new(1.2, 1.2, 1.2), offset = Vector3.new(0, 1.6, 0) },
	{ name = "UpperTorso", size = Vector3.new(2, 1.6, 1), offset = Vector3.new(0, 0.2, 0) },
	{ name = "LowerTorso", size = Vector3.new(2, 0.4, 1), offset = Vector3.new(0, -0.8, 0) },
	{ name = "LeftUpperArm", size = Vector3.new(1, 1.2, 1), offset = Vector3.new(-1.5, 0.4, 0) },
	{ name = "LeftLowerArm", size = Vector3.new(1, 1.1, 1), offset = Vector3.new(-1.5, -0.75, 0) },
	{ name = "LeftHand", size = Vector3.new(1, 0.3, 1), offset = Vector3.new(-1.5, -1.45, 0) },
	{ name = "RightUpperArm", size = Vector3.new(1, 1.2, 1), offset = Vector3.new(1.5, 0.4, 0) },
	{ name = "RightLowerArm", size = Vector3.new(1, 1.1, 1), offset = Vector3.new(1.5, -0.75, 0) },
	{ name = "RightHand", size = Vector3.new(1, 0.3, 1), offset = Vector3.new(1.5, -1.45, 0) },
	{ name = "LeftUpperLeg", size = Vector3.new(1, 1.2, 1), offset = Vector3.new(-0.5, -1.6, 0) },
	{ name = "LeftLowerLeg", size = Vector3.new(1, 1.1, 1), offset = Vector3.new(-0.5, -2.75, 0) },
	{ name = "LeftFoot", size = Vector3.new(1, 0.3, 1), offset = Vector3.new(-0.5, -3.45, 0) },
	{ name = "RightUpperLeg", size = Vector3.new(1, 1.2, 1), offset = Vector3.new(0.5, -1.6, 0) },
	{ name = "RightLowerLeg", size = Vector3.new(1, 1.1, 1), offset = Vector3.new(0.5, -2.75, 0) },
	{ name = "RightFoot", size = Vector3.new(1, 0.3, 1), offset = Vector3.new(0.5, -3.45, 0) },
}

local function mannequin(): Model
	local rig = Instance.new("Model")
	rig.Name = "R15 Mannequin"
	local root = Instance.new("Part")
	root.Name = "HumanoidRootPart"
	root.Size = Vector3.new(2, 2, 1)
	root.Transparency = 1
	root.Anchored = true
	root.Parent = rig
	rig.PrimaryPart = root
	for _, spec in R15_PARTS do
		local p = Instance.new("Part")
		p.Name = spec.name
		p.Size = spec.size
		p.CFrame = CFrame.new(spec.offset)
		p.Anchored = true
		p.Color = Color3.fromRGB(163, 162, 165)
		p.Material = Enum.Material.SmoothPlastic
		p.Parent = rig
	end
	local grip = Instance.new("Attachment")
	grip.Name = "RightGripAttachment"
	grip.Position = Vector3.new(0, -0.15, 0)
	grip.Parent = rig:FindFirstChild("RightHand")
	return rig
end

-- A real R15 rig from a default HumanoidDescription when the engine allows it here, else a proportional mannequin.
function Builder.r15Rig(): (Model, boolean)
	local ok, rig = pcall(function()
		return Players:CreateHumanoidModelFromDescription(Instance.new("HumanoidDescription"), Enum.HumanoidRigType.R15)
	end)
	if ok and rig then
		local m = rig :: Model
		m.Name = "R15 Preview"
		for _, d in m:GetDescendants() do
			if d:IsA("BasePart") then
				d.Anchored = true
			end
		end
		return m, true
	end
	return mannequin(), false
end

local GRIPS = {
	CFrame.Angles(-math.pi / 2, 0, 0), -- long axis points forward (swords, tools)
	CFrame.Angles(0, 0, 0), -- long axis points up (torches, staffs)
	CFrame.Angles(math.pi / 2, 0, 0), -- long axis points back/down
	CFrame.Angles(-math.pi / 2, 0, math.pi / 2), -- flat (shields, books)
}
Builder.GRIP_NAMES = { "Forward", "Upright", "Reversed", "Flat" }

-- Places `item` (pivot = bottom centre) in the rig's right hand. gripIndex picks the orientation, gripOffset
-- (0..1) is where along the item's length the hand holds it.
function Builder.holdInHand(rig: Model, item: Model, gripIndex: number, gripOffset: number)
	local hand = rig:FindFirstChild("RightHand", true) :: BasePart?
	if not hand then
		return
	end
	local attach = hand:FindFirstChild("RightGripAttachment") :: Attachment?
	local handCF = if attach then attach.WorldCFrame else hand.CFrame
	local _, size = item:GetBoundingBox()
	local along = size.Y * gripOffset
	item:PivotTo(handCF * GRIPS[gripIndex] * CFrame.new(0, -along, 0))
	local primary = item:FindFirstChildWhichIsA("BasePart", true)
	if primary then
		local weld = Instance.new("WeldConstraint")
		weld.Part0 = hand
		weld.Part1 = primary
		weld.Parent = primary
	end
end

function Builder.characterHeight(rig: Model): number
	local _, size = rig:GetBoundingBox()
	return size.Y
end

return Builder
