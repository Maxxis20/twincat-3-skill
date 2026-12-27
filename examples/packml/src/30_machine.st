// The main drive: LibMotor of the device library (start, supervision, fault, counters), always in Auto, and the speed set value with a ramp.
// NOT a safety function.
FUNCTION_BLOCK FB_DRIVE
VAR_INPUT
    Run : BOOL;
    SpdSet : REAL; // % of the design speed
    RunFb : BOOL;
    OvlOk : BOOL;
    Rst : BOOL; // reset a fault
END_VAR
VAR_OUTPUT
    Out : BOOL;
    Spd : REAL; // to the converter, %
    Fault : BOOL;
    Stands : BOOL; // nothing turns, or a fault that says the feedback cannot be trusted
END_VAR
VAR
    M : LibMotor := (OpMode := 2, MaxStarts := 0, FbTime := 3.0);
END_VAR
VAR_TEMP // no client reaches these
    rT : REAL;
    rNow : REAL;
END_VAR
M(AutoCmd := Run, RunFb := RunFb, OvlOk := OvlOk, ResetIn := Rst, OpMode := 2, MaxStarts := 0, FbTime := 3.0, FbLoss := 1.0, StartWin := 3600.0, TS := 0.1,
    // not used here, but set in every call: an input that is left out keeps what a client writes into it
    LocRem := TRUE, LocStart := FALSE, LocStop := TRUE, SafIlk1 := TRUE, SafIlk2 := TRUE, SafIlk3 := TRUE, SafIlk4 := TRUE, PrcIlk1 := TRUE, PrcIlk2 := TRUE, PrcIlk3 := TRUE, PrcIlk4 := TRUE,
    Perm1 := TRUE, Perm2 := TRUE, Perm3 := TRUE, Perm4 := TRUE, Sim := FALSE,
    OpStart := FALSE, OpStop := FALSE, OpSvcDone := FALSE, OpReset := FALSE, OpAck := FALSE, MaintHrs := 0.0, MaintStarts := 0);
rT := LIMIT(0.0, F_Num(SpdSet, 0.0), 100.0);
rNow := F_Num(Spd, 0.0);
IF M.RunCmd THEN
    rNow := LIMIT(rNow - 5.0, rT, rNow + 5.0); // 50 % per second
ELSE
    rNow := 0.0;
END_IF
Spd := rNow;
Out := M.Out;
Fault := M.Fault OR M.Tripped;
Stands := NOT Out AND (NOT RunFb OR Fault);
END_FUNCTION_BLOCK

// the same number; FALSE if A is no number
FUNCTION F_Same : BOOL
VAR_INPUT
    A : REAL;
    B : REAL;
END_VAR
F_Same := F_IsNum(A);
IF F_Same THEN
    F_Same := A = B;
END_IF
END_FUNCTION

// One machine: the PackML core with its PackTags, suspend and speed logic, counters, jam check, OEE. What differs from kind to kind is in 25_kinds.st.
// The chart SEQ_PackML only keeps the state. A command is given to it as a pulse of one pass; if the state did not change, the chart had no transition
// for it, and the command is logged as refused. At most one command in a pass: Abort, Stop, own Hold, Hold, own Suspend / Unsuspend / Unhold,
// the line's, the operator's.
// PERSISTENT: unit mode, product, stop reason, counters, OEE, the state for the first pass. After a power loss a machine is Stopped, or Aborted if it was.
FUNCTION_BLOCK FB_MACHINE
VAR_INPUT
    No : INT; // number in the line and in CFG.aMach
    F : ST_MField;
    LineCmd : DINT; // command of the line for this pass, 0 = none
    LineProd : DINT; // product of the line; 0 = this machine works alone and takes it from its PackTags
    RunOut : BOOL; // the line runs empty
    PrevDone : BOOL; // the machine before it is Complete
    PD : INT; // planned downtime: 0, 30, 31, 32
    ClearOk : BOOL := TRUE; // no emergency stop is pressed
    nHour : INT := 1;
    MT : DINT;
    Stamp : STRING(19);
    Coupled : BOOL := TRUE; // it suspends and trims its speed by the conveyors; FALSE only on a test rig
    TstHold : BOOL; // test rig: an acting state does not end. The line sets these four in every call
    TstSC : BOOL; // test rig: state complete, for this pass
    TstDeaf : BOOL; // test rig: the chart takes no command
    PT : ST_PackTags; // written and read from outside, so inputs
    Pg : ST_MPage;
END_VAR
VAR_IN_OUT
    Evt : FB_EVTS;
END_VAR
VAR_OUTPUT
    Cmd : ST_MCmd;
    nState : DINT := 2;
    nGood : INT; // good bottles in this pass
    nAll : INT; // inspected
