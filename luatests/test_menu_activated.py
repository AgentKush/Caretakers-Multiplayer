"""menu.lua, onActivated: after a call the hook's second value can be what the call
returned, not the button (title screen 2026-12-29: "attempt to index a boolean value").
The click was then not heard at all; the button is the call's own object."""
import pytest

SETUP = """
package.preload.UEHelpers = function() return {} end
menu = require("menu")
logged = {}
menu.init({ isConnecting = function() return true end, nameOf = function() end }, function() end,
    function() return {} end, { setActive = function() end })
local plain = type
function type(v) return plain(v) == "table" and rawget(v, "ue") and "userdata" or plain(v) end
function button(a) return { ue = true, IsValid = function() return true end, GetAddress = function() return a end } end
function param(v) return { ue = true, get = function() return v end } end
function upval(fn, name)
    for i = 1, 60 do
        local n, v = debug.getupvalue(fn, i)
        if n == name then return v, i end
    end
end
upval(menu.onActivated, "ours")[7] = function() end
add = upval(menu.onActivated, "addClick")
do local _, i = upval(add, "menuSeenAt") debug.setupvalue(add, i, os.clock()) end
function clicks() return table.concat(upval(add, "clicked"), " ") end
errors, real = 0, pcall
function pcall(f, ...) local r = table.pack(real(f, ...)) if not r[1] then errors = errors + 1 end return table.unpack(r, 1, r.n) end
"""


@pytest.mark.parametrize("args,heard", [
    ("param(button(7))", "7"),                          # the button's own call
    ("param(button(1)), param(button(7))", "7"),        # the menu's, with the button
    ("param(button(7)), param(true)", "7"),             # with what the call returned
    ("param(button(7)), param(false)", "7"),
    ("param(button(7)), true", "7"),
    ("param(button(1)), param(button(2))", ""),         # the game's own buttons
])
def test_the_button_is_heard_whatever_comes_with_it(game, args, heard):
    game.run(SETUP)
    game.run(f"menu.onActivated({args})")
    assert game.eval("clicks()") == heard
    assert game.eval("errors") == 0
