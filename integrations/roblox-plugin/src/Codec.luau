--!strict
-- Base64 → buffer decoding for AssetForge mesh/texture payloads (little-endian float32 / uint32 / rgba8).

local Codec = {}

local LOOKUP: { [number]: number } = {}
do
	local alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
	for i = 1, #alphabet do
		LOOKUP[string.byte(alphabet, i)] = i - 1
	end
end

function Codec.decode(text: string): buffer
	local n = #text
	local padding = 0
	if n >= 1 and string.byte(text, n) == 61 then
		padding += 1
	end
	if n >= 2 and string.byte(text, n - 1) == 61 then
		padding += 1
	end
	local outLen = (n // 4) * 3 - padding
	local out = buffer.create(math.max(outLen, 0))
	local o = 0
	for i = 1, n, 4 do
		local a, b, c, d = string.byte(text, i, i + 3)
		local va = LOOKUP[a] or 0
		local vb = LOOKUP[b] or 0
		local vc = LOOKUP[c or 61] or 0
		local vd = LOOKUP[d or 61] or 0
		local triple = bit32.bor(bit32.lshift(va, 18), bit32.lshift(vb, 12), bit32.lshift(vc, 6), vd)
		if o < outLen then
			buffer.writeu8(out, o, bit32.band(bit32.rshift(triple, 16), 255))
		end
		if o + 1 < outLen then
			buffer.writeu8(out, o + 1, bit32.band(bit32.rshift(triple, 8), 255))
		end
		if o + 2 < outLen then
			buffer.writeu8(out, o + 2, bit32.band(triple, 255))
		end
		o += 3
	end
	return out
end

-- Self-test used by the Diagnostics panel ("Codec OK").
function Codec.selfTest(): boolean
	local b = Codec.decode("AACAPw==") -- float32 1.0 little-endian
	return buffer.len(b) == 4 and buffer.readf32(b, 0) == 1
end

return Codec
