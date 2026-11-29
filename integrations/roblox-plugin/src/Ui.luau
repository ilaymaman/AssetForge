--!strict
-- Tiny UI kit for the dock widget: follows the Studio theme, with AssetForge's amber accent.

local Ui = {}

local ACCENT = Color3.fromRGB(245, 158, 11)
local ACCENT_TEXT = Color3.fromRGB(28, 20, 8)

local function theme(color: Enum.StudioStyleGuideColor, modifier: Enum.StudioStyleGuideModifier?): Color3
	local ok, value = pcall(function()
		return (settings() :: any).Studio.Theme:GetColor(color, modifier)
	end)
	return if ok then value else Color3.fromRGB(46, 46, 46)
end

function Ui.colors()
	return {
		bg = theme(Enum.StudioStyleGuideColor.MainBackground),
		panel = theme(Enum.StudioStyleGuideColor.Item),
		input = theme(Enum.StudioStyleGuideColor.InputFieldBackground),
		border = theme(Enum.StudioStyleGuideColor.Border),
		text = theme(Enum.StudioStyleGuideColor.MainText),
		dim = theme(Enum.StudioStyleGuideColor.DimmedText),
		accent = ACCENT,
		accentText = ACCENT_TEXT,
		good = Color3.fromRGB(74, 222, 128),
		bad = Color3.fromRGB(248, 113, 113),
	}
end

local function corner(parent: Instance, radius: number?)
	local c = Instance.new("UICorner")
	c.CornerRadius = UDim.new(0, radius or 6)
	c.Parent = parent
end

function Ui.pad(parent: Instance, px: number)
	local p = Instance.new("UIPadding")
	p.PaddingTop = UDim.new(0, px)
	p.PaddingBottom = UDim.new(0, px)
	p.PaddingLeft = UDim.new(0, px)
	p.PaddingRight = UDim.new(0, px)
	p.Parent = parent
end

function Ui.list(parent: Instance, gap: number?, horizontal: boolean?): UIListLayout
	local l = Instance.new("UIListLayout")
	l.Padding = UDim.new(0, gap or 6)
	l.SortOrder = Enum.SortOrder.LayoutOrder
	l.FillDirection = if horizontal then Enum.FillDirection.Horizontal else Enum.FillDirection.Vertical
	l.Parent = parent
	return l
end

function Ui.frame(parent: Instance, height: number?, order: number?): Frame
	local f = Instance.new("Frame")
	f.BackgroundTransparency = 1
	f.Size = if height then UDim2.new(1, 0, 0, height) else UDim2.fromScale(1, 0)
	if not height then
		f.AutomaticSize = Enum.AutomaticSize.Y
	end
	f.LayoutOrder = order or 0
	f.Parent = parent
	return f
end

function Ui.card(parent: Instance, order: number?): Frame
	local c = Ui.colors()
	local f = Ui.frame(parent, nil, order)
	f.BackgroundTransparency = 0
	f.BackgroundColor3 = c.panel
	corner(f, 8)
	local s = Instance.new("UIStroke")
	s.Color = c.border
	s.Transparency = 0.3
	s.Parent = f
	Ui.pad(f, 8)
	Ui.list(f, 6)
	return f
end

export type LabelOpts = { size: number?, bold: boolean?, dim: boolean?, color: Color3?, order: number? }
export type ButtonOpts = { primary: boolean?, width: number?, order: number? }

function Ui.label(parent: Instance, text: string, opts: LabelOpts?): TextLabel
	local o: LabelOpts = opts or ({} :: LabelOpts)
	local c = Ui.colors()
	local t = Instance.new("TextLabel")
	t.BackgroundTransparency = 1
	t.Size = UDim2.fromScale(1, 0)
	t.AutomaticSize = Enum.AutomaticSize.Y
	t.TextWrapped = true
	t.RichText = true
	t.TextXAlignment = Enum.TextXAlignment.Left
	t.Font = if o.bold then Enum.Font.GothamBold else Enum.Font.Gotham
	t.TextSize = o.size or 13
	t.TextColor3 = o.color or (if o.dim then c.dim else c.text)
	t.Text = text
	t.LayoutOrder = o.order or 0
	t.Parent = parent
	return t
end

function Ui.button(parent: Instance, text: string, onClick: () -> (), opts: ButtonOpts?): TextButton
	local o: ButtonOpts = opts or ({} :: ButtonOpts)
	local c = Ui.colors()
	local b = Instance.new("TextButton")
	b.AutoButtonColor = true
	b.Size = if o.width then UDim2.fromOffset(o.width, 28) else UDim2.new(1, 0, 0, 28)
	b.BackgroundColor3 = if o.primary then c.accent else c.input
	b.TextColor3 = if o.primary then c.accentText else c.text
	b.Font = if o.primary then Enum.Font.GothamBold else Enum.Font.GothamMedium
	b.TextSize = 13
	b.Text = text
	b.LayoutOrder = o.order or 0
	corner(b)
	b.Parent = parent
	local busy = false
	b.Activated:Connect(function()
		if busy then
			return
		end
		busy = true
		local ok, err = pcall(function()
			onClick()
		end)
		busy = false
		if not ok then
			warn("[AssetForge] " .. tostring(err))
		end
	end)
	return b
end

function Ui.input(parent: Instance, placeholder: string, value: string?, order: number?): TextBox
	local c = Ui.colors()
	local t = Instance.new("TextBox")
	t.Size = UDim2.new(1, 0, 0, 28)
	t.BackgroundColor3 = c.input
	t.TextColor3 = c.text
	t.PlaceholderColor3 = c.dim
	t.PlaceholderText = placeholder
	t.Text = value or ""
	t.ClearTextOnFocus = false
	t.Font = Enum.Font.Gotham
	t.TextSize = 13
	t.TextXAlignment = Enum.TextXAlignment.Left
	t.LayoutOrder = order or 0
	corner(t)
	Ui.pad(t, 6)
	t.Parent = parent
	return t
end

function Ui.row(parent: Instance, order: number?): Frame
	local f = Ui.frame(parent, 28, order)
	Ui.list(f, 6, true)
	return f
end

function Ui.scroll(parent: Instance): ScrollingFrame
	local s = Instance.new("ScrollingFrame")
	s.BackgroundTransparency = 1
	s.BorderSizePixel = 0
	s.Size = UDim2.fromScale(1, 1)
	s.CanvasSize = UDim2.new()
	s.AutomaticCanvasSize = Enum.AutomaticSize.Y
	s.ScrollBarThickness = 6
	s.ScrollingDirection = Enum.ScrollingDirection.Y
	s.Parent = parent
	return s
end

function Ui.clear(container: Instance)
	for _, child in container:GetChildren() do
		if not child:IsA("UIListLayout") and not child:IsA("UIPadding") then
			child:Destroy()
		end
	end
end

return Ui
