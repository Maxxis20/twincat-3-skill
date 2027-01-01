# confroom: an office floor of eight conference rooms

One room program, `FB_ROOM`, written once and used eight times: occupancy, heating and cooling valve, airflow from CO2 and humidity, alarms. Around the
rooms: averages, an air handling unit that supplies them, a duct pressure reset, a schedule with holidays, and a floor plan with one pop-up for all
rooms. The rooms and all numbers are in `rooms.json`. The valve controllers, sensor checks and the supply fan come from the device library
[devlib](../devlib/README.md). The task was a written specification; [PROMPT.md](PROMPT.md) says it in a user's words.

**Proven** on build 4026.29, on the user-mode runtime with plant models: 73 of 73 tests (`results.txt`, `results/`), 3 of 3 with full cycles (`results-slow.txt`; the first
one only names the program), a TwinCAT restart with numbers that are no numbers in its retained data, a ninth room added with one input from outside (`results-restart.txt`), and the pages operated by mouse
(`results-page.txt`). No I/O modules, no real rooms.

![floor, dark mode](img/floor.png)

| Light mode, the same layout | The pop-up of a room |
|---|---|
| ![floor, light mode](img/floor-light.png) | ![CR103](img/room-CR103.png) |

![the pop-up in three styles](img/room-styles.png)

More: [CR107](img/room-CR107.png), [CR105 with a faulted sensor](img/room-CR105-fault.png), [CR103 in light mode](img/room-CR103-light.png),
[week and holidays](img/week.png).

## Files

| File | What |
|---|---|
| `rooms.json` | every number: set values and settings with their limits, the rooms with seats, area, airflows, place on the plan, bindings |
| `gen.py` | writes `src/05_data.st` (the numbers as constants) and `src/60_main.st` (the rooms, their models and bindings) |
| `src/10_basics.st` | numbers that are none, delays, guard for settings, time base, dew point |
| `src/20_sensor.st` | one sensor around `LibAnalog`; the trend |
| `src/30_room.st` | **the room** |
| `src/40_floor.st` | clock, schedule, averages, pressure reset, alarm list, run request |
| `src/50_model.st` | plant models: a room; the air handling unit with its duct |
| `src/70_rigs.st` | **tests only**: six separate copies of a room, three of the floor |
| `confroom_tests.py`, `results.py` | the tests; one result file for each |
| `results-before.txt` | the tests L29k, L29m to L29o and F14 on the blocks before the wait looked at the movement: L29m and F14 fail there, the other three pass |
| `slow_tests.py` | writes and presses while many passes fill the cycle; not at the same time as the others |
| `restart_1.py`, `restart_2.py`, `ninth_test.py` | before and after a restart; the ninth room |
| `page_room.py`, `page.py`, `page_styles.py` | the pop-up, the floor page, the three styles side by side |
| `prep_floor.py`, `page.steps` | half a day of history for the pictures; the test by mouse |

## Build and test

```bash
T=../../scripts/tc.sh                       # the library first: ../devlib/README.md
python3 gen.py
$T start && $T new confroom && $T lib-use DevLib 1.0 Examples && $T lib-use Tc2_Utilities '*' 'Beckhoff Automation GmbH' && $T cycle 20
$T sources src && $T build && $T load <AMS NetId>
$T test <AMS NetId> confroom_tests.py > out.txt; python3 results.py out.txt > results.txt
$T test <AMS NetId> slow_tests.py > results-slow.txt
$T test <AMS NetId> restart_1.py; $T run 'TcAttach; $sm.StartRestartTwinCAT(); Start-Sleep 10'; $T test <AMS NetId> restart_2.py
python3 gen.py ninth && $T sources src && $T build && $T load <AMS NetId> && $T test <AMS NetId> restart_2.py && $T test <AMS NetId> ninth_test.py
$T hmi page.py <AMS NetId> && $T test <AMS NetId> prep_floor.py && $T hmi-shot img/end.png 1600x900 page.steps
```

## A room

- **Mode**: occupied while the movement sensor sees somebody and 15 min after; else standby while the building is in use; else unoccupied. The
  operator can force a mode; it ends after 4 h (a setting, 0 = never), and choosing it again starts the time again. Any other number written there counts as automatic.
