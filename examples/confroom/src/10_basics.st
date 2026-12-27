// One number of a sensor or a bus link, with its status. Cnt changes with every new reading; a source that stands still is stale.
TYPE ST_Sens :
STRUCT
    Val : REAL;
    Ok : BOOL; // status from the source
    Cnt : UINT;
END_STRUCT
END_TYPE

// A number or a contact that comes over a link. Ok = FALSE: no valid source, and Val says nothing
TYPE ST_Val :
STRUCT
    Val : REAL;
    Ok : BOOL;
END_STRUCT
END_TYPE

TYPE ST_Bit :
STRUCT
    Val : BOOL;
    Ok : BOOL;
END_STRUCT
END_TYPE

TYPE ST_Limit :
STRUCT
    Lo : REAL;
    Hi : REAL;
    Def : REAL;
END_STRUCT
END_TYPE

// Everything a room gets from its field side: the binding of the room fills it in every pass
TYPE ST_RoomIn :
STRUCT
    T : ST_Sens; // °C
    CO2 : ST_Sens; // ppm
    RH : ST_Sens; // %RH
    Pir : ST_Bit;
    Q : ST_Val; // measured airflow, l/s
    Damper : ST_Val; // position of the VAV damper, %
    TSup : ST_Val; // supply air, °C
    PDuct : ST_Val; // Pa
    Run : ST_Bit; // the air handling unit runs
    Sched : BOOL; // the building is in use
    HvFlt : BOOL; // valve fault contacts
    CvFlt : BOOL;
END_STRUCT
END_TYPE

// One entry of rooms.json
TYPE ST_RoomPar :
STRUCT
    Tag : STRING(15);
    Label : STRING(23);
    Seats : INT;
    Area : REAL; // m2
    QMax : REAL; // l/s
    QOcc : REAL;
    QStby : REAL;
    QUnocc : REAL;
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

FUNCTION F_IsNumL : BOOL
VAR_INPUT
    X : LREAL;
END_VAR
VAR
    pX : POINTER TO DWORD;
