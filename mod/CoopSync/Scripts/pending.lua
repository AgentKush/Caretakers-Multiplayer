-- Host: world changes a guest made in a zone of its own, far from the host,
-- that this game could not make because the area was not loaded here
-- (docs/world-changes-stock-take.md, section 2). Kept per world in a file of
-- their own and made through the game's own functions once the area is loaded
-- here, as npc.lua does with creatures killed far away (npcDead).
--
-- Kinds register how they are made (M.register): props.lua "gone" (an item
-- the guest took), swarms.lua "swed" (an egg sack burst or destroyed). A kind's
-- function returns true when the change was made (or is no longer to be made),
-- false to try again later.
--
-- Why these limits (think-limits-through):
--   MAX 5000: the file is read once per world and written while changes come;
--     5000 entries are about 200 KB of JSON, a few ms to encode. A guest
--     roaming for hours picks up hundreds, not thousands; past MAX the oldest
--     go first (an old change that never found its actor is the likeliest to
--     be one that can never be made, e.g. an item the host took itself).
--   A pass goes through the whole list once every EVERY (10) s at most, the
--     same pace as npcDead; an area that loads stays loaded far longer.
--   It is spread over the ticks: at most PER_TICK entries a tick, and of a
--     kind at most COST[kind] a tick. An id is a table lookup (some us); a
--     path is StaticFindObject (up to 20 ms while the world streams,
--     docs/native-plan.md), so one path a tick at most. A full list of 5000
--     takes 5000 / PER_TICK ticks: well under a minute.
--   SAVE_EVERY 5 s: the whole file is written, so not on every change; a crash
--     loses at most the last 5 s.
local M = {}

M.MAX, M.EVERY, M.SAVE_EVERY, M.PER_TICK = 5000, 10, 5, 100
-- gonp (placegone.lua) looks through every loose piece near: 20 of them cost about as
-- much as the drops of one burst; those far off cost nothing.
M.COST = { gone = 100, gonp = 20, swed = 1, pwish = 1, rep = 20 }
-- Kinds that take something away: true of an older save of this world as well. A power
-- wish is not, a switch may have been set anew since.
M.AGAIN = { gone = true, gonp = true, swed = true }
-- Seconds between two tries of a kind whose miss is dear: a power wish that
-- misses looks up paths, about 8 ms (power.lua NP.wishWait).
M.GAP = { pwish = 2, swed = 1 }

local log = require("log")
local json = require("json")
local writeWhole = require("wholefile")
local handlers = {}
local list, world, dirty, dirtyAt, passAt = nil, nil, false, 0, -100
local queue, qi = nil, 1     -- this pass's keys, and where it is
local count = 0              -- entries in list
-- Made since this world's own file was last saved: that file still holds what they took
-- away, and loaded again it needs them again. In the list's file, not in the list.
local finished = {}
-- The world was saved into a slot, and the game has not said yet that the file is written:
-- until then the lists stay with the world they were loaded from (held), and what the slot
-- held keeps its own.
local held
local triedAt = {}           -- kind -> last try (M.GAP)
M.isHost = false

local function now() return os.clock() end

local function pathOf(w)
    local st = package.loaded.store
    local dir = st and st.dir and st.dir()
    if not dir then return nil end
    -- Every name its own file: with "_" for each strange letter "Öst" and "Äst" shared one.
    local safe = tostring(w):gsub("[^%w%-_]", function(c) return string.format("=%02x", c:byte()) end)
    return dir .. "pending_" .. safe .. ".json", dir .. "pending_" .. tostring(w):gsub("[^%w%-_]", "_") .. ".json"
end

local function fileOf(w)
    if not M.isHost then return nil end
    return pathOf(w)
end

local function currentWorld()
    if not M.isHost then return "guest" end
    local lobby = package.loaded.lobby
    return lobby and lobby.world and lobby.world() or nil
end

local save

