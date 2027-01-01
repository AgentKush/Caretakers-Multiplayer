"""Who tells the others that a vehicle is gone (upstream 0.2.65 and 0.3.00-n1): the
game that runs it, the host for one nobody owns, and whoever took it apart. A copy the
game lost elsewhere (left behind by a boat it followed) took the real one from its
driver."""
import pytest

from conftest import table
from test_loose_match import PROPS
from test_vehicle_owner import SETUP


@pytest.mark.parametrize("me,host", [(1, True), (2, False), (8, False)])
def test_only_the_game_that_runs_it_counts_it_as_its_own(game, me, host):
    game.run(SETUP)
    game.run(f'start({me}, {"true" if host else "false"})')
    assert game.eval("vehicles.notMine(gyro)") is (not host)     # nobody's: the host's
    game.run("veh(4, true)")
    assert game.eval("vehicles.notMine(gyro)") is True
    game.run('upval(vehicles.handle, "owner")["v9"] = "me"')
    assert game.eval("vehicles.notMine(gyro)") is False


def test_boats_drones_and_other_things_are_not_asked_about(game):
    game.run(SETUP)
    game.run('start(2, false)')
    for path in ("VoyageBoatPawn", "VoyageVehicleCameraDronePawn"):
        game.run("""
            local c = { IsValid = function() return true end }
            objects["/Script/Voyage.%s"] = c
            gyro.IsA = function(_, k) return k == vehicleCls or k == c end
        """ % path)
        assert game.eval("vehicles.notMine(gyro)") is False
    game.run("gyro.IsA = function() return false end")
    assert game.eval("vehicles.notMine(gyro)") is False


GONE = PROPS + """
theirs = {}
package.loaded.vehicles = { notMine = function(a) return theirs[a] == true end }
function vehicle(id, x, mine)
    local a, pc = iron(id, x)
    theirs[a] = not mine
    return a, pc
end
function helper(x)
    local a, pc = iron(-77, x)
    function a:GetClass() return { GetFName = function() return { ToString = function() return "BP_Actor_Recycler_C" end } end } end
    return a, pc
end
"""


def test_the_own_vehicle_is_told_at_once(game):
    game.run(GONE)
    game.run("a, pc = vehicle(-9, 50, true) ends(pc, 0)")
    assert table(game.eval("gones()")) == ["gone|-9|BP_DynamicMeshActor_C|/Game/Items/DA_Iron.DA_Iron"]


def test_a_lost_copy_is_not_told(game):
    game.run(GONE)
    game.run("a, pc = vehicle(-9, 50) ends(pc, 0)")
    assert table(game.eval("gones()")) == []
    game.run("clock = clock + 1.1")
    assert table(game.eval("gones()")) == []
    game.run("clock = clock + 5")
    assert table(game.eval("gones()")) == []
    assert any("not told" in x for x in table(game.eval("logs")))


@pytest.mark.parametrize("first", ["vehicle", "tool"])
def test_one_taken_apart_here_is_told_whoever_drove_it(game, first):
    game.run(GONE)
    game.run("a, pc = vehicle(-9, 50) h, hpc = helper(200)")
    a, b = ("pc", "hpc") if first == "vehicle" else ("hpc", "pc")
    game.run(f"ends({a}, 0) props.tick() clock = clock + 0.5 ends({b}, 0)")
    assert table(game.eval("gones()")) == ["gone|-9|BP_DynamicMeshActor_C|/Game/Items/DA_Iron.DA_Iron"]
    game.run("clock = clock + 3")
    assert table(game.eval("gones()")) == ["gone|-9|BP_DynamicMeshActor_C|/Game/Items/DA_Iron.DA_Iron"]            # once


