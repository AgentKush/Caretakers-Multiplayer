# Instructions for an AI that tests with the rig

You test a multiplayer mod for the game The Last Caretaker. Two real copies of the game run on this PC: the **host** and the **guest**. You are both players. Your question is always the same: **after something happened in one game, is it the same in the other?**

You have one tool, a command line program. Run it from the project folder:

```
py -3.13 bench\rig.py <who> <command> name=value name=value
```

`<who>` is `host` or `guest`. Every answer is JSON.

## Rules

1. Only use the commands listed here, with the names listed here. Do not invent commands or arguments.
2. Run one command, read its answer, then decide on the next. Do not chain commands.
3. Never make up a key, a socket or an item. Copy them from an earlier answer, character by character, and put them in double quotes.
4. An answer `{"error": "..."}` means nothing was done. Read the text, it says why. Do not repeat the same command unchanged more than once.
5. After every change, wait 2 seconds, then check **both** games.
6. Do not edit files, do not run `start` or `stop`, do not use `lua`, and do not use the name `main` unless the task tells you to.
7. Report only what an answer showed. If you could not check something, write that.
8. A key that was in no list **before** your change and is there **after** it comes from your change. Never call it "already there". If it is only in one game, that is a FAIL.
9. Log lines start with the time. A line from before your first command is not yours: write it under BEFORE.

## Words

- **key**: the name of an object. The same object has the same key in both games.
- **socket**: a cable connection on an object, written `<key>#<name>`.
- **place** (`at=`): `x,y,z` in centimetres, or a key, or `player1` (the host) or `player2` (the guest). `player1` works only in the guest's game, `player2` only in the host's.
- `radius` is in metres.

## Commands

| I want to | Command |
|---|---|
| know where I am, what I carry, whom I see | `state` |
| list objects around me | `near radius=10` (also `class=<part of the name>`, `at=<place>`) |
| go somewhere | `goto at=<place>` (a key: you stand before it, turned to it; `side=0`, `90`, `180` or `270`: another side of it) |
| walk in a straight line | `walk at=<place>` (`arrived: false`: something is in the way) |
| look at something | `look at=<key>` |
| list what the use key works on | `usable radius=5` |
| press the use key on something | first `goto at=<key>`, then `use at=<key>`; `accepted: true`: the game took it. "Something is in the way": go to another side |
| put an item into my inventory | `give item=<item> count=1` |
| build something | `build item=<item>` (the answer has the new key). It is built where you look, about 2.5 metres in front of you. "The blueprint is red here": the game does not allow it, go to another free place on the floor or `look yaw=<other angle>`, then build again |
| take something apart | `dismantle key=<key>` (stand beside it). Its parts fly out and into the inventory; what does not fit stays on the ground: look for it in both games |
| list free cable sockets | `sockets radius=10 free=true` |
| list sockets that go with one | `sockets fits=<socket> free=true` |
| lay a cable | `cable a=<socket> b=<socket> kind=Electric` (or Data, Water, Petrol, Oxygen) |
| list cables | `cables radius=30` |
| pull one end out | `unplug key=<cable key> end=a` |
| put a loose end in | `plug key=<cable key> socket=<socket>` |
| say something | `chat text="hello"` |
| see errors | `log grep=ERROR` |
| see whether a switch is on | `log grep=switch`, the line `switch <key> set on` or `set off` |

Without a player name:

| I want to | Command |
|---|---|
| see what differs between both games | `py -3.13 bench\rig.py compare radius=20` |

`compare` answers with `only_host`, `only_guest`, `moved` and `same`. `"same": true` is the good result. Objects that were different **before** your change are not your finding: run `compare` once at the start and keep the answer.

## The way to test

1. `host state` and `guest state`. Both must say `"in_world": true`. If not, stop and report.
2. Bring the players together: `guest goto at=player1`.
3. `compare radius=20`. This is the state before. For a test with things of one kind, also keep `near class=<part of the name> radius=20` of both games.
4. Make **one** change, in one game.
5. Wait 2 seconds. Check the changed object in the other game, then run `compare radius=20` again.
6. Do the same from the other side: if the guest did it first, let the host do it now.
7. `host log grep=ERROR` and `guest log grep=ERROR`.
8. Write the report.

## Example

Task: *Does a battery built by the guest appear at the host?* The answers are from a real run, shortened with `...`.

```
> py -3.13 bench\rig.py host state
{"in_world": true, "role": "host", "at": {"x": 695423.2, "y": -15237.5, "z": 11315.4}, ...}
> py -3.13 bench\rig.py guest state
{"in_world": true, "role": "guest", ...}
> py -3.13 bench\rig.py guest goto at=player1
{"at": {"x": 695572.9, "y": -15237.4, "z": 11401.9}}

> py -3.13 bench\rig.py compare radius=20
{"only_host": [], "only_guest": [{"class": "BP_Module_BatteryLarge_C", "key": "i-9223372018661520577", ...}], "moved": [], "same": false, "compared": 75}
```

One battery is only at the guest. Nothing was changed yet, so this goes under BEFORE and is not the finding.

```
> py -3.13 bench\rig.py guest build item=/Game/Data/Assets/Modules/DA_Item_Module_LargeBattery.DA_Item_Module_LargeBattery
{"at": {"x": 695822.9, "y": -15237.4, "z": 11224.7}, "class": "BP_Module_BatteryLarge_C", "key": "ig2x909920_-9223372020755426746"}
```

The new key is copied from this answer. Wait 2 seconds, then look for it in the **host's** game:

```
> py -3.13 bench\rig.py host near at="ig2x909920_-9223372020755426746" radius=2
{"found": 1, "list": [{"class": "BP_Module_BatteryLarge_C", "key": "ig2x909920_-9223372020755426746", "x": 695822.9, "y": -15237.4, "z": 11224.7, ...}]}
> py -3.13 bench\rig.py compare radius=20
{"only_host": [], "only_guest": [{"class": "BP_Module_BatteryLarge_C", "key": "i-9223372018661520577", ...}], "moved": [], "same": false, "compared": 76}
> py -3.13 bench\rig.py host log grep=ERROR
[]
> py -3.13 bench\rig.py guest log grep=ERROR
[]
```

`same` is still false, but the only difference is the old one. The new battery is at the same place in both games.

```
RESULT: PASS
WHAT I DID: the guest built a large battery, ig2x909920_-9223372020755426746
BEFORE: battery i-9223372018661520577 only at the guest
DIFFERENCE: none
ERRORS IN THE LOG: none
NOT CHECKED: the same with the host building
```

## Report

End with exactly this form, one short line for each point:

```
RESULT: PASS | FAIL | NOT TESTED
WHAT I DID: one line for each change, with who did it
BEFORE: what compare already showed before the change
DIFFERENCE: key, what the host shows, what the guest shows (or: none)
ERRORS IN THE LOG: the lines (or: none)
NOT CHECKED: what you could not check and why (or: nothing)
```

PASS means that you saw the right state in both games. FAIL means that you saw a difference that was not there before. Everything else is NOT TESTED.