END_VAR
VAR_OUTPUT PERSISTENT
    Mode : DINT := 1;
    Prod : DINT := 1;
    nReason : INT;
    ProdProcessedTotal : DINT; // since the first start, in every mode
    ProdDefectiveTotal : DINT;
END_VAR
VAR PERSISTENT
    nLast : DINT := 2; // state in the last pass
    nCntTot : DINT; // this shift, Production only
    nCntBad : DINT;
    nTrim : INT := 2; // speed band: 1 low, 2 middle, 3 high
    rMaxOk : REAL;
END_VAR
VAR
    Seq : SEQ_PackML;
    Drv : FB_DRIVE;
    Oee : FB_OEE;
    Fil : FB_FILL;
    Cp : FB_CAP;
    Lab : FB_LABEL;
    Pck : FB_PACK;
    fbStarve : FB_DLY;
    fbBlock : FB_DLY;
    fbDone : FB_DLY;
    nJam : DINT; // passes with the signs of a jam
    nTrip : INT; // stop reason that has taken the run command away: it stays until the machine is in a state without one
    xOwnStop : BOOL; // the machine has stopped itself: its alarm stays in Stopped, until Reset
    fbJog : FB_DLY;
    fbFree : FB_DLY;
    fbFed : FB_DLY;
    nOdd : INT; // passes in which warning 103 still stands
    fbNoJam : FB_DLY;
    fbMis : FB_DLY;
    Starved : BOOL; // with hysteresis, whatever the state
    Blocked : BOOL;
    Jammed : BOOL;
    Mismatch : BOOL;
    xInit : BOOL;
    nKind : INT;
    rDesign : REAL;
    rCur : REAL;
    rPgOld : REAL;
    rPct : REAL; // infeed fill, %
    rSet : REAL;
    nStop : INT; // what the machine itself wants to stop for
    nBad : INT;
    xClr : BOOL;
    nAge : DINT; // passes in this state
    nOld : DINT;
    nCmd : DINT;
    nOwn : DINT;
    nExt : DINT;
    nWhy : DINT;
    nWant : INT; // reason that goes with the command
    xLost : BOOL;
    xSC : BOOL;
    xExtSus : BOOL; // suspended from outside: it does not go on by itself
    xReel : BOOL;
    xRef : BOOL;
    nShow : INT; // stop reason as it is shown
    aImb : ARRAY[0..9] OF DINT; // count check: bottles in minus out minus change, by second
    nBufOld : DINT;
    nSec : INT;
    iImb : INT;
    nSum : DINT;
    dwAl : DWORD; // bit n: alarm 10 + n stands; from 20 on: warning 101 and 102
    dwAlOld : DWORD;
    nRejCmd : DINT; // the last refused command
    nRejState : DINT;
    nRejWhy : DINT;
    xEmpty : BOOL;
END_VAR
VAR_TEMP // no client reaches these: indexes, and the numbers of this pass
    nNo : INT;
    nP : DINT; // product
    nPAsk : DINT;
    nS : DINT;
    i : INT;
    iNow : INT;
    rRate : REAL; // line rate of the product, bottles/min
    tDes : REAL; // design speed
    tCur : REAL;
    tPct : REAL;
    tOut : REAL; // outfeed fill, %
    tSet : REAL;
    tMax : REAL; // limit of the operator
    tTag : REAL; // as it was read, from the tag and from the page
    tPg : REAL;
    tOldPg : REAL;
    xReq : BOOL; // the command request of this pass, cleared only when it was seen
    nBtn : DINT;
    nM : DINT;
    xJam : BOOL; // the signs of a jam in this pass
    tF : ST_MField; // the inputs as they were at the beginning of this pass
    nLc : DINT;
    nLp : DINT;
    nPd : INT;
    xRo : BOOL;
    xCo : BOOL;
    xJog : BOOL;
    xEs : BOOL; // no emergency stop is pressed
    xRunS : BOOL; // a state in which the drive has its run command
    xLate : BOOL; // the acting state lasts too long
    nMax : INT; // bottles that can pass in a pass
    nIn : INT;
    nMiss : INT;
    nLim : DINT;
    nNeed : DINT;
END_VAR
nNo := LIMIT(1, No, CFG.nMach);
nKind := CFG.aMach[nNo].Kind;
tF := F; // each input once: a client can write between two statements
nLc := LineCmd;
nLp := LineProd;
nPd := PD;
xRo := RunOut;
xCo := Coupled;
xJog := Pg.Jog;
xEs := ClearOk;
Quiet(); // the state is what the chart says, not what stands in an output that a client can write
nS := LIMIT(1, Seq.nState, 17);
nState := nS;
nOld := nS;
xRunS := nState = 3 OR nState = 6 OR nState = 12 OR nState = 14 OR nState = 16;
nWhy := 0;
IF Mode < 1 OR Mode > 3 THEN
    Mode := 1;
