// The tuner of one loop, in normalised units. It knows no controller: a binding (LibTune, FB_TUNEPB) fills X, carries Drv and Val to the
// output and writes WKp, WTi, WTd when Wr is TRUE. It proposes, the operator applies.
// PERSISTENT: rule, last result, the values before the last apply, both times. A test itself does not survive a restart.
FUNCTION_BLOCK FB_TUNE
VAR_INPUT
    Par : ST_TunePar;
    X : ST_TuneIn;
    TS : REAL; // s since the last call
END_VAR
VAR_IN_OUT
    H : ST_TuneHmi;
    Grp : INT; // lock shared by the loops of one plant: Id of the tuner that runs, 0 = none
    Evt : FB_TUNELOG;
END_VAR
VAR_OUTPUT
    Drv : BOOL; // the tuner drives the output with Val
    Val : REAL; // %
    Wr : BOOL; // one call: write the tuning below
    WKp : REAL;
    WTi : REAL;
    WTd : REAL;
    Running : BOOL;
    Reason : INT; // why the last test was aborted
    Refused : INT; // why the last start was refused
    RunT : LREAL; // s since the start
    Seq : SEQ_Tune;
END_VAR
VAR PERSISTENT
    nRule : INT;
    xValid : BOOL;
    rKu : REAL;
    rTu : REAL;
    rTurn : REAL; // apparent dead time, s; 0 = not known
    rAmp : REAL;
    rHz : REAL;
    rDz : REAL;
    xOld : BOOL; // there are values to go back to
    rOldKp : REAL;
    rOldTi : REAL;
    rOldTd : REAL;
    sRes : STRING(23);
    sApp : STRING(23);
    xUndone : BOOL; // sApp is the time of an undo
END_VAR
VAR
    P : ST_TunePar; // Par inside sane limits
    Trend : FB_TREND;
    xReq : BOOL; // a start on its way into the sequence
    xCan : BOOL; // an abort on its way
    xCls : BOOL; // a close on its way
    xEnded : BOOL; // the end of this test has been dealt with
    xFresh : BOOL;
    xDrvOld : BOOL;
    xRel : BOOL;
    nAb : INT;
    nRef : INT;
    nStepOld : INT;
    rRoom : REAL;
    rPKp : REAL;
    rPTi : REAL;
    rPTd : REAL;
    xClamp : BOOL;
    xNoD : BOOL;
    rCtr : REAL; // output in the middle of the trend
    xMem : BOOL; // a number in the memory of the test was none in this call
END_VAR
VAR_TEMP // no client reaches these
    nRuleIn : INT; // what the page wrote, read once
    nR : INT;
    xAbo : BOOL; // the buttons of this call. Each is cleared only when it was seen: one that is pressed in the meantime stays for the next call
    xApp : BOOL;
    xSta : BOOL;
    xUnd : BOOL;
END_VAR
// ---- memory that is no number is thrown away. In a test: the test ends. A result or old values with one in them: there is no result, no way back
xMem := X.Spoilt;
xMem := Seq.Settle.Check(rU := X.U) OR xMem;
xMem := Seq.Relay.Check() OR xMem;
xMem := F_FixL(ADR(Seq.rTime), 0.0) OR xMem;
xMem := F_FixL(ADR(RunT), 0.0) OR xMem;
F_Fix(ADR(Val), X.U);
F_Fix(ADR(WKp), 0.0);
F_Fix(ADR(WTi), 0.0);
F_Fix(ADR(WTd), 0.0);
F_Fix(ADR(rPKp), 0.0);
F_Fix(ADR(rPTi), 0.0);
F_Fix(ADR(rPTd), 0.0);
F_Fix(ADR(rCtr), X.U);
IF F_Fix(ADR(rKu), 0.0) OR F_Fix(ADR(rTu), 0.0) OR F_Fix(ADR(rTurn), 0.0) OR F_Fix(ADR(rAmp), 0.0) OR F_Fix(ADR(rHz), 0.0) OR F_Fix(ADR(rDz), 0.0) THEN
    xValid := FALSE;
    xFresh := FALSE;
    rPKp := 0.0;
    rPTi := 0.0;
    rPTd := 0.0;
