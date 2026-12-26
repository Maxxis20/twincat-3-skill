// LibPid 1.0: positional PID, error in % of the PV span, output 0..100 %.
// Out = Kp x e + I + D, I += Kp x TS / Ti x e, D on the PV with a filter of Td / 10.
// Priority: TrkOn (TrkVal) > Forced (bad PV in Auto or Cas) > Man (OpOut) > Cas (SpExt) > Auto (OpSp).
// Bumpless: the first cycle in control sets I from the present output; OpOut follows the output whenever Man does not set it; leaving
// Cas copies Sp to OpSp. Anti-windup: no integration while the output is at a limit and the I part pushes on, also with a negative Kp.
// PERSISTENT: operator mode, set value, manual output, parameters. After a restart Auto and Cas go on from OpOut, the output from before.
FUNCTION_BLOCK LibPid
VAR_INPUT
    Pv : REAL;
    PvBad : BOOL;
    SpExt : REAL; // the master's set value (Cas)
    TrkOn : BOOL;
    TrkVal : REAL;
    Sim : BOOL; // the PV is a first-order loop-back of the block's own output, 30 s
    OpReset : BOOL; // operator pulses; nothing latches here, so both only acknowledge
    OpAck : BOOL;
    TS : REAL; // 0 = measured; > 0 = seconds since the last call
END_VAR
VAR_INPUT PERSISTENT
    OpMode : INT := 1; // 1 Man, 2 Auto, 3 Cas
    OpSp : REAL; // set value in Auto
    OpOut : REAL; // manual output, %
    Kp : REAL := 2.0;
    Ti : REAL := 120.0; // s; 0 = no I
    Td : REAL := 0.0; // s
    Dir : BOOL := TRUE; // TRUE direct e = Pv - Sp, FALSE reverse e = Sp - Pv
    PvLo : REAL := 0.0;
    PvHi : REAL := 100.0;
    SpLo : REAL := 10.0;
    SpHi : REAL := 90.0;
    SpRate : REAL := 10.0; // EU per minute; 0 = no ramp
    OutLo : REAL := 0.0; // limits in Auto and Cas
    OutHi : REAL := 100.0;
    BadAct : INT := 1; // 0 hold the output, 1 SafeOut
    SafeOut : REAL := 0.0;
    DevLim : REAL := 10.0; // deviation alarm, % of span
    DevDly : REAL := 60.0; // s
END_VAR
VAR_OUTPUT
    Out : REAL;
    Sp : REAL; // ramped set value in force
    Mode : INT; // 1 Man, 2 Auto, 3 Cas
    Forced : BOOL;
    AtLim : BOOL;
    ParLim : BOOL; // a gain of 0 (the output stands still) or below (turn Dir instead), a span or a pair of limits upside down, an output limit or SafeOut outside 0..100, a negative SpRate or DevLim, BadAct not 0 or 1, a negative time or one below a cycle (0 = no I, no D)
    Status : WORD; // 1 bad PV, 2 forced, 3 Man, 5 Sim, 6 unacknowledged, 8 tracking, 9 Cas, 10 ParLim
    Err : REAL; // % of span
    Trk : BOOL;
    PvUsed : REAL;
    AlmDev : BOOL; // deviation alarm
    Unack : BOOL;
