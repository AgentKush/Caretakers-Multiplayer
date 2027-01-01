"""chat.lua: text chat (user 2026-12-31). Enter opens a line, Enter sends it,
Esc leaves it; the others see it for 12 s. The key binds, the text box and the
widgets are fakes (test_marks.py's); what the game itself does with the
input mode shows only in the game."""
import pytest

from test_marks import SETUP as MARKS

SETUP = MARKS + r'''
clock, sent, role, typed, modes, later, rebuilt = 100, {}, "guest", "", {}, {}, 0
local widget0 = widget
function widget(path)
    local w = widget0(path)
    function w:AddChildToHorizontalBox(k) self.kids[#self.kids + 1] = k return { SetSize = function(_, v) k.fill = v end } end
    function w:SetWidthOverride(v) self.width = v end
    function w:SetHeightOverride(v) self.height = v end
    function w:ClearHeightOverride() self.height = nil end
    function w:SetVerticalAlignment(v) self.valign = v end
    function w:SetContent(k) self.kids[1] = k end
    function w:SetPadding(v) self.pad = v end
    function w:SetAutoWrapText(v) self.wraps = v end
    function w:SetTextOverflowPolicy(v) self.overflow = v end
    function w:GetDesiredSize() return { X = 0, Y = listHigh or 0 } end
    function w:SetRenderOpacity(o) self.solid = o end
    function w:AddChildToVerticalBox(k) self.kids[#self.kids + 1] = k end
    return w
end
local find = StaticFindObject
StaticFindObject = function(path)
    local o = find(path)
    function o:Create(_, cls)
        local w = widget(cls.path)
        w.WidgetTree = {}
        if cls.path:find("TextBox", 1, true) then
            if noBox then return nil end
            box = w
            w.EditableTextBox = { HasKeyboardFocus = function(s) return s.focus == true end,
                SetKeyboardFocus = function(s) s.focus = true end,
                GetText = function() return { ToString = function() return typed end } end }
            function w:SetHintText(s) self.hint = s end
            function w:SetEditTextNoDelegate(s) typed = s end
        else hudWidget = w end
        return w
    end
    function o:SetInputMode_UIOnlyEx(_, w, _, flush) assert(w and flush == true) modes[#modes + 1] = "ui" end
    function o:SetInputMode_GameOnly() modes[#modes + 1] = "game" end
    return o
end
FindFirstOf = function() return { RequestRebuildControlMappings = function(_, o) assert(o.bIgnoreAllPressedKeysUntilRelease) rebuilt = rebuilt + 1 end } end
-- The game's list at the lower left, standing on the screen's edge.
stackHigh, stackThere = 278, true
local stack = { IsValid = function() return true end, GetAddress = function() return 77 end, GetFName = function() return { ToString = function() return "LeftStack" end } end,
    GetDesiredSize = function() return { X = 548, Y = stackHigh } end, Slot = { GetPosition = function() return { X = 16, Y = -16 } end } }
local queue = { IsValid = function() return true end, IsVisible = function() return true end, GetParent = function() return stack end }
FindAllOf = function(c) return c == "WBP_HudCraftQueue_C" and stackThere and { queue } or {} end
function boxEdge() return box.pos.Y + box.size.Y end
pawnId = 1
function pawn:GetAddress() return pawnId end
keys, windowOpen = {}, false
Key = { RETURN = 13, ESCAPE = 27 }
ModifierKey = { SHIFT = "s", CONTROL = "c" }
RegisterKeyBind = function(key, mods, fn)
    if not fn then mods, fn = {}, mods end
    keys[#mods == 0 and key or key .. table.concat(mods)] = fn
end
ExecuteInGameThread = function(fn) fn() end
ExecuteInGameThreadWithDelay = function(_, fn) later[#later + 1] = fn end
package.loaded.mpwindow = { isOpen = function() return windowOpen end }
package.loaded.chat = nil
chat = require("chat")
fakeNet = { me = 2, send = function(...) sent[#sent + 1] = table.concat({ ... }, "|") end }
people = { [2] = { name = "Me", colour = 1 }, [3] = { name = "Eve", colour = 2 } }
chat.init(fakeNet, { role = function() return role end }, function(fmt, ...) logs[#logs + 1] = string.format(fmt, ...) end,
    function() return pc end, function() return clock end, function(slot) return people[slot] end)
chat.reset()
chat.here()
function pass(s) clock = clock + (s or 0.05) local l = later later = {} for _, f in ipairs(l) do f() end end
function enter() pass(1) keys[13]() end
-- The game has its keys back a moment after the press (ESC_LINE).
function esc() keys[27]() pass(0.2) end
function say(s) enter() typed = s enter() end
function from(slot, s) return chat.handle({ "chat", "1", s, from = slot }) end
function shown()
    local out = {}
    for _, w in ipairs(made) do
        if w.path == "/Script/UMG.HorizontalBox" and w.vis == 3 and not hudWidget.removed then out[#out + 1] = w.kids[1].text .. w.kids[2].text end
    end
    return table.concat(out, "; ")
end
function mode() return modes[#modes] end
'''


