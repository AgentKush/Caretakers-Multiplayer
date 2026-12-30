"""Upstream 0.2.93 to 0.2.99 filed the host's own save as an ordinary world of each guest.
Hosted with this version, the player stood there as the other one, with the other
one's things, and their own lay unread in person_<id>.txt. coopnet tells which saves
these are (saves.py other_bodies); the player's own things are put back once."""
import pytest

from conftest import table
from test_inv_flush import ALIVE, INV, IRON40
from test_lobby import _lobby

A, B = "a" * 32, "b" * 32
PERSON = "#start\n#body|50.000|80.000\n" + IRON40 + "VaultInventory|0|/Game/Items/Lamp.Lamp|1|0|30|\n"


def _load(game, body="%s/%s" % (A, B), person=B):
    game.run(INV + ALIVE)
    game.run('ROLE, BODY = "host", "%s" put(PACK, 0, CLOTH, 7) CLEARED = 0' % body)
    game.run("function PACK:ClearItems() CLEARED = CLEARED + 1 self.slots = {} end")
    if person:
        game.run('writef("person_%s.txt", %r)' % (person, PERSON))


def _said(game, text):
    return [l for l in table(game.eval("logs")) if text in l]


def test_the_players_own_things_take_the_place_of_the_other_ones(game):
    _load(game)
    game.run("for _ = 1, 25 do tick(1) end")
    assert game.eval("CLEARED") == 1
    assert game.eval("PACK.slots[0].item == IRON and PACK.slots[0].count == 40")
    assert game.eval("OWNED") is True
    # Neither the mark nor the vault's line was tried as an item.
    assert not _said(game, "skipping") and not _said(game, "could not put")
    # Both kept: this player's file as it was, and what the other one had.
    assert game.eval('readf("person_%s.txt")' % B) == PERSON == game.eval('readf("person_%s.txt.bak")' % B)
    assert "Cloth" in game.eval('readf("person_%s.txt.other")' % B)
    # From now on this player's copy.
    game.run("tick(21) tick(21)")
    assert "Iron" in game.eval('readf("host_inventory_W.txt")')


def test_without_a_file_nobody_is_emptied(game):
    _load(game, person=None)
    game.run("for _ = 1, 25 do tick(1) end")
    assert game.eval("CLEARED") == 0 and game.eval("PACK.slots[0].item == CLOTH")
    assert _said(game, "left as it is") and game.eval("OWNED") is True


def test_a_restore_that_breaks_keeps_the_copy_and_is_tried_again(game):
    _load(game)
    game.run('writef("host_inventory_W.txt", "old\\n") COMPS_THROW = true for _ = 1, 25 do tick(1) end COMPS_THROW = false')
    game.run("tick(21) tick(21)")
    assert game.eval("CLEARED") == 0 and game.eval("OWNED") is None
    assert game.eval('readf("host_inventory_W.txt")') == "old\n"
    game.run("inv.reset() for _ = 1, 25 do tick(1) end")
    assert game.eval("PACK.slots[0].item == IRON")


def test_no_room_for_the_backup_means_no_restore(game):
    _load(game)
    game.run("""local open = io.open
        io.open = function(p, m) if m == "wb" and p:find("person_", 1, true) then return nil, "full" end return open(p, m) end
        for _ = 1, 25 do tick(1) end""")
    assert game.eval("CLEARED") == 0 and game.eval("PACK.slots[0].item == CLOTH") and game.eval("OWNED") is None


def test_a_world_of_ones_own_is_left_alone(game):
    _load(game)
    game.run("BODY = nil for _ = 1, 25 do tick(1) end")
    assert game.eval("CLEARED") == 0 and game.eval("PACK.slots[0].item == CLOTH")


# --- lobby.lua: which save is one ---------------------------------------------

def _list(game, *worlds):
    now = game.eval("os.time()")
    game.write_in("".join("save|0|world|%s|%d%s\n" % (n, now + dt, "|" + ids if ids else "") for n, dt, ids in worlds)
                  + "save|0|listdone\n")


def _host(game, name, *worlds):
    """Hosts `name`, with coopnet's answers as they come."""
    lobby = game.require("lobby")
    game.run('LEVEL = "Empty"')
    lobby.host(name, "online")
    game.write_in("save|0|guard|on\n")
    game.run("pump()")
    _list(game, *worlds)
    game.run('pump() LEVEL = "VoyageWorld2" pump() later(11) pump()')
    return lobby


def _written(game):
    """The save asked for is on disk."""
    game.run("later(1) pump()")


def test_the_save_is_the_other_players_until_the_own_things_are_saved(game):
    _lobby(game)
    game.run('sub = FindAllOf("VoyageGameStateSubsystem")[1] AGE = 100 sub.GetTimeSinceLastSave = function() return AGE end later(0)')
    lobby = _host(game, "Slot3", ("Slot3", -9000, A))
    # Saved before the things are back: that save is the other one's too.
    lobby.saveNow("Slot4")
    game.run("AGE = 0")
    _written(game)
    assert game.state()["otherBody"]["slot4"]["ids"] == A
    assert lobby.otherBody() == A
    lobby.ownPlayer()
    assert lobby.otherBody() is None
    game.run("AGE = 100")
    lobby.saveNow("Slot4")
    game.run("AGE = 0")
    _written(game)
    assert not game.state()["otherBody"]


def test_a_save_marked_here_and_written_since_is_ones_own(game):
    _lobby(game)
    game.run('later(0) require("store").setIn("otherBody", "slot4", { ids = "%s", at = os.time() })' % A)
    lobby = _host(game, "Slot4", ("Slot4", 5, None))
    assert lobby.otherBody() is None


def test_a_save_marked_here_is_known_when_it_is_loaded(game):
    _lobby(game)
    game.run('later(0) require("store").setIn("otherBody", "slot4", { ids = "%s", at = os.time() })' % A)
    lobby = _host(game, "Slot4", ("Slot4", -1, None))
    assert lobby.otherBody() == A


def test_the_mark_goes_along_with_a_rename_and_not_to_the_next_world_there(game):
    lobby, net = _lobby(game)
    game.run("later(0)")
    _list(game, ("Slot3", -9000, A))
    game.run("pump()")
    assert lobby.renameWorld("Slot3", "Mine")
    assert game.state()["otherBody"]["mine"]["ids"] == A
    _list(game, ("Mine", -9000, None))
    game.run("pump()")
    lobby.deleteWorld("Mine")
    assert not game.state()["otherBody"]


def test_an_answer_that_never_came_is_asked_for_again(game):
    lobby, net = _lobby(game)
    lobby.host("Slot3", "online")
    game.write_in("save|0|guard|on\n")
    game.run('pump() LEVEL = "VoyageWorld2" pump() later(12) pump()')
    _list(game, ("Slot3", -9000, A))
    game.run("pump()")
    assert lobby.otherBody() == A