END_VAR
VAR
    fbTs : LibCycle;
    fbRst : LibEdge;
    fbAck : LibEdge;
    fbDev : LibDelay;
    fbKKp : LibKeep := (Old := 2.0);
    fbKTi : LibKeep := (Old := 120.0);
    fbKTd : LibKeep := (Old := 0.0);
    fbKPvLo : LibKeep := (Old := 0.0);
    fbKPvHi : LibKeep := (Old := 100.0);
    fbKSpLo : LibKeep := (Old := 10.0);
    fbKSpHi : LibKeep := (Old := 90.0);
    fbKSpRate : LibKeep := (Old := 10.0);
    fbKOutLo : LibKeep := (Old := 0.0);
    fbKOutHi : LibKeep := (Old := 100.0);
    fbKSafeOut : LibKeep := (Old := 0.0);
    fbKDevLim : LibKeep := (Old := 10.0);
    fbKDevDly : LibKeep := (Old := 60.0);
    xNoNum : BOOL; // a parameter was no number in this call
    nModeOld : INT := -1;
    xInit : BOOL;
    xBad : BOOL;
    xBadOld : BOOL;
    rXOld : REAL;
    rSimX : LREAL;
    rI : LREAL;
    rIOld : LREAL; // the integral twice more, written together with it: two of the three that agree are right, so one written by a client does nothing
    rIOld2 : LREAL;
    rOutOld : REAL; // the output once more
    rOpSpOld : REAL; // the operator's set value once more: on a ramp Sp is not what he asked for
    rD : LREAL;
    rSp : LREAL; // the ramp, finer than the pin
    xPid : BOOL;
    xPidOld : BOOL; // in control in the last call; three times, two of them decide, like the integral
    xPidOld2 : BOOL;
    xPidOld3 : BOOL;
    xDevOld : BOOL;
END_VAR
VAR_TEMP // one call only, no client reaches these: o... the outputs, i... the inputs that are used more than once
    iSim : BOOL;
    rStepI : LREAL; // what the I part would move in this call
    rInt : LREAL; // the integral of this call
    rInt2 : LREAL;
    rInt3 : LREAL;
    xWasPid : BOOL;
    xI1 : BOOL;
    xI2 : BOOL;
    xI3 : BOOL;
    rDMax : LREAL; // the D part after a jump of the measurement over ten spans: a real one can move more than one, PvLo to PvHi do not limit it
    iSpExt : REAL;
    iTrkOn : BOOL;
    iTrkVal : REAL;
    iDir : BOOL;
    iBadAct : INT;
    oOut : REAL;
    oSp : REAL;
    oMode : INT;
    oForced : BOOL;
    oAtLim : BOOL;
    oParLim : BOOL;
    oStatus : WORD;
    oErr : REAL;
    oTrk : BOOL;
    oPvUsed : REAL;
    oAlmDev : BOOL;
    oUnack : BOOL;
    rSpan : REAL;
    rSpLo : REAL;
    rSpHi : REAL;
    rOutLo : REAL;
    rOutHi : REAL;
    rTi : LREAL;
    rTgt : REAL;
    rStep : REAL;
    rPv : REAL;
    rOpSpIn : REAL;
    rOpOutIn : REAL;
    rOpSp : REAL;
    rU : LREAL;
END_VAR
// what the call works with: each input that is used more than once is read here, and the outputs that hold a state
iSim := Sim;
iSpExt := SpExt;
iTrkOn := TrkOn;
iTrkVal := TrkVal;
iDir := Dir;
iBadAct := BadAct;
oSp := Sp;
oPvUsed := PvUsed;
oUnack := Unack;
rPv := Pv;
rOpSpIn := OpSp;
rOpOutIn := OpOut;
fbTs(OVR := TS);
fbRst(X := OpReset);
fbAck(X := OpAck);
IF fbRst.X THEN
    OpReset := FALSE;
END_IF
IF fbAck.X THEN
    OpAck := FALSE;
END_IF
IF fbRst.Q OR fbAck.Q THEN
    oUnack := FALSE;
END_IF
oMode := OpMode; // read once in a call
IF oMode < 1 OR oMode > 3 THEN
    oMode := 1;
    OpMode := 1;
END_IF

