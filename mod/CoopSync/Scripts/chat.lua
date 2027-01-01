-- Text chat between the two players. Enter opens a line at the lower left, Enter
-- again sends it, Esc leaves it unsent. What is written stands above that place
-- for a while and fades; with the line open the last LINES messages are shown
-- again. How it looks is each player's own choice (options.lua, chat*).
--
-- Typing: the game's own text box types into itself; the mod reads no keys but
-- Enter and Esc, which UE4SS tells of once per press. While the line is open the
-- game gets no input at all (SetInputMode_UIOnlyEx, held keys let go), so W is a
-- letter and not a step. Every way out goes through close(), which gives the
-- input back: sent, left, another character (death), a menu over it, the session
-- over, an error.
--
-- With the mouse pointer on the screen (a menu, the map, a terminal) Enter
-- belongs to that and opens nothing. Nor does it with nobody there to read it.
--
-- Nothing here runs while no line is open and no message is on the screen: a
-- look every LOOK_MS starts with either and ends with both.
--
-- What is written is never logged: a bug report brings the log along.
--
-- chat|<seq>|text: "%" and "|" in the text as %25 and %7C. A game with an older
-- version of the mod knows no such line and leaves it.
local alive = require("alive")
local hostlost = require("hostlost")
local native = require("native")
local options = require("options")
local T = require("text")
local log = require("log")
local M = {}

M.CFG = {
    LINES = 8,
    FADE = 1.5,                     -- s: the end of a message's time, over which it fades
    MAX = 160,                      -- characters in one message
    BURST = 6, BURST_SECONDS = 10,  -- what a player may send in that time
    -- Taken from the other player in that time. More than may be sent: messages that
    -- waited out a hitch or a world load arrive together, and none may be lost.
    BURST_IN = 20,
    NAME = 32,                      -- characters of a name
    TRAVEL_SECONDS = 30,            -- longest wait for the world change that was announced
    LOOK_MS = 50,
    GRACE = 0.15,                   -- s: the press that opened the line does not send it
    ESC_LINE = 0.15, ESC_MOST = 5,  -- s: the keys go back this long after Esc, or once it is up
    LEFT = 24, GAP = 10,            -- slate units: from the left, over the crafting list
    -- The text box's lower edge, as shares of the screen's height: the lowest
    -- place (also without the list), and the highest however long the list is.
    LOW = 0.71, HIGH = 0.40,
    PAD = 12,                       -- between the panel's edge and its text
    -- For a font of 13; ready() makes them fit the player's.
    BOX_HEIGHT = 46,
    LIST_HEIGHT = 211,              -- the messages over the text box while the line is open
}
local CFG = M.CFG
local WBL = "/Script/UMG.Default__WidgetBlueprintLibrary"
local WLL = "/Script/UMG.Default__WidgetLayoutLibrary"
local BOX = "/Game/UI/Focusable/BP_FocusableTextBox.BP_FocusableTextBox_C"
local VISIBLE, COLLAPSED, HIT_TEST_INVISIBLE, SELF_HIT = 0, 1, 3, 4
-- Over the game's windows too (inventory, map, terminal): a message is read
-- there as well, and takes no clicks from what is under it. Only the Esc menu
-- and what it opens stay free of it (look()).
local VIEWPORT_Z = 1000
local WHITE = { R = 1, G = 1, B = 1, A = 1 }
-- The names, the same in both games: the host yellow, the guest blue.
local INK = { host = { R = 1, G = 0.672, B = 0.051, A = 1 }, guest = { R = 0.102, G = 0.515, B = 1, A = 1 } }
-- The box's own hint is dark grey on black in this game and takes no other
-- colour: the hint is a text of the mod over the empty box.
local HINT_INK = { R = 0.6, G = 0.6, B = 0.6, A = 1 }
local CLIP, ANY_LETTER, ELLIPSIS = 1, 1, 1      -- EWidgetClipping, ETextWrappingPolicy, ETextOverflowPolicy
local BOTTOM = 3                                -- EVerticalAlignment
-- Option chatsize -> the font, and how wide the panel is for it.
local LOOKS = {
    [80] = { font = 13, width = 560 }, [100] = { font = 16, width = 620 },
    [125] = { font = 20, width = 720 }, [150] = { font = 24, width = 820 },
}
-- The panel's colour, a = how solid (0-1).
local function panel(a) return { R = 0.01, G = 0.01, B = 0.01, A = a } end

