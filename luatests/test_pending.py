"""pending.lua: changes a guest made in a far zone, kept by the host per world
and made through the game's functions once the area is loaded here. Kinds
register how (M.register); their function returns true when the change was made
(then the entry goes) or false to try again later. The list is capped (MAX, the
oldest goes first), saved to a file per world, and a tick spends at most
COST[kind] of a kind."""

import pytest

from conftest import table

SETUP = '''
DIR = "%s"
WORLD = 'w1'
package.loaded.store = { dir = function() return DIR end }
package.loaded.lobby = { world = function() return WORLD end }
clock = 0
os.clock = function() return clock end
package.loaded.pending = nil
pending = require('pending')
pending.isHost = true
'''


def _host(game, tmp_path):
    """pending as the host of world w1: its own directory for the file, and a
    clock the tests move by hand."""
    game.run(SETUP % (tmp_path.as_posix() + "/"))


def test_a_tick_makes_a_kept_change_and_true_removes_it(game, tmp_path):
    _host(game, tmp_path)
    game.run('''
        calls = {}
        pending.register('gone', function(key, data) calls[#calls + 1] = { key, data } return true end)
        pending.add('gone', 'x1', 'd1')
        clock = 11
        pending.tick()
    ''')
    assert game.eval('calls[1][1]') == 'x1'           # the handler got the key...
    assert game.eval('calls[1][2]') == 'd1'           # ...and the data with it
    assert game.eval('pending.count()') == 0          # it returned true: done, entry gone

    game.run('''
        pending.register('gone', function() return false end)
        pending.add('gone', 'x2', 'd2')
        clock = 21
        pending.tick()
    ''')
    assert game.eval('pending.count()') == 1          # it returned false: kept for later


def test_a_guest_adds_nothing(game, tmp_path):
    _host(game, tmp_path)
    game.run('pending.isHost = false pending.add("gone", "x1", "d1")')
    assert game.eval('pending.count()') == 0


def test_past_max_the_oldest_goes(game, tmp_path):
    _host(game, tmp_path)
    game.run('''
        tt = 100 os.time = function() tt = tt + 1 return tt end   -- a wall clock that moves
        pending.MAX = 3
        pending.add('gone', 'a', '1')
        pending.add('gone', 'b', '2')
        pending.add('gone', 'c', '3')
        pending.add('gone', 'd', '4')                             -- past MAX: 'a', the oldest, goes
    ''')
    assert game.eval('pending.count()') == 3
    game.run('''
        got = {}
        pending.register('gone', function(key) got[#got + 1] = key return false end)
        clock = 500
        pending.tick()
    ''')
    assert sorted(table(game.eval('got'))) == ['b', 'c', 'd']     # only the kept three remain
    assert game.eval('pending.count()') == 3


def test_the_list_lives_in_a_file_of_its_own(game, tmp_path):
    _host(game, tmp_path)
    game.run('pending.add("gone", "x1", "d1") clock = 11 pending.tick()')
    assert (tmp_path / "pending_w1.json").exists()    # saved once past SAVE_EVERY

    # A new game (same world): the kept change comes back from the file.
    game.run('pending.reset() package.loaded.pending = nil pending = require("pending") pending.isHost = true')
    assert game.eval('pending.count()') == 1


def test_one_of_a_kind_a_tick(game, tmp_path):
    _host(game, tmp_path)
    game.run('''
        pending.COST.swed = 1
        calls = 0
        pending.register('swed', function() calls = calls + 1 return false end)
        pending.add('swed', 'a', '1')
        pending.add('swed', 'b', '2')
        pending.add('swed', 'c', '3')
        clock = 11 pending.tick()
    ''')
    assert game.eval('calls') == 1                    # at most COST.swed of the kind a tick
    game.run('clock = 21 pending.tick()')
    game.run('clock = 31 pending.tick()')
    assert game.eval('calls') == 3                    # the rest on the following ticks


