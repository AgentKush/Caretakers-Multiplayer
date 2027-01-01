-- Loose loot has no name the games share: taken by one player, it goes out as item
-- and place (props.lua, id "0"). A game that has nothing loaded at that place found
-- none of its own there and forgot it, and the piece lay there again for whoever came
-- by later (upstream 0.2.65). Such a removal is kept here (pending.lua: the host's with
-- its world, a guest's for as long as it plays) and done once the place is loaded.
--
-- One removal takes one piece, an own one no other game knows, within a metre
-- (drops.nearLoose, LOOSE.GONE). Upstream looks 15 m around. Even 6 m took a neighbour
-- in the tests: a piece that lay elsewhere in two games was taken in both and told
-- twice. One that rolled further here stays.
--
-- After a load nothing tells what a player had dropped there meanwhile from what the
-- game laid: all that is in the save has an id, and the names of the session are gone.
-- So a drop of the same item within DROPPED of a place that waits is noted with it
-- (";x"), and from the next session on that one takes only a piece without a save id.
-- Not for every one from an earlier session: 896 of 897 pieces in a world had an id
-- (measured 2026-12-29), and nearly all of them would come to nothing.
--
-- Limits: LOADED 150 m, further off the place is not loaded for sure (upstream measured
-- it). NEAR 30 m: this close and still nothing there in MISSES looks, each at least
-- APART seconds after the last, there is none: given up. SURE: a piece has to be there
-- in two looks, one just dropped has no shared name for 2 s. HERE: this player's place
-- is read once for all the entries of a tick.
local M = { LOADED = 15000, NEAR = 3000, MISSES = 3, APART = 9, SURE = 3, HERE = 0.03, DROPPED = 300 }

local log = require("log")
local pending = require("pending")
local tries = {}        -- key -> { addr, since, misses, missAt }
local fresh = {}        -- key -> true: kept in this session
local here, hereAt = nil, -100
-- Where others dropped things in this session, by item: the dropper may take the piece
-- that was there only afterwards. The last MAX of an item.
local places, MAX = {}, 200
-- The places that wait, by item: looked through for every drop of another player's, and a
-- burst of them met the whole list each time. item -> key -> true, made from the list
-- once; a key that is done is found out when it is asked for.
local waits
local function waiting(item)
    if not waits then
        waits = {}
        pending.each(function(kind, key)
            local of = kind == "gonp" and key:match("^(.*);[^;]+;[^;]+;[^;]+$")
            if of then
                waits[of] = waits[of] or {}
                waits[of][key] = true
            end
        end)
    end
    waits[item] = waits[item] or {}
    return waits[item]
end
local function near(x, y, z, loc) return (x - loc.X) ^ 2 + (y - loc.Y) ^ 2 + (z - loc.Z) ^ 2 <= M.DROPPED ^ 2 end

local function away(x, y, z)
    local t = os.clock()
    if t - hereAt >= M.HERE or t < hereAt then
        local ok, l = pcall(function() return M.pawn():K2_GetActorLocation() end)
        here, hereAt = ok and l and { X = l.X, Y = l.Y, Z = l.Z } or nil, t
    end
    return here and math.sqrt((here.X - x) ^ 2 + (here.Y - y) ^ 2 + (here.Z - z) ^ 2) or nil
end

-- place: class, x, y, z, item (props.lua handleGone); class "": something was dropped
-- there since, from the host (M.fields). True when kept.
function M.keep(place, from)
    local x, y, z = tonumber(place and place[2]), tonumber(place and place[3]), tonumber(place and place[4])
    local item = place and place[5]
    if not (item and item ~= "" and x and y and z) then return false end
    local key = string.format("%s;%.0f;%.0f;%.0f", item, x, y, z)
    local old = M.isOld(place)
    tries[key], fresh[key] = nil, not old or nil
    local beside = old
    for _, loc in ipairs(places[item] or {}) do beside = beside or near(x, y, z, loc) end
    pending.add("gonp", key, tostring(from or "") .. (beside and ";x" or ""), true)
    waiting(item)[key] = true
    return true
end

function M.isOld(place)
    local class = place and place[1]
    return class == ""
end

-- drops.lua: another player dropped one of item at loc.
function M.dropped(item, loc)
    local own = places[item] or {}
    places[item] = own
    own[#own + 1] = { X = loc.X, Y = loc.Y, Z = loc.Z }
    if #own > MAX then table.remove(own, 1) end
    local of = waiting(item)
    for key in pairs(of) do
        local data = pending.get("gonp", key)
        if not data then
            of[key] = nil
        elseif data:sub(-2) ~= ";x" then
            local x, y, z = key:match(";([^;]+);([^;]+);([^;]+)$")
            if near(tonumber(x), tonumber(y), tonumber(z), loc) then pending.add("gonp", key, data .. ";x", true) end
        end
    end
end

-- The same as the fields of a "gone" message, for a joiner (props.lua queueForJoiner).
function M.fields(key, data)
    local item, x, y, z = key:match("^(.*);([^;]+);([^;]+);([^;]+)$")
    return item and { "0", (data or ""):sub(-2) ~= ";x" and "VoyageDynamicMeshActor" or "", x, y, z, item } or nil
end

function M.reset() tries, fresh, here, hereAt, places, waits = {}, {}, nil, -100, {}, nil end

-- The second answer: nothing was looked through, it cost nothing.
pending.register("gonp", function(key, data)
    data = data or ""
    local from, disturbed = data:match("^[^;]*"), data:sub(-2) == ";x"
    local item, x, y, z = key:match("^(.*);([^;]+);([^;]+);([^;]+)$")
    x, y, z = tonumber(x), tonumber(y), tonumber(z)
    if not (x and y and z) then return true end
    local d = away(x, y, z)
    if not d or d > M.LOADED then return false, true end
    local drops, props = package.loaded.drops, package.loaded.props
    if not (drops and drops.nearLoose and props) then return false, true end
    local a, off = drops.nearLoose(item, { X = x, Y = y, Z = z }, drops.LOOSE.GONE, disturbed and not fresh[key])
    local t = tries[key] or { misses = 0, missAt = -100 }
    tries[key] = t
    local clock, short = os.clock(), item:match("([^.]+)$") or item
    if not a then
        t.addr = nil
        if d < M.NEAR and clock - t.missAt >= M.APART then t.misses, t.missAt = t.misses + 1, clock end
        if t.misses < M.MISSES then return false end
        tries[key], fresh[key] = nil, nil
        log.debug("%s taken by player %s while it was not here: none at the place, given up", short, tostring(from))
        return true
    end
    local addr = a:GetAddress()
    if t.addr ~= addr then t.addr, t.since = addr, clock return false end
    if clock - t.since < M.SURE then return false end
    tries[key], fresh[key] = nil, nil
    log("%s taken by player %s while it was not loaded here: own %s, %.0f cm from there, removed", short, tostring(from), a:GetFullName(), off)
    props.removeQuiet(a)
    return true
end)

return M
