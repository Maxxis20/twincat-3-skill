# pidtune: a PID auto-tuner beside every control loop

**On a real plant a person must be present during a test.** The tuner steps the valve up and down for several minutes, and the measured value swings.
It only proposes: the controller keeps its tuning until somebody presses Apply, and Undo puts the old values back.

One block, `FB_TUNE`, measures a loop with a relay test (Åström and Hägglund) and works out `Kp`, `Ti` and `Td`. It is used five times here: at three model
loops with the PID of the device library [devlib](../devlib/README.md), and at the two control loops of the finished district heating example
[dh-ex2](../dh-ex2/), whose control logic is not changed. One pop-up serves all loops. The task was a written specification;
[PROMPT.md](PROMPT.md) says it in a user's words.

**Proven** on build 4026.29, on the user-mode runtime with plant models: 50 of 50 tests (`results.txt`, `results/`), 3 of 3 with
full cycles (`results-slow.txt`; the first one only names the program), a TwinCAT restart (`results-restart.txt`), and the pages operated with the mouse by script (`results-page.txt`). No I/O modules, no real valve, no real plant.

![Result with the proposal](img/popup-result.png)

| Plant page, TC1 being tuned | The oscillation as it forms |
|---|---|
| ![plant page](img/plant-tune.png) | ![relay](img/popup-relay.png) |

More: [idle](img/popup-idle.png), [the question before the start](img/popup-question.png), [an abort](img/popup-abort.png),
[after Apply, with Undo](img/popup-applied.png), [a loop with a proportional band](img/popup-heating.png),
[refused, the other loop is being tuned](img/popup-refused.png), [by hand](img/popup-man.png).

## What it does for a loop

![T6](img/T6-before-after.png)

Model B with a gain that is too high for it, a set value step of 10 %: overshoot 23 % before, 0 % after, settled in 112 s instead of 184 s.

## How a test runs

| Step | What happens | Goes on when |
|---|---|---|
| 1 Check | in Auto, PV good, no interlock, no other test in the group, room for the relay | all true; else "not started" and the reason |
| 2 Settle | nothing is moved; PV and output are averaged, the noise is measured | the PV stayed within ±2 % for 30 s |
| 3 Relay | the output steps between mean +10 % and mean -10 %, each time the PV passes the set value by the hysteresis `h` | three cycles in a row alike within 10 %; the first is dropped |
| 4 Result | the PID has the loop again; `Ku`, `Tu` and the proposal are shown | Apply, Discard, or a new start |

`Ku = 4 d / (pi * sqrt(a² - h²))`, `Tu` = length of a cycle; `d` = relay step, `a` = half of the PV swing. `h` is 0.5 % of the span, or three times the measured
noise if that is more. A result needs a swing of at least twice `h`.

| Rule | Kp | Ti | Td | For |
|---|---|---|---|---|
| Calm PI (default) | Ku / 3.2 | 2.2 Tu | 0 | heating, cooling, mixing: little or no overshoot |
| Fast PI | 0.45 Ku | Tu / 1.2 | 0 | 15 to 20 % overshoot |
| PID | Ku / 2.2 | 2.2 Tu | Tu / 6.3, or 0 (see Limits) | a quiet PV only; not offered where the controller has no D part |

## Limits

- **Long dead time: no D part.** With `Td` = Tu / 6.3 the PID rule makes a loop unstable whose dead time is much longer than its lag. The tuner sees this in the relay test: after each step of the
  output it takes the time until the PV turns. Later than 0.34 `Tu` means dead time rules the loop: the PID rule then proposes `Td` = 0, and the pop-up says so. The decision is
  made in the PLC, not on the page.
  Test L28 measures it on a lag of 5 s with 5 to 50 s of dead time: with `Td` = Tu / 6.3 the loop at 30 s swings by 69 % of span from peak to peak, with the proposal of the tuner the swing is 0.02 %.
  At 10 s, right at the bound, noise decides which of the two it proposes; the loop is calm with either.
- **Noise needs a swing that stands out.** The hysteresis is three times the noise. A quick loop (lag and dead time 5 s) with 1.2 % of noise can give no result: the swing then lies near twice the
  hysteresis, and the noise decides. In L28, with a step of 8.5 %, it gave none; the tuner gave the reason, and the tuning stayed as it was. The noise of the plant model is one fixed sequence, the same after every cold start: one run says
  nothing about how often. A calculation with eight other sequences gave a result in 5 of 8 with this step, and in 8 of 8 with the 10 % of `loops.json`.