// parameters: each pin is read once, here; a pin that is no number keeps the last one. From here on only the copies fbK<pin>.Old are used
xNoNum := fbTs.Bad OR NOT LibIsNum(iSpExt) OR NOT LibIsNum(iTrkVal) OR NOT LibIsNum(rOpSpIn) OR NOT LibIsNum(rOpOutIn); // signals and operator values: the value in force stays, and that shows
fbKKp(X := Kp);
xNoNum := xNoNum OR fbKKp.Bad;
fbKTi(X := Ti);
xNoNum := xNoNum OR fbKTi.Bad;
fbKTd(X := Td);
xNoNum := xNoNum OR fbKTd.Bad;
fbKPvLo(X := PvLo);
xNoNum := xNoNum OR fbKPvLo.Bad;
fbKPvHi(X := PvHi);
xNoNum := xNoNum OR fbKPvHi.Bad;
fbKSpLo(X := SpLo);
xNoNum := xNoNum OR fbKSpLo.Bad;
fbKSpHi(X := SpHi);
xNoNum := xNoNum OR fbKSpHi.Bad;
fbKSpRate(X := SpRate);
xNoNum := xNoNum OR fbKSpRate.Bad;
fbKOutLo(X := OutLo);
xNoNum := xNoNum OR fbKOutLo.Bad;
fbKOutHi(X := OutHi);
xNoNum := xNoNum OR fbKOutHi.Bad;
fbKSafeOut(X := SafeOut);
xNoNum := xNoNum OR fbKSafeOut.Bad;
fbKDevLim(X := DevLim);
xNoNum := xNoNum OR fbKDevLim.Bad;
fbKDevDly(X := DevDly);
xNoNum := xNoNum OR fbKDevDly.Bad;
// parameters: limited and shown
oParLim := xNoNum OR fbKKp.Old <= 0.0 OR fbKPvHi.Old - fbKPvLo.Old < 0.001 OR fbKSpLo.Old > fbKSpHi.Old OR fbKOutLo.Old > fbKOutHi.Old OR fbKOutLo.Old < 0.0 OR fbKOutHi.Old > 100.0
    OR fbKTi.Old < 0.0 OR (fbKTi.Old > 0.0 AND fbKTi.Old < fbTs.TS) OR fbKTd.Old < 0.0 OR (fbKTd.Old > 0.0 AND fbKTd.Old < fbTs.TS) OR fbKDevDly.Old < 0.0 OR (fbKDevDly.Old > 0.0 AND fbKDevDly.Old < fbTs.TS)
    OR fbKSpRate.Old < 0.0 OR fbKDevLim.Old < 0.0 OR fbKSafeOut.Old < 0.0 OR fbKSafeOut.Old > 100.0 OR iBadAct < 0 OR iBadAct > 1;
rTi := MAX(REAL_TO_LREAL(fbKTi.Old), fbTs.TS);
rSpan := SEL(fbKPvHi.Old - fbKPvLo.Old < 0.001, fbKPvHi.Old - fbKPvLo.Old, 100.0);
rSpLo := SEL(fbKSpLo.Old > fbKSpHi.Old, fbKSpLo.Old, fbKPvLo.Old);
rSpHi := SEL(fbKSpLo.Old > fbKSpHi.Old, fbKSpHi.Old, fbKPvLo.Old + rSpan);
rOutLo := SEL(fbKOutLo.Old > fbKOutHi.Old, LIMIT(0.0, fbKOutLo.Old, 100.0), 0.0);
rOutHi := SEL(fbKOutLo.Old > fbKOutHi.Old, LIMIT(0.0, fbKOutHi.Old, 100.0), 100.0);

IF NOT xInit THEN // the first call: go on from the output before the restart, which OpOut has kept
    rOutOld := LibNum(rOpOutIn, fbKSafeOut.Old);
    rSimX := LIMIT(0.0, LibNum(rOpOutIn, 0.0), 100.0);
