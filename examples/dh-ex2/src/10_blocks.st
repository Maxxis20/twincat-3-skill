// TRUE for a number, FALSE for NaN, infinite and everything from 2^40 on. The bits are tested: a comparison with a NaN stops the PLC
FUNCTION F_FINITE : BOOL
VAR_INPUT
    X : REAL;
END_VAR
VAR
    pX : POINTER TO DWORD;
END_VAR
pX := ADR(X);
F_FINITE := (pX^ AND 16#7F800000) < 16#53800000;
END_FUNCTION

// The same for LREAL, by its upper half
FUNCTION F_FINITE_L : BOOL
VAR_INPUT
    X : LREAL;
END_VAR
VAR
    pX : POINTER TO ARRAY[0..1] OF DWORD;
END_VAR
pX := ADR(X);
F_FINITE_L := (pX^[1] AND 16#7FF00000) < 16#42700000;
END_FUNCTION

// Takes a set value over into the copy that the controller uses. A client can write a set value at any moment, also in the middle of a cycle:
// so it is read once, and only what was read is checked and used. No number (NaN, infinite, above 2^40, or so near 0, below about 1E-6, that
// dividing by it overflows): the copy keeps the last good one, and the set value gets it back
FUNCTION F_TAKE : BOOL
VAR_INPUT
    pSet : POINTER TO DWORD; // ADR of the REAL that clients write
    pCopy : POINTER TO DWORD; // ADR of the copy
END_VAR
VAR
    dwNew : DWORD;
    dwSize : DWORD;
END_VAR
dwNew := pSet^;
dwSize := dwNew AND 16#7FFFFFFF;
F_TAKE := dwSize = 0 OR (dwSize >= 16#35800000 AND dwSize < 16#53800000);
IF F_TAKE THEN
    pCopy^ := dwNew;
ELSE
    pSet^ := pCopy^;
END_IF
END_FUNCTION

// A sensor. What is no number reads as -999: outside every range, so it is a sensor fault and never reaches a comparison
FUNCTION_BLOCK FB_SENSOR
VAR_INPUT
    X : REAL;
END_VAR
VAR_OUTPUT
    Y : REAL;
END_VAR
Y := -999.0;
IF F_FINITE(X) THEN
    Y := X;
END_IF
END_FUNCTION_BLOCK

// First-order low-pass. The first call takes the input as it is. The memory is LREAL: in REAL the steps of a slow filter become smaller than the
// last digit, and it stands still before it is there (900 s: 0.04 K short in a cycle of 10 ms, 0.9 K in one of 1 ms, test F).
// A client can write its memory: a spoiled one comes back from the copy.
FUNCTION_BLOCK FB_LAG1
VAR_INPUT
    X : REAL;
    TAU : REAL; // time constant, s
    TS : REAL; // time since the last call, s
END_VAR
VAR_OUTPUT
    Y : REAL;
END_VAR
VAR
    xInit : BOOL;
    rMem : LREAL;
    rMemOld : LREAL; // the memory once more
END_VAR
IF NOT F_FINITE_L(rMemOld) THEN
    rMemOld := X;
END_IF
IF NOT F_FINITE_L(rMem) THEN
    rMem := rMemOld;
END_IF
IF NOT xInit OR TAU <= TS THEN
    rMem := X;
    xInit := TRUE;
ELSE
    rMem := rMem + (X - rMem) * TS / TAU;
END_IF
rMemOld := rMem;
Y := LREAL_TO_REAL(rMem);
END_FUNCTION_BLOCK

// On-delay in seconds. The time is LREAL: summed up in REAL an hour came 3 s early in a cycle of 10 ms and 71 s late in one of 1 ms
FUNCTION_BLOCK FB_DELAY
VAR_INPUT
    X : BOOL;
    DELAY : REAL; // s
    TS : REAL;
END_VAR
VAR_OUTPUT
    Q : BOOL;
END_VAR
VAR
    rT : LREAL;
END_VAR
IF NOT X OR NOT F_FINITE_L(rT) THEN
    rT := 0.0;
ELSIF rT < DELAY THEN
    rT := rT + TS;
END_IF
Q := X AND rT >= DELAY;
END_FUNCTION_BLOCK

// PI controller, heating direction: the output rises when PV is below SP. Gain = 100 / proportional band.
// Anti wind-up: the integral stands still while the output is at 0 or 100 % and the error pushes further that way. It is never set from the output limit: one bad sample of PV would move it by up to 100 %.
// It is LREAL for the same reason as the filter: with TI 600 s in a cycle of 1 ms it stood still in REAL.
FUNCTION_BLOCK FB_PI
VAR_INPUT
    PV : REAL;
    SP : REAL;
    EN_CTRL : BOOL; // FALSE: output 0 %, integral cleared
    PBAND : REAL; // proportional band, degC for 100 %
    TI : REAL; // integral time, s; 0 = P only
    DZ : REAL; // dead band, degC
    TS : REAL;
END_VAR
VAR_OUTPUT
    Y : REAL; // 0...100 %
END_VAR
VAR
    rErr : REAL;
    rKp : REAL;
    rI : LREAL;
    rIOld : LREAL; // the integral once more, written together with it: a difference shows that a client has written one of them
    rStep : LREAL; // what the integral would move in this call
    rYOld : REAL; // the output once more
    xNew : BOOL;
END_VAR
xNew := NOT F_FINITE_L(rI) OR NOT F_FINITE_L(rIOld); // spoiled from outside: worked out again below, so that the valve stays where it is
IF NOT xNew THEN
    xNew := rI <> rIOld;
END_IF
IF xNew THEN
    rI := 0.0;
END_IF
IF NOT F_FINITE(rYOld) THEN
    rYOld := SEL(F_FINITE(Y), 0.0, Y);
END_IF
IF NOT EN_CTRL OR PBAND <= 0.0 THEN
    rI := 0.0;
    rIOld := 0.0;
    Y := 0.0;
    rYOld := 0.0;
    RETURN;
END_IF
rErr := SP - PV;
IF ABS(rErr) < DZ THEN
    rErr := 0.0;
END_IF
rKp := 100.0 / PBAND;
IF xNew THEN
    rI := rYOld - rKp * rErr;
END_IF
IF TI > 0.0 THEN
    rStep := rKp * rErr * TS / TI;
    IF NOT (rYOld >= 100.0 AND rStep > 0.0) AND NOT (rYOld <= 0.0 AND rStep < 0.0) THEN
        rI := rI + rStep;
    END_IF
ELSE
    rI := 0.0;
END_IF
rIOld := rI;
Y := LREAL_TO_REAL(LIMIT(0.0, rKp * rErr + rI, 100.0));
rYOld := Y;
END_FUNCTION_BLOCK

// Three-point heating curve at -20 / 0 / +20 degC outdoor, end values held outside, then cut to TSMIN ... TSMAX
FUNCTION_BLOCK FB_CURVE3
VAR_INPUT
    X : REAL;
    YN20 : REAL;
    Y0 : REAL;
    YP20 : REAL;
    TSMIN : REAL;
    TSMAX : REAL;
END_VAR
VAR_OUTPUT
    Y : REAL;
END_VAR
VAR
    rX : REAL;
END_VAR
rX := LIMIT(-20.0, X, 20.0);
IF rX < 0.0 THEN
    Y := Y0 + (Y0 - YN20) * rX / 20.0;
ELSE
    Y := Y0 + (YP20 - Y0) * rX / 20.0;
END_IF
Y := LIMIT(TSMIN, Y, TSMAX);
END_FUNCTION_BLOCK

// Seconds since the last call, 0 at the first call, at most 1. SPEED 10 makes controller and plant run ten times faster (tests).
// SPEED is held at 1 to 100: with 0 or less the time would stand still, and no delayed alarm would ever come
FUNCTION_BLOCK FB_CYCLE
VAR_INPUT
    SPEED : REAL;
END_VAR
VAR_OUTPUT
    TS : REAL;
END_VAR
VAR
    tOld : TIME;
    tNow : TIME;
    xInit : BOOL;
END_VAR
tNow := TIME();
IF xInit THEN
    TS := LIMIT(0.0, LIMIT(1.0, SPEED, 100.0) * TIME_TO_REAL(tNow - tOld) / 1000.0, 1.0);
END_IF
tOld := tNow;
xInit := TRUE;
END_FUNCTION_BLOCK

// Teaching model of the substation, not calibrated. No I/O: it turns the commands into the three temperatures.
// Hot water exchanger: TE1 -> 8 + 82 v / (v + 3.66 (1 + tap)), cold water 8, primary 90 degC, lag 8 s.
// Heating exchanger: TE2A -> 25 + 70 v / (v + 60), return 25, primary 95 degC, lag 30 s; without P2 it settles at 20.
// P1 is the circulation pump: hot water flows through its exchanger without it.
FUNCTION_BLOCK FB_DH_PLANT
VAR_INPUT
    TV1 : REAL; // valve commands, %
    TV2 : REAL;
    P1 : BOOL; // pump commands
    P2 : BOOL;
    TOUT : REAL; // outdoor temperature, degC
    TAP : REAL; // hot water tapping, l/min
    P1_TRIP : BOOL; // motor protection tripped
    P2_TRIP : BOOL;
    TS : REAL;
    HOLD : BOOL; // the model stands still: its three temperatures stay as they are, or as a test writes them
END_VAR
VAR_OUTPUT
    TE2B : REAL := -5.0; // the start value of SIM_TOUT: the controller reads it one cycle before the first call, and its filter is slow
    TE1 : REAL;
    TE2A : REAL;
    P1_ON : BOOL;
    P2_ON : BOOL;
END_VAR
VAR
    fbTe1 : FB_LAG1;
    fbTe2 : FB_LAG1;
    rV1 : REAL;
    rV2 : REAL;
    rT2 : REAL;
END_VAR
IF HOLD THEN
    RETURN;
END_IF
TE2B := LIMIT(-50.0, TOUT, 50.0);
P1_ON := P1 AND NOT P1_TRIP;
P2_ON := P2 AND NOT P2_TRIP;
rV1 := LIMIT(0.0, TV1, 100.0);
rV2 := LIMIT(0.0, TV2, 100.0);
fbTe1(X := 8.0 + 82.0 * rV1 / (rV1 + 3.66 * (1.0 + LIMIT(0.0, TAP, 30.0))), TAU := 8.0, TS := TS, Y => TE1);
rT2 := 20.0;
IF P2_ON THEN
    rT2 := 25.0 + 70.0 * rV2 / (rV2 + 60.0);
END_IF
fbTe2(X := rT2, TAU := 30.0, TS := TS, Y => TE2A);
END_FUNCTION_BLOCK