END_IF
nP := Prod;
IF nP < 1 OR nP > CFG.nProd THEN
    nP := 1;
END_IF
nReason := LIMIT(0, nReason, 32);
tMax := MAX(F_Num(rMaxOk, 0.0), 0.0);
IF NOT xInit THEN
    PT.Command.MachSpeed := tMax; // the limit is kept over a power loss, the tag is not
END_IF
tTag := PT.Command.MachSpeed;
tPg := Pg.MaxSpeed;
tMax := MAX(F_Num(tTag, tMax), 0.0);
tOldPg := F_Num(rPgOld, 0.0);
IF xInit AND F_IsNum(tPg) THEN // typed on the page
    IF tPg <> tOldPg THEN
        tMax := MAX(tPg, 0.0);
    END_IF
END_IF
IF NOT F_Same(tTag, tMax) THEN // written only when it is another one: a value that comes in the middle of the pass stays for the next
    PT.Command.MachSpeed := tMax;
END_IF
IF NOT F_Same(tPg, tMax) THEN
    Pg.MaxSpeed := tMax;
END_IF
rMaxOk := tMax;
rPgOld := tMax;

// ---- product and speed limits; another product only in Stopped
IF nLp > 0 THEN
    PT.Command.Product[0].ProductID := nLp;
ELSIF NOT xInit THEN
    PT.Command.Product[0].ProductID := nP;
END_IF
nPAsk := PT.Command.Product[0].ProductID;
IF nPAsk <> nP THEN
    IF nState = 2 AND nPAsk >= 1 AND nPAsk <= CFG.nProd THEN
        nP := nPAsk;
        Pck.CloseCase();
        Evt.Put(MT, No, 10, nP);
    ELSE
        PT.Command.Product[0].ProductID := nP;
    END_IF
END_IF
Prod := nP;
Cmd.Fmt := nP;
rRate := CFG.aProd[nP].Rate;
tDes := MAX(rRate * CFG.aMach[nNo].Factor, 1.0);
tCur := LIMIT(0.0, F_Num(tF.SpdFb, 0.0), 200.0) / 100.0 * tDes;

// ---- what came past
xClr := (nState = 12 OR nState = 15) AND nAge = 0; // on the way into Unholding and Resetting: somebody has looked at it
xReel := Pg.ReelNew;
IF xReel THEN
    Pg.ReelNew := FALSE;
END_IF
nMax := TRUNC_INT(tDes / 600.0) + 2;
nIn := tF.nIn;
nMiss := tF.nMiss;
nAll := tF.nOut;
nOdd := LIMIT(0, nOdd, 100);
IF nOdd > 0 THEN
    nOdd := nOdd - 1;
END_IF
IF nIn < 0 OR nIn > nMax THEN // more than the machine can move, or less than none: this count is ignored, with a warning for 10 s
    nIn := 0;
    nOdd := 100;
END_IF
IF nMiss < 0 OR nMiss > nMax THEN
    nMiss := 0;
    nOdd := 100;
END_IF
IF nAll < 0 OR nAll > nMax THEN
    nAll := 0;
    nOdd := 100;
END_IF
CASE nKind OF
    1:
        Fil(nIn := nIn, nMiss := nMiss, nOut := nAll, Bad := tF.Bad, Clr := xClr);
        nBad := Fil.nBad;
        nStop := Fil.Stop_;
    2:
        Cp(nOut := nAll, Bad := tF.Bad, Clr := xClr);
        nBad := Cp.nBad;
        nStop := Cp.Stop_;
    3:
        Lab(nIn := nIn, nOut := nAll, Bad := tF.Bad, Clr := xClr, NewReel := xReel);
        nBad := Lab.nBad;
        nStop := Lab.Stop_;
ELSE
    Pck(nOut := nAll, Bad := tF.Bad, CaseSize := CFG.aProd[nP].CaseSize);
    nBad := Pck.nBad;
    nStop := Pck.Stop_;
END_CASE
nGood := nAll - nBad;
ProdProcessedTotal := ProdProcessedTotal + nAll;
ProdDefectiveTotal := ProdDefectiveTotal + nBad;
IF Mode = 1 THEN
    nCntTot := nCntTot + nAll;
    nCntBad := nCntBad + nBad;
END_IF

// ---- conveyors: starved, blocked, speed band
tPct := DINT_TO_REAL(LIMIT(0, tF.BufIn, 100000)) * 100.0 / DINT_TO_REAL(MAX(CFG.aMach[nNo].Cap, 1));
tOut := 0.0;
IF tF.CapOut > 0 THEN
    tOut := DINT_TO_REAL(LIMIT(0, tF.BufOut, 100000)) * 100.0 / DINT_TO_REAL(tF.CapOut);
