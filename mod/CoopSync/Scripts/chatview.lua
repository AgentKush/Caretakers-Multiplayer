-- How the chat (chat.lua) looks to this player: the size of its text, how dark
-- the panel behind it is, how long a message stays and whether names are plain
-- white instead of coloured (user 2026-12-31). The Multiplayer window's
-- Settings page changes them; each game keeps its own, nothing goes out.
local store = require("store")
local M = {}

M.DEFAULTS = { chatsize = 100, chatback = 85, chattime = 12, chatplain = false }
local STEPS = {
    chatsize = { 80, 100, 125, 150 },       -- percent
    chatback = { 50, 70, 85, 100 },         -- percent
    chattime = { 8, 12, 20, 40 },           -- seconds
    chatplain = { true, false },
}
-- Slate units: the font, and how wide the panel is for it.
local LOOKS = {
    [80] = { font = 13, width = 560 }, [100] = { font = 16, width = 620 },
    [125] = { font = 20, width = 720 }, [150] = { font = 24, width = 820 },
}
local SECTION = "chatView"

function M.steps(key) return STEPS[key] end

function M.takes(key, v)
    for _, s in ipairs(STEPS[key] or {}) do if s == v then return true end end
    return false
end

-- A value of the file that is none of the steps counts as the default.
function M.get(key)
    local t = store.get(SECTION)
    local v = type(t) == "table" and t[key]
    if M.takes(key, v) then return v end
    return M.DEFAULTS[key]
end

-- The window's Apply; the keys that changed.
function M.setMany(values)
    local t, changed = {}, {}
    for key in pairs(M.DEFAULTS) do
        t[key] = M.get(key)
        if M.takes(key, values[key]) and values[key] ~= t[key] then
            t[key] = values[key]
            changed[#changed + 1] = key
        end
    end
    if #changed > 0 then store.set(SECTION, t) end
    table.sort(changed)
    return changed
end

-- For chat.lua: { font, width, back (0-1), seconds, plain }.
function M.look()
    local l = LOOKS[M.get("chatsize")]
    return { font = l.font, width = l.width, back = M.get("chatback") / 100, seconds = M.get("chattime"), plain = M.get("chatplain") }
end

return M
