# pumpstn: wastewater pumping stations, three in a chain

A sewage pumping station with three submersible pumps, two with a frequency converter and one fixed speed, written once and used three times:
Station 1 pumps into the wet well of Station 2, that one into Station 3, that one to the treatment plant. Every station has a plant model, so all
of it runs without hardware, up to 300 times faster than real time. The pumps, level measurements and level controllers are built from
the device library [devlib](../devlib/README.md). The task was a written specification; [PROMPT.md](PROMPT.md) says it in a user's words.

**Proven** on build 4026.29 (as the engineering says it; ADS gives the records only 3.1.4026), on the user-mode runtime with the plant model: 65 of 65 tests (`results.txt`, `results/`), 4 of 4 with
full cycles (`results-slow.txt`; the first one only names the program), a TwinCAT restart
(`results-restart.txt`), and the pages operated with the mouse by script (`results-page.txt`). No I/O modules, no real plant, no telemetry over a
real network.

**Known fault, not repaired yet: a false "transmitter frozen" after a short run of a second pump.** The check remembers any change of the pumped flow since the level last moved (`rMin`, `rMax` in `FB_LTCHECK`), also one that is over. When one pump runs on at full speed, a second one
starts and trips within seconds, and the inflow then equals the flow of the first pump so closely that the level stays within 5 mm for 10 min, a good transmitter is called frozen about 10 min after the trip, and the station runs on its floats until a reset. Found by reading and worked out
offline, not run in the PLC. With one pump alone it does not happen: every stop starts the 10 min again.

**Known fault, not repaired yet: one missing running feedback of a converter pump.** The station takes "a converter pump runs" from the running feedback alone (`aRun` in `src/30_station.st`). When it is missing for a single call while
the level controller is at work, `Phase` goes to 0, the controller tracks the lowest speed and loses its integral, and the return of the feedback counts as a start: full speed for 60 s. Measured in the PLC beside a second station
alike, 28 l/s into Station 1, one pump running at 89.6 %: missing for 0.1 s or for 2 s, speed 10.4 % off, more than 1 % off for 470 to 480 s, level 0.09 m off. (Lab run, no record shipped.) Before you copy this: let the
feedback be missing for as long as the motor block allows (`FbLoss`, 1 s) before the station believes it.

**Known property of the library's controller, not repaired yet: one reading decides at two moments.** (1) After the start phase the level controller is let go and sets its integral from the level of that one call. (2) When the level
transmitter fails, the controller holds the output of the last call before (`BadAct` 0), also if a wild reading just before the fault has moved it. The level goes through a filter of 2 s, which softens a single wrong reading. By reading the
program, not measured in this station; numbers of the controller alone are in [devlib](../devlib/README.md), "The way from Manual to Auto".

![Station 1](img/station1.png)

| Network, Station 1 without data | Pump faceplate, one for all nine |
|---|---|
| ![network](img/network-alarm.png) | ![faceplate](img/station1-trip.png) |

The pages start dark. **Light mode / Dark mode** in the header changes the look; the browser keeps the choice, values and layout are the same.

| Station 1, light | Faceplate, light | Network, light |
|---|---|---|
| ![light](img/station1-light.png) | ![faceplate light](img/faceplate-light.png) | ![network light](img/network-light.png) |

Three styles were drawn for the choice; 3 is in use, 1 is the light mode, and `STYLE` and `LIGHT` in `page.py` select others:

![three styles](img/styles.png)

More: [KPI](img/kpi.png), [trends](img/trends.png) ([light](img/trends-light.png)), [alarms](img/alarms.png), [network in normal running](img/network.png),
[Pump02 of Station 1](img/faceplate-s1-pump02.png), [Pump03 of Station 2](img/faceplate-s2-pump03.png).

