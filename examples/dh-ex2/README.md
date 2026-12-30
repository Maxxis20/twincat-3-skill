# dh-ex2: a district heating substation, the same controller in three languages

Hot water (TC1) and heating (TC2) of a small house, written in Structured Text, as a function block diagram and in ladder. The three run at
the same time in one task, each with its own simulated plant, and must give the same values.

**Proven** on build 4026.29, on the user-mode runtime: `dh_tests.py` passed 16 of 16 (`results.txt`), and the page was operated with the mouse
by script (`page.steps`, `page-tapping.steps`, `results-page.txt`). No I/O modules, no real plant.

**Known fault, not repaired yet: one bad temperature sample.** When `TE1` or `TE2A` is out of range (-20 to 120 degC) or is no number (NaN, infinity) for a single call, `xEn1` or `xEn2` goes FALSE at once, and `FB_PI` shuts the valve and clears its integral. The
controller then starts from nothing. It is the same in all three languages. Measured in the PLC on this program, in real time, one controller against another one without the bad sample:

| One call out of range | Valve off by up to | More than 1 % off for | Temperature off by up to |
|---|---|---|---|
| heating, `TE2A` | 23.5 % | 215 s | 4.5 K |
| hot water, `TE1`, 10 l/min tapped | 61 % | 97 s | 13 K |
| hot water, nothing tapped | 5.6 % | 2 s | 2.1 K |

(Lab run, no record shipped.) Before you use this controller on a plant: give `FB_PI` the last good value while a sensor is out of range, and let `TE1_FAULT` and `TE2A_FAULT` come only when that has lasted some seconds.

**Known fault, not repaired yet: a task slower than 1 s.** `FB_CYCLE` counts at most 1 s between two calls and shows nothing. In a task of 2 s the integral of `FB_PI`, the outdoor filter and every delay run at half the speed, in one of 5 s at a fifth: the
valves come later to their place and the alarms later than set. The plant model here gets the same time, so the page does not show it. By reading the program, not measured. Call the controllers every second or faster.

Prompt to reproduce: [PROMPT.md](PROMPT.md)

**The same task by a fresh agent**, one run, 2026-12-26: an AI agent (Claude Opus 5.6) that had only the task, the description of operation and this skill (commit e675b84, without examples)
took 48 min 20 s from its start to its final report. TwinCAT was installed, the trial licences were typed in, and the engineering shell was closed. Checked afterwards on all three of its
controllers: a build without errors, settling, both pump trips, the tapping step and the outdoor step. Not checked by us: its delayed alarms, sensor faults and summer stop, and what it does with a
number that is none. This is our record; the files of that run are not shipped here. Its context also held the general working rules of our agents, without any TwinCAT code. The files in this folder are not from it.

![normal](shot-normal.png)

The hot water alarm as a function block diagram, and the enable of TC1 in ladder, both online:

![FBD](shot-fbd.png)
![ladder](shot-ld.png)

| File | What |
|---|---|
| `vars.st` | the variables, the same for all three |
| `st_body.st` | the controller in Structured Text |
| `gen.py` | the controller as 23 networks and the checked copies of the set values; writes `src/20_prog_st.st`, `src/prog_fbd.json`, `src/prog_ld.json` |
| `src/10_blocks.st` | sensor, filter, delay, PI controller, heating curve, plant model |
| `src/30_block_test.st` | filter, PI and delay alone, for tests E and F; does nothing otherwise |
| `dh_tests.py` | the tests, about 9 minutes, plant and controllers at ten times real speed |
| `page.py` | the operator page, one panel for each controller |
| `page.steps`, `page-tapping.steps` | the page tests, at real speed |

```bash
T=../../scripts/tc.sh
python3 gen.py
$T start && $T new dhex2 && $T sources . && $T build && $T load <AMS NetId>
for t in '_[1-3]_' '_[4-7]_' '_[89]_' '_[A-D]_' '_[E-G]_'; do $T test <AMS NetId> dh_tests.py "$t"; done      # one after the other; a long call can lose contact
$T hmi page.py <AMS NetId> && $T hmi-shot shot-end.png 1600x900 page.steps
$T hmi-shot shot-tapping.png 1600x900 page-tapping.steps
```

