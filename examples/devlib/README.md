# devlib: a device library with faceplates (motor, valve, measurement, controller)

`DevLib` 1.0 is a compiled TwinCAT library with four function blocks: `LibMotor`, `LibValve`, `LibAnalog`, `LibPid`. A demo plant uses them:
a tank with a feed pump, an outlet valve, a level measurement and a level controller. The operator page has one faceplate per type, shared
by all devices of that type, and two styles.

**Proven** on build 4026.29, on the user-mode runtime with a simulated plant: 73 of 73 tests (`results.txt`, `results/`), 7 of 7 with a cycle
filled with 10 000 calls of each block (`results-long.txt`), a TwinCAT restart (`results-restart.txt`), and the page operated with the mouse by
script in both styles (`results-page.txt`). Every result names the runtime, the date and the library with a checksum of its sources. No I/O
modules, no real plant.
**Known fault of the demo plant, not of the library, not repaired yet:** the level controller `LIC01` tracks to 0 while the open limit switch of the outlet valve is missing (`TrkOn := NOT XV01.Opened`, from `devices.json`). One
wrong reading of that switch throws the integral away. Measured in the PLC beside a second loop alike without it: switch missing for one call of 0.1 s, output 70.7 % off, more than 1 % off for 530 s, level 18.9 % of the range off. With
the valve's command instead, `TrkOn := NOT XV01.OpenCmd`, the difference is 0.0 % for one call and for 2 s. If the switch stays away, the valve block trips by itself and its command goes to closed. (Lab run, no record shipped.) Write it
like that in your own plant.
**Not a safety function**: `SafIlk` inputs are the image of a safety system that must exist elsewhere.

Prompt to reproduce: [PROMPT.md](PROMPT.md). Pins as built, with defaults: [PINS.md](PINS.md).

| 1 High performance | 2 Traditional |
|---|---|
| ![running](img/style1-running.png) | ![running](img/style2-running.png) |
| ![trip](img/style1-trip-interlocks.png) | ![trip](img/style2-trip-interlocks.png) |

![trend of the level controller](img/pid-trend.png)

## Files

| File | What |
|---|---|
| `lib/*.st` | the library: helpers and the four types |
| `devices.json` | the devices: tag, type, wiring, parameters, texts of the interlocks |
| `gen.py` | writes `demo/20_main.st` (instances, wiring, alarm list) and `PINS.md` |
| `demo/10_plant.st` | the simulated tank with switches for faults, the alarm list |
| `devlib_tests.py`, `results.py` | the tests, about four minutes; one result file for each test, `results/<lane>_<test>.json` |
| `demo/30_long.st`, `long_tests.py` | the blocks in a cycle full of calls: writes inside a block, slow times; seven tests, about five minutes. Only text as result |
| `restart_1.py`, `restart_2.py` | before and after a restart of TwinCAT, on the same project `devdemo` |
| `page.py`, `page.steps`, `page2.steps` | the page in two styles, and its tests by mouse |

## Build and test

```bash
T=../../scripts/tc.sh        # the skill's scripts
$T start && $T new devlib && $T sources lib && $T lib-save DevLib 1.0 Examples
python3 gen.py
$T new devdemo && $T lib-use DevLib 1.0 Examples && $T cycle 100 && $T sources demo && $T build && $T load <AMS NetId>
$T test <AMS NetId> devlib_tests.py > out.txt; python3 results.py out.txt > results.txt
$T test <AMS NetId> long_tests.py > results-long.txt      # not at the same time as devlib_tests.py
$T test <AMS NetId> restart_1.py    # then restart TwinCAT, then restart_2.py
$T hmi page.py <AMS NetId>
$T ads <AMS NetId> write MAIN.T01.Lvl=1.0 MAIN.SPEED=10
$T hmi-shot img/end1.png 1600x900 page.steps && $T hmi-shot img/end2.png 1600x900 page2.steps
```

## How the blocks decide

- **Motor**, first match wins: safety interlock, trip or fault: off; Local; Manual; Auto; Off. A safety interlock latches and needs a reset. A
  process interlock does not: Auto starts again, Manual waits for the operator. A permissive only blocks a start. The start limit never stops a
  running motor. Starts in `Sim` are not counted; leaving `Sim` with the command on closes the contactor and is a start, counted and refused like any other: by the start limit (M10), a missing permissive or an interlock (M12). Faults: 1 no feedback after a start, 2 feedback after a stop, 3 feedback lost, 4 overload.
