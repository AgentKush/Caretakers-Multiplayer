"""A write that fails (a player's full disk) used to leave an empty file where the good
one was: state.json with the worlds' ids and settings, the guest's only inventory
file, its backups. wholefile.lua writes beside it and changes the names only then."""
import json

import pytest

from test_inv_flush import INV, IRON40

# FULL: "write" fails in the write itself, "close" only when the buffer is written out.
DISK = """
    local open = io.open
    io.open = function(p, mode)
        local f, err = open(p, mode)
        if not (f and FULL and mode and mode:find("[wa]")) then return f, err end
        return { write = function(self) if FULL == "write" then return nil, "No space left on device" end return self end,
            close = function() f:close() if FULL == "close" then return nil, "No space left on device" end return true end }
    end
"""
HOW = pytest.mark.parametrize("how", ["write", "close"])


@HOW
def test_state_json_stays_as_it_was(game, how):
    game.run(DISK)
    game.run('LOG = {} S = require("store") S.init("main", function(f, ...) LOG[#LOG + 1] = string.format(f, ...) end) '
             'S.set("worldIds", { Slot1 = "w1" })')
    game.run('FULL = "%s" A = S.set("playerName", "Ann") B = S.set("playerName", "Bo")' % how)
    assert game.eval("A") is False and game.eval("B") is False
    assert game.state()["worldIds"] == {"Slot1": "w1"}
    assert not (game.io / "state.json.tmp").exists()
    assert game.eval("#LOG") == 1                                  # said once
    game.run('FULL = nil C = S.set("playerName", "Cia")')
    assert game.eval("C") is True and game.state()["playerName"] == "Cia"


def test_an_old_file_is_kept_until_it_is_in_state_json(game):
    game.run(DISK)
    (game.io / "spelarnamn.txt").write_text("Ann")
    game.run('S = require("store") S.init("main") FULL = "write" S.migrate("spelarnamn.txt", function() end)')
    assert (game.io / "spelarnamn.txt").exists()


def test_an_empty_state_json_is_no_state_json(game):
    (game.io / "state.json").write_text("")
    (game.io / "state.json.tmp").write_text(json.dumps({"playerName": "Tmp"}))
    game.run('S = require("store") S.init("main")')
    assert game.eval('S.get("playerName")') == "Tmp"


@HOW
def test_the_guests_things_stay_as_they_were(game, how):
    game.run(INV)
    game.run(DISK)
    game.run('writef("guest_inventory_k1.txt", %r) tick() tick(21)' % IRON40)
    before = game.eval('readf("guest_inventory_n1.txt")')
    game.run('put(PACK, 1, CLOTH, 3) FULL = "%s" tick(21) OK = inv.flush("test")' % how)
    assert game.eval("OK") is False
    assert game.eval('readf("guest_inventory_k1.txt")') == IRON40
    assert game.eval('readf("guest_inventory_n1.txt")') == before
    # Written as soon as there is room, though nothing has changed since.
    game.run("FULL = nil tick(21)")
    assert "Cloth" in game.eval('readf("guest_inventory_k1.txt")')


def test_no_backup_is_pushed_out_for_one_that_cannot_be_written(game):
    game.run(INV)
    game.run(DISK)
    game.run('writef("guest_inventory_k1.txt", %r) for i = 1, 5 do writef("guest_inventory_k1.txt.bak" .. i, "b" .. i) end' % IRON40)
    game.run('tick() FULL = "write" tick(21)')
    assert [game.eval('readf("guest_inventory_k1.txt.bak%d")' % i) for i in range(1, 6)] == ["b1", "b2", "b3", "b4", "b5"]
    # The next world entered, with room: all move on by one.
    game.run('FULL = nil inv.reset() tick() tick(21)')
    assert [game.eval('readf("guest_inventory_k1.txt.bak%d")' % i) for i in range(1, 6)] == [IRON40, "b1", "b2", "b3", "b4"]


def test_a_write_cut_off_before_the_last_rename_is_taken_up(game):
    game.run(INV)
    game.run('writef("guest_inventory_k1.txt.tmp", %r) tick()' % IRON40)
    assert game.eval("PACK.slots[0].item == IRON")
    assert game.eval('readf("guest_inventory_k1.txt")') == IRON40


def test_the_last_good_tmp_survives_a_failed_write(game):
    game.run(DISK)
    (game.io / "a.txt.tmp").write_text("good")
    path = (game.io / "a.txt").as_posix()
    game.run('W = require("wholefile") FULL = "write" OK = W("%s", "new")' % path)
    assert game.eval("OK") is False and (game.io / "a.txt").read_text() == "good"


@HOW
def test_what_waits_far_off_is_tried_again(game, how):
    game.run(DISK)
    game.run('S = require("store") S.init("main") package.loaded.lobby = { world = function() return "W" end } '
             'P = require("pending") P.isHost = true P.add("gone", "a")')
    game.clock += 6
    game.run('P.tick()')
    file = game.io / "pending_W.json"
    before = file.read_text()
    game.run('P.add("gone", "b") FULL = "%s"' % how)
    game.clock += 6
    game.run('P.tick()')
    assert file.read_text() == before
    game.run("FULL = nil P.tick()")
    assert file.read_text() == before                             # not at every tick
    game.clock += 6
    game.run("P.tick()")
    assert "gone|b" in file.read_text()


def test_what_waits_is_read_after_a_write_cut_off_before_the_last_rename(game):
    (game.io / "pending_W.json.tmp").write_text(json.dumps({"gone|a": {"k": "gone", "key": "a", "at": 1}}))
    game.run('S = require("store") S.init("main") WORLD = "W" package.loaded.lobby = { world = function() return WORLD end } '
             'P = require("pending") P.isHost = true N = P.count()')
    assert game.eval("N") == 1
    game.run('P.reset() WORLD = "V" P.drop("W") WORLD = "W" N = P.count()')
    assert game.eval("N") == 0                                    # gone with its save
