"""boxes.lua, mapWrite: a new ItemDataMap entry is added under a plain string.
Under FString(key) it reads back here, but the game does not find it, and a
battery with charge in it was worn empty (upstream 0.3.00-n2)."""
from test_backpack_fill import FILL, comp0


def test_a_new_entry_has_a_plain_key(game):
    game.run(FILL)
    game.run('''
        FString = function(s) return { fstring = s } end
        KEYS = {}
        local boxes = require("boxes")
        local i, write = 1, boxes.mapWrite
        if not write then
            for _, f in pairs(boxes) do
                if type(f) == "function" then
                    for n = 1, 60 do
                        local name, v = debug.getupvalue(f, n)
                        if not name then break end
                        if name == "mapWrite" then write = v end
                    end
                end
            end
        end
        assert(write, "mapWrite not found")
        local list
        local map = {
            ForEach = function(_, fn)
                if list then fn({ get = function() return { ToString = function() return "Comp0" end } end },
                    { get = function() return { Data = setmetatable({}, { __index = { Empty = function() end }, __newindex = function(_, k, v) list[k] = v end }) } end }) end
            end,
            Add = function(_, k) KEYS[#KEYS + 1] = type(k) list = {} end,
        }
        N = write({ ItemDataMap = map }, "Comp0=%s")
        BYTES = list and #list or 0
    ''' % comp0(37))
    assert list(game.eval("KEYS").values()) == ["string"]
    assert game.eval("N") == 1
    assert game.eval("BYTES") == len(comp0(37)) // 2