- **Valve**: interlock or fault: fail position; then Manual, Auto. Faults: 1 not opened, 2 not closed, 3 both limits, 4 left its end position.
- **Measurement**: simulated, else bad (last good value or a substitute), else measured. While bad the limits hold.
- **Controller**: tracking, forced by a bad PV, Manual, Cascade, Auto. All transfers without a jump. The integral stands still while the output is at a limit and the I part pushes on, also with a negative `Kp` (P6).
  From an output outside `OutLo` to `OutHi` it starts at the limit and leaves it at once when the error asks for it (P8).
- **After a restart**: latches, counters, start history, operator values and parameters are back; no motor or valve in Manual starts itself.
  The controller goes on from the output before the restart: `OpOut` follows the output and is kept (measured: 37 % before, 37 % after). TwinCAT writes the kept values when it shuts down; after a
  loss of power without that they are older. In the demo FCV01 still closes, because the loop tracks 0 % until the outlet valve is open again.
- **A parameter that cannot work** sets `ParLim` and bit 10 of `Status`: a negative time, or one between 0 and a cycle (0 means no delay, no filter, no I or no D); limits out of order (`LimHH` and `LimLL` then stay as set, and H and L
  move to them); a span of 0 or upside down; `BadLo` above `BadHi`; a negative `Hyst` (0 counts), `SpRate` (no ramp), `DevLim`, `MaintHrs`, `MaintStarts` (not watched, as with 0, which is allowed); a `Kp` of 0 (the output stands still) or below (turn `Dir` instead); output limits or `SafeOut` outside 0 to 100;
  `SubstMode` or `BadAct` other than 0 and 1; `MaxStarts` outside 0 to 32; a `StartWin` of 0 or below (3600 s counts; to switch the start limit off write `MaxStarts` 0), below a cycle, or parked (tests M11, V4, A5, P7).
- **A NaN** as `Raw` is a bad signal and as `Pv` of the controller a bad PV. It is recognised by its bits: a mere comparison with it stops the
  PLC ("FPU invalid operation", seen on the runtime). Infinity and everything from 2^40 (1.1E12) on count as no number too: 3E38 overflows in the controller and stops the PLC (test N5). `SpExt`, `TrkVal`, `OpSp`, `OpOut` and `SimVal` keep the value in force instead, and `ParLim` with bit 10 shows it for as long as the pin is no number (tests N12, N13): a master or a tracked value that has died is seen, it does not only freeze. A NaN or an infinity
  written to any parameter of the four types, `SubstVal` too, is put back to the last good number in the same call, with `ParLim` for that call; as `TS` it counts as 0, with `ParLim` for as long as it is there (tests N1 to N4).
  Without this check one NaN in a persistent parameter stops the PLC again in the first cycle after every restart.
- **A NaN in the memory of a block** (integral, filter, timers, start history, running hours), written by an ADS client past every pin, is thrown away in the same call. What starts again from where is in the
  table below (tests N6 to N11, each with NaN, infinity and 3E38).

- **A client can write in the middle of a cycle**, between two lines of a block, into outputs as well as inputs. So each input pin is read once in a call, what was read is checked, and only that copy is used; each output is
  worked out in a variable that no client reaches (`VAR_TEMP` has no ADS symbol) and written last. The outputs that hold a state (latches, limit states, counters) are read once at the head of the next call: what a client writes there counts, see the table. Tests: 7548 NaN writes into all REAL pins, inputs and outputs, in the middle of the calls: the PLC runs (N21);
  in 3.47 million calls none moved the output or the measurement (N23). `Sim` switched in the middle of a call never closes the contactor without a counted start (N26). An operator value is written back only while the pin still holds
  what the block took; what is left of that race are the few instructions between this check and the write. N25 sends mode and output by hand in one request while Auto writes the same pin: with a block that runs without a pause 5 of 54 285 requests lost the value, and the output stayed where Auto had it. At one call every 10 ms that is about one in ten million; the operator sees the old value and enters it again.
  What stays open is a write into the memory **inside** a block; the table below lists the worst that each can do. Let clients write set values and buttons only. What **your** program takes from an output pin, a client can have
  written there: check it before you compare or calculate (`F_IsNum` in the demo).
- **Slow times** hold at a cycle of 1 ms: a filter of 300 s, `Ti` 3600 s and a delay of 2400 s are right to the last digit shown (N22). All such memories are LREAL.