END_IF
IF xValid AND (rKu <= 0.0 OR rTu <= 0.0 OR rTu > MAX(Par.TMax, Par.TSet + 10.0)) THEN // numbers, but no test measures them: no result
    xValid := FALSE;
    xFresh := FALSE;
    rPKp := 0.0;
    rPTi := 0.0;
    rPTd := 0.0;
END_IF
IF F_Fix(ADR(rOldKp), 0.0) OR F_Fix(ADR(rOldTi), 0.0) OR F_Fix(ADR(rOldTd), 0.0) THEN
    xOld := FALSE;
END_IF
P := Par;
P.D0 := LIMIT(2.0, Par.D0, 50.0);
P.H0 := LIMIT(0.05, Par.H0, 5.0);
P.TSet := LIMIT(10.0, Par.TSet, 3600.0);
P.Guard := LIMIT(1.0, Par.Guard, 50.0);
P.Band := LIMIT(0.1, Par.Band, P.Guard);
P.TMax := MAX(Par.TMax, P.TSet + 10.0);
P.KpMin := MAX(Par.KpMin, 0.001);
P.KpMax := MAX(Par.KpMax, P.KpMin);
P.TiMin := MAX(Par.TiMin, 0.1);
P.TiMax := MAX(Par.TiMax, P.TiMin);

// ---- the rule and its proposal
nRuleIn := H.Rule;
nR := SEL(nRule = 0, nRule, Par.Rule0);
IF nRuleIn <> 0 THEN // the page has written, or shows the last one
    nR := nRuleIn;
END_IF
IF nR < 1 OR nR > SEL(X.HasTd, 2, 3) THEN // a PID rule without a D part would be the wildest PI: the calm one instead
    nR := 1;
END_IF
nRule := nR;
IF nRuleIn <> nR THEN
    H.Rule := nR;
END_IF
xClamp := FALSE;
xNoD := FALSE;
IF xValid THEN
    CASE nR OF
        2: // fast PI, Ziegler and Nichols
            rPKp := 0.45 * rKu;
            rPTi := rTu / 1.2;
            rPTd := 0.0;
        3: // PID, Tyreus and Luyben
            rPKp := rKu / 2.2;
            rPTi := 2.2 * rTu;
            // The D part has 11 times Kp at high frequency (its filter is Td / 10). With a dead time much longer than the lag that makes the loop unstable at the
            // second and third turn of the phase: lag 5 s, dead time 30 s has a loop gain of 1.13 there. Not known counts as too long
            xNoD := rTurn <= 0.0 OR rTurn > 0.34 * rTu;
            rPTd := SEL(xNoD, rTu / 6.3, 0.0);
    ELSE // calm PI, Tyreus and Luyben
        rPKp := rKu / 3.2;
        rPTi := 2.2 * rTu;
        rPTd := 0.0;
    END_CASE
    xClamp := rPKp < P.KpMin OR rPKp > P.KpMax OR rPTi < P.TiMin OR rPTi > P.TiMax;
    rPKp := LIMIT(P.KpMin, rPKp, P.KpMax);
    rPTi := LIMIT(P.TiMin, rPTi, P.TiMax);
    rPTd := LIMIT(0.0, rPTd, P.TiMax);
END_IF

// ---- may a start go on
rRoom := MIN(P.D0, MIN(X.U - X.OutLo, X.OutHi - X.U));
nRef := 0;
IF X.PvBad THEN
    nRef := 12;
ELSIF NOT X.Auto THEN
    nRef := 11;
ELSIF X.Held THEN
    nRef := 15;
ELSIF Grp <> 0 AND Grp <> Par.Id THEN
    nRef := 16;
ELSIF rRoom < 2.0 THEN
    nRef := 14;
END_IF

// ---- commands
xAbo := H.OpAbort;
IF xAbo THEN
    H.OpAbort := FALSE;
END_IF
xApp := H.OpApply;
IF xApp THEN
    H.OpApply := FALSE;