- **A valve whose gain up and down differ.** At 2:1 and a dead time of 1.5 to 2 lags the PID rule kept its D part with a gain margin of only 1.1 (calculated, not run in the PLC). Take the calm PI there: 2.5.
- **The time limit** (`tmax`, 1800 s) must cover the settling and at least five periods: 30 s + 5 `Tu`. A dead time of 200 s on a lag of 20 s gives a `Tu` of about 450 s and ends with "time limit", though the loop swings well.
- **"Little or no overshoot" is no promise.** The rules are made for a lag with a dead time. A loop of another kind can overshoot with the calm PI too.
- **`Ku` is an estimate.** With a short dead time it comes out lower than the true value, with a long one it can come out higher. Look at the loop after Apply; Undo is one button.

**What ends a test**: Abort, a bad PV, the PV more than 10 % of span from the set value, the time limit, leaving Auto, an interlock, a changed set value, an output limit that cuts the
relay, a loop that does not get steady, cycles that differ, a swing no wider than the hysteresis, a PV that is too noisy. Then the output goes back to its value before the test, and the PID goes on
from there without a jump. A bad PV or an interlock keeps its own action, and a manual output of the operator stands.

**After a restart of TwinCAT**: applied tuning, old values for Undo, last result, times and log are back. A test that was running is over; nothing is applied. At the library's PID the output goes back to its value from before the
test: stopped in the relay at 35 %, it starts with 25 % (restart test; without that step the PV went 4.2 % off: lab run, no record shipped). The PI of the district heating starts its integral anew after every restart, as in `dh-ex2`.

**Known fault, not repaired yet: one bad temperature sample at a district heating loop.** The two district heating loops are the blocks of [dh-ex2](../dh-ex2/) as they are. When the supply temperature (`TE1` or `TE2A`) is out of
its range, or is no number (NaN, infinity), for a single call, the line that builds `EN` switches the controller off for that call, and `FB_PI` clears its integral: the valve shuts and has to work its way back. This is measured in `dh-ex2`, not here: one call, heating 23.5 % off and 215 s until it is within 1 %, hot water with 10 l/min tapped 61 % and 97 s. The three
model loops are not affected: the library's PID holds its output on a bad PV and goes on. For a plant: keep the last good value, and switch off only when the fault has lasted some seconds. The repair comes with `dh-ex2`.

**Known fault, not repaired yet: the district heating loops in a task slower than 1 s.** Their time block, `FB_CYCLE`, is the one of [dh-ex2](../dh-ex2/): it counts at most 1 s between two calls and shows nothing. In a task of 2 s their integral, filter,
delays and the times of their tuner run at half the speed, in one of 5 s at a fifth. By reading the program, not measured. The library's controller has the same limit, see [devlib](../devlib/README.md). Call them every second or faster.

**Known property of the library's controller, not repaired yet: its start takes one reading.** When a test ends and the controller of a model loop gets its valve back, it sets its integral from the measurement of that one call; if just that
reading is wrong, the output drifts away and only `Ti` brings it back. The model loops have no filter in front. By reading the program, not measured here; numbers are in [devlib](../devlib/README.md), "The way from Manual to Auto". On a plant,
give the controller a filtered measurement.

## One conversion worked out

The PIDs count in % of output per % of span. The district heating controller wants a proportional band in kelvin. Its span is 100 K.

`Ku` 7.00, calm PI: `Kp` = 7.00 / 3.2 = 2.19 % per %. Band = span / Kp = 100 K / 2.19 = **45.7 K**. A smaller band is a higher gain. `Ti` stays in seconds: 2.2 x 13.1 s = 28.8 s.

## The two district heating loops

| | TC1 hot water | TC2 heating |
|---|---|---|
| dead time added in the copy | 3 s | 10 s |
| Ku, Tu | 7.00, 13.1 s | 6.46, 43.3 s |
| before: band, Ti | 60.0 K, 15 s | 40.0 K, 60 s |
| applied (calm PI): band, Ti | 45.7 K, 28.8 s | 49.5 K, 95.3 s |
| overshoot of a 5 K step, before / after | 0 / 0 % | 0 / 0 % |
| for good within 0.6 K after, before / after | 51 / 76 s | 142 / 264 s |

