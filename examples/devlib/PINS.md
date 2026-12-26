# Pins as built

Written by `gen.py` from `lib/*.st`: do not edit. P = comes back after a restart (PERSISTENT inside the block).

## LibMotor

| Pin | Kind | Type | Default | Meaning |
|---|---|---|---|---|
| `AutoCmd` | in | BOOL |  | the program's run request |
| `RunFb` | in | BOOL |  | running feedback |
| `OvlOk` | in | BOOL |  | overload relay healthy (NC); no healthy default: not wired = fault 4 |
| `LocRem` | in | BOOL | TRUE | TRUE remote, FALSE local |
| `LocStart` | in | BOOL |  | local start button |
| `LocStop` | in | BOOL | TRUE | local stop button, NC: FALSE = pressed |
| `ResetIn` | in | BOOL |  | reset from the field or a program |
| `SafIlk1` | in | BOOL | TRUE | safety interlocks, TRUE = healthy; they latch Tripped |
| `SafIlk2` | in | BOOL | TRUE |  |
| `SafIlk3` | in | BOOL | TRUE |  |
| `SafIlk4` | in | BOOL | TRUE |  |
| `PrcIlk1` | in | BOOL | TRUE | process interlocks, TRUE = healthy; they stop in Man and Auto, no latch |
| `PrcIlk2` | in | BOOL | TRUE |  |
| `PrcIlk3` | in | BOOL | TRUE |  |
| `PrcIlk4` | in | BOOL | TRUE |  |
| `Perm1` | in | BOOL | TRUE | start permissives; they block a start in Man and Auto only |
| `Perm2` | in | BOOL | TRUE |  |
| `Perm3` | in | BOOL | TRUE |  |
| `Perm4` | in | BOOL | TRUE |  |
| `Sim` | in | BOOL |  | the block simulates its own field side |
| `OpStart` | in | BOOL |  | operator pulses, on the rising edge; the block clears them |
| `OpStop` | in | BOOL |  |  |
| `OpSvcDone` | in | BOOL |  | service done: clears the since-service counters |
| `OpReset` | in | BOOL |  |  |
| `OpAck` | in | BOOL |  |  |
| `TS` | in | REAL |  | 0 = the block measures its cycle time; > 0 = seconds since the last call, from the caller |
| `OpMode` | in, P | INT |  | 0 Off, 1 Man, 2 Auto |
| `FbTime` | in, P | REAL | 5.0 | s, feedback after a start, and gone after a stop |
| `FbLoss` | in, P | REAL | 1.0 | s, feedback lost while running |
| `MaxStarts` | in, P | INT | 6 | starts in the window; 0 = no limit, at most 32 |
| `StartWin` | in, P | REAL | 3600.0 | s; from 1E9 on (a parked limit) there is no start limit, and ParLim shows it |
| `MaintHrs` | in, P | REAL | 4000.0 | h; 0 = not watched |
| `MaintStarts` | in, P | DINT | 10000 | 0 = not watched |
| `Out` | out | BOOL |  | contactor |
| `Running` | out | BOOL |  | the feedback |
| `StartInh` | out | BOOL |  | start limit reached |
| `Mode` | out | INT |  | 0 Off, 1 Man, 2 Auto, 3 Local |
| `RunHrs` | out | REAL |  | total run hours, never reset |
| `RunHrsSvc` | out | REAL |  | since service |
| `MaintDue` | out | BOOL |  |  |
| `ParLim` | out | BOOL |  | a parameter cannot work: a negative or too short time, MaxStarts outside 0..32, StartWin 0 or negative (3600 s counts then), below a cycle or parked, a negative service interval |
| `Status` | out | WORD |  | 0 on, 1 fault or trip, 2 interlocked, 3 Man, 4 Local, 5 Sim, 6 unacknowledged, 7 maintenance, 8 start limit, 10 ParLim |
| `RunCmd` | out | BOOL |  | the run command, also in Sim (Out is held off then) |
| `StartWait` | out | REAL |  | s until a start is allowed again |
| `IlkAct` | out | BOOL |  | an interlock holds the motor off now |
| `Unack` | out | BOOL |  |  |
| `Fault` | out, P | BOOL |  | latched |
| `FaultCode` | out, P | INT |  | 1 no feedback after a start, 2 feedback after a stop, 3 feedback lost, 4 overload |
| `Tripped` | out, P | BOOL |  | safety trip, latched |
| `FirstOut` | out, P | INT |  | 1..4 SafIlk1..4, 5..8 PrcIlk1..4 |
| `Starts` | out, P | DINT |  | total, never reset |
| `StartsSvc` | out, P | DINT |  | since service |