**The way from Manual to Auto.** The integral is set so that the output goes on where it is: output minus P part. With a large error it rightly lies far outside `OutLo` to `OutHi` then, so it has no limit of its own; the anti-windup only
stops it while the output is at a limit and the error pushes further. It judges the output of the call before: one spike of a single call is integrated once, as in a controller without limits (a spike of 60 % at `Kp` 2, `Ti` 120 s, 0.1 s: 0.1 %; at `Kp` 10, `Ti` 1 s: 60 %). The D part starts at 0. What that gives up: while the measurement moves steadily, the D part builds up again within `Td` / 10 and the output makes that small move; with
`Kp` 2, `Td` 10 s and 0.1 % per second it is 2 %. Tests: P14, and P15 side by side with a plain controller in 90 cases.

**Known property, not repaired yet: that integral comes from one reading.** The P part is taken from the measurement of the one call in which the controller is let go (Manual to Auto, end of tracking, a measurement that heals). If just that
reading is wrong, the output drifts away and only `Ti` brings it back. Measured in the PLC beside a second loop alike without it (`Kp` 2, `Ti` 120 s, output 70.7 %, by hand for a minute, then Auto): reading 10 % of the range too high for one
call of 0.1 s, output 20 % off, more than 1 % off for 408 s, level 5.1 % of the range off; 3 % too high: 6 %, 112 s, 1.5 %. **A filter in front helps against a single reading**: the same 10 % for 0.1 s at the transmitter, before the filter of
`LibAnalog` (`FiltT` 2 s): 0.9 %; for 2 s: 11.8 %, but within 1 % after 6 s; for 10 s: 18.9 %, 76 s. (All numbers of this paragraph are from lab runs, no record shipped.) The larger `Kp`, the worse. So give a controller a filtered measurement.

**`BadAct` 0 holds the last output, whatever it was.** If the measurement jumps before it is reported bad, the P and D part of that jump are in the output that is held: with `Td` 10 s it can be 100 % where 50 % was right, and after the
healing only `Ti` brings it back. The default, `BadAct` 1 with `SafeOut`, holds nothing. This follows from the program; there is no test for it. The last reading before a sensor leaves its range is often wild: in an offline model of
this law (`Kp` 20 %/K, `Ti` 400 s) one reading 10 K wrong just before the fault put the held output from 45 to 0 %, and the temperature was 1.1 K off after 5 s of fault, 2.9 K after 600 s.

**One wrong reading in the call in which `Bad` goes makes the integral wrong. Known fault, not repaired in this version.** After a sensor fault, and after a restart into one, `Bad` goes in the call in which `BadDly` (0.5 s) is over: the second good call at 0.5 and 1 s, the sixth at 0.1 s.
The controller begins there with the one measurement it has, and sets its integral from it so that the output does not jump. If that reading is wrong, the output jumps when the right one comes, and only `Ti` brings it back.
Port of the two blocks, not run in the PLC: output held at 50 %, set value 50 %, a process of 1 % for each % and 60 s, one reading 30 % too high. The output goes to its limit or towards it, and the measurement goes away from the set value by at most:

| Which good call is wrong | `Kp` 2, `Ti` 60 | `Kp` 4, `Ti` 120, `Td` 10 |
|---|---|---|
| the one in which `Bad` goes, `FiltT` 0, calls of 0.1 to 1 s | 15 %, output more than 1 % off for 2 minutes | 19 %, for 6 minutes |
| the same, `FiltT` 2, calls of 1 s | 5.9 % | 7.6 % |
| the same, `FiltT` 2, calls of 0.1 s | 0.7 % | 1.0 % |
| the first one after a restart, `FiltT` 2, calls of 1 s / 0.1 s | 9.1 / 11.6 % | 11.7 / 14.9 % |
| the first one after a fault in the run, `FiltT` 2, calls of 1 s / 0.1 s | 3.6 / 0.6 % | 4.7 / 0.8 % |

After a restart the filter begins on the first good reading, whatever it is; that is the fourth row. With `FiltT` 0 a wrong reading before the call in which `Bad` goes does nothing.

