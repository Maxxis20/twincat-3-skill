// The model time that everything works with. No block reads a clock: a second is TS, whatever the wall says.
TYPE ST_Time :
STRUCT
    TS : REAL := 0.1; // s of model time in this pass, 0.1 to 1
    MT : LREAL; // s since the start
    Clk : LREAL; // s of the day
    Day : DINT := 1;
    DayPulse : BOOL; // TRUE in the first pass of a day
END_STRUCT
END_TYPE

// Field signals of one pump
TYPE ST_PumpField :
STRUCT
    RunFb : BOOL;
    OvlOk : BOOL := TRUE; // motor protection healthy
    DrvOk : BOOL := TRUE; // frequency converter healthy
    Seal : BOOL; // seal leak
    Spd : REAL; // speed feedback, %
    Cur : REAL; // A
    Pwr : REAL := -1.0; // kW from the converter; below 0: not measured
END_STRUCT
END_TYPE

TYPE ST_PumpCmd :
STRUCT
    Run : BOOL;
    Rev : BOOL; // reverse
    Spd : REAL; // %
END_STRUCT
END_TYPE

// Everything that comes from the field of one station
TYPE ST_Field :
STRUCT
    LtMa : REAL := 7.2; // level transmitter, mA
    HiFloat : BOOL; // TRUE = lifted
    LoFloat : BOOL := TRUE; // TRUE = lifted; FALSE stops every pump
    OvfSens : BOOL; // sensor at the weir crest
    Flow : REAL; // magnetic flow meter in the rising main, l/s
    FlowOk : BOOL := TRUE; // its status
    Press : REAL; // kPa
    Mains : BOOL := TRUE;
    GenReady : BOOL;
    Supply : BOOL := TRUE; // voltage at the pumps
    P : ARRAY[1..3] OF ST_PumpField;
END_STRUCT
END_TYPE

// The data of one station (stations.json)
TYPE ST_Par :
STRUCT
    Name : STRING(20);
    Area : REAL; // wet well, m2
    QBase : REAL; // mean dry-weather inflow, l/s
    ZOut : REAL; // outlet of the main, m
    MainD : REAL; // m
    K : REAL; // main, m per (l/s)2
    H0 : REAL; // pump, m
    A : REAL; // pump, m per (l/s)2
    QNom : REAL; // one pump at 100 %, l/s
    INom : REAL; // A
    GenMax : INT; // pumps allowed on the generator
    HasDown : BOOL; // there is a station downstream
    Vsd : ARRAY[1..3] OF BOOL;
END_STRUCT
END_TYPE

// What a station sends to the overview and to the station upstream
TYPE ST_Tlm :
STRUCT
    Lvl : REAL;
    Flow : REAL;
    Press : REAL;
    State : INT;
    NRun : INT;
    NFault : INT;
    Prio : INT; // highest active alarm priority, 0 = none
    High : BOOL; // high-level alarm
    M3Day : REAL;
    KwhDay : REAL;
    LStop : REAL; // levels in force
    LStart : REAL;
    LHigh : REAL;
END_STRUCT
END_TYPE

// X, or KEEP if X is no number. By its bits: a mere comparison with a NaN stops the PLC.
FUNCTION F_Num : REAL
VAR_INPUT
    X : REAL;
    KEEP : REAL;
END_VAR
VAR
    pX : POINTER TO DWORD;
