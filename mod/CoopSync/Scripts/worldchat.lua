-- World chat: everyone who plays with this mod and has joined can write to
-- each other, whatever game they are in (user 2026-12-31). coopnet keeps the
-- room (a Steam lobby, coopnet/worldchat.py); here is whether the player wants
-- it, what state it is in, who is muted. chat.lua draws it and types.
--
-- Off until the player joins: on the chat line's World tab or on the Settings
-- page, both the same switch. Works playing alone too (main.lua hands the lines
-- over before it asks for a role).
--
-- What is written, by whom and their Steam ids are never logged: a bug report
-- brings the log along.
--
--   steam|<seq>|world|join, |leave, |say|<nonce>|<text>            to coopnet
--   steam|<seq>|world|mute|<steamid>,<steamid>,...  all the muted, to coopnet:
--       it drops theirs before its limits, or they would use those up
--   steam|0|world|state|<off/joining/on/failed/nosteam>|<members>  from it
--   steam|0|world|msg|<steamid>|<name>|<text>    another player's message
--   steam|0|world|sent|<nonce>|<1/0>             what became of an own one
-- Text and names packed as chat.lua packs them.
local store = require("store")
local log = require("log")
local M = {}

M.CFG = {
    REPEAT = 30,        -- s between two "join": coopnet may have started anew
    SILENT = 75,        -- s without a word on the state: it is not known any more
    ANSWER = 15,        -- s in which coopnet says what became of a message
    WINDOW = 10, FROM_ONE = 20, FROM_ALL = 40,  -- messages taken in WINDOW s
}
-- The Settings page's rules (mpwindow.lua keeper, as marks.lua).
M.DEFAULTS = { worldchat = false }
local SECTION = "worldChat"
local STATES = { off = true, joining = true, on = true, failed = true, nosteam = true }

local net
local on, muted = false, {}         -- muted: Steam id -> name
local state, members = "off", 0
local joinAt, heardAt = nil, 0      -- os.clock of the last "join", of the last state
local pending, nonce = {}, 0        -- nonce -> { text, at }
local muteSaid = false              -- coopnet was told of someone muted: an empty list is news too
local heard, heardAll = {}, {}      -- Steam id -> times of its messages; everyone's
-- Set by chat.lua: a message came (id, name, text); an own one failed
-- (nonce, text, known); the player left; everyone was unmuted.
M.onMessage, M.onFailed, M.onLeft, M.onUnmuted = nil, nil, nil, nil

local function save()
    local t = { on = on, muted = {} }
    for id, name in pairs(muted) do t.muted[id] = name end
    store.set(SECTION, t)
end

function M.ready() return net ~= nil end

function M.get() return on end
function M.steps() return { true, false } end
function M.takes(key, v) return key == "worldchat" and type(v) == "boolean" end

-- What the player sees: "off", "joining", "on", "failed" or "nosteam".
function M.state() return on and (state == "off" and "joining" or state) or "off" end
function M.members() return M.state() == "on" and members or 0 end