local net, lobby, localPC, now
local lines = {}            -- { name, ink, text, at (nil: not on the screen yet) }, oldest first
local heard = {}            -- true (this game) or false (the other) -> times of the last messages
local hud                   -- { k (the held user widget), tree, canvas, rows, list, box, inner, ... }
local open                  -- { pawn (its address), at } while the line is open
local view                  -- how this player wants it (wanted), read anew in ready()
local made = 0
local failed = false        -- drawing failed in this world: not tried again
local looking = false
local escAt, escDown        -- when Esc closed the line; is the key down (coopnet's mouse line)
local owed = false          -- the game's input is off and has to be given back
local away = true           -- not in the world: nothing is drawn, messages wait
local travelling            -- now() of beforeTravel, until the world is left
local bound = false

local function wanted()
    local l = LOOKS[options.get("chatsize")]
    return { font = l.font, width = l.width, back = options.get("chatback") / 100, seconds = options.get("chattime"),
        plain = options.get("chatplain") == 1 }
end

----------------------------------------------------------------------------
-- The text

-- Characters nobody sees and that turn a line around or break it: zero width
-- (200B-200F), line ends (2028, 2029), direction (061C, 202A-202E, 2066-2069),
-- fillers drawn as nothing (115F, 1160, 3164, FFA0), variation selectors (180B-180F,
-- FE00-FE0F, E0100-E01EF), tags (E0000-E007F).
local UNSEEN = { { 0xAD, 0xAD }, { 0x34F, 0x34F }, { 0x61C, 0x61C }, { 0x115F, 0x1160 }, { 0x17B4, 0x17B5 },
    { 0x180B, 0x180F }, { 0x200B, 0x200F }, { 0x2028, 0x202E }, { 0x2060, 0x206F }, { 0x3164, 0x3164 }, { 0xFE00, 0xFE0F },
    { 0xFEFF, 0xFEFF }, { 0xFFA0, 0xFFA0 }, { 0xFFF9, 0xFFFB }, { 0xE0000, 0xE01EF } }
-- Blanks of other widths, and the empty braille pattern: a space like any other.
local BLANK = { [0xA0] = true, [0x1680] = true, [0x202F] = true, [0x205F] = true, [0x2800] = true, [0x3000] = true }
for c = 0x2000, 0x200A do BLANK[c] = true end

-- The text as it is sent and shown: one line, trimmed, at most max (MAX)
-- characters. nil when nothing is left or it is no text (broken UTF-8).
function M.clean(s, max)
    max = max or CFG.MAX
    if type(s) ~= "string" or #s > CFG.MAX * 16 or not utf8.len(s) then return nil end
    local out, n, blank = {}, 0, true
    for _, c in utf8.codes(s) do
        if c < 32 or (c >= 127 and c < 160) or BLANK[c] then c = 32 end
        local skip = c == 32 and blank
        for _, r in ipairs(UNSEEN) do if c >= r[1] and c <= r[2] then skip = true end end
        if not skip then
            if n >= max then break end
            n = n + 1
            out[n] = utf8.char(c)
            blank = c == 32
        end
    end
    if out[n] == " " then out[n] = nil end
    if #out == 0 then return nil end
    return table.concat(out)
end

function M.pack(s) return (s:gsub("[%%|]", { ["%"] = "%25", ["|"] = "%7C" })) end
function M.unpack(s) return (s:gsub("%%(%x%x)", function(h) return string.char(tonumber(h, 16)) end)) end

-- May this player (true: this game's) say one more now? Noted when it may.
local function mayTalk(who, most)
    local t, h = now(), heard[who] or {}
    for i = #h, 1, -1 do
        if t - h[i] >= CFG.BURST_SECONDS or t < h[i] then table.remove(h, i) end
    end
    heard[who] = h
    if #h >= most then return false end
    h[#h + 1] = t
    return true
end

local function add(mine, text)
    local host = (lobby.role() == "host") == mine
    local name = M.clean(mine and lobby.playerName or not mine and lobby.peerName or nil, CFG.NAME) or T("player_n", host and 1 or 2)
    lines[#lines + 1] = { name = name, ink = host and INK.host or INK.guest, text = text }
    while #lines > CFG.LINES do table.remove(lines, 1) end
end

----------------------------------------------------------------------------
-- On the screen

local function new(path)
    made = made + 1
    return StaticConstructObject(StaticFindObject(path), hud.tree, FName("CoopChat" .. made))
end

local function inkOf(c) return { SpecifiedColor = c, ColorUseRule = 0 } end

-- Everything written stays inside the panel: a text wraps in what its row has
-- left, a word too long for a line between any two letters.
local function label(parent)
    local w = new("/Script/UMG.TextBlock")
    w.WrappingPolicy = ANY_LETTER
    local s = parent:AddChildToHorizontalBox(w)
    w:SetFontSize(view.font)
    w:SetShadowOffset({ X = 1, Y = 1 })
    w:SetShadowColorAndOpacity({ R = 0, G = 0, B = 0, A = 0.8 })
    return w, s
end

local function boxClass()
    local c = StaticFindObject(BOX)
    if not (c and c:IsValid()) and LoadAsset then
        pcall(LoadAsset, BOX:match("^(.-)%."))
        c = StaticFindObject(BOX)
    end
    if not (c and c:IsValid()) then error("no text box") end
    return c
end

local function makeHud(pc)
    local wbl = StaticFindObject(WBL)
    local uw = wbl:Create(pc, StaticFindObject("/Script/UMG.UserWidget"), pc)
    if not alive.of(uw) then error("no widget") end
    hud = { k = native.hold(uw), tree = uw.WidgetTree, rows = {} }
    hud.canvas = new("/Script/UMG.CanvasPanel")
    hud.tree.RootWidget = hud.canvas
    -- The panel: as wide as the text box, as high as the messages in it.
    hud.frame = new("/Script/UMG.SizeBox")
    hud.frame:SetWidthOverride(view.width)
    hud.frame:SetClipping(CLIP)
    hud.panel = new("/Script/UMG.Border")
    hud.panel:SetPadding({ Left = CFG.PAD, Top = 8, Right = CFG.PAD, Bottom = 8 })
    hud.panel:SetVerticalAlignment(BOTTOM)      -- the newest message next to the text box
    hud.frame:SetContent(hud.panel)
    hud.list = new("/Script/UMG.VerticalBox")
    hud.panel:SetContent(hud.list)
    hud.frame:SetVisibility(COLLAPSED)
    local s = hud.canvas:AddChildToCanvas(hud.frame)
    s:SetAutoSize(true)
    s:SetAlignment({ X = 0, Y = 1 })
    hud.listSlot = s
    for i = 1, CFG.LINES do
        local row = new("/Script/UMG.HorizontalBox")
        hud.list:AddChildToVerticalBox(row)
        local name = label(row)
        name.WrapTextAt = math.floor(view.width / 2)
        local text, slot = label(row)
        text:SetAutoWrapText(true)
        slot:SetSize({ Value = 1, SizeRule = 1 })       -- all that is left of the row
        text:SetColorAndOpacity(inkOf(WHITE))
        row:SetVisibility(COLLAPSED)
        hud.rows[i] = { w = row, name = name, text = text }
    end
    uw:SetVisibility(HIT_TEST_INVISIBLE)
    uw:AddToViewport(VIEWPORT_Z)
end

-- Made only for the first line this player writes.
local function makeBox(pc)
    local box = StaticFindObject(WBL):Create(pc, boxClass(), pc)
    if not alive.of(box) then error("no text box") end
    -- Before it is on the screen: it takes its font only then.
    pcall(function() box.EditableTextBox.WidgetStyle.TextStyle.Font.Size = view.font end)
    local s = hud.canvas:AddChildToCanvas(box)
    s:SetSize({ X = view.width, Y = hud.boxHigh })
    pcall(function() box.MaxTextLength = CFG.MAX end)
    -- Over the box, and cut short with "..." where it is too narrow.
    hud.tip = new("/Script/UMG.TextBlock")
    hud.tip:SetFontSize(view.font)
    hud.tip:SetColorAndOpacity(inkOf(HINT_INK))
    hud.tip:SetTextOverflowPolicy(ELLIPSIS)
    hud.tip:SetText(FText(T("chat_hint")))
    hud.tip:SetVisibility(COLLAPSED)
    hud.tipSlot = hud.canvas:AddChildToCanvas(hud.tip)
    hud.tipSlot:SetSize({ X = view.width - 34, Y = hud.boxHigh })
    hud.box, hud.boxSlot, hud.inner = box, s, box.EditableTextBox
end

-- The widget as it is now, made anew when the game cleared the screen or the
-- player chose another look.
local function ready(pc)
    local want = not open and wanted() or view
    for key, v in pairs(want) do
        if not view or view[key] ~= v then
            view = want
            M.drop()
            break
        end
    end
    local uw = hud and native.held(hud.k)
    if uw and not uw:IsInViewport() then
        native.unhold(hud.k)
        native.unhold(hud.stack)
        uw = nil
    end
    if not uw then
        hud = nil
        makeHud(pc)
        hud.boxHigh = math.floor(CFG.BOX_HEIGHT * view.font / 13 + 0.5)
        hud.listHigh = math.floor(CFG.LIST_HEIGHT * view.font / 13 + 0.5)
        uw = native.held(hud.k)
    end
    return uw
end

-- The game's own list at the lower left (tasks and what is being crafted:
-- WBP_HudCraftQueue's LeftStack) stands on the screen's lower edge and grows
-- upwards (read 2026-12-31). Looked for once for each hud.
local function findStack()
    hud.stackLooked = true
    for _, w in ipairs(FindAllOf("WBP_HudCraftQueue_C") or {}) do
        if w:IsValid() and w:IsVisible() then
            for _ = 1, 6 do
                w = w:GetParent()
                if not (w and w:IsValid()) then break end
                if w:GetFName():ToString() == "LeftStack" then
                    hud.stack = native.hold(w)
                    return
                end
            end
        end
    end
end

-- Where the text box ends on a screen of this height.
local function lowerEdge(height)
    if not hud.stackLooked then pcall(findStack) end
    local low, w = height * CFG.LOW, hud.stack and native.held(hud.stack)
    if w then
        local ok, top = pcall(function() return height + w.Slot:GetPosition().Y - w:GetDesiredSize().Y end)
        if ok and top == top then low = math.min(low, top - CFG.GAP) end
    end
    return math.floor(math.max(low, height * CFG.HIGH))
end

-- The text box with the line open, and its hint until something is typed.
local function showBox()
    if not hud.box then return end
    local on = open ~= nil
    if hud.boxOn ~= on then
        hud.boxOn = on
        hud.box:SetVisibility(on and VISIBLE or COLLAPSED)
    end
    local tip = on and hud.inner:GetText():ToString() == ""
    if hud.tipOn ~= tip then
        hud.tipOn = tip
        hud.tip:SetVisibility(tip and HIT_TEST_INVISIBLE or COLLAPSED)
    end
end

local function place(pc)
    local wll = StaticFindObject(WLL)
    local px, scale = wll:GetViewportSize(pc), wll:GetViewportScale(pc)
    if not (px and px.Y and px.Y > 0 and scale and scale > 0) then error("no viewport size") end
    local y, on = lowerEdge(px.Y / scale) - hud.boxHigh, open ~= nil
    if hud.y == y and hud.placedOpen == on and hud.placedBox == hud.box then return end
    hud.y, hud.placedOpen, hud.placedBox = y, on, hud.box
    hud.listSlot:SetPosition({ X = CFG.LEFT, Y = on and y - 4 or y })
    -- Open, the panel has one size with any number of messages. Closed, only as
    -- much as the messages need.
    if on then
        hud.high = math.max(2 * view.font + 16, math.min(hud.listHigh, y - 12))
        hud.frame:SetHeightOverride(hud.high)
    else
        hud.high = y - 8
        hud.frame:ClearHeightOverride()
    end
    if not hud.box then return end
    hud.boxSlot:SetPosition({ X = CFG.LEFT, Y = y })
    hud.tipSlot:SetPosition({ X = CFG.LEFT + 23, Y = y + math.floor(hud.boxHigh * 0.26) })
end

-- The messages on the screen at t, oldest first. Shown for the first time now,
-- a message's time starts.
local function chosen(t)
    local out = {}
    for _, l in ipairs(lines) do
        l.at = l.at or t
        if open or (t >= l.at and t - l.at < view.seconds) then out[#out + 1] = l end
    end
    return out
end

-- How solid it is: whole with the line open, fading over its last FADE seconds.
local function opacity(l, t)
    if open then return 1 end
    return math.max(0, math.min(1, (view.seconds - (t - l.at)) / CFG.FADE))
end

-- How many rows there is room for in the panel: long messages in a large font
-- take several lines each. One less at a time while the panel, measured as it
-- was last drawn, is too high; all again for other messages.
local function fit(all)
    local newest = all[#all]
    if hud.newest ~= newest or hud.of ~= #all or hud.fitFor ~= hud.high then
        hud.newest, hud.of, hud.fitFor, hud.most = newest, #all, hud.high, CFG.LINES
        return
    end
    local high = hud.list:GetDesiredSize()
    if high and high.Y and high.Y + 16 > hud.high and hud.most > 1 then
        hud.most = math.min(hud.most, #all) - 1
        if hud.most < 1 then hud.most = 1 end
    end
end

-- Returns how many messages are on the screen.
local function draw(pc, t)
    local uw = ready(pc)
    showBox()
    place(pc)
    local n, solid, all = 0, 0, chosen(t)
    fit(all)
    for i = math.max(1, #all - hud.most + 1), #all do
        local l = all[i]
        n = n + 1
        local r = hud.rows[n]
        if r.line ~= l then
            r.line = l
            r.name:SetText(FText(l.name .. ":  "))
            r.name:SetColorAndOpacity(inkOf(view.plain and WHITE or l.ink))
            r.text:SetText(FText(l.text))
        end
        local o = opacity(l, t)
        solid = math.max(solid, o)
        if r.solid ~= o then
            r.solid = o
            r.w:SetRenderOpacity(o)
        end
        if not r.on then
            r.on = true
            r.w:SetVisibility(HIT_TEST_INVISIBLE)
        end
    end
    for i = n + 1, CFG.LINES do
        local r = hud.rows[i]
        if r.on then
            r.on = false
            r.w:SetVisibility(COLLAPSED)
        end
    end
    -- The panel goes with the last of its messages.
    solid = open and view.back or math.floor(solid * view.back * 100 + 0.5) / 100
    if hud.solid ~= solid then
        hud.solid = solid
        hud.panel:SetBrushColor(panel(solid))
        hud.frame:SetVisibility((open or n > 0) and HIT_TEST_INVISIBLE or COLLAPSED)
    end
    local vis = open and SELF_HIT or HIT_TEST_INVISIBLE
    if hud.vis ~= vis then
        hud.vis = vis
        uw:SetVisibility(vis)
    end
    return n
end

----------------------------------------------------------------------------
-- The line to type

-- The game's input again. A menu that came over the line (the pointer shows)
-- has set its own and keeps it. Without a controller just now it stays owed:
-- the look tries again until it is done.
local function giveBack()
    if not owed then return end
    -- Esc still down: its repeats would open the game's pause menu. coopnet's
    -- line about the key can come a moment after the press.
    if escAt then
        local held = now() - escAt
        if held >= 0 and (held < CFG.ESC_LINE or escDown and held < CFG.ESC_MOST) then return end
        escAt = nil
    end
    local pc = localPC()
    if not alive.of(pc) then return end
    if pc.bShowMouseCursor ~= true then StaticFindObject(WBL):SetInputMode_GameOnly(pc, false) end
    owed = false
    -- Keys the game still takes for held count only once released.
    pcall(function()
        FindFirstOf("EnhancedInputLocalPlayerSubsystem"):RequestRebuildControlMappings(
            { bIgnoreAllPressedKeysUntilRelease = true, bForceImmediately = true, bNotifyUserSettings = false }, 0)
    end)
end

local lookLoop
local function startLooking()
    if looking then return end
    looking = true
    lookLoop()
end

local function close(why)
    if not open then return end
    open = nil
    local ok, err = pcall(giveBack)
    if not ok then log.error("chat: the input could not be given back yet: %s", tostring(err)) end
    log.debug("chat: line closed (%s)", why)
end

local function fail(err)
    failed = true
    log.error("chat: could not be drawn: %s", tostring(err))
    close("error")
    M.drop()
end

-- Why the open line cannot stay, nil when it can.
local function mustClose(pc)
    if not lobby.role() then return "session over" end
    if not hostlost.someoneThere() then return "nobody there" end
    if hud and not native.held(hud.k) then return "the screen was cleared" end
    local pawn = pc.Pawn
    if not alive.of(pawn) or pawn:GetAddress() ~= open.pawn then return "another character" end
    if pc.bShowMouseCursor == true then return "a menu" end
end

-- A message still to be shown: none could be yet, or its time is not over.
local function waiting()
    if not (lobby and lobby.role()) then return false end
    local t, seconds = now(), options.get("chattime")
    for _, l in ipairs(lines) do if not l.at or (t >= l.at and t - l.at < seconds) then return true end end
    return false
end

-- Off the screen until the next draw.
local function hide()
    if not (hud and native.held(hud.k)) then return end
    hud.frame:SetVisibility(COLLAPSED)
    showBox()
    hud.solid = nil
end

local function onTheWay() return travelling ~= nil and now() - travelling < CFG.TRAVEL_SECONDS end

-- Every LOOK_MS while something is on the screen. Returns whether to go on.
local function look()
    if owed and not open then giveBack() end
    if failed or away or onTheWay() then return owed end
    local pc = localPC()
    if not alive.of(pc) then
        close("no player")
        return owed or waiting()
    end
    if open then
        local why = mustClose(pc)
        if why then close(why) end
    end
    -- No character yet (still loading): the messages wait for one. Not over the
    -- Esc menu either: what comes meanwhile has its time once that is closed.
    if not alive.of(pc.Pawn) or not open and require("pausemenu").escUp() then
        hide()
        return owed or waiting()
    end
    local n = draw(pc, now())
    -- The game cleared the screen and the line went with it.
    if open and not hud.inner then close("box gone") end
    -- A click beside the box takes the keyboard from it.
    if open and not hud.inner:HasKeyboardFocus() then hud.inner:SetKeyboardFocus() end
    return owed or open ~= nil or n > 0
end

function lookLoop()
    local ok, more = pcall(look)
    if not ok then
        if not failed then fail(more) end
        more = owed
    end
    looking = more
    if more then ExecuteInGameThreadWithDelay(CFG.LOOK_MS, lookLoop) end
end

local function openLine()
    if failed or away or onTheWay() or not lobby.role() or not hostlost.someoneThere() then return false end
    local pc = localPC()
    if not alive.of(pc) then return false end
    local pawn = pc.Pawn
    -- The Esc menu is asked itself too, should it show no pointer.
    if not alive.of(pawn) or pc.bShowMouseCursor == true or require("pausemenu").escUp() then return false end
    local ok, err = pcall(function()
        ready(pc)
        if not (hud.box and hud.box:IsValid()) then makeBox(pc) end
        hud.box:SetEditTextNoDelegate(FText(""))
        escAt = nil
        open = { pawn = pawn:GetAddress(), at = now() }
        draw(pc, now())
        owed = true
        StaticFindObject(WBL):SetInputMode_UIOnlyEx(pc, hud.inner, 0, true)
        hud.inner:SetKeyboardFocus()
    end)
    if not ok then
        -- Also when it stopped halfway: the input goes back in close().
        open = open or { at = now() }
        fail(err)
        if owed then startLooking() end
        return false
    end
    log.debug("chat: line open")
    startLooking()
    return true
end

local function sendLine()
    -- The press can come first after a world change, before the look: the text
    -- box is asked nothing then (native.lua: a freed object ends the game).
    local pc = localPC()
    local why = not alive.of(pc) and "no player" or mustClose(pc) or (not hud or not hud.inner) and "box gone" or nil
    if why then
        close(why)
        startLooking()
        return false
    end
    local ok, typed = pcall(function() return hud.inner:GetText():ToString() end)
    local text = ok and M.clean(typed) or nil
    if text then
        -- Too fast: the line stays with its text.
        if not mayTalk(true, CFG.BURST) then return false end
        net.send("chat", M.pack(text))
        add(true, text)
    end
    close(text and "sent" or "empty")
    startLooking()
    return text ~= nil
end

-- Enter (game thread).
function M.enter()
    if not (lobby and lobby.role) then return false end
    if not open then return openLine() end
    if now() - open.at < CFG.GRACE and now() >= open.at then return false end
    return sendLine()
end
function M.escape()
    if not open then return end
    escAt = now()
    close("left")
    startLooking()
end
function M.isOpen() return open ~= nil end

-- coopnet's mouse line (main.lua), which tells of the Esc key too:
-- mouse|0|esc|1 and |0, down and up (giveBack).
function M.mouse(msg)
    if msg[3] == "esc" then escDown = msg[4] == "1" end
end

function M.handle(msg)
    if msg[1] ~= "chat" then return false end
    if not mayTalk(false, CFG.BURST_IN) then
        log.debug("chat: the other player writes too fast, one left out")
        return true
    end
    local text = type(msg[3]) == "string" and M.clean(M.unpack(msg[3])) or nil
    if not text then return true end
    add(false, text)
    startLooking()
    return true
end

function M.drop()
    local h = hud
    hud = nil
    local uw = h and native.held(h.k)
    if uw then pcall(function() uw:RemoveFromParent() end) end
    if h then
        native.unhold(h.k)
        native.unhold(h.stack)
    end
end
-- The mod is about to leave the world (lobby.lua, hostlost.lua): the line closes
-- while there is a player to give the input back to, and no look reaches into
-- a world being torn down.
function M.beforeTravel()
    close("leaving the world")
    if owed and escAt then
        escAt = nil
        pcall(giveBack)
    end
    M.drop()
    travelling = now and now() or nil
end
-- In the world (main.lua's tick, once for each): what came on the way is shown.
function M.here()
    away, travelling = false, nil
    if owed or waiting() then startLooking() end
end
-- Another world: what was said stays to be read with the line open. Called
-- every tick on the title screen.
function M.worldLeft()
    close("world left")
    away, travelling = true, nil
    if owed then startLooking() end
    if hud then
        native.unhold(hud.k)
        native.unhold(hud.stack)
    end
    hud, failed = nil, false
end
function M.reset()
    close("session over")
    lines, heard = {}, {}
    M.drop()
end

function M.init(netModule, lobbyModule, localPCFn, nowFn)
    net, lobby, localPC, now = netModule, lobbyModule, localPCFn, nowFn
    if bound then return end
    if not (RegisterKeyBind and Key and Key.RETURN and Key.ESCAPE) then
        log.error("chat: this UE4SS has no key binds, messages can only be read")
        return
    end
    bound = true
    -- UE4SS calls a bind only with exactly its modifiers held: a "?" typed just
    -- before Enter, or running, has Shift down. Alt+Enter is left to Windows.
    local with = { false }
    if ModifierKey then
        with = { false, { ModifierKey.SHIFT }, { ModifierKey.CONTROL }, { ModifierKey.SHIFT, ModifierKey.CONTROL } }
    end
    for name, fn in pairs({ RETURN = "enter", ESCAPE = "escape" }) do
        local function pressed()
            ExecuteInGameThread(function()
                local ok, err = pcall(M[fn])
                if not ok then log.error("chat: %s", tostring(err)) end
            end)
        end
        for _, m in ipairs(with) do
            local okK, errK
            if m then okK, errK = pcall(RegisterKeyBind, Key[name], m, pressed)
            else okK, errK = pcall(RegisterKeyBind, Key[name], pressed) end
            if not okK then log.error("chat: could not bind %s: %s", name, tostring(errK)) end
        end
    end
end

return M
