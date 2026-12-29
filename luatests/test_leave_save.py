"""The host's world is saved before it is left for another one or through the game's own
Exit (upstream 0.2.92): what was played since the last save went without a word."""
import re

import pytest

from conftest import SCRIPTS, table
from test_lobby import _host_in_world, _lobby, _sent
from test_newer_autosave import _window

# The game's save as it behaves: pending until written, its age counted from then.
GAME = '''
    local sub = FindAllOf("VoyageGameStateSubsystem")[1]
    WRITTEN, CLOCK, OK = -1000, os.clock(), true
    os.clock = function() return CLOCK end
    sub.RequestSaveGame = function(_, slot) SAVES[#SAVES + 1] = slot PENDING = OK return OK end
    sub.GetTimeSinceLastSave = function() return CLOCK - WRITTEN end
    function pass(s) CLOCK = CLOCK + s later(s) pump() end
    function write() PENDING, WRITTEN = false, CLOCK pass(0.1) end
    L = require("lobby")
    DONE, FAILED, TITLE = 0, 0, 0
    require("UEHelpers").GetGameInstance().GotoInitialState = function() TITLE = TITLE + 1 end
    function go() DONE = DONE + 1 end
    function no() FAILED = FAILED + 1 end
'''


def _host(game, autosave=10, play=70):
    game.run('AUTOSAVE = %d package.loaded.hostset = { get = function(k) return k == "autosave" and AUTOSAVE or nil end }' % autosave)
    lobby, net = _host_in_world(game)
    game.run(GAME)
    game.run("pass(%d)" % play)
    if play > 60:                       # a new world's first save, into its own slot
        game.run("write()")
        game.run("pass(100)")
    return lobby


def _n(game, what):
    return game.eval(what)


def _prunes(game):
    return [l for l in _sent(game, "save") if "|prune|" in l]


def test_another_world_is_loaded_only_once_this_one_is_written(game):
    _host(game)
    n, pruned = _n(game, "#SAVES"), len(_prunes(game))
    game.run('HS = 0 local N = require("net") local f = N.send N.send = function(k, ...) if k == "hsaved" then HS = HS + 1 end return f(k, ...) end')
    game.run('L.saveThen(function() go() L.loadWorld("Slot5") end, no) pass(0.1)')
    assert _n(game, "#SAVES") == n + 1 and _n(game, "SAVES[#SAVES]").startswith("Coop/Auto-Huset-")
    assert _n(game, "HS") == 1                     # the guests keep a copy of the same moment
    game.run("pass(1) pass(1)")
    assert _n(game, "DONE") == 0 and _n(game, "TITLE") == 0 and _n(game, "L.leaveResult") == "saving"
    game.run("write()")
    assert (_n(game, "DONE"), _n(game, "TITLE"), _n(game, "FAILED")) == (1, 1, 0)
    # The world picked may be the oldest autosave: not cleared away before it is loaded.
    assert len(_prunes(game)) == pruned
    game.run("pass(5) pass(700)")
    assert _n(game, "DONE") == 1 and _n(game, "#SAVES") == n + 1


def test_a_second_click_meanwhile_does_nothing(game):
    _host(game)
    n = _n(game, "#SAVES")
    game.run("OTHER = 0 L.saveThen(go, no) pass(0.1) L.saveThen(function() OTHER = 1 end, no) pass(0.1)")
    # Nor does the exit question, opened while the way to another world is on.
    assert game.eval("L.leaveSave()") is True
    game.run("write()")
    assert _n(game, "DONE") == 1 and _n(game, "OTHER") == 0 and _n(game, "#SAVES") == n + 1


def test_a_save_never_written_asks_and_does_not_leave(game):
    _host(game)
    game.run("L.saveThen(go, no) pass(0.1)")
    game.run("pass(7)")                             # asked once more after 6 s
    assert _n(game, "FAILED") == 0
    game.run("pass(7)")
    assert (_n(game, "DONE"), _n(game, "FAILED"), _n(game, "L.leaveResult")) == (0, 1, "failed")
    game.run("PENDING = false L.saveThen(go, no) pass(0.1) write()")     # the next try is a new one
    assert _n(game, "DONE") == 1