## LibValve

| Pin | Kind | Type | Default | Meaning |
|---|---|---|---|---|
| `AutoCmd` | in | BOOL |  | the program's open request |
| `ZSO` | in | BOOL |  | open limit switch |
| `ZSC` | in | BOOL |  | closed limit switch |
| `Ilk1` | in | BOOL | TRUE | interlocks to the fail position, TRUE = healthy |
| `Ilk2` | in | BOOL | TRUE |  |
| `Ilk3` | in | BOOL | TRUE |  |
| `Ilk4` | in | BOOL | TRUE |  |
| `ResetIn` | in | BOOL |  |  |
| `Sim` | in | BOOL |  | the limit switches follow the command after 5 s |
| `OpOpen` | in | BOOL |  | operator pulses, on the rising edge; the block clears them |
| `OpClose` | in | BOOL |  |  |
| `OpReset` | in | BOOL |  |  |
| `OpAck` | in | BOOL |  |  |
| `TS` | in | REAL |  | 0 = measured; > 0 = seconds since the last call |
| `OpMode` | in, P | INT | 2 | 1 Man, 2 Auto |
| `FailPos` | in, P | BOOL |  | FALSE fail closed, TRUE fail open |
| `TravTime` | in, P | REAL | 15.0 | s, travel supervision, about twice the stroke |
| `Out` | out | BOOL |  | solenoid, energised = away from FailPos |
| `Opened` | out | BOOL |  |  |
| `Closed` | out | BOOL |  |  |
| `Mode` | out | INT |  | 1 Man, 2 Auto |
| `ParLim` | out | BOOL |  | TravTime is no number, 0, negative or below a cycle, or TS is no number |
| `Status` | out | WORD |  | 0 open, 1 fault, 2 interlocked, 3 Man, 5 Sim, 6 unacknowledged, 8 travelling, 10 ParLim |
| `OpenCmd` | out | BOOL |  | commanded position, TRUE = open, also in Sim |
| `Travel` | out | BOOL |  | neither limit made |
| `IlkAct` | out | BOOL |  |  |
| `Unack` | out | BOOL |  |  |
| `Fault` | out, P | BOOL |  |  |
| `FaultCode` | out, P | INT |  | 1 not opened, 2 not closed, 3 both limits, 4 left its end position |
| `FirstOut` | out, P | INT |  | 1..4 |

## LibAnalog

| Pin | Kind | Type | Default | Meaning |
|---|---|---|---|---|
| `Raw` | in | REAL |  | mA |
| `SimVal` | in | REAL |  | value while Sim, EU |
| `Sim` | in | BOOL |  |  |
| `OpReset` | in | BOOL |  | operator pulses; nothing latches here, so both only acknowledge |
| `OpAck` | in | BOOL |  |  |
| `TS` | in | REAL |  | 0 = measured; > 0 = seconds since the last call |
| `Supp` | in, P | BOOL |  | hides the annunciated alarms, never the limit states |
| `RawLo` | in, P | REAL | 4.0 |  |
| `RawHi` | in, P | REAL | 20.0 |  |
| `EuLo` | in, P | REAL | 0.0 |  |
| `EuHi` | in, P | REAL | 100.0 |  |
| `Unit` | in, P | STRING(8) | '%' |  |
| `BadLo` | in, P | REAL | 3.6 | mA, NAMUR NE 43 failure band |
| `BadHi` | in, P | REAL | 21.0 |  |
| `BadDly` | in, P | REAL | 0.5 | s, both ways; not in the first call after a start: out of range there is bad at once |
| `FiltT` | in, P | REAL | 2.0 | s, first-order filter; 0 = off |
| `LimHH` | in, P | REAL | 90.0 |  |
| `LimH` | in, P | REAL | 80.0 |  |
| `LimL` | in, P | REAL | 20.0 |  |
| `LimLL` | in, P | REAL | 10.0 |  |
| `Hyst` | in, P | REAL | 1.0 |  |
| `DlyHL` | in, P | REAL | 5.0 | s |
| `DlyHHLL` | in, P | REAL | 2.0 | s |
| `SubstMode` | in, P | INT |  | on bad: 0 hold the last good value, 1 SubstVal |
| `SubstVal` | in, P | REAL |  |  |
| `Pv` | out | REAL |  |  |
| `Bad` | out | BOOL |  |  |
| `HH` | out | BOOL |  | limit states, for interlocks |
| `H` | out | BOOL |  |  |
| `L` | out | BOOL |  |  |
| `LL` | out | BOOL |  |  |
| `AlmHH` | out | BOOL |  | annunciated alarms |
| `AlmH` | out | BOOL |  |  |
| `AlmL` | out | BOOL |  |  |
| `AlmLL` | out | BOOL |  |  |
| `AlmBad` | out | BOOL |  |  |
| `ParLim` | out | BOOL |  | limits out of order, no raw or EU span, BadLo above BadHi, a negative hysteresis (0 counts then), SubstMode not 0 or 1, a negative time or one below a cycle (0 = no delay, no filter) |
| `Status` | out | WORD |  | 1 bad, 5 Sim, 6 unacknowledged, 8 Supp, 10 ParLim |
| `PvMeas` | out | REAL |  | before the filter |
| `Unack` | out | BOOL |  |  |

