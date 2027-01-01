"""chat.lua: text chat between the two players. Enter opens a line, Enter sends it, Esc leaves
it. Lua and coopnet are the real ones; the key binds, the text box and the widgets are fakes, so
what the game itself does with the input mode shows only in the game."""
import os
import re
import time

import pytest

from test_bridge import _pair

lupa = pytest.importorskip("lupa")
SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mod", "CoopSync", "Scripts").replace("\\", "/")

SETUP = r'''
clock, sent, role, typed, modes, later, rebuilt, logs, made = 100, {}, "guest", "", {}, {}, 0, {}, {}
FText, FName = function(s) return s end, function(s) return s end
inViewport = true
function widget(path)
    local w = { path = path, kids = {}, vis = 0 }
    function w:IsValid() return true end
    function w:SetVisibility(v) self.vis = v end
    function w:AddToViewport(z) self.z = z end
    function w:IsInViewport() return inViewport end
    function w:RemoveFromParent() self.removed = true end
    function w:SetBrushColor(c) self.colour = c end
    function w:SetClipping(c) self.clip = c end
    function w:SetFontSize(v) self.font = v end
    function w:SetShadowOffset() end
    function w:SetShadowColorAndOpacity() end
    function w:SetText(s) self.text = s end
    function w:SetColorAndOpacity(c) self.ink = c.SpecifiedColor end
    function w:SetWidthOverride(v) self.width = v end
    function w:SetHeightOverride(v) self.height = v end
    function w:ClearHeightOverride() self.height = nil end
    function w:SetVerticalAlignment() end
    function w:SetContent(k) self.kids[1] = k end
    function w:SetPadding() end
    function w:SetAutoWrapText(v) self.wraps = v end
    function w:SetTextOverflowPolicy() end
    function w:GetDesiredSize() return { X = 0, Y = listHigh or 0 } end
    function w:SetRenderOpacity(o) self.solid = o end
    function w:AddChildToVerticalBox(k) self.kids[#self.kids + 1] = k end
    function w:AddChildToHorizontalBox(k) self.kids[#self.kids + 1] = k return { SetSize = function(_, v) k.fill = v end } end
    function w:AddChildToCanvas(k)
        return { SetPosition = function(_, p) k.pos = p end, SetSize = function(_, s) k.size = s end,
            SetAutoSize = function() end, SetAlignment = function() end }
    end
    made[#made + 1] = w
    return w
end
StaticConstructObject = function(cls) return widget(cls.path) end
StaticFindObject = function(path)
    local o = { path = path, IsValid = function() return true end }
    function o:GetViewportSize() return { X = 1920, Y = 1080 } end
    function o:GetViewportScale() return 1 end
    function o:GetCurrentLanguage() return { ToString = function() return "en" end } end
    function o:Create(_, cls)
        if not cls.path:find("TextBox", 1, true) then
            hudWidget = widget(cls.path)
            hudWidget.WidgetTree = {}
            return hudWidget
        end
        if noBox then return nil end
        box = widget(cls.path)
        box.EditableTextBox = { HasKeyboardFocus = function(s) return s.focus == true end,
            SetKeyboardFocus = function(s) s.focus = true end,
            GetText = function() return { ToString = function() return typed end } end }
        function box:SetEditTextNoDelegate(s) typed = s end
        return box
    end
    function o:SetInputMode_UIOnlyEx(_, w, _, flush) assert(w and flush == true) modes[#modes + 1] = "ui" end
    function o:SetInputMode_GameOnly() modes[#modes + 1] = "game" end
    return o
end
FindFirstOf = function() return { RequestRebuildControlMappings = function(_, o) assert(o.bIgnoreAllPressedKeysUntilRelease) rebuilt = rebuilt + 1 end } end
-- The game's list at the lower left, standing on the screen's edge.
stackHigh, stackThere = 278, true
local stack = { IsValid = function() return true end, GetFName = function() return { ToString = function() return "LeftStack" end } end,
    GetDesiredSize = function() return { X = 548, Y = stackHigh } end, Slot = { GetPosition = function() return { X = 16, Y = -16 } end } }
local queue = { IsValid = function() return true end, IsVisible = function() return true end, GetParent = function() return stack end }
FindAllOf = function(c) return c == "WBP_HudCraftQueue_C" and stackThere and { queue } or {} end
function boxEdge() return box.pos.Y + box.size.Y end
pawnId, escUp = 1, false
pc = { Pawn = { IsValid = function() return true end, GetAddress = function() return pawnId end }, IsValid = function() return true end }
keys = {}
Key = { RETURN = 13, ESCAPE = 27 }
ModifierKey = { SHIFT = "s", CONTROL = "c" }
RegisterKeyBind = function(key, mods, fn)
    if not fn then mods, fn = {}, mods end
    keys[#mods == 0 and key or key .. table.concat(mods)] = fn
end
ExecuteInGameThread = function(fn) fn() end
ExecuteInGameThreadWithDelay = function(_, fn) later[#later + 1] = fn end
package.loaded.pausemenu = { escUp = function() return escUp end }
log = require("log")
log.debugOn, log.sink = true, function(level, fmt, ...) logs[#logs + 1] = level .. " " .. string.format(fmt, ...) end
hostlost = require("hostlost")
hostlost.heard()
options = require("options")
options.init({ send = function() end }, log, "main")
chat = require("chat")
lobby = { role = function() return role end, playerName = "Me", peerName = "Eve" }
fakeNet = { send = function(...) sent[#sent + 1] = table.concat({ ... }, "|") end }
chat.init(fakeNet, lobby, function() return pc end, function() return clock end)
chat.here()
function pass(s) clock = clock + (s or 0.05) local l = later later = {} for _, f in ipairs(l) do f() end end
function enter() pass(1) keys[13]() end
-- The game has its keys back a moment after the press (ESC_LINE).
function esc() keys[27]() pass(0.2) end
function say(s) enter() typed = s enter() end
function from(s) return chat.handle({ "chat", "7", s }) end
function first(path) for _, w in ipairs(made) do if w.path == "/Script/UMG." .. path and not w.old then return w end end end
function shown()
    local out = {}
    if first("SizeBox") and first("SizeBox").vis ~= 1 and not hudWidget.removed then
        for _, w in ipairs(made) do
            if w.path == "/Script/UMG.HorizontalBox" and not w.old and w.vis == 3 then out[#out + 1] = w.kids[1].text .. w.kids[2].text end
        end
    end
    return table.concat(out, "; ")
end
function mode() return modes[#modes] end
'''