**With `BadDly` 0 `Bad` goes in the first good call**, after a restart into a sensor fault and after a fault in the run, in every task: no good reading has to come before it, and the block passes on whatever it reads there. Known fault, not repaired in this version.
Same port, not run in the PLC, 50 is right and the first good reading is 80: with `FiltT` 0 `Pv` is 80 for that call, with `Bad` FALSE. With `FiltT` 2 after a restart `Pv` is 80 too and comes back only with the filter: 68 after 1 s, 61 after 2 s;
after a fault in the run it is 61.8 in calls of 1 s and 51.5 in calls of 0.1 s. A controller behind it goes as far off as in the first row of the table, after a restart also with `FiltT` 2; after a fault in the run with `FiltT` 2 as in the second and third row.
The default of 0.5 s keeps a wrong first reading away only with `FiltT` 0; with a filter see the fourth and fifth row.

**After a fault in the run `Pv` begins at the old value, also when every reading is right. Known fault, not repaired in this version.** With `FiltT` above 0 (default 2 s) the filter goes on from the value held through the fault. If the process moved meanwhile, a part of the old value is still in `Pv` when `Bad` goes, and no pin reports it: a page, a limit or other logic takes it as good. Only `PvMeas`, the value before the filter, is right then.
Same port, not run in the PLC, 50 before the fault and 30 behind it, default `BadDly` 0.5 s:

| `FiltT` | `Pv` when `Bad` goes, calls of 1 / 0.5 / 0.1 s | part of the movement still missing | within 1 of the true value after |
|---|---|---|---|
| 0 | 30 / 30 / 30 | 0 % | at once |
| 2 s | 37.4 / 42.1 / 44.8 | 37 / 61 / 74 % | 4 to 5.4 s |
| 10 s | 46.4 / 48.1 / 48.8 | 82 / 91 / 94 % | 28 to 29.4 s |

With `BadDly` 0 and `FiltT` 2 s 61 / 78 / 95 % are missing. A restart into a fault does not do this: there the filter begins on the first good reading.
`LibPid` behind it begins without a jump on that false value; while `Pv` goes to the true one, its P part moves the output. With the defaults (`Kp` 2, `Ti` 120 s, `SafeOut` 0), a fault of 30 s and a process of 1 % for each % and 60 s the output goes up by 22 / 30 / 33 % in the first 10 s, by up to 6.5 % in one call;
a controller that gets the true value with the same `Bad` moves it by 11 %, by 1.3 % in one call at most. In this loop that brought the level back sooner, not later; the fault is the false value shown as good. `FiltT` 0 does not have it, but then one wrong reading goes straight through, see above.

**Repaired faults of this controller**, all in the first public version (library checksum 53c8b11e6321; the one of this version is in `results.txt`). After Manual to Auto with a large error, one bad sample of the measurement made a limit on the integral
pull it in: output wrong by up to 50 % for the time of `Ti`. And a jump of the measurement shortly before Auto, with a D part, was cancelled by the integral and then died away: wrong by up to 82 %. And one number written into the integral during such a jump made the output wrong by up to 100 %; now three copies vote. If you built the library before, build it again.

**`SpLo` and `SpHi` are hard limits.** When you tighten them, the set value steps to the new limit in the same call, also with `SpRate` above 0; the output makes the step that goes with it. When you open them again, it goes back to the target on the ramp (P13).

**What a client can still do**, worst case for each value that it can write

