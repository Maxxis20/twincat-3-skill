// Time is counted in passes of 0.1 s, as whole numbers: a time can then be wrong, but never be "not a number". No block reads a clock.
// For a real line: one pass in every cycle of a 100 ms task.

// The time base. Normal: real time x Warp (1 to 60). STEP = TRUE is for tests: PASSES passes in a cycle until RunTo, then the line stands still
// and a test can look at it and change it.
FUNCTION_BLOCK FB_TIME
VAR_INPUT
    Warp : INT := 1;
    STEP : BOOL;
    PASSES : INT := 40;
    RunTo : DINT; // pass
END_VAR
VAR_OUTPUT
    nPass : INT; // passes to do in this cycle; the caller calls Tick before each
END_VAR
VAR_OUTPUT PERSISTENT
    MT : DINT; // passes since the cold start
END_VAR
VAR
    tNow : TIME;
    tOld : TIME;
    xInit : BOOL;
    nAcc : DINT; // ms
END_VAR
VAR_TEMP // no client reaches these
    nWarp : INT;
    nIn : INT;
    nMs : DINT;
    n : DINT;
END_VAR
tNow := TIME();
nIn := Warp; // read once: a client can write at any moment
nWarp := LIMIT(1, nIn, 60);
IF nWarp <> nIn THEN
    Warp := nWarp;
END_IF
n := 0;
IF STEP THEN
    n := RunTo;
    n := LIMIT(0, SEL(n > MT, 0, n - MT), LIMIT(1, INT_TO_DINT(PASSES), 500));
ELSIF xInit THEN
    nMs := LIMIT(0, nAcc, 100) + LIMIT(0, TIME_TO_DINT(tNow - tOld), 100) * nWarp; // a slow cycle loses time, it does not pile up
    n := nMs / 100;
    nAcc := nMs - n * 100;
END_IF
nPass := DINT_TO_INT(n);
tOld := tNow;
xInit := TRUE;
METHOD Tick
IF MT < 0 OR MT > 2000000000 THEN
    MT := 0;
END_IF
MT := MT + 1;
END_METHOD
END_FUNCTION_BLOCK

// FALSE for NaN, infinity and everything from 2^40 on, by the bits: a mere comparison with a NaN stops the PLC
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

FUNCTION F_NumL : LREAL
VAR_INPUT
    X : LREAL;
    KEEP : LREAL;
END_VAR
VAR
    pX : POINTER TO LWORD;
END_VAR
pX := ADR(X);
IF (pX^ AND 16#7FF0000000000000) < 16#4270000000000000 THEN
    F_NumL := X;
ELSE
    F_NumL := KEEP;
END_IF
END_FUNCTION

// Q when X has been TRUE in N passes one after the other
FUNCTION_BLOCK FB_DLY
VAR_INPUT
    X : BOOL;
    N : DINT;
END_VAR
VAR_OUTPUT
    Q : BOOL;
    nOn : DINT;
END_VAR
IF NOT X OR nOn < 0 THEN
    nOn := 0;
END_IF
IF X AND nOn < 1000000000 THEN
    nOn := nOn + 1;
END_IF
Q := X AND nOn >= N;
END_FUNCTION_BLOCK

// Random numbers that repeat from run to run (Lehmer, 48271 mod 2^31 - 1)
FUNCTION_BLOCK FB_RND
VAR_INPUT PERSISTENT
    Seed : LINT := 1;
END_VAR
METHOD Draw : LREAL // above 0, below 1
VAR
    n : LINT;
END_VAR
n := Seed;
IF n < 1 OR n > 2147483646 THEN
    n := 1;
END_IF
n := (n * 48271) MOD 2147483647;
Seed := n;
Draw := LINT_TO_LREAL(n) / 2147483647.0;
END_METHOD
// passes until something happens that comes every rMin minutes on average
METHOD Wait : DINT
VAR_INPUT
    rMin : LREAL;
END_VAR
Wait := 1 + LREAL_TO_DINT(-LN(Draw()) * MIN(MAX(F_NumL(rMin, 1.0), 0.01), 100000.0) * 600.0);
END_METHOD
END_FUNCTION_BLOCK

// One event. Src: number of the machine in the line, 0 = the line. Code: see FB_EVTS
TYPE ST_Evt :
STRUCT
    MT : DINT;
    Src : INT;
    Code : INT;
    Val : DINT;
END_STRUCT
END_TYPE

// The event log: a ring of the last 200. PERSISTENT.
// Codes: 1 state (the new one), 2 command refused (command x 10000 + state x 100 + reason), 3 unit mode, 4 change of mode refused (mode x 100 + state),
// 5 step of the line, 6 command to the line refused (command x 100 + reason), 7 shift closed (shift), 8 alarm, 9 warning, 10 product loaded,
// 11 source on or off
FUNCTION_BLOCK FB_EVTS
VAR_OUTPUT PERSISTENT
    aE : ARRAY[0..199] OF ST_Evt;
    N : DINT; // events so far; the newest is at (N - 1) MOD 200
END_VAR
METHOD Put
VAR_INPUT
    MT : DINT;
    Src : INT;
    Code : INT;
    Val : DINT;
END_VAR
VAR
    k : DINT;
    nNow : DINT;
END_VAR
nNow := N; // read once: a client can write at any moment, and it becomes an index
IF nNow < 0 OR nNow > 2000000000 THEN
    nNow := 0;
END_IF
k := nNow MOD 200;
aE[k].MT := MT;
aE[k].Src := Src;
aE[k].Code := Code;
aE[k].Val := Val;
N := nNow + 1;
END_METHOD
END_FUNCTION_BLOCK
