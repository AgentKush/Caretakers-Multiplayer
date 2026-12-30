"""Hosting a world whose autosave is newer than its own save asks which of the two to
load (upstream 0.2.92, report 20261224-123811: half an hour lost without a word)."""
import re

import pytest

from conftest import SCRIPTS
from test_lobby import _lobby

NAME = "Auto-Slot3-20261229-101500"

WIN = '''
T = require("text")
hosted, asked, closed = {}, nil, 0
lobby = require("lobby")
lobby.host = function(n, m) hosted[#hosted + 1] = n .. "|" .. m return true end
lobby.mustRestartFor = function() return BLOCKED == true end
tw = require("titlewin")
kit = { lobby = lobby, SLOTS = 10, log = function() end, upper = function(s) return s end,
    show = function(_, _, d) shown = d end,
    close = function() closed = closed + 1 end,
    selected = function() return SEL end,
}
-- The real window code, over a window of stand-in widgets.
mw = require("mpwindow")
mw.init(function() end, function() end, lobby)
local real = mw.kit
mw.kit = function() local k = real() for n, v in pairs(kit) do k[n] = v end return k end
FText = function(s) return s end
local addr = 0
function widget(name)
    addr = addr + 1
    local w, a = { name = name }, addr
    function w:IsValid() return true end
    function w:GetAddress() return a end
    function w:IsHovered() return OVER == self end
    function w:GetIsEnabled() return true end
    function w:SetText(t) self.text = t end
    function w:SetIsEnabled() end
    function w:GetParent() return { SetVisibility = function(_, v) w.vis = v end } end
    return w
end
WINS = { tab = 1, tabs = {}, tabText = { "Host" }, tabLines = {}, rows = {}, sel = {}, help = {}, action = {}, btn = {}, lists = {},
    hover = { static = {}, host = {} }, foot = { SetActiveWidgetIndex = function(_, i) footer = i end },
    det = { HeaderTB = widget("h"), DescriptionTB = widget("d") } }
WINS.defs = { { id = "host", tab = function() return "Host" end, default = function() return "" end,
    act = function(...) return tw.HOST.act(...) end } }
for _, k in ipairs({ "no", "other", "yes" }) do
    local w = widget(k)
    WINS.btn[k], WINS.action[w:GetAddress()] = w, k
    table.insert(WINS.hover.static, w)
end
local i = 1
while true do
    local n = debug.getupvalue(mw.mouse, i)
    if not n then break end
    if n == "W" then debug.setupvalue(mw.mouse, i, WINS) end
    i = i + 1
end
function click(d, a) SEL = d tw.HOST.act(WINS, a or "online") end
function press(w) OVER = w mw.mouse({ "mouse", "x", "1" }) end
function question() return WINS.question ~= nil and WINS.det.DescriptionTB.text or nil end
'''


def _worlds(game, *ws):
    """coopnet's list: the worlds told before and these."""
    game.listed = getattr(game, "listed", ()) + ws
    for n, t in game.listed:
        game.write_in("save|0|world|%s|%d\n" % (n, t))
    game.write_in("save|0|listdone\n")
    game.run("pump()")


def _newer(game, name="Slot3"):
    return game.eval('(function() local w = require("lobby").newerAutosave("%s") return w and w.name end)()' % name)


def test_only_an_autosave_a_minute_newer_of_that_world_counts(game):
    _lobby(game)
    _worlds(game, ("Slot3", 1000), (NAME, 1059), ("Slot30", 100), ("Auto-Slot1-20261229-101500", 9000))
    assert _newer(game) is None
    assert _newer(game, "Slot30") is None and _newer(game, "Slot1") is None and _newer(game, NAME) is None
    _worlds(game, ("Auto-Slot3-20261229-102000", 1060), ("Auto-Slot3-20261229-101800", 1055))
    assert _newer(game) == "Auto-Slot3-20261229-102000"


def _window(game):
    _lobby(game)
    _worlds(game, ("Slot3", 1000), ("Slot4", 1000), (NAME, 5000))
    game.run(WIN)


SLOT3 = '{ kind = "world", n = 3, name = "Slot3" }'


def test_the_choice_is_asked_and_both_answers_load_what_they_say(game):
    for button, loaded in (("yes", NAME), ("other", "Slot3")):
        _window(game)
        game.run('hosted, closed = {}, 0 click(%s, "lan")' % SLOT3)
        assert game.eval("#hosted") == 0 and game.eval("closed") == 0
        q = game.eval("question()")
        for key, t in (("newer_auto", 5000), ("newer_slot", 1000)):
            assert game.eval('T("%s", mw.kit().when(%d))' % (key, t)) in q
        # Where to keep it is named by the buttons that are really there.
        assert game.eval('T("mp_open") .. " > " .. T("mp_tab_saves") .. " > " .. T("mp_save")') in q
        assert game.eval("WINS.btn.other.text") == "Slot 3" and game.eval("WINS.btn.other.vis") != 1
        game.run(f"press(WINS.btn.{button})")
        assert list(game.eval("hosted").values()) == [loaded + "|lan"] and game.eval("closed") == 1


def test_cancel_loads_nothing(game):
    _window(game)
    game.run("click(%s) press(WINS.btn.no)" % SLOT3)
    assert game.eval("#hosted") == 0 and game.eval("closed") == 0
    assert game.eval("question()") is None and game.eval("footer") == 0