@pytest.fixture
def chat(game):
    game.run(SETUP)
    yield game
    game.run("chat.reset() package.loaded.chat, package.loaded.mpwindow = nil, nil")


def test_enter_opens_a_line_and_enter_sends_it(chat):
    chat.run("enter()")
    assert chat.eval("chat.isOpen()") and chat.eval("mode()") == "ui" and chat.eval("box.EditableTextBox.focus")
    chat.run('typed = "hello" enter() pass()')
    assert chat.eval("sent[1]") == "chat|hello" and chat.eval("#sent") == 1
    assert not chat.eval("chat.isOpen()") and chat.eval("mode()") == "game" and chat.eval("rebuilt") == 1
    assert chat.eval("shown()") == "Me:  hello" and chat.eval("box.vis") == 1


def test_esc_sends_nothing_and_gives_the_input_back(chat):
    chat.run('enter() typed = "secret" esc()')
    assert chat.eval("#sent") == 0 and chat.eval("mode()") == "game" and not chat.eval("chat.isOpen()")
    # Esc with no line open is the game's own.
    chat.run("n = #modes esc()")
    assert chat.eval("#modes == n")
    chat.run("enter()")
    assert chat.eval("typed") == ""


def test_an_empty_line_closes(chat):
    chat.run('say("   ")')
    assert chat.eval("#sent") == 0 and chat.eval("mode()") == "game"


def test_the_press_that_opened_it_does_not_send(chat):
    chat.run("enter() keys[13]()")
    assert chat.eval("chat.isOpen()")


@pytest.mark.parametrize("why", ["pc.bShowMouseCursor = true", "windowOpen = true", "role = nil", "pc.Pawn = nil"])
def test_it_opens_only_while_playing(chat, why):
    chat.run(why + " enter()")
    assert not chat.eval("chat.isOpen()") and chat.eval("#modes") == 0


@pytest.mark.parametrize("what,mode", [("pawnId = 9", "game"), ("role = nil", "game"), ("pc.Pawn = nil", "game"),
                                       ("inViewport = false", "game"), ("chat.worldLeft()", "game"), ("chat.reset()", "game"),
                                       # A screen of the game's that was on its way when Enter was pressed.
                                       ("pc.bShowMouseCursor = true", "ui"), ("windowOpen = true", "ui")])
def test_the_line_never_outlives_what_it_was_opened_in(chat, what, mode):
    """A menu that came over it has set its own input mode and keeps it."""
    chat.run("enter() " + what + " pass()")
    assert not chat.eval("chat.isOpen()") and chat.eval("mode()") == mode


def test_a_screen_that_came_right_after_enter_keeps_its_pointer(chat):
    """Any screen (the map, a terminal), not only those the mod knows."""
    chat.run('enter() pass(0.1) pc.bShowMouseCursor = true modes[#modes + 1] = "the map" pass(0.1) o = chat.isOpen() esc() pass(1)')
    assert chat.eval("o") is False and chat.eval("pc.bShowMouseCursor") is True and chat.eval("mode()") == "the map"


def test_a_text_box_that_cannot_be_made_leaves_the_input_alone(chat):
    chat.run("noBox = true enter()")
    assert not chat.eval("chat.isOpen()") and chat.eval("mode()") is None
    chat.run("noBox = false n = #modes enter()")          # not tried again in this world
    assert chat.eval("#modes == n")
    chat.run("chat.worldLeft() chat.here() enter()")
    assert chat.eval("chat.isOpen()")


@pytest.mark.parametrize("high,edge", [(278, 766), (400, 1080 - 16 - 400 - 10), (900, 432), (40, 766)])
def test_the_line_stands_over_the_games_list_however_long(chat, high, edge):
    """The box covered the CRAFTING heading (user 2026-12-31)."""
    chat.run(f"stackHigh = {high} enter()")
    assert chat.eval("boxEdge()") == edge


