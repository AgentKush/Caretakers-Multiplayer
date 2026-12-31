"""The player is called what Steam calls them (user 2026-12-31), also over a name saved
before; a copy of a world named after a former name is still known as the player's own."""
from test_invite import _setup
from test_lobby import _guest_of, _lobby, _sent, table

ME = "76561190000000009"


def _asked(game):
    return [l for l in _sent(game, "steam") if "|name|" + ME in l]


def test_steams_name_wins_over_the_saved_one_and_is_asked_again(game):
    _setup(game)
    game.run('LOBBY = require("lobby") LOBBY.setPlayerName("Cia") LOBBY.me = "%s" n = 0 later(31) pump()' % ME)
    assert _asked(game)
    game.write_in("steam|0|name|%s|Mighty\n" % ME)
    game.run("pump()")
    assert game.eval("LOBBY.playerName") == "Mighty" and game.state()["playerName"] == "Mighty"
    before = len(_asked(game))
    game.run("later(31) pump()")
    assert len(_asked(game)) > before


def test_no_answer_keeps_the_saved_name(game):
    _setup(game)
    game.run('LOBBY = require("lobby") LOBBY.setPlayerName("Cia") LOBBY.me = "%s"' % ME)
    game.write_in("steam|0|name|%s|\n" % ME)
    game.run("pump()")
    assert game.eval("LOBBY.playerName") == "Cia"


def test_a_copy_under_a_former_name_is_still_the_own(game):
    lobby, net = _lobby(game)
    lobby.setPlayerName("Cia")
    lobby.setPlayerName("Mighty")
    lobby.setPlayerName("Mighty")
    _guest_of(game, lobby, "Bo", "Cia-W")
    assert lobby.ownOrigin() == "W"
    assert lobby.copyNameKeys() is None                   # not taken for another guest's
    lobby.cancelJoin()
    _guest_of(game, lobby, "Bo", "Mighty-W")
    assert lobby.ownOrigin() == "W"
    lobby.cancelJoin()
    _guest_of(game, lobby, "Bo", "Al-W")
    assert lobby.ownOrigin() is None and table(lobby.copyNameKeys()) == ["name_Al_W"]


def test_the_former_names_are_few_and_each_once(game):
    lobby, net = _lobby(game)
    for i in range(30):
        lobby.setPlayerName("N%d" % (i % 14))
    former = game.state()["formerNames"]
    assert len(former) == 10 == len(set(former)) and lobby.playerName not in former