def test_a_save_the_game_refuses_asks_too_and_a_new_world_keeps_its_first_save(game):
    _host(game)
    game.run('local i = 1 while true do local n = debug.getupvalue(L.leaveSave, i) '
             'if n == "firstSave" then debug.setupvalue(L.leaveSave, i, true) break end assert(n) i = i + 1 end')
    game.run("AUTOSAVE, OK = 0, false L.saveThen(go, no) pass(0.1)")
    assert (_n(game, "DONE"), _n(game, "FAILED")) == (0, 1)
    n = _n(game, "#SAVES")
    game.run("pass(1) pass(1)")
    assert _n(game, "#SAVES") == n                  # nor asked for again on every tick
    game.run("OK = true L.saveThen(go, no) pass(0.1)")
    assert _n(game, "SAVES[#SAVES]") == "Coop/Huset" and _n(game, "#SAVES") == n + 1
    game.run("write()")
    assert _n(game, "DONE") == 1
    # The one after it is an autosave like any other.
    game.run("AUTOSAVE = 10 pass(5) L.saveThen(go, no) pass(0.1)")
    assert _n(game, "SAVES[#SAVES]").startswith("Coop/Auto-Huset-")


def test_a_save_that_cannot_begin_is_given_up(game):
    _host(game)
    n = _n(game, "#SAVES")
    game.run("L.maySave = function() return false end L.saveThen(go, no) pass(0.1) pass(15)")
    assert _n(game, "#SAVES") == n and _n(game, "FAILED") == 0
    game.run("pass(6)")
    assert _n(game, "#SAVES") == n and (_n(game, "DONE"), _n(game, "FAILED")) == (0, 1)


def test_it_waits_for_the_save_the_game_still_writes_and_then_makes_its_own(game):
    _host(game)
    n = _n(game, "#SAVES")
    game.run("PENDING = true L.saveThen(go, no) pass(0.1) pass(1)")
    assert _n(game, "#SAVES") == n
    game.run("write() pass(0.1)")
    assert _n(game, "#SAVES") == n                  # one right after it could not be told from it
    game.run("pass(1)")
    assert _n(game, "#SAVES") == n + 1 and _n(game, "DONE") == 0
    game.run("write()")
    assert _n(game, "DONE") == 1


def test_the_players_own_save_under_way_is_the_one_waited_for(game):
    _host(game)
    n = _n(game, "#SAVES")
    game.run('L.saveNow("Slot2") L.saveThen(go, no) pass(0.1) pass(1)')
    assert _n(game, "#SAVES") == n + 1 and _n(game, "DONE") == 0
    game.run("write()")
    assert _n(game, "DONE") == 1 and _n(game, "SAVES[#SAVES]") == "Coop/Slot2" and _n(game, "#SAVES") == n + 1


def test_the_players_own_save_still_queued_is_made_before_leaving(game):
    _host(game)
    game.run('PENDING = true L.saveNow("Slot2") L.saveThen(go, no) pass(0.1)')
    assert _n(game, "DONE") == 0
    game.run("write() pass(0.1)")
    assert _n(game, "SAVES[#SAVES]") == "Coop/Slot2" and _n(game, "DONE") == 0
    game.run("CLOCK = CLOCK + 1 PENDING, WRITTEN = false, CLOCK pass(0.05)")
    assert _n(game, "DONE") == 1


def test_nothing_to_wait_for_with_autosaves_off_or_in_the_first_minute(game):
    _host(game)
    n = _n(game, "#SAVES")
    game.run("AUTOSAVE = 0 L.saveThen(go, no)")
    assert _n(game, "DONE") == 1 and _n(game, "#SAVES") == n


def test_no_save_in_the_first_minute(game):
    _host(game, play=20)
    n = _n(game, "#SAVES")
    game.run("L.saveThen(go, no) pass(0.1)")
    assert _n(game, "DONE") == 1 and _n(game, "#SAVES") == n