- **Set values** heating / cooling: 21 / 24, 19 / 26, 16 / 28 °C, offset ±3 K (not when unoccupied). Heating valve, dead band, cooling valve.
- **Airflow**: the largest of the mode's minimum, CO2 (800 to 1000 ppm), humidity (60 to 70 %), and the cooling valve above 80 % when the supply air is colder
  than the room. The pop-up says which one decides. A room full of people keeps its maximum airflow for as long as it lasts; that is an alarm, not a faulted sensor.
- **Never both valves open**: decided after the operator's hand, on the values that go to the valves. "Open" is above 0.5 % everywhere. A valve held open by hand
  shuts the other one; if both are, heating wins. A latch in the PLC looks at every pass.
- **A valve controller that does not decide tracks** the real valve: by hand, on a sensor fault, while the other valve or the guard holds it shut.
- **Let go, it remembers its load.** When the hand is taken away, a sensor heals or the program starts again, and the room asks for nothing at that moment, the valve shuts at once. The first demand then opens it in one step to where it was,
  less what the integral of a plain PI would have lost in the meantime; the 120 s of the next rule do not end this. Measured beside a second room on a plain PI controller, heating at 79 and 39 %, cooling at 41 %, the room up to 2 K beyond its
  set value, or by hand at 100 % for up to an hour, also until it stood beyond the set value of the other side (L29d to L29h): the room falls short of its set value by 0.52 K at most, with the plain PI by 0.01 K. **The price**: after 100 % by hand the
  remembered value is too high, and the room goes beyond its set value again, by 1.8 K at most in these tests, after 1 min of heating at 20 °C outdoors. The plain PI goes 1.9 K beyond there, in one swing: it never lets the room fall short, the block does, and then goes beyond a second time. The tests refuse
  more than the plain PI's own overshoot plus 0.5 K, for heating and for cooling. The form that started from 0 left the room up to
  1.7 K cold; the form that dropped the value after 120 s, 1.3 K after an hour at 100 % at 6 °C outdoors (lab runs on the old blocks with the same tests, no record shipped).
  **A kept load does not age** while the other side holds the room beyond the set value: a heating load of 79 % from the winter stood for 48 and 72 h of cooling. When demand came back the room went at most 0.15 K further beyond its set value than with a plain PI (calculated offline).
  **A fast room pays more for the valve that shuts at once**, because the valve needs 120 s to come back: after 10 min at 100 % by hand a room with a time constant of 30 min falls 0.2 to 0.6 K short, one of 5 min 0.6 to 1.5 K; with a plain PI neither does (calculated offline).
- **"No demand" is believed only after 120 s.** One wrong reading inside the range of the sensor looks like "no demand" for a moment. Tracking to 0 at once would throw away the integral that carries the load: with the old form a reading 10 K too
  high for 0.5 s left the valve 40 to 79 % off after 30 s (lab run, no record shipped). Now the valve shuts at once only when the other side asks; between the two set values it follows its controller down to 0, as with any PI. The controller keeps its integral until there has been no demand for 120 s,
  with its output at 0 or with demand on the other side. Test L29 compares the valve with its own value before the
  wrong reading, corrected by the P part of what the room has moved; L29b compares it with a plain PI controller on the same temperature. **The price, against a plain PI, for example:** after 15 min of 1.5 kW of extra heat the heating valve is up to
  52 % too closed against the plain PI, for 119 min by more than 5 %, and never too open. The room falls to 19.3 °C at a set value of 21; a second room on plain PI controllers, with the same heat, to 20.2 °C. Other loads give other numbers.
- **One missing feedback is not believed either.** The duct pressure controller follows the command of the fan, not its running feedback; with the feedback one missing call left the fan 41 % off (lab run on the old form; L31b is the test of this one).
  One missing sample is no stop and no repair: the 5 minutes of the pressure reset and after a start of the unit, the 5 minutes of the airflow alarm itself, the 30 minutes of a rogue zone, the delay of the link alarm and that of "supply fan does not start" start again only
  when the signal is missing for 5 s, and a dead link is good again only after 5 s of good samples (F13, S5; F14 for the alarm of the supply fan). A wrong sample inside the range does start the delay of the airflow alarm again.