def test_it_moves_when_the_list_grows_and_stands_without_one(chat):
    chat.run("stackHigh = 300 enter() a = boxEdge() stackHigh = 350 pass()")
    assert chat.eval("a - boxEdge()") == 50
    chat.run("chat.reset() stackThere = false chat.here() enter()")
    assert chat.eval("boxEdge()") == 766


def test_the_focus_is_taken_back(chat):
    chat.run("enter() box.EditableTextBox.focus = false pass()")
    assert chat.eval("box.EditableTextBox.focus")


def test_a_message_shows_for_its_time_and_nothing_runs_after(chat):
    chat.run('from(3, "hi") pass()')
    assert chat.eval("shown()") == "Eve:  hi" and chat.eval("#later") == 1
    chat.run("pass(11)")
    assert chat.eval("shown()") == "Eve:  hi"
    chat.run("pass(2)")
    assert chat.eval("shown()") == "" and chat.eval("#later") == 0
    chat.run("enter()")                                   # read again with the line open
    assert chat.eval("shown()") == "Eve:  hi"


def test_a_message_fades_at_the_end_and_is_whole_again_with_the_line_open(chat):
    chat.run("""from(3, "hi") pass()
        function solid() for _, w in ipairs(made) do if w.path == "/Script/UMG.HorizontalBox" and w.vis == 3 then return w.solid end end end
        a = solid() pass(10) b = solid() pass(1.2) c = solid() enter() d = solid()""")
    assert chat.eval("a") == 1 and chat.eval("b") == 1 and 0 < chat.eval("c") < 1 and chat.eval("d") == 1


@pytest.mark.parametrize("window", ["pc.bShowMouseCursor = true"])
def test_in_a_window_a_message_is_read_but_takes_no_clicks(chat, window):
    chat.run(window + ' from(3, "hi") pass()')
    assert chat.eval("shown()") == "Eve:  hi"
    assert chat.eval("hudWidget.vis") == 3 and chat.eval("hudWidget.z") == 1000     # HitTestInvisible, over the windows
    chat.run("n = #modes enter()")
    assert not chat.eval("chat.isOpen()") and chat.eval("#modes == n")
    chat.run("pass(12)")
    assert chat.eval("shown()") == ""


def test_only_one_look_runs_at_a_time(chat):
    chat.run('from(3, "a") from(3, "b") from(3, "c")')
    assert chat.eval("#later") == 1


def test_a_message_waits_for_a_loading_player(chat):
    chat.run('keep = pc.Pawn pc.Pawn = nil from(3, "hi") pass(60)')
    assert chat.eval("shown()") == ""
    chat.run("pc.Pawn = keep pass()")
    assert chat.eval("shown()") == "Eve:  hi"


def test_the_last_eight_stay(chat):
    chat.run('for i = 1, 5 do from(3, "a" .. i) from(4, "b" .. i) end pass()')
    assert chat.eval("shown()").count(";") == 7 and "a1" not in chat.eval("shown()") and "b5" in chat.eval("shown()")


def test_bars_and_percent_signs_arrive_as_written(chat):
    chat.run('say("50%|7C %7C a|b")')
    assert chat.eval("sent[1]").count("|") == 1
    chat.run('from(3, sent[1]:match("|(.*)")) pass()')
    assert "Eve:  50%|7C %7C a|b" in chat.eval("shown()")


@pytest.mark.parametrize("given,kept", [
    ('"  a \\n b\\t"', "a b"), ('"%0Aa%0D%0Ab"', "a b"), ('"\\xff\\xfe"', None), ('"%ff"', None), ('""', None), ("nil", None),
    ('"a\\u{202E}b\\u{200B}"', "ab"), ('"\\u{3164}\\u{2800}\\u{61C}"', None), ('"h\\u{E9}j \\u{65E5}\\u{672C}"', "h\u00e9j \u65e5\u672c"), ('string.rep("x", 100000)', None),
])
def test_what_comes_is_one_clean_line(chat, given, kept):
    chat.run(f"from(3, {given}) pass()")
    assert chat.eval("shown()") == ("Eve:  " + kept if kept else "")


def test_a_long_line_is_cut_by_characters(chat):
    chat.run('say(string.rep("\u00e9", 300))')
    assert chat.eval("utf8.len(sent[1])") == len("chat|") + 160