END_IF
// memory that is no number (a client wrote it past the pins) is thrown away; the integral comes from its copy, without one it is set as on the way to Auto
oOut := LIMIT(0.0, LibNum(rOutOld, LibNum(rOpOutIn, fbKSafeOut.Old)), 100.0); // the last output, from the block's own copy and not from the pin; or from OpOut, which follows it: a held valve stays where it is
oSp := LibNum(oSp, LibNum(rOpSpIn, rSpLo));
oPvUsed := LibNum(oPvUsed, fbKPvLo.Old);
rXOld := LibNum(rXOld, oPvUsed);
rSimX := LibNumL(rSimX, oOut);
rSp := LIMIT(rSpLo, LibNumL(rSp, oSp), rSpHi); // a ramp from far outside would take years
rOpSpOld := LibNum(rOpSpOld, oSp);
rOpSp := LibNum(rOpSpIn, SEL(xInit, oSp, rOpSpOld));
IF NOT LibIsNumL(rD) THEN
    rD := 0.0; // only the D action of this moment is lost
END_IF
rDMax := 10000.0 * ABS(REAL_TO_LREAL(fbKKp.Old));
IF ABS(rD) > rDMax THEN // a number, but no movement of the process gives it
    rD := 0.0;
END_IF
xI1 := xPidOld;
xI2 := xPidOld2;
xI3 := xPidOld3;
xWasPid := (xI1 AND xI2) OR (xI1 AND xI3) OR (xI2 AND xI3);
rInt := rI; // each copy is read once: a client can write between two reads. No comparison with a value that is no number: it stops the PLC
rInt2 := rIOld;
rInt3 := rIOld2;
xI1 := LibIsNumL(rInt);
xI2 := LibIsNumL(rInt2);
xI3 := LibIsNumL(rInt3);
IF xI1 AND xI2 AND_THEN rInt = rInt2 THEN
    ; // the normal case
ELSIF xI1 AND xI3 AND_THEN rInt = rInt3 THEN
    ;
ELSIF xI2 AND xI3 AND_THEN rInt2 = rInt3 THEN
    rInt := rInt2;
ELSIF xI1 AND NOT xI2 AND NOT xI3 THEN
    ; // the only number left
ELSIF xI2 AND NOT xI1 AND NOT xI3 THEN
    rInt := rInt2;
ELSIF xI3 AND NOT xI1 AND NOT xI2 THEN
    rInt := rInt3;
ELSE
    rInt := 0.0;
    xWasPid := FALSE; // no two agree: worked out again from the last output
END_IF

IF oMode <> nModeOld THEN
    IF nModeOld = 3 THEN
        rOpSp := oSp;
    END_IF
    nModeOld := oMode;
END_IF

// PV, or in Sim the loop-back, with the sign that makes the loop stable
IF iSim THEN
    rSimX := rSimX + (oOut - rSimX) * fbTs.TS / 30.0;
    oPvUsed := fbKPvLo.Old + LREAL_TO_REAL(SEL(iDir, rSimX, 100.0 - rSimX)) * rSpan / 100.0;
ELSE
    rSimX := oOut;
    IF LibIsNum(rPv) THEN // a NaN counts as a bad PV, the last number stays
        oPvUsed := rPv;
    END_IF
END_IF
xBad := (PvBad OR NOT LibIsNum(rPv)) AND NOT iSim;

// set value: limits, ramp
rOpSp := LIMIT(rSpLo, rOpSp, rSpHi);
LibPut(X := OpSp, TOOK := rOpSpIn, NEW := rOpSp);
rTgt := LIMIT(rSpLo, SEL(oMode = 3, rOpSp, LibNum(iSpExt, oSp)), rSpHi);
rStep := fbKSpRate.Old / 60.0 * LREAL_TO_REAL(fbTs.TS);
IF NOT xInit THEN
    rSp := rTgt;
    rXOld := oPvUsed;
    xInit := TRUE;
ELSIF fbKSpRate.Old > 0.0 THEN
    rSp := LIMIT(rSp - rStep, REAL_TO_LREAL(rTgt), rSp + rStep);
ELSE
    rSp := rTgt;
END_IF
oSp := LREAL_TO_REAL(rSp);