@pytest.mark.parametrize("move, name", [('L.loadWorld("Slot5")', "Slot5"), ('L.newWorldFromGame("Slot6")', "Slot6")])
@pytest.mark.parametrize("queued", [True, False])
def test_a_save_for_this_world_never_writes_the_next_one(game, move, name, queued):
    _host(game)
    game.run("""require("UEHelpers").GetGameplayStatics = function() return { CreateSaveGameObject = function()
        return { SetToDefaults = function() end, SetSlotName = function() end } end,
        LoadGameFromSlot = function() return { IsValid = function() return true end } end } end""")
    game.run('PENDING = %s L.saveNow("Slot2") L.saveThen(function() %s end, no) pass(0.1)' % ("true" if queued else "false", move))
    # Not written within the time: the player is asked, and goes on without.
    game.run("pass(21) pass(21)")
    assert _n(game, "FAILED") == 1 and _n(game, "TITLE") == 0
    n = _n(game, "#SAVES")
    game.run("%s pass(0.1)" % move)
    assert _n(game, "#SAVES") == n and _n(game, "TITLE") == 1
    # The game is free to save again before the world is gone, and in the next one.
    game.run("PENDING = false pass(1)")
    game.run('LEVEL = "Empty" pass(1) pass(1) LEVEL = "VoyageWorld2" pass(1) pass(12) pass(7) pass(7)')
    assert _n(game, "#SAVES") == n and game.eval("L.world()") == name


def test_a_save_begun_late_is_not_asked_for_again_in_the_next_world(game):
    _host(game)
    game.run('PENDING = true L.saveThen(go, no) pass(0.1) pass(15)')
    game.run("PENDING, WRITTEN = false, CLOCK - 100 pass(0.1) pass(4.95)")
    assert _n(game, "FAILED") == 1
    n = _n(game, "#SAVES")
    game.run("""require("UEHelpers").GetGameplayStatics = function() return {
        LoadGameFromSlot = function() return { IsValid = function() return true end } end } end""")
    game.run('L.loadWorld("Slot5") LEVEL = "Empty" pass(1) pass(1) LEVEL = "VoyageWorld2" pass(1) pass(12) pass(7)')
    assert _n(game, "#SAVES") == n and game.eval("L.world()") == "Slot5"


def test_the_players_save_is_waited_for_in_the_first_minute_too(game):
    _host(game, play=20)
    n = _n(game, "#SAVES")
    game.run('MAY = false L.maySave = function() return MAY end L.saveNow("Slot2") L.saveThen(go, no) pass(0.1)')
    assert _n(game, "DONE") == 0
    game.run("MAY = true pass(0.1) write()")
    assert _n(game, "DONE") == 1 and _n(game, "SAVES[#SAVES]") == "Coop/Slot2" and _n(game, "#SAVES") == n + 1


def test_a_guest_that_waits_is_not_saved_for_on_the_way_to_a_new_world(game):
    _host(game)
    n = _n(game, "#SAVES")
    game.run('L.saveThen(function() L.newWorldFromGame("Slot6") end, no) pass(0.1)')
    game.write_in("steam|0|peer|2|a\n2>hello|1|x||Anna|@WIRE@\n")
    game.run("pass(0.1) write() pass(0.1) pass(700)")
    assert _n(game, "TITLE") == 1 and _n(game, "#SAVES") == n + 1 and _sent(game, "savecut") == []


def test_a_guest_saves_nothing(game):
    _host(game)
    game.run('''local i = 1 while true do local n = debug.getupvalue(L.leaveSave, i)
        if n == "role" then debug.setupvalue(L.leaveSave, i, "guest") break end assert(n) i = i + 1 end''')
    assert game.eval("L.leaveSave()") is False


def test_a_guest_that_joins_meanwhile_waits_for_the_next_world(game):
    _host(game)
    n = _n(game, "#SAVES")
    game.run("L.saveThen(go, no) pass(0.1)")
    game.write_in("steam|0|peer|2|a\n2>hello|1|x||Anna|@WIRE@\n")
    game.run("pass(0.1) pass(1)")
    assert _n(game, "#SAVES") == n + 1 and _sent(game, "savecut") == []


