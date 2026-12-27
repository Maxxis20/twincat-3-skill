// For the tests only: separate copies of the loops, each with its own time. A copy stands still until a test moves RunTo, so they cost
// nothing in normal running. Delete this file and the call of RIGS in MAIN for a real plant.

// Every pass of a loop, up to 8000 = 800 s, read by a test in one go
FUNCTION_BLOCK FB_TRACE
VAR_INPUT
    On : BOOL := TRUE;
    Pv : REAL;
    Sp : REAL;
    Out : REAL; // what the actuator gets
    nStep : INT;
    Drv : BOOL;
END_VAR
VAR_OUTPUT
    N : DINT;
    aPv : ARRAY[0..7999] OF REAL;
    aSp : ARRAY[0..7999] OF REAL;
    aOut : ARRAY[0..7999] OF REAL;
    aStep : ARRAY[0..7999] OF INT; // step, plus 100 while the tuner drives
END_VAR
VAR_TEMP
    m : DINT;
END_VAR
m := N; // an index: a test clears it at any moment
IF On AND m >= 0 AND m < 8000 THEN
    aPv[m] := Pv;
    aSp[m] := Sp;
    aOut[m] := Out;
    aStep[m] := nStep + SEL(Drv, 0, 100);
    N := m + 1;
END_IF
END_FUNCTION_BLOCK

FUNCTION_BLOCK FB_RIG
VAR_INPUT
    Cold : BOOL := TRUE; // test: as after the first download; the block clears it
    nLoop : INT := 1; // entry of loops.json
    TMax : REAL; // test: another time limit; 0 = that of the entry
    D0 : REAL; // test: another amplitude
    KpMax : REAL; // test: another limit
    Band : REAL; // test: another band
    Tau : REAL; // test: another lag and dead time of the plant
    Dead : REAL;
END_VAR
VAR_OUTPUT
    Clock : FB_TIME := (PASSES := 200);
    A : FB_LOOP;
    Tr : FB_TRACE;
    Evt : FB_TUNELOG;
    Grp : INT;
END_VAR
VAR
    P : ST_LoopPar;
END_VAR
VAR_TEMP // no client reaches these
    i : INT;
    nTo : INT;
END_VAR
IF Cold THEN // over the used blocks goes the image of blocks that were never called
    MEMCPY(ADR(Clock), ADR(FRESH.Clock), SIZEOF(Clock));
    MEMCPY(ADR(A), ADR(FRESH.A), SIZEOF(A));
    MEMCPY(ADR(Tr), ADR(FRESH.Tr), SIZEOF(Tr));
    MEMCPY(ADR(Evt), ADR(FRESH.Evt), SIZEOF(Evt));
    Grp := 0;
    TMax := 0.0;
    D0 := 0.0;
    KpMax := 0.0;
    Band := 0.0;
    Tau := 0.0;
    Dead := 0.0;
    Cold := FALSE;
END_IF
P := C.loops[LIMIT(1, nLoop, 3)];
P.Tune.TMax := SEL(TMax > 0.0, P.Tune.TMax, TMax);
P.Tune.D0 := SEL(D0 > 0.0, P.Tune.D0, D0);
P.Tune.KpMax := SEL(KpMax > 0.0, P.Tune.KpMax, KpMax);
P.Tune.Band := SEL(Band > 0.0, P.Tune.Band, Band);
P.Tau := SEL(Tau > 0.0, P.Tau, Tau);
P.Dead := SEL(Dead > 0.0, P.Dead, Dead);
Evt();
Clock();
nTo := LIMIT(0, Clock.nPass, 400);
FOR i := 1 TO nTo DO
    Clock.Tick();
    A(Par := P, TS := Clock.TS, Grp := Grp, Evt := Evt);
    Tr(Pv := A.Plant.Y, Sp := A.Pid.Sp, Out := A.Pid.Out, nStep := A.Tune.Core.Seq.nStep, Drv := A.Tune.Core.Drv);
END_FOR
END_FUNCTION_BLOCK

FUNCTION_BLOCK FB_DHRIG
VAR_INPUT
    Cold : BOOL := TRUE;
END_VAR
VAR_OUTPUT
    Clock : FB_TIME := (PASSES := 200);
    Dh : FB_DH := (SIM_TAP := 6.0);
    Tr1 : FB_TRACE;
    Tr2 : FB_TRACE;
    Evt : FB_TUNELOG;
    Grp : INT;
END_VAR
VAR_TEMP // no client reaches these
    i : INT;
    nTo : INT;
END_VAR
IF Cold THEN
    MEMCPY(ADR(Clock), ADR(FRESH.Clock), SIZEOF(Clock));
    MEMCPY(ADR(Dh), ADR(FRESH.Dh), SIZEOF(Dh));
    MEMCPY(ADR(Tr1), ADR(FRESH.Tr), SIZEOF(Tr1));
    MEMCPY(ADR(Tr2), ADR(FRESH.Tr), SIZEOF(Tr2));
    MEMCPY(ADR(Evt), ADR(FRESH.Evt), SIZEOF(Evt));
    Grp := 0;
    Cold := FALSE;
END_IF
Evt();
Clock();
nTo := LIMIT(0, Clock.nPass, 400);
FOR i := 1 TO nTo DO
    Clock.Tick();
    Dh(TS := Clock.TS, Grp := Grp, Evt := Evt);
    Tr1(Pv := Dh.TE1, Sp := Dh.DHW_SP, Out := Dh.TV1, nStep := Dh.T1.Core.Seq.nStep, Drv := Dh.T1.Core.Drv);
    Tr2(Pv := Dh.TE2A, Sp := Dh.HEAT_SP, Out := Dh.TV2, nStep := Dh.T2.Core.Seq.nStep, Drv := Dh.T2.Core.Drv);
END_FOR
END_FUNCTION_BLOCK

// GVL FRESH
VAR_GLOBAL
    Clock : FB_TIME := (PASSES := 200); // never called: the picture of a cold start
    A : FB_LOOP;
    Dh : FB_DH := (SIM_TAP := 6.0);
    Tr : FB_TRACE;
    Evt : FB_TUNELOG;
END_VAR

PROGRAM RIGS
VAR
    R1 : FB_RIG;
    R2 : FB_RIG;
    R3 : FB_RIG;
    R4 : FB_RIG;
    R5 : FB_RIG;
    R6 : FB_RIG;
    R7 : FB_RIG;
    D1 : FB_DHRIG;
    D2 : FB_DHRIG;
    PutGo : BOOL; // one call of F_Put with the three numbers below: a client has written PutX between the read and the write back
    PutX : REAL;
    PutTook : REAL;
    PutNew : REAL;
END_VAR
IF PutGo THEN
    F_Put(X := PutX, TOOK := PutTook, NEW := PutNew);
    PutGo := FALSE;
END_IF
R1();
R2();
R3();
R4();
R5();
R6();
R7();
D1();
D2();
END_PROGRAM
