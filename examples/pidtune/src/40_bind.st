// The tuner for one LibPid. The only contact with the controller. Call it in every cycle, after Pid.Pv and Pid.PvBad are written and before
// the controller itself:
//     Pid.Pv := ...;  Pid.PvBad := ...;
//     Tune(Par := ..., Held := Interlock, HeldVal := 0.0, TS := ..., Pid := Pid, Grp := ..., Evt := ...);
//     Pid(TS := ...);
// The tracking pins of the controller belong to the tuner: an interlock goes in here as Held and HeldVal, and is stronger than a test.
// No conversion: Kp of LibPid is % output per % of span already.
FUNCTION_BLOCK LibTune
VAR_INPUT
    Par : ST_TunePar;
    Held : BOOL;
    HeldVal : REAL;
    TS : REAL;
    H : ST_TuneHmi; // for the pop-up
END_VAR
VAR_IN_OUT
    Pid : LibPid;
    Grp : INT;
    Evt : FB_TUNELOG;
END_VAR
VAR_OUTPUT
    Core : FB_TUNE;
END_VAR
VAR PERSISTENT
    xBack : BOOL; // the relay drives the output: a restart now must give back the output from before the test
    rBack : REAL;
END_VAR
VAR
    xInit : BOOL;
    X : ST_TuneIn;
    rPvLo : REAL;
    rPvHi : REAL := 100.0;
    rOutLo : REAL;
    rOutHi : REAL := 100.0;
    rSpan : REAL;
    rPv : REAL;
    rSp : REAL;
    xBad : BOOL;
    xEdit : BOOL;
    rKpM : REAL; // what the page showed in the last call: a difference is something typed
    rTiM : REAL;
    rTdM : REAL;
    nModeM : INT;
    rOutM : REAL;
END_VAR
VAR_TEMP // what the page wrote, read once: a client can write between two reads. No client reaches these
    kpI : REAL;
    tiI : REAL;
    tdI : REAL;
    outI : REAL;
    nModeI : INT;
    x_ : REAL;
    xGive : BOOL;
END_VAR
kpI := H.Kp;
tiI := H.Ti;
tdI := H.Td;
outI := H.OpOut;
nModeI := H.Mode;
// memory that is no number: what the page showed is taken as not changed
F_Fix(ADR(rKpM), F_Num(kpI, 0.0));
F_Fix(ADR(rTiM), F_Num(tiI, 0.0));
F_Fix(ADR(rTdM), F_Num(tdI, 0.0));
F_Fix(ADR(rOutM), F_Num(outI, 0.0));
F_Fix(ADR(rPvLo), 0.0);
F_Fix(ADR(rPvHi), 100.0);
F_Fix(ADR(rOutLo), 0.0);
F_Fix(ADR(rOutHi), 100.0);
F_Fix(ADR(rSp), F_Num(Pid.Sp, F_Num(Pid.OpSp, 0.0)));
F_Fix(ADR(rPv), rSp);
F_Fix(ADR(X.U), F_Num(Pid.Out, 0.0));
F_Fix(ADR(X.Kp), Par.KpMin);
F_Fix(ADR(X.Ti), Par.TiMin);
F_Fix(ADR(X.Td), 0.0);
// typed values: each one alone, inside its limits, and none while a test runs
xEdit := FALSE;
IF NOT Core.Running THEN
    IF F_IsNum(kpI) AND_THEN kpI <> rKpM THEN
        Pid.Kp := LIMIT(Par.KpMin, kpI, Par.KpMax);
        xEdit := TRUE;
    END_IF
    IF F_IsNum(tiI) AND_THEN tiI <> rTiM THEN
        Pid.Ti := SEL(tiI = 0.0, LIMIT(Par.TiMin, tiI, Par.TiMax), 0.0); // 0 = no I
        xEdit := TRUE;
    END_IF
    IF F_IsNum(tdI) AND_THEN tdI <> rTdM THEN
        Pid.Td := LIMIT(0.0, tdI, Par.TiMax);
        xEdit := TRUE;
    END_IF
END_IF
IF nModeI <> nModeM AND nModeI >= 1 AND nModeI <= 3 THEN
    Pid.OpMode := nModeI;
END_IF
IF F_IsNum(outI) AND_THEN outI <> rOutM THEN
    Pid.OpOut := LIMIT(0.0, outI, 100.0);
END_IF