- **Sensor fault**: bad status, silent for 90 s, out of range or no number, for 5 s. The controllers keep the last good value meanwhile. Then heating
  30 %, cooling shut; for CO2 or humidity a fixed airflow. **An outage of more than 5 s costs the load of the valve**: the fault position takes its place, and the integral has to find the old value again. After 10 s without a signal the room falls
  1.1 K short in heating (valve up to 50 % too closed, 14 min by more than 5 %, then 10 min a little more than 5 % too open) and 0.9 K in cooling (41 % too closed, 11 min); 60 s cost about the same (L31c). After a start a sensor has a minute to come up: no alarm, the page says "waits", a valve without a good reading stays shut.
  After that minute it is a sensor fault like any other. A value that stands still for 8 h of use is only a warning.
- **Condensation guard**: cooling shut while the dew point is within 2 K of the chilled water (15 °C), and while temperature or humidity is faulted.
  Alarm only when it holds a wanted cooling back.
- **Alarms**: CO2 above 1200 ppm for 10 min; temperature 2 K off for 15 min, not in the first hour of a mode; airflow 20 % off for 5 min, not with a stopped
  or just started unit or below 40 Pa of duct pressure; sensor; condensation; valve faults; an input without a valid source.

**When a link is dead** (every input carries its status, there is no stand-in number):

| Input | Then |
|---|---|
| temperature, CO2, humidity | sensor fault, see above; out of the averages; the room does not count in the pressure reset |
| movement | counts as nobody there after the 15 min; alarm "input" after 30 s |
| airflow | "no signal", never 0 l/s; not in the total, no airflow alarm; no room with a signal: the total is "no signal" too; alarm "input" |
| damper position | not shown, does not count in the pressure reset; alarm "input" |
| supply air temperature | not shown; the cooling may ask for air; alarm "input" |
| duct pressure | no airflow alarm, the reset stands still until 5 min after it is back; alarm "input" in every room. The unit still counts as running |
| unit running | as with the pressure; no alarm that says the unit stands, because nobody knows |
| clock | the building stays as it was for a minute, then counts as in use, unless the operator has set it; alarm of the floor; a new alarm says "no valid clock" instead of a time |

**No NaN stops the floor.** A comparison with a NaN stops the whole PLC on TwinCAT, and any ADS client can write one, also into the inside of a block. Everything that a room, the floor and the
models remember is checked by its bits before it is compared (A4d, A4dF). What it costs:

| What was spoiled | Goes on from |
|---|---|
| 15 min hold, age of a forced mode, run-on, a valve position | the last value on the page: nobody loses heating or air, no valve moves |
| a setting | the last good one; the pop-up or the floor says for a minute "a setting was out of range: put back" |
| pressure set value | where it was |
| a point of a trend | the point before it. A spoiled time of the newest point at a restart: the curve starts anew |
| a sensor's silence time | a faulted sensor stays faulted until its next reading |
| a delay | 0: late by its length |

Limits of the valve controllers that no page shows (output, measuring range, ramp) go in at every call: a wrong but possible one would hold a valve open (Z1). The same holds for every input of a library block that is not used here: left
out of the call it would keep for good what a client writes into it (L30). Left out on purpose: the operator's values, and the buttons `OpReset` and `OpAck`, which the block clears itself; a FALSE in the call would kill the press.

A value a little out of its range (damper 100.3 %, airflow -1 l/s) is a zero error, not a dead link: it is cut to the range.

## The floor

- **Averages, lowest, highest** of temperature, CO2 and humidity count rooms with a good sensor only, and say how many: "7 of 8 rooms". None left: "--".
- **The air handling unit runs** while the building is in use, while a room is occupied or forced to occupied, and 15 min more. After somebody leaves at night that
  is 30 min in all: 15 min in the mode of the room and 15 min of run-on. The page then says "AFTER HOURS".
- **Pressure reset**, trim and respond: every 2 min the most open damper decides: above 90 % +4 Pa, below 70 % -2 Pa, within 50 to 150 Pa. It stands still
  while the unit is stopped and 5 min after its start. A room with a faulted sensor, or whose damper is above 95 % for 30 min with an airflow alarm, is a rogue
  zone: left out, and named on the page.
