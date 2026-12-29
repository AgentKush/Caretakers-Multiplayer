"""props.lua, IX.RELOAD: the boat's level loads again when the player comes back from
far away, and its things end play as destroyed beside the player. Told as gone, they
were removed in every other game (upstream 0.2.55). They wait until it is sure that
nothing with their id came back."""
import pytest

from conftest import table
from test_loose_match import PROPS

LEVEL = PROPS + """
COMPS = {}
FindObjects = function(_, cls) return cls == "VoyagePersistentActorComponent" and COMPS or {} end
ME = 0
function PAWN:K2_GetActorLocation() return { X = ME, Y = 0, Z = 0 } end
function crate(id, level)
    local a, pc = iron(id, 50)
    function a:GetFullName() return "BP_Crate_C /Game/Boat_LevelInstance_" .. level .. ".L:PersistentLevel.Crate" .. id end
    COMPS[#COMPS + 1] = pc
    return a, pc
end
function gone(pc)
    for i, c in ipairs(COMPS) do if c == pc then table.remove(COMPS, i) end end
    ends(pc, 0)
end
function wait(s) for _ = 1, s * 2 do clock = clock + 0.5 props.noteBegin() props.tick() end end
do
    local i = 1
    while true do
        local n, v = debug.getupvalue(props.pause, i)
        if not n then break end
        if n == "IX" then IX = v end
        i = i + 1
    end
end
a, pc = crate(-9, 1)
wait(5)
"""
TOLD = "gone|-9|BP_DynamicMeshActor_C|/Game/Items/DA_Iron.DA_Iron"


def test_one_that_comes_back_is_never_told(game):
    game.run(LEVEL + "gone(pc) wait(7) b, pcb = crate(-9, 2) wait(40)")
    assert table(game.eval("gones()")) == []
    assert game.eval("#IX.RELOAD.list") == 0
    assert game.eval('IX.ownGone["-9"]') is None             # another player's removal counts again


def test_back_under_its_old_name_counts_too(game):
    game.run(LEVEL + "gone(pc) wait(1) b, pcb = crate(-9, 1) wait(40)")
    assert table(game.eval("gones()")) == []


def test_one_that_stays_away_is_told_once_after_the_wait(game):
    game.run(LEVEL + "gone(pc) wait(14)")
    assert table(game.eval("gones()")) == []
    game.run("wait(7)")
    assert table(game.eval("gones()")) == [TOLD]
    game.run("wait(40)")
    assert table(game.eval("gones()")) == [TOLD]


def test_one_the_player_took_is_told_at_once(game):
    game.run(LEVEL + "IX.PLAYED.at[a:GetAddress()], IX.PLAYED.took[a:GetAddress()] = clock, true gone(pc)")
    assert table(game.eval("gones()")) == [TOLD]


def test_a_thing_outside_a_level_instance_is_told_at_once(game):
    game.run(LEVEL + "c, pcc = iron(-10, 50) ends(pcc, 0)")
    assert len(table(game.eval("gones()"))) == 1


@pytest.mark.parametrize("sure", [False, True])
def test_gone_from_there_meanwhile_only_what_the_game_destroyed_is_told(game, sure):
    game.run(LEVEL)
    if sure:
        game.run("IX.PLAYED.at[a:GetAddress()] = clock")
    game.run("gone(pc) wait(5) ME = 9000 wait(30)")
    assert table(game.eval("gones()")) == ([TOLD] if sure else [])


def test_an_index_that_never_finishes_does_not_hold_it_for_ever(game):
    game.run(LEVEL + "gone(pc) IX.reloadBack = function() return false, true end wait(25)")
    assert table(game.eval("gones()")) == []
    game.run("wait(11)")
    assert table(game.eval("gones()")) == [TOLD]


def test_a_mass_unload_is_not_held(game):
    game.run(LEVEL + "p = {} for i = 1, 30 do _, p[i] = crate(-100 - i, 1) end wait(5) for i = 1, 30 do gone(p[i]) end wait(40)")
    assert table(game.eval("gones()")) == []


@pytest.mark.parametrize("leave", ["props.pause()", "props.reset() props.arm()"])
def test_leaving_the_world_tells_nothing(game, leave):
    game.run(LEVEL + f"gone(pc) wait(5) {leave} wait(40)")
    assert table(game.eval("gones()")) == []


THEIRS = 'props.handle({ "gone", "1", "%s", from = %d })'