END_IF
xSta := H.OpStart;
IF xSta THEN
    H.OpStart := FALSE;
END_IF
xUnd := H.OpUndo;
IF xUnd THEN
    H.OpUndo := FALSE;
END_IF
Running := Seq.nStep >= 1 AND Seq.nStep <= 3;
Wr := FALSE;
IF xAbo THEN // stronger than a start in the same call
    IF Running OR xReq THEN
        xCan := TRUE;
    ELSE
        xCls := TRUE;
        Refused := 0;
    END_IF
ELSIF xApp THEN
    IF Seq.nStep = 4 AND xFresh AND NOT xReq AND NOT xCls THEN // only a result just measured, and only once: a second one would overwrite the old values
        rOldKp := X.Kp;
        rOldTi := X.Ti;
        rOldTd := X.Td;
        xOld := TRUE;
        WKp := rPKp;
        WTi := rPTi;
        WTd := rPTd;
        Wr := TRUE;
        xCls := TRUE;
        sApp := Evt.Now;
        xUndone := FALSE;
        Evt.Note(sTag := Par.Tag, sWhat := 'applied', sText := F_KpTi(WKp, WTi, WTd));
    END_IF
ELSIF xSta THEN
    IF Running OR xReq THEN
        Refused := 17;
        Evt.Note(sTag := Par.Tag, sWhat := 'refused', sText := F_TuneText(17));
    ELSIF Seq.nStep = 4 AND nRef <> 0 THEN // a start that cannot go on must not cost the result that waits for Apply
        Refused := nRef;
        Evt.Note(sTag := Par.Tag, sWhat := 'refused', sText := F_TuneText(nRef));
    ELSE
        xReq := TRUE;
        xCls := FALSE;
    END_IF
ELSIF xUnd THEN
    IF xOld AND NOT Running AND NOT xReq THEN
        WKp := rOldKp;
        WTi := rOldTi;
        WTd := rOldTd;
        Wr := TRUE;
        xOld := FALSE;
        sApp := Evt.Now;
        xUndone := TRUE;
        Evt.Note(sTag := Par.Tag, sWhat := 'undone', sText := F_KpTi(WKp, WTi, WTd));
    END_IF
END_IF

// ---- must a test end
nAb := 0;
IF (Seq.nStep = 2 OR Seq.nStep = 3) AND NOT xEnded THEN
    IF xMem THEN
        nAb := 20;
    ELSIF xCan THEN
        nAb := 1;
    ELSIF X.PvBad THEN
        nAb := 2;
    ELSIF NOT X.Auto THEN
        nAb := 5;
    ELSIF X.Held THEN
        nAb := 6;
    ELSIF Seq.nStep = 3 AND ABS(X.Sp - Seq.Settle.Sp0) > P.H0 THEN
        nAb := 18;
    ELSIF Seq.nStep = 3 AND ABS(X.E) > P.Guard THEN
        nAb := 3;
    ELSIF Seq.nStep = 3 AND (Seq.Settle.Out0 - Seq.Settle.Dz < X.OutLo - 0.01 OR Seq.Settle.Out0 + Seq.Settle.Dz > X.OutHi + 0.01) THEN
        nAb := 9; // a relay that is cut by a limit gives a wrong Ku, too high
    ELSIF RunT >= P.TMax THEN
        nAb := SEL(Seq.nStep = 3, 8, 4);
    END_IF
END_IF
IF Running THEN
    RunT := RunT + TS;
END_IF

Seq(xStart := xReq, xClose := xCls, nAbort := nAb, nRefuse := nRef, X := X, Par := P, TS := TS);

// ---- a new step
IF Seq.nStep <> nStepOld THEN
    IF Seq.nStep = 1 THEN
        xReq := FALSE;
        xCls := FALSE;
        xEnded := FALSE;
        xFresh := FALSE;
        RunT := 0.0;
        Reason := 0;
        Refused := Seq.nRef;
        IF Refused = 0 THEN
            Grp := Par.Id;
            Evt.Note(sTag := Par.Tag, sWhat := 'started', sText := '');
        ELSE
            xCan := FALSE;
            Evt.Note(sTag := Par.Tag, sWhat := 'refused', sText := F_TuneText(Refused));
        END_IF
    ELSIF Seq.nStep = 0 THEN
        xCls := FALSE;
        xCan := FALSE;
        Reason := 0;
        xFresh := FALSE;
    END_IF
    nStepOld := Seq.nStep;
