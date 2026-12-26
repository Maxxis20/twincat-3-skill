// LibAnalog 1.0: one measurement. Value in the priority Sim > bad (hold or substitute) > measured. Limits with on-delay and
// hysteresis, no off-delay; while bad the limits hold and their delays stop. PERSISTENT: the parameters and Supp.
FUNCTION_BLOCK LibAnalog
VAR_INPUT
    Raw : REAL; // mA
    SimVal : REAL; // value while Sim, EU
    Sim : BOOL;
    OpReset : BOOL; // operator pulses; nothing latches here, so both only acknowledge
    OpAck : BOOL;
    TS : REAL; // 0 = measured; > 0 = seconds since the last call
END_VAR
VAR_INPUT PERSISTENT
    Supp : BOOL; // hides the annunciated alarms, never the limit states
    RawLo : REAL := 4.0;
    RawHi : REAL := 20.0;
    EuLo : REAL := 0.0;
    EuHi : REAL := 100.0;
    Unit : STRING(8) := '%';
    BadLo : REAL := 3.6; // mA, NAMUR NE 43 failure band
    BadHi : REAL := 21.0;
    BadDly : REAL := 0.5; // s, both ways; not in the first call after a start: out of range there is bad at once
    FiltT : REAL := 2.0; // s, first-order filter; 0 = off
    LimHH : REAL := 90.0;
    LimH : REAL := 80.0;
    LimL : REAL := 20.0;
    LimLL : REAL := 10.0;
    Hyst : REAL := 1.0;
    DlyHL : REAL := 5.0; // s
    DlyHHLL : REAL := 2.0; // s
    SubstMode : INT; // on bad: 0 hold the last good value, 1 SubstVal
    SubstVal : REAL;
END_VAR
VAR_OUTPUT
    Pv : REAL;
    Bad : BOOL;
    HH : BOOL; // limit states, for interlocks
    H : BOOL;
    L : BOOL;
    LL : BOOL;
    AlmHH : BOOL; // annunciated alarms
    AlmH : BOOL;
    AlmL : BOOL;
    AlmLL : BOOL;
    AlmBad : BOOL;
    ParLim : BOOL; // limits out of order, no raw or EU span, BadLo above BadHi, a negative hysteresis (0 counts then), SubstMode not 0 or 1, a negative time or one below a cycle (0 = no delay, no filter)
    Status : WORD; // 1 bad, 5 Sim, 6 unacknowledged, 8 Supp, 10 ParLim
    PvMeas : REAL; // before the filter
    Unack : BOOL;
END_VAR
VAR
    fbTs : LibCycle;
    fbRst : LibEdge;
    fbAck : LibEdge;
    fbBad : LibDelay;
    fbGood : LibDelay;
    fbHH : LibDelay;
    fbH : LibDelay;
    fbL : LibDelay;
    fbLL : LibDelay;
    xOor : BOOL;
    rF : LREAL; // filter
    fbKRawLo : LibKeep := (Old := 4.0);
    fbKRawHi : LibKeep := (Old := 20.0);
    fbKEuLo : LibKeep := (Old := 0.0);
    fbKEuHi : LibKeep := (Old := 100.0);
    fbKBadLo : LibKeep := (Old := 3.6);
    fbKBadHi : LibKeep := (Old := 21.0);
    fbKBadDly : LibKeep := (Old := 0.5);
    fbKFiltT : LibKeep := (Old := 2.0);
    fbKLimHH : LibKeep := (Old := 90.0);
    fbKLimH : LibKeep := (Old := 80.0);
    fbKLimL : LibKeep := (Old := 20.0);
    fbKLimLL : LibKeep := (Old := 10.0);
    fbKHyst : LibKeep := (Old := 1.0);
    fbKDlyHL : LibKeep := (Old := 5.0);
    fbKDlyHHLL : LibKeep := (Old := 2.0);
    fbKSubstVal : LibKeep := (Old := 0.0);
    xNoNum : BOOL; // a parameter was no number in this call
    xInit : BOOL;
    xCalled : BOOL;
    aOld : ARRAY[1..5] OF BOOL;
END_VAR
VAR_TEMP // one call only, no client reaches these: o... the outputs, i... the inputs that are used more than once
    iSim : BOOL;
    rHyst : REAL;
    iSimVal : REAL;
    iSupp : BOOL;
    iSubstMode : INT;
    oPv : REAL;
    oBad : BOOL;
    oHH : BOOL;
    oH : BOOL;
    oL : BOOL;
    oLL : BOOL;
    oAlmHH : BOOL;
    oAlmH : BOOL;
    oAlmL : BOOL;
    oAlmLL : BOOL;
    oAlmBad : BOOL;
    oParLim : BOOL;
    oStatus : WORD;
    oPvMeas : REAL;
    oUnack : BOOL;
    rH : REAL;
    rL : REAL;
    rEuA : REAL; // the measurement at BadLo and at BadHi: a good one is never outside
    rEuB : REAL;
    xFar : BOOL;
    rRaw : REAL;