def test_a_flood_is_cut_and_the_others_still_heard(chat):
    chat.run('for i = 1, 50 do from(3, "f" .. i) end from(4, "me too") pass()')
    assert "f20" in chat.eval("shown()") and "f21" not in chat.eval("shown()") and "me too" in chat.eval("shown()")
    chat.run('pass(11) from(3, "again") pass()')
    assert "again" in chat.eval("shown()")


def test_what_waited_out_a_hitch_arrives_whole(chat):
    """Sent within the limit over 20 s, handled in one tick."""
    chat.run('for i = 1, 12 do from(3, "m" .. i) end pass()')
    assert "m12" in chat.eval("shown()")


@pytest.mark.parametrize("mods", ["s", "c", "sc"])
def test_shift_or_ctrl_still_down_changes_nothing(chat, mods):
    """UE4SS calls a bind only with exactly its modifiers: "why?" ends with Shift down."""
    chat.run(f'enter() typed = "why?" pass(1) keys["13{mods}"]()')
    assert chat.eval("sent[1]") == "chat|why?"
    chat.run(f'enter() pass(1) keys["27{mods}"]() pass(0.2)')
    assert not chat.eval("chat.isOpen()") and chat.eval("mode()") == "game"


@pytest.mark.parametrize("how", ["enter() pc0 = pc pc = nil pass()", "enter() pc0 = pc pc = nil chat.worldLeft()"])
def test_the_input_is_given_back_once_there_is_a_player_again(chat, how):
    chat.run(how)
    assert not chat.eval("chat.isOpen()") and chat.eval("mode()") == "ui"
    chat.run("pc = pc0 pass() pass()")
    assert chat.eval("mode()") == "game" and chat.eval("#later") == 0


def test_a_failed_give_back_is_tried_again(chat):
    chat.run("""enter() real = StaticFindObject
        StaticFindObject = function(p) local o = real(p) o.SetInputMode_GameOnly = function() error("no") end return o end
        esc() pass()""")
    assert chat.eval("mode()") == "ui"
    chat.run("StaticFindObject = real pass()")
    assert chat.eval("mode()") == "game"


def test_enter_first_after_a_world_change_asks_the_box_nothing(chat):
    # The controller is held too since the line shows the pointer: it is still there.
    chat.run("""enter() asked = 0 box.EditableTextBox.GetText = function() asked = asked + 1 return { ToString = function() return "x" end } end
        local n = require("native") held0 = n.held n.held = function(k) return k and k.o == pc and pc or nil end pass0 = keys[13] clock = clock + 1 pass0() n.held = held0""")
    assert chat.eval("asked") == 0 and chat.eval("#sent") == 0
    assert not chat.eval("chat.isOpen()") and chat.eval("mode()") == "game"


def test_before_leaving_the_world_the_line_closes_and_nothing_is_drawn(chat):
    chat.run('enter() chat.beforeTravel() n = #made from(3, "hi") pass()')
    assert not chat.eval("chat.isOpen()") and chat.eval("mode()") == "game" and chat.eval("#made == n")
    chat.run("enter()")
    assert not chat.eval("chat.isOpen()")
    chat.run("chat.worldLeft() pass(20) chat.worldLeft() pass(20)")
    assert chat.eval("#made == n") and chat.eval("shown()") == ""
    chat.run("chat.here() pass()")                        # read on arrival, its time starts there
    assert chat.eval("shown()") == "Eve:  hi"


def test_a_travel_that_never_came_ends_by_itself(chat):
    chat.run("chat.beforeTravel() pass(31) enter()")
    assert chat.eval("chat.isOpen()")


def test_no_character_for_a_moment_hides_and_shows_again(chat):
    chat.run('from(3, "hi") pass() keep = pc.Pawn pc.Pawn = nil pass()')
    assert chat.eval("shown()") == ""
    chat.run("pc.Pawn = keep pass()")
    assert chat.eval("shown()") == "Eve:  hi"
    chat.run("pc.Pawn = nil pass(20)")
    assert chat.eval("shown()") == "" and chat.eval("#later") == 0


def test_no_line_before_the_host_gave_a_slot(chat):
    chat.run("fakeNet.me = nil enter()")
    assert not chat.eval("chat.isOpen()")