END_IF
fbStarve(X := tF.BufIn <= 2, N := 30);
fbFed(X := tPct > 10.0, N := 10); // for 1 s, as with fbFree: one wrong level does not wake a machine that waits for bottles
Starved := fbStarve.Q OR (Starved AND NOT fbFed.Q);
fbBlock(X := tOut > 95.0, N := 20);
fbFree(X := tOut < 70.0, N := 10); // for 1 s: a signal that is gone for one pass does not wake a machine that waits for room
Blocked := fbBlock.Q OR (Blocked AND NOT fbFree.Q);
IF nKind = 1 THEN // the constraint of the line: full speed until its outfeed is nearly full
    IF tOut >= 80.0 THEN
        nTrim := 1;
    ELSIF tOut < 75.0 THEN
        nTrim := 2;
    END_IF
    tSet := SEL(nTrim = 1, 1.0, 0.9) * rRate;
ELSE
    nTrim := LIMIT(1, nTrim, 3);
    IF tPct > 50.0 THEN
        nTrim := 3;
    ELSIF tPct < 15.0 OR (nTrim = 1 AND tPct < 20.0) THEN
        nTrim := 1;
    ELSIF tPct < 45.0 OR nTrim = 1 THEN
        nTrim := 2;
    END_IF
    tSet := SEL(nTrim = 3, SEL(nTrim = 1, 1.0, 0.9) * rRate, tDes);
END_IF
IF Mode <> 1 OR NOT xCo THEN
    tSet := tDes;
END_IF
IF tMax > 0.0 THEN
    tSet := MIN(tSet, tMax);
END_IF
CASE Mode OF
    1: tSet := LIMIT(0.5 * tDes, tSet, tDes);
    2: tSet := LIMIT(0.05 * tDes, tSet, 0.3 * tDes);
ELSE
    tSet := 0.2 * tDes;
END_CASE

// ---- jam: the exit of the infeed conveyor passes no bottle although there are some and there is room; at least 3 s, at least 2.5 pockets
// It counts in every state in which the drive runs. In an acting state the infeed is shut, so there it takes the length of that state longer; what has
// counted by then goes along into Execute, but for the 2.5 pockets that the first bottle may need.
// Signals that are gone for less than 1 s stop the time, they do not set it back: else a loose wire would hide a jam for ever. A bottle that passes sets it back at once.
xJam := tF.BufIn > 0 AND tCur > 0.05 * tDes AND (tF.CapOut = 0 OR tF.BufOut < tF.CapOut);
fbNoJam(X := NOT xJam, N := 10);
nNeed := REAL_TO_DINT(1500.0 / MAX(tCur, 5.0));
nLim := MAX(30, nNeed);
nJam := LIMIT(0, nJam, 1000000);
IF nState <> 6 THEN
    nLim := nLim + CFG.aAct[nS];
ELSIF nAge = 0 THEN
    nJam := MIN(nJam, MAX(nLim - nNeed - 5, 0));
END_IF
IF NOT xRunS OR nIn > 0 OR fbNoJam.Q THEN
    nJam := 0;
ELSIF xJam THEN
    nJam := nJam + 1;
END_IF
Jammed := xRunS AND nJam >= nLim;
// count check: what came onto the conveyor minus what left it minus the change of its content, over the last 10 s
IF NOT xInit THEN
    nBufOld := tF.BufIn - tF.nConv + nIn;
END_IF
iNow := LIMIT(0, iImb, 9);
aImb[iNow] := aImb[iNow] + tF.nConv - nIn - (tF.BufIn - nBufOld);
nBufOld := tF.BufIn;
nSum := 0;
FOR i := 0 TO 9 DO
    nSum := nSum + aImb[i];
END_FOR
fbMis(X := ABS(nSum) > 3, N := 20); // for 2 s: a count that reads wrong once is gone from the sum by then, bottles that are missing are not
Mismatch := fbMis.Q;
nSec := nSec + 1;
IF nSec >= 10 OR nSec < 0 THEN
    nSec := 0;
    iNow := (iNow + 1) MOD 10;
    aImb[iNow] := 0;
END_IF
iImb := iNow;

// ---- which command goes to the chart in this pass
IF NOT xEs THEN // the emergency stop is first in rank and kept like the others: a button let go again starts no motor
    nStop := 16;
ELSIF Drv.Fault THEN // then a drive that stopped
    nStop := 15;
ELSIF nStop = 0 AND Jammed THEN
    nStop := 14;
END_IF
// an acting state has its time and 5 s; Resetting has none, it waits for the format
xLate := nS <> 15 AND CFG.aAct[nS] > 0 AND nAge >= CFG.aAct[nS] + CFG.ActLim;
// What stops the machine takes the run command away here, in this pass and in every state that has one. The chart comes after it: a protection that acts
// only through the chart is lost when the chart is held.
nTrip := LIMIT(0, nTrip, 18);
IF NOT xRunS THEN
    nTrip := 0;
