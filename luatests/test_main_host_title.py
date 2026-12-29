"""main.lua, handle and pumpNet: a host that has left its world takes no lines
about the world from the guests (upstream 0.2.93: moving a freed battery crashed
it); the session's own lines still arrive. The two functions are cut out of
main.lua as they are and run with stand-ins for the modules."""
from conftest import SCRIPTS, table


def _cut(src, start):
    s = src[src.index(start):]
    return s[:s.index("\nend\n") + 5].replace("local function", "function", 1)


def _main(game, role, level):
    src = (SCRIPTS / "main.lua").read_text(encoding="utf-8").replace("\r\n", "\n")
    game.run('''
        SEEN, MSGS, LEVELS = {}, {}, 0
        function stub(name, takes)
            return setmetatable({}, { __index = function(_, k)
                return function(m)
                    if k == "handle" and type(m) == "table" and takes == m[1] then SEEN[#SEEN + 1] = name return true end
                    if k == "keepEarly" then SEEN[#SEEN + 1] = "early" end
                    return false
                end
            end })
        end
        for _, n in ipairs({ "death", "pausemenu", "mpwindow", "hostlost", "hostupdate", "bugreport", "menu", "friends", "latency",
            "overview", "hostset", "drift", "peers", "doors", "ladders", "quests", "swarms", "drops", "paint", "gear", "shots",
            "zap", "drone", "power", "mods", "prog", "build", "boat", "weather", "npc", "boxes", "machines", "repair", "vehicles",
            "lamp", "phone", "terminals", "rocket", "npcfx", "peerinv", "peerpower", "anim", "ocean", "crumb", "faults" }) do
            _G[n] = stub(n)
        end
        local real = require
        require = function(n) return stub(n) end
        lobby, props, inbox = stub("lobby", "pname"), stub("props", "prop"), stub("inbox")
        inbox.take = function(m) return m end
        inbox.split = inbox.take
        net = { HOST = 1, me = 1, receive = function() local m = MSGS MSGS = {} return m end }
        sectionCost, NET_BUDGET, curLevel = {}, 6, nil
        function guestSettled(w) return w end
        function levelName() LEVELS = LEVELS + 1 if LEVEL == "error" then error("no level") end return LEVEL end
    ''')
    game.run(_cut(src, "local function handle(msg, inWorld)"))
    game.run(_cut(src, "local function pumpNet(fromFrame)"))
    game.run(f'role, LEVEL = {role}, "{level}"')


def _pump(game, frame="true"):
    game.run('MSGS = { { "prop", "1", from = 2 }, { "pname", "2", from = 2 }, { "prop", "3", from = 3 } } pumpNet(%s)' % frame)
    return table(game.eval("SEEN"))


def test_on_the_title_only_the_sessions_lines_reach_the_host(game):
    _main(game, '"host"', "Empty")
    assert _pump(game) == ["lobby"]


def test_the_same_from_the_tick(game):
    _main(game, '"host"', "Empty")
    game.run('curLevel = "Empty"')
    assert _pump(game, "false") == ["lobby"]


def test_in_the_world_the_host_takes_them_and_reads_the_level_once(game):
    _main(game, '"host"', "VoyageWorld2")
    assert _pump(game) == ["props", "lobby", "props"]
    assert game.eval("LEVELS") == 1


def test_a_level_that_cannot_be_read_loses_nothing_at_the_host(game):
    _main(game, '"host"', "error")
    assert _pump(game) == ["props", "lobby", "props"]


def test_a_guest_not_in_the_world_keeps_them_as_before(game):
    _main(game, '"guest"', "Empty")
    assert _pump(game) == ["early", "lobby", "early"]