def test_only_the_way_to_another_world_holds_the_window(game):
    _host(game)
    game.run("L.leaveSave()")
    assert game.eval("L.leaving()") is False
    game.run("L.saveThen(go, no)")
    assert game.eval("L.leaving()") is True
    game.run("pass(0.1) write()")
    assert game.eval("L.leaving()") is False
    win = (SCRIPTS / "mpwindow.lua").read_text(encoding="utf-8")
    assert 'not lobby.leaving() and selected(S, "saves") or nil' in win
    assert "if W.pinnedOn ~= a and not lobby.leaving() then" in win


def test_the_exit_question_saves_once_and_says_so(game):
    _host(game)
    n, pruned = _n(game, "#SAVES"), len(_prunes(game))
    assert game.eval("L.leaveSave()") is True and game.eval("L.leaveText()") == game.eval('require("text")("leave_saving")')
    game.run("pass(0.1) write()")
    assert game.eval("L.leaveText()") == game.eval('require("text")("leave_saved")')
    assert len(_prunes(game)) == pruned + 1         # nothing is being loaded: cleared up as ever
    # Closed and opened again: not another one so soon, but the words stay true.
    game.run("pass(10)")
    assert game.eval("L.leaveSave()") is False and game.eval("L.leaveText()") == game.eval('require("text")("leave_saved")')
    assert _n(game, "#SAVES") == n + 1
    game.run("pass(25)")
    assert game.eval("L.leaveSave()") is True
    game.run("pass(0.1) write()")
    assert _n(game, "#SAVES") == n + 2
    # A world left for another one is saved however young the last save is.
    game.run("pass(5) L.saveThen(go, no) pass(0.1)")
    assert _n(game, "#SAVES") == n + 3 and _n(game, "DONE") == 0


def test_a_save_in_a_slot_is_not_called_an_autosave(game):
    _host(game)
    game.run('L.saveNow("Slot2") pass(0.1) write() L.leaveSave()')
    assert game.eval("L.leaveText()") == game.eval('require("text")("saved", L.displayName("Slot2"))')


def test_leaving_the_world_ends_it(game):
    _host(game)
    game.run('L.saveThen(go, no) pass(0.1) LEVEL = "Empty" pass(1) LEVEL = "VoyageWorld2" pass(1) pass(70)')
    assert (_n(game, "DONE"), _n(game, "FAILED")) == (0, 0) and game.eval("L.leaveResult") is None


# The window: Load and New world go through it.

def _saves_page(game):
    _window(game)
    game.run('''
        THEN = {}
        lobby.saveThen = function(fn, failed) THEN = { fn, failed } LEAVING = true end
        lobby.leaving = function() return LEAVING == true end
        lobby.loadWorld = function(n) hosted[#hosted + 1] = "load " .. n end
        lobby.newWorldFromGame = function(n) hosted[#hosted + 1] = "new " .. n end
        WINS.defs[1] = { id = "saves", tab = function() return "Saves" end, default = function() return "" end,
            refresh = function() SAW = LEAVING == true end }
        hosted = {}
        for _, k in ipairs({ "load", "new" }) do
            local w = widget(k)
            WINS.btn[k], WINS.action[w:GetAddress()] = w, k
            table.insert(WINS.hover.static, w)
        end
        function pick(d) WINS.sel.saves = "x" WINS.rows = { x = { page = "saves", data = d } } end
    ''')