END_VAR
pX := ADR(X) + 4;
F_IsNumL := (pX^ AND 16#7FF00000) < 16#42700000;
END_FUNCTION

// Memory of a block: a client can write that too. What is no number, or outside Lo..Hi, becomes Def. TRUE = it was spoiled
FUNCTION F_Fix : BOOL
VAR_INPUT
    pX : POINTER TO REAL;
    Lo : REAL;
    Hi : REAL;
    Def : REAL;
END_VAR
VAR
    rX : REAL; // read once: a client can write at any moment
END_VAR
rX := pX^;
F_Fix := NOT F_IsNum(rX);
IF NOT F_Fix THEN
    F_Fix := rX < Lo OR rX > Hi;
END_IF
IF F_Fix THEN
    pX^ := Def;
END_IF
END_FUNCTION

FUNCTION F_FixL : BOOL
VAR_INPUT
    pX : POINTER TO LREAL;
    Lo : LREAL;
    Hi : LREAL;
    Def : LREAL;
END_VAR
VAR
    rX : LREAL;
END_VAR
rX := pX^;
F_FixL := NOT F_IsNumL(rX);
IF NOT F_FixL THEN
    F_FixL := rX < Lo OR rX > Hi;
END_IF
IF F_FixL THEN
    pX^ := Def;
END_IF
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

// A linked number can be used: good status, a number, in its physical range
FUNCTION F_Good : BOOL
VAR_INPUT
    X : ST_Val;
    Lo : REAL;
    Hi : REAL;
END_VAR
F_Good := FALSE;
IF X.Ok AND F_IsNum(X.Val) THEN
    F_Good := X.Val >= Lo AND X.Val <= Hi;
END_IF
END_FUNCTION

// Dew point in °C (Magnus)
FUNCTION F_Dew : REAL
VAR_INPUT
    T : REAL; // 0 to 50 °C
    RH : REAL; // %
END_VAR
VAR
    g : REAL;
END_VAR
g := LN(LIMIT(1.0, RH, 100.0) / 100.0) + 17.62 * T / (243.12 + T);
F_Dew := 243.12 * g / (17.62 - g);
END_FUNCTION

// On-delay in seconds. The pass in which X comes counts as 0 s. A spoiled ET starts it again.
FUNCTION_BLOCK FB_DLY
VAR_INPUT
    X : BOOL;
    DLY : REAL;
    TS : REAL;
END_VAR
VAR_OUTPUT
    Q : BOOL;
    ET : LREAL;
END_VAR
VAR
    xOld : BOOL;
END_VAR
F_FixL(pX := ADR(ET), Lo := 0.0, Hi := 1.0E9, Def := 0.0);
IF NOT X OR NOT xOld THEN
    ET := 0.0;
ELSIF ET < DLY THEN
    ET := ET + TS;
END_IF
xOld := X;
Q := X AND ET >= DLY - 0.0005;
END_FUNCTION_BLOCK

// Q stays for a minute after the last X: a value that was put back in one pass must be seen on a page
FUNCTION_BLOCK FB_SHOW
VAR_INPUT
    X : BOOL;
    TS : REAL;
END_VAR
VAR_OUTPUT
    Q : BOOL;
END_VAR
VAR
    rT : LREAL; // s left
END_VAR
F_FixL(ADR(rT), 0.0, 60.0, 0.0);
rT := SEL(X, MAX(rT - TS, 0.0), 60.0);
Q := rT > 0.0;
END_FUNCTION_BLOCK

// Settings that may be written from anywhere: a row of REALs, each kept inside its limits. No number: the last good value comes back.
// A client can write in the middle of a cycle: each value is read once, checked, and given to pUse; the program uses only that copy. The setting itself is
// written only when it was changed here, so a new value that comes meanwhile stays for the next call.
FUNCTION_BLOCK FB_GUARD
VAR_INPUT
    pX : POINTER TO REAL;
    nX : INT; // at most 40
    pLim : POINTER TO ST_Limit;
    pUse : POINTER TO REAL; // where the checked values go: the same row
END_VAR
VAR_OUTPUT
    Cut : BOOL; // a value was put back or cut in this pass
END_VAR
VAR PERSISTENT
    aOld : ARRAY[0..39] OF REAL;
    xOld : BOOL;
END_VAR
VAR_TEMP // no client reaches these
    i : INT;
    rIn : REAL;
    rNew : REAL;
    xCut : BOOL;
END_VAR
xCut := FALSE;
FOR i := 0 TO MIN(nX, 40) - 1 DO
    rIn := pX[i];
    IF F_IsNum(rIn) THEN
        rNew := LIMIT(pLim[i].Lo, rIn, pLim[i].Hi);
        IF rNew <> rIn THEN
            pX[i] := rNew;
            xCut := TRUE;
        END_IF
    ELSE
        rNew := pLim[i].Def;
        IF xOld THEN
            rNew := LIMIT(pLim[i].Lo, F_Num(aOld[i], rNew), pLim[i].Hi);
        END_IF
        pX[i] := rNew;
        xCut := TRUE;
    END_IF
    pUse[i] := rNew;
    aOld[i] := rNew;
END_FOR
FOR i := MAX(nX, 0) TO 39 DO // not used: no wrong number stays there either
    aOld[i] := 0.0;
END_FOR
xOld := TRUE;
Cut := xCut;
END_FUNCTION_BLOCK

// The time base: model time in passes of 0.5 s. Normal: real time x Warp. PASSES > 0 is for tests: that many passes in a cycle until
// RunTo, then the model stands still and a test can look at it and change it.
FUNCTION_BLOCK FB_TIME
VAR_INPUT
    Warp : INT := 1; // 1 to 300
    PASSES : INT;
    RunTo : LREAL; // model time, s
END_VAR
VAR_OUTPUT
    nPass : INT; // passes to do in this cycle; the caller calls Tick in each
    MT : LREAL; // s since the start
    TS : REAL := 0.5;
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
F_FixL(ADR(rAcc), 0.0, 30.0, 0.0); // memory that is no number
F_FixL(ADR(MT), 0.0, 1.0E11, 0.0);
rTo := RunTo;
IF F_FixL(ADR(rTo), 0.0, 1.0E11, MT) THEN
    RunTo := rTo;
END_IF
TS := 0.5;
tNow := TIME();
nWarp := LIMIT(1, Warp, 300);
IF Warp <> nWarp THEN
    Warp := nWarp;
END_IF
IF PASSES > 0 THEN
    nPass := 0;
    IF rTo > MT THEN
        nPass := LREAL_TO_INT(MIN((rTo - MT) / 0.5 + 0.499, INT_TO_LREAL(LIMIT(1, PASSES, 400))));
    END_IF
ELSIF xInit THEN
    rAcc := MIN(rAcc + TIME_TO_LREAL(tNow - tOld) / 1000.0 * nWarp, 30.0); // a slow cycle loses time, it does not pile up
    nPass := TRUNC_INT(rAcc / 0.5);
    rAcc := rAcc - nPass * 0.5;
END_IF
tOld := tNow;
xInit := TRUE;
METHOD Tick
MT := MT + 0.5;
END_METHOD
END_FUNCTION_BLOCK
