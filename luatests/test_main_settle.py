"""main.lua as a world begins: the title window's mouse cursor left over the game
(upstream 0.2.75), and state lines of the world before. main.lua cannot be loaded
outside the game, so its lines are taken from the source and run here."""
import re

import pytest

from conftest import SCRIPTS

SRC = (SCRIPTS / "main.lua").read_text(encoding="utf-8")


def _settle():
    m = re.search(r"local function updateSettle\(\)\n.*?\nend\n", SRC, re.S)
    assert m
    return """
        worldSince, SETTLE_MIN, SETTLE_MAX, CALM_SECONDS, HITCH = 0, 8, 30, 5, 0.15
        T, ONLY = 0, 0
        log = function() end
        realTime = function() return T end
        PC = { bShowMouseCursor = true, Pawn = { IsValid = function() return true end } }
        localPC = function() return PC end
        StaticFindObject = function() return { SetInputMode_GameOnly = function() ONLY = ONLY + 1 end } end
        OPEN = {}
        mpwindow = { isOpen = function() return OPEN.window == true end }
        pausemenu = { isOpen = function() return OPEN.menu == true end }
        death = { screenOpen = function() return OPEN.death == true end }
        """ + m.group(0).replace("local function", "function") + """
        function run() for i = 0, 100 do T = i / 10 updateSettle() end end
        """


def test_a_cursor_left_over_is_taken_away_once(game):
    game.run(_settle() + "run()")
    assert game.eval("settledAt") is not None
    assert game.eval("PC.bShowMouseCursor") is False and game.eval("ONLY") == 1
    game.run("PC.bShowMouseCursor = true run()")                    # the player's own menu, later
    assert game.eval("PC.bShowMouseCursor") is True


@pytest.mark.parametrize("what", ["window", "menu", "death"])
def test_not_while_something_open_needs_it(game, what):
    game.run(_settle() + "OPEN.%s = true run()" % what)
    assert game.eval("settledAt") is not None
    assert game.eval("PC.bShowMouseCursor") is True and game.eval("ONLY") == 0


@pytest.mark.parametrize("role, left", [("host", None), ("guest", "v")])
def test_the_host_starts_a_world_without_the_last_ones_state_lines(game, role, left):
    """A guest still in the world the host has left changed a module's settings: the line
    was kept, and applied to the same module in the older save the host loaded."""
    m = re.search(r"    if not worldSince then\n.*?\n    end\n", SRC, re.S)
    assert m
    game.run('net = { worldLeft = function() KEPT = nil end } role, KEPT = "%s", "v" realTime = function() return 5 end '
             "function enter() %s end enter()" % (role, m.group(0)))
    assert game.eval("KEPT") == left and game.eval("worldSince") == 5
    game.run('KEPT = "new" enter()')                                # not again while in the world
    assert game.eval("KEPT") == "new"
