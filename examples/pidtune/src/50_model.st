// Dead time. Calls must come at the same TS. The first call fills the line.
FUNCTION_BLOCK FB_DEAD
VAR_INPUT
    X : REAL;
    Dead : REAL; // s, at most 60 at 0.1 s; 0 = none
    TS : REAL := 0.1;
END_VAR
VAR_OUTPUT
    Y : REAL;
END_VAR
VAR
    aX : ARRAY[0..600] OF REAL;
    n : INT;
    xInit : BOOL;
END_VAR
VAR_TEMP // no client reaches these: they are indexes
    k : INT;
    m : INT;
END_VAR
IF NOT xInit THEN
    xInit := TRUE;
    FOR k := 0 TO 600 DO
        aX[k] := X;
    END_FOR
END_IF
m := LIMIT(0, (n + 1) MOD 601, 600);
n := m;
aX[m] := X;
k := LIMIT(0, REAL_TO_INT(Dead / MAX(TS, 0.001)), 600);
F_Fix(ADR(aX[(m - k + 601) MOD 601]), X); // spoiled from outside
Y := aX[(m - k + 601) MOD 601];
END_FUNCTION_BLOCK

// Plant: first order plus dead time, tau dy/dt = K u(t - L) + Bias - y, in % of span.
FUNCTION_BLOCK FB_FOPDT
VAR_INPUT
    U : REAL; // %
    K : REAL := 1.0;
    Tau : REAL := 60.0;
    Dead : REAL := 10.0;
    Bias : REAL;
    TS : REAL := 0.1;
    GF : REAL := 1.0; // test: gain times GF from the present operating point on; 0 = the valve is stuck
    Noise : REAL; // test: +- % of span on the measured value
    Load : REAL; // test: disturbance, % of span
END_VAR
VAR_OUTPUT
    Y : REAL; // measured value
    True_ : LREAL; // without noise
END_VAR
VAR
    fbDead : FB_DEAD;
    xInit : BOOL;
    rGF : REAL := 1.0;
    rU0 : REAL;
    rBase : REAL; // what the old gain gave at rU0
    nRnd : UDINT := 12345;
END_VAR
F_Fix(ADR(GF), 1.0); // test inputs and memory that are no number
F_Fix(ADR(Noise), 0.0);
F_Fix(ADR(Load), 0.0);
IF F_Fix(ADR(rGF), 1.0) OR F_Fix(ADR(rU0), 0.0) OR F_Fix(ADR(rBase), Bias) THEN // they belong together: one alone would shift the plant for good
    rGF := 1.0;
    rU0 := 0.0;
    rBase := Bias;
END_IF
F_FixL(ADR(True_), K * U + Bias);
fbDead(X := U, Dead := Dead, TS := TS);
IF NOT xInit THEN
    xInit := TRUE;
    rBase := Bias;
    True_ := K * U + Bias;
END_IF
IF GF <> rGF THEN
    rBase := rBase + K * rGF * (fbDead.Y - rU0);
    rU0 := fbDead.Y;
    rGF := GF;
END_IF
True_ := True_ + (rBase + K * rGF * (fbDead.Y - rU0) + Load - True_) * TS / MAX(Tau, 0.1);
nRnd := nRnd * 1103515245 + 12345;
Y := LREAL_TO_REAL(True_) + Noise * (DWORD_TO_REAL(SHR(UDINT_TO_DWORD(nRnd), 16) AND 16#7FFF) / 16383.5 - 1.0);
END_FUNCTION_BLOCK

// A complete loop: plant model, LibPid, its tuner. On a real plant the first two lines read and write the I/O.
FUNCTION_BLOCK FB_LOOP
VAR_INPUT
    Par : ST_LoopPar;
    TS : REAL := 0.1;
    BadOn : BOOL; // test: the PV is bad
    NanOn : BOOL; // test: the PV is no number
    Ilk : BOOL; // test: an interlock drives the output to 0
    OutHi : REAL := 100.0; // test: upper limit of the output
    BadAct : INT := 1; // test: what the controller does with a bad PV, 1 = hold
END_VAR
VAR_IN_OUT
    Grp : INT;
    Evt : FB_TUNELOG;
END_VAR
VAR_OUTPUT
    Plant : FB_FOPDT;
    Pid : LibPid;
    Tune : LibTune;
END_VAR
VAR PERSISTENT
    xSet : BOOL; // the data of loops.json have gone in once
END_VAR
VAR
    nNan : DWORD := 16#7FC00000;
    pNan : POINTER TO REAL;
    rWarm : REAL := 1.0; // s left of the start at the working point, the output held there
    xInit : BOOL;
    xFill : BOOL; // the first call after a restart: the model starts settled, the controller is not held and goes on from its own output
    rU0 : REAL;
    rOutS : REAL;
END_VAR
F_Fix(ADR(rOutS), 0.0);
xFill := NOT xInit AND xSet;
xInit := TRUE;
IF xFill THEN
    rWarm := 0.0;
END_IF
IF NOT xSet THEN
    xSet := TRUE;
    Pid.OpMode := 2;
    Pid.OpSp := Par.Sp;
    Pid.Kp := Par.Kp;
    Pid.Ti := Par.Ti;
    Pid.Td := Par.Td;
END_IF
// the model starts settled: at the output that belongs to the set value, after the first download held for a second
F_Fix(ADR(rWarm), 0.0);
F_Fix(ADR(rU0), 0.0);
IF rWarm > 0.0 OR xFill THEN
    rWarm := MAX(rWarm - TS, 0.0);
    rU0 := SEL(Pid.OpMode = 1, LIMIT(0.0, (F_Num(Pid.OpSp, Par.Sp) - Par.Bias) / SEL(Par.K = 0.0, Par.K, 1.0), 100.0), F_Num(Pid.OpOut, 0.0)); // by hand: the output he had set
END_IF
rOutS := F_Num(Pid.Out, rOutS); // the actuator keeps its place
Plant(U := SEL(rWarm > 0.0 OR xFill, rOutS, rU0), K := Par.K, Tau := Par.Tau, Dead := Par.Dead, Bias := Par.Bias, TS := TS);
Pid.Pv := Plant.Y;
IF NanOn THEN
    pNan := ADR(nNan);
    Pid.Pv := pNan^;
END_IF
Pid.PvBad := BadOn;
Tune(Par := Par.Tune, Held := Ilk OR rWarm > 0.0, HeldVal := SEL(rWarm > 0.0, 0.0, rU0), TS := TS, Pid := Pid, Grp := Grp, Evt := Evt);
// every input that is not the operator's or the tuner's, in every call: one that is left out keeps for good what a client writes into it
Pid(Sim := FALSE, Dir := Par.Dir, SpExt := 0.0, SpLo := 0.0, SpHi := 100.0, SpRate := 0.0, PvLo := 0.0, PvHi := 100.0, OutLo := 0.0, OutHi := OutHi, BadAct := BadAct, SafeOut := 0.0,
    DevLim := 10.0, DevDly := 60.0, TS := TS); // not here: OpReset and OpAck. The controller clears them itself, and a FALSE from here would kill an operator's press
END_FUNCTION_BLOCK