END_IF

// ---- the end of a test
IF nAb = 0 AND NOT xEnded AND Seq.nFail <> 0 THEN
    nAb := Seq.nFail;
END_IF
IF nAb <> 0 AND NOT xEnded THEN
    xEnded := TRUE;
    Reason := nAb;
    Grp := 0;
    Evt.Note(sTag := Par.Tag, sWhat := 'aborted', sText := F_TuneText(Reason));
ELSIF Seq.xDone AND NOT xEnded THEN
    xEnded := TRUE;
    Grp := 0;
    xValid := TRUE;
    xFresh := TRUE;
    rKu := Seq.Relay.Ku;
    rTu := Seq.Relay.Tu;
    rTurn := Seq.Relay.Turn;
    rAmp := Seq.Relay.Amp;
    rHz := Seq.Settle.Hz;
    rDz := Seq.Settle.Dz;
    sRes := Evt.Now;
    Evt.Note(sTag := Par.Tag, sWhat := 'result', sText := CONCAT(CONCAT('Ku ', F_Dec(rKu, 2)), CONCAT(CONCAT(', Tu ', F_Dec(rTu, 1)), ' s')));
END_IF
IF xEnded AND Running THEN // in the call of the end
    xCan := FALSE;
    Refused := 0;
END_IF

// ---- the output: the relay; after it one call at the output the test began with, where the tuner is still entitled to it
xRel := Seq.nStep = 3 AND NOT xEnded;
Drv := FALSE;
IF xRel THEN
    Drv := TRUE;
    Val := LIMIT(X.OutLo, Seq.Settle.Out0 + SEL(Seq.Relay.High, -Seq.Settle.Dz, Seq.Settle.Dz), X.OutHi);
ELSIF xDrvOld THEN
    Val := Seq.Settle.Out0;
    // by the state of the loop, not by the reason: two things can happen in one call
    IF X.Held THEN
        Drv := FALSE; // the interlock has it
    ELSIF NOT X.Auto THEN
        Drv := NOT X.ManSet; // a manual output stands; without one the relay's last level would
    ELSIF X.PvBad THEN
        Drv := X.KeepOut; // the controller's own action for a bad value; if that is to hold, then not the relay's last level
    ELSE
        Drv := TRUE;
    END_IF
END_IF
xDrvOld := xRel;
Running := Seq.nStep >= 1 AND Seq.nStep <= 3 AND NOT xEnded;

// ---- the page
IF Seq.nStep = 1 AND Refused = 0 THEN
    rCtr := X.U;
ELSIF Seq.nStep = 3 THEN
    rCtr := Seq.Settle.Out0;
END_IF
Trend(RST := Seq.nStep = 1 AND Refused = 0, Rec := Running AND Seq.nRef = 0, E := X.PvSp, U := SEL(xRel, X.U, Val), Ctr := rCtr, Guard := P.Guard, TS := TS, H := H);
H.Step := Seq.nStep;
H.StepT := LREAL_TO_REAL(Seq.rTime);
H.Running := Running;
H.Cycle := Seq.Relay.Cycle;
H.Good := Seq.Relay.Good;
CASE Seq.nStep OF
    2: H.Progress := 20.0 * Seq.Settle.SetT / P.TSet;
    3: H.Progress := SEL(Seq.Relay.Cycle > 0, 20.0, 40.0 + 20.0 * INT_TO_REAL(Seq.Relay.Good));
    4: H.Progress := 100.0;
ELSE
    H.Progress := 0.0;
