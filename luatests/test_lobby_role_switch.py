"""lobby.lua, mustRestartFor: host and guest in one game run (upstream 0.2.68: the
game crashed when the second world settled). The other role asks for a restart;
the same one never, nor after a session that did not reach the world."""
import re

import pytest

from conftest import SCRIPTS
from test_invite import _click, _friends, _invite, _texts
from test_lobby import _host_in_world, _lobby, _sent

A, B = "76561190000000001", "76561190000000002"


def _played_as_host(game):
    lobby, net = _lobby(game)
    assert lobby.host("Huset", "online")
    game.write_in("save|0|guard|on\n")
    game.run('pump() LEVEL = "VoyageWorld2" pump() later(11) pump()')
    game.run('LEVEL = "Empty" pump() later(400) pump() later(10) pump()')
    assert lobby.role() is None                       # the session has ended on the title
    return lobby


def _played_as_guest(game):
    lobby, net = _lobby(game)
    assert lobby.join(A)
    game.run('pump() LEVEL = "VoyageWorld2" pump() later(11) pump()')
    game.run('LEVEL = "Empty" pump() later(400) pump() later(10) pump()')
    return lobby


def test_a_host_that_played_is_asked_to_restart_before_joining(game):
    lobby = _played_as_host(game)
    n = len([l for l in _sent(game, "steam") if "|join|" in l])
    assert lobby.join(A) == (False, "restart")        # the title: the caller shows the status
    game.run("pump() later(4) pump()")
    assert lobby.role() is None and not lobby.isJoining()
    assert "estart" in lobby.statusText()
    game.run("later(60)")
    assert "estart" in lobby.statusText()             # stays until something replaces it
    assert len([l for l in _sent(game, "steam") if "|join|" in l]) == n


def test_a_host_hosts_again(game):
    lobby = _played_as_host(game)
    assert not lobby.mustRestartFor("host") and lobby.mustRestartFor("guest")
    assert lobby.host("Huset", "online")
    assert lobby.role() == "host"


def test_a_guest_that_played_cannot_host(game):
    lobby = _played_as_guest(game)
    assert lobby.mustRestartFor("host") and not lobby.mustRestartFor("guest")
    lobby.cancelJoin()
    before = lobby.role()
    assert lobby.host("Huset", "online") is False
    assert lobby.newWorld("Nytt", "online") is False
    assert lobby.role() == before
    assert not [l for l in _sent(game, "steam") if "|host|" in l]


def test_a_guest_joins_the_same_and_another_host_again(game):
    lobby = _played_as_guest(game)
    assert lobby.join(A)
    assert lobby.join(B)
    assert lobby.role() == "guest"


def test_a_session_that_never_reached_the_world_does_not_count(game):
    lobby, net = _lobby(game)
    assert lobby.join(A)
    game.run("pump()")
    lobby.cancelJoin()
    assert lobby.host("Huset", "online")


def test_the_window_asks_before_it_closes():
    src = (SCRIPTS / "titlewin.lua").read_text(encoding="utf-8").replace("\r\n", "\n")
    act = src[src.index("local function actHost"):]
    assert act.index('lobby.mustRestartFor("host")') < act.index('K.close("host")')


def test_every_language_says_it():
    src = (SCRIPTS / "text.lua").read_text(encoding="utf-8")
    texts = re.findall(r'restart_to_switch = "([^"]+)"', src)
    assert len(texts) == len(re.findall(r'join_in_world = "', src)) == len(set(texts))


def _restart(game):
    return game.eval('T("restart_to_switch")')


def test_an_invite_accepted_while_hosting_says_restart_and_is_not_kept(game):
    lobby, _ = _host_in_world(game)
    _friends(game)
    game.run('NOTES = 0 require("notice").restart = function() NOTES = NOTES + 1 end')
    _invite(game)
    assert game.eval("NOTES") == 1                    # seen in the world
    assert lobby.role() == "host"                     # the guests' session goes on
    assert game.eval("FRIENDS.invite()") is None      # no button that could only refuse


def test_an_invite_on_the_title_opens_the_page_that_says_restart(game):
    lobby = _played_as_host(game)
    _friends(game)
    assert game.eval('T("multiplayer")') in _texts(game)       # the main page
    _invite(game)
    assert lobby.role() is None and game.eval("FRIENDS.invite()") is None
    assert _restart(game) in _texts(game)


def test_a_kept_invite_that_can_only_be_refused_goes_and_says_why(game):
    # Kept in singleplayer; then a world was hosted before it was clicked.
    lobby = _played_as_host(game)
    _friends(game)
    game.run('REAL = require("lobby").mustRestartFor require("lobby").mustRestartFor = function() return false end')
    game.run('LEVEL = "VoyageWorld2"')
    game.run('require("notice").restart = function() end')
    _invite(game)
    game.run('LEVEL = "Empty" require("lobby").mustRestartFor = REAL')
    _click(game, game.eval('T("join_invite")'))
    assert game.eval("FRIENDS.invite()") is None
    assert _restart(game) in _texts(game)