**Known fault, not repaired: a level set value typed during tariff hours is lost.** While the tariff works (`TariffOn`, off by default, and a dear or a cheap hour runs) the level controller takes its set value from the tariff. The station page still lets you type "Set value" (`LIC.OpSp`) and shows what you typed, but it is not used,
and when the hour ends the station writes back the value from before (`rSpOwn` in `src/30_station.st`). The page does not say so. In the example since its first version; found by reading on 2026-12-31, not tried in the PLC. Until it is repaired: type the set value while no tariff hour runs, or look at it again afterwards.

## Files

| File | What |
|---|---|
| `stations.json` | every number: levels, delays, limits, prices, and one entry for each station |
| `gen.py` | writes `src/05_data.st` (the numbers as constants) and `src/60_main.st` (the stations in their chain), and into it checksums of the sources and of the device library (`MAIN.Source`): every test record names the program it ran on |
| `src/10_basics.st` | time base, field signals, delays, histories, totals |
| `src/20_pump.st`, `src/seq_rag.json` | the pump unit around `LibMotor`; anti-ragging as a sequential function chart (SFC) |
| `src/30_station.st`, `src/seq_power.json`, `src/seq_pumpdown.json` | the station; float backup, transmitter check, inflow, capacity, overflow, tariff; supply and pump-down as SFC |
| `src/40_plant.st`, `src/50_alarms.st` | plant model with switches for faults, telemetry; alarm texts and list |
| `src/70_rigs.st` | **tests only**: a recorder, and six separate copies of Station 1 |
| `station_tests.py`, `results.py` | the tests, about 4 min; one result file for each |
| `slow_tests.py` | writes and buttons in the middle of a pass, a long overflow; about 2 min |
| `restart_1.py`, `restart_2.py` | before and after a restart of TwinCAT |
| `page.py`, `page*.steps` | all pages, and their tests by mouse |

## Build and test

```bash
T=../../scripts/tc.sh                             # the library first: ../devlib/README.md
python3 gen.py
$T start && $T new pumpstn && $T lib-use DevLib 1.0 Examples && $T cycle 20 && $T sources . && $T build && $T load <AMS NetId>
$T test <AMS NetId> station_tests.py > out.txt; python3 results.py out.txt > results.txt
$T test <AMS NetId> slow_tests.py > results-slow.txt      # not at the same time as station_tests.py: it fills the cycles
$T test <AMS NetId> restart_1.py; $T run 'TcAttach; $sm.StartRestartTwinCAT(); Start-Sleep 10'; $T test <AMS NetId> restart_2.py
$T hmi page.py <AMS NetId> && $T ads <AMS NetId> write MAIN.Clock.Warp=60
$T hmi-shot img/end1.png 1600x900 page.steps      # then page2.steps, page3.steps, page4.steps, page5.steps (types into every number box)
```

## One time for everything

No block reads a clock. Each call gets the model time that has passed (`TS`, 0.1 to 1 s; a smaller `Clock.STEP` counts as 0.1), and the program calls all stations as often in a cycle as
the time factor asks for (`MAIN.Clock.Warp`, 1 to 600). So a delay of 15 minutes is 15 minutes of the plant at any speed, and nothing is shortened
for a test. A test moves the time itself (`Clock.STEP`, `Clock.RunTo`): the plant runs as fast as it can to that moment and stands still there.
After a cold start by hand (`MAIN.Cold`) the plant waits for a test as well: write `MAIN.Clock.STEP=0` and it runs again.
Seven days of Station 1 take about 70 s beside the other tests.
**For a real plant take the clock's test inputs out** (`STEP`, `RunTo`, `PASSES`, `Warp`, `MAIN.Cold`, the buttons x1 to x300 in the page header): what they can do stands in the
table of the worst cases below.

## How a station decides

**How many pumps** (levels from the floor of the well): one from 1.20 m; two from 1.50 m, when the first has run 60 s at full speed; three from 1.80 m;
none below 0.60 m. Starts are 10 s apart, stops 5 s. The duty goes to the next available pump at every start, or to the one with the fewest hours.