ELSIF nTrip = 0 THEN
    nTrip := SEL(nStop = 0 AND xLate, nStop, 18);
END_IF
nOwn := 0;
nWant := 0;
CASE nState OF
    5:
        IF xCo AND Mode = 1 AND NOT xExtSus AND NOT Blocked AND (NOT Starved OR xRo) THEN
            nOwn := 7;
        END_IF
    6:
        IF nTrip > 0 THEN
            nOwn := 4;
            nWant := nTrip;
        ELSIF xCo AND Mode = 1 AND (Blocked OR (Starved AND NOT xRo)) THEN
            nOwn := 6;
            nWant := SEL(Blocked, 1, 2);
        END_IF
    11:
        IF nReason = 12 AND xReel THEN
            nOwn := 5;
        END_IF
    3, 10, 12, 13, 14, 16:
        IF xLate THEN // it does not come to its end: Stop
            nOwn := 3;
            nWant := SEL(nTrip = 0, nTrip, 18);
        END_IF
END_CASE
xReq := PT.Command.CmdChangeRequest;
nBtn := Pg.OpCmd;
IF nBtn <> 0 AND NOT xReq THEN // the buttons of the page go the way of every other command, behind one that waits there
    PT.Command.CntrlCmd := nBtn;
    PT.Command.CmdChangeRequest := TRUE;
    xReq := TRUE;
    Pg.OpCmd := 0;
END_IF
nExt := 0;
IF xReq THEN
    nExt := PT.Command.CntrlCmd;
    IF nExt < 1 OR nExt > 9 THEN
        Refuse(LIMIT(0, nExt, 99), 5);
        PT.Command.CmdChangeRequest := FALSE;
        xReq := FALSE;
        nExt := 0;
    END_IF
END_IF
IF nExt = 8 OR nLc = 8 THEN
    nCmd := 8;
ELSIF nExt = 3 OR nLc = 3 OR nOwn = 3 THEN
    nCmd := 3;
ELSIF nOwn = 4 THEN
    nCmd := 4;
ELSIF nExt = 4 OR nLc = 4 THEN
    nCmd := 4;
ELSIF nOwn > 0 THEN
    nCmd := nOwn;
ELSIF nLc >= 1 AND nLc <= 9 THEN
    nCmd := nLc;
ELSE
    nCmd := nExt;
END_IF
IF xReq AND nExt = nCmd THEN // taken; one that lost waits for the next pass
    PT.Command.CmdChangeRequest := FALSE;
END_IF
IF NOT xInit AND (nLast = 8 OR nLast = 9 OR nLast = 1) THEN
    nCmd := 8; // the power went off behind an emergency stop: it is not forgotten
END_IF
// beyond the table: what would only bring the machine back to where it stands
IF nCmd = 5 AND nState = 11 AND ((nReason = 15 AND NOT tF.OvlOk) OR (nKind = 3 AND Lab.nLeft = 0)) THEN
    nWhy := 2;
ELSIF nCmd = 1 AND Mode = 3 THEN
    nWhy := 3;
ELSIF nCmd = 9 AND NOT xEs THEN
    nWhy := 4;
END_IF
IF nWhy > 0 THEN
    Refuse(nCmd, nWhy);
    nCmd := 0;
END_IF

// ---- is the state complete?
xEmpty := xRo AND PrevDone AND tF.BufIn = 0 AND tF.Inside = 0;
fbDone(X := nState = 6 AND xEmpty, N := 20);
CASE nState OF
    6: xSC := fbDone.Q;
    7, 8, 10, 13: xSC := Drv.Stands AND (tCur < 0.02 * tDes OR Drv.Fault);
    3, 12, 14: xSC := tF.RunFb OR nTrip > 0; // stopped in it: on to Execute, and from there to Held
    15: xSC := tF.Fmt = nP;
    1, 16: xSC := TRUE;
ELSE
    xSC := FALSE;
END_CASE
nAge := LIMIT(0, nAge, 1000000000) + 1;
IF nS <> 6 AND nS >= 1 AND nS <= 17 THEN
    xSC := xSC AND nAge >= CFG.aAct[nS];
END_IF
xSC := (xSC AND NOT TstHold) OR TstSC;
IF TstDeaf THEN
    nCmd := 0;
END_IF

// ---- the chart: once with the command, once without, so that a new step is entered in this pass; state complete only if the command did nothing
IF nCmd > 0 THEN
    Seq(xReset := nCmd = 1, xStart := nCmd = 2, xStop := nCmd = 3, xHold := nCmd = 4, xUnhold := nCmd = 5, xSuspend := nCmd = 6, xUnsuspend := nCmd = 7, xAbort := nCmd = 8,
        xClear := nCmd = 9, xSC := FALSE);
END_IF
Quiet();
IF nCmd > 0 AND Seq.nState = nOld THEN
    Refuse(nCmd, 1);