@pytest.mark.parametrize("slot", [1, 5])
@pytest.mark.parametrize("name", ["-9", "h77"])
def test_another_player_taking_it_meanwhile_is_done_when_it_is_back(game, slot, name):
    # Counted as crossing this game's own removal, it was lost and the item doubled.
    game.run(LEVEL + ('props.alias("h77", "-9", pc) IX.localOf["h77"] = "-9"' if name == "h77" else ""))
    game.run("gone(pc) wait(1)")
    game.run(THEIRS % (name, slot) + " b, pcb = crate(-9, 2) wait(40)")
    assert game.eval("b.destroyed") is True
    assert table(game.eval("gones()")) == []


def test_another_player_taking_it_meanwhile_is_not_told_again(game):
    game.run(LEVEL + "gone(pc) wait(1)" + THEIRS % ("-9", 3) + " wait(40)")
    assert table(game.eval("gones()")) == []


def test_it_keeps_its_names_when_it_is_back(game):
    game.run(LEVEL + """
        props.alias("g3x1_-77", "-9", pc)
        c, pcc = crate(-10, 1) props.markOwn("-10") own = props.wire("-10") wait(3)
        gone(pc) gone(pcc) wait(1)
        b, pcb = crate(-9, 2) d, pcd = crate(-10, 2) wait(8)""")
    assert game.eval('props.findById("g3x1_-77") == pcb') is True
    assert game.eval('own ~= "-10" and props.wire("-10") == own and props.findById(own) == pcd') is True
    assert game.eval('IX.endedAt["-9"]') is None


def test_one_that_stays_away_frees_its_names(game):
    game.run(LEVEL + """
        props.alias("g3x1_-77", "-9", pc)
        c, pcc = crate(-10, 1) props.markOwn("-10") wait(3)
        gone(pc) gone(pcc) wait(40)""")
    assert sorted(x.count("|") for x in table(game.eval("gones()"))) == [0 + 1, 1]
    assert game.eval('IX.localOf["g3x1_-77"]') is None and game.eval('IX.endedAt["-9"]') is not None
    assert game.eval('props.wire("-10")') == "-10"


@pytest.mark.parametrize("ago,told", [(1, 1), (20, 0)])
def test_one_just_broken_by_the_player_is_told_at_once(game, ago, told):
    # Held long before the trip says nothing: that one is only loaded again.
    game.run(LEVEL + f"props.touch(a) wait({ago}) gone(pc)")
    assert len(table(game.eval("gones()"))) == told


def test_leaving_the_world_tells_what_was_destroyed_for_good(game):
    game.run(LEVEL + "b, pcb = crate(-10, 1) IX.PLAYED.at[a:GetAddress()] = clock gone(pc) gone(pcb) wait(3) props.pause()")
    assert table(game.eval("gones()")) == [TOLD]


BOAT = LEVEL + """
SHIP = { x = 500, K2_GetActorLocation = function(self) return { X = self.x, Y = 0, Z = 0 } end }
package.loaded.boat = { list = function() return { id1 = SHIP } end, find = function(k) return k == "id1" and SHIP or nil end }
gone(pc) wait(3)
"""


def test_on_a_boat_that_sails_on_it_is_still_told(game):
    game.run(BOAT + "SHIP.x, ME = 20500, 20000 wait(20)")
    assert table(game.eval("gones()")) == [TOLD]


@pytest.mark.parametrize("what", ["SHIP.x = 20500", "SHIP = nil"])
def test_a_boat_that_left_the_player_behind_is_not_known(game, what):
    game.run(BOAT + what + " wait(20)")
    assert table(game.eval("gones()")) == []


PLACED = LEVEL + """
function placed(name, level, x)
    local a, pc = iron(-1000 - level, x or 50)
    local path = "/Game/Boat_LevelInstance_" .. level .. ".L:PersistentLevel." .. name
    function a:GetFullName() return "BP_Cam_C " .. path end
    function a:GetFName() return { ToString = function() return name end } end
    COMPS[#COMPS + 1] = pc
    return a, pc
end
k, pck = placed("BP_Cam_C_UAID_1", 3) wait(5)
"""


def test_one_placed_in_the_level_is_known_under_its_new_number(game):
    game.run(PLACED + "gone(pck) wait(6) m, pcm = placed('BP_Cam_C_UAID_1', 4) wait(40)")
    assert table(game.eval("gones()")) == []


def test_another_one_placed_in_the_level_is_not_it(game):
    game.run(PLACED + "gone(pck) wait(6) m, pcm = placed('BP_Cam_C_UAID_2', 4) wait(40)")
    assert len(table(game.eval("gones()"))) == 1


def test_one_placed_in_the_level_and_taken_meanwhile_goes(game):
    game.run(PLACED + "path = props.pathOf and '' or k:GetFullName():match('%s+(%S+)') gone(pck) wait(1)")
    game.run('props.handle({ "gone", "1", path, from = 3 }) m, pcm = placed("BP_Cam_C_UAID_1", 4) wait(40)')
    assert game.eval("m.destroyed") is True