def test_something_else_taken_apart_far_off_or_earlier_does_not_count(game):
    game.run(GONE)
    game.run("a, pc = vehicle(-9, 50) h, hpc = helper(1700) ends(hpc, 0) ends(pc, 0) props.tick() clock = clock + 1.1")
    assert table(game.eval("gones()")) == []
    game.run("a, pc = vehicle(-9, 50) h, hpc = helper(60) ends(hpc, 0) clock = clock + 1.5 ends(pc, 0) props.tick() clock = clock + 1.1")
    assert table(game.eval("gones()")) == []


def test_a_removal_that_came_from_another_game_is_not_told_back(game):
    game.run(GONE)
    game.run('a, pc = vehicle(-9, 50) h, hpc = helper(60) props.suppressGone("-9") ends(pc, 0) ends(hpc, 0)')
    assert table(game.eval("gones()")) == []


def test_nothing_waits_into_the_next_world(game):
    game.run(GONE)
    game.run("a, pc = vehicle(-9, 50) ends(pc, 0) props.reset() props.arm() h, hpc = helper(60) ends(hpc, 0)")
    assert table(game.eval("gones()")) == []


# The real vehicles.lua beside the real props.lua: a vehicle built this session has a
# tagged name while its id is this game's own, and onEndPlay frees that id.
BOTH = PROPS + """
VEH = { IsValid = function() return true end }
local none, find = { IsValid = function() return false end }, StaticFindObject
StaticFindObject = function(p)
    if p == "/Script/Voyage.VoyageVehiclePawn" then return VEH end
    if p == "/Script/Voyage.VoyageBoatPawn" or p == "/Script/Voyage.VoyageVehicleCameraDronePawn" then return none end
    return find(p)
end
package.loaded.vehicles = nil
vehicles = require("vehicles")
vehicles.init({ HOST = 1, isHost = function() return HOST end, send = function() end, sendSure = function() end },
    function() end, function() return { Pawn = PAWN } end, function() return clock end, {})
local i = 1
while true do
    local n, v = debug.getupvalue(vehicles.notMine, i)
    if not n then break end
    if n == "owner" then OWNER = v end
    i = i + 1
end
"""


@pytest.mark.parametrize("built", [True, False])
@pytest.mark.parametrize("host,who,told", [(True, "3", False), (True, '"me"', True), (True, "nil", True),
                                           (False, '"me"', True), (False, "1", False), (False, "nil", False)])
def test_the_owner_of_a_vehicle_built_here_is_known_as_it_ends(game, host, who, told, built):
    game.run(BOTH)
    h = str(host).lower()
    game.run(f"HOST, props.isHost = {h}, {h} a, pc = iron(-9, 50) function a:IsA(c) return c == VEH end")
    if built:
        game.run('props.markOwn("-9")')
    game.run(f"OWNER[vehicles.keyFor(-9)] = {who} name = vehicles.keyFor(-9):sub(2) ends(pc, 0) props.tick() clock = clock + 1.5")
    assert (game.eval("name") != "-9") is built
    assert table(game.eval("gones()")) == (["gone|" + game.eval("name") + ("" if built else "|BP_DynamicMeshActor_C|")] if told else [])


@pytest.mark.parametrize("host,who,told", [(True, "3", False), (True, '"me"', True), (False, '"me"', True), (False, "1", False)])
def test_one_placed_in_the_level_is_known_by_its_save_id(game, host, who, told):
    # props.lua names it by its path, vehicles.lua by its save id.
    game.run(BOTH)
    h = str(host).lower()
    game.run(f"""HOST, props.isHost = {h}, {h} a, pc = iron(-9, 50)
        function a:IsA(c) return c == VEH end
        function a:GetFullName() return "BP_Lift_C /Game/L.L:PersistentLevel.BP_Lift_C_UAID_ABC_1" end
        OWNER[vehicles.keyFor(-9)] = {who} ends(pc, 0) props.tick() clock = clock + 1.5""")
    assert table(game.eval("gones()")) == (["gone|/Game/L.L:PersistentLevel.BP_Lift_C_UAID_ABC_1"] if told else [])