// the loop in normalised units, from the inputs the controller will use in this cycle
// a pin that is no number: the last one, until the controller has put it right in its own call below
rPvLo := F_Num(Pid.PvLo, rPvLo);
rPvHi := F_Num(Pid.PvHi, rPvHi);
rOutLo := F_Num(Pid.OutLo, rOutLo);
rOutHi := F_Num(Pid.OutHi, rOutHi);
rSpan := SEL(rPvHi - rPvLo < 0.001, rPvHi - rPvLo, 100.0);
rPv := SEL(Pid.Sim, F_Num(Pid.Pv, rPv), F_Num(Pid.PvUsed, rPv));
X.Spoilt := NOT F_IsNum(Pid.Sp) OR NOT F_IsNum(Pid.Out);
rSp := F_Num(Pid.Sp, rSp);
xBad := (Pid.PvBad OR NOT F_IsNum(Pid.Pv)) AND NOT Pid.Sim;
X.PvSp := (rPv - rSp) / rSpan * 100.0;
X.E := SEL(Pid.Dir, -X.PvSp, X.PvSp);
X.Sp := rSp / rSpan * 100.0;
X.U := F_Num(Pid.Out, X.U);
X.OutLo := SEL(rOutLo > rOutHi, LIMIT(0.0, rOutLo, 100.0), 0.0);
X.OutHi := SEL(rOutLo > rOutHi, LIMIT(0.0, rOutHi, 100.0), 100.0);
X.Auto := Pid.OpMode = 2;
X.PvBad := xBad;
X.Held := Held;
X.ManSet := ABS(F_Num(Pid.OpOut, X.U) - X.U) > 0.001;
X.KeepOut := Pid.BadAct <> 1;
X.HasTd := TRUE;
X.Kp := F_Num(Pid.Kp, X.Kp);
X.Ti := F_Num(Pid.Ti, X.Ti);
X.Td := F_Num(Pid.Td, X.Td);

Core(Par := Par, X := X, TS := TS, H := H, Grp := Grp, Evt := Evt);

IF Core.Wr THEN
    Pid.Kp := Core.WKp;
    Pid.Ti := Core.WTi;
    Pid.Td := Core.WTd;
    xEdit := TRUE;
END_IF
// The controller goes on after a restart from its last output, and in the relay that is the relay's level: one call at the output from before the test
xGive := NOT xInit AND xBack AND X.Auto AND (NOT xBad OR X.KeepOut) AND F_IsNum(rBack);
xInit := TRUE;
xBack := Core.Drv AND Core.Seq.nStep = 3;
IF xBack THEN
    rBack := Core.Seq.Settle.Out0;
END_IF
// new values in a loop that controls: one cycle of tracking its own output, so that the controller sets its I part anew and does not jump
Pid.TrkOn := Held OR Core.Drv OR xGive OR (xEdit AND Pid.OpMode >= 2 AND NOT xBad);
Pid.TrkVal := SEL(Held, SEL(Core.Drv, SEL(xGive, X.U, LIMIT(X.OutLo, F_Num(rBack, X.U), X.OutHi)), Core.Val), HeldVal);

H.HasMan := TRUE;
nModeM := Pid.OpMode;
IF nModeM <> nModeI THEN
    H.Mode := nModeM;
END_IF
x_ := F_Num(Pid.OpOut, rOutM);
rOutM := x_;
F_Put(X := H.OpOut, TOOK := outI, NEW := x_);
x_ := F_Num(Pid.Kp, rKpM);
rKpM := x_;
F_Put(X := H.Kp, TOOK := kpI, NEW := x_);
x_ := F_Num(Pid.Ti, rTiM);
rTiM := x_;
F_Put(X := H.Ti, TOOK := tiI, NEW := x_);
x_ := F_Num(Pid.Td, rTdM);
rTdM := x_;
F_Put(X := H.Td, TOOK := tdI, NEW := x_);
H.Pv := rPv;
H.Sp := rSp;
H.Out := SEL(Pid.TrkOn, X.U, Pid.TrkVal);
H.Dir := Pid.Dir;
END_FUNCTION_BLOCK

// The tuner for a PI controller with a proportional band and without a tracking input: FB_PI of the example dh-ex2. The tuner sits as a selector
// between controller and valve. While it drives, the controller gets its own set value as PV (PvPi): no error, so its I part stands.
//     Tune(Pv := TE1, Bad := ..., Sp := SP1, En := ..., U := TV1, ..., PBand := P1, Ti := I1);
//     PI(PV := Tune.PvPi, SP := SP1, PBAND := P1, TI := I1, ..., Y => TV1);
//     IF Tune.Core.Drv THEN TV1 := Tune.Core.Val; END_IF
// Conversion: proportional band = span / Kp. Example: Kp 2.19 % per % and a span of 100 K give 45.6 K. Ti is in seconds on both sides.
FUNCTION_BLOCK FB_TUNEPB
VAR_INPUT
    Par : ST_TunePar;
    Pv : REAL;
    Bad : BOOL;
    Sp : REAL;
    En : BOOL; // the controller is on
    U : REAL; // output of the last cycle, %
    Held : BOOL; // an interlock closes the valve
    Span : REAL := 100.0; // of the PV, in its unit
    TS : REAL;
    H : ST_TuneHmi;