END_IF
IF xSC AND Seq.nState = nOld THEN
    nCmd := 0;
    Seq(xSC := TRUE);
    Quiet();
END_IF
nState := Seq.nState;
IF nState <> nOld OR NOT xInit THEN
    nAge := 0;
    Evt.Put(MT, No, 1, nState);
END_IF
IF nState <> nOld THEN
    IF nCmd > 0 AND (nCmd <> nOwn OR nOwn = 5) THEN
        Pg.Refusal := ''; // a later command was taken; what the machine does by itself is none
        xRef := FALSE;
    END_IF
    IF nOld = 6 THEN // first out: what ended Execute stays until the next Execute
        CASE nState OF
            10: nReason := SEL(nOwn = 4, 20, nWant);
            13: nReason := SEL(nOwn = 6, 21, nWant);
            7: nReason := 22;
            8: nReason := 16;
        ELSE
            nReason := 0;
        END_CASE
    ELSIF nState = 6 THEN
        nReason := 0;
    ELSIF nState = 7 AND nOwn = 3 AND nOld <> 10 AND nOld <> 13 THEN // those keep what they were stopped for
        nReason := nWant;
    ELSIF nState = 8 THEN // also over the reason of a machine that stood already
        nReason := 16;
    END_IF
    IF nState <> 2 THEN
        xOwnStop := nState = 7 AND nOwn = 3;
    END_IF
    IF nState = 13 THEN
        xExtSus := nOwn <> 6;
    END_IF
END_IF
IF NOT xInit AND (nLast = 5 OR nLast = 6 OR (nLast >= 12 AND nLast <= 14)) THEN // it was producing, or only waited for the line
    nReason := 17;
END_IF
nLast := nState;

// ---- unit mode, only in Stopped or Aborted
xReq := PT.Command.UnitModeChangeRequest;
nBtn := Pg.OpMode;
IF nBtn <> 0 AND NOT xReq THEN
    PT.Command.UnitMode := nBtn;
    xReq := TRUE;
    Pg.OpMode := 0;
END_IF
IF xReq THEN
    nM := PT.Command.UnitMode;
    PT.Command.UnitModeChangeRequest := FALSE;
    IF nM >= 1 AND nM <= 3 AND (nState = 2 OR nState = 9) THEN
        IF nM <> Mode THEN
            Mode := nM;
            Evt.Put(MT, No, 3, nM);
        END_IF
        Pg.Refusal := '';
    ELSE
        Evt.Put(MT, No, 4, LIMIT(0, nM, 99) * 100 + nState);
        Pg.Refusal := CONCAT('Unit mode refused in ', F_StateText(nState));
        Pg.nRef := Pg.nRef + 1;
    END_IF
END_IF
IF xReq OR NOT xInit THEN // not in every pass: a client writes the mode first and its request later
    PT.Command.UnitMode := Mode;
END_IF

// ---- the drive and the plant
fbJog(X := xJog AND Mode = 3 AND nState = 2, N := 100); // a page that dies with the button down does not jog for ever
IF xJog AND (fbJog.Q OR Mode <> 3 OR nState <> 2 OR NOT xEs) THEN // the emergency stop ends it for good, a button still held does not start it again
    xJog := FALSE;
    Pg.Jog := FALSE;
END_IF
Drv(Run := ((nState = 3 OR nState = 6 OR nState = 12 OR nState = 14 OR nState = 16) AND nTrip = 0) OR xJog, SpdSet := tSet / tDes * 100.0, RunFb := tF.RunFb, OvlOk := tF.OvlOk,
    Rst := (nState = 12 OR nState = 15 OR nState = 1) AND nAge = 0);
Cmd.Run := Drv.Out;
Cmd.Spd := Drv.Spd;
Cmd.Gate := nState = 6;
Cmd.Drain := nState = 6 AND xRo;

// ---- alarms
IF nState <> nOld THEN
    CASE nState OF
        10:
            IF nReason >= 10 AND nReason <= 15 THEN
                SetAl(nReason - 10, TRUE);
            END_IF
        8: SetAl(6, TRUE);
        2:
            IF NOT xOwnStop THEN
                dwAl := dwAl AND 16#FFF00000;
            END_IF
        6, 15: dwAl := dwAl AND 16#FFF00000;
    END_CASE
END_IF
IF nTrip >= 10 THEN
    SetAl(nTrip - 10, TRUE);
END_IF
IF xLate THEN
    SetAl(8, TRUE); // also where the drive has no command and no Stop is possible
END_IF
IF nState <> 6 AND Drv.Fault THEN
    SetAl(5, TRUE); // also a drive that fails while the machine does not produce
