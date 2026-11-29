--!strict
-- Authenticated local connection to the AssetForge desktop engine.
-- The plugin only ever holds a *scoped* plugin token (library read + upload requests). It never sees the
-- desktop app's own token or the Roblox Open Cloud key, and it cannot approve uploads.

local HttpService = game:GetService("HttpService")

export type Result = { ok: boolean, status: number, data: any, error: string?, ms: number }

local Api = {}
Api.__index = Api

export type Api = typeof(setmetatable(
	{} :: { baseUrl: string, token: string?, lastError: string?, lastLatency: number? },
	Api
))

function Api.new(baseUrl: string, token: string?): Api
	return setmetatable({ baseUrl = baseUrl, token = token, lastError = nil, lastLatency = nil }, Api)
end

function Api.request(self: Api, method: string, path: string, body: any?): Result
	local headers: { [string]: string } = { ["Content-Type"] = "application/json" }
	if self.token then
		headers["X-AssetForge-Plugin"] = self.token
	end
	local started = os.clock()
	local ok, response = pcall(function()
		return HttpService:RequestAsync({
			Url = self.baseUrl .. path,
			Method = method,
			Headers = headers,
			Body = if body ~= nil then HttpService:JSONEncode(body) else nil,
		})
	end)
	local ms = math.floor((os.clock() - started) * 1000)
	self.lastLatency = ms
	if not ok then
		local message = tostring(response)
		if string.find(message, "Http requests are not enabled") or string.find(message, "permission") then
			message ..= " — allow AssetForge to reach 127.0.0.1 in Plugin Management (HTTP permission)."
		elseif string.find(message, "ConnectFail") or string.find(message, "refused") then
			message = "Cannot reach AssetForge at " .. self.baseUrl .. " — is the desktop app running?"
		end
		self.lastError = message
		return { ok = false, status = 0, data = nil, error = message, ms = ms }
	end
	local data = nil
	if response.Body and #response.Body > 0 then
		local decoded, value = pcall(function()
			return HttpService:JSONDecode(response.Body)
		end)
		data = if decoded then value else response.Body
	end
	if not response.Success then
		local detail = if type(data) == "table" and data.detail then tostring(data.detail) else response.StatusMessage
		self.lastError = detail
		return { ok = false, status = response.StatusCode, data = data, error = detail, ms = ms }
	end
	self.lastError = nil
	return { ok = true, status = response.StatusCode, data = data, error = nil, ms = ms }
end

local function encode(value: string): string
	return HttpService:UrlEncode(value)
end

function Api.pair(self: Api, code: string, label: string): Result
	return self:request("POST", "/roblox/plugin/pair", { code = code, label = label })
end

function Api.status(self: Api): Result
	return self:request("GET", "/roblox/plugin/status")
end

function Api.assets(self: Api, query: string?, project: string?, status: string?): Result
	local parts = { "limit=80" }
	if query and query ~= "" then
		table.insert(parts, "q=" .. encode(query))
	end
	if project and project ~= "" then
		table.insert(parts, "project=" .. encode(project))
	end
	if status and status ~= "" then
		table.insert(parts, "status=" .. encode(status))
	end
	return self:request("GET", "/roblox/plugin/assets?" .. table.concat(parts, "&"))
end

function Api.asset(self: Api, id: string): Result
	return self:request("GET", "/roblox/plugin/assets/" .. id)
end

function Api.mesh(self: Api, id: string, version: number): Result
	return self:request("GET", string.format("/roblox/plugin/assets/%s/v/%d/mesh", id, version))
end

function Api.image(self: Api, id: string, version: number, map: string, size: number): Result
	return self:request("GET", string.format("/roblox/plugin/assets/%s/v/%d/image/%s?size=%d", id, version, map, size))
end

function Api.requestUpload(self: Api, id: string, version: number): Result
	return self:request("POST", string.format("/roblox/plugin/assets/%s/v/%d/upload-request", id, version))
end

function Api.upload(self: Api, uploadId: string): Result
	return self:request("GET", "/roblox/plugin/uploads/" .. uploadId)
end

return Api