END_VAR
VAR_IN_OUT
    PBand : REAL;
    Ti : REAL;
    Grp : INT;
    Evt : FB_TUNELOG;
END_VAR
VAR_OUTPUT
    PvPi : REAL;
    Core : FB_TUNE;
END_VAR
VAR PERSISTENT
    xOwn : BOOL; // the tuning has been changed here: it comes back after a restart, the example's own values are only start values
    rPBand : REAL;
    rTi : REAL;
END_VAR
VAR
    X : ST_TuneIn;
    rPv : REAL;
    rSp : REAL;
    rSpan : REAL;
    xInit : BOOL;
    xEdit : BOOL;
    rKpM : REAL;
    rTiM : REAL;
END_VAR
VAR_TEMP // band and Ti are set values that clients write: read once, checked, used; written back only when changed here. No client reaches these
    rPIn : REAL;
    rIIn : REAL;
    rP : REAL;
    rI : REAL;
    kpI : REAL;
    tiI : REAL;
END_VAR
rPIn := PBand;
rIIn := Ti;
kpI := H.Kp;
tiI := H.Ti;
F_Fix(ADR(rPBand), 0.0); // memory that is no number, as in LibTune
F_Fix(ADR(rTi), 0.0);
F_Fix(ADR(rPv), 0.0);
F_Fix(ADR(rSp), 0.0);
F_Fix(ADR(X.U), 0.0);
F_Fix(ADR(rKpM), F_Num(kpI, 0.0));
F_Fix(ADR(rTiM), F_Num(tiI, 0.0));
rSpan := MAX(Span, 0.001);
rP := F_Num(rPIn, SEL(rPBand > 0.0, rSpan, rPBand)); // no number: the last one; it would stop the PLC
rI := F_Num(rIIn, MAX(rTi, Par.TiMin));
IF NOT xInit THEN
    xInit := TRUE;
    IF xOwn AND rPBand > 0.0 THEN // spoiled while it was off: the start value stays, a band of 0 would keep the valve shut
        rP := rPBand;
    END_IF
    IF xOwn AND rTi > 0.0 THEN
        rI := rTi;
    END_IF
END_IF
xEdit := FALSE;
IF NOT Core.Running THEN
    IF F_IsNum(kpI) AND_THEN kpI <> rKpM THEN
        rP := rSpan / MAX(LIMIT(Par.KpMin, kpI, Par.KpMax), 0.001);
        xEdit := TRUE;
    END_IF
    IF F_IsNum(tiI) AND_THEN tiI <> rTiM THEN
        rI := LIMIT(Par.TiMin, tiI, Par.TiMax); // no 0: this controller clears its I part then, and the valve closes
        xEdit := TRUE;
    END_IF
END_IF
rPv := F_Num(Pv, rPv);
X.Spoilt := NOT F_IsNum(Sp) OR NOT F_IsNum(U);
rSp := F_Num(Sp, rSp);
X.PvSp := (rPv - rSp) / rSpan * 100.0;
X.E := -X.PvSp; // heating
X.Sp := rSp / rSpan * 100.0;
X.U := F_Num(U, X.U);
X.Auto := En;
X.PvBad := Bad OR NOT F_IsNum(Pv);
X.Held := Held;
X.ManSet := TRUE; // off means closed here
X.KeepOut := FALSE;
X.HasTd := FALSE;
X.Kp := rSpan / MAX(rP, 0.001);
X.Ti := rI;

Core(Par := Par, X := X, TS := TS, H := H, Grp := Grp, Evt := Evt);

IF Core.Wr THEN
    rP := rSpan / MAX(Core.WKp, 0.001);
    rI := Core.WTi;
    xEdit := TRUE;
END_IF
xOwn := xOwn OR xEdit;
rPBand := rP; // in every call: a value written past the pop-up must come back too
rTi := rI;
F_Put(X := PBand, TOOK := rPIn, NEW := rP);
F_Put(X := Ti, TOOK := rIIn, NEW := rI);
PvPi := SEL(Core.Drv, rPv, rSp); // rPv: never a NaN

H.HasMan := FALSE;
H.Mode := SEL(En, 0, 2);
rKpM := rSpan / MAX(rP, 0.001);
rTiM := rI;
F_Put(X := H.Kp, TOOK := kpI, NEW := rKpM);
F_Put(X := H.Ti, TOOK := tiI, NEW := rTiM);
H.Td := 0.0;
H.PBand := rP;
H.PPBand := rSpan / MAX(H.PKp, 0.001);
H.Pv := rPv;
H.Sp := rSp;
H.Out := SEL(Core.Drv, X.U, Core.Val);
H.Dir := FALSE;
END_FUNCTION_BLOCK
