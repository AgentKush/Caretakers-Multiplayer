-- main.cpp, stay_loaded: "Reinstall" in UE4SS' mod list lets go of the DLL while the
-- Lua mod still holds its functions.
local function check(ok, what) if not ok then error("failed: " .. tostring(what), 2) end end

local time, watchEnd, ended = CoopNativeTime, CoopNativeWatchEnd, CoopNativeEnded
local pawn = FakeMake("pawn")
check(CoopNativeHooks() == true and FakeHooks() == 5, "five callbacks in")
local _, compClass = FakeCreate("comp", 1, false)
local mark = CoopNativeWatchNew(compClass)
local listeners = select(1, FakeListeners())
check(listeners == 1, "one listener")
local ring = CoopNativeOpen("reinstall")
check(ring ~= nil, "the ring")
check(watchEnd(pawn, 7) == true, "watched")

-- Started again, as Reinstall does: the functions taken before still work.
check(FakeReinstall(true) == true, "the DLL is still there")
check(time() > 0, "an old function is called")
check(FakeHooks() == 5 and CoopNativeHooks() == true and FakeHooks() == 5, "the callbacks in once")
check(select(1, FakeListeners()) == 1, "the listener in once")
check(CoopNativeOpen("reinstall") == ring, "the same ring")
-- A new start: what the one before watched is forgotten, new watches are told.
FakeEndPlay(pawn, 0, false)
check(ended() == nil, "the old watch is forgotten")
check(watchEnd(pawn, 8) == true, "watched again")
FakeEndPlay(pawn, 0, false)
check(ended() == 8, "told, by a function from before")
local c = FakeCreate("comp", 1, false)
check(select(2, CoopNativeNewSince(mark, 1)) == c, "a new object is noted")

-- Removed only (the C++ part gone from the list, Lua goes on).
check(watchEnd(pawn, 9) == true, "watched")
check(FakeReinstall(false) == true, "still there")
check(time() > 0, "called after the removal")
FakeEndPlay(pawn, 0, false)
check(ended() == 9, "the game's call into the DLL and the answer")
print("done")