@pytest.mark.parametrize("button, data, does", [
    ("load", '{ kind = "slot", n = 4, name = "Slot4" }', "load Slot4"),
    ("new", '{ kind = "slot", n = 6 }', "new Slot6"),
])
def test_the_window_saves_first_and_asks_again_when_it_could_not(game, button, data, does):
    _saves_page(game)
    game.run("pick(%s) press(WINS.btn.%s)" % (data, button))
    assert game.eval("question()") and game.eval("#THEN") == 0
    game.run("press(WINS.btn.yes)")
    assert game.eval("#hosted") == 0 and game.eval("#THEN") == 2
    assert game.eval("WINS.det.DescriptionTB.text") == game.eval('T("leave_saving")')
    assert game.eval("SAW") is True                # the buttons greyed at once, not at the next look
    game.run("LEAVING = false THEN[2]()")
    assert game.eval("question()") == game.eval('T("leave_failed")') and game.eval("#hosted") == 0
    game.run("press(WINS.btn.yes)")
    assert table(game.eval("hosted")) == [does]
    game.run("hosted = {} THEN[1]()")
    assert table(game.eval("hosted")) == [does]
    # The window closed meanwhile: said in the world, and nothing is loaded.
    game.run("""hosted, SAID = {}, 0
        require("notice").saveFailed = function() SAID = SAID + 1 end
        mw.close("test") THEN[2]()""")
    assert game.eval("SAID") == 1 and game.eval("#hosted") == 0


# The game's own Exit question.

EXIT = '''
    FText = function(s) return s end
    CLOCK, ASKED, SAY, ROLE = 100, 0, "leave_saving", "host"
    os.clock = function() return CLOCK end
    local function text(s) return { ToString = function() return s end } end
    menu = { ExitGameDialogData = { Title = text("Till menyn") }, ExitDesktopDialogData = { Title = text("Till Windows") } }
    function dialog(a, title)
        local d = { up = true, body = "unsaved is lost" }
        function d:IsValid() return true end
        function d:IsVisible() return self.up end
        function d:GetAddress() return a end
        d.TitleTB = { GetText = function() return text(title) end }
        d.BodyRTB = { SetText = function(_, s) d.body = s end }
        d.CustomTB = { SetVisibility = function(_, v) d.playtime = v end }
        d.FooterTB = { SetVisibility = function(_, v) d.hint = v end }
        return d
    end
    OPEN = {}
    FindObjects = function(_, cls) return cls == "VoyageBaseDialogWidget" and OPEN or {} end
    pm = require("pausemenu")
    pm.init(function() end, function() end, { role = function() return ROLE end,
        leaveSave = function() ASKED = ASKED + 1 return true end, leaveText = function() return SAY end,
        leaveResult = "saving" })
    LB = select(2, debug.getupvalue(pm.watchExit, 1))
    function look() CLOCK = CLOCK + 0.3 pm.watchExit(menu) end
'''


@pytest.mark.parametrize("title", ["Till menyn", "Till Windows"])
def test_the_games_exit_question_saves_the_world_and_shows_it(game, title):
    _lobby(game)
    game.run(EXIT)
    game.run('D = dialog(1, "%s") OPEN = { dialog(9, "Radera?"), D } look() look()' % title)
    assert game.eval("ASKED") == 1 and game.eval("D.body") == "leave_saving"
    assert game.eval("OPEN[1].body") == "unsaved is lost"
    # The menu gone with the question, before it was seen gone: the next one counts as new.
    game.run('pm.tick() look()')
    assert game.eval("ASKED") == 2
    game.run('pm.reset() look()')
    assert game.eval("ASKED") == 3
    game.run('ASKED = 1')
    assert game.eval("D.playtime") is None and game.eval("D.hint") is None
    game.run('SAY, LB.leaveResult = "leave_saved", "saved" look()')
    assert game.eval("D.body") == "leave_saved"
    # The game's "Playtime since the last backup" and "Hint! ... save" no longer hold.
    assert game.eval("D.playtime") == 1 and game.eval("D.hint") == 1
    # No, and then Exit once more: the same widget may be used again.
    game.run('D.up = false look() D.up, D.body = true, "unsaved is lost" look()')
    assert game.eval("ASKED") == 2 and game.eval("D.body") == "leave_saved"


def test_other_questions_and_guests_are_left_alone(game):
    _lobby(game)
    game.run(EXIT)
    game.run('D = dialog(1, "Radera?") OPEN = { D } look()')
    assert game.eval("ASKED") == 0 and game.eval("D.body") == "unsaved is lost"
    game.run('ROLE = "guest" D = dialog(2, "Till menyn") OPEN = { D } look()')
    assert game.eval("ASKED") == 0
    game.run('ROLE, SAY = "host", nil look()')
    assert game.eval("ASKED") == 1 and game.eval("D.body") == "unsaved is lost"    # autosaves off: the game's words stand