| Value | Worst case |
|---|---|
| any REAL or LREAL inside a block, the checked copies `fbK<pin>.Old` too: no number, written between its check at the head of the call and its use | the PLC stops. Tests N6 to N9 write each one, but between two calls |
| `Fault`, `Tripped` written FALSE | the latch is gone without a reset; if its cause is gone too, a motor in Auto starts |
| `HH`, `H`, `L`, `LL` | inside the hysteresis the limit state is lost, or stays set, until the value leaves the band: also for the interlock that hangs on it |
| `Unack`, `FirstOut`, `FaultCode` | acknowledged by nobody; a wrong first cause; with a wrong code 2 a reset is refused while the feedback is there |
| `OpenCmd` of the valve | for one call the other way, and the travel supervision starts again |
| `Out` of any block, also written after the call | wrong until the next call: up to one cycle at the contactor. The controller does not read it back (P11) |
| `Sp` of the controller | in Cascade with no number at `SpExt`, and on leaving Cascade: it becomes the set value, inside `SpLo` to `SpHi` |
| `xCmd` with `xOn`, in a mode that wants the motor on | a start past the start limit and the permissives, and not in the history. Interlocks and faults still stop it |
| `aAge` | written old: starts beyond the limit; written 0: no start for one window; negative counts as 0 (M13) |
| timers (`ET`) | that alarm or fault comes at once, or one delay later; written again and again: never |
| `fbTs.xInit`, `fbTs.tOld`, where the block measures its time | written again and again: all time of the block stands still (no supervision, no integral, no ramp, no filter), or runs up to 1 s in every call |
| one of the three copies of the integral, `rI`, `rIOld`, `rIOld2` | nothing, with any number and at any moment: the two that agree are right (P9, P16). The same with a value that is no number, NaN, an infinity or one beyond the range of the guard, also in `Out`, `OpOut` and the block's copy of the output (P17) |
| two of the three in one request, both without a number: NaN, an infinity, or beyond the range of the guard (1.1E12) | nothing: such a copy has no vote, and the good one alone is kept. 288 pairs in the three combinations, free, at a limit, and at a limit with a jump (P18). 252 of them can show the fault; the other 36, no error and no jump, only check that a loop at rest stays at rest. A control build without the rule was up to 100 % off (lab run, no record shipped) |
| two of the three, the same number inside that range in one request | the output jumps, inside `OutLo` to `OutHi`, and comes back with `Ti`; a number far out, or `Ti` 0: it stays there until Manual and back |
| two of the three, two different numbers | the integral is worked out again from the last output. At rest: no jump. During a kick of the D part with the output at a limit: wrong by up to the full range, for the time of `Ti` |
| D part `rD` of the controller | beyond 10 000 x `Kp` (at `Kp` 2: 20 000 %) it is thrown away and only the D action of that moment is lost (P12). A number inside that range: the output goes to a limit, as in the next row |
| the measurement of the last call, `rXOld`, with `Td` above 0 | **ONE write of a wrong number near the span puts the output at a limit for seconds, at any time in Auto or Cascade. Known fault, not repaired in this version.** The block refuses only what is no number (from 2^40 on). It takes any other for the last measurement, and the D part answers the step, at most as after a jump over ten spans. Port of the block, not run in the PLC: steady at 35 %, span 0 to 100, one write of 200, `Kp` 4, `Ti` 120, a process of 1 % for each % and 60 s. `Td` 10: the output is at 100 % for 4.1 s in calls of 0.1 s and 5.0 s in calls of 1 s, and the measurement goes 4.7 and 5.9 % away from the set value. `Td` 30: 10.3 and 11.0 s, 10.8 and 11.7 %. The worst of 20 numbers tried (60 to 9900 and the same negative): 10.0 s and 9.1 % with `Td` 10, 20.0 s and 17.5 % with `Td` 30. With `Td` 0 nothing happens. An earlier text said that the output comes back within 1.2 `Td` at `Kp` 2. That holds only for a measurement that stands still, as in P12, which ran only 1E11 at `Td` 10. In a closed loop the process has moved by then: at `Kp` 2 it takes 5 to 10 `Td` until the output is within 2 % of its old value |
| one of the three `xPidOld`, `xPidOld2`, `xPidOld3` (in control in the call before) | nothing (P16); two of them FALSE in one request: as two different numbers in the integral |
| `rOutOld`, the held output | with a bad PV and `BadAct` 0, or tracking with no number at `TrkVal`: the output goes to the value written, 0 to 100, and stays there until the PV is good or tracking ends |
| set value ramp `rSp` | the set value jumps, inside `SpLo` to `SpHi`, and comes back on the ramp (P10) |
| filter of the measurement | the value jumps, but never outside what the transmitter can show between `BadLo` and `BadHi`, and comes back with `FiltT`; beyond that it starts again from the measurement in the same call (A6). A false limit alarm, or a true one hidden for that long; with a bad signal the wrong value is held |
| `xInit`, `nModeOld`, the memory of edges | as if the block were started again, a button pressed, or a press missed |
| running hours, start counters | wrong for good |
| parameters, modes, `Sim`, and interlock inputs that nothing is wired to | they are pins: the block takes them |

The checks of the parameters (`fbK<pin>`) have a pin `X` by reference. Its symbol gives the value of the parameter itself, not an address (read on the runtime); so a write there is a write into the parameter.

**What a thrown-away number costs**