class Lua:
    def __init__(self):
        self.lua = lupa.LuaRuntime(unpack_returned_tuples=True)
        self.lua.execute(f'package.path = "{SCRIPTS}/?.lua;" .. package.path')
        self.run, self.eval = self.lua.execute, self.lua.eval
        self.run(SETUP)


@pytest.fixture
def chat(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return Lua()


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
    chat.run("n = #modes esc()")                          # with no line open it is the game's own
    assert chat.eval("#modes == n")
    chat.run("enter()")
    assert chat.eval("typed") == ""


def test_an_empty_line_closes(chat):
    chat.run('say("   ")')
    assert chat.eval("#sent") == 0 and chat.eval("mode()") == "game"


def test_the_press_that_opened_it_does_not_send(chat):
    chat.run("enter() keys[13]()")
    assert chat.eval("chat.isOpen()")


@pytest.mark.parametrize("why", ["pc.bShowMouseCursor = true", "escUp = true", "role = nil", "pc.Pawn = nil", "chat.worldLeft()",
                                 "hostlost.reset()", "hostlost.hostBye()"])
def test_it_opens_only_while_playing_together(chat, why):
    chat.run(why + " enter()")
    assert not chat.eval("chat.isOpen()") and chat.eval("#modes") == 0


@pytest.mark.parametrize("what,mode", [("pawnId = 9", "game"), ("role = nil", "game"), ("pc.Pawn = nil", "game"),
                                       ("inViewport = false", "game"), ("chat.worldLeft()", "game"), ("chat.reset()", "game"),
                                       ("hostlost.hostBye()", "game"), ("pc.bShowMouseCursor = true", "ui")])
def test_the_line_never_outlives_what_it_was_opened_in(chat, what, mode):
    """A menu that came over it (the pointer shows) has set its own input mode and keeps it."""
    chat.run("enter() " + what + " pass()")
    assert not chat.eval("chat.isOpen()") and chat.eval("mode()") == mode


def test_a_host_alone_writes_to_nobody(chat):
    """Nothing tells it that the message reached no one, and the line takes its keys."""
    chat.run('role, lobby.peerName = "host", nil hostlost.reset() say("anyone?")')
    assert chat.eval("#sent") == 0 and chat.eval("shown()") == "" and chat.eval("#modes") == 0
    chat.run('hostlost.heard() typed = "" say("hi")')     # a guest, its name not known yet
    assert chat.eval("sent[1]") == "chat|hi"


@pytest.mark.parametrize("silent,there", [(40, True), (50, False)])
def test_a_guest_is_written_to_while_it_loads_but_not_once_it_is_gone(chat, silent, there):
    """Loading, it says its name every 30 s and nothing else."""
    chat.run(f"local real = os.time os.time = function() return real() + {silent} end enter()")
    assert chat.eval("chat.isOpen()") == there


def test_a_text_box_that_cannot_be_made_leaves_the_input_alone(chat):
    chat.run("noBox = true enter()")
    assert not chat.eval("chat.isOpen()") and chat.eval("mode()") is None
    chat.run("noBox = false n = #modes enter()")          # not tried again in this world
    assert chat.eval("#modes == n")
    chat.run("chat.worldLeft() chat.here() enter()")
    assert chat.eval("chat.isOpen()")


@pytest.mark.parametrize("high,edge", [(278, 766), (400, 1080 - 16 - 400 - 10), (900, 432), (40, 766)])
def test_the_line_stands_over_the_games_list_however_long(chat, high, edge):
    chat.run(f"stackHigh = {high} enter()")
    assert chat.eval("boxEdge()") == edge


def test_it_moves_when_the_list_grows(chat):
    chat.run("stackHigh = 300 enter() a = boxEdge() stackHigh = 350 pass()")
    assert chat.eval("a - boxEdge()") == 50


def test_the_focus_is_taken_back(chat):
    chat.run("enter() box.EditableTextBox.focus = false pass()")
    assert chat.eval("box.EditableTextBox.focus")


def test_a_message_shows_for_its_time_and_nothing_runs_after(chat):
    chat.run('from("hi") pass()')
    assert chat.eval("shown()") == "Eve:  hi" and chat.eval("#later") == 1
    assert chat.eval("hudWidget.vis") == 3 and chat.eval("hudWidget.z") == 1000     # takes no clicks, over the windows
    chat.run("pass(11)")
    assert chat.eval("shown()") == "Eve:  hi" and 0 < chat.eval('first("HorizontalBox").solid') < 1
    chat.run("pass(2)")
    assert chat.eval("shown()") == "" and chat.eval("#later") == 0
    chat.run("enter()")                                   # read again with the line open
    assert chat.eval("shown()") == "Eve:  hi" and chat.eval('first("HorizontalBox").solid') == 1


def test_only_one_look_runs_at_a_time(chat):
    chat.run('from("a") from("b") from("c")')
    assert chat.eval("#later") == 1


def test_a_message_waits_for_a_loading_player(chat):
    chat.run('chat.worldLeft() from("hi") pass(60)')
    assert chat.eval("shown()") == ""
    chat.run("keep = pc.Pawn pc.Pawn = nil chat.here() pass(60)")
    assert chat.eval("shown()") == ""
    chat.run("pc.Pawn = keep pass()")
    assert chat.eval("shown()") == "Eve:  hi"


def test_nothing_shows_over_the_esc_menu_and_messages_wait_for_it(chat):
    chat.run('from("before") pass() escUp = true pass()')
    assert chat.eval("shown()") == ""
    chat.run('from("meanwhile") for _ = 1, 40 do pass(1) end')
    assert chat.eval("shown()") == "" and chat.eval("#later") == 1
    chat.run("escUp = false pass()")
    assert chat.eval("shown()") == "Eve:  meanwhile"


def test_the_last_eight_stay(chat):
    chat.run('for i = 1, 9 do from("a" .. i) end pass()')
    assert chat.eval("shown()") == "; ".join("Eve:  a%d" % i for i in range(2, 10))


def test_host_and_guest_have_their_colours_unless_the_names_are_plain(chat):
    inks = '(function() local o = {} for _, w in ipairs(made) do if w.path == "/Script/UMG.HorizontalBox" and w.vis == 3 and not w.old then o[#o + 1] = w.kids[1].ink.B end end return table.concat(o, " ") end)()'
    chat.run('from("a") say("b") pass()')
    assert chat.eval(inks) == "0.051 1"                   # Eve hosts: yellow; this guest: blue
    chat.run('for _, w in ipairs(made) do w.old = true end options.set("chatplain", 1) pass()')
    assert chat.eval(inks) == "1 1"


@pytest.mark.parametrize("given,kept", [
    ('"  a \\n b\\t"', "a b"), ('"%0Aa%0D%0Ab"', "a b"), ('"\\xff\\xfe"', None), ('"%ff"', None), ('""', None), ("nil", None),
    ('"a\\u{202E}b\\u{200B}"', "ab"), ('"\\u{3164}\\u{2800}\\u{61C}"', None),
    ('"\\u{3000}\\u{3000}"', None), ('"\\u{FE0F}"', None), ('"\\u{2003}\\u{202F}\\u{E0100}\\u{180B}"', None), ('"a\\u{3000}b \\u{2764}\\u{FE0F}"', "a b \u2764"),
    ('"h\\u{E9}j \\u{65E5}\\u{672C}"', "h\u00e9j \u65e5\u672c"), ('string.rep("x", 100000)', None),
])
def test_what_comes_is_one_clean_line(chat, given, kept):
    chat.run(f"from({given}) pass()")
    assert chat.eval("shown()") == ("Eve:  " + kept if kept else "")


def test_a_long_line_is_cut_by_characters(chat):
    chat.run('say(string.rep("\u00e9", 300))')
    assert chat.eval("utf8.len(sent[1])") == len("chat|") + 160


def test_a_flood_is_cut(chat):
    chat.run('for i = 1, 50 do from("f" .. i) end pass()')
    assert "f20" in chat.eval("shown()") and "f21" not in chat.eval("shown()")
    chat.run('pass(11) from("again") pass()')
    assert "again" in chat.eval("shown()")


def test_too_fast_keeps_the_own_line(chat):
    chat.run('chat.CFG.BURST_SECONDS = 100 for i = 1, 6 do say("a") end enter() typed = "b" enter()')
    assert chat.eval("#sent") == 6 and chat.eval("chat.isOpen()") and chat.eval("typed") == "b"


@pytest.mark.parametrize("mods", ["s", "c", "sc"])
def test_shift_or_ctrl_still_down_changes_nothing(chat, mods):
    """UE4SS calls a bind only with exactly its modifiers: "why?" ends with Shift down."""
    chat.run(f'enter() typed = "why?" pass(1) keys["13{mods}"]()')
    assert chat.eval("sent[1]") == "chat|why?"
    chat.run(f'enter() pass(1) keys["27{mods}"]() pass(0.2)')
    assert not chat.eval("chat.isOpen()") and chat.eval("mode()") == "game"


def test_the_input_is_given_back_once_there_is_a_player_again(chat):
    chat.run("enter() pc0 = pc pc = nil pass()")
    assert not chat.eval("chat.isOpen()") and chat.eval("mode()") == "ui"
    chat.run("pc = pc0 pass() pass()")
    assert chat.eval("mode()") == "game" and chat.eval("#later") == 0


def test_enter_first_after_a_world_change_asks_the_box_nothing(chat):
    chat.run("""enter() asked = 0 box.EditableTextBox.GetText = function() asked = asked + 1 return { ToString = function() return "x" end } end
        hudWidget.IsValid = function() return false end clock = clock + 1 keys[13]()""")
    assert chat.eval("asked") == 0 and chat.eval("#sent") == 0
    assert not chat.eval("chat.isOpen()") and chat.eval("mode()") == "game"


def test_before_leaving_the_world_the_line_closes_and_nothing_is_drawn(chat):
    chat.run('enter() chat.mouse({ "mouse", "0", "esc", "1" }) keys[27]() chat.beforeTravel() n = #made from("hi") pass() enter()')
    assert not chat.eval("chat.isOpen()") and chat.eval("mode()") == "game" and chat.eval("#made == n")
    chat.run("chat.worldLeft() pass(20) chat.here() pass()")     # read on arrival, its time starts there
    assert chat.eval("#made > n")
    chat.run("chat.beforeTravel() pass(31) enter()")             # a travel that never came ends by itself
    assert chat.eval("chat.isOpen()")


def test_a_held_esc_gives_the_input_back_once_it_is_up(chat):
    chat.run('enter() keys[27]() chat.mouse({ "mouse", "0", "esc", "1" }) for _ = 1, 20 do pass(0.1) end')
    assert not chat.eval("chat.isOpen()") and chat.eval("mode()") == "ui"
    chat.run('chat.mouse({ "mouse", "0", "esc", "0" }) pass(0.1)')
    assert chat.eval("mode()") == "game"


def test_a_lost_esc_line_does_not_keep_the_input(chat):
    chat.run('enter() chat.mouse({ "mouse", "0", "esc", "1" }) keys[27]() pass(6)')
    assert chat.eval("mode()") == "game"


def test_a_name_is_cleaned_and_cut(chat):
    chat.run('lobby.peerName = "\\u{202E}" .. string.rep("n", 40) from("hi") lobby.peerName = nil from("ho") pass()')
    assert chat.eval("shown()") == "n" * 32 + ":  hi; Player 1:  ho"


def test_what_is_written_and_by_whom_is_never_logged(chat):
    chat.run('say("hush-hush") from("hush-hush") pass() for i = 1, 30 do from("hush") end')
    logs = chat.eval('table.concat(logs, "\\n")')
    assert "too fast" in logs and not re.search("hush|Eve|Me\\b", logs)


def test_the_hint_goes_with_the_first_letter(chat):
    chat.run('function tip() for _, w in ipairs(made) do if w.text == require("text")("chat_hint") then return w.vis end end end enter() a = tip() typed = "h" pass()')
    assert chat.eval("a") == 3 and chat.eval("tip()") == 1


def test_messages_stand_in_a_panel_as_wide_as_the_box_and_wrap_in_it(chat):
    chat.run('from("hi") enter() frame, row = first("SizeBox"), first("HorizontalBox")')
    assert chat.eval("frame.width == box.size.X and frame.clip == 1") and chat.eval("frame.kids[1].colour.A") == 0.85
    assert chat.eval("row.kids[2].wraps and row.kids[2].fill.SizeRule == 1") and chat.eval("row.kids[1].WrapTextAt <= frame.width / 2")


def test_a_panel_too_high_shows_fewer_messages(chat):
    chat.run('for i = 1, 8 do from("a" .. i) end enter() listHigh = 2000 for _ = 1, 20 do pass() end')
    assert chat.eval("shown()") == "Eve:  a8"
    chat.run('listHigh = 100 from("b") pass()')
    assert chat.eval("shown()").count("Eve") == 8


def test_the_look_the_player_chose(chat):
    chat.run('options.set("chatsize", 150) options.set("chatback", 100) options.set("chattime", 20) from("hi") pass() old = hudWidget')
    assert chat.eval('first("HorizontalBox").kids[2].font') == 24 and chat.eval('first("SizeBox").kids[1].colour.A') == 1
    chat.run("pass(15)")
    assert chat.eval("shown()") == "Eve:  hi"
    chat.run('options.set("chatsize", 99) pass()')        # no such choice
    assert chat.eval("old == hudWidget")
    chat.run('options.set("chatsize", 80) pass()')
    assert chat.eval("old ~= hudWidget and old.removed")
    assert chat.eval('options.text("chatsize") .. "; " .. options.text("chatplain")') == "Chat: Text size - 80%; Chat: Plain names - Off"


def test_every_language_has_the_chats_words():
    src = open(SCRIPTS + "/text.lua", encoding="utf-8").read()
    texts = lupa.LuaRuntime().execute(src[:src.index("\nlocal IL")] + "\nreturn S")
    for lang in texts:
        for key in ["chat_hint"] + [f"{a}_chat{b}{c}" for a, c in (("opt", "_h"), ("help", "")) for b in ("size", "back", "time", "plain")]:
            assert texts[lang][key], (lang, key)


def test_main_tells_the_chat_of_every_world_and_of_leaving_it():
    """Without the first nothing is shown in a session, without the last a look reaches into a world torn down."""
    read = lambda name: open(f"{SCRIPTS}/{name}.lua", encoding="utf-8").read()
    main = read("main")
    assert 'require("chat").here()' in main.split("    if not worldSince then", 1)[1].split("\n    end\n", 1)[0]
    assert 'require("chat").worldLeft() return end' in main and "function M.escUp()" in read("pausemenu")
    for name in ("lobby", "hostlost"):
        lines = read(name).splitlines()
        travels = [i for i, l in enumerate(lines) if "GotoInitialState()" in l]
        assert travels and all('require("chat").beforeTravel()' in lines[i - 1] for i in travels), name


def test_main_hands_the_chat_its_lines_and_the_keys():
    """Without any one of these the chat is dead in the game or outlives its session, and every test above passes."""
    main = [l.split("--")[0].strip() for l in open(SCRIPTS + "/main.lua", encoding="utf-8")]
    handle = main[main.index("local function handle(msg)"):]
    handle = handle[:handle.index("local kind = msg[1]")]
    take = handle.index('if require("chat").handle(msg) then return end')
    assert handle.index("if not role then return end") < take
    assert take < next(i for i, l in enumerate(handle) if "early[#early + 1] = msg" in l)      # not kept until the world is loaded
    assert any(l.startswith('if msg[1] == "mouse" then') and 'pcall(require("chat").mouse, msg)' in l for l in handle)
    assert 'require("chat").init(net, lobby, localPC, realTime)' in main
    assert any(l.startswith("lobby.onLeave = function()") and 'require("chat").reset()' in l for l in main)


ESC = r'''
local function w(addr) return { IsValid = function() return true end, IsVisible = function() return shown == addr end, IsInViewport = function() return true end,
    GetParent = function() end, GetFullName = function() return "C /Game/" .. addr end } end
local menu, dialog = w("menu"), w("options")
FindObjects = function(_, class) return class == "BP_VoyageInGameMenu_C" and { menu } or class == "BP_Options_Dialog_C" and { dialog } or {} end
StaticFindObject = function(path) return path == "/Game/menu" and menu or nil end
t = 100 os.clock = function() t = t + 1 return t end
for _, name in ipairs({ "bugreport", "reportbox" }) do package.loaded[name] = {} end
pausemenu = require("pausemenu")
pausemenu.reported = true
'''


def test_the_esc_menu_and_its_options_count_as_up():
    lua = lupa.LuaRuntime()
    lua.execute(f'package.path = "{SCRIPTS}/?.lua;" .. package.path')
    lua.execute(ESC)
    for shown in ("menu", "options", "none", "menu"):
        lua.globals().shown = shown
        assert lua.eval("pausemenu.escUp()") == (shown != "none"), shown


@pytest.mark.parametrize("name", ["chat", "main", "lobby", "hostlost", "options", "pausemenu", "text"])
def test_the_changed_files_load(name):
    """main.lua is near Lua's limit of 200 locals in one chunk."""
    lua = lupa.LuaRuntime()
    lua.globals().src = open(f"{SCRIPTS}/{name}.lua", encoding="utf-8").read()
    assert lua.eval("(select(2, load(src)))") is None


def test_a_line_goes_through_both_coopnets_as_written(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    bridges = _pair(tmp_path)
    games = []
    for bridge, role, me, other in zip(bridges, ("host", "guest"), ("Anna", "Bo"), ("Bo", "Anna")):
        g = Lua()
        g.lua.globals().dir = str(bridge.io_dir if hasattr(bridge, "io_dir") else os.path.dirname(bridge.in_path)).replace("\\", "/")
        g.run(f'''role, lobby.playerName, lobby.peerName = "{role}", "{me}", "{other}"
            local open0 = io.open
            io.open = function(p, m) return open0((p:gsub("^ue4ss/Mods/CoopSync/io/main", dir)), m) end
            net = require("net") net.init("main") fakeNet.send = net.send
            function pump() for _, m in ipairs(net.receive()) do chat.handle(m) end pass() return shown() end''')
        games.append(g)
    text = "50%|7C %7C a|b h\u00e9j \u65e5\u672c"
    try:
        games[0].run(f'say("{text}")')
        end = time.monotonic() + 5
        while time.monotonic() < end and not games[1].eval("pump()"):
            for b in bridges:
                b.step()
        assert games[1].eval("shown()") == "Anna:  " + text
    finally:
        for b in bridges:
            b.link.sock.close()