def test_the_pause_menu_looks_for_it_and_every_language_has_the_words():
    pm = (SCRIPTS / "pausemenu.lua").read_text(encoding="utf-8")
    assert "pcall(watchExit, menu)" in pm[pm.index("function M.tick()"):]
    text = (SCRIPTS / "text.lua").read_text(encoding="utf-8")
    n = len(re.findall(r"^    \w\w = \{", text, re.M))
    for k in ("leave_saving", "leave_saved", "leave_failed"):
        assert text.count(k + " = ") == n


LISTS = '''
    P = require("pending") P.isHost = true CALLS = {}
    P.snapshot = function() SNAP = (SNAP or 0) + 1 return SNAP end
    P.savedAs = function(name, snap) CALLS[#CALLS + 1] = "saved " .. name:gsub("%d%d%d%d+", "N") .. " " .. snap end
    P.drop = function(name) CALLS[#CALLS + 1] = "drop " .. name end
    P.carry = function(name) CALLS[#CALLS + 1] = "carry " .. name .. " from " .. L.world() end
    P.newWorld = function(name, from) CALLS[#CALLS + 1] = "new " .. name .. " " .. tostring(from) end
'''


def test_what_waits_is_kept_with_every_save_once_it_is_written(game):
    _host(game)
    game.run(LISTS + "L.leaveSave(0) pass(0.1)")
    assert table(game.eval("CALLS")) == []
    game.run("write()")
    assert table(game.eval("CALLS")) == ["saved Auto-Huset-N-N 1"]


def test_a_save_asked_for_again_keeps_what_waits_by_then(game):
    _host(game)
    game.run(LISTS + "L.leaveSave(0) pass(0.1) pass(7) write()")
    assert table(game.eval("CALLS")) == ["saved Auto-Huset-N-N 2"]


def test_saved_into_a_slot_the_list_is_carried_before_the_world_has_its_name(game):
    _host(game)
    game.run(LISTS + 'L.saveNow("Slot4") write()')
    assert table(game.eval("CALLS")) == ["carry Slot4 from Huset", "saved Slot4 1"]


def test_another_world_in_a_slot_starts_without_the_old_list(game):
    _host(game)
    game.run(LISTS + 'L.renameWorld("Slot4", "Slot5") L.import(1, "Slot6")')
    assert table(game.eval("CALLS")) == ["new Slot5 Slot4", "new Slot6 nil"]


def test_a_new_world_starts_without_the_old_list(game):
    _lobby(game)
    game.run('L = require("lobby")' + LISTS + 'L.newWorld("Slot7", "lan")')
    assert table(game.eval("CALLS")) == ["new Slot7 nil"]


def test_the_list_of_an_autosave_goes_with_its_file(game):
    _host(game)
    game.run(LISTS + 'L.deleteWorld("Auto-Huset-20261229-201435") L.deleteWorld("Slot4")')
    game.write_in("save|0|pruned|Auto-Huset-20261229-201215\n")
    game.run("pump()")
    assert table(game.eval("CALLS")) == ["drop Auto-Huset-20261229-201435", "drop Slot4", "drop Auto-Huset-20261229-201215"]


def test_a_save_written_just_before_a_joiners_is_seen(game):
    _host(game)
    game.run(LISTS + 'L.saveNow("Slot4") PENDING = true pass(1)')
    game.write_in("steam|0|peer|2|a\n2>hello|1|x||Anna|@WIRE@\n")
    game.run('for _, m in ipairs(require("net").receive()) do L.handle(m) end PENDING, WRITTEN = false, CLOCK '
             'CLOCK = CLOCK + 0.1 L.afterNet(true) L.afterNet(true)')
    calls = table(game.eval("CALLS"))
    assert any(c.startswith("saved Slot4") for c in calls), calls
    assert [s for s in table(game.eval("SAVES")) if "Auto" in s]     # the joiner's was asked for