| Memory | Starts again from | Cost |
|---|---|---|
| held output of the controller | `OpOut`, which follows it | none: a valve held at 60 % stays there (N10) |
| integral | its copies; all three spoiled: the last output | none; no jump at rest |
| set value of the operator | its copy | none: on a ramp the target stays, not the point reached (N18) |
| set value ramp | the last set value | no jump |
| D part | 0 | the D action of that moment |
| filter of the measurement | the last value | no jump |
| any delay | 0 | that alarm or fault comes up to one delay later |
| age of a start | the next newer start; the newest counts as now | fewer starts for a while, never one more than allowed (N11) |
| running hours | the hours on the page | less than 0.02 h |

The limit is 2^40. The largest numbers that may rightly be there stay: 30 years of running, a travel time of years, an energy counter of 1E11, an integral of 1E6 (N14 to N17).

`ParLim` and bit 10 stand for the call in which a parameter was replaced. A page that polls can miss that: hold it for a minute in your program if the operator must see it.
Memory that was thrown away gives no sign.

**To park a limit, write 1E11, not 1E30.** For the start limit of the motor write `MaxStarts` 0. A `StartWin` of 1E9 s (31 years) or more counts as parked too: no start limit, and `ParLim` shows it (M9). From 2^40 on a value is no number for this library: the last good one stays in force, or the default of the pin if there was none, and
its alarm is active again (N19, N20). Look at this when you bring in a project whose limits are parked at a huge number.

## Add a device

One entry in `devices.json`, then `gen.py`, `sources`, `build`, `load`: instance, wiring and alarms are there. `P02` was added this way. The
page takes the faceplate and its texts from the same file; the symbol on the overview is one line in `page.py`.

## Use the library in another project

- `tc.sh lib-use DevLib 1.0 Examples`; on another machine install the library there first (`sources lib`, `lib-save`).
- Declare the instance and call it in every cycle: `P01(RunFb := ..., OvlOk := ..., AutoCmd := ...);`. Nothing has to be declared as
  persistent by the caller. `OvlOk` has no healthy default: not wired gives fault 4.
- `TS` = 0: the block measures its cycle. A value above 0 is the time since the last call in seconds, at most 1. A wrong one is wrong on both sides: too large, and faults
  and alarms come early and the controller runs too fast; too small, and all supervision is slow (0.001 in a task of 100 ms makes 50 s of a delay of 0.5 s). A client can write the pin too: give `TS` in the call
  (`TS := 0.0`, or your cycle time), then what it wrote is gone before the block reads it (D5). The test devices `TM1` to `TP2` of the demo are called without it, because the tests write it: do not copy that.
- **Known fault: do not call the four blocks from a task slower than 1 s.** The time between two calls counts as 1 s at most, measured or given, and nothing shows it. In a task of 2 s every delay, filter, ramp and the integral
  runs at half the speed and the D part is twice as large; in one of 5 s it is a fifth and five times: feedback faults and alarms come that much later than set. Calculated, not run in a PLC: `LibPid` with `Kp` 2, `Ti` 120 s, `Td` 20 s on
  a process with lags of 60 and 10 s, load step of 20 %, beside the same law with the true time: output up to 3.5 % off at 2 s and 10.3 % at 5 s. At 1 s and faster there is no difference. Not repaired yet.
- **Leave `LONG_TEST` out** (`demo/30_long.st` and its call in `MAIN`): it belongs to the tests, and its `xRun` makes every cycle long.
- `FB_ALARMS` keeps an alarm while it is active or not acknowledged, so everything that flashes on the page has its line; one that has gone says so (D6). The blocks acknowledge by device: a new alarm of a device shows its other
  lines as not acknowledged again. Each alarm has a fixed number, at most 64; no index is in reach of a client (N24).
- Operator pins (`OpStart`, `OpReset` ...) are inputs that the block sets back. Write them from the page, do not wire them.
- Extra outputs beyond the common contract: `RunCmd`, `StartWait`, `IlkAct`, `Unack`, `OpenCmd`, `Travel`, `PvMeas`, `Err`, `Trk`, `PvUsed`,
  `AlmDev`.

## Not built

- The alarms are an own list in the PLC (`FB_ALARMS`), not TwinCAT's event logger, which was not tried.
- A motor with speed control, a valve with position feedback, a totaliser.

## Time in the tests

- The long tests get their time from the test (`TS`) or run the plant faster (`SPEED`), and count PLC cycles: the clock of a user-mode runtime
  is some percent slower than the wall clock.

## Not tested

Real hardware; real power loss (only a restart of TwinCAT); the start window, service interval and other long times at their real length;
writing numbers in the input boxes of the page by script; the faceplate buttons for service, suppression and simulation; more than one page
open at a time; users and logins.