-- The list of the current world, read from its file the first time.
local function load()
    local w = currentWorld()
    if not w then return nil end
    if list and world == w then return list end
    if dirty then save() end
    list, world, dirty, count, finished, held = {}, w, false, 0, {}, nil
    local p, before = fileOf(w)
    -- The .tmp: the game died between the two last steps of a write (wholefile.lua).
    local f = p and (io.open(p, "rb") or io.open(p .. ".tmp", "rb") or io.open(before, "rb"))
    if f then
        local ok, v = pcall(json.decode, f:read("a"))
        f:close()
        if ok and type(v) == "table" then
            for k, e in pairs(v) do
                if type(e) == "table" and type(e.k) == "string" then list[k] = e count = count + 1 end
            end
        end
    end
    return list
end

function save()
    if not (list and world) then return end
    local p = fileOf(held or world)
    if not p then dirty = false return end
    local all = {}
    for k, e in pairs(finished) do all[k] = e end
    for k, e in pairs(list) do all[k] = e end
    local ok, text = pcall(json.encode, all)
    if not ok then log.error("pending: %s", tostring(text)) return end
    local done, why = writeWhole(p, text)
    if not done then
        -- Tried again after SAVE_EVERY.
        if not M.writeFailed then log.error("pending: %s could not be written: %s", p, tostring(why)) end
        dirty, dirtyAt, M.writeFailed = true, now(), true
        return
    end
    dirty, M.writeFailed = false, nil
end

function M.register(kind, fn) handlers[kind] = fn end

-- Kept for later (host only). data: a string the kind's function gets back.
-- anyGame: kept in a guest's game too, for as long as it runs: a thing of its
-- world that is only not loaded there. Never in a file: a guest's world is made
-- anew from the host's at every join.
function M.add(kind, key, data, anyGame)
    if not M.isHost and not anyGame then return end
    local t = load()
    if not t then return end
    local k = kind .. "|" .. tostring(key)
    finished[k] = nil
    if t[k] then
        t[k].d = data
    else
        -- The oldest is looked for only when full: a scan of MAX entries.
        if count >= M.MAX then
            local oldest, oldestK
            for x, e in pairs(t) do
                if not oldest or (e.at or 0) < oldest then oldest, oldestK = e.at or 0, x end
            end
            if oldestK then t[oldestK] = nil count = count - 1 end
        end
        t[k] = { k = kind, key = tostring(key), d = data, at = os.time() }
        count = count + 1
        log.debug("pending: %s %s kept until its area is loaded here", kind, tostring(key))
    end
    if not dirty then dirtyAt = now() end
    dirty = true
end

-- The thing has just come into this world: the next pass starts now.
function M.hurry(kind, key)
    if list and list[kind .. "|" .. tostring(key)] then queue, passAt = nil, -100 end
end

-- Not to be made any more (the change was made another way, or undone).
function M.clear(kind, key)
    local t = list
    local k = kind .. "|" .. tostring(key)
    if t and (t[k] or finished[k]) then
        if t[k] then count = count - 1 end
        t[k], finished[k] = nil, nil
        if not dirty then dirtyAt = now() end
        dirty = true
    end
end

-- What waits under this key, or nil.
function M.get(kind, key)
    local e = (load() or {})[kind .. "|" .. tostring(key)]
    return e and (e.d or "") or nil
end

function M.each(fn)
    for _, e in pairs(load() or {}) do fn(e.k, e.key, e.d) end
end

function M.count()
    load()
    return count
end

-- What waits belongs to the world as it was saved, not to one file's name: every autosave
-- is a file of its own ("Auto-Slot3-<time>"), and a host who went on from one found no
-- list at all, so everything the others had taken far off lay there again (measured
-- 2026-12-29). The creatures killed far off (npc.lua, npcDead) are kept by the same
-- names. Kept with a save: what waited when it was asked for.
local DEAD = "npcDead"
local function store() return package.loaded.store end
local function deadOf(w)
    local st, t, n = store(), {}, 0
    local own = st and st.getIn and st.getIn(DEAD, w)
    for k, at in pairs(type(own) == "table" and own or {}) do t[k], n = at, n + 1 end
    return n > 0 and t or nil
end
local function setDead(w, t)
    local st = store()
    if st and st.setIn and (t or deadOf(w)) then st.setIn(DEAD, w, t) end
end
local function put(w, text)
    local p, before = pathOf(w)
    if not p then return end
    os.remove(p)
    os.remove(p .. ".tmp")
    -- Nothing waits: said in the file where one of the old name could be read for it.
    if not text and before ~= p then text = "{}" end
    local done, why = true, nil
    if text then done, why = writeWhole(p, text) end
    if not done then log.error("pending: %s could not be written: %s", p, tostring(why)) end
