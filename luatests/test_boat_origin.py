"""boat.lua, own.jumped: a hull that reads the world's origin while its level
loads again is not sent (upstream 0.2.55); a real move is, after a second."""
from test_boat_owner import SETUP

JUMP = SETUP + '''
start(1, true)
own = upval(boat.tick, "own")
prev = { t = 100, l = { X = 500000, Y = 300000 } }
function jumped(x, y, t) return own.jumped("id77", prev, { X = x, Y = y, Z = 0 }, t) end
'''


def test_an_ordinary_step_is_sent(game):
    game.run(JUMP)
    assert game.eval('jumped(500100, 300050, 100.05)') is False


def test_the_first_state_is_sent(game):
    game.run(JUMP + 'prev = nil')
    assert game.eval('jumped(500000, 300000, 100)') is False


def test_not_even_the_first_state_is_the_origin(game):
    game.run(JUMP + 'prev = nil')
    assert game.eval('jumped(0, 0, 100)') is True


def test_the_origin_is_never_sent(game):
    game.run(JUMP)
    assert game.eval('jumped(0, 0, 100.05)') is True
    assert game.eval('jumped(3, -2, 130)') is True
    lines = [x for x in game.eval('logs').values() if "jumped" in x]
    assert len(lines) == 1                          # said once


def test_a_real_move_goes_out_after_a_second(game):
    game.run(JUMP)
    assert game.eval('jumped(600000, 300000, 100.5)') is True
    assert game.eval('jumped(600000, 300000, 101.1)') is False


def test_a_place_on_one_axis_of_the_origin_is_a_real_place(game):
    game.run(JUMP)
    assert game.eval('jumped(0, 300000, 101.1)') is False

SEND = SETUP + '''
start(1, true)
AT = { X = 500000, Y = 300000, Z = 10 }
local root = {
    K2_GetComponentLocation = function() return { X = AT.X, Y = AT.Y, Z = AT.Z } end,
    K2_GetComponentRotation = function() return { Pitch = 0, Yaw = 90, Roll = 0 } end,
}
ACTOR = setmetatable({ RootComponent = root, AnchorsDropped = false }, { __index = {
    IsValid = function() return true end,
    GetAddress = function() return 77 end,
    K2_GetComponentsByClass = function() return {} end,
} })
function StaticFindObject() return nil end
function RotP(r) return r.Pitch end
boat.frameNow = function() return clock end
local sendState = upval(boat.tick, "sendState")
-- The x of the boat lines this call sent.
function go(x, y, dt, force)
    AT.X, AT.Y, clock, sent = x, y, clock + dt, {}
    sendState("id77", ACTOR, true, force)
    local out = {}
    for _, l in ipairs(sent) do
        local k = l:match("^all|boat|id77|([^|]*)|")
        out[#out + 1] = k
    end
    return table.concat(out, ",")
end
'''


def test_send_state_holds_the_origin_back_and_goes_on_after(game):
    game.run(SEND)
    assert "500000.0" in game.eval('go(500000, 300000, 0.05)')
    assert game.eval('go(0, 0, 0.05)') == ""
    assert game.eval('go(0, 0, 3)') == ""
    assert "500010.0" in game.eval('go(500010, 300000, 0.05)')


def test_a_forced_state_always_goes(game):
    # It carries a take-over, which has to arrive.
    game.run(SEND)
    game.run('go(500000, 300000, 0.05)')
    assert game.eval('go(600000, 300000, 0.05, true)') != ""


TICK = SEND + """
key = "id77"
local function setup(name, v)
    for i = 1, 60 do
        local n = debug.getupvalue(boat.tick, i)
        if n == name then debug.setupvalue(boat.tick, i, v) return end
    end
    error(name)
end
setup("scan", function() end)
setup("drivenKey", function() return nil end)
setup("updateHold", function() end)
ACTOR.RootComponent.IsValid = function() return true end
function appears() clock = clock + 60 setup("boats", { [key] = ACTOR }) end
function tick(x, y)
    AT.X, AT.Y, clock, sent = x, y, clock + 0.05, {}
    boat.tick()
    local out = {}
    for _, l in ipairs(sent) do out[#out + 1] = l:match("^all|boat|id77|([^|]*)|") end
    return table.concat(out, ",")
end
own = upval(boat.tick, "own")
"""


def test_a_boat_taken_over_unseen_waits_for_its_real_place(game):
    # Its driver left while the boat was not loaded here; its hull reads the
    # origin first. Neither the take-over's state nor a later one says so.
    game.run(TICK)
    game.run('go(500000, 300000, 0.05) claim(2, key, 1) boat.peerLeft(2)')
    assert game.eval("own.forced[key]") == "pending"
    game.run("appears()")
    assert [game.eval("tick(0, 0)") for _ in range(6)] == [""] * 6
    assert game.eval("own.forced[key]") == "pending"
    assert "500000.0" in game.eval("tick(500000, 300000)")      # at once
    assert game.eval("own.forced[key]") is True


def test_a_boat_never_sent_before_waits_too(game):
    game.run(TICK + "appears()")
    assert [game.eval("tick(0, 0)") for _ in range(3)] == [""] * 3
    assert "500000.0" in game.eval("tick(500000, 300000)")