- **Schedule**: a week and six holiday entries, each from day to day, also over the turn of the year; all can be empty. Local time comes from UTC
  and the time zone of Windows, so daylight saving is right without any setting. The page changes a copy; "Apply" takes it over, and refuses an entry with
  a day or month that cannot be. There is one copy for all stations.
- **Alarm list**: new ones first; a line goes when the alarm is over and acknowledged. An acknowledgement in a room and in the list is the same one.
  The list is not kept over a restart: alarms still on come back as new.
- **Supply fan fault**: stays until "Reset supply fan" on the page.
- **After a restart** set values, forced modes with their age, hand positions, the 15 min hold and run-on, the pressure set value and the trends are back. **The valves go on from their load**: the last output of each controller is kept over the restart. The controllers hold it
  until the temperature has been good and quiet for 15 s, and only then go on from it (a filtered temperature that moves by more than 0.2 K starts the 15 s again, for 120 s at most; L29o): the first reading sets the filter, and a wrong one (0 °C with a good status) would set the integral. A valve with demand is open from the first pass; without a good reading it stays shut for the first minute, and
  cooling also while the condensation guard is on. The room falls short by 0.03 K at most, also with a first reading of 0, 11 or 18 °C (heating) or 27 °C (cooling), 0.15 K when cooling reads 50 °C, and 0.4 K when it stood 0.3 K beyond its
  set value (L29r, L29s); without the hold a first reading of 0 °C cost 7.2 K (lab run on the old block, no record shipped).
  A reading of 0 °C for the first 10 s, or once 14 s after the start, costs 0.03 K; 27 °C in cooling the same (L29m, L29n). Before the wait looked at the movement it was 0.7 and 1.4 K in heating (`results-before.txt`).
  **What the wait does not cover** (L29k, L29l): a sensor that stands still at a wrong value for longer than 15 s, or moves by less than 0.2 K in 15 s, is believed. 0 °C for the first 20 s: the room 8.1 K short, the valve 80 % too closed; calculated offline 11 °C cost 5.3 K and 18 °C 1.9 K. 27 °C for 20 s in cooling: 1.8 K short.
  A reading that starts at 0 °C and creeps up by 0.19 K in 15 s: 4.1 K short, one that starts 3 K too low: 1.6 K (a reader's model of the block, not run on the PLC).
  The records L29k and L29l still name cases as "not covered" that are covered now (wrong once after 14 s; in heating away for 90 s): their wording is older than the repair, their numbers are of the present blocks.
  **A sensor that is not good within about 55 s of the start** is a sensor fault. Heating goes to 30 % and keeps its load: away for 90 s it is 0.3 K short, as a plain valve that is led the same way by hand (before: 1.2 K). **In cooling the load is lost** then, 1.1 K short, as after any sensor fault: the condensation guard lets go only a minute after the
  sensors are good, and the kept load of the cooling valve is held for 150 s after the start. **After a long stop it is the load of the last day**: 79 % from a day of 0 °C, started at 16 and 20 °C outdoors, takes
  the room 1.1 and 1.4 K beyond its set value (L29i); the plain PI beside it does the same. **The first start, from empty memory**, heats by the integral alone, without a step: from 15 to 20.8 °C in 66 min at 0 °C outdoors and
  57 min at 12 °C (L29i), 8 and 25 min later than a plain PI (calculated offline). A trend whose newest point is more than
  10 min old starts anew: its points carry no time of their own.

The floor of this example has its own unit (`FB_AHU`: `LibMotor` as fan, `LibPid` on the duct pressure). It is a stand-in: there is no other air handling unit in these examples. Its duct
pressure falls when the dampers open, so the total airflow is what that fan delivers.

## Bindings, and one more room

Each room is a named instance (`MAIN.Floor.CR103`) with its own input structure. A point comes from the model of the room, or from the source in `bind` in
`rooms.json`. The entry `ninth` has its temperature bound to `IO.CR109_T`, a variable for a fieldbus or a gateway: value, status, message counter.

A new room is one entry in `rooms.json`, `python3 gen.py`, build, load. Because every room has its name, all set values, forced modes, hand
positions and trends of the others stay (tested: `python3 gen.py ninth` adds the spare entry). For the same reason a changed default in `rooms.json` does not reach a
room that already runs; it is for new ones.

## The page

One pop-up, a user control, serves all rooms; it gets the room as a parameter. Which room is open is kept in the browser, so two stations do not steer each
other, and every button writes to the room it shows.

**Light and dark**: the button in the header. Both are views from the same drawing code with other colours, and the browser keeps the choice. The start
is dark. `STYLE` in `page.py` can also be 1 (grey, colour only for faults) or 2 (cards); those have no switch.

The colour of a room changes when it is more than 0.5 K below its heating or above its cooling set value: inside that band the valve is at work and the room
counts as comfortable. The header shows new alarms in full red; alarms that are acknowledged but still on in a red frame.

On the plan each cause has its own word (FORCED, BY HAND, INTERLOCK, GUARD, ROGUE, ALARM). A faulted value reads "fault". The marks in the ducts run while air flows.

## Time

No block reads a clock. Each pass gets 0.5 s of model time, and the program does as many as the time factor asks for (`MAIN.Clock.Warp`, 1 to 300). A
delay of 15 min is 15 min of the room at any speed, and nothing is shortened for a test.

## Tests

| Test | What | Checks | |
|---|---|---|---|
| R1 | unoccupied: settles on its own set values, no airflow | 7 | pass |
| R2 | somebody comes in: occupied, set values, airflow at the occupied minimum | 10 | pass |
| R3 | all seats taken: CO2 raises the airflow and is held between set value and limit | 4 | pass |
| R4 | heating, dead band, cooling, dead band, heating: never both valves open | 16 | pass |
| R5 | the last one leaves: occupied for 15 min more, then standby | 5 | pass |
| R6 | alarm CO2 high with its delay and hysteresis; alarm sensor fault | 10 | pass |
| V1 | a valve by hand: the other one is shut whoever asks for it, and the page says so | 13 | pass |
| V2 | back to automatic: shut at once without demand, never a step towards open | 5 | pass |
| V3 | temperature faulted: fault position after 5 s; a spike moves nothing; the way back | 12 | pass |
| V4 | first minute after a cold start: no fault position, no proportional step | 3 | pass |
| V5 | condensation guard: dew point against the chilled water, 60 s on and off, fails to the safe side, no wind-up | 20 | pass |
| Q1 | three times the seats for two hours: full airflow, CO2 alarm, never a sensor fault | 14 | pass |
| Q2 | a faulted CO2 or humidity sensor asks for a fixed airflow, not for all of it | 5 | pass |
| Q3 | cooling assist, humidity demand, and set values that would give no ramp | 9 | pass |
| Q4 | airflow alarm: only with the unit running for 5 min and pressure in the duct; rogue zone after 30 min | 12 | pass |
| M1 | forced mode: only 1, 2, 3; it ends after its time and does not come back; 0 hours = never | 18 | pass |
| M2 | offset of the set values, dead band of at least 1 K | 7 | pass |
| M3 | temperature alarm: not for an hour after a change of mode, then after 15 min | 3 | pass |
| S1 | every way a sensor can fail, for each of the three | 36 | pass |
| S2 | a value that stands still: nothing in standby, a warning after 8 h of occupied time, never a fault | 9 | pass |
| S3 | a dead link reads as bad, never as a plausible number | 15 | pass |
| S4 | the moisture of the room model stays when the room warms up | 3 | pass |
| N1 | a NaN, an infinity and 3E38 in every setting: the last good number comes back, the PLC runs | 4 | pass |
| K1 | a damper that reports 100.3 %, an airflow of -1 l/s with the damper shut and 100.3 %RH are good values | 6 | pass |
| K2 | a sensor that comes late after the start: valves shut, no alarm, nothing in the trend; one that never comes: fault after a minute | 10 | pass |
| K3 | a controller mode that the room does not have (cascade) counts as automatic | 3 | pass |
| K4 | guard still on after a humidity fault, dry air: no condensation alarm | 3 | pass |
| K5 | the same forced mode chosen again starts its 4 h again | 2 | pass |
| FL1 | two rooms in use: only they answer; averages, lows and highs; the same with one sensor faulted, and with all of them | 40 | pass |
| FL2 | schedule: opens at 7, closes at 18, the unit follows; a room in use at night gets air | 24 | pass |
| FL3 | pressure reset: down on an empty floor, up with full rooms, never more than a step of 4 Pa, frozen when it must be | 15 | pass |
| FL4 | a rogue zone does not drive the reset and is named; the air is what the unit delivers | 7 | pass |
| FL5 | colder supply air: the heating valves answer; the link to the unit lost | 7 | pass |
| FL6 | local time and calendar: daylight saving, first of a month, turn of the year, holidays, an empty list | 29 | pass |
| FL7 | alarm list: newest first, one acknowledgement for list and room, gone when over and acknowledged | 8 | pass |
| FL8 | a NaN, an infinity and 3E38 in every number of the floor: the PLC runs, the last good value comes back | 3 | pass |
| FL9 | no valid clock: the building stays as it was for a minute, then it counts as in use | 7 | pass |
| F10 | duct pressure lost while the unit runs: the reset stands still | 3 | pass |
| F11 | week and holidays are edited in a copy: nothing changes before Apply, and an entry that cannot be is refused | 5 | pass |
| F12 | acknowledge in the pass of a new alarm; an alarm before the clock is there gets its time later; a fan fault can be reset | 7 | pass |
| Z1 | limits that are possible but wrong, written into both valve controllers: open when wanted, shut in the dead band | 6 | pass |
| Z3 | no airflow signal is no 0 l/s; a lost pressure signal is no stopped unit; the first pass knows that the building is in use | 9 | pass |
| Z5 | trend: old points go after a long stop, stay after a short one, also with a dead sensor | 6 | pass |
| Z9 | a valve that the operator shut is not shown as held by the guard or the other valve | 7 | pass |
| Z11 | alarm list: no old time without a clock, no two lines with one number, the counter may start again | 5 | pass |
| A4d, A4dF | NaN, both infinities and 3E38 into what a room, the floor, the models and the clock remember | 5 | pass |
| L29 | a wrong reading inside the range, 3 and 10 K off, for 0.5 to 60 s, heating at two loads and cooling: 30 s later the valve is where it was, corrected by the P part of what the room has moved, within 4 to 12 % | 20 | pass |
| L29b, L29c | the same for hours beside two plain PI; what the wait of 120 s must not break | 18 | pass |
| L29d, L29e | heating and cooling let go by hand, the room reading or really standing 0.05 to 2 K beyond the set value, and after 100 % by hand; beside a second room on a plain PI controller, with a limit on both sides: too short, and too far beyond | 77 | pass |
| L29g, L29h | the same after 1 to 60 min at 100 % by hand, until the room stood beyond the set value of the other side | 32 | pass |
| L29f | the same after a sensor fault | 21 | pass |
| L29r, L29s | a restart of the program, imitated in the test rig (see below), with heating and with cooling at work, also with a wrong first reading; beside a second room that did not restart | 57 | pass |
| L29i | a start with the load of a colder day; a first start from empty memory | 4 | pass |
| L30 | inputs of the library's blocks that the room does not use, written once by a client: back in the next pass | 1 | pass |
| L29m, L29n | after a start a sensor that is wrong for 10 s or wrong once after 14 s, heating and cooling; away for 90 s, heating: at most 0.2 K shorter than a plain PI | 22 | pass |
| L29o | the wait after a start ends after 15 s with a quiet temperature, after 120 s with one that never stands still | 2 | pass |
| L29k, L29l | known weakness, its size: after a start a sensor that is wrong for 20 s, or in cooling away for 90 s; with the cases that are repaired beside them | 26 | pass |
| L31 | the temperature signal gone, out of range or no number for one call and for 2 s: the valve as the plain PI has it; for 10 s: a fault | 19 | pass |
| L31b | the running feedback of the fan missing in one call, beside a run without that | 3 | pass |
| L31c | the temperature signal missing for 10 s and 60 s: what it costs, beside a second room with a good signal | 20 | pass |
| F13 | the unit's pressure controller set to cascade by a client; one missing sample of its running feedback, pressure or link, also during the delay of the airflow alarm | 12 | pass |
| F14 | "Air requested, unit does not run": comes after 120 s also when single answers are missing on the way; a unit that does not answer at all is no stopped one | 11 | pass |
| S5 | one missing sample now and then: airflow alarm, rogue zone and link alarm still come; one good sample does not end a dead link | 9 | pass |
| G1, G4, GF | what a thrown-away number costs, and its sign on the page | 30 | pass |

**The starts in L29i, L29k to L29o, L29r and L29s are imitated, TwinCAT was not restarted for them**: the rig puts a room block that was never called in the place of the used one and gives it back the set values, the settings and the mode and last output of its two
valve controllers (`Warm` in `src/70_rigs.st`), or nothing for a first start from empty memory. The records do not say so. A real restart of TwinCAT is in `results-restart.txt` only, with a first reading of 0 °C in one room.

The room tests run on six copies of a room, the floor tests on three copies of the floor, at the same time and from a cold start. "Never both valves open" and the
largest step of a valve are latched in the PLC in every pass. K1 to K5 and FL9 to F12 came from a second agent that only read the blocks: they failed before the
repair (lab runs, no record shipped). FL8 stopped the PLC in its first run: the model read a set value before its check had run.

## Deviations, and what was not tested

- The alarm list is made in the program. TwinCAT's own event logger is not used, so there is no archive.
- While a temperature sensor is faulted, the trend goes on with the last good value.
- The amber line "a setting was out of range" does not say which one. A number thrown away in a memory gives no sign, only a setting does.
- No live sensor: the outside value of the ninth room came from a script over ADS.
- `MAIN.Clock.PASSES` and `RunTo` belong to the tests and the pictures: a client that writes `PASSES` stops the model time, and with it every room. On a real plant call each room once in a cycle with the task's cycle time as `TS`,
  outside the pass loop and without the models.
- **Known property of the library's controller, not repaired yet: the start without a bump takes its integral from one reading.** When a valve controller is let go (by hand to automatic, a sensor heals, demand after a pause), it sets
  the integral so that the output stays where it is, from the reading of that one call. A wrong reading of the usual size is softened by the sensor's filter (2 s), but not enough: measured here beside the same room, valve at 79 %, hand
  taken away while the temperature reads 10 K too low for 0.5 s: 51 % too closed after 30 s, more than 5 % off for 25 min in all, the last time 35 min after, room 1.1 K too cold. Too low for 2 s: 79 % too closed, 49 min in all, the last time 53 min after, 2.5 K too cold. Too high by 3 or 10 K: at most 1.6 % too open. (Lab run, no record
  shipped.) At a start of the program the room block waits until the temperature has been quiet for 15 s, which covers a wrong reading of 10 s (tested), not one that stands still for longer than 15 s (L29m, L29n; sizes above, L29k, L29l). A wrong reading at any other moment is gone within seconds (L29). The repair comes with the library.
- **Known property of the room block, not repaired yet: the start after a pause takes one reading.** When a changed set value brings demand for a valve that nobody asked for (somebody comes in: 19 to 21 °C), the valve starts with its P part,
  gain x (set value - temperature), worked out in `src/30_room.st` (`rTrk`) from the reading of that one pass; the library's controller then takes its integral from the next one, see above. Measured beside the same room without the wrong
  reading, 1 K of demand, wrong from that pass on, heating and cooling (lab run, no record shipped):

  | Wrong by | for 0.5 s | for 2 s or 10 s |
  |---|---|---|
  | 3 K, looks like more demand | valve 4 % too open, never more than 5 %; room 0.1 K beyond its set value | 15 to 16 % too closed, more than 5 % for 7 to 10 min; 0.3 to 0.4 K short |
  | 3 K, looks like no demand | 4 % too closed, never more than 5 %; 0.1 K short | 15 to 16 % too open, 7 to 10 min; 0.3 to 0.4 K beyond |
  | 10 K, looks like more demand | 15 % too open, 7 to 9 min; 0.3 to 0.4 K beyond | 44 to 47 % too closed, 22 to 36 min; 1.1 to 1.2 K short |
  | 10 K, looks like no demand | 8 to 9 % too closed, 4 to 6 min; 0.2 K short | 8 to 11 % too closed, 4 to 5 min; 0.2 to 0.3 K short: the valve starts from 0 |

  In the first three rows the direction turns with the duration: a wrong reading of one pass sets only the step, a longer one also the integral.
  To be repaired together with the library's start.
- Not tested: real hardware, real power loss, a change of the time zone while running, two operator stations at the same time, all number boxes of the page.
