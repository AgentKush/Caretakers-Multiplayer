"""peers.lua: the own player's movement leaves the other players' bodies out
(PP.passOwn). A puppet is placed and never gives way, so whoever stood in its
path was pushed aside, by seven others on one boat all the time (2026-12-29).
Its capsule goes on blocking creatures."""
import re
from pathlib import Path

from test_peers_frame import _setup

SRC = (Path(__file__).resolve().parent.parent / "mod" / "CoopSync" / "Scripts" / "peers.lua").read_text(encoding="utf-8")

BODY = '''
function body(name)
    local cap = { IsValid = function() return true end }
    function cap:IgnoreActorWhenMoving(a, on) passed[#passed + 1] = { by = name, actor = a, on = on } end
    return cap
end
passed = {}
'''


def _own(game):
    """The own pawn of test_peers_frame's setup, with a capsule."""
    _setup(game)
    game.run(BODY)
    game.run('''
        me = { IsValid = function() return true end, K2_GetActorLocation = function() return own end, CapsuleComponent = body("first") }
        peers.init(function(fmt, ...) logs[#logs + 1] = string.format(fmt, ...) end,
            function() return { Pawn = me, GetControlRotation = function() return { Pitch = 0, Yaw = 0, Roll = 0 } end } end,
            function() return clock end, function() end, "main")
        other = makeChar(9)
    ''')


def test_the_own_body_passes_the_other_player(game):
    _own(game)
    assert game.eval('peers.passOwn({ puppet = other })') is True
    assert game.eval('#passed == 1 and passed[1].actor == other and passed[1].on == true') is True


def test_a_seat_or_no_body_is_no_error(game):
    _own(game)
    game.run('me.CapsuleComponent = nil')
    assert game.eval('peers.passOwn({ puppet = other })') is False
    game.run('me.CapsuleComponent = { IsValid = function() return false end }')
    assert game.eval('peers.passOwn({ puppet = other })') is False
    game.run('me = nil')
    assert game.eval('peers.passOwn({ puppet = other })') is False
    assert game.eval('#passed') == 0


def test_a_new_own_body_is_told_too(game):
    """After a respawn: the tick says it again with the deck check."""
    _own(game)
    game.run('''
        makePuppet(2)
        peers.onPos({ "pos", 1, "100", "500", "0", "0", "0", "", "", "", "", "", from = 2, seq = 1 })
        peers.tick()
        first = #passed
        me.CapsuleComponent = body("second")
        clock = 103
        peers.tick()
    ''')
    assert game.eval('first') >= 1
    assert game.eval('passed[#passed].by') == "second"
    assert game.eval('passed[#passed].actor == peers.find(2).puppet') is True


def test_creatures_are_still_blocked():
    for a, b in (("local function addBlocker(actor)", "local function addSwarmAttractor"), ("function PP.spawn(p)", "function PP.dropHelper(p)")):
        assert re.search(r"cap:SetCollisionResponseToChannel\(2, 2\)", SRC[SRC.index(a):SRC.index(b)])