def test_picking_another_row_takes_the_question_away(game):
    _window(game)
    game.run("""click(%s)
        row = widget("Slot 4")
        WINS.rows[row:GetAddress()] = { page = "host", data = { kind = "world", n = 4, name = "Slot4" } }
        WINS.help[row:GetAddress()] = { "SLOT 4", "" }
        table.insert(WINS.hover.host, row)
        press(row) press(WINS.btn.yes)""" % SLOT3)
    assert game.eval("question()") is None and game.eval("footer") == 0
    assert game.eval("#hosted") == 0


def test_picking_another_row_takes_a_typed_line_away(game):
    _window(game)
    game.run("""typed = 0
        WINS.input = widget("input")
        WINS.input.EditableTextBox = { GetText = function() return { ToString = function() return "New" end } end }
        ok = widget("ok") WINS.btn.textok, WINS.action[ok:GetAddress()] = ok, "textok"
        table.insert(WINS.hover.static, ok)
        mw.kit().askText(WINS, "a", "b", "name_hint", "", 40, function() typed = typed + 1 end)
        press(ok) before = typed
        mw.kit().askText(WINS, "a", "b", "name_hint", "", 40, function() typed = typed + 1 end)
        row = widget("Slot 4")
        WINS.rows[row:GetAddress()] = { page = "host", data = { kind = "world", n = 4, name = "Slot4" } }
        table.insert(WINS.hover.host, row)
        press(row) press(ok)""")
    assert game.eval("before") == 1 and game.eval("typed") == 1 and game.eval("footer") == 0


def test_a_question_without_a_second_answer_hides_its_button(game):
    _window(game)
    game.run('click(%s) mw.kit().ask(WINS, "a", "b", "mp_delete_yes", function() end)' % SLOT3)
    assert game.eval("WINS.btn.other.vis") == 1
    game.run("press(WINS.btn.other)")
    assert game.eval("#hosted") == 0


def test_loading_from_inside_a_world_asks_as_well(game):
    _window(game)
    game.run("""loaded = {} lobby.loadWorld = function(n) loaded[#loaded + 1] = n end
        WINS.defs[1].id, WINS.defs[1].act, WINS.hover.saves = "saves", nil, {}
        local function pick(n)
            local r = widget("r" .. n)
            WINS.rows[r:GetAddress()] = { page = "saves", data = { kind = "slot", n = n, name = "Slot" .. n } }
            WINS.hover.saves[#WINS.hover.saves + 1] = r
            press(r)
        end
        load = widget("load") WINS.action[load:GetAddress()] = "load" table.insert(WINS.hover.static, load)
        pick(3) press(load) q3 = question() press(WINS.btn.yes)
        pick(4) press(load) q4 = question() press(WINS.btn.yes)""")
    assert list(game.eval("loaded").values()) == [NAME, "Slot4"]
    assert game.eval("q3").startswith(game.eval('T("mp_load_q", "Slot 3")'))
    newer = game.eval('T("newer_question")')
    assert newer in game.eval("q3") and newer not in game.eval("q4")


@pytest.mark.parametrize("put", ['renameWorld("Foo", "Slot3")', 'import(1, "Slot3")'])
def test_the_autosave_of_the_world_that_was_in_the_slot_before_is_not_offered(game, put):
    _lobby(game)
    game.run('l = require("lobby") l.worlds = {} ok = l.' + put)
    assert game.eval("ok") is True
    now = int(game.eval("os.time()"))
    _worlds(game, ("Slot3", now - 9000), (NAME, now - 100))
    assert _newer(game) is None
    # Played on in that world since: its own autosave.
    _worlds(game, ("Auto-Slot3-20270101-101500", now + 100))
    assert _newer(game) == "Auto-Slot3-20270101-101500"


def test_no_question_without_a_newer_one_or_for_an_autosave_itself(game):
    _window(game)
    game.run('click({ kind = "world", n = 4, name = "Slot4" }) click({ kind = "auto", name = "%s" })' % NAME)
    assert game.eval("question()") is None
    assert list(game.eval("hosted").values()) == ["Slot4|online", NAME + "|online"]


def test_a_restart_that_is_needed_comes_before_the_question(game):
    _window(game)
    game.run("BLOCKED = true click(%s)" % SLOT3)
    assert game.eval("question()") is None and game.eval("#hosted") == 0


def test_every_language_has_the_question():
    src = (SCRIPTS / "text.lua").read_text(encoding="utf-8")
    n = len(re.findall(r'join_in_world = "', src))
    for key in ("newer_question", "newer_auto", "newer_slot", "help_newer", "mp_newer_auto"):
        texts = re.findall(r'\b(?<!mp_)%s = "([^"]+)"' % key, src)
        assert len(texts) == n, key
        assert all(t.count("%s") == (1 if key in ("newer_auto", "newer_slot", "help_newer") else 0) for t in texts), key


def test_an_earlier_world_of_the_slot_played_on_is_not_offered(game):
    _lobby(game)
    late = "Auto-Slot3-20261229-113000"
    game.run('S = require("store") S.set("worldIds", { Slot3 = "wNEW", ["%s"] = "wOLD", ["%s"] = "wNEW" })' % (late, NAME))
    _worlds(game, ("Slot3", 1000), (late, 9000))
    assert _newer(game) is None
    _worlds(game, (NAME, 5000))                                   # its own, older than the other one's
    assert _newer(game) == NAME