oErr := (oPvUsed - oSp) / rSpan * SEL(iDir, -100.0, 100.0);
IF xBadOld THEN // the way from the held or substitute value to the healed one is no movement of the process
    rXOld := oPvUsed;
END_IF
xBadOld := xBad;
IF fbKTd.Old > 0.0 AND NOT xBad THEN
    IF fbTs.TS > 0.0 THEN
        rD := rD + (REAL_TO_LREAL(fbKKp.Old) * fbKTd.Old * (oPvUsed - rXOld) / rSpan * SEL(iDir, -100.0, 100.0) / fbTs.TS - rD) * fbTs.TS / (fbKTd.Old / 10.0 + fbTs.TS);
        rD := LIMIT(-rDMax, rD, rDMax);
    END_IF
ELSE
    rD := 0.0;
END_IF
rXOld := oPvUsed;

// output by priority
oTrk := iTrkOn;
oForced := xBad AND oMode >= 2 AND NOT iTrkOn;
xPid := oMode >= 2 AND NOT iTrkOn AND NOT oForced;
IF iTrkOn THEN
    rU := LIMIT(0.0, LibNum(iTrkVal, oOut), 100.0);
ELSIF oForced THEN
    rU := SEL(iBadAct = 1, oOut, LIMIT(0.0, fbKSafeOut.Old, 100.0));
ELSIF NOT xPid THEN
    rU := LIMIT(0.0, LibNum(rOpOutIn, oOut), 100.0);
    LibPut(X := OpOut, TOOK := rOpOutIn, NEW := LREAL_TO_REAL(rU));
ELSE
    IF NOT xWasPid THEN
        rD := 0.0; // a kick from before the change to Auto dies away; an integral that cancels it would not
        rInt := LIMIT(rOutLo, oOut, rOutHi) - fbKKp.Old * oErr; // from the output this call can give: from one below OutLo it would stay at OutLo for long
    ELSIF fbKTi.Old > 0.0 THEN
        rStepI := fbKKp.Old * fbTs.TS / rTi * oErr;
        IF NOT (oOut >= rOutHi - 0.0001 AND rStepI > 0.0) AND NOT (oOut <= rOutLo + 0.0001 AND rStepI < 0.0) THEN
            rInt := rInt + rStepI;
        END_IF
    END_IF
    rU := LIMIT(rOutLo, fbKKp.Old * oErr + rInt + rD, rOutHi);
END_IF
xPidOld := xPid;
xPidOld2 := xPid;
xPidOld3 := xPid;
rI := rInt;
rIOld := rInt;
rIOld2 := rInt;
rOpSpOld := rOpSp;
oAtLim := xPid AND (rU >= rOutHi - 0.0001 OR rU <= rOutLo + 0.0001);
oOut := LREAL_TO_REAL(rU);
rOutOld := oOut;
IF oMode <> 1 OR iTrkOn THEN
    LibPut(X := OpOut, TOOK := rOpOutIn, NEW := oOut);
END_IF

fbDev(X := xPid AND ABS(oErr) > fbKDevLim.Old, DLY := fbKDevDly.Old, TS := fbTs.TS);
oAlmDev := fbDev.Q;
IF oAlmDev AND NOT xDevOld THEN
    oUnack := TRUE;
END_IF
xDevOld := oAlmDev;

oStatus := 0;
oStatus.1 := xBad;
oStatus.2 := oForced;
oStatus.3 := oMode = 1;
oStatus.5 := iSim;
oStatus.6 := oUnack;
oStatus.8 := iTrkOn;
oStatus.9 := oMode = 3;
oStatus.10 := oParLim;

// the outputs last: a client can write them too, so none is read back
Out := oOut;
Sp := oSp;
Mode := oMode;
Forced := oForced;
AtLim := oAtLim;
ParLim := oParLim;
Status := oStatus;
Err := oErr;
Trk := oTrk;
PvUsed := oPvUsed;
AlmDev := oAlmDev;
Unack := oUnack;
END_FUNCTION_BLOCK
