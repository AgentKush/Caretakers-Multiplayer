"""peers.lua: players block each other unless the host turned it off (hostset "solid");
then the own player's movement leaves the other players' bodies out (PP.passOwn)."""
from test_peers_frame import _setup


def _own(game, solid):
    _setup(game)
    game.run('''
        solid, passed = %s, {}
        package.loaded.hostset = { get = function(k) if k == "solid" then return solid end end }
        function body(name)
            return { IsValid = function() return true end,
                IgnoreActorWhenMoving = function(_, a, on) passed[#passed + 1] = { by = name, actor = a, on = on } end }
        end
        me = { IsValid = function() return true end, K2_GetActorLocation = function() return own end, CapsuleComponent = body("first") }
        peers.init(function(fmt, ...) logs[#logs + 1] = string.format(fmt, ...) end,
            function() return { Pawn = me, GetControlRotation = function() return { Pitch = 0, Yaw = 0, Roll = 0 } end } end,
            function() return clock end, function() end, "main")
        makePuppet(2)
        peers.onPos({ "pos", 1, "100", "500", "0", "0", "0", "", "", "", "", "", from = 2, seq = 1 })
        function tick() clock = clock + 3 peers.tick() end
        tick()
    ''' % solid)


def test_by_default_nothing_is_changed(game):
    _own(game, "true")
    game.run("tick()")
    assert game.eval("#passed") == 0


def test_off_passes_also_with_a_new_own_body_and_on_again_blocks(game):
    _own(game, "false")
    assert game.eval("#passed >= 1 and passed[1].on and passed[1].actor == peers.find(2).puppet") is True
    game.run('me.CapsuleComponent = body("second") tick()')
    assert game.eval("passed[#passed].by") == "second"
    game.run("solid = true tick() n = #passed tick()")
    assert game.eval("passed[#passed].on") is False and game.eval("#passed == n")


def test_in_a_seat_it_is_no_error(game):
    _own(game, "false")
    game.run("n = #passed me.CapsuleComponent = nil tick()")
    assert game.eval("#passed == n") and "error" not in game.eval("table.concat(logs, ' ')").lower()
