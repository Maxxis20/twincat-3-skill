// For the tests only: separate copies of a room and of the floor, each with its own time. A copy stands still until a test moves RunTo, so they cost
// nothing in normal running. Delete this file and the call of RIGS in MAIN for a real plant.

// A record of the room, one line every Every passes, read by a test in one go; and latches that look at every pass
FUNCTION_BLOCK FB_TRACE
VAR_INPUT
    Every : INT := 20;
    RST : BOOL;
    T : REAL;
    Hv : REAL;
    Cv : REAL;
    Q : REAL;
    CO2 : REAL;
END_VAR
VAR_OUTPUT
    N : DINT;
    aTmp : ARRAY[0..3999] OF REAL;
    aHv : ARRAY[0..3999] OF REAL;
    aCv : ARRAY[0..3999] OF REAL;
    aQ : ARRAY[0..3999] OF REAL;
    aCO2 : ARRAY[0..3999] OF REAL;
    HvUp : REAL; // largest step towards open in one pass, %
    CvUp : REAL;
    HvMax : REAL;
    HvMin : REAL;
    CvMax : REAL;
    CvMin : REAL;
END_VAR
VAR
    k : INT;
    rHv : REAL;
    rCv : REAL;
END_VAR
VAR_TEMP // no client reaches this
    m : DINT;
END_VAR
IF RST THEN
    RST := FALSE;
    N := 0;
    k := 0;
    HvUp := 0.0;
    CvUp := 0.0;
    HvMax := Hv;
    HvMin := Hv;
    CvMax := Cv;
    CvMin := Cv;
    rHv := Hv;
    rCv := Cv;
END_IF
HvUp := MAX(HvUp, Hv - rHv);
CvUp := MAX(CvUp, Cv - rCv);
rHv := Hv;
rCv := Cv;
HvMax := MAX(HvMax, Hv);
HvMin := MIN(HvMin, Hv);
CvMax := MAX(CvMax, Cv);
CvMin := MIN(CvMin, Cv);
m := N;
IF k <= 0 AND m >= 0 AND m < 4000 THEN
    k := Every;
    aTmp[m] := T;
    aHv[m] := Hv;
    aCv[m] := Cv;
    aQ[m] := Q;
    aCO2[m] := CO2;
    N := m + 1;
END_IF
k := k - 1;
END_FUNCTION_BLOCK

FUNCTION_BLOCK FB_RIG
VAR_INPUT
    Cold : BOOL := TRUE; // test: as after the first download; the block clears it
    nRoom : INT := 3; // entry of rooms.json
    Env : ST_Env;
    Warm : BOOL; // test: as after a restart, the room itself goes on; the block clears it
    PlOn : BOOL; // test: a second room beside this one, with a plain PI controller on each valve: no tracking, no sequence
    RefOn : BOOL; // test: two plain PI beside the room, on the same temperature. FALSE: they follow the valves
END_VAR
VAR_OUTPUT
    RefH : LibPid;
    RefC : LibPid;
    DifH : REAL; // largest difference to them while RefOn, %
    DifC : REAL;
    Clock : FB_TIME := (PASSES := 200);
    A : FB_ROOM;
    Sim : FB_ROOMSIM;
    Tr : FB_TRACE;
    SimP : FB_ROOMSIM; // the second room
    SnP : FB_SENS;
    PlH : LibPid;
    PlC : LibPid;
END_VAR
VAR
    P : ST_RoomPar;
    Env0 : ST_Env;
    Op0 : ST_RoomSet; // what is kept over a restart
    Cfg0 : ST_RoomCfg;
    rHv0 : REAL;
    rCv0 : REAL;
    nHv0 : INT;
    nCv0 : INT;
END_VAR
VAR_TEMP // no client reaches these
    i : INT;
    nTo : INT;
    pPid : POINTER TO LibPid;
END_VAR
IF Cold THEN // over the used blocks goes the image of blocks that were never called
    MEMCPY(ADR(Clock), ADR(FRESH.Clock), SIZEOF(Clock));
    MEMCPY(ADR(A), ADR(FRESH.A), SIZEOF(A));
    MEMCPY(ADR(Sim), ADR(FRESH.Sim), SIZEOF(Sim));
    MEMCPY(ADR(Tr), ADR(FRESH.Tr), SIZEOF(Tr));
    MEMCPY(ADR(SimP), ADR(FRESH.Sim), SIZEOF(SimP));
    MEMCPY(ADR(SnP), ADR(FRESH.A.SnT), SIZEOF(SnP));
    MEMCPY(ADR(PlH), ADR(FRESH.A.HvPid), SIZEOF(PlH));
    MEMCPY(ADR(PlC), ADR(FRESH.A.CvPid), SIZEOF(PlC));
    PlH.OpMode := 2;
    PlC.OpMode := 2;
    PlOn := FALSE;
    Env := Env0;
    RefOn := FALSE;
    Cold := FALSE;
END_IF
IF Warm THEN // a new program start: only the retained settings, the mode and the last output of the two controllers are left
    Op0 := A.Op;
    Cfg0 := A.Cfg;
    rHv0 := A.HvPid.OpOut;
    rCv0 := A.CvPid.OpOut;
    nHv0 := A.HvPid.OpMode;
    nCv0 := A.CvPid.OpMode;
    MEMCPY(ADR(A), ADR(FRESH.A), SIZEOF(A));
    A.Op := Op0;
    A.Cfg := Cfg0;
    pPid := ADR(A.HvPid);
    pPid^.OpOut := rHv0;
    pPid^.OpMode := nHv0;
    pPid := ADR(A.CvPid);
    pPid^.OpOut := rCv0;
    pPid^.OpMode := nCv0;
    Warm := FALSE;
