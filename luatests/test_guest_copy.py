"""lobby.lua: a guest's copy of the host's world, once that player has hosted it and played
on, was written over the next time they were a guest there (upstream 0.2.93)."""
import pytest

from conftest import table
from test_lobby import _guest_in_world, _guest_of, _host_in_world, _lobby

COPIES = 'require("store").getIn("copies", "%s")'


def _list(game, *worlds):
    game.write_in("".join("save|0|world|%s|%d\n" % (w, 100 + i) for i, w in enumerate(worlds)) + "save|0|listdone\n")
    game.run("pump()")


def _saved(game, world="W", wid="", there=()):
    """The host saves; returns where this guest then does."""
    game.write_in("1>worldname|2|%s||%s\n1>hsaved|3|Vard|%s\n" % (world, wid, world))
    game.run("pump()")
    _list(game, *there)
    n = game.eval("#SAVES")
    game.run("later(61) pump()")
    return table(game.eval("SAVES"))[n:]


def _own(game, name, wid):
    game.run('require("store").setIn("copies", "%s", "%s")' % (name, wid))


def test_its_own_copy_is_written_again(game):
    _guest_in_world(game)
    assert _saved(game, wid="w1") == ["Coop/Vard-W"] and game.eval(COPIES % "Vard-W") == "w1"
    assert _saved(game, wid="w1", there=["Vard-W"]) == ["Coop/Vard-W"]
    game.run('require("lobby").cancelJoin()')


@pytest.mark.parametrize("record", [None, "w0"])
def test_another_world_of_that_name_is_left_alone(game, record):
    """Played on since, from a version without the record, or another world of the host's."""
    _guest_in_world(game)
    if record:
        _own(game, "Vard-W", record)
    assert _saved(game, wid="w1", there=["vard-w"]) == ["Coop/Vard-W (2)"]
    assert game.eval(COPIES % "Vard-W") == record and game.eval(COPIES % "Vard-W (2)") == "w1"


def test_the_second_copy_is_used_again_also_when_the_first_is_deleted(game):
    _guest_in_world(game)
    _own(game, "Vard-W (2)", "w1")
    assert _saved(game, wid="w1", there=["Vard-W", "Vard-W (2)"]) == ["Coop/Vard-W (2)"]


def test_with_the_first_deleted(game):
    _guest_in_world(game)
    _own(game, "Vard-W (2)", "w1")
    assert _saved(game, wid="w1", there=["Vard-W (2)"]) == ["Coop/Vard-W (2)"]


def test_a_third_when_two_were_played_on(game):
    _guest_in_world(game)
    assert _saved(game, wid="w1", there=["Vard-W", "Vard-W (2)"]) == ["Coop/Vard-W (3)"]


def test_nothing_is_written_until_the_worlds_are_known(game):
    _guest_in_world(game)
    game.write_in("1>hsaved|3|Vard|W\n")
    game.run("later(61) pump()")
    n = game.eval("#SAVES")
    game.run("later(5) pump()")
    assert game.eval("#SAVES") == n
    _list(game, "Vard-W")
    assert table(game.eval("SAVES"))[n:] == ["Coop/Vard-W (2)"]


def test_no_answer_goes_into_the_client_copy(game):
    _guest_in_world(game)
    game.write_in("1>hsaved|3|Vard|W\n")
    game.run("later(61) pump()")
    n = game.eval("#SAVES")
    game.run("later(11) pump()")
    assert table(game.eval("SAVES"))[n:] == ["Coop/_client"]


def test_the_host_goes_on_in_another_slot(game):
    _guest_in_world(game)
    _saved(game, wid="w1")
    _own(game, "Vard-X", "w9")
    assert _saved(game, "X", "w1", ["Vard-W", "Vard-X"]) == ["Coop/Vard-X (2)"]


def test_the_next_world_is_not_written_into_the_last_ones_copy(game):
    lobby, net = _guest_in_world(game)
    _saved(game, wid="w1")
    game.write_in("1>worldname|2|X|7|w2\n")
    game.run("pump()")
    assert lobby.hostCopy() is None


@pytest.mark.parametrize("name", ["W", "Auto-W-20261229-201435"])
def test_a_copy_hosted_and_saved_is_this_players_own(game, name):
    lobby, net = _host_in_world(game)
    game.run("PENDING = false")
    _own(game, "W", "w1")
    _own(game, "Other", "w2")
    lobby.saveNow(name)
    assert game.eval(COPIES % "W") is None and game.eval(COPIES % "Other") == "w2"


