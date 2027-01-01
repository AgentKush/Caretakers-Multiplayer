"""placegone.lua: loose loot a player took, known to the games by item and place only,
where this game has nothing loaded. It was forgotten, and lay there again for whoever
came by later (upstream 0.2.65). It is kept until the place is loaded, and then one own
piece goes."""
import pytest

from conftest import table
from test_loose_match import DROPS, PROPS
from test_props_joinnames import PROPS as JOIN

IRON = "/Game/Items/DA_Iron.DA_Iron"
KEEP = PROPS + """
os.clock = function() return clock end
pending, placegone = require("pending"), require("placegone")
WORLD = "w1"
package.loaded.lobby = { world = function() return WORLD end }
package.loaded.store = { dir = function() return DIR end }
pending.reset() pending.isHost = false
ME = 0
function PAWN:K2_GetActorLocation() return { X = ME, Y = 0, Z = 0 } end
ASKED = {}
package.loaded.drops.nearLoose = function(path, loc, r, noId)
    ASKED[#ASKED + 1] = r .. (noId and " without id" or "")
    if NEAR and not NEAR.destroyed and math.abs(NEAR:K2_GetActorLocation().X - loc.X) <= r and path == "/Game/Items/DA_Iron.DA_Iron" then return NEAR, 20 end
end
function took(x, id) props.handle({ "gone", "1", id or "0", "BP_DynamicMeshActor_C", tostring(x), "0", "0", "%s", from = 2 }) end
function wait(s) for _ = 1, s do clock = clock + 1 pending.tick() end end
""" % IRON


def _keep(game, tmp_path):
    game.run("DIR = '%s/'" % tmp_path.as_posix())
    game.run(KEEP)


def test_taken_far_away_it_goes_once_the_place_is_loaded(game, tmp_path):
    _keep(game, tmp_path)
    game.run("took(50000) wait(60)")
    assert game.eval("pending.count()") == 1
    assert game.eval("#ASKED") == 1                          # as it came; none while it is far
    game.run("ME = 49000 NEAR = iron(-12, 50000) wait(40)")
    assert game.eval("NEAR.destroyed") is True
    assert game.eval("pending.count()") == 0
    assert set(table(game.eval("ASKED"))) == {"100"}
    assert table(game.eval("gones()")) == []                 # not sent back


def test_one_removal_takes_one_piece(game, tmp_path):
    _keep(game, tmp_path)
    game.run("took(50000) ME = 49000 NEAR = iron(-12, 50000) wait(40) NEAR = iron(-13, 50000) wait(60)")
    assert game.eval("NEAR.destroyed") is None


def test_two_taken_at_two_places_take_two(game, tmp_path):
    _keep(game, tmp_path)
    game.run("took(50000) took(50400) assert(pending.count() == 2)")
    game.run("ME = 40000 a = iron(-12, 50000) NEAR = a wait(30) b = iron(-13, 50400) NEAR = b wait(40)")
    assert game.eval("a.destroyed and b.destroyed") is True


def test_a_piece_there_for_a_moment_only_stays(game, tmp_path):
    """One the player just dropped has no name the games share for two seconds."""
    _keep(game, tmp_path)
    game.run("took(50000) ME = 49000 a = iron(-12, 50000) NEAR = a wait(8) NEAR = nil wait(10)")
    assert game.eval("a.destroyed") is None
    game.run("NEAR = a wait(8)")                             # there again: the wait starts anew
    assert game.eval("a.destroyed") is None


def test_two_looks_right_after_each_other_are_not_enough(game, tmp_path):
    """Something else that comes into the world starts a look at once (pending.hurry)."""
    _keep(game, tmp_path)
    game.run("""
        took(50000) pending.add("gone", "-1", "l", true)
        ME = 49000 a = iron(-12, 50000) NEAR = a wait(1)
        pending.hurry("gone", "-1") wait(1)""")
    assert game.eval("#ASKED") >= 2
    assert game.eval("a.destroyed") is None


def test_none_there_with_the_player_beside_it_is_given_up(game, tmp_path):
    _keep(game, tmp_path)
    game.run("took(50000) ME = 40000 wait(120) n = pending.count() ME = 49000 wait(60)")
    assert game.eval("n") == 1                               # 100 m off: perhaps not loaded
    assert game.eval("pending.count()") == 0


def test_looks_right_after_each_other_are_one_miss(game, tmp_path):
    """An area coming in starts a look at once, many times, before its loot lies there."""
    _keep(game, tmp_path)
    game.run("""
        took(50000) pending.add("gone", "-1", "l", true) ME = 49000
        for _ = 1, 8 do pending.hurry("gone", "-1") clock = clock + 0.1 pending.tick() end""")
    assert game.eval("#ASKED") >= 8
    assert game.eval("pending.count()") == 2