def test_a_name_is_cleaned_and_cut(chat):
    chat.run('people[3].name = "\\u{202E}" .. string.rep("n", 40) from(3, "hi") pass()')
    assert chat.eval("shown()") == "n" * 32 + ":  hi"
    chat.run('people[4] = { name = string.rep("n", 3000) } from(4, "ho") pass()')
    assert chat.eval("shown()").endswith("; Player 4:  ho")


def test_too_fast_keeps_the_own_line(chat):
    chat.run('chat.CFG.BURST_SECONDS = 100 for i = 1, 6 do say("a") end enter() typed = "b" enter()')
    assert chat.eval("#sent") == 6 and chat.eval("chat.isOpen()") and chat.eval("typed") == "b"


def test_a_line_without_a_sender_or_in_the_own_name_is_nothing(chat):
    assert chat.eval('chat.handle({ "chat", "0", "x" })') and chat.eval('from(2, "x")')
    chat.run("pass()")
    assert chat.eval("shown()") == ""
    assert chat.eval('chat.handle({ "pmark", "1", from = 3 })') is False


def test_the_text_is_never_logged(chat):
    chat.run('say("hush-hush") from(3, "hush-hush") pass() chat.describe()')
    assert "hush" not in chat.eval('table.concat(logs, " ") .. chat.describe()')


def test_the_pointer_shows_with_the_line_and_goes_with_it(chat):
    chat.run("enter() a = pc.bShowMouseCursor pass(0.1) b = pc.bShowMouseCursor pass(0.25)")
    assert not chat.eval("a") and not chat.eval("b") and chat.eval("pc.bShowMouseCursor") is True
    chat.run("esc()")
    assert chat.eval("pc.bShowMouseCursor") is False


def test_crew_messages_look_as_before_on_the_crew_tab(chat):
    chat.run('for i = 1, 9 do from(3, "a" .. i) end enter()')
    assert chat.eval("shown()") == "; ".join("Eve:  a%d" % i for i in range(2, 10))


def test_a_held_esc_gives_the_input_back_once_it_is_up(chat):
    chat.run('enter() pass(1) keys[27]() chat.mouse({ "mouse", "0", "esc", "1" }) for _ = 1, 20 do pass(0.1) end')
    assert not chat.eval("chat.isOpen()") and chat.eval("mode()") == "ui"
    chat.run('chat.mouse({ "mouse", "0", "esc", "0" }) pass(0.1)')
    assert chat.eval("mode()") == "game" and chat.eval("pc.bShowMouseCursor") is False


def test_a_lost_esc_line_does_not_keep_the_input(chat):
    chat.run('enter() chat.mouse({ "mouse", "0", "esc", "1" }) keys[27]() pass(1)')
    assert chat.eval("mode()") == "ui"
    chat.run("pass(5)")
    assert chat.eval("mode()") == "game"


def test_leaving_the_world_right_after_esc_gives_the_input_back(chat):
    chat.run('enter() chat.mouse({ "mouse", "0", "esc", "1" }) keys[27]() chat.beforeTravel()')
    assert chat.eval("mode()") == "game"


def test_the_hint_goes_with_the_first_letter(chat):
    # A text of the mod over the box: the box's own hint cannot be read in this game.
    chat.run('enter() pass() function tip() for _, w in ipairs(made) do if w.text == require("text")("chat_hint") then return w.vis end end end')
    assert chat.eval("tip()") == 3
    chat.run('typed = "h" pass()')
    assert chat.eval("tip()") == 1
    chat.run('typed = "" pass()')
    assert chat.eval("tip()") == 3
    chat.run("esc()")
    assert chat.eval("tip()") == 1


def frame(chat, what):
    return chat.eval('(function() for _, w in ipairs(made) do if w.path == "/Script/UMG.SizeBox" and not w.old then return %s end end end)()' % what)


def test_messages_stand_in_a_panel_as_wide_as_the_box_and_wrap_in_it(chat):
    """User 2026-12-31: text went past the chat box and stood on the bare picture."""
    chat.run('from(3, "hi") enter()')
    assert frame(chat, "w.width") == chat.eval("box.size.X") and frame(chat, "w.clip") == 1
    assert frame(chat, "w.kids[1].colour.A") == 0.85 and frame(chat, "w.vis") == 4
    row = "(function() for _, w in ipairs(made) do if w.path == '/Script/UMG.HorizontalBox' then return %s end end end)()"
    assert chat.eval(row % "w.kids[2].wraps and w.kids[2].WrappingPolicy == 1 and w.kids[2].fill.SizeRule == 1")
    assert chat.eval(row % "w.kids[1].WrapTextAt") <= frame(chat, "w.width") / 2


