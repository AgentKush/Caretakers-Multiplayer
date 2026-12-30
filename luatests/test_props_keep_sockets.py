"""props.lua (IX.keepSockets): the boat's own cable sockets are actors that hang
on modules built into it. A module another player's message removes takes them
along or leaves them on nothing, and the boat sailed away from its cables
(upstream 0.2.96). They go over to what the module hangs on first."""
from test_props_gone_race import SETUP

BOAT = '''
moved, order = {}, {}
hull = { IsValid = function() return true end, GetFName = function() return { ToString = function() return "Barge" end } end }
function child(cls)
    return { IsValid = function() return true end,
        GetFName = function() return { ToString = function() return cls .. "_1" end } end,
        GetClass = function() return { IsValid = function() return true end, GetFName = function() return { ToString = function() return cls end } end } end,
        K2_AttachToActor = function(self, parent, _, l, r, s, weld)
            moved[#moved + 1] = { cls, parent, l, r, s, weld } order[#order + 1] = "moved"
        end }
end
battery, pc = piece(-700, 1)
function battery:GetAttachParentActor() return parent end
function battery:GetAttachedActors(list, reset, deep)
    assert(deep == false)
    for _, c in ipairs({ "BP_AttachmentVirtualSocketActor_C", "BP_Lamp_C" }) do
        local a = child(c)
        list[#list + 1] = { get = function() return a end }
    end
end
function battery:K2_DestroyActor() order[#order + 1] = "destroyed" destroyed[#destroyed + 1] = -700 end
parent = hull
COMPS[1] = pc
'''


def test_the_boats_sockets_stay_with_the_boat(game):
    game.run(SETUP + BOAT)
    game.run('props.indexStep() tick() tick() goneFrom(-700, 3)')
    assert game.eval('#moved') == 1
    assert game.eval('moved[1][1]') == "BP_AttachmentVirtualSocketActor_C"
    assert game.eval('moved[1][2] == hull') is True
    assert [game.eval(f'moved[1][{i}]') for i in range(3, 7)] == [1, 1, 1, False]     # where they are
    assert game.eval('table.concat(order, " ")') == "moved destroyed"


def test_also_when_the_removal_had_to_wait_for_the_module(game):
    game.run('package.loaded.pending = { add = function() end, clear = function() end, each = function() end, '
             'hurry = function() end, register = function(k, fn) H = H or {} H[k] = fn end }')
    game.run(SETUP + BOAT)
    game.run('props.indexStep() tick() tick() done = H.gone("-700", "l")')
    assert game.eval('done') is True
    assert game.eval('table.concat(order, " ")') == "moved destroyed"


def test_on_nothing_they_are_left_and_the_module_still_goes(game):
    game.run(SETUP + BOAT)
    game.run('parent = nil props.indexStep() tick() tick() goneFrom(-700, 3)')
    assert game.eval('#moved') == 0 and game.eval('destroyed[1]') == -700