def test_a_copy_deleted_or_renamed_has_no_record_left(game):
    lobby, net = _lobby(game)
    for n in "ABC":
        _own(game, n, "w1")
    lobby.deleteWorld("A")
    lobby.renameWorld("B", "C")
    assert [game.eval(COPIES % n) for n in "ABC"] == [None, None, None]


def test_ids_when_a_name_is_used_again(game):
    lobby, net = _lobby(game)
    game.run('require("store").setIn("worldIds", "A", "w7")')
    lobby.renameWorld("A", "B")
    assert game.eval('require("store").getIn("worldIds", "B")') == "w7"
    lobby["import"](1, "Slot3")
    assert game.eval('require("store").getIn("worldIds", "Slot3"):match("^w%d+$") ~= nil') is True


def test_the_keys_of_a_numbered_copy(game):
    lobby, net = _lobby(game)
    lobby.setPlayerName("Cia")
    _guest_of(game, lobby, "Bo", "Al-W (2)")
    assert table(lobby.copyNameKeys()) == ["name_Al_W__2_", "name_Al_W"]
    assert lobby.unnumbered("W (2)") == "W" and lobby.unnumbered("W") is None


def test_another_world_of_the_same_name_while_playing(game):
    _guest_in_world(game)
    _saved(game, wid="w1")
    assert _saved(game, wid="w2", there=["Vard-W"]) == ["Coop/Vard-W (2)"]


def test_the_worlds_are_asked_for_once_and_forgotten_on_leaving(game):
    lobby, net = _guest_in_world(game)
    game.run('LISTS = 0 local f = require("net").send require("net").send = function(a, b, ...) '
             'if a == "save" and b == "list" then LISTS = LISTS + 1 end return f(a, b, ...) end')
    _saved(game, wid="w1")
    _saved(game, wid="w1", there=["Vard-W"])
    assert game.eval("LISTS") == 1 and lobby.hostCopy() == "Vard-W"
    game.run('LEVEL = "Empty" pump() later(30) pump() later(30) pump()')
    assert lobby.role() is None and lobby.hostCopy() is None


def test_a_new_copy_has_an_id_and_lists_of_its_own(game):
    """One renamed away took the id along; one hosted without a save left its lists."""
    lobby, net = _guest_in_world(game)
    game.run('NEW = {} require("pending").newWorld = function(n) NEW[#NEW + 1] = n end '
             'require("store").setIn("worldIds", "Mine", "Vard-W")')
    _saved(game, wid="w1")
    first = game.eval('require("store").getIn("worldIds", "Vard-W")')
    assert first.startswith("w2") and table(game.eval("NEW")) == ["Vard-W"]
    _saved(game, wid="w1", there=["Vard-W"])
    assert game.eval('require("store").getIn("worldIds", "Vard-W")') == first and game.eval("#NEW") == 1


def test_a_list_emptied_half_way_is_not_trusted(game):
    lobby, net = _guest_in_world(game)
    game.run("later(30) pump()")
    game.write_in("1>hsaved|3|Vard|W\n")
    game.run("pump()")
    game.write_in("save|0|world|Vard-W|100\n")
    game.run("pump()")
    lobby.refresh()                                              # the Multiplayer window opened
    game.write_in("save|0|listdone\n")
    game.run("pump()")
    assert lobby.hostCopy() is None
    _list(game, "Vard-W")
    assert lobby.hostCopy() == "Vard-W (2)"


def test_a_list_that_never_came_is_forgotten(game):
    lobby, net = _guest_in_world(game)
    lobby.refresh()
    game.run("later(30) pump()")
    game.write_in("1>hsaved|3|Vard|W\n")
    game.run("pump()")
    _list(game)
    assert lobby.hostCopy() == "Vard-W"


@pytest.mark.parametrize("there, name", [(["\u00f6st-W"], "\u00d6st-W (2)"), (["\u00d6st-W (4)"], "\u00d6st-W (4)")])
def test_other_letters_and_a_lone_high_number(game, there, name):
    lobby, net = _guest_in_world(game)
    _own(game, "\u00d6st-W (4)", "w1")
    game.write_in("1>worldname|2|W||w1\n1>hsaved|3|\u00d6st|W\n")
    game.run("pump()")
    _list(game, *there)
    assert lobby.hostCopy() == name