def test_clear_removes_an_entry(game, tmp_path):
    _host(game, tmp_path)
    game.run('pending.add("gone", "x1", "d1")')
    assert game.eval('pending.count()') == 1
    game.run('pending.clear("gone", "x1")')
    assert game.eval('pending.count()') == 0


def test_a_handler_that_errors_keeps_the_entry(game, tmp_path):
    _host(game, tmp_path)
    game.run('''
        pending.register('gone', function() error('boom') end)
        pending.add('gone', 'x1', 'd1')
        clock = 11
        pending.tick()
    ''')
    assert game.eval('pending.count()') == 1          # the error was caught: try again later


def test_a_guest_keeps_what_is_only_not_loaded_there_in_memory(game, tmp_path):
    _host(game, tmp_path)
    game.run('''
        pending.isHost = false
        tries = 0
        pending.register('gone', function(key, how) tries = tries + 1 return READY == true end)
        pending.add('gone', '-77', 'l', true)
        clock = 11 pending.tick()
    ''')
    assert game.eval('pending.count()') == 1 and game.eval('tries') == 1
    # It comes into the world: looked at now, not at the next pass.
    game.run("READY = true clock = 12 pending.tick()")
    assert game.eval('tries') == 1
    game.run("pending.hurry('gone', '-77') pending.tick()")
    assert game.eval('tries') == 2 and game.eval('pending.count()') == 0
    game.run("pending.add('gone', '-78', 'l', true) clock = 99 pending.tick()")
    assert not [p for p in tmp_path.rglob("*") if p.is_file()]     # a guest's world is in no file


SAVES = '''
DATA = {}
local st = package.loaded.store
st.get = function(k) return DATA[k] end
st.set = function(k, v) DATA[k] = v end
st.getIn = function(k, s) return DATA[k] and DATA[k][s] end
st.setIn = function(k, s, v) DATA[k] = DATA[k] or {} DATA[k][s] = v end
function load(w)            -- the game is left, and the world w loaded
    pending.reset() WORLD = w
end
function keys()
    local out = {}
    pending.each(function(_, key, data) out[#out + 1] = key .. "=" .. data end)
    table.sort(out)
    return table.concat(out, " ")
end
'''


def _saves(game, tmp_path):
    _host(game, tmp_path)
    game.run(SAVES)


def test_what_waits_is_there_after_an_autosave_is_loaded(game, tmp_path):
    """Every autosave is a file with a name of its own (in the game, 2026-12-29)."""
    _saves(game, tmp_path)
    game.run('''
        pending.add("gone", "x1", "d1") DATA.npcDead = { w1 = { rat = 5 } }
        S = pending.snapshot()
        pending.add("gone", "x2", "d2") DATA.npcDead.w1.dog = 6     -- after the save was asked for
        pending.savedAs("Auto-w1-1", S)
    ''')
    assert game.eval("keys()") == "x1=d1 x2=d2"
    game.run('load("Auto-w1-1")')
    assert game.eval("keys()") == "x1=d1"
    assert game.eval('DATA.npcDead["Auto-w1-1"].rat == 5 and DATA.npcDead["Auto-w1-1"].dog == nil') is True
    game.run('load("w1")')
    assert game.eval("keys()") == "x1=d1 x2=d2"


def test_a_save_over_an_older_one_leaves_nothing_of_it(game, tmp_path):
    _saves(game, tmp_path)
    game.run('''
        pending.add("gone", "x1", "d1") DATA.npcDead = { w1 = { rat = 5 } } pending.savedAs("w2", pending.snapshot())
        pending.clear("gone", "x1") DATA.npcDead.w1 = nil pending.savedAs("w2", pending.snapshot())
        load("w2")
    ''')
    assert not (tmp_path / "pending_w2.json").exists()
    assert game.eval("pending.count()") == 0 and game.eval("DATA.npcDead.w2") is None


def test_the_save_of_the_world_itself_changes_nothing(game, tmp_path):
    _saves(game, tmp_path)
    game.run('S = pending.snapshot() pending.add("gone", "x1", "d1") clock = 11 pending.tick() pending.savedAs("w1", S) load("w1")')
    assert game.eval("keys()") == "x1=d1"


