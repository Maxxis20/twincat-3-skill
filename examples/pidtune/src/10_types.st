// The data of one tuner (loops.json)
TYPE ST_TunePar :
STRUCT
    Id : INT; // unique number, 1 or more: the group lock holds it
    Tag : STRING(15);
    D0 : REAL := 10.0; // relay amplitude, % of output
    H0 : REAL := 0.5; // least hysteresis, % of span; three times the measured noise if that is more
    TSet : REAL := 30.0; // s steady before the first step
    Band : REAL := 2.0; // steady: error below this, % of span
    TMax : REAL := 1800.0; // s from the start to a result
    Guard : REAL := 10.0; // largest error in the test, % of span
    Rule0 : INT := 1; // rule after the first download
    KpMin : REAL := 0.1; // limits of a proposal and of a typed value
    KpMax : REAL := 20.0;
    TiMin : REAL := 5.0;
    TiMax : REAL := 3600.0;
END_STRUCT
END_TYPE

// What a tuner sees of its loop, in normalised units. The binding fills it in every call.
TYPE ST_TuneIn :
STRUCT
    E : REAL; // error, % of span, positive = the output must rise, whatever the direction of the controller
    PvSp : REAL; // PV minus set value, % of span, for the trend
    Sp : REAL; // set value, % of span
    U : REAL; // output now, %
    OutLo : REAL;
    OutHi : REAL := 100.0;
    Auto : BOOL; // the controller controls, with its own set value
    PvBad : BOOL;
    Spoilt : BOOL; // the set value or the output of the controller was no number in this call: a client wrote it past the pins
    Held : BOOL; // an interlock or something else owns the output
    ManSet : BOOL; // out of Auto the output has an owner already: a manual output of the operator, or the controller's own rule for off
    KeepOut : BOOL; // with a bad PV the controller holds its last output
    HasTd : BOOL; // the controller has a D part
    Kp : REAL; // present tuning: % output per % of span, s, s
    Ti : REAL;
    Td : REAL;
END_STRUCT
END_TYPE

// Everything the pop-up shows and writes. The commands are pulses: the tuner clears them.
TYPE ST_TuneHmi :
STRUCT
    OpStart : BOOL;
    OpAbort : BOOL; // running: abort. Result or aborted: close
    OpApply : BOOL;
    OpUndo : BOOL;
    Rule : INT; // 1 calm PI, 2 fast PI, 3 PID
    Mode : INT; // 1 Man, 2 Auto, 3 Cas; may be written where HasMan
    OpOut : REAL; // manual output; may be written where HasMan
    Kp : REAL; // the tuning in force; may be written while no test runs
    Ti : REAL;
    Td : REAL;
    HasMan : BOOL;
    HasTd : BOOL;
    Pv : REAL; // engineering units
    Sp : REAL;
    Out : REAL;
    Dir : BOOL; // TRUE direct (cooling)
    OutLo : REAL;
    OutHi : REAL;
    PBand : REAL; // proportional band in engineering units, 0 = the controller has none
    Step : INT; // 0 idle, 1 check, 2 settle, 3 relay, 4 result, 9 aborted
    StepT : REAL; // s
    Running : BOOL;
    Cycle : INT;
    Good : INT; // the last cycles that agree, 0 to 3
    Progress : REAL; // %
    Info : STRING(79); // reason of an abort or a refusal, in words
    Fault : BOOL; // Info is such a reason
    Fresh : BOOL; // the result is of this test, not an older one
    Valid : BOOL; // there is a result
    Ku : REAL;
    Tu : REAL;
    Amp : REAL;
    Dz : REAL;
    Hz : REAL;
    PKp : REAL; // proposal
    PTi : REAL;
    PTd : REAL;
    NoD : BOOL; // PID rule without its D part: the dead time of the loop is too long for it
    Turn : REAL; // s from a step of the output until the PV turns, the apparent dead time
    PPBand : REAL;
    DKp : REAL; // change against the present value, %
    DTi : REAL;
    Clamp : BOOL; // a proposal was cut to its limits
    CanUndo : BOOL;
    OldKp : REAL;
    OldTi : REAL;
    OldTd : REAL;
    TimeRes : STRING(23); // of the last result
    TimeApp : STRING(23); // of the last apply or undo
    Undone : BOOL; // the last one of the two was an undo
    D0 : REAL;
    Guard : REAL;
    Win : REAL; // s the trend covers
    PtsE : STRING(1927); // trend, points for a polyline 720 x 300: PV minus set value, full height = 2 x guard
    PtsU : STRING(1927); // 720 x 180: output, full height = 50 %
END_STRUCT
END_TYPE

// One loop of loops.json with its plant model
TYPE ST_LoopPar :
STRUCT
    Tune : ST_TunePar;
    Grp : INT; // loops of one plant: only one tuner at a time
    K : REAL; // plant: gain, % of span per % of output
    Tau : REAL; // s
    Dead : REAL; // dead time, s
    Bias : REAL; // PV at output 0
    Dir : BOOL; // TRUE direct
    Kp : REAL; // tuning after the first download
    Ti : REAL;
    Td : REAL;
    Sp : REAL;
END_STRUCT
END_TYPE

// FALSE for NaN, infinity and everything from 2^40 on, by the bits: a comparison with a NaN stops the PLC, and so does an overflow
FUNCTION F_IsNum : BOOL
VAR_INPUT
    X : REAL;
END_VAR
VAR
    pX : POINTER TO DWORD;