## LibPid

| Pin | Kind | Type | Default | Meaning |
|---|---|---|---|---|
| `Pv` | in | REAL |  |  |
| `PvBad` | in | BOOL |  |  |
| `SpExt` | in | REAL |  | the master's set value (Cas) |
| `TrkOn` | in | BOOL |  |  |
| `TrkVal` | in | REAL |  |  |
| `Sim` | in | BOOL |  | the PV is a first-order loop-back of the block's own output, 30 s |
| `OpReset` | in | BOOL |  | operator pulses; nothing latches here, so both only acknowledge |
| `OpAck` | in | BOOL |  |  |
| `TS` | in | REAL |  | 0 = measured; > 0 = seconds since the last call |
| `OpMode` | in, P | INT | 1 | 1 Man, 2 Auto, 3 Cas |
| `OpSp` | in, P | REAL |  | set value in Auto |
| `OpOut` | in, P | REAL |  | manual output, % |
| `Kp` | in, P | REAL | 2.0 |  |
| `Ti` | in, P | REAL | 120.0 | s; 0 = no I |
| `Td` | in, P | REAL | 0.0 | s |
| `Dir` | in, P | BOOL | TRUE | TRUE direct e = Pv - Sp, FALSE reverse e = Sp - Pv |
| `PvLo` | in, P | REAL | 0.0 |  |
| `PvHi` | in, P | REAL | 100.0 |  |
| `SpLo` | in, P | REAL | 10.0 |  |
| `SpHi` | in, P | REAL | 90.0 |  |
| `SpRate` | in, P | REAL | 10.0 | EU per minute; 0 = no ramp |
| `OutLo` | in, P | REAL | 0.0 | limits in Auto and Cas |
| `OutHi` | in, P | REAL | 100.0 |  |
| `BadAct` | in, P | INT | 1 | 0 hold the output, 1 SafeOut |
| `SafeOut` | in, P | REAL | 0.0 |  |
| `DevLim` | in, P | REAL | 10.0 | deviation alarm, % of span |
| `DevDly` | in, P | REAL | 60.0 | s |
| `Out` | out | REAL |  |  |
| `Sp` | out | REAL |  | ramped set value in force |
| `Mode` | out | INT |  | 1 Man, 2 Auto, 3 Cas |
| `Forced` | out | BOOL |  |  |
| `AtLim` | out | BOOL |  |  |
| `ParLim` | out | BOOL |  | a gain of 0 (the output stands still) or below (turn Dir instead), a span or a pair of limits upside down, an output limit or SafeOut outside 0..100, a negative SpRate or DevLim, BadAct not 0 or 1, a negative time or one below a cycle (0 = no I, no D) |
| `Status` | out | WORD |  | 1 bad PV, 2 forced, 3 Man, 5 Sim, 6 unacknowledged, 8 tracking, 9 Cas, 10 ParLim |
| `Err` | out | REAL |  | % of span |
| `Trk` | out | BOOL |  |  |
| `PvUsed` | out | REAL |  |  |
| `AlmDev` | out | BOOL |  | deviation alarm |
| `Unack` | out | BOOL |  |  |