def test_saved_into_another_slot_the_list_goes_along(game, tmp_path):
    _saves(game, tmp_path)
    game.run('pending.add("gone", "x1", "d1") clock = 11 pending.tick() DATA.npcDead = { w1 = { rat = 5 }, w2 = { old = 1 } } S = pending.snapshot() pending.carry("w2") WORLD = "w2" pending.savedAs("w2", S)')
    assert game.eval("keys()") == "x1=d1"
    game.run('load("w2")')
    assert game.eval("keys()") == "x1=d1"
    assert game.eval("DATA.npcDead.w2.rat == 5 and DATA.npcDead.w2.old == nil") is True


def test_the_list_of_an_autosave_that_is_gone_goes_too(game, tmp_path):
    _saves(game, tmp_path)
    game.run('''
        pending.add("gone", "x1", "d1") DATA.npcDead = { w1 = { rat = 5 } }
        for i = 1, 6 do pending.savedAs("Auto-w1-" .. i, pending.snapshot()) end
        pending.drop("Auto-w1-2")
        load("Auto-w1-1")                    -- the oldest: still on the disk, so is its list
    ''')
    assert not (tmp_path / "pending_Auto-w1-2.json").exists() and game.eval('DATA.npcDead["Auto-w1-2"]') is None
    assert game.eval("keys()") == "x1=d1" and game.eval('DATA.npcDead["Auto-w1-1"].rat') == 5


def test_the_list_being_used_is_not_dropped(game, tmp_path):
    _saves(game, tmp_path)
    game.run('''
        pending.add("gone", "x1", "d1") pending.savedAs("Auto-w1-1", pending.snapshot())
        load("Auto-w1-1") pending.count() pending.drop("Auto-w1-1")
    ''')
    assert (tmp_path / "pending_Auto-w1-1.json").exists()


OTHER = '''
    WORLD = "w2" pending.add("gone", "of_w2", "d") load("w1") pending.add("gone", "of_w1", "d")
    DATA.npcDead = { w1 = { rat = 5 }, w2 = { cat = 6 } }
    S = pending.snapshot() pending.carry("w2") WORLD = "w2"
'''


@pytest.mark.parametrize("more", ["", 'pending.add("gone", "later", "d") clock = 11 pending.tick() '])
def test_a_slot_that_was_never_written_keeps_its_own_list(game, tmp_path, more):
    _saves(game, tmp_path)
    game.run(OTHER + more)
    assert game.eval("pending.place()") == "w1"             # where npc.lua keeps its creatures meanwhile
    assert "of_w1=d" in game.eval("keys()")
    game.run('load("w2")')
    assert game.eval("keys()") == "of_w2=d" and game.eval("DATA.npcDead.w2.cat") == 6
    game.run('load("w1")')
    assert game.eval("keys()") == ("later=d of_w1=d" if more else "of_w1=d")


def test_a_slot_that_was_written_has_the_list_at_once(game, tmp_path):
    _saves(game, tmp_path)
    game.run(OTHER + 'pending.savedAs("w2", S) P = pending.place() pending = nil package.loaded.pending = nil '
             'pending = require("pending") pending.isHost = true')                          # the game gone a moment later
    assert game.eval("P") == "w2" and game.eval("keys()") == "of_w1=d"
    assert game.eval("DATA.npcDead.w2.rat == 5 and DATA.npcDead.w2.cat == nil") is True


DONE = 'pending.register("%s", function() return true end) clock = 11 pending.tick() clock = 30 pending.tick() '


@pytest.mark.parametrize("kind, back", [("gone", "x1=d1"), ("gonp", "x1=d1"), ("swed", "x1=d1"), ("pwish", "")])
def test_what_was_made_after_the_save_is_made_again_when_it_is_loaded(game, tmp_path, kind, back):
    _saves(game, tmp_path)
    game.run('pending.add("%s", "x1", "d1") pending.savedAs("w1", pending.snapshot()) ' % kind + DONE % kind)
    assert game.eval("pending.count()") == 0 and game.eval("keys()") == ""
    game.run('load("w1")')
    assert game.eval("keys()") == back


