// For the tests only: a recorder, and six separate copies of Station 1, each with its own plant model and its own time.
// A copy stands still until a test moves RunTo, so the copies cost nothing in normal running. Delete this file and the call of RIGS and
// REC in MAIN for a real plant; the same for SLOW, called in RIGS.

// Every change of the picture of a station: time, true level, bits. The last 1000 changes, read by a test in one go.
FUNCTION_BLOCK FB_REC
VAR_INPUT
    Tm : ST_Time;
    Lvl : LREAL;
    QIn : REAL; // true inflow
END_VAR
VAR_IN_OUT
    Sta : FB_STATION;
END_VAR
VAR_OUTPUT
    N : DINT; // changes so far; the newest is at (N - 1) MOD 1000
    aTime : ARRAY[0..999] OF LREAL;
    aL : ARRAY[0..999] OF REAL;
    aM : ARRAY[0..999] OF DWORD;
    LMin : LREAL := 99.0;
    LMax : LREAL;
    SpdMin : REAL := 999.0; // lowest speed set value while a converter pump runs
    FlushMax : LREAL; // highest count of the flush hours
    aSeen : ARRAY[1..37] OF BOOL; // alarms that were active at any time since the cold start
    QErr : LREAL; // largest error of the inflow estimate, l/s, where it is also above 10 %
END_VAR
VAR
    m : DWORD;
    mOld : DWORD := 16#FFFFFFFF;
END_VAR
VAR_TEMP // no client reaches these
    k : INT;
    i : INT;
END_VAR
F_FixL(ADR(LMin), 0.0, 100.0, Lvl); // memory that is no number
F_FixL(ADR(LMax), 0.0, 100.0, Lvl);
F_Fix(ADR(SpdMin), 0.0, 1000.0, 999.0);
F_FixL(ADR(FlushMax), 0.0, 1.0E6, 0.0);
F_FixL(ADR(QErr), 0.0, 1.0E6, 0.0);
N := MAX(N, 0); // an index is made of it
m.0 := Sta.F.P[1].RunFb;
m.1 := Sta.F.P[2].RunFb;
m.2 := Sta.F.P[3].RunFb;
m.3 := Sta.P1.Busy;
m.4 := Sta.P2.Busy;
m.5 := Sta.P3.Busy;
m.6 := Sta.P1.Fault;
m.7 := Sta.P2.Fault;
m.8 := Sta.P3.Fault;
m.9 := Sta.P1.Avail;
m.10 := Sta.P2.Avail;
m.11 := Sta.P3.Avail;
m.12 := Sta.Storm;
m.13 := Sta.Bk.Act;
m.14 := Sta.Chk.Fault;
m.15 := Sta.Hold;
m.16 := Sta.Pd.nStep > 0;
m.17 := Sta.F.OvfSens;
m.18 := Sta.Ovf.Act;
m.19 := Sta.High;
m.20 := Sta.F.HiFloat;
m.21 := Sta.F.LoFloat;
m.22 := Sta.F.Supply;
m.23 := Sta.P1.Cmd.Rev OR Sta.P2.Cmd.Rev;
m.24 := Sta.Phase = 3;
m.25 := Sta.P2.CapWarn;
m.26 := Sta.P2.CapAlm;
m.27 := Sta.P1.DryStop;
IF m <> mOld THEN
    k := DINT_TO_INT(N MOD 1000);
    aTime[k] := Tm.MT;
    aL[k] := LREAL_TO_REAL(Lvl);
    aM[k] := m;
    N := N + 1;
    mOld := m;
END_IF
FOR i := 1 TO 37 DO
    aSeen[i] := aSeen[i] OR Sta.aAlm[i];
END_FOR
LMin := MIN(LMin, Lvl);
LMax := MAX(LMax, Lvl);
IF Sta.Phase > 0 AND NOT Sta.P1.Busy AND NOT Sta.P2.Busy THEN
    SpdMin := MIN(SpdMin, Sta.SpdReq);
END_IF
FlushMax := MAX(FlushMax, Sta.FlushAcc);
IF Sta.Inflow.Ok AND ABS(Sta.Inflow.QIn - QIn) > MAX(0.5, 0.1 * QIn) THEN
    QErr := MAX(QErr, ABS(Sta.Inflow.QIn - QIn));
END_IF
END_FUNCTION_BLOCK

FUNCTION_BLOCK FB_RIG
VAR_INPUT
    Cold : BOOL := TRUE; // test: as after the first download; the block clears it
    nPar : INT := 1; // station whose data it takes
END_VAR
VAR_OUTPUT
    Clock : FB_TIME := (STEP := 1.0);
    W : FB_WELL;
    Sta : FB_STATION;
    Rec : FB_REC;
END_VAR
VAR_TEMP // no client reaches these
    i : INT;
    nTo : INT;
END_VAR
IF Cold THEN // over the used blocks goes the image of blocks that were never called
    MEMCPY(ADR(Clock), ADR(FRESH.Clock), SIZEOF(Clock));
    MEMCPY(ADR(W), ADR(FRESH.W), SIZEOF(W));
    MEMCPY(ADR(Sta), ADR(FRESH.Sta), SIZEOF(Sta));
    MEMCPY(ADR(Rec), ADR(FRESH.Rec), SIZEOF(Rec));
    W.Par := C.stations[nPar];
    Sta.Par := C.stations[nPar];
    Cold := FALSE;
END_IF
Clock();
nTo := LIMIT(0, Clock.nPass, 400);
FOR i := 1 TO nTo DO
    Clock.Tick();
    W.Cmd[1] := Sta.P1.Cmd;
    W.Cmd[2] := Sta.P2.Cmd;
    W.Cmd[3] := Sta.P3.Cmd;
    W(Tm := Clock.Tm);
    Sta(F := W.F, Tm := Clock.Tm);
    Rec(Tm := Clock.Tm, Lvl := W.Lvl, QIn := W.QIn, Sta := Sta);
END_FOR
END_FUNCTION_BLOCK

// GVL FRESH
VAR_GLOBAL
    Clock : FB_TIME := (STEP := 1.0); // never called: the picture of a cold start
    W : FB_WELL;
    Sta : FB_STATION;
    Rec : FB_REC;
    Tl : FB_TLM;
END_VAR

// The overflow record alone, 3 million passes of 0.1 s: an overflow of 3.5 days in some seconds. xRun makes every cycle long
PROGRAM SLOW
VAR
    xRun : BOOL;
    n : DINT;
    O : FB_OVERFLOW;
    Tm : ST_Time := (TS := 0.1);
END_VAR
VAR_TEMP
    i : INT;
END_VAR
IF xRun THEN
    FOR i := 1 TO 5000 DO
        O(Sens := n < 3000000, Lvl := C.weir_crest + 0.05, LtFault := FALSE, Tm := Tm);
        n := n + 1;
    END_FOR
    xRun := n < 3005000;
END_IF
END_PROGRAM

PROGRAM RIGS
VAR
    R1 : FB_RIG;
    R2 : FB_RIG;
    R3 : FB_RIG;
    R4 : FB_RIG;
    R5 : FB_RIG;
    R6 : FB_RIG;
END_VAR
R1();
R2();
R3();
R4();
R5();
R6();
SLOW();
END_PROGRAM
