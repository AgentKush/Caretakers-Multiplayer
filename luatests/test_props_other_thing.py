"""props.lua: a removal under a bare save id says what the thing is, and a game where
that number is another thing keeps its own (upstream 0.2.60). Both games hand out the
same new save ids."""
import pytest

from conftest import table
from test_loose_match import PROPS
from test_props_reload import COPY

IRON, ROPE = "/Game/Items/DA_Iron.DA_Iron", "/Game/Items/DA_Rope.DA_Rope"
HERE = PROPS + """
a, pc = iron(-9, 50)
props.findById("-9")
FindObjects = function(_, cls) return cls == "VoyagePersistentActorComponent" and { pc } or {} end
props.noteBegin() clock = clock + 2.1 props.tick() clock = clock + 2.1 props.tick()
"""


def _gone(game, *fields, frm=2):
    game.run('props.handle({ "gone", "1", "-9", %s from = %d })' % ("".join('"%s", ' % f for f in fields), frm))
    return game.eval("a.destroyed == true")


def test_the_same_thing_goes(game):
    game.run(HERE)
    assert _gone(game, "BP_DynamicMeshActor_C", IRON) is True


def test_an_older_line_without_a_kind_goes_too(game):
    game.run(HERE)
    assert _gone(game) is True


@pytest.mark.parametrize("fields", [("BP_Barrel_C", ""), ("BP_DynamicMeshActor_C", ROPE),
                                    ("BP_DynamicMeshActor_C", "50", "0", "0", ROPE)])
def test_another_class_or_item_stays(game, fields):
    game.run(HERE)
    assert _gone(game, *fields) is False
    assert any("mine stays" in x for x in table(game.eval("logs")))


def test_an_item_not_known_there_is_no_reason_to_keep_it(game):
    game.run(HERE)
    assert _gone(game, "BP_DynamicMeshActor_C", "") is True


def test_a_thing_linked_to_the_id_on_purpose_goes(game):
    game.run(HERE + 'props.alias("-9", "-9", pc)')
    assert _gone(game, "BP_Barrel_C", "") is True


def test_the_own_piece_at_the_place_goes_instead(game):
    game.run(HERE + "NEAR = iron(-12, 130)")
    game.run("a.CurrentVisualizeItem = { IsValid = function() return true end, GetFullName = function() return 'VoyageItem %s' end }" % ROPE)
    assert _gone(game, "BP_DynamicMeshActor_C", "120", "0", "0", IRON) is False
    assert game.eval("NEAR.destroyed") is True


def test_another_thing_is_not_kept_for_later_either(game):
    game.run(HERE + """
        kept = 0
        package.loaded.pending.add = function() kept = kept + 1 end
        props.isHost = true
        package.loaded.zone = { leaderOf = function(s) return s end }""")
    assert _gone(game, "BP_Barrel_C", "") is False
    assert game.eval("kept") == 0


LATER = COPY + """
os.clock = function() return clock end
destroyed = {}
package.loaded.persist = { destroy = function(o) destroyed[#destroyed + 1] = o return "persistent" end }
native = require("native")
function native.first() return {} end
function native.saveHas(_, id) return id == -501 or id == -600 end
function pass() for _ = 1, 3 do props.noteBegin() clock = clock + 2.1 step() require("pending").tick() end end
function here(id, class)
    local pc = addThing(id)
    function pc.owner:GetAddress() return 1 end
    function pc.owner:GetClass() return { GetFName = function() return { ToString = function() return class end } end } end
end
function gone(id, class) props.handle({ "gone", "1", id, class, class and "", from = 2 }) pass() end
"""


@pytest.mark.parametrize("class_,goes", [("BP_Barrel_C", 1), ("BP_Crate_C", 0)])
def test_one_that_loads_later_is_asked_what_it_is(game, class_, goes):
    game.run(LATER + 'gone("-600", "BP_Barrel_C")')
    assert game.eval('require("pending").count()') == 1
    game.run(f'here(-600, "{class_}") pass()')
    assert game.eval("#destroyed") == goes
    assert game.eval('require("pending").count()') == 0          # not asked again for ever


@pytest.mark.parametrize("class_,goes", [("BP_Barrel_C", 1), ("BP_Crate_C", 0)])
def test_one_taken_far_off_is_asked_what_it_is(game, class_, goes):
    game.run(LATER + """
        props.isHost, require("pending").isHost = true, true
        package.loaded.zone = { leaderOf = function(s) return s end }
        package.loaded.lobby = { world = function() return "W" end }
        gone("-700", "BP_Barrel_C")""")
    assert game.eval('require("pending").count()') == 1
    game.run(f'here(-700, "{class_}") pass()')
    assert game.eval("#destroyed") == goes


def test_a_copy_under_the_others_name_is_kept_without_a_kind(game):
    game.run(LATER + 'ends(a, 3) a.owner = nil gone("g2x7_-77")')
    game.run('here(-501, "BP_Anything_C") pass()')
    assert game.eval("#destroyed") == 1


def test_a_kept_one_that_is_another_thing_here_is_looked_for_by_place(game):
    game.run(HERE + """
        d = {}
        package.loaded.placegone.keep = function(p, from) d[#d + 1] = table.concat(p, "|", 1, 5) return true end
        a:K2_GetActorLocation()""")
    game.run('props.handle({ "gone", "1", "-9", "BP_Barrel_C", "50", "0", "0", "%s", from = 2 })' % IRON)
    assert game.eval("a.destroyed == true") is False
    assert table(game.eval("d")) == ["BP_Barrel_C|50|0|0|" + IRON]