![T13](img/T13-before-after.png)

**The new values are not better here.** Both loops were calm before, and the calm rule makes them slower. The test shows that the tuner measures and binds correctly, not
that these loops needed it. The PV stops 0.5 K beside the set value because the controller of that example has a dead band of 0.5 K.

As it is, the plant model of that example has no dead time. Then the swing is only as wide as the hysteresis and nothing can be measured: both loops
end with "swing no wider than the hysteresis" (T13a). So the copy here delays the measured value for controller and tuner alike.

## Files

| File | What |
|---|---|
| `loops.json` | every loop: tag, text, binding, group, direction, model; relay step, limits, times |
| `gen.py` | writes `src/05_data.st`, `src/45_dh.st`, `src/46_dh_blocks.st`, `src/60_main.st` |
| `src/20_measure.st` | settling and noise, relay, trend |
| `src/seq_tune.json` | the steps as a sequential function chart (SFC) |
| `src/30_tune.st` | `FB_TUNE`: commands, reasons, group lock, hand-back, Apply and Undo; the log |
| `src/40_bind.st` | the bindings: `LibTune` for the library's PID, `FB_TUNEPB` for a PI with a proportional band |
| `src/50_model.st` | plant models with dead time, noise and gain change |
| `src/70_rigs.st` | **tests only**: a recorder and nine separate copies |
| `tune_tests.py`, `results.py`, `plot.py` | the tests, about 3 min; result files; the two pictures of set value steps |
| `slow_tests.py` | with 200 passes in every cycle: numbers that are none written in the middle of a pass, and buttons pressed there |
| `restart_1.py`, `restart_2.py` | before and after a restart of TwinCAT |
| `page.py`, `page*.steps` | plant page and pop-up, and their tests by mouse |

## Build and test

```bash
T=../../scripts/tc.sh                       # the library first: ../devlib/README.md
python3 gen.py
$T start && $T new pidtune && $T lib-use DevLib 1.0 Examples && $T lib-use Tc2_Utilities '*' 'Beckhoff Automation GmbH' && $T cycle 20 && $T sources . && $T build && $T load <AMS NetId>
$T test <AMS NetId> tune_tests.py > out.txt; python3 results.py out.txt > results.txt; python3 plot.py
$T test <AMS NetId> slow_tests.py > results-slow.txt   # alone: it fills the cycles
$T test <AMS NetId> restart_1.py; $T run 'TcAttach; $sm.StartRestartTwinCAT(); Start-Sleep 10'; $T test <AMS NetId> restart_2.py
$T hmi page.py <AMS NetId> && $T ads <AMS NetId> write MAIN.Clock.Warp=10
$T ads <AMS NetId> read MAIN.Source > results-page.txt; $T hmi-shot img/end1.png 1600x900 page.steps >> results-page.txt      # then page2.steps
```

Model time runs in fixed passes of 0.1 s; `MAIN.Clock.Warp` (1 to 100) says how many of them come in 0.1 s of real time. For a real plant leave it at 1.

## Bind it to your loop

**The library's PID**: declare `Tune : LibTune;` beside the PID and call it just before the PID, with the PID, the PV and the interlock. The interlock goes to
the tuner and not to the PID: the tuner passes it on, and it always wins. Do not copy `FB_LOOP`: it is a loop with its plant model, which works out several passes of 0.1 s in a cycle and starts at the output of the model.
A real loop is called once in every cycle, outside the pass loop of `MAIN`. `TS` must be the cycle time of the task that calls it, taken from the task and not typed in: a wrong one makes every time of the tuner and of the controller wrong.
`Evt` is called once in a cycle, not once for each loop: it reads the clock for the times in the log.

```
rTs := UDINT_TO_REAL(_TaskInfo[GETCURTASKINDEXEX()].CycleTime) * 1.0E-7; // s; CycleTime counts 100 ns
Evt();
Pid.Pv := rTemperature;  Pid.PvBad := NOT xSensorOk;
Tune(Par := C.loops[1].Tune, Held := xInterlock, HeldVal := 0.0, TS := rTs, Pid := Pid, Grp := nGroup, Evt := Evt);
Pid(Sim := FALSE, Dir := FALSE, SpExt := 0.0, SpLo := 0.0, SpHi := 100.0, SpRate := 0.0, PvLo := 0.0, PvHi := 100.0, OutLo := 0.0, OutHi := 100.0,
    BadAct := 1, SafeOut := 0.0, DevLim := 10.0, DevDly := 60.0, TS := rTs);
rValve := Pid.Out;
```