def test_one_found_at_once_is_not_kept(game, tmp_path):
    _keep(game, tmp_path)
    game.run("NEAR = iron(-12, 50000) took(50000)")
    assert game.eval("NEAR.destroyed") is True
    assert game.eval("pending.count()") == 0


IRON_AT = '"%s", { X = %%d, Y = 0, Z = 0 }' % IRON


def test_the_host_keeps_it_with_the_world(game, tmp_path):
    _keep(game, tmp_path)
    game.run("pending.isHost = true took(50000) wait(30) pending.reset() placegone.reset()")
    game.run("ASKED = {} ME = 49000 NEAR = iron(-12, 50000) wait(40)")
    assert set(table(game.eval("ASKED"))) == {"100"}         # nearly every piece in a save has an id
    assert game.eval("NEAR.destroyed") is True


@pytest.mark.parametrize("x, asked", [(50250, "100 without id"), (50350, "100")])
def test_one_dropped_there_since_is_not_taken_after_a_load(game, tmp_path, x, asked):
    """After a load a dropped piece looks like the game's own, but has a save id."""
    _keep(game, tmp_path)
    game.run("pending.isHost = true took(50000) placegone.dropped(%s)" % (IRON_AT % x))
    game.run("pending.reset() placegone.reset() ASKED = {} ME = 49000 wait(15)")
    assert set(table(game.eval("ASKED"))) == {asked}


def test_a_drop_of_another_item_changes_nothing(game, tmp_path):
    _keep(game, tmp_path)
    game.run('took(50000) placegone.dropped("/Game/Items/DA_Rope.DA_Rope", { X = 50000, Y = 0, Z = 0 }) placegone.reset() ASKED = {} ME = 49000 wait(3)')
    assert set(table(game.eval("ASKED"))) == {"100"}


def test_in_the_same_session_a_drop_there_changes_nothing(game, tmp_path):
    """The names of the session tell it apart (drops.nearLoose)."""
    _keep(game, tmp_path)
    game.run("took(50000) placegone.dropped(%s) ASKED = {} ME = 49000 wait(3)" % (IRON_AT % 50000))
    assert set(table(game.eval("ASKED"))) == {"100"}


def test_the_hosts_word_that_one_was_dropped_there_goes_with_it(game, tmp_path):
    _keep(game, tmp_path)
    game.run("pending.isHost = true took(50000) placegone.dropped(%s)" % (IRON_AT % 50000))
    game.run('pending.each(function(_, key, data) F = placegone.fields(key, data) end)')
    assert table(game.eval("F")) == ["0", "", "50000", "0", "0", IRON]


def test_an_old_one_from_the_host_waits_and_takes_none_with_an_id(game, tmp_path):
    _keep(game, tmp_path)
    game.run('NEAR = iron(-12, 50) props.handle({ "gone", "1", "0", "", "50", "0", "0", "%s", from = 1 })' % IRON)
    assert game.eval("NEAR.destroyed") is None
    game.run("wait(1)")
    assert set(table(game.eval("ASKED"))) == {"100 without id"}


def test_far_ones_do_not_hold_up_near_ones(game, tmp_path):
    """The list has no order: with the far ones counted, some near ones always wait."""
    _keep(game, tmp_path)
    game.run("for i = 1, 60 do took(100000 + i * 10) end for i = 1, 19 do took(50000 + i * 10) end\n"
             "ME = 49000 ASKED = {} clock = clock + 1 pending.tick()")
    assert game.eval("#ASKED") == 19


@pytest.mark.parametrize("place", ['"C"', '"C", "1", "2", "3", ""', '"C", "x", "2", "3", "I"'])
def test_without_an_item_or_a_place_nothing_is_kept(game, tmp_path, place):
    _keep(game, tmp_path)
    game.run("kept = placegone.keep({ %s })" % place)
    assert game.eval("kept") is False
    assert game.eval("pending.count()") == 0


def test_a_joiner_is_told_what_the_host_still_waits_for(game, tmp_path):
    game.run(JOIN)
    game.run("""
        props.isHost = true
        package.loaded.lobby = { world = function() return "w1" end }
        package.loaded.store = { dir = function() return "%s/" end }
        pending = require("pending") pending.reset() pending.isHost = true
        require("placegone").keep({ "C", "50000", "7", "-3", "%s" }, 2)
        pending.add("gone", "-77", "l@BP_Crate_C@@1@2@3", true)
        pending.add("gone", "-78", "l", true)
        props.markOwn("-78")                                 -- its name in the other games is another
        pending.add("swed", "x", "1")
        props.noteSave(3)
        pending.add("gone", "-79", "l", true)                -- after the save: the joiner heard it itself
        require("placegone").keep({ "C", "60000", "7", "-3", "I" }, 2)
        pending.clear("gone", "-77")                         -- done here meanwhile: still in the joiner's save
        props.handle({ "ready", "x", from = 3 })
        for _ = 1, 5 do pcall(props.tick) end
        told, ending = {}, 0
        for i, e in ipairs(sentTo) do
            if e.kind == "gone" then told[#told + 1] = e.slot .. "|" .. table.concat(e.f, "|") AT = AT or i end
            if e.kind == "idmap" and e.f[1] == "end" then ending = i end
        end
        table.sort(told)""" % (tmp_path.as_posix(), IRON))
    assert table(game.eval("told")) == ["3|-77|BP_Crate_C|", "3|0|VoyageDynamicMeshActor|50000|7|-3|" + IRON, "3|h-78"]
    assert game.eval("AT > ending") is True                  # after the names
    game.run("""
        sentTo = {} props.handle({ "ready", "x", from = 3 })   -- its world loaded again
        for _ = 1, 5 do pcall(props.tick) end
        n = 0 for _, e in ipairs(sentTo) do if e.kind == "gone" then n = n + 1 end end""")
    assert game.eval("n") == 3