END_VAR
pX := ADR(X);
IF (pX^ AND 16#7F800000) >= 16#53800000 THEN
    F_Num := KEEP;
ELSE
    F_Num := X;
END_IF
END_FUNCTION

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

// Memory of a block: where symbols are open over ADS a client can write it, past every input. What is no number, or outside Lo..Hi, becomes Def.
// TRUE = it was spoiled. Def must be a number itself. It reads the variable once: a client can write at any moment. What a client is meant to write (set values) is
// taken into a copy instead, and only the copy is used
FUNCTION F_Fix : BOOL
VAR_INPUT
    pX : POINTER TO REAL;
    Lo : REAL;
    Hi : REAL;
    Def : REAL;
END_VAR
VAR
    rX : REAL;
END_VAR
rX := pX^;
F_Fix := NOT F_IsNum(rX);
IF NOT F_Fix THEN
    F_Fix := rX < Lo OR rX > Hi;
END_IF
IF F_Fix THEN
    pX^ := LIMIT(Lo, F_Num(Def, Lo), Hi);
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
    pBits : POINTER TO DWORD; // the upper half: sign and exponent
END_VAR
rX := pX^;
pBits := ADR(rX) + 4;
F_FixL := (pBits^ AND 16#7FF00000) >= 16#42700000;
IF NOT F_FixL THEN
    F_FixL := rX < Lo OR rX > Hi;
END_IF
IF F_FixL THEN
    pBits := ADR(Def) + 4;
    IF (pBits^ AND 16#7FF00000) >= 16#42700000 THEN
        Def := Lo;
    END_IF
    pX^ := LIMIT(Lo, Def, Hi);
END_IF
END_FUNCTION

// The data of a station are written once. The station uses only the checked copy Keep. A spoiled one comes back from it; TRUE = there was one
FUNCTION F_ParFix : BOOL
VAR_IN_OUT
    Par : ST_Par;
    Keep : ST_Par;
END_VAR
VAR
    p : POINTER TO REAL;
    k : POINTER TO REAL;
    rX : REAL;
    i : INT;
END_VAR
F_ParFix := FALSE;
p := ADR(Par.Area); // nine REALs in a row: Area to INom
k := ADR(Keep.Area);
FOR i := 0 TO 8 DO
    F_Fix(ADR(k[i]), -1.0E6, 1.0E6, 0.0);
    rX := p[i];
    IF F_Fix(ADR(rX), -1.0E6, 1.0E6, k[i]) THEN
        F_ParFix := TRUE;
        p[i] := rX;
    END_IF
    k[i] := rX;
END_FOR
Keep.Name := Par.Name;
Keep.GenMax := Par.GenMax;
Keep.HasDown := Par.HasDown;
Keep.Vsd := Par.Vsd;
END_FUNCTION

// An operator's value that the program puts into its limits: written back only when it was changed here, or was no number. A new value that a client writes
// in the meantime stays
FUNCTION F_Put : BOOL
VAR_IN_OUT
    X : REAL;
END_VAR
VAR_INPUT
    TOOK : REAL; // what was read
    NEW : REAL;
END_VAR
F_Put := NOT F_IsNum(TOOK);
IF NOT F_Put THEN
    F_Put := NEW <> TOOK;
END_IF
IF F_Put THEN
    X := NEW;
END_IF
END_FUNCTION

// On-delay in model seconds. The pass in which X comes counts as 0 s.
FUNCTION_BLOCK FB_DLY
VAR_INPUT
    X : BOOL;
    DLY : LREAL;
    TS : REAL;
END_VAR
VAR_OUTPUT
    Q : BOOL;
    ET : LREAL;
END_VAR
VAR
    xOld : BOOL;
END_VAR
F_FixL(ADR(ET), 0.0, 1.0E9, 0.0); // spoiled: the delay starts again
IF NOT X OR NOT xOld THEN
    ET := 0.0;
ELSIF ET < DLY THEN
    ET := ET + TS;
END_IF
xOld := X;
Q := X AND ET >= DLY - 0.0005;
END_FUNCTION_BLOCK

// How many events lie inside a sliding window. PERSISTENT: the ages of the last 32; standstill of the PLC is not counted.
FUNCTION_BLOCK FB_HIST
VAR_INPUT
    Ev : BOOL; // one event for every pass in which it is TRUE
    Clr : BOOL;
    WIN : LREAL; // s
    TS : REAL;
END_VAR
VAR_OUTPUT
    N : INT;
END_VAR
VAR_OUTPUT PERSISTENT
    aAge : ARRAY[1..32] OF LREAL := [32(1.0E9)]; // s, the newest first
END_VAR
VAR_TEMP // no client reaches these
    i : INT;
END_VAR
FOR i := 1 TO 32 DO // spoiled: as old as the next newer one, the newest as now. Never more starts than allowed
    F_FixL(ADR(aAge[i]), 0.0, 1.1E9, SEL(i > 1, 0.0, aAge[MAX(i - 1, 1)]));
END_FOR
IF Ev THEN
    FOR i := 32 TO 2 BY -1 DO
        aAge[i] := aAge[i - 1];
    END_FOR
    aAge[1] := 0.0;
END_IF
N := 0;
FOR i := 1 TO 32 DO
    IF Clr THEN
        aAge[i] := 1.0E9;
    END_IF
    IF aAge[i] < WIN THEN
        N := N + 1;
    END_IF
    IF aAge[i] < 1.0E9 THEN
        aAge[i] := aAge[i] + TS;
    END_IF
END_FOR
END_FUNCTION_BLOCK

// A quantity from a rate: total, today, yesterday. DIV 1000: l/s to m3; 3600: kW to kWh. PERSISTENT.
FUNCTION_BLOCK FB_TOTAL
VAR_INPUT
    Rate : REAL;
    DIV_ : LREAL := 1000.0;
    DayPulse : BOOL;
    TS : REAL;
END_VAR
VAR_OUTPUT PERSISTENT
    Total : LREAL;
    Today : LREAL;
    Prev : LREAL; // yesterday, frozen at midnight
END_VAR
VAR PERSISTENT
    aKeep : ARRAY[1..3] OF LREAL; // the three once more: a spoiled one comes back from here, nothing is lost
END_VAR
VAR
    rX : LREAL;
END_VAR
VAR_TEMP // no client reaches these
    i : INT;
END_VAR
FOR i := 1 TO 3 DO
    F_FixL(ADR(aKeep[i]), -1.0E11, 1.0E11, 0.0);
END_FOR
F_FixL(ADR(Total), -1.0E11, 1.0E11, aKeep[1]);
F_FixL(ADR(Today), -1.0E11, 1.0E11, aKeep[2]);
F_FixL(ADR(Prev), -1.0E11, 1.0E11, aKeep[3]);
IF DayPulse THEN
    Prev := Today;
    Today := 0.0;
END_IF
rX := F_Num(Rate, 0.0) * TS / DIV_;
Total := Total + rX;
Today := Today + rX;
aKeep[1] := Total;
aKeep[2] := Today;
aKeep[3] := Prev;
END_FUNCTION_BLOCK

// The time base. Normal: real time x Warp, cut into passes of 0.1 to 1 s. STEP > 0 is for tests: as fast as it goes, PASSES passes of
// STEP seconds in a cycle until RunTo, then the model stands still and a test can look at it and change it.
FUNCTION_BLOCK FB_TIME
VAR_INPUT
    Warp : INT := 1; // 1 to 600
    STEP : REAL; // s
    PASSES : INT := 40;
    RunTo : LREAL; // model time, s
END_VAR
VAR_OUTPUT
    nPass : INT; // passes to do in this cycle; the caller calls Tick before each
END_VAR
VAR_OUTPUT PERSISTENT
    Tm : ST_Time; // goes on after a restart where it stood; a real plant sets Clk and Day from the clock of the controller
END_VAR
VAR
    tNow : TIME;
    tOld : TIME;
    xInit : BOOL;
    rAcc : LREAL;
    rMT : LREAL; // time and clock of the last pass once more
    rClk : LREAL;
END_VAR
VAR_TEMP
    rTo : LREAL;
    rStep : REAL;
    nWarp : INT;
END_VAR
F_FixL(ADR(rMT), 0.0, 1.0E11, 0.0);
F_FixL(ADR(rClk), 0.0, 86400.0, 0.0);
F_FixL(ADR(Tm.MT), 0.0, 1.0E11, rMT);
F_FixL(ADR(Tm.Clk), 0.0, 86400.0, rClk);
F_FixL(ADR(rAcc), 0.0, 1000.0, 0.0);
rTo := RunTo; // read once, checked, used
IF F_FixL(ADR(rTo), 0.0, 1.0E11, Tm.MT) THEN
    RunTo := rTo;
END_IF
rStep := STEP;
IF F_Fix(ADR(rStep), 0.0, 1.0, 0.0) THEN
    STEP := rStep;
END_IF
IF rStep > 0.0 THEN
    rStep := MAX(rStep, 0.1); // the blocks are made for passes of 0.1 to 1 s
END_IF
F_Fix(ADR(Tm.TS), 0.0, 1.0, 1.0);
tNow := TIME();
nWarp := LIMIT(1, Warp, 600);
IF Warp <> nWarp THEN
    Warp := nWarp;
END_IF
IF rStep > 0.0 THEN
    Tm.TS := rStep;
    nPass := 0;
    IF rTo > Tm.MT THEN
        nPass := LREAL_TO_INT(MIN((rTo - Tm.MT) / rStep + 0.499, INT_TO_LREAL(LIMIT(1, PASSES, 400))));
    END_IF
ELSIF xInit THEN
    Tm.TS := LIMIT(0.1, INT_TO_REAL(nWarp) / 60.0, 1.0);
    rAcc := MIN(rAcc + TIME_TO_LREAL(tNow - tOld) / 1000.0 * nWarp, 100.0 * Tm.TS); // a slow cycle loses time, it does not pile up
    nPass := TRUNC_INT(rAcc / Tm.TS);
    rAcc := rAcc - nPass * Tm.TS;
END_IF
tOld := tNow;
xInit := TRUE;
METHOD Tick
Tm.MT := Tm.MT + Tm.TS;
Tm.Clk := Tm.Clk + Tm.TS;
Tm.DayPulse := Tm.Clk >= 86400.0;
IF Tm.DayPulse THEN
    Tm.Clk := Tm.Clk - 86400.0;
    Tm.Day := Tm.Day + 1;
END_IF
rMT := Tm.MT;
rClk := Tm.Clk;
END_METHOD
END_FUNCTION_BLOCK