Set every input in every call: one that is left out keeps for good what a client writes into it. Left out on purpose are the values of the operator and of the tuner (`OpMode`, `OpSp`, `OpOut`, `Kp`, `Ti`, `Td`), the pins that the
tuner writes (`TrkOn`, `TrkVal`), and the buttons `OpReset` and `OpAck`: the controller clears those itself, and a FALSE in the call would kill the operator's press.

**Another controller**: write a binding like `FB_TUNEPB`. It must tell the tuner PV and set value in % of span, the output, its limits, Auto, and a bad PV.
It must drive the output while `Drv` is true, and let the controller go on from there. And it converts `Kp` and `Ti` both ways.

**Loops that influence each other** get the same `group` in `loops.json`: then only one of them can be tested at a time.

**The page**: one more line `p.use("FpTune", ...)` with the loop's block as `Dev`; `page.py` does this for every entry of `loops.json`.

## Eighteen faults that a second reader found

After 27 tests had passed, a second agent read the blocks without running them. It found no fault of high severity, five of medium and thirteen of low.
Nine new or changed tests failed on the old blocks and pass now (no record of those runs is in this folder). The main ones:

| Fault | Now | Test |
|---|---|---|
| PV bad in the test, PID set to hold: it held the relay's last level | holds the output from before the test | X14 |
| output limit narrowed in the test: `Ku` up to 70 % too high (calculated), taken as a good result | the test ends | X15 |
| a second start left a red "a test is running" on the finished result | gone at the end of the test | X16 |
| a start that was refused threw away a result not yet applied | the result stays | X16 |
| district heating: a tuning written past the pop-up was replaced by an older one after a restart | the last one comes back | restart |
| Abort, Man and a manual output in the same instant: manual output lost | it stands | X17 |
| an Abort just after a refused start ended the next test | it does not | X18 |
| heating switched off in its test: the valve opened for one more pass | closed at once | X21 |

Also repaired: too much noise is refused before the valve moves (X19), only cycles that agree are counted (X20), a negative `Ti` (X20), `Ti` 0 at the PI (X21), PID rule without a D part
(X13), a loop by hand across a restart; and, without a test of their own, the middle line of the output trend and a NaN on its way to the PI. Two were left as they are, see below.

## Tests

Each with its measured values in `results/<test>.json`. T1 to T14 are those of the specification.

| Test | What | Measured |
|---|---|---|
| T1, T2 | models A and B | Ku 6.69, Tu 47.8 s; Ku 2.63, Tu 19.8 s |
| T3 | first step, hand-back | 10.0 %; no move at the hand-back |
| T4, T5 | calm and fast PI on model A | overshoot 0 %, 202 s; 16.5 %, 80 s |
| T6 | before and after on model B | overshoot 23 %, then 0 % |
| T7 | gain of the plant times 5 and times 8 | a result at x5; ended by the PV guard at x8 |
| T8, T9, T10 | time limit, Abort, PV bad | output, lock and tuning as they must be |
| T11 | noise of ±0.3 % | h 0.93 %, no chatter, Ku 5.85, Tu 52.4 s |
| T12 | output near its limit; cooling | step cut to 5 %, or refused; cooling as T1 |
| T13, T14 | district heating; independence, group lock | above; the other loop does not move |
| X1 to X21 | own ones: typed values, interlock, Man, set value, PID rule, NaN, and the faults above | in `results/` |
| X24 | the number of relay cycles written far out of its range while a test runs | the PLC runs on, the test ends |
| X22, X23 | a NaN or an infinity written straight to the parameters of the controllers, at rest and in a test | the last good values stay, the test gives its result |
| G17, G17b, G17d, G17e | the same into the memory of tuner, binding, controller, model and time base, in a test, at rest and as a restart finds it; set values and sensors of the district heating loops | a test ends with its own reason and gives the loop back; everything else goes on |
| L28 | dead time of 1 to 10 lags, noise 0, 0.6 and 1.2 %, 18 loops | apparent dead time 0.1 to 0.8 s above the true one; D part left out from 3 lags on; closed with the proposal and a load of 3 % the loop is calm; one of them gives no result (Limits) |
| L30 | the 16 inputs of the library's PID that are neither the operator's nor, in Auto, the tuner's, each written once by a client | back in the next pass; before the repair 14 of them stayed |
| L30b, L30c | the span of the binding for a proportional band; test inputs of the clock and dead times in `MAIN` | the same; before, a span of 10 made the band 4.6 K instead of 45.7 K, and one write stopped the clock of every loop |
| S1 | a period, a gain that no test measures, written into the result that waits | the result is gone, Apply changes nothing; before, `Td` 1.6E10 s went into the PID |
| S2 | mean output, its two copies, relay step or hysteresis written in the relay; also two of the three copies at once with NaN, infinity or a number beyond 100 % | the test ends with its own reason, output and PV as in a twin ended with Abort (within 0.5 and 0.2 %); before, the output was up to 45 % off, and 50 % in a control build where such a copy keeps its vote (lab run, no record shipped) |
| S6 | a value typed between the read and the write back | stays; before, the program wrote over it |
| C20 | step number and end marks of the chart written by a client, at rest and in the relay | the valve does not move, no result that was not measured |
| M1, M3 (`slow_tests.py`) | 9126 writes of NaN, 3E38 and wrong rule or mode numbers in the middle of a pass; 732 presses of Start, Abort and Undo, one at a time | the PLC runs on and every value is back; none of these presses is lost |