def test_a_joiner_is_told_of_a_repair_that_still_waits(game, tmp_path):
    """The save it gets has the module broken; the others repaired theirs long ago."""
    game.run(JOIN)
    game.run("""
        props.isHost = true
        package.loaded.lobby = { world = function() return "w1" end }
        package.loaded.store = { dir = function() return "%s/" end }
        pending = require("pending") pending.reset() pending.isHost = true
        pending.add("rep", "-78", "l90.00", true)
        props.markOwn("-78")                                 -- its name in the other games is another
        pending.add("rep", "-71", "40.00", true)             -- known by its name there only
        props.noteSave(3)
        pending.clear("rep", "-78")                          -- done here meanwhile: still broken in the joiner's save
        props.handle({ "ready", "x", from = 3 })
        for _ = 1, 5 do pcall(props.tick) end
        told = {}
        for _, e in ipairs(sentTo) do if e.kind == "rep" then told[#told + 1] = e.slot .. "|" .. table.concat(e.f, "|") end end
        table.sort(told)""" % tmp_path.as_posix())
    assert table(game.eval("told")) == ["3|-71|40.00", "3|h-78|90.00"]


FIND = DROPS + "function at(x, noId) drops.LOOSE.at = -100 return drops.nearLoose(IRON, { X = x, Y = 0, Z = 0 }, 100, noId) end "


def test_one_without_an_id_only_when_asked_for(game):
    game.run(FIND + 'mine = looseItem("Mine", IRON, 20)')
    assert game.eval("at(0) == mine") is True
    assert game.eval("at(0, true) == nil") is True
    game.run("mine.id = nil")
    assert game.eval("at(0, true) == mine") is True


def test_a_piece_already_taken_away_is_not_found_again(game):
    """The engine keeps it valid for up to a minute, under 32 hex digits."""
    game.run(FIND + 'mine = looseItem("Mine", IRON, 20) ENDED = false function props.endedName(a) return ENDED end')
    assert game.eval("at(0) == mine") is True
    game.run("ENDED = true")
    assert game.eval("at(0) == nil") is True


@pytest.mark.parametrize("mode, noted", [("", 1), ("m", 1), ("a", 0), ("w", 0)])
def test_only_a_drop_is_noted_not_what_lay_there(game, mode, noted):
    game.run(DROPS + """
        n = 0 require("placegone").dropped = function(path, loc) n = n + 1 P, X = path, loc.X end""")
    game.run('dropm("g3x1_-5", 100, "%s")' % mode)
    assert game.eval("n") == noted
    if noted:
        assert game.eval("P == IRON and X == 100") is True


@pytest.mark.parametrize("x, asked", [(50250, "100 without id"), (50350, "100")])
def test_one_dropped_there_before_the_removal_counts_too(game, tmp_path, x, asked):
    """The dropper takes the piece that was there only afterwards."""
    _keep(game, tmp_path)
    game.run("pending.isHost = true placegone.dropped(%s) took(50000)" % (IRON_AT % x))
    game.run("pending.reset() placegone.reset() ASKED = {} ME = 49000 wait(15)")
    assert set(table(game.eval("ASKED"))) == {asked}


def test_drops_of_the_last_world_do_not_count(game, tmp_path):
    _keep(game, tmp_path)
    game.run("pending.isHost = true placegone.dropped(%s) placegone.reset() took(50000)" % (IRON_AT % 50000))
    game.run("pending.reset() placegone.reset() ASKED = {} ME = 49000 wait(15)")
    assert set(table(game.eval("ASKED"))) == {"100"}


def test_a_burst_of_drops_does_not_go_through_the_whole_list_each_time(game, tmp_path):
    _keep(game, tmp_path)
    game.run("""pending.isHost = true took(50000)
        n = 0 local each = pending.each pending.each = function(...) n = n + 1 return each(...) end
        for i = 1, 70 do placegone.dropped(%s) end""" % (IRON_AT % 90000))
    assert game.eval("n") <= 1