**Speed**: 100 % for 60 s after a start, then a PI controller holds 0.90 m between the lowest speed and 100 %. The lowest speed is worked out: 0.7 m/s in
the rising main keeps it clean, that needs 22 l/s at Station 1, one pump gives that at 82 %, plus 2 % margin. Beside a fixed-speed pump the
converter pumps run at 100 %: at a lower speed their head is too small and they would turn without any flow.

**What goes before the level**, strongest first:

1. Low float (0.30 m) down: every pump stops, in every mode, also in Man.
2. No supply: stop. Supply back or generator ready: 60 s stable, then one pump every 30 s, on the generator at most `gen_max_pumps`.
3. Float backup: high float (2.30 m) lifted: one pump at 100 %, a second after 120 s, until the low float is down, or the stop level if the transmitter saw the high level too. If the high
   float hangs lifted, the next run waits 180 s after the low float.
4. Storm: all pumps run, the level is above 1.80 m and still rises for 5 min: all at 100 %, until below 1.50 m.
5. Hold: the station downstream reports high level: start at 1.80 m, one pump, lowest speed. It ends at the own 2.10 m, or when the data are older
   than 5 min.
6. Daily pump-down at 03:00 to 0.35 m, at most 180 s. If it cannot run within an hour, it is dropped.

**Flow meter fault**: bad status, or it reads little while the well falls faster than that or the pressure in the main shows a flow. Then there is no search for blocked pumps and no capacity.

**Transmitter fault** (then the float backup does the work): signal below 3.6 or above 21 mA for 10 s; frozen; high float lifted at a reading below 2.0 m; low
float down at a reading above the stop level.

**A pump** adds to `LibMotor`: thermal trip with automatic reset after 15 min and a lockout at the third in 24 h; dry run from the current or
the low float, retry after 10 min, fault at the third; anti-ragging (stop, 15 s rest, 10 s reverse, stop, 60 s flush) and the fault "blocked" when three
cycles in 30 min did not help; minimum run 120 s, rest 180 s, 10 starts in an hour. Above the high level or on the float backup the rest and the
start limit do not count.

**After a restart of TwinCAT**: set values, modes, counters, totals, baselines, histories and lockouts are back. A pump in Man stands. A thermal contact that is open in the very first pass is no new trip: it was counted before the restart.
A restart with the mains present does **not** wait the 60 s and 30 s of point 2, and every pump counts as rested: a restart of the program alone should not hold a station. So after a power failure that
stopped the controller too, the pumps of a full well start 10 s apart. Give the controller a battery supply, as is usual, or let the chart `SEQ_Power` begin in the step `Stabilise`.

## No NaN stops a station

A comparison with a NaN stops the whole PLC on TwinCAT, and any ADS client can write one: into a signal, a set value or the inside of a block. All three are checked by their bits
before anything is compared. NaN, infinity and what is outside the range a variable can rightly have goes.

| What was spoiled | Goes on from | Cost |
|---|---|---|
| signal, set value, operator's level | the last good number | none; **alarm 37** "No number in a signal or set value" for a minute, or as long as it lasts |
| flow signal | 0 with bad status | the flow meter alarm |
| speed reference of a pump | what the converter got last, else its feedback | none |
| totals, baselines of the capacity, overflow record and log | a second copy, retained as well | none |
| one capacity measurement | the mean of the last ones | that measurement |
| history of starts and trips | the next newer entry, the newest counts as now | a pump may have to wait; never a start too many |
| hours since the flush | due | one flush early |
| any delay | 0 | late by its length |
| window of the inflow estimate, capacity measurement in progress | the sample before; dropped | a value a little off for some minutes; one measurement |

## Three faults that only the chain showed

Station 1 alone passed all its tests. After a fast day with three stations the KPI page showed them:

| Seen | Cause | Now |
|---|---|---|
| capacity of Station 3 at 28 to 58 %, with an alarm, all pumps healthy | the volume method takes the inflow as steady for three minutes; downstream the pumps of the station above switch in that time | the flow meter measures; the volume method stays as a check of the meter |
| "transmitter frozen" in the storm, then hours on the float backup | the level stands still by nature when inflow and pumped flow are equal | frozen only if the pumped flow changed by more than 10 % and the level did not |
| dry run of a healthy pump | a converter pump at 84 % beside the fixed pump gave no flow, so its current fell | 100 % beside a fixed pump |

Test N4 runs five dry days of the chain and wants no alarm at any time.

## Twelve faults that a second reader found

After 23 tests had passed, a second agent read the blocks without running them. It found twelve faults. The numbers of the blocks as they were before are from runs in the lab; no record of them is shipped. Each fault has a repair, and all but the clock
and the overflow log have a test of their own that failed before it, or, for the NaN, would have stopped the PLC. The worst:

| Fault | Now | Test |
|---|---|---|
| Man pressed in the reverse run of a cleaning: the pump ran on in reverse, at 100 %, without end | it stops; the next start is forwards | X5 |
| high float hangs: 208 starts in an hour, past the start limit | 16 | S11 |
| flow meter reads 0: healthy pumps cleaned 19 times in 4 h, one locked as blocked | alarm for the meter, pumps go on | X6 |
| voltage lost at the pumps only: no alarm, then three starts in the same second | alarm, 60 s wait, 30 s apart | X9 |
| one pump allowed on the generator, three could run by hand | hand operation counts | X10 |
| broken wire of the low float: all pumps stand, no call-out | alarm of priority 1 after 8 s | X14 |

The others: false dry run beside a pump in Man or during a hold (X7, X8), a cleaning that never ends (X11), a NaN in a signal or set value (X12), a place
kept for a pump that rests (X13), a pump-down that ends at once (X15), clock and overflow lost in a restart (`restart_2.py`).

## Faults of the same station on another controller

The same task was solved on another make of PLC, and its readers found faults there. Each was tried here with a test (Y2 to Y19, `restart_1.py` and
`restart_2.py`). These were present (the column "Before" is from runs in the lab before the repair; no record of them is shipped):

| Fault | Before | Now | Test |
|---|---|---|---|
| the flow meter fails while the level stands still (inflow = pumped flow) | "transmitter frozen", station on the float backup | alarm of the meter; the pressure in the main shows that water flows | Y4 |
| generator with a place for one pump: a pump runs out its minimum time, the level rises again | a second pump starts | the running pump is taken again | Y5 |
| the same: starts by hand in one moment | 3 pumps | 1 | Y5 |
| the filter time of the transmitter set to −1 s | the whole PLC stopped: the inflow estimate divided by 0 | a negative time counts as 0 | Y7 |
| a whole number that ends in an array index, written by a client | the whole PLC stopped (place of the newest level sample at −32768) | every such number is put back into its range | Y16 |
| voltage dip of 1 s, the drives are ready some seconds later | a fault on every pump and the call-out "no pump available" | the pumps wait; a drive is a fault after 15 s without its contact, after a loss of voltage 30 s more | Y8 |
| the same dip, and no signal tells of it | "feedback lost" on every pump, latched | two pumps that lose their feedback together are a loss of voltage; one alone is its own fault | Y8 |
| the low float never comes down | after a high float the pumps ran down to 0.25 m, three dry runs each, all locked | the backup ends at the stop level | Y10 |
| the same with a dead transmitter | all three pumps ran dry one after the other | the first dry run ends the emptying | Y10 |
| transmitter dead and the wire of the low float broken | no pump, no call-out until the high float | call-out after 30 min | Y10 |
| a running feedback hangs, and that pump is in Man, on the generator | it kept the only place: 194 m³ of overflow in 3 h | a feedback without a command and without motor current does not count | Y12 |
| a welded contactor on the generator with one place | a second pump started beside it | with current it does count | Y17 |
| a pump whose starts pull the voltage down, 6 h at 40 l/s | 60 starts, 1.3 m³ over the weir, no alarm: the guard for dips hid the cause | two losses of voltage in a row within 30 s of the same pump's start: it is kept out with fault 14 and alarm, never more than one pump; 17 starts, no overflow | Y18 |
| the main shut and the well full | the current was little, so all three pumps locked as dry and stayed locked when the valve was open again | with the high float lifted little current does not count as a dry run: the pump gives its place to one that rests, and the last one runs on. So a pump that has lost its impeller does not keep the only place on the generator | Y19 |