FROM = 'require("store").getIn("copiedFrom", require("store").getIn("worldIds", "%s"))'


def _join(game, lobby, host, world, wid, origin=""):
    lobby.join("76561190000000009")
    game.write_in("steam|0|slot|3|8\n1>welcome|1|x||%s|3|8|@WIRE@\n1>worldname|2|%s||%s|%s\n" % (host, world, wid, origin))
    game.run("pump()")


def test_a_third_player_finds_its_things_after_a_host_swap(game):
    """Vard hosts, Bo keeps a copy and hosts it: Cia's things are under Vard's world's id."""
    lobby, net = _lobby(game)
    lobby.setPlayerName("Cia")
    _join(game, lobby, "Vard", "W", "w2026")
    first = lobby.guestNameKey()
    lobby.cancelJoin()
    _join(game, lobby, "Bo", "Vard-W", "w2027", first)          # what Bo's game sends, below
    assert table(lobby.copyNameKeys()) == [first] == ["name_Vard_w2026"]
    lobby.cancelJoin()
    _join(game, lobby, "Bo", "Vard-W", "w2027")                 # an older copy: by its name
    assert table(lobby.copyNameKeys()) == ["name_Vard_W"]


def test_a_copy_knows_the_world_it_came_from(game):
    lobby, net = _guest_in_world(game)
    key = "name_%s_w1" % lobby.peerName
    _saved(game, wid="w1")
    assert game.eval(FROM % "Vard-W") == key
    first = game.eval('require("store").getIn("worldIds", "Vard-W")')
    lobby.renameWorld("Vard-W", "Mine")
    assert game.eval(FROM % "Mine") == key
    lobby.deleteWorld("Vard-W")                                  # the renamed one still has it
    assert game.eval(FROM % "Mine") == key
    lobby.deleteWorld("Mine")
    assert game.eval('require("store").getIn("copiedFrom", "%s")' % first) is None


def test_a_copy_of_a_copy_keeps_both(game):
    lobby, net = _guest_in_world(game)
    game.write_in("1>worldname|2|Al-W||w5|name_Al_w4\n1>hsaved|3|Vard|Al-W\n")
    game.run("pump()")
    _list(game)
    game.run("later(61) pump()")
    assert game.eval(FROM % "Vard-Al-W") == "name_%s_w5/name_Al_w4" % lobby.peerName


def test_the_host_tells_where_its_copy_came_from(game):
    lobby, net = _host_in_world(game)
    game.run('S = require("store") S.setIn("copiedFrom", require("lobby").worldId(), "name_Vard_w1")')
    game.write_in("steam|0|peer|2|a\n2>hello|1|x||Anna|@WIRE@\n")
    game.run("pump() later(2) pump() later(2) pump() later(2) pump()")
    told = [l.split("|") for l in game.out_lines() if l.startswith("@2|worldname|")]
    assert told and told[-1][-1] == "name_Vard_w1"
    assert lobby.saveNow("Slot4")                                # into another slot: the same world
    told = [l.split("|") for l in game.out_lines() if l.startswith("worldname|")]
    assert told[-1][2] == "Slot4" and told[-1][-1] == "name_Vard_w1"


@pytest.mark.parametrize("bad", ["../../x", "name_../../x", "name_a\\..\\b:c", "name_" + "a" * 300, "x"])
def test_a_key_from_another_game_is_no_path(game, bad):
    lobby, net = _lobby(game)
    _join(game, lobby, "Bo", "Huset", "w9", bad)
    for k in table(lobby.copyNameKeys() or game.eval("{}")):
        assert k.startswith("name_") and not set(k) & set("./\\:")


def test_old_entries_do_not_pile_up(game):
    """At most four worlds back, and none for a copy that was written anew."""
    lobby, net = _guest_in_world(game)
    game.write_in("1>worldname|2|W||w1|%s\n1>hsaved|3|Vard|W\n" % "/".join("name_A%d_w" % n for n in range(9)))
    game.run("pump()")
    _list(game)
    game.run('S = require("store") S.setIn("worldIds", "Vard-W", "old") S.setIn("copiedFrom", "old", "name_X_x") later(61) pump()')
    assert game.eval(FROM % "Vard-W") == "name_%s_w1/name_A0_w/name_A1_w/name_A2_w" % lobby.peerName
    assert game.eval('S.getIn("copiedFrom", "old")') is None
