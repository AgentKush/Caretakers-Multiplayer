"""lobby.lua: a world the host loads soon after making a new one still tells the
guests to follow (upstream 0.2.89). A new world may leave the map once more
before it settles, so that time counts as part of the load only until the world
has run CREATED_AFTER seconds."""
from test_lobby import _lobby, _sent


def _new_world(game):
    lobby, net = _lobby(game)
    game.run('''
        local U = require("UEHelpers")
        U.GetGameplayStatics = function() return { CreateSaveGameObject = function()
            return { SetToDefaults = function() end, SetSlotName = function() end } end } end
    ''')
    assert lobby.newWorld("Nytt", "online")
    game.run('pump() LEVEL = "VoyageWorld2" pump()')
    # With nobody there net.lua writes no line for the others.
    game.write_in("steam|0|peer|2|udp:1\n2>hello|1|%s||Anna|@WIRE@\n" % lobby.VERSION)
    game.run('pump()')
    return lobby


def test_guests_follow_a_host_that_leaves_a_settled_new_world(game):
    _new_world(game)
    game.run('later(35) pump() LEVEL = "Empty" pump()')
    assert len(_sent(game, "hostmove")) == 1


def test_a_new_world_that_leaves_the_map_while_it_settles_does_not_end(game):
    _new_world(game)
    game.run('later(15) pump() LEVEL = "Empty" pump()')
    assert _sent(game, "hostmove") == []


def test_guests_follow_a_load_soon_after_a_new_world(game):
    lobby = _new_world(game)
    game.run('later(20) pump()')
    game.write_in("save|0|world|Huset|1\nsave|0|listdone\n")
    game.run('pump()')
    assert lobby.loadWorld("Huset")
    game.run('LEVEL = "Empty" pump()')
    assert len(_sent(game, "hostmove")) == 1


def test_guests_follow_a_second_new_world_soon_after_the_first(game):
    lobby = _new_world(game)
    game.run('later(20) pump()')
    assert lobby.newWorldFromGame("Nyare")
    game.run('LEVEL = "Empty" pump()')
    assert len(_sent(game, "hostmove")) == 1