local function sayMuted()
    local ids = {}
    for id in pairs(muted) do ids[#ids + 1] = id end
    if #ids == 0 and not muteSaid then return end
    muteSaid = true
    table.sort(ids)
    net.send("steam", "world", "mute", table.concat(ids, ","))
end

local function join()
    joinAt = os.clock()
    net.send("steam", "world", "join")
    sayMuted()
end

function M.set(want)
    want = want and true or false
    if not net or want == on then return false end
    on, state, members = want, "off", 0
    save()
    log("world chat: %s", on and "joined by the player" or "left by the player")
    if on then
        heardAt = os.clock()
        join()
    else
        joinAt, pending, heard, heardAll = nil, {}, {}, {}
        net.send("steam", "world", "leave")
        if M.onLeft then M.onLeft() end
    end
    return true
end

-- The window's Apply; the keys that changed.
function M.setMany(values)
    local v = values.worldchat
    if M.takes("worldchat", v) and M.set(v) then return { "worldchat" } end
    return {}
end

function M.isMuted(id) return id ~= nil and muted[id] ~= nil end
function M.setMuted(id, name, off)
    muted[id] = off and (name or "") or nil
    save()
    if on then sayMuted() end
end
function M.mutedCount()
    local n = 0
    for _ in pairs(muted) do n = n + 1 end
    return n
end
function M.unmuteAll()
    local n = M.mutedCount()
    muted = {}
    if n > 0 then
        save()
        if on then sayMuted() end
        if M.onUnmuted then M.onUnmuted() end
    end
    return n
end

-- An own message on its way; its number. coopnet says what became of it.
function M.say(text)
    nonce = nonce + 1
    pending[nonce] = { text = text, at = os.clock() }
    net.send("steam", "world", "say", nonce, require("chat").pack(text))
    return nonce
end

-- known: coopnet said so; else no word came at all.
local function failed(n, known)
    local p = pending[n]
    pending[n] = nil
    if p and M.onFailed then M.onFailed(n, p.text, known) end
end

-- Those of the last WINDOW s; whether one more fits, noted by the caller.
local function room(times, most, t)
    for i = #times, 1, -1 do if t - times[i] >= M.CFG.WINDOW then table.remove(times, i) end end
    return #times < most
end

local function take(id, name, text)
    if not (id and #id <= 20 and id:find("^%d+$") and name and text) or M.isMuted(id) then return end
    local t = os.clock()
    local own = heard[id] or {}
    if not (room(own, M.CFG.FROM_ONE, t) and room(heardAll, M.CFG.FROM_ALL, t)) then return end
    own[#own + 1], heardAll[#heardAll + 1] = t, t
    heard[id] = own
    local chat = require("chat")
    if M.onMessage then M.onMessage(id, chat.unpack(name), chat.unpack(text)) end
end

function M.handle(msg)
    if msg[1] ~= "steam" or msg.from then return false end
    -- coopnet has started anew and emptied its inbox: asked again at once.
    if msg[3] == "me" then joinAt = nil end
    if msg[3] ~= "world" then return false end
    local what = msg[4]
    if what == "state" and STATES[msg[5]] then
        local was = state
        state, members, heardAt = msg[5], tonumber(msg[6]) or 0, os.clock()
        if state ~= was then log.debug("world chat: %s", state) end
        -- A "leave" that got lost: still in the room.
        if not on and (state == "on" or state == "joining") then net.send("steam", "world", "leave") end
    elseif what == "msg" and on then
        take(msg[5], msg[6], msg[7])
    elseif what == "sent" then
        local n = tonumber(msg[5])
        if n and msg[6] == "1" then pending[n] = nil elseif n then failed(n, true) end
    end
    return true
end

-- Every tick, also on the title screen and playing alone.
function M.tick()
    if not net then return end
    local t = os.clock()
    if on then
        if not joinAt or t - joinAt >= M.CFG.REPEAT then join() end
        if state ~= "off" and t - heardAt >= M.CFG.SILENT then state, members = "off", 0 end
    end
    for n, p in pairs(pending) do
        if t - p.at >= M.CFG.ANSWER then
            failed(n, false)
            break       -- the table changed: the next one next tick
        end
    end
    -- Who has been quiet is forgotten: the table grows with everyone who wrote.
    for id, times in pairs(heard) do
        if t - (times[#times] or 0) >= M.CFG.WINDOW then heard[id] = nil end
    end
end

function M.init(netModule, logFn)
    net, log = netModule, log.of(logFn)
    local t = store.get(SECTION)
    t = type(t) == "table" and t or {}
    on, muted = t.on == true, {}
    for id, name in pairs(type(t.muted) == "table" and t.muted or {}) do
        if type(id) == "string" and type(name) == "string" then muted[id] = name end
    end
    state, members, joinAt, pending, heard, heardAll = "off", 0, nil, {}, {}, {}
end

return M