END_VAR
pX := ADR(X);
F_IsNum := (pX^ AND 16#7F800000) < 16#53800000;
END_FUNCTION

// X, or KEEP if X is no number
FUNCTION F_Num : REAL
VAR_INPUT
    X : REAL;
    KEEP : REAL;
END_VAR
IF F_IsNum(X) THEN
    F_Num := X;
ELSE
    F_Num := KEEP;
END_IF
END_FUNCTION

// The memory of a block: where symbols are open over ADS a client can write that too. No number: it becomes Def, and TRUE comes back
FUNCTION F_Fix : BOOL
VAR_INPUT
    pX : POINTER TO REAL;
    Def : REAL;
END_VAR
F_Fix := NOT F_IsNum(pX^);
IF F_Fix THEN
    pX^ := Def;
END_IF
END_FUNCTION

FUNCTION F_FixL : BOOL
VAR_INPUT
    pX : POINTER TO LREAL;
    Def : LREAL;
END_VAR
VAR
    pHi : POINTER TO DWORD; // the upper half: sign and exponent
END_VAR
pHi := pX + 4;
F_FixL := (pHi^ AND 16#7FF00000) >= 16#42700000;
IF F_FixL THEN
    pX^ := Def;
END_IF
END_FUNCTION

// An operator's value that the program changes: written back only when what was read was not what is in force, and only when it is still what was read.
// A value that a client writes in the meantime stays for the next call
FUNCTION F_Put : BOOL
VAR_IN_OUT
    X : REAL;
END_VAR
VAR_INPUT
    TOOK : REAL; // what was read
    NEW : REAL;
END_VAR
VAR
    rNow : REAL;
END_VAR
rNow := X;
F_Put := NOT F_IsNum(TOOK);
IF F_Put THEN
    F_Put := NOT F_IsNum(rNow);
ELSE
    F_Put := NEW <> TOOK AND F_IsNum(rNow);
    IF F_Put THEN
        F_Put := rNow = TOOK;
    END_IF
END_IF
IF F_Put THEN
    X := NEW;
END_IF
END_FUNCTION

// Abort reasons 1 to 10 and 18 to 20, refusals 11 to 17
FUNCTION F_TuneText : STRING(79)
VAR_INPUT
    n : INT;
END_VAR
CASE n OF
    1: F_TuneText := 'aborted by the operator';
    2: F_TuneText := 'PV bad';
    3: F_TuneText := 'PV guard: the PV went too far from the set value';
    4: F_TuneText := 'time limit: the test did not end in time';
    5: F_TuneText := 'the loop left Auto';
    6: F_TuneText := 'interlocked, or tracked by something else';
    7: F_TuneText := 'the cycles are not repeatable';
    8: F_TuneText := 'the loop did not become steady';
    9: F_TuneText := 'output too near its limit';
    10: F_TuneText := 'swing no wider than the hysteresis: nothing to measure';
    11: F_TuneText := 'not started: the loop is not in Auto';
    12: F_TuneText := 'not started: PV bad';
    14: F_TuneText := 'not started: output too near its limit';
    15: F_TuneText := 'not started: interlocked, or tracked by something else';
    16: F_TuneText := 'not started: another loop of this plant is being tuned';
    17: F_TuneText := 'not started: a test is running';
    18: F_TuneText := 'the set value was changed in the test';
    19: F_TuneText := 'the PV is too noisy for this guard: nothing was moved';
    20: F_TuneText := 'a number in the memory of the test was spoiled from outside';
ELSE
    F_TuneText := '';
END_CASE
END_FUNCTION

// The time base: model time in passes of 0.1 s. Normal: real time x Warp. PASSES > 0 is for tests: that many passes in a cycle until
// RunTo, then the model stands still and a test can look at it and change it.
FUNCTION_BLOCK FB_TIME
VAR_INPUT
    Warp : INT := 1; // 1 to 100
    PASSES : INT;
    RunTo : LREAL; // model time, s
END_VAR
VAR_OUTPUT
    nPass : INT; // passes to do in this cycle; the caller adds TS to MT in each
    MT : LREAL; // s since the start
    TS : REAL := 0.1;
END_VAR
VAR
    tNow : TIME;
    tOld : TIME;
    xInit : BOOL;
    rAcc : LREAL;
END_VAR
VAR_TEMP // no client reaches these
    rTo : LREAL;
    nWarp : INT;
END_VAR
F_FixL(ADR(rAcc), 0.0);
F_FixL(ADR(MT), 0.0);
rTo := RunTo; // read once, checked, used
IF F_FixL(ADR(rTo), 0.0) THEN
    RunTo := 0.0;
END_IF
TS := 0.1;
tNow := TIME();
nWarp := LIMIT(1, Warp, 100);
IF Warp <> nWarp THEN
    Warp := nWarp;
END_IF
IF PASSES > 0 THEN
    nPass := 0;
    IF rTo > MT THEN
        nPass := LREAL_TO_INT(MIN((rTo - MT) / 0.1 + 0.499, INT_TO_LREAL(LIMIT(1, PASSES, 400))));
    END_IF
ELSIF xInit THEN
    rAcc := MIN(rAcc + TIME_TO_LREAL(tNow - tOld) / 1000.0 * nWarp, 10.0); // a slow cycle loses time, it does not pile up
    nPass := TRUNC_INT(rAcc / 0.1);
    rAcc := rAcc - nPass * 0.1;
END_IF
tOld := tNow;
xInit := TRUE;
METHOD Tick
MT := MT + 0.1;
END_METHOD
END_FUNCTION_BLOCK