Not present: a blocked pump, the start limit and a motor trip over a restart; high float hanging with a dead transmitter (Y2); the way back to the mains with a hanging
feedback (Y6); totals after 30 000 hours (Y9); speed after "Man" in the reverse run (X5); the backup hours after a storm (Y13); a transmitter that was dead while pumps ran and comes back at the same reading (Y15); a dead or frozen transmitter together with a low float that never comes down, a day long (Y19); an automatic reset by the restart itself (`restart_2.py`); the low float takes back every
request in the same pass (Y14).

**A client can write in the middle of a cycle**, after the check of a number and before its use. For what an operator sets (`Set_`, `OpSpd`, `MaxStarts`, the modes, `OpSp`, `OpOut`) that is closed: each value is read once in a pass
into a temporary copy that no client reaches, and checked; what is in force is kept in a variable of the program. It is written back only when the program changed it. 8601 writes of no number and of numbers outside every row, into these values while 394 801 passes
were worked out in 45 s, did not stop the PLC (M1). It is **not** closed for the inputs, the outputs and the memory inside the blocks, the values in force among them: they are checked at the head of a pass, and a NaN written between that check and
the use stops the PLC, and so does a 0 where the block divides. F22 writes every number, 0 and −1 among the values, but between the passes. Let clients write set values and buttons only.

- **Inputs of the library blocks that the station does not use** are set in every call all the same. An input that a call leaves out keeps what a client writes into it, for good. Before, one write of `LocRem := FALSE` put a running pump into Local:
  it ran on with the low float down. `Sim := TRUE` or `Perm4 := FALSE`: the pump stood, the station kept it as its duty pump without an alarm, and 38 m³ went over the weir in 3 h with healthy pumps at rest (lab run, no record shipped). The transmitter and the
  controller had such inputs too. Now each of the 31 inputs is back in the next pass, on a running and on a resting pump (L30). The data of a station (`Par`) come from the constants in every pass as well (L30c).
- **Buttons**: each is taken at the head of a pass and cleared only when it was seen. Before, one that was pressed while the pass ran could be wiped away (21 of 1932 in a lab run, no record shipped). Now none of 1932, and none of 233 stops of a pump in Man (M3, 200 passes in a cycle).
  The button "acknowledge all" of the alarm list has the same lines, but no test that presses it in the middle of a pass.
- **Charts** (SFC): on this build the step flags have no ADS symbols, so a client cannot park a chart or make two steps active. The outputs of a chart are variables that a client can write. They were set only at the start of a step: one write of 0 into the number of pumps that the
  supply allows, and the pumps stood until the next failure of the mains. Now each step sets them in every pass (Y20), and which supply is in use is told by the step itself, not by a variable that the chart reads back (L30b).

**What a client with access to the inside of the blocks can still do**, worst case. Read from the program; only the rows with a test were tried.