END_CASE
H.Fault := Reason <> 0 OR Refused <> 0;
H.Info := F_TuneText(SEL(Reason <> 0, Refused, Reason));
H.Fresh := xFresh;
H.Valid := xValid;
H.Ku := rKu;
H.Tu := rTu;
H.Amp := rAmp;
H.Hz := rHz;
H.Dz := rDz;
H.PKp := rPKp;
H.PTi := rPTi;
H.PTd := rPTd;
H.NoD := xNoD;
H.Turn := rTurn;
H.DKp := (rPKp - X.Kp) / MAX(X.Kp, 0.001) * 100.0;
H.DTi := (rPTi - X.Ti) / MAX(X.Ti, 0.1) * 100.0;
H.Clamp := xClamp;
H.CanUndo := xOld AND NOT Running;
H.OldKp := rOldKp;
H.OldTi := rOldTi;
H.OldTd := rOldTd;
H.TimeRes := sRes;
H.TimeApp := sApp;
H.Undone := xUndone;
H.D0 := P.D0;
H.Guard := P.Guard;
H.OutLo := X.OutLo;
H.OutHi := X.OutHi;
H.HasTd := X.HasTd;
END_FUNCTION_BLOCK

TYPE ST_LogLine :
STRUCT
    Time_ : STRING(23);
    Tag : STRING(15);
    What : STRING(15);
    Text : STRING(79);
END_STRUCT
END_TYPE

// The events of all tuners, the newest first, and the time of day of the controller. PERSISTENT.
FUNCTION_BLOCK FB_TUNELOG
VAR_OUTPUT
    Now : STRING(23); // local time of the controller, yyyy-mm-dd-hh:mm:ss
END_VAR
VAR_OUTPUT PERSISTENT
    Line1 : ST_LogLine; // single variables: the page cannot map elements of an array
    Line2 : ST_LogLine;
    Line3 : ST_LogLine;
    Line4 : ST_LogLine;
    Line5 : ST_LogLine;
    Line6 : ST_LogLine;
    Line7 : ST_LogLine;
    Line8 : ST_LogLine;
    nCount : UDINT;
END_VAR
VAR
    fbTime : FB_LocalSystemTime := (bEnable := TRUE, dwCycle := 5);
END_VAR
fbTime();
Now := LEFT(SYSTEMTIME_TO_STRING(fbTime.systemTime), 19);
METHOD Note
VAR_INPUT
    sTag : STRING(15);
    sWhat : STRING(15);
    sText : STRING(79);
END_VAR
Line8 := Line7;
Line7 := Line6;
Line6 := Line5;
Line5 := Line4;
Line4 := Line3;
Line3 := Line2;
Line2 := Line1;
Line1.Time_ := Now;
Line1.Tag := sTag;
Line1.What := sWhat;
Line1.Text := sText;
nCount := nCount + 1;
END_METHOD
END_FUNCTION_BLOCK

// 12.345 with 2 decimals: 12.35
FUNCTION F_Dec : STRING(15)
VAR_INPUT
    rX : REAL;
    n : INT; // decimals, 0 to 3
END_VAR
VAR
    d : DINT;
    k : DINT := 1;
    i : INT;
END_VAR
FOR i := 1 TO n DO
    k := k * 10;
END_FOR
d := REAL_TO_DINT(LIMIT(0.0, rX, 99999.0) * DINT_TO_REAL(k));
F_Dec := DINT_TO_STRING(d / k);
IF n > 0 THEN
    F_Dec := CONCAT(CONCAT(F_Dec, '.'), RIGHT(CONCAT('000', DINT_TO_STRING(d MOD k)), n));
END_IF
END_FUNCTION

FUNCTION F_KpTi : STRING(79)
VAR_INPUT
    rKp : REAL;
    rTi : REAL;
    rTd : REAL;
END_VAR
F_KpTi := CONCAT(CONCAT('Kp ', F_Dec(rKp, 2)), CONCAT(CONCAT(', Ti ', F_Dec(rTi, 1)), ' s'));
IF rTd > 0.0 THEN
    F_KpTi := CONCAT(F_KpTi, CONCAT(CONCAT(', Td ', F_Dec(rTd, 1)), ' s'));
END_IF
END_FUNCTION