END_VAR
// what the call works with: each input that is used more than once is read here, and the outputs that hold a state
iSim := Sim;
iSimVal := SimVal;
iSupp := Supp;
iSubstMode := SubstMode;
oPv := Pv;
oBad := Bad;
oHH := HH;
oH := H;
oL := L;
oLL := LL;
oUnack := Unack;
rRaw := Raw;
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
// parameters: each pin is read once, here; a pin that is no number keeps the last one. From here on only the copies fbK<pin>.Old are used
xNoNum := fbTs.Bad OR NOT LibIsNum(iSimVal);
fbKRawLo(X := RawLo);
xNoNum := xNoNum OR fbKRawLo.Bad;
fbKRawHi(X := RawHi);
xNoNum := xNoNum OR fbKRawHi.Bad;
fbKEuLo(X := EuLo);
xNoNum := xNoNum OR fbKEuLo.Bad;
fbKEuHi(X := EuHi);
xNoNum := xNoNum OR fbKEuHi.Bad;
fbKBadLo(X := BadLo);
xNoNum := xNoNum OR fbKBadLo.Bad;
fbKBadHi(X := BadHi);
xNoNum := xNoNum OR fbKBadHi.Bad;
fbKBadDly(X := BadDly);
xNoNum := xNoNum OR fbKBadDly.Bad;
fbKFiltT(X := FiltT);
xNoNum := xNoNum OR fbKFiltT.Bad;
fbKLimHH(X := LimHH);
xNoNum := xNoNum OR fbKLimHH.Bad;
fbKLimH(X := LimH);
xNoNum := xNoNum OR fbKLimH.Bad;
fbKLimL(X := LimL);
xNoNum := xNoNum OR fbKLimL.Bad;
fbKLimLL(X := LimLL);
xNoNum := xNoNum OR fbKLimLL.Bad;
fbKHyst(X := Hyst);
xNoNum := xNoNum OR fbKHyst.Bad;
fbKDlyHL(X := DlyHL);
xNoNum := xNoNum OR fbKDlyHL.Bad;
fbKDlyHHLL(X := DlyHHLL);
xNoNum := xNoNum OR fbKDlyHHLL.Bad;
fbKSubstVal(X := SubstVal);
xNoNum := xNoNum OR fbKSubstVal.Bad;
oParLim := xNoNum OR NOT (fbKLimLL.Old <= fbKLimL.Old AND fbKLimL.Old <= fbKLimH.Old AND fbKLimH.Old <= fbKLimHH.Old) OR ABS(fbKRawHi.Old - fbKRawLo.Old) < 1.0E-6
    OR fbKBadDly.Old < 0.0 OR (fbKBadDly.Old > 0.0 AND fbKBadDly.Old < fbTs.TS) OR fbKDlyHL.Old < 0.0 OR (fbKDlyHL.Old > 0.0 AND fbKDlyHL.Old < fbTs.TS)
    OR fbKDlyHHLL.Old < 0.0 OR (fbKDlyHHLL.Old > 0.0 AND fbKDlyHHLL.Old < fbTs.TS) OR fbKFiltT.Old < 0.0 OR (fbKFiltT.Old > 0.0 AND fbKFiltT.Old < fbTs.TS)
    OR ABS(fbKEuHi.Old - fbKEuLo.Old) < 1.0E-6 OR fbKBadLo.Old > fbKBadHi.Old OR fbKHyst.Old < 0.0 OR iSubstMode < 0 OR iSubstMode > 1;
rHyst := MAX(fbKHyst.Old, 0.0);
rH := MIN(fbKLimH.Old, fbKLimHH.Old); // out of order: the outer limits stay as set, H and L move to them, so no alarm comes later than its interlock
rL := MAX(fbKLimL.Old, fbKLimLL.Old);

// quality, delayed both ways
xOor := TRUE;
IF LibIsNum(rRaw) THEN // a NaN is bad, and must not reach any comparison or sum
    xOor := rRaw < fbKBadLo.Old OR rRaw > fbKBadHi.Old;
END_IF
fbBad(X := xOor AND NOT iSim, DLY := fbKBadDly.Old, TS := fbTs.TS);
fbGood(X := NOT xOor, DLY := fbKBadDly.Old, TS := fbTs.TS);
oBad := NOT iSim AND ((oBad AND NOT fbGood.Q) OR fbBad.Q OR (xOor AND NOT xCalled)); // first call: there is no good value to hold
xCalled := TRUE;

