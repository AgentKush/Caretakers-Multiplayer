"""repair.lua: a module repaired by another player while it is not loaded here.
The message was dropped, and the host's save, which everybody loads, kept it
broken. It waits now (pending.lua) until the module is here."""
import pytest

from test_props_index import SETUP

REPAIR = '''
os.clock = function() return clock end
STORE = "%s"
package.loaded.store = { dir = function() return STORE end }
package.loaded.lobby = { world = function() return "w1" end }
leaders = { [2] = 2, [3] = 1 }
package.loaded.zone = { leaderOf = function(slot) return leaders[slot] end }
package.loaded.prog = { mirrored = function(fn) return fn() end }
pending = require("pending")
said = {}
require("log").sink = function(_, fmt, ...) said[#said + 1] = string.format(fmt, ...) end
repair = require("repair")
repair.init({ send = function() end }, function() end, function() return { Pawn = pawn } end, function() return clock end, props, {})
function host(yes) props.isHost, pending.isHost = yes, yes end
inSave = {}
props.recorded = function(id) return inSave[tostring(id)] == true end
function rep(id, target, from) repair.handle({ "rep", "1", id, tostring(target), from = from }) end
-- The module's place loads.
function loads(id, dur)
    local pc, owner = addThing(id)
    m = { dur = dur, repairs = 0 }
    function m:IsValid() return true end
    function m:GetFullName() return "VoyageModuleComponent " .. id end
    function m:GetDurability() return self.dur end
    function m:Repair(n) self.repairs = self.repairs + 1 self.dur = self.dur + n end
    function m:IsBroken() return self.dur <= 0 end
    function owner:GetAddress() return 5000 end
    function owner:GetFName() return { ToString = function() return "Solar" end } end
    function owner:GetComponentByClass() return m end
    function owner:GetGameTimeSinceCreation() return age or 100 end
    function owner:K2_DestroyActor() self.gone = true end
    return m
end
-- The index finds it (props.lua, by its own pace), and pending.lua's passes go on.
function wait(s) for i = 1, s * 4 do clock = clock + 0.25 props.noteBegin() for _ = 1, 3 do props.indexStep() end pending.tick() end end
wait(3)
'''


@pytest.fixture
def world(game, tmp_path):
    game.run(SETUP)
    game.run(REPAIR % (tmp_path.as_posix() + "/"))
    game.run('host(true)')
    return game


def _miss(game, call):
    # An id not found is asked again after an index pass: twice, as the message's own wait does.
    game.run(f'{call} wait(3) {call}')


def test_the_host_repairs_it_when_its_place_loads(world):
    world.run('inSave["-70"] = true')
    _miss(world, 'rep("-70", 100, 3)')
    assert world.eval('pending.count()') == 1
    world.run('wait(30)')
    assert world.eval('pending.count()') == 1
    world.run('loads(-70, 0) wait(15)')
    assert world.eval('m.dur') == 100 and world.eval('m.repairs') == 1
    assert world.eval('pending.count()') == 0


def test_of_several_repairs_the_highest_is_kept(world):
    world.run('inSave["-70"] = true')
    _miss(world, 'rep("-70", 40, 2)')
    world.run('rep("-70", 90, 4) rep("-70", 60, 3) loads(-70, 0) wait(15)')
    assert world.eval('m.dur') == 90


def test_a_far_guests_module_the_save_does_not_know_yet_is_kept_by_the_host(world):
    _miss(world, 'rep("-71", 100, 2)')
    assert world.eval('pending.count()') == 1
    world.run('loads(-71, 0) wait(15)')
    assert world.eval('m.dur') == 100


def test_one_nobody_knows_of_is_not_kept(world):
    _miss(world, 'rep("-72", 100, 3)')
    assert world.eval('pending.count()') == 0


def test_a_guest_keeps_it_too_for_as_long_as_the_world_runs(world, tmp_path):
    world.run('host(false) inSave["-70"] = true')
    _miss(world, 'rep("-70", 100, 4)')
    world.run('wait(10)')
    assert not list(tmp_path.glob("pending_*"))                    # never in a file
    world.run('loads(-70, 0) wait(15)')
    assert world.eval('m.dur') == 100


def test_removed_by_a_player_it_is_no_longer_waited_for(world):
    world.run('inSave["-70"] = true')
    _miss(world, 'rep("-70", 100, 3)')
    world.run('kinds = {} props.handle({ "gone", "1", "-70", from = 3 }) pending.each(function(k) kinds[k] = true end)')
    assert world.eval('kinds.rep') is None


def test_a_repair_that_comes_after_the_removal_is_not_kept(world):
    # Two players at one module: 3 takes it away, the word of 4's repair comes later.
    world.run('inSave["-70"] = true')
    world.run('props.handle({ "gone", "1", "-70", from = 3 }) wait(3) rep("-70", 100, 4) wait(3) rep("-70", 100, 4)')
    world.run('kinds = {} pending.each(function(k) kinds[k] = true end)')
    assert world.eval('kinds.rep') is None


def test_a_module_just_loaded_is_repaired_a_moment_later(world):
    # The save's own state may still be set over it.
    world.run('inSave["-70"] = true')
    _miss(world, 'rep("-70", 100, 3)')
    world.run('age = 1 loads(-70, 0) wait(15)')
    assert world.eval('m.repairs') == 0
    world.run('age = 20 wait(15)')
    assert world.eval('m.dur') == 100