| Value | Worst case |
|---|---|
| latches of the transmitter check, its memory of the flow, its delays | a false "transmitter frozen" or contradiction: the station runs on the float backup until its reset |
| memory of the flow meter check | a false alarm of the meter; until it is over no search for blocked pumps and no capacity |
| latches of a pump: lockout, blocked, dry run, kept out | written TRUE: that pump stands until its reset, all three: no pump. Written FALSE: it is back without a reset |
| history of starts, trips and cleanings | written old: starts past the limit, the lockout comes late; written 0: a pump waits up to an hour |
| time in the step of a chart | supply: the 60 s or the 30 s between two pumps are cut short, or start again; pump-down: it ends, or lasts up to 180 s longer; cleaning: the step only gets longer (L30b) |
| outputs of a chart, and outputs of a pump that the station reads in the next pass (`Avail`, `Ready`, `DryStop`, `Busy`, `StartLim`) | wrong for a pass; a pump may stop or start for it, and then rests 180 s (Y20). The number of the step of a pump-down, in its first seconds: that pump-down ends as "broken off" |
| any delay | that alarm or change comes at once, or one delay later; written again and again: never |
| baseline and last measurements of the capacity | a false capacity warning, or none, until the baseline is made new in Off |
| totals, energy, running hours, overflow log | a number inside the range is taken: the report is wrong for good |
| clock and day of the model | the daily pump-down, the totals of the day and the tariff come at the wrong time |
| test inputs of the clock (`STEP`, `RunTo`, `PASSES`, `Warp`), `MAIN.Cold` | **`STEP` above 0 with `RunTo` behind the model time: no station is worked out any more, every pump keeps its last command, no low float, no dry run protection**, until it is 0 again. `Warp` 600: every delay, rest time and the limit of starts pass 600 times faster. `Cold`: everything as after the first download. Not for a real plant |
| data of the plant model (`Well1.Par`) | the model pumps wrongly; it has no part in a real plant |
| inside the library blocks | see the table in [devlib](../devlib/README.md) |

One limit: a transmitter frozen at a low reading is found by the high float within 5 s, but only if the float stays up for 2 s, which is the time given to a splash. A pump that
starts at once can take the level away sooner. Then the frozen check or the low float finds it, up to 15 min later; the float backup pumps all that time.

## Tests

All in model time, each with its measured values in `results/<test>.json`.

| Test | What | Measured |
|---|---|---|
| P1 | start and stop levels, lowest speed | 1.20 and 0.60 m within 6 mm, never below 84.0 % |
| P2 | rag that stays | 3 cycles, blocked, next pump after 12 s |
| P3 | thermal trips, seal leak | reset by itself after 901 s, lockout at the third; seal: warning only |
| S1, S2, S3 | assist pump, order of the pumps, start limit | duty 1.21 m, assist 1.50 m; 1-2-3; the 4th start waits until 2.11 m |
| S4, S11, X3 | transmitter 3 mA, frozen, contradiction | found after 12 s, 610 s, 2 s; level stays between 0.30 and 2.31 m |
| S5 | storm with overflow | 40.9 m³ logged, 40.9 m³ true |
| S6 | inflow estimate, midnight totals | always within 10 % or 0.5 l/s |
| S7 | pump at 80 % of its flow | warning at its 8th start, no cleaning |
| S8, S9 | mains failure, pump-down | first pump on the generator after 123 s, on the mains after 65 s; pump-down to 0.345 m in 158 s |
| S10 | seven days | 5 flushes of the main, 0.096 kWh/m³ |
| N1, N2, N3, N4 | link cut, station downstream full, storm in the chain, five dry days | control unchanged; start at 1.81 m; volumes agree within 0.1 % |
| X1, X2, X4 | dry run, hand operation, converter beside fixed pump | as described above |
| X5 to X15 | the faults of the second reader | see there |
| Y2 to Y19 | the faults from the other controller | see there |
| Y20 | one write into each output of a chart, on the mains and on the generator with one place | right again two passes later |
| L30 | 31 inputs of the library blocks, each written once with a wrong value, on a resting and on a running pump; then the low float, 3 h at 40 l/s, 2 h at 20 l/s | all back in the next pass; the pump stops at the low float; highest level 1.50 m, no overflow |
| L30b, L30c | the supply in use, time and number of a step, 1 ms as the length of a pass; data of a station | the sequence goes on; a pass is 0.1 s; the generator gets one pump |
| E1 | tariff | see below |
| A4d, A4dW, A4dC | NaN, both infinities and 3E38 into 144 variables that a station remembers (A4d), 19 of its plant model (A4dW) and those of the clock, the telemetry and the alarm list (A4dC) | the PLC runs on; no pump stops or starts, the speed moves by less than 3 % |
| M1 (`slow_tests.py`) | no number, 1E30, −5 and 99 into the operator's numbers, modes that do not exist, no number into the test switches, in the middle of the passes, 200 passes in a cycle | the PLC runs on, every set value comes back, all pumps available |
| M3 (`slow_tests.py`) | six buttons of a station and its pumps, and Stop in Man, pressed at any moment, 200 passes in a cycle | 1932 presses and 233 stops, none lost |
| M2 (`slow_tests.py`) | an overflow of 3.5 days in passes of 0.1 s | duration right to 0.1 s, volume to 0.01 % |
| F22, F22b to F22f | every number of a station, its plant model, clock and recorder that a client can write (2206, of long rows the ends and the middle), each with values that are none, huge or outside every row: 9998 writes between the passes | the PLC runs on; no fault found that Y16 had not shown |
| G2, G4 | what a thrown-away number costs; its sign | see "No NaN"; alarm 37 for a minute, or as long as it lasts |