- `SIM_SPEED` multiplies the time of controller and plant alike: 1 is real time. The controller holds it at 1 to 100, so that a 0 written there does not stop the
  time of the delayed alarms (test D). The tests shorten the filter and the long delays too.
- A fault of P1 is an alarm only: hot water flows through the exchanger without it. A fault of P2 closes TV2.
- A loop rests anywhere inside the 0.5 degree dead band of its controller. The tests take 0.8 degrees as "at the set value".
- The three are compared when settled (0.5 degrees, 2 %), not in the middle of a change: the test writes to them one after the other.
- One valve can stand beside the others for a moment, TV1 by 0.83 % (half a degree of a band of 60) and TV2 by 1.25 % (of a band of 40): when the error falls below the dead band the
  proportional part drops out, and the three pass that edge at slightly different times.
- The plant model starts with TE2B at -5, the start value of `SIM_TOUT`. The controller reads it one cycle before the model is called for the
  first time; with 0 there the 900 s filter showed a wrong outdoor temperature for most of an hour after a load. Read straight after a load:
  -5.0 in all three.
- The page test needs settled loops at the start. After `dh_tests.py` that takes a minute or two, as the page runs at real speed.
- **A NaN written by a client into a set value does not stop the controller**, at whatever moment it comes. On TwinCAT a comparison with a NaN stops the whole PLC, and any ADS client
  can write one, also in the middle of a cycle.
  - Set values: `MAIN` reads each of them once per cycle, checks what it has read (`F_TAKE`: no NaN, no infinity, below 2^40, not too near 0 to divide by) and puts it into a copy, `SV`. The
    controllers use only the copies. A bad number is replaced by the last good one, without a sign. Test 9 writes each kind into each set value; test E writes NaN 8000 times into all 72 of them while the cycle is
    made long. The version before checked the set value itself and stopped within the first 72 writes. The lines are in `MAIN`, not in the controllers: take them along when you copy one.
  - Sensors: no number reads as -999, a sensor fault for as long as it lasts (`FB_SENSOR`). Test A holds it on each of the three sensors. A fault of TE1 or TE2A closes the valve of
    that loop; one of TE2B takes the fallback, and the heating goes on.
  - Memory of the blocks: the PI and the filter have a copy and go on from there, no valve moves by more than 5 %; a delay starts again and is late by its length (tests 8 and C). A spoiled
    outdoor filter does not start the heating in a cool summer night (test B).
  - **Not safe: writes into inner variables** (memory of a block, `TE1`, `TV1`, the copies in `SV`). One that lands inside a cycle, between check and use, can still stop the PLC. Tests 8, B and C
    write such values while the PLC runs, so a stop there would be chance; none came. Let clients write the set values and buttons only.
- **Slow filter, slow integral, long delay.** The memories of filter, PI and delay are LREAL. In REAL the 900 s filter stood still 0.04 K before its input in a cycle of 10 ms and 0.86 K before it in one of
  1 ms: after a summer the heating would not have come back at 15.5 degrees outdoors. The integral with a TI of 600 s stood still at 1 ms, and a delay of
  an hour came 3 s early at 10 ms and 71 s late at 1 ms. Test F runs the three blocks alone with those times (`src/30_block_test.st`) and fails on the version before.
- **One bad sample of a sensor does not move the valve for long.** The integral of `FB_PI` stands still while the output is at 0 or 100 % and the error pushes further. The first public version set it from the output limit instead:
  one call with a measurement 60 degrees off left the output up to 79 % wrong, until `TI` had worked it back. Test G compares the block with a twin that does not get that sample: 0.03 % at most now. If you copied `FB_PI` before 2026-12-27, copy it again.
- **A number written into the integral** by a client does nothing: the block keeps it twice, and when the two differ it works the integral out again from the last output (test G). Written into both in one request, or while the output is at a limit, it moves the valve
  until `TI` has worked it back.
- **`BLOCK_TEST` and `PI_TEST` belong to the tests.** Setting `BLOCK_TEST.xRun` makes every cycle long (10 000 calls of each block). Leave the two programs (`src/30_block_test.st`) and their calls in `MAIN` out when you
  copy the controller to a real plant.

Not tested: a real controller or I/O; the delays at their real lengths (5 to 60 minutes); a cycle of 1 ms with the whole program; the outdoor buttons of the page.
