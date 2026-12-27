# Bottling line with PackML states, line balancing and OEE

Filler, capper, labeller and case packer with an accumulating conveyor before each, for TwinCAT 3. Every machine is the same block: the 17 PackML states as a
sequential function chart (SFC), three unit modes, PackTags, stop reasons, counters and OEE. A line control starts, balances, empties and changes over the line.
The conveyor plant is simulated; no I/O modules. The drives are the motor block of the device library [devlib](../devlib/README.md). The task was a written
specification; [PROMPT.md](PROMPT.md) says it in a user's words.

**Proven** on build 4026.29, on the user-mode runtime with a plant model: 40 of 40 tests (`results.txt`, `results/`), 4 of 4 with full cycles (`results-slow.txt`; the first only names the program), a restart of TwinCAT in four
situations (`results-restart.txt`), the pages operated with the mouse and by typing (`results-page.txt`). Every record names the checksums of the sources it was made with. No I/O modules, no real line.

![Line overview](img/overview.png)

| The pop-up that all machines share | OEE |
|---|---|
| ![pop-up](img/popup-filler-held.png) | ![OEE](img/oee.png) |

The pages start dark; **Light mode** in the header changes the look and the browser keeps the choice. Three looks of the line are drawn one above the other on the
page Styles ([dark](img/styles.png), [light](img/styles-light.png)); `STYLE` in `page.py` selects one, 1 is in use.
More: [the line around a held machine](img/faults.png), [emergency stop](img/emergency-stop.png), [another machine's pop-up](img/popup-labeller-idle.png),
[shift report](img/shift.png), [events](img/events.png), [light](img/overview-light.png), [OEE, light](img/oee-light.png).

## Files

| File | What |
|---|---|
| `machines.json`, `line.json`, `products.json` | the numbers: machines, conveyors and times, formats |
| `src/seq_packml.json`, `src/seq_line.json` | the two charts, turned into SFC by the skill: the 17 states; the line |
| `gen.py`, `gen/50_line.st` | check the numbers, read the table of allowed commands out of the chart, write `src/05_data.st` and `src/50_line.st` |
| `src/15_types.st` | PackTags, records, texts |
| `src/20_oee.st` | the OEE account of a machine or of the line, times by stop reason, hours |
| `src/25_kinds.st` | what is different: fill, cap, label, pack |
| `src/30_machine.st` | **the machine**, one type |
| `src/40_plant.st` | plant model with random and injected faults; the crew that repairs in long runs |
| `src/45_shift.st`, `src/65_view.st` | calendar of the shifts; lines for the pages |
| `src/80_rigs.st` | **tests only**: four separate copies of line and plant. The test pins (`Alone`, `aLoose`, `aHold`, `aSC`, `aDeaf` of the line) count there only: `MAIN` sets `Rig` to FALSE in every call |
| `line_tests.py`, `slow_tests.py`, `restart_tests.py`, `results.py` | the tests, writes into the middle of a pass, power loss, result files |
| `results-before.txt` | the tests X11 to X21 and M4 on the blocks before the repairs they belong to: what failed there |
| `page.py`, `page_face.py`, `*.steps`, `prep_pages.py` | the pages and their tests |

## Build and test

```bash
T=../../scripts/tc.sh                       # the library first: ../devlib/README.md
python3 gen.py
$T start && $T new packml && $T lib-use DevLib 1.0 Examples && $T lib-use Tc2_Utilities '*' 'Beckhoff Automation GmbH'
$T sources . && $T build && $T load <AMS NetId>
$T test <AMS NetId> line_tests.py > out.txt; python3 results.py out.txt > results.txt
$T test <AMS NetId> slow_tests.py                 # not at the same time as line_tests.py
python3 restart_tests.py > one.py                 # one file goes to the TwinCAT machine
$T test <AMS NetId> one.py; $T run 'TcAttach; $sm.StartRestartTwinCAT(); Start-Sleep 10'; $T test <AMS NetId> one.py
$T hmi page.py <AMS NetId>
$T ads <AMS NetId> write MAIN.Cold=True; $T hmi-shot img/end.png 1600x900 page.steps      # modes.steps and styles.steps likewise
$T test <AMS NetId> prep_pages.py; $T hmi-shot img/end.png 1600x900 pages.steps
```

## The machine

**States.** Table as built; "Stop" and "Abort" where marked, every other command only where listed. Anything else is refused, logged and shown with the reason.

| No | State | Stop | Abort | Command | Ends by itself after |
|---|---|---|---|---|---|
| 2 | Stopped | - | yes | Reset: Resetting | |
| 15 | Resetting | yes | yes | | 2 s and the format is ready: Idle |
| 4 | Idle | yes | yes | Start: Starting | |
| 3 | Starting | yes | yes | | 3 s: Execute |
| 6 | Execute | yes | yes | Hold: Holding; Suspend: Suspending | run-out done: Completing |
| 16 | Completing | yes | yes | | 2 s: Complete |
| 17 | Complete | yes | yes | Reset: Resetting | |
| 10 | Holding | yes | yes | | 2 s: Held |
| 11 | Held | yes | yes | Unhold: Unholding | |
| 12 | Unholding | yes | yes | | 2 s: Execute |
| 13 | Suspending | yes | yes | | 1 s: Suspended |
| 5 | Suspended | yes | yes | Unsuspend: Unsuspending | |
| 14 | Unsuspending | yes | yes | | 2 s: Execute |
| 7 | Stopping | - | yes | | 3 s: Stopped |
| 8 | Aborting | - | - | | 1 s: Aborted |
| 9 | Aborted | - | - | Clear: Clearing | |
| 1 | Clearing | - | yes | | 2 s: Stopped |

Three commands are also refused for a cause, not for the state: Unhold while the fault or the empty reel is still there, Reset in Manual, Clear while the emergency
stop is pressed.

- **Commands** come from the page, over the PackTags (`Command.CntrlCmd` with `CmdChangeRequest`), from the line and from the machine's own logic. The most careful one
  wins: Abort, Stop, Hold, then the rest.
- **Suspended** is entered and left by the machine: 2 bottles or fewer on the infeed for 3 s, or the outfeed above 95 % for 2 s; back above 10 % and below 70 %.
- **Held** needs a person: 5 short fills, 3 bad torques or 5 vision rejects in a row, reel empty, jam (no bottle for 3 s with bottles waiting), drive fault.
- **What stops a machine takes the run command away at the drive**, in the same pass and in every state that has one (Starting, Execute, Unholding, Unsuspending, Completing); the state chart follows. So the motor stands even when the chart does not move on:
  test X15 holds each of the four acting ones and raises each alarm.
  **The emergency stop is the first of them**: it takes the run command away and is kept until the machine is in a state without one, so a button that is pressed only for a moment starts no motor when it is let go. A jog ends for good. The Abort of the chart comes with it.
  **It takes the stop reason too**, also from a machine that is Held by a fault: the alarm of the fault stays in the list, but the stop reason and the time in the OEE go to "Emergency stop" until the next Execute.
  Test X20: the chart of a machine takes no command at all (test pin), the button is pressed for 1 s, in each of the five states with a run command and while jogging: the motor is off within 0.1 s and stays off.
  The infeed is shut in an acting state, so a jam cannot be told from waiting there: it takes the length of that state longer (6 s in Starting, 5 s in the others), and what has counted goes along into Execute.
  A jam that is there before the start stops the motor after 4.0 s, after an Unhold or Unsuspend after 3.1 s; in Execute after 3.0 s.
- **An acting state has a time limit**: its own time and 5 s more (`acting_more_s`). Then the machine stops itself, alarm 18, and the alarm stays in Stopped until Reset. Resetting has no limit, it waits for the format. Clearing, Stopping and Aborting give the alarm only: the motor is off there and no Stop is possible.
  A state that is held with bottles waiting is called a jam, for that comes first.
  Holding and Suspending wait until the drive stands. **A drive that coasts longer than the limit** (7 s in Holding, 6 s in Suspending) turns an operator's Hold or the Suspend of a blocked machine into Stopped with alarm 18: set `acting_more_s` above the slowest coast-down of the line. The drives of the model stand after about 1 s, so no test shows it.
- **Modes** change in Stopped or Aborted. Maintenance: no coupling to the line, at most 30 % of the design speed, nothing counts for the OEE. Manual: jog while the
  button is held, 10 s at most.
- **A signal that is wrong for a moment** is no reason to act. Signals of a machine that read 0 for one pass of 0.1 s wake no waiting machine, give no count warning and do not set the time of the jam alarm back (X11 to X13); a level that reads too high for one pass wakes no
  starved machine (X16). The ways out of "blocked" and "starved" take 1 s, a count must be wrong for 2 s, and gaps below 1 s only stop the time of the jam alarm. **From 1 s on it is no gap any more**: without its running feedback for 1 s the drive is at fault (Held, reason 15), and a blocked machine wakes.
  **Two signals do act on one pass, on purpose**: the motor protection (Held, reason 15) and the emergency stop button (all machines Aborted). Both open when the wire breaks.
- **A bottle count that cannot be** is ignored and gives warning 103 for 10 s: below 0, or more than 2 bottles in a pass (the fastest machine makes 1). It holds for bottles in, missed pockets and bottles out (X17 tests bottles in). Before, one wrong count of 3000 emptied the label reel and held the machine.
  One wrong count of bottles *onto* the infeed conveyor, 4 or more, gives warning 102 for about 8 s, as long as it is in the sum over 10 s: a warning, nothing stops.
- **After a power loss** a machine that was producing is Stopped with reason 17; an aborted one stays Aborted. Nothing starts by itself. **TwinCAT writes these data when it is stopped in order**: after a real power loss without a UPS the counters, the OEE, the event log and the
  state that is remembered come from the last time they were saved. For a real line: a UPS that stops TwinCAT, or write the persistent data now and then.

## The line

- **Start** from the packer to the filler, each 2 s after the next one is up, then the source. **Run-out** empties the line from the front, then everything stops and the order
  is done. **Stop** leaves the bottles where they are. **Emergency stop** aborts all machines; it is a button of the control, **not a safety function**.
- **Speed.** The filler sets the rate. Capper, labeller and packer are 10, 15 and 20 % faster and trim by the fill of their infeed.
- **Changeover** only from Stopped and with an empty line: run the line out first. It counts as planned downtime, and the line starts by itself afterwards if that is wanted.
- **OEE** = availability x performance x quality, per running hour and per shift, for each machine and for the line, counted at the labeller. Changeover, no order and
  breaks are planned downtime. The faster machines show a lower performance by design. The last six shifts are kept.
- **Performance of the line stands above 100 % for whole shifts** (103.9 to 104.7 % in the picture of the shift report). It is bottles of the labeller / (time the *labeller* is in Execute x line rate), and the labeller runs up to 15 % faster than the line rate, then waits. What it waits lowers the availability by the same amount: of the two only the product tells something.
  The OEE of the line is good bottles / (planned time x line rate). The filler makes no more than the line rate, so over a shift it cannot pass 100 % by more than what stood on the conveyors, about 0.5 % (calculated); a full running hour could reach about 102 %, the first minutes of an hour 115 %.
- **Each start of the line counts one unplanned stop at each machine**: it is up before the first bottle comes, waits, and that wait is "starved", a loss. A start is one stop too many in "min between", and the seconds are in the account.

## Another machine

One entry in `machines.json` and one conveyor in `line.json`, then `python3 gen.py`. For a kind of its own: a block in `src/25_kinds.st` and its call in
`src/30_machine.st`; the states, tags, counters, pop-up and page come with it. The page has room for four; more need a narrower block in `page.py`.

## Tests

Four copies of the line run at the same time, each up to a point in time that the test sets. All times are line time.

| Test | What | Result |
|---|---|---|
| T1 | 17 states x 9 commands against a table typed in the test; every acting state ends by itself, also when it was held for 3 s more | 153 cases, 0 wrong |
| T2 | modes: refused outside Stopped and Aborted, 30 %, nothing to the OEE, jog | passed |
| T3 | source cut: Suspended, no fill without a bottle, back; Abort, Clear, Reset, Start | 3.9 s to Suspended, no bottle lost |
| T4 | PACKER held: LABELLER, CAPPER, FILLER blocked in this order, source off | back in Execute after 48 s, balance 0 |
| T5 | source cut: starved from front to back | one Suspend per machine |
| T6 | two hours with random faults (4, 2, 3 and 3 at the four machines) and rejects, 29 084 bottles | balance 0 at each of 120 minutes and in every pass |
| T7, T8 | rejects in a row, reel; jam, count mismatch | passed |
| T9 | start from the packer to the filler, run-out | 2.1 s apart; line empty, all Complete |
| T10 | OEE by hand: 0.900, 0.900, 0.9889, 0.801 | 0.898, 0.899, 0.9889, 0.798 |
| T11 | end of a shift, midnight, the last six records | passed |
| T12 | changeover A to C | 10 min as planned downtime, speeds 150, 165, 172.5, 180, 12 bottles in a case |
| X1..X3 | causes that are still there, refused commands, emergency stop, breaks, speed bands | passed |
| X4..X9 | faults found by the readings | passed |
| X10 | a client writes the unit mode first and its request some passes later | passed |
| X11..X13 | the signals of a machine gone for one pass: at work, during a jam, while it waits | nothing happens; the jam alarm comes after 3.1 s instead of 3.0 s |
| X14 | a jam that is there before the start, the Unhold, the Unsuspend | motor off after 4.0, 3.1, 3.1 s |
| X15 | Starting, Unholding, Unsuspending, Completing held by a test pin, and in each: jam, torque, overload, emergency stop, reel, vision, nothing at all | 27 cases: the motor stands and stays off, reason and alarm are the right ones |
| X16 | the infeed level of a starved machine wrong for one pass, 31 to 100 000 bottles and -5 | stays Suspended |
| X17 | the count of bottles in wrong for one pass, -500 to 32 767, at labeller and filler | ignored, warning 103 |
| X18, X19 | a client writes the test pins, the state of a machine, the running shift, the pin of the clock | no effect |
| X20 | the emergency stop pressed for 1 s while the chart takes no command, in 5 states and while jogging | motor off within 0.1 s, no start afterwards |
| X21 | the emergency stop at a machine that is Held, Suspended, Stopped or on the way out of a Hold | Aborted with reason 16 in each |
| L30 | 23 inputs of the motor block that a machine does not use, written once by a client | back in the next pass |
| A4c, A4d | NaN, infinity, 3E38 into parameters and into the memory of the blocks, wild whole numbers | the PLC runs on |
| F22a..F22d | every number of line, plant model, crew and clock that a client can write, one by one, 2464 numbers, 10209 writes | the PLC runs on |
| M1 (`slow_tests.py`) | no numbers and wild indexes written into the middle of a pass, 9570 writes | the PLC runs on, the line comes up after a cold start |
| M4 (`slow_tests.py`) | Jog written TRUE at any moment of a pass into a machine that may not jog, 9650 writes | its motor never starts |
| M3 (`slow_tests.py`) | five buttons pressed at any moment of a pass, 695 presses | none lost |

T6 checks the bookkeeping of the bottles, not the control: the plant model moves whole bottles from one count to the next.

## Seven readings

After 17 tests had passed, a second agent read the blocks without running them and found eight faults and a test with a wrong expectation. Seven were repaired here, the eighth
belongs to the device library. The worst:

- A run-out never ended when somebody stopped a machine by hand that was Complete already.
- A changeover never ended when somebody pressed Reset on a machine in the meantime.
- A command of the page wrote over a command of the MES in the same pass, an Abort too.
- The operator's speed limit was gone after a power loss.

Another agent then read these repairs: five faults, two of them of weight (the run-out had the same hole one state earlier; the choice "do not start by yourself after the
changeover" was forgotten in a power loss). A third agent read these five: one was
sound; the others left two faults of weight. Stop of the line did not stop a machine that ran in Maintenance during a changeover (made by the repair before it), and the run-out still
hung when an empty machine was stopped in the last two seconds before Completing. A fourth read of that repair found nothing of weight, two small faults and three gaps in the tests,
closed too: tests X6, X8 and X9. Every new test was run against the blocks before its repair too:
there it fails (X7 was only made sharper: it passes there).

A fifth agent read the whole example again, with a model of the blocks in Python, and found five faults of weight:

- The test pins of a machine were open inputs on the running line. One of them written TRUE held a starting machine in Starting with the motor on, and a jam did not stop it.
- One wrong level of the infeed woke a starved machine; the repair before had only covered "blocked".
- One wrong count emptied the label reel.
- `Jog` was read again behind its own check: a write between the two could give the motor of any machine a run command for one pass.
- This page said more than had been tested.

Also from it: a number written into the state or the running shift took the stop reason away or closed the shift. **`results-before.txt` has the runs of the tests on the blocks before these repairs**: X14 to X19 fail there (in X15 the four cases with the emergency stop pass). X11 to X13 pass there, their repair is one step older; on the blocks before that one X11, X12b and the
"blocked" half of X13 fail (part 2 of the file). X12a passes there too, it is the case beside X12b; the "starved" half of X13 was not run there and shows no old fault. **Jog was found by reading**: M4 did not hit that gap on the blocks before either. That the counter of the event log must be read once
was found by reading too. In a machine every input that a client can write is now read once in a pass, commands and page values included, but for its number and the time stamp; counted by a script, 64 of 66. The same for the line, 11 of 12.

A further reading checked these repairs, with the Python model brought up to the new blocks and not on a PLC. It confirmed them and found no new fault of weight. It left open:

- The emergency stop acted through the chart only. **Repaired since**: it acts at the drive (X20).
- After an Abort the stop reason could be an older one: operator Stop, Hold or Suspend. **Repaired since**: 16 in each case (X15, X21). `results-before.txt`, part 3, has X15, X20 and X21 on the blocks before these two repairs: all three fail there. One more reading checked these two repairs with a Python model of the block, nothing ran on a PLC in that reading, and found no fault of weight.
- A slow coast-down against the time limit ("The machine" above).
- Memories of the block that a client can write, such as the trip counter `nTrip` and the age of the state `nAge`, are not guarded. Who writes them can give the motor its command back for a moment after a jam, or keep the time limit away.
  After an emergency stop, with the chart held and the button let go, `nTrip := 0` gives the motor its command back **for good** (a reader's model, not run on the PLC); a chart that is not held is in Aborted by then, without a run command. They are in the same class as any other memory of a block.

## Deviations from the specification

- Reason 17 (power loss), 21 (operator Suspend), 22 (operator Stop), 18 (an acting state that does not end), 32 (break) and the warnings 101 to 103 are added.
- A changeover is refused while bottles are on the line. The specification asks for "Stopped"; with bottles left the new format would run old bottles.
- The jam alarm belongs to the machine whose infeed conveyor is jammed, as the specification says; the count mismatch is a warning.
- **ALARM** in the header lights for every machine that is Held or Aborted, an operator's Hold too. The lamps below name an alarm only where a fault or the emergency stop is the cause, so both can be true at once: ALARM above, "No alarm" on the machine.
- The stretch items are not built: PackTags over OPC UA or MQTT, the counter set of the Weihenstephan Standards.

## Not tested

Real hardware, real power loss (TwinCAT was restarted: see "After a power loss"), a page on a separate HMI server, more than one browser that operates at the same time.