def test_the_panel_fades_with_its_last_message(chat):
    chat.run('from(3, "hi") pass()')
    assert frame(chat, "w.kids[1].colour.A") == 0.85
    chat.run("pass(11.2)")
    assert 0 < frame(chat, "w.kids[1].colour.A") < 0.85
    chat.run("pass(1)")
    assert chat.eval("hudWidget.removed") or frame(chat, "w.vis") == 1


def test_a_panel_too_high_for_the_screen_shows_fewer_messages(chat):
    chat.run('for i = 1, 8 do from(3, "a" .. i) end enter() listHigh = 2000 pass()')
    assert chat.eval("shown()").startswith("Eve:  a2")
    chat.run("for _ = 1, 20 do pass() end")
    assert chat.eval("shown()") == "Eve:  a8"
    chat.run('listHigh = 100 from(3, "b") pass()')
    assert chat.eval("shown()").count("Eve") == 8


def test_the_look_the_player_chose(chat):
    chat.run('v = require("chatview") changed = v.setMany({ chatsize = 150, chatback = 100, chattime = 20, chatplain = true, x = 1 }) from(3, "hi") pass()')
    assert chat.eval("table.concat(changed, ' ')") == "chatback chatplain chatsize chattime"
    row = "(function() for _, w in ipairs(made) do if w.path == '/Script/UMG.HorizontalBox' then return %s end end end)()"
    assert chat.eval(row % "w.kids[2].font") == 24 and chat.eval(row % "w.kids[1].ink.R") == 1 and chat.eval(row % "w.kids[1].ink.B") == 1
    assert frame(chat, "w.kids[1].colour.A") == 1
    chat.run("pass(15)")
    assert chat.eval("shown()") == "Eve:  hi"
    # Changed again: made anew, and nothing that is no choice is taken.
    chat.run('old = hudWidget changed = v.setMany({ chatsize = 99, chattime = "x" }) pass()')
    assert chat.eval("#changed == 0 and old == hudWidget")
    chat.run("v.setMany({ chatsize = 80 }) pass()")
    assert chat.eval("old ~= hudWidget and old.removed")


def test_nothing_shows_over_the_esc_menu_and_messages_wait_for_it(chat):
    """User 2026-12-31. Over the game's other windows they still show."""
    chat.run('escUp = false package.loaded.pausemenu = { screens = function() return {} end, escUp = function() return escUp end }')
    chat.run('from(3, "before") pass() a = shown() escUp = true pass() b = shown()')
    assert chat.eval("a") == "Eve:  before" and chat.eval("b") == "" and frame(chat, "w.vis") == 1
    chat.run('from(3, "meanwhile") for _ = 1, 40 do pass(1) end')
    assert chat.eval("shown()") == "" and chat.eval("#later") == 1
    chat.run("escUp = false pass()")
    assert chat.eval("shown()") == "Eve:  meanwhile" and frame(chat, "w.vis") == 4
    assert frame(chat, "w.kids[1].colour.A") == 0.85
    chat.run("for _ = 1, 14 do pass(1) end package.loaded.pausemenu = nil")
    assert chat.eval("#later") == 0


def test_what_the_chat_asks_of_other_modules_is_there():
    """It asks in a pcall: a function that is missing would go unnoticed."""
    import re
    from pathlib import Path
    scripts = Path(__file__).parents[1] / "mod" / "CoopSync" / "Scripts"
    asked = re.findall(r'ask\("(\w+)", function\(m\) return m\.(\w+)', (scripts / "chat.lua").read_text("utf-8"))
    assert ("death", "screenOpen") in asked and ("pausemenu", "escUp") in asked
    for module, name in asked:
        assert f"function M.{name}(" in (scripts / f"{module}.lua").read_text("utf-8"), (module, name)


def test_the_chat_is_told_of_every_world_and_of_leaving_it():
    """Without the first nothing is shown in a session, without the second a look reaches into a world torn down."""
    from conftest import SCRIPTS
    main = (SCRIPTS / "main.lua").read_text("utf-8")
    entered = main.split("    if not worldSince then", 1)[1].split("\n    end\n", 1)[0]
    assert 'require("chat").here()' in entered
    window = (SCRIPTS / "mpwindow.lua").read_text("utf-8")
    assert 'require("chat").beforeTravel()' in window.split("function M.beforeTravel()", 1)[1].split("\nend\n", 1)[0]