def test_what_was_made_before_the_save_is_not(game, tmp_path):
    _saves(game, tmp_path)
    game.run('pending.add("gone", "x1", "d1") ' + DONE % "gone" + 'S = pending.snapshot() pending.savedAs("w1", S) load("w1")')
    assert game.eval("keys()") == ""


def test_what_was_made_while_the_save_was_written_is(game, tmp_path):
    _saves(game, tmp_path)
    game.run('pending.add("gone", "x0", "d0") ' + DONE % "gone" + 'clock = 0 ')
    game.run('pending.add("gone", "x1", "d1") S = pending.snapshot() clock = 60 pending.tick() ' + 'pending.savedAs("w1", S) load("w1")')
    assert game.eval("keys()") == "x1=d1"


def test_undone_after_it_was_made_it_is_not_made_again(game, tmp_path):
    _saves(game, tmp_path)
    game.run('pending.add("gone", "x1", "d1") ' + DONE % "gone" + 'pending.clear("gone", "x1") load("w1")')
    assert game.eval("keys()") == ""


def test_every_name_has_a_file_of_its_own(game, tmp_path):
    _saves(game, tmp_path)
    game.run('WORLD = "My World" pending.add("gone", "x1", "d1") pending.reset() pending.newWorld("My_World") load("My World")')
    assert game.eval("keys()") == "x1=d1"


def test_a_list_under_the_old_file_name_is_read_but_not_for_a_new_world(game, tmp_path):
    (tmp_path / "pending_My_World.json").write_text('{"gone|x1":{"k":"gone","key":"x1","d":"d1","at":1}}')
    _saves(game, tmp_path)
    game.run('load("My World")')
    assert game.eval("keys()") == "x1=d1"
    game.run('pending.reset() pending.newWorld("My World") load("My World")')
    assert game.eval("keys()") == ""


def test_a_new_world_in_a_slot_has_nothing_of_the_one_before(game, tmp_path):
    _saves(game, tmp_path)
    game.run('pending.add("gone", "x1", "d1") DATA.npcDead = { w1 = { rat = 5 } } pending.reset() pending.isHost = false')
    game.run('pending.newWorld("w1") pending.isHost = true')     # from the title screen
    assert game.eval("pending.count()") == 0 and game.eval("DATA.npcDead.w1") is None
    game.run('pending.add("gone", "x2", "d2") pending.newWorld("w1")')
    assert game.eval("pending.count()") == 0


def test_a_renamed_world_keeps_its_list(game, tmp_path):
    _saves(game, tmp_path)
    game.run('pending.add("gone", "x1", "d1") DATA.npcDead = { w1 = { rat = 5 } } pending.reset() pending.isHost = false')
    game.run('pending.newWorld("w3", "w1") pending.isHost = true load("w3")')
    assert game.eval("keys()") == "x1=d1" and game.eval("DATA.npcDead.w3.rat") == 5


def test_what_is_not_yet_written_is_when_the_world_changes(game, tmp_path):
    _saves(game, tmp_path)
    game.run('pending.add("gone", "x1", "d1") WORLD = "w2" pending.count() load("w1")')
    assert game.eval("keys()") == "x1=d1"


def test_a_guest_keeps_nothing_with_a_save(game, tmp_path):
    _saves(game, tmp_path)
    game.run('pending.isHost = false pending.add("gone", "x1", "d1", true) S = pending.snapshot() pending.savedAs("w2", S)')
    assert game.eval("S") is None and not list(tmp_path.glob("pending*"))


def test_a_save_seen_written_is_in_the_file_at_once(game, tmp_path):
    _saves(game, tmp_path)
    game.run('pending.add("gone", "x1", "d1") ' + DONE % "gone" + 'clock = 60 pending.tick() pending.savedAs("w1", pending.snapshot()) '
             'package.loaded.pending = nil pending = require("pending") pending.isHost = true')
    assert game.eval("keys()") == ""