def test_a_far_seen_one_keeps_its_longer_reach(game):
    game.run(LEVEL + "k, pck = crate(-12, 1) function k:GetFName() return { ToString = function() return 'BP_Cam_C_UAID_1' end } end"
             " ME = 6300 wait(5) ends(pck, 0) COMPS = {} wait(25)")
    assert len(table(game.eval("gones()"))) == 1


@pytest.mark.parametrize("order", ["pcb, pc", "pc, pcb"])
@pytest.mark.parametrize("freed", [True, False])
def test_the_ended_one_does_not_hide_the_new_one(game, order, freed):
    # Still valid for up to a minute, and found last, it stood for the id.
    game.run(LEVEL + "ends(pc, 0) b, pcb = crate(-9, 2) COMPS = { %s } wait(4)" % order)
    if freed:
        game.run("COMPS = { pcb } function pc:IsValid() return false end")
    game.run("wait(40)")
    assert table(game.eval("gones()")) == []
    assert game.eval('props.findById("-9") == pcb') is True


def test_the_mark_of_an_ended_one_is_not_kept_for_ever(game):
    game.run(LEVEL + "gone(pc)")
    assert game.eval("next(IX.RELOAD.dead)") is not None
    game.run("wait(122)")
    assert game.eval("next(IX.RELOAD.dead)") is None


DUE = LEVEL + """
-- n crates that waited to the end, m other removals of this tick.
function due(n, m)
    local p = {}
    for i = 1, n do _, p[i] = crate(-100 - i, 1) end
    wait(5)
    for i = 1, n do
        gone(p[i])
        if i % 20 == 0 then props.tick() end
    end
    props.tick()
    for _, g in ipairs(IX.RELOAD.list) do g.since, g.look = clock - 31, clock end
    for i = 1, m do local _, q = iron(-900 - i, 50) ends(q, 0) end
end
"""


@pytest.mark.parametrize("waited,others,told", [(20, 20, 40), (1, 30, 1), (30, 1, 1)])
def test_those_that_waited_are_counted_apart(game, waited, others, told):
    game.run(DUE + f"due({waited}, {others})")
    assert len(table(game.eval("gones()"))) == told


KEPT = """
kept = {}
native = require("native")
function native.first() return {} end
function native.saveHas() return true end
require("pending").add = function(kind, key, how) kept[#kept + 1] = key .. " " .. tostring(how) end
"""


@pytest.mark.parametrize("name,how", [("-9", "-9 l"), ("h77", "-9 l")])
@pytest.mark.parametrize("end", ["wait(40)", "ME = 9000 wait(40)", "props.pause()"])
def test_a_removal_that_waited_is_kept_when_it_does_not_come_back(game, name, how, end):
    game.run(LEVEL + KEPT + ('props.alias("h77", "-9", pc) IX.localOf["h77"] = "-9"' if name == "h77" else ""))
    game.run("gone(pc) wait(1)" + THEIRS % (name, 3) + end)
    assert table(game.eval("kept")) == [how]
    assert table(game.eval("gones()")) == []


def test_another_things_removal_does_not_stand_for_the_own_one(game):
    game.run(LEVEL + "gone(pc) wait(1)"
             ' props.handle({ "gone", "1", "-9", "BP_Barrel_C", "", from = 3 }) wait(40)')
    assert table(game.eval("gones()")) == [TOLD]


def test_a_removal_of_the_same_tick_waits_too(game):
    game.run(LEVEL + "gone(pc)" + THEIRS % ("-9", 3) + " b, pcb = crate(-9, 2) wait(40)")
    assert game.eval("b.destroyed") is True


def test_a_removal_that_crosses_a_pick_up_is_a_race_as_before(game):
    game.run(LEVEL + "IX.PLAYED.at[a:GetAddress()], IX.PLAYED.took[a:GetAddress()] = clock, true gone(pc)" + THEIRS % ("-9", 3))
    assert any("crossed my removal" in x for x in table(game.eval("logs")))


@pytest.mark.parametrize("name", ["-9", "h77"])
def test_a_removal_in_a_mass_unload_is_kept(game, name):
    game.run(LEVEL + KEPT + 'props.alias("h77", "-9", pc) IX.localOf["h77"] = "-9" ' * (name == "h77") + "p = {} for i = 1, 30 do _, p[i] = crate(-100 - i, 1) end wait(5) for i = 1, 30 do gone(p[i]) end gone(pc)"
             + THEIRS % (name, 3) + " wait(1)")
    assert table(game.eval("kept")) == ["-9 l"]