END_IF
P := C.rooms[LIMIT(1, nRoom, C.nRooms)];
Clock();
nTo := LIMIT(0, Clock.nPass, 400);
FOR i := 1 TO nTo DO
    Clock.Tick();
    Sim(Par := P, Env := Env, Hv := A.Hv, Cv := A.Cv, QSp := A.QSp, TS := Clock.TS);
    A(Par := P, Fld := Sim.Fld, Utc := Clock.MT, TS := Clock.TS);
    IF PlOn THEN
        SimP(Par := P, Env := Env, Hv := PlH.Out, Cv := PlC.Out, QSp := A.QSp, TS := Clock.TS);
        SnP(Fld := SimP.Fld.T, LimH := 50.0, TS := Clock.TS);
        PlH(Kp := A.HvPid.Kp, Ti := A.HvPid.Ti, PvLo := 0.0, PvHi := 50.0, SpLo := 0.0, SpHi := 50.0, Dir := FALSE, Pv := SnP.V, PvBad := SnP.Bad, BadAct := 1, SafeOut := A.Cfg.HvFault, OpSp := A.H.SpH, TS := Clock.TS);
        PlC(Kp := A.CvPid.Kp, Ti := A.CvPid.Ti, PvLo := 0.0, PvHi := 50.0, SpLo := 0.0, SpHi := 50.0, Dir := TRUE, Pv := SnP.V, PvBad := SnP.Bad, BadAct := 1, SafeOut := 0.0, OpSp := A.H.SpC, TS := Clock.TS);
    END_IF
    RefH(OpMode := 2, Kp := A.HvPid.Kp, Ti := A.HvPid.Ti, PvHi := 50.0, SpHi := 50.0, Dir := FALSE, Pv := A.SnT.V, OpSp := A.H.SpH, TrkOn := NOT RefOn, TrkVal := A.Hv, TS := Clock.TS);
    RefC(OpMode := 2, Kp := A.CvPid.Kp, Ti := A.CvPid.Ti, PvHi := 50.0, SpHi := 50.0, Dir := TRUE, Pv := A.SnT.V, OpSp := A.H.SpC, TrkOn := NOT RefOn, TrkVal := A.Cv, TS := Clock.TS);
    IF RefOn THEN
        DifH := MAX(DifH, ABS(A.Hv - RefH.Out));
        DifC := MAX(DifC, ABS(A.Cv - RefC.Out));
    ELSE
        DifH := 0.0;
        DifC := 0.0;
    END_IF
    Tr(T := Sim.Fld.T.Val, Hv := A.Hv, Cv := A.Cv, Q := A.H.Q, CO2 := LREAL_TO_REAL(Sim.CO2));
END_FOR
END_FUNCTION_BLOCK

// A copy of the whole floor with its models and its own clock
FUNCTION_BLOCK FB_FLOORRIG
VAR_INPUT
    Cold : BOOL := TRUE;
END_VAR
VAR_OUTPUT
    Clock : FB_TIME := (PASSES := 100);
    Clk : FB_CLOCK := (Model := TRUE);
    F : FB_FLOOR;
    Sim : FB_FLOORSIM;
    UpMax : REAL; // largest step up of the pressure set value in one pass, Pa
END_VAR
VAR
    rOld : REAL := 80.0;
END_VAR
VAR_TEMP // no client reaches these
    i : INT;
    nTo : INT;
END_VAR
IF Cold THEN
    MEMCPY(ADR(Clock), ADR(FRESH.ClockF), SIZEOF(Clock));
    MEMCPY(ADR(Clk), ADR(FRESH.Clk), SIZEOF(Clk));
    MEMCPY(ADR(F), ADR(FRESH.F), SIZEOF(F));
    MEMCPY(ADR(Sim), ADR(FRESH.SimF), SIZEOF(Sim));
    UpMax := 0.0;
    rOld := 80.0;
    Cold := FALSE;
END_IF
Clock();
nTo := LIMIT(0, Clock.nPass, 400);
FOR i := 1 TO nTo DO
    Clock.Tick();
    Clk(TS := Clock.TS, Svc := MAIN.Svc);
    Sim(F := F, TS := Clock.TS);
    F(Fld := Sim.Fld, Ahu := Sim.Ahu.Out, Clk := Clk, TS := Clock.TS);
    UpMax := MAX(UpMax, F.Sum.PReset.PSp - rOld);
    rOld := F.Sum.PReset.PSp;
END_FOR
END_FUNCTION_BLOCK

// GVL FRESH
VAR_GLOBAL
    ClockF : FB_TIME := (PASSES := 100);
    Clk : FB_CLOCK := (Model := TRUE);
    F : FB_FLOOR;
    SimF : FB_FLOORSIM;
    Clock : FB_TIME := (PASSES := 200); // never called: the picture of a cold start
    A : FB_ROOM;
    Sim : FB_ROOMSIM;
    Tr : FB_TRACE;
END_VAR

PROGRAM RIGS
VAR
    R1 : FB_RIG;
    R2 : FB_RIG;
    R3 : FB_RIG;
    R4 : FB_RIG;
    R5 : FB_RIG;
    R6 : FB_RIG;
    F1 : FB_FLOORRIG;
    F2 : FB_FLOORRIG;
    F3 : FB_FLOORRIG;
END_VAR
R1();
R2();
R3();
R4();
R5();
R6();
F1();
F2();
F3();
END_PROGRAM