end

-- The world whose lists are the current ones (npc.lua asks too).
function M.place()
    local w = currentWorld()
    return held and w == world and held or w
end

function M.snapshot()
    if not (M.isHost and load()) then return nil end
    local okE, text = pcall(json.encode, list)
    local made = {}
    for k, e in pairs(finished) do made[k] = e end
    return { text = okE and next(list) and text or nil, dead = deadOf(held or world), made = made }
end

-- The save `name` is written.
function M.savedAs(name, snap)
    if not (M.isHost and snap) then return end
    if name ~= world then
        put(name, snap.text)
        setDead(name, snap.dead)
        return
    end
    -- The file of the world being played: it no longer holds what was made before.
    for k, e in pairs(snap.made) do if finished[k] == e then finished[k] = nil end end
    if held then
        setDead(name, deadOf(held))
        held = nil
    end
    -- At once: the game may be closed next.
    save()
end

-- The world being played goes on under another name (being saved into that slot).
function M.carry(name)
    if not (M.isHost and load()) or name == world then return end
    if dirty then save() end
    held = held or world
    world = name
    if held == name then held = nil end
end

-- An autosave is gone.
function M.drop(name)
    if name == M.place() then return end
    local p = pathOf(name)
    if p then os.remove(p) os.remove(p .. ".tmp") end
    setDead(name)
end

-- Another world comes into this slot (from: the one that is given its name): what waited
-- for the one that was in it is not for this one. On the title screen too.
function M.newWorld(name, from)
    local p, before = pathOf(from or name)
    local f = from and p and (io.open(p, "rb") or io.open(p .. ".tmp", "rb") or io.open(before, "rb"))
    local text = f and f:read("a") or nil
    if f then f:close() end
    put(name, text)
    setDead(name, from and deadOf(from))
    if world == name then list, world, dirty, queue, count, finished, held = nil, nil, false, nil, 0, {}, nil end
end

-- Every tick: a few entries of the pass under way; a new pass every EVERY s.
function M.tick()
    if dirty and now() - dirtyAt >= M.SAVE_EVERY then save() end
    if not M.isHost and not list then return end
    local t = load()
    if not t then return end
    if not queue then
        if now() - passAt < M.EVERY or next(t) == nil then return end
        passAt = now()
        queue, qi = {}, 1
        for k in pairs(t) do queue[#queue + 1] = k end
    end
    local spent, made, done = {}, 0, 0
    while qi <= #queue and done < M.PER_TICK do
        local k = queue[qi]
        local e = t[k]
        if not e then
            qi = qi + 1
        else
            local fn, cap = handlers[e.k], M.COST[e.k] or 10
            if fn and (spent[e.k] or 0) >= cap then break end
            -- A dear kind waits its gap; the pass waits with it, in order.
            if fn and M.GAP[e.k] and now() - (triedAt[e.k] or -100) < M.GAP[e.k] then break end
            if M.GAP[e.k] then triedAt[e.k] = now() end
            qi, done = qi + 1, done + 1
            if fn then
                spent[e.k] = (spent[e.k] or 0) + 1
                local ok, res, free = pcall(fn, e.key, e.d)
                -- Not looked for at all (its place is far off): others may have the tick.
                if ok and free then spent[e.k] = spent[e.k] - 1 end
                if not ok then
                    log.error("pending %s %s: %s", e.k, e.key, tostring(res))
                elseif res then
                    t[k] = nil
                    count = count - 1
                    made = made + 1
                    if M.isHost and M.AGAIN[e.k] then finished[k] = e end
                end
            end
        end
    end
    if qi > #queue then queue = nil end
    if made > 0 then
        log("pending: %d change(s) from far zones made now that their area is loaded", made)
        if not dirty then dirtyAt = now() end
        dirty = true
    end
end

-- A new world (or none): what is unsaved goes to its file first.
function M.reset()
    if dirty then save() end
    list, world, dirty, passAt, queue, count, triedAt, finished, held = nil, nil, false, -100, nil, 0, {}, {}, nil
end

return M