def test_the_same_level_in_two_places_is_not_taken_for_a_reload(game):
    game.run(PLACED + "t, pct = placed('BP_Cam_C_UAID_1', 5) props.findById('/none') wait(8) assert(next(IX.RELOAD.seen) and IX.RELOAD.seen[t:GetFullName():match('%s+(%S+)')]) path = k:GetFullName():match('%s+(%S+)') gone(pck) wait(40)")
    assert len(table(game.eval("gones()"))) == 1
    game.run(PLACED + "t, pct = placed('BP_Cam_C_UAID_1', 5) props.findById('/none') wait(8) assert(next(IX.RELOAD.seen) and IX.RELOAD.seen[t:GetFullName():match('%s+(%S+)')]) path = k:GetFullName():match('%s+(%S+)') gone(pck) wait(1)"
             ' props.handle({ "gone", "1", path, from = 3 }) wait(40)')
    assert game.eval("t.destroyed") is None


def test_the_ended_one_under_the_games_new_name_is_not_the_thing_back(game):
    # The game renames what it destroyed to 32 hex digits and lists it on.
    game.run(LEVEL + """ends(pc, 0)
        function a:GetFName() return { ToString = function() return ("0A1B2C3D"):rep(4) end } end
        function a:GetFullName() return "BP_Crate_C /Engine/Transient." .. ("0A1B2C3D"):rep(4) end
        wait(40)""")
    assert table(game.eval("gones()")) == [TOLD]


def test_a_pause_that_is_lifted_leaves_no_names_of_what_is_gone(game):
    game.run(LEVEL + 'c, pcc = crate(-10, 1) props.markOwn("-10") wait(3) gone(pcc) wait(1) props.pause()')
    assert game.eval('props.wire("-10")') == "-10"


def test_the_renamed_one_does_not_hide_the_new_one_either(game):
    game.run(LEVEL + """ends(pc, 0)
        function a:GetFName() return { ToString = function() return ("0A1B2C3D"):rep(4) end } end
        function a:GetFullName() return "BP_Crate_C /Engine/Transient." .. ("0A1B2C3D"):rep(4) end
        b, pcb = crate(-9, 2) COMPS = { pcb, pc } wait(40)""")
    assert table(game.eval("gones()")) == []
    assert game.eval('props.findById("-9") == pcb') is True


SAVED = """
native = require("native")
function native.first() return {} end
function native.saveHas() return %s end
"""


@pytest.mark.parametrize("has,told", [("true", []), ("false", [TOLD]), ("nil", [TOLD])])
def test_one_the_save_has_elsewhere_is_not_told(game, has, told):
    # Moved off the boat: its level makes its own copy on each load, which the game takes away.
    game.run(LEVEL + SAVED % has + "gone(pc) wait(40)")
    assert table(game.eval("gones()")) == told


def test_one_destroyed_for_good_is_told_whatever_the_save_has(game):
    game.run(LEVEL + SAVED % "true" + "IX.PLAYED.at[a:GetAddress()] = clock gone(pc) wait(40)")
    assert table(game.eval("gones()")) == [TOLD]


def test_the_placeholder_of_an_unloaded_boat_is_told_to_nobody(game):
    game.run(LEVEL + """function a:GetClass() return { IsValid = function() return true end,
        GetFName = function() return { ToString = function() return "BP_Boat_Barge_PlaceHolder_C" end } end } end
        gone(pc) wait(40)""")
    assert table(game.eval("gones()")) == []


@pytest.mark.parametrize("reason", [0, 3])
@pytest.mark.parametrize("name", ["-9", "h77"])
def test_taking_the_levels_own_thing_while_it_is_not_loaded_is_kept(game, name, reason):
    # The save knows nothing of a level's own furniture: asked alone, the removal was lost.
    game.run(LEVEL + KEPT + "function native.saveHas() return false end ME = 90000 "
             + ('props.alias("h77", "-9", pc) IX.localOf["h77"] = "-9"' if name == "h77" and reason == 3 else ""))
    game.run(f"ends(pc, {reason}) COMPS = {{}} wait(5)" + THEIRS % (name, 3) + " wait(20)")
    assert table(game.eval("kept")) == ([] if name == "h77" and reason == 0 else ["-9 l"])


def test_what_was_never_here_is_not_kept(game):
    game.run(LEVEL + KEPT + "function native.saveHas() return false end gone(pc) wait(1)" + THEIRS % ("-700", 3) + " wait(20)")
    assert table(game.eval("kept")) == []


def test_a_loose_thing_the_save_does_not_have_is_not_kept(game):
    game.run(LEVEL + KEPT + "function native.saveHas() return false end b, pcb = iron(-701, 50) wait(3) ends(pcb, 3) COMPS = {} wait(5)"
             + THEIRS % ("-701", 3) + " wait(20)")
    assert table(game.eval("kept")) == []