// scaling; the filter takes good values only
IF ABS(fbKRawHi.Old - fbKRawLo.Old) < 1.0E-6 OR NOT LibIsNum(rRaw) THEN
    oPvMeas := fbKEuLo.Old;
ELSE
    oPvMeas := fbKEuLo.Old + (rRaw - fbKRawLo.Old) * (fbKEuHi.Old - fbKEuLo.Old) / (fbKRawHi.Old - fbKRawLo.Old);
END_IF
oPv := LibNum(oPv, oPvMeas);
rEuA := fbKEuLo.Old;
rEuB := fbKEuHi.Old;
IF ABS(fbKRawHi.Old - fbKRawLo.Old) >= 1.0E-6 THEN
    rEuA := fbKEuLo.Old + (fbKBadLo.Old - fbKRawLo.Old) * (fbKEuHi.Old - fbKEuLo.Old) / (fbKRawHi.Old - fbKRawLo.Old);
    rEuB := fbKEuLo.Old + (fbKBadHi.Old - fbKRawLo.Old) * (fbKEuHi.Old - fbKEuLo.Old) / (fbKRawHi.Old - fbKRawLo.Old);
END_IF
xFar := TRUE;
IF LibIsNumL(rF) THEN
    xFar := rF < MIN(rEuA, rEuB) OR rF > MAX(rEuA, rEuB);
END_IF
IF xFar THEN // memory that is no number, or that no good signal can give: the filter starts again from the measurement; while the signal is bad the value last shown holds
    rF := LIMIT(MIN(rEuA, rEuB), oPv, MAX(rEuA, rEuB));
    xInit := FALSE;
END_IF
IF NOT xOor THEN
    IF NOT xInit OR fbKFiltT.Old <= 0.001 THEN
        rF := oPvMeas;
        xInit := TRUE;
    ELSE
        rF := rF + (oPvMeas - rF) * (1.0 - EXP(-fbTs.TS / fbKFiltT.Old)); // 63.2 % after FiltT
    END_IF
END_IF
IF iSim THEN
    oPv := LibNum(iSimVal, oPv);
ELSIF oBad AND iSubstMode = 1 THEN
    oPv := fbKSubstVal.Old;
ELSE
    oPv := LREAL_TO_REAL(rF); // while bad: the last good value
END_IF

// limits: set after the delay without a break, clear past the hysteresis
IF NOT oBad THEN
    fbHH(X := oPv > fbKLimHH.Old, DLY := fbKDlyHHLL.Old, TS := fbTs.TS);
    fbH(X := oPv > rH, DLY := fbKDlyHL.Old, TS := fbTs.TS);
    fbL(X := oPv < rL, DLY := fbKDlyHL.Old, TS := fbTs.TS);
    fbLL(X := oPv < fbKLimLL.Old, DLY := fbKDlyHHLL.Old, TS := fbTs.TS);
    oHH := fbHH.Q OR (oHH AND oPv >= fbKLimHH.Old - rHyst);
    oH := fbH.Q OR (oH AND oPv >= rH - rHyst);
    oL := fbL.Q OR (oL AND oPv <= rL + rHyst);
    oLL := fbLL.Q OR (oLL AND oPv <= fbKLimLL.Old + rHyst);
END_IF
oAlmHH := oHH AND NOT iSupp;
oAlmH := oH AND NOT iSupp;
oAlmL := oL AND NOT iSupp;
oAlmLL := oLL AND NOT iSupp;
oAlmBad := oBad AND NOT iSupp;
IF (oAlmHH AND NOT aOld[1]) OR (oAlmH AND NOT aOld[2]) OR (oAlmL AND NOT aOld[3]) OR (oAlmLL AND NOT aOld[4]) OR (oAlmBad AND NOT aOld[5]) THEN
    oUnack := TRUE;
END_IF
aOld[1] := oAlmHH;
aOld[2] := oAlmH;
aOld[3] := oAlmL;
aOld[4] := oAlmLL;
aOld[5] := oAlmBad;

oStatus := 0;
oStatus.1 := oBad;
oStatus.5 := iSim;
oStatus.6 := oUnack;
oStatus.8 := iSupp;
oStatus.10 := oParLim;

// the outputs last: a client can write them too, so none is read back
Pv := oPv;
Bad := oBad;
HH := oHH;
H := oH;
L := oL;
LL := oLL;
AlmHH := oAlmHH;
AlmH := oAlmH;
AlmL := oAlmL;
AlmLL := oAlmLL;
AlmBad := oAlmBad;
ParLim := oParLim;
Status := oStatus;
PvMeas := oPvMeas;
Unack := oUnack;
END_FUNCTION_BLOCK