END_IF
SetAl(20, nKind = 3 AND Lab.Low);
SetAl(21, Mismatch);
SetAl(22, nOdd > 0);
IF dwAl <> dwAlOld THEN
    FOR i := 0 TO 8 DO
        IF ((SHR(dwAl, i) AND 1) = 1) <> ((SHR(dwAlOld, i) AND 1) = 1) THEN
            Slot(ADR(PT.Admin.Alarm), 10 + i, (SHR(dwAl, i) AND 1) = 1);
        END_IF
    END_FOR
    FOR i := 20 TO 22 DO
        IF ((SHR(dwAl, i) AND 1) = 1) <> ((SHR(dwAlOld, i) AND 1) = 1) THEN
            Slot(ADR(PT.Admin.Warning), 81 + i, (SHR(dwAl, i) AND 1) = 1);
        END_IF
    END_FOR
    dwAlOld := dwAl;
END_IF

// ---- account, PackTags
Oee(On := Mode = 1, Exe := nState = 6, PD := nPd, Reason := nReason, nTot := SEL(Mode = 1, 0, nAll), nGood := SEL(Mode = 1, 0, nGood), Ideal := tDes, nHour := nHour);
rDesign := tDes; // for the page
rCur := tCur;
rPct := tPct;
rSet := tSet;
PT.Status.StateCurrent := nState;
PT.Status.UnitModeCurrent := Mode;
PT.Status.CurMachSpeed := tCur;
PT.Status.MachSpeed := tSet;
PT.Status.EquipmentInterlock.Starved := Starved;
PT.Status.EquipmentInterlock.Blocked := Blocked;
PT.Admin.ProdProcessedCount := nCntTot;
PT.Admin.ProdDefectiveCount := nCntBad;
nShow := nReason;
IF (nPd = 30 OR nPd = 31) AND nState <> 1 AND nState <> 6 AND nState <> 8 AND nState <> 9 AND nState <> 10 AND nState <> 11 AND nState <> 12 AND nState <> 16 AND NOT xOwnStop THEN
    nShow := nPd; // stands because of the line's plan
END_IF
PT.Admin.StopReason.ID := nShow;
PT.Admin.MachDesignSpeed := tDes;
xInit := TRUE;

METHOD PRIVATE Quiet // a call without any command: the step that has become active is entered
Seq(xReset := FALSE, xStart := FALSE, xStop := FALSE, xHold := FALSE, xUnhold := FALSE, xSuspend := FALSE, xUnsuspend := FALSE, xAbort := FALSE, xClear := FALSE, xSC := FALSE);
END_METHOD

METHOD PRIVATE Refuse
VAR_INPUT
    nC : DINT;
    nW : DINT; // 1 not in this state, 2 the cause is still there, 3 not in Manual, 4 an emergency stop is pressed, 5 no such command
END_VAR
nRejCmd := nC;
nRejState := nOld;
nRejWhy := nW;
Pg.nRef := Pg.nRef + 1;
xRef := TRUE;
Evt.Put(MT, No, 2, nC * 10000 + nOld * 100 + nW);
END_METHOD

METHOD PRIVATE SetAl
VAR_INPUT
    n : INT;
    X : BOOL;