**What a thrown-away number costs**: in a running test, the test (reason "a number in the memory of the test was spoiled"). A result that waits is gone and cannot be
applied; Undo with a spoiled old value is refused. A spoiled retained band or `Ti` of a district heating loop: its start value comes back, the typed one is lost. A spoiled retained set value of a model loop: the lowest set value of that controller, here 0 %, until somebody types one. A plant model that
is spoiled starts from its settled state.

**The measured `Ku` is lower than the true one**, by about a third on these models (6.69 against 10.07, 2.63 against 3.47): the hysteresis makes the relay switch late. The proposal is calmer by that. It is no rule: with a long dead time `Ku` can come out too high.

## Deviations and decisions

- The pop-up shows the trend of the test only, against the set value, and stops at its end. The two curves are drawn from texts that the PLC writes: no historian needed.
- T13 judges the hand-back as "the output moves by the proportional part and no more" (within 0.3 %). The specification gives no limit for it. The output did move 1.0 and 1.3 %: at that
  moment the PV is off the set value, and the PI has to answer.
- Apply is without a jump at the library's PID. At the district heating PI the output jumps by the change of `Kp` times the error: apply when the loop is calm. Left as it is, that controller has no input to prevent it.
- A manual output that is exactly the relay's present level is not recognised as the operator's own: the output then goes to its value before the test.
- One button in a call of the tuner: when two different ones come in the same call, the stronger counts (Abort, Apply, Start, Undo in this order) and the other is dropped.
- The group lock (`MAIN.aGrp`) is a number that a client can write: 0 during a test lets the other loop of the group start too, any other number refuses every start ("another loop of this plant is being tuned") until it is 0 again.
- The apparent dead time of a result is kept once: a client that writes a small number into it gets the PID rule with its D part where it was left out. `Ku` and `Tu` outside of what a test can measure throw the result away.
- The PI of the two district heating loops (`FB_PI`) is the block of `dh-ex2` as it is. It keeps its integral twice, without a vote: a number that is none, written in the call after a bad sample, makes it work the integral out again from an
  output that still carries the sample (calculated: 20 % low, 275 s until it is within 1 %). The repair comes with `dh-ex2`.
- The input boxes cut the last digit, the table beside them rounds: 1.66 and 1.67 are the same value.
- The TwinCAT controller toolbox with its own tuning blocks was not used or compared.
- Left out from the optional part of the specification: step test, correction for uneven half cycles, integrating processes, two parameter sets, loop report.

## Not tested

A real valve with dead band and stiction; integrating processes such as a level; a noisy flow loop; real power loss (only a restart of TwinCAT); real I/O; more than one browser.
**Users and roles are not set up**: anybody who can open the page can start a test and apply. On a plant, give Start, Apply and Undo to the service role.
