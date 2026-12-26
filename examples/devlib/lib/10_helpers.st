// Seconds since the last call. OVR > 0: the caller says how many seconds passed (a test that runs faster than real time).
// 0 in the first call, never more than 1 s.
FUNCTION_BLOCK INTERNAL LibCycle
VAR_INPUT
    OVR : REAL;
END_VAR
VAR_OUTPUT
    TS : LREAL;
    Bad : BOOL; // OVR is no number
END_VAR
VAR
    tNow : TIME;
    tOld : TIME;
    xInit : BOOL;
END_VAR
VAR_TEMP
    rOvr : REAL;
END_VAR
tNow := TIME();
rOvr := OVR;
Bad := NOT LibIsNum(rOvr);
rOvr := LibNum(rOvr, 0.0); // no number: the block measures, and shows it as ParLim
IF NOT xInit THEN
    TS := 0.0;
ELSIF rOvr > 0.0 THEN
    TS := MIN(REAL_TO_LREAL(rOvr), 1.0);
ELSE
    TS := MIN(TIME_TO_LREAL(tNow - tOld) / 1000.0, 1.0);
END_IF
tOld := tNow;
xInit := TRUE;
END_FUNCTION_BLOCK

// On-delay in seconds. The cycle in which X comes counts as 0 s, so it is never early. Not called = it holds.
FUNCTION_BLOCK INTERNAL LibDelay
VAR_INPUT
    X : BOOL;
    DLY : LREAL;
    TS : LREAL;
END_VAR
VAR_OUTPUT
    Q : BOOL;
    ET : LREAL;
END_VAR
VAR
    xOld : BOOL;
END_VAR
VAR_TEMP
    rTime : LREAL;
    rDly : LREAL;
END_VAR
rTime := MAX(LibNumL(ET, 0.0), 0.0); // memory that is no number or negative, written from outside: the delay starts again
rDly := DLY;
IF NOT X OR NOT xOld THEN
    rTime := 0.0;
ELSIF rTime < rDly THEN
    rTime := rTime + TS;
END_IF
xOld := X;
ET := rTime;
Q := X AND rTime >= rDly - 0.0005;
END_FUNCTION_BLOCK

// Rising edge of a button or an operator pulse. A signal that is there in the first call is not an edge.
FUNCTION_BLOCK INTERNAL LibEdge
VAR_INPUT
    X : BOOL;
END_VAR
VAR_OUTPUT
    Q : BOOL;
END_VAR
VAR
    xOld : BOOL := TRUE;
END_VAR
Q := X AND NOT xOld;
xOld := X;
END_FUNCTION_BLOCK

// FALSE for NaN, infinity and everything from 2^40 (1.1E12) on, by the bits: a comparison with a NaN is an exception (FPU invalid operation)
// that stops the PLC, and so is the overflow of a product with 3E38 in it.
FUNCTION INTERNAL LibIsNum : BOOL
VAR_INPUT
    X : REAL;
END_VAR
VAR
    pBits : POINTER TO DWORD;
END_VAR
pBits := ADR(X);
LibIsNum := (pBits^ AND 16#7F800000) < 16#53800000;
END_FUNCTION

// X, or the value in force when X is no number
FUNCTION INTERNAL LibNum : REAL
VAR_INPUT
    X : REAL;
    KEEP : REAL;
END_VAR
IF LibIsNum(X) THEN
    LibNum := X;
ELSE
    LibNum := KEEP;
END_IF
END_FUNCTION

// The same for LREAL, by its upper half: the memory of the blocks. Where symbols are open over ADS, a client can write a NaN there, past every pin.
FUNCTION INTERNAL LibIsNumL : BOOL
VAR_INPUT
    X : LREAL;
END_VAR
VAR
    pBits : POINTER TO DWORD;
END_VAR
pBits := ADR(X) + 4;
LibIsNumL := (pBits^ AND 16#7FF00000) < 16#42700000;
END_FUNCTION

FUNCTION INTERNAL LibNumL : LREAL
VAR_INPUT
    X : LREAL;
    KEEP : LREAL;
END_VAR
IF LibIsNumL(X) THEN
    LibNumL := X;
ELSE
    LibNumL := KEEP;
END_IF
END_FUNCTION

// A parameter that takes no NaN and no infinity: the last good number goes back into the pin. One would stop the PLC at the first comparison, and a
// persistent pin brings it back after every restart. The pin is read once in a call, and the block uses only Old, the number that was checked: a client
// can write into the pin at any moment, also between two lines of the block. Old: start with the default of the pin.
FUNCTION_BLOCK INTERNAL LibKeep
VAR_IN_OUT
    X : REAL;
END_VAR
VAR_INPUT PERSISTENT
    Old : REAL;
END_VAR
VAR_OUTPUT
    Bad : BOOL; // this call
END_VAR
VAR_TEMP
    rX : REAL;
END_VAR
rX := X;
Bad := NOT LibIsNum(rX);
IF NOT LibIsNum(rX) THEN
    rX := LibNum(Old, 0.0); // 0: both spoiled
    X := rX;
END_IF
Old := rX;
END_FUNCTION_BLOCK

// An operator value that the block may change. It is written back only when the block did change it, or what it took was no number, and only while the pin
// still holds what the block took: a new value that a client writes in the meantime stays, and the next call takes it.
FUNCTION INTERNAL LibPut : BOOL
VAR_IN_OUT
    X : REAL;
END_VAR
VAR_INPUT
    TOOK : REAL;
    NEW : REAL;
END_VAR
VAR
    rNow : REAL;
END_VAR
LibPut := FALSE;
rNow := X;
IF NOT LibIsNum(TOOK) THEN
    LibPut := NOT LibIsNum(rNow);
ELSIF LibIsNum(rNow) THEN
    LibPut := rNow = TOOK AND NEW <> TOOK;
END_IF
IF LibPut THEN
    X := NEW;
END_IF
END_FUNCTION