END_VAR
IF X THEN
    dwAl := dwAl OR SHL(DWORD#1, n);
ELSE
    dwAl := dwAl AND NOT SHL(DWORD#1, n);
END_IF
END_METHOD

METHOD PRIVATE Slot // one message into the first free place of the eight, or out of them
VAR_INPUT
    pA : POINTER TO ARRAY[0..7] OF ST_PTAlarm;
    nId : DINT;
    xOn : BOOL;
END_VAR
VAR
    j : INT;
    k : INT;
    rNone : ST_PTAlarm;
END_VAR
k := 0;
FOR j := 0 TO 7 DO // without this one, moved together
    IF pA^[j].ID <> 0 AND pA^[j].ID <> nId THEN
        IF k <> j THEN
            pA^[k] := pA^[j];
        END_IF
        k := k + 1;
    END_IF
END_FOR
FOR j := k TO 7 DO
    pA^[j] := rNone;
END_FOR
IF xOn AND k <= 7 THEN
    pA^[k].ID := nId;
    pA^[k].Value := nState;
    pA^[k].Message := F_ReasonText(nId);
    pA^[k].DateTime := Stamp;
    Evt.Put(MT, No, SEL(nId > 100, 8, 9), nId);
END_IF
END_METHOD

// the shift is over: its line of the record; counters and OEE from 0, the totals go on
METHOD CloseShift : ST_RecLine
CloseShift := Oee.Rec();
nCntTot := 0;
nCntBad := 0;
Oee.Clear_();
END_METHOD

// texts and figures for the page; once in a cycle is enough
METHOD Show
VAR
    rNow : REAL;
    tCur : REAL; // the page is served in cycles without a pass too: a NaN from outside would stop the PLC here
    tPct : REAL;
    nS : DINT;
END_VAR
Oee.Compute();
tCur := F_Num(rCur, 0.0);
rCur := tCur;
rSet := F_Num(rSet, 0.0);
tPct := F_Num(rPct, 0.0);
rPct := tPct;
nS := nState;
CASE nS OF
    6: Pg.Group := 1;
    4, 16, 17: Pg.Group := 2;
    5, 13, 14: Pg.Group := 3;
    10, 11, 12: Pg.Group := 4;
    2, 3, 7, 15: Pg.Group := 5;
ELSE
    Pg.Group := 6;
END_CASE
Pg.Acting := nState = 1 OR nState = 3 OR nState = 7 OR nState = 8 OR nState = 10 OR (nState >= 12 AND nState <= 16);
Pg.Allow := 0;
IF nS >= 1 AND nS <= 17 THEN
    Pg.Allow := CFG.aAllow[nS];
    IF Mode = 3 THEN
        Pg.Allow.1 := FALSE;
    END_IF
END_IF
Pg.State := nState;
Pg.StateText := F_StateText(nState);
Pg.Mode := Mode;
Pg.Speed := tCur;
Pg.SetSpeed := rSet;
Pg.Design := rDesign;
Pg.Starved := Starved;
Pg.Blocked := Blocked;
Pg.nTot := nCntTot;
Pg.nBad := nCntBad;
Pg.LifeTot := ProdProcessedTotal;
Pg.LifeBad := ProdDefectiveTotal;
Pg.nBuf := F.BufIn;
Pg.nInside := F.Inside;
CASE nKind OF
    1:
        Pg.K1 := Fil.nFill;
        Pg.K2 := Fil.nMissed;
    2:
        Pg.K1 := Cp.Row.nRow;
    3:
        Pg.K1 := Lab.nLeft;
        Pg.K2 := Lab.Row.nRow;
ELSE
    Pg.K1 := Pck.nCases;
    Pg.K2 := Pck.nOpen;
END_CASE
Pg.Secs := nAge / 10;
Pg.Reason := F_ReasonText(nShow);
IF xRef THEN
    xRef := FALSE;
    CASE nRejCmd OF
        1: Pg.Refusal := 'Reset';
        2: Pg.Refusal := 'Start';
        3: Pg.Refusal := 'Stop';
        4: Pg.Refusal := 'Hold';
        5: Pg.Refusal := 'Unhold';
        6: Pg.Refusal := 'Suspend';
        7: Pg.Refusal := 'Unsuspend';
        8: Pg.Refusal := 'Abort';
        9: Pg.Refusal := 'Clear';
    ELSE
        Pg.Refusal := 'Command';
    END_CASE
    CASE nRejWhy OF
        1: Pg.Refusal := CONCAT(CONCAT(Pg.Refusal, ' refused in '), F_StateText(nRejState));
        2: Pg.Refusal := CONCAT(Pg.Refusal, ' refused: the cause is still there');
        3: Pg.Refusal := CONCAT(Pg.Refusal, ' refused in Manual');
        4: Pg.Refusal := CONCAT(Pg.Refusal, ' refused: emergency stop pressed');
    ELSE
        Pg.Refusal := 'No such command';
    END_CASE
END_IF
Pg.A1 := AlText(PT.Admin.Alarm[0]);
Pg.A2 := AlText(PT.Admin.Alarm[1]);
Pg.A3 := AlText(PT.Admin.Alarm[2]);
Pg.W1 := AlText(PT.Admin.Warning[0]);
Pg.W2 := AlText(PT.Admin.Warning[1]);
Pg.BufPct := MIN(tPct, 100.0);
Pg.A := Oee.A * 100.0;
Pg.P := Oee.P * 100.0;
Pg.Q := Oee.Q * 100.0;
Pg.Oee := Oee.Oee * 100.0;
Pg.HA := Oee.HA * 100.0;
Pg.HP := Oee.HP * 100.0;
Pg.HQ := Oee.HQ * 100.0;
Pg.HOee := Oee.HOee * 100.0;
Pg.Stops := Oee.Sh.nStops;
Pg.Mtbs := DINT_TO_REAL(Oee.Sh.tRun) / 600.0 / DINT_TO_REAL(MAX(Oee.Sh.nStops, 1));
rNow := 0.0;
IF F.nIn > 0 OR Cmd.Gate THEN
    rNow := tCur;
END_IF
Pg.Flow := SEL(rNow > 5.0, 0, SEL(rNow > 140.0, 1, SEL(rNow > 260.0, 2, 3)));
END_METHOD

METHOD PRIVATE AlText : STRING(64)
VAR_INPUT
    Al : ST_PTAlarm;
END_VAR
AlText := '';
IF Al.ID <> 0 THEN
    AlText := CONCAT(CONCAT(Al.DateTime, '  '), Al.Message);
END_IF
END_METHOD
END_FUNCTION_BLOCK