**The tariff** (`TariffOn`, off by default) starts later and holds a higher level in hours above 1.5 times the median price, for 2 h at most, and a lower
level in cheap hours. It works as asked and saves **0.6 %** of the cost per m³: the well holds some minutes of inflow, a dear period lasts three hours. The energy used in dear
hours did not fall. With these wells it is not worth using.

## Add a station or a pump

- A station: one entry in `stations.json`, with `downstream`; then `gen.py`, `sources`, `build`, `load`, `hmi`. Its instance, plant model, telemetry,
  alarms and pages follow. The network page has room for four tiles or so. Three stations were built, a fourth was not tried.
- Converter or fixed speed: `vsd` of the pump in the same file. A fourth pump in a station means changes in `FB_STATION`.

## Deviations from the specification, and decisions

- `LibMotor` has no speed and the library no totaliser: `FB_PUMP` adds the speed, `FB_TOTAL` counts.
- Telemetry is a block inside one controller with a switch for the link (on change, 60 s heartbeat, stale after 180 s). No MQTT, no network.
- The float backup does read the transmitter, where the specification says it must not: it starts from the high float alone, but ends at the stop level when the transmitter saw the high level too. Otherwise a low float that never comes down lets the pumps run dry (Y10).
- Capacity comes from the flow meter, not from the level (above).
- Trends show real time: 24 h of the plant are 24 min at x60. A red vertical line in a trend is the control's mark for samples without a value: the HMI server
  got an error instead of a number, as at a download or a restart of TwinCAT. `img/trends.png` is one day without a fault and has none. A capacity trend over 30 days was not made, only the same 24 min.
- A clogged pump is found only while it runs alone: with two pumps the common flow does not say which one is weak.
- The level may pass the low float by some millimetres before the pump stands (0.298 m measured).
- The light pages are own views (`...Light`) from the same drawing code, so a change in `page.py` reaches both.
- The pages of all stations use one block of drawing code, and the pump faceplate is one user control. Each browser chooses its own pump.
- Alarms are an own list in the PLC, not TwinCAT's event logger. "Acknowledge all" on the page of a station acknowledges those of every station. The strip on the network page shows the first three lines and says when there are more.
- The clock is the model's. After a restart it goes on where it stood. A real plant must set `Clock.Tm.Clk` and `Day` from the controller's clock: not built.
- A flow meter that reads 0 with a good status is found while the well falls. With an inflow near the capacity of a pump it is not, and pumps can then still be
  cleaned and locked for nothing. Wire the status of the meter.

## Not tested

Real hardware, drives and floats; real power loss (only a restart of TwinCAT); a telemetry network; users
and logins; more than one browser at a time. The plant model is for teaching and is not calibrated. The page can write to the model's fault switches: bench use only.
