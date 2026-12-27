// The line: machines, sequence (SEQ_Line), source, product and changeover, calendar and shift records, OEE of the line. It sees field signals and gives
// commands; the plant model or the I/O is outside. Commands of the line go to the machines as PackML commands, once a second while they are needed.
// PERSISTENT: product, order, changeover, records.
FUNCTION_BLOCK FB_LINE
VAR_INPUT
    aF : ARRAY[1..CFG.nMach] OF ST_MField;
    MT : DINT;
    EStopOk : BOOL := TRUE; // the emergency stop button, FALSE = pressed. NOT a safety function: that is wired
    Alone : BOOL; // test rig: machines without the line, each takes the product from its own PackTags and has an order
    Rig : BOOL; // test rig: Alone and the three rows below count. MAIN sets it FALSE in every call: what a client writes there does nothing
    aLoose : ARRAY[1..CFG.nMach] OF BOOL; // the machine does not look at its conveyors
    aHold : ARRAY[1..CFG.nMach] OF BOOL; // its acting states do not end
    aSC : ARRAY[1..CFG.nMach] OF BOOL; // state complete, once
    aDeaf : ARRAY[1..CFG.nMach] OF BOOL; // the chart takes no command
    OpCmd : DINT; // 1 Start, 2 Run-out, 3 Stop, 4 Emergency stop, 5 Clear, 6 Changeover to OpProd, 7 no order; the line clears it
    OpProd : DINT := 1;
END_VAR
VAR_INPUT PERSISTENT
    OpAuto : BOOL := TRUE; // the line starts by itself when the changeover is done
END_VAR
VAR_OUTPUT
    aCmd : ARRAY[1..CFG.nMach] OF ST_MCmd;
    SrcRun : BOOL;
    SrcSpd : REAL; // bottles/min
    nStep : INT; // of SEQ_Line
    nState : DINT; // summary: a PackML number, or 0 = changing
    nWait : INT; // machine that the start waits for
    PD : INT; // planned downtime: 30, 31, 32
    Empty : BOOL; // no bottle on the line
    nRef : DINT; // refused commands
    nWhy : INT; // why the last one was
    nCall : DINT;
END_VAR
VAR_OUTPUT PERSISTENT
    Prod : DINT := 1;
    Order : BOOL; // from the start of a run to the end of its run-out
    ChgOn : BOOL; // changeover, from the command until the line runs again
    ChgPass : DINT; // how long this one, or the last one, took
    aRec : ARRAY[1..6] OF ST_ShiftRec; // the newest first
END_VAR
VAR
    Evt : FB_EVTS;
    Sh : FB_SHIFT;
    Seq : SEQ_Line;
    OeeL : FB_OEE; // the line, counted at one machine
//@m     # : FB_MACHINE;
    aLc : ARRAY[1..CFG.nMach] OF DINT;
    aEmp : ARRAY[1..CFG.nMach] OF BOOL; // run-out: this machine had nothing left and went on to Completing
    aDone : ARRAY[1..CFG.nMach] OF BOOL; // and is through with that, whatever somebody does with it by hand afterwards
    aThru : ARRAY[1..CFG.nMach] OF INT; // passes that it has stood empty behind a machine that is through
    xThru : BOOL;
    xPrev : BOOL; // the machine before it is through
    aHalt : ARRAY[1..CFG.nMach] OF BOOL; // Stop of the line in a changeover: this machine still has to stop, in Maintenance too
    nTry : INT;
    xTry : BOOL; // once a second
    nUp : INT; // passes that machine nWait has been up
    xReady : BOOL;
    xDone : BOOL;
    xDown : BOOL;
    xStopped : BOOL;
    xSet : BOOL;
    xIdle : BOOL;
    xAnyAb : BOOL;
    xAnyHeld : BOOL;
    xStart : BOOL;
    xEmpty : BOOL;
    xStop : BOOL;
    xEStop : BOOL;
    xFormat : BOOL;
    xAuto : BOOL;
    xAll : BOOL;
    nOldStep : INT := -1;
    xSrc : BOOL;
    xSrcOld : BOOL;
    xInit : BOOL;
END_VAR
VAR_TEMP // no client reaches these
    k : INT;
    p : POINTER TO FB_MACHINE;
    nW : INT;
    nP : DINT; // product
    nOp : DINT; // the button of this pass, cleared only when it was seen
    nNew : DINT;
    nC : DINT;
    w : INT;
    rFill : REAL;
    taF : ARRAY[1..CFG.nMach] OF ST_MField; // the inputs as they were at the beginning of this pass
    xOk : BOOL; // emergency stop button
    xAlone : BOOL;
    xRig : BOOL;
END_VAR
nCall := nCall + 1;
taF := aF;
xOk := EStopOk;
xRig := Rig;
xAlone := xRig AND Alone;
nP := Prod;
IF nP < 1 OR nP > CFG.nProd THEN
    nP := 1;
    Prod := 1;
END_IF
nOp := OpCmd;
IF nOp <> 0 THEN
    OpCmd := 0;
END_IF
nNew := OpProd;

// ---- the calendar; a shift that is over goes into the record before anything counts for the new one
Sh(Tick := TRUE);
IF Sh.Closed THEN
    FOR k := 6 TO 2 BY -1 DO
        aRec[k] := aRec[k - 1];
    END_FOR
    aRec[1].Shift := Sh.nOld;
    aRec[1].Day := Sh.OldDay;
    aRec[1].Closed := Sh.Stamp;
    FOR k := 1 TO CFG.nMach DO
        aRec[1].aM[k] := Mach(k)^.CloseShift();
    END_FOR
    aRec[1].aM[CFG.nMach + 1] := OeeL.Rec();
    OeeL.Clear_();
    Evt.Put(MT, 0, 7, Sh.nOld);
END_IF

// ---- how are the machines?
xPrev := TRUE;
xReady := TRUE;
xDone := TRUE;
xDown := TRUE;
xStopped := TRUE;
xIdle := TRUE;
xSet := TRUE;
xAnyAb := FALSE;
xAnyHeld := FALSE;
Empty := TRUE;
FOR k := 1 TO CFG.nMach DO
    p := Mach(k);
    nC := p^.nState;
    // stopped or aborted by hand, perhaps Reset since, with nothing left in it: nothing will come any more either, so it is through
    xThru := nStep = 4 AND (nC = 2 OR nC = 4 OR nC = 9 OR nC = 15) AND xPrev AND taF[k].BufIn = 0 AND taF[k].Inside = 0;
    aThru[k] := SEL(xThru, 0, LIMIT(0, aThru[k], 19) + 1);
    aEmp[k] := nStep = 4 AND (nC = 16 OR aThru[k] >= 20 OR nC = 17 OR (aEmp[k] AND nC <> 3)); // not any more when it is started again
    aDone[k] := aEmp[k] AND nC <> 16;
    xPrev := aDone[k];
    xReady := xReady AND (nC = 4 OR nC = 6 OR nC = 5);
    xDone := xDone AND aDone[k];
    xDown := xDown AND (nC = 2 OR nC = 9);
    xStopped := xStopped AND nC = 2;
    xIdle := xIdle AND nC = 4;
    xSet := xSet AND nC = 2 AND taF[k].Fmt = nP;
    xAnyAb := xAnyAb OR nC = 8 OR nC = 9;
    xAnyHeld := xAnyHeld OR nC = 10 OR nC = 11;
    Empty := Empty AND taF[k].BufIn = 0 AND taF[k].Inside = 0;
END_FOR

// ---- the operator's commands: taken or refused with a reason
xStart := FALSE;
xEmpty := FALSE;
xStop := FALSE;
xEStop := NOT xOk;
xFormat := FALSE;
xAll := FALSE;
w := 0;
CASE nOp OF
    0:
        ;
    1:
        IF NOT xOk THEN
            w := 1;
        ELSIF nStep <> 0 THEN
            w := 2;
        ELSIF ChgOn THEN
            w := 3;
        ELSE
            FOR k := 1 TO CFG.nMach DO
                nC := Mach(k)^.nState;
                IF Mach(k)^.Mode <> 1 THEN
                    w := 4;
                ELSIF nC <> 2 AND nC <> 4 AND nC <> 5 AND nC <> 6 AND nC <> 17 AND w = 0 THEN
                    w := 5;
                END_IF
            END_FOR
        END_IF
        xStart := w = 0;
    2:
        w := SEL(nStep = 3, 6, 0);
        xEmpty := w = 0;
    3:
        xStop := TRUE;
    4:
        xEStop := TRUE;
    5:
        IF NOT xOk THEN
            w := 1;
        ELSIF NOT xAnyAb THEN
            w := 7;
        ELSE
            xAll := TRUE;
        END_IF
    6:
        IF nNew < 1 OR nNew > CFG.nProd THEN
            w := 8;
        ELSIF nStep <> 0 OR NOT xStopped THEN
            w := 9;
        ELSIF NOT Empty THEN
            w := 10;
        ELSIF nNew = nP THEN
            w := 11;
        END_IF
        xFormat := w = 0;
    7:
        w := SEL(nStep = 0, 2, 0);
        IF w = 0 THEN
            Order := FALSE;
        END_IF
ELSE
    w := 12;
END_CASE
IF nOp <> 0 THEN
    nWhy := w; // 0: taken
END_IF
IF w > 0 THEN
    nRef := nRef + 1;
    Evt.Put(MT, 0, 6, LIMIT(0, nOp, 99) * 100 + w);
END_IF
IF xStart THEN
    Order := TRUE;
END_IF
IF xFormat THEN
    nP := nNew;
    Prod := nP;
    ChgOn := TRUE;
    ChgPass := 0;
    xAuto := OpAuto;
ELSIF NOT xInit AND ChgOn THEN // the power went off in it: go on with the change, but do not start by yourself
    xFormat := TRUE;
    xAuto := FALSE;
END_IF
IF xStop OR xEStop THEN
    xAuto := FALSE;
END_IF
IF ChgOn THEN
    ChgPass := ChgPass + 1;
END_IF

// ---- the sequence
Seq(xStart := xStart, xEmpty := xEmpty, xStop := xStop, xEStop := xEStop, xFormat := xFormat, xReady := nStep = 1 AND xReady, xUp := nStep = 2 AND nWait = 0,
    xDone := nStep = 4 AND xDone, xDown := nStep = 5 AND xDown, xSet := nStep = 6 AND xSet, xAuto := xAuto AND xOk AND AllProd());
Seq(xStart := FALSE, xEmpty := FALSE, xStop := FALSE, xEStop := FALSE, xFormat := FALSE, xReady := FALSE, xUp := FALSE, xDone := FALSE, xDown := FALSE, xSet := FALSE);
nStep := Seq.nStep;
IF nStep <> nOldStep THEN
    Evt.Put(MT, 0, 5, nStep);
    IF nOldStep = 4 AND nStep = 5 AND xDone THEN
        Order := FALSE; // the order is done
    END_IF
    IF nOldStep = 6 AND nStep = 0 THEN
        ChgOn := FALSE;
        Order := FALSE; // set up, waiting for the next order
    ELSIF nOldStep = 6 THEN
        Order := TRUE;
    ELSIF nStep = 3 OR nStep = 0 OR nStep = 5 THEN
        ChgOn := FALSE;
    END_IF
    nWait := SEL(nStep = 2, 0, CFG.nMach);
    nUp := 0;
    nTry := 9;
    nOldStep := nStep;
END_IF
nTry := nTry + 1;
xTry := nTry >= 10 OR nTry < 0;
IF xTry THEN
    nTry := 0;
END_IF

// ---- the commands to the machines
FOR k := 1 TO CFG.nMach DO
    nC := Mach(k)^.nState;
    aLc[k] := 0;
    aHalt[k] := nStep = 6 AND (aHalt[k] OR xStop) AND nC >= 3 AND nC <> 7 AND nC <> 8 AND nC <> 9;
    IF xEStop AND nC <> 8 AND nC <> 9 THEN
        aLc[k] := 8;
    ELSIF xAll AND nC = 9 THEN
        aLc[k] := 9;
    ELSIF aHalt[k] THEN
        aLc[k] := 3;
    ELSIF xTry THEN
        CASE nStep OF
            1:
                IF nC = 2 OR nC = 17 THEN
                    aLc[k] := 1;
                END_IF
            2:
                IF k = nWait AND nC = 4 THEN
                    aLc[k] := 2;
                END_IF
            5, 6: // in a changeover a machine that was Reset by hand is stopped again: the change waits for Stopped. Not one in Maintenance
                IF (nStep = 5 OR Mach(k)^.Mode = 1) AND nC >= 3 AND nC <> 7 AND nC <> 8 AND nC <> 9 THEN
                    aLc[k] := 3;
                END_IF
        END_CASE
    END_IF
END_FOR
nW := nWait;
IF nStep = 2 AND nW >= 1 AND nW <= CFG.nMach THEN // from the last machine to the first, each 2 s behind the one after it
    nC := Mach(nW)^.nState;
    IF nC = 6 OR ((nC = 5 OR nC = 13 OR nC = 14) AND Mach(nW)^.Starved) THEN // up, or up and waiting for bottles
        nUp := nUp + 1;
    ELSE
        nUp := 0;
    END_IF
    IF nUp >= 20 THEN
        nWait := nW - 1;
        nUp := 0;
        nTry := 9;
    END_IF
END_IF

// ---- the source: on below 80 % of the first conveyor, off above 95 %
rFill := DINT_TO_REAL(LIMIT(0, taF[1].BufIn, 100000)) * 100.0 / DINT_TO_REAL(MAX(CFG.aMach[1].Cap, 1));
IF rFill < 80.0 THEN
    xSrc := TRUE;
ELSIF rFill > 95.0 THEN
    xSrc := FALSE;
END_IF
SrcRun := nStep = 3 AND xSrc;
SrcSpd := CFG.SrcFactor * CFG.aProd[nP].Rate;
IF SrcRun <> xSrcOld THEN
    xSrcOld := SrcRun;
    Evt.Put(MT, 0, 11, BOOL_TO_DINT(SrcRun));
END_IF

// ---- planned downtime
PD := 0;
IF ChgOn THEN
    PD := 30;
ELSIF NOT Order AND NOT xAlone THEN
    PD := 31;
ELSIF Sh.Pause THEN
    PD := 32;
END_IF

// ---- the machines
//@m #(No := $, F := taF[$], Coupled := NOT (xRig AND aLoose[$]), TstHold := xRig AND aHold[$], TstSC := xRig AND aSC[$], TstDeaf := xRig AND aDeaf[$], LineCmd := aLc[$], LineProd := SEL(xAlone, nP, 0), RunOut := nStep = 4, PrevDone := @, PD := PD, ClearOk := xOk, nHour := Sh.nHour, MT := MT, Stamp := Sh.Stamp, Evt := Evt);
//@m aSC[$] := FALSE;
//@m aCmd[$] := #.Cmd;

// ---- the line as a whole
xIdle := TRUE;
xDone := TRUE;
xStopped := TRUE;
xAnyAb := FALSE;
xAnyHeld := FALSE;
FOR k := 1 TO CFG.nMach DO
    nC := Mach(k)^.nState;
    xIdle := xIdle AND nC = 4;
    xDone := xDone AND nC = 17;
    xStopped := xStopped AND nC = 2;
    xAnyAb := xAnyAb OR nC = 9;
    xAnyHeld := xAnyHeld OR nC = 10 OR nC = 11;
END_FOR
nC := Mach(CFG.kFill)^.nState;
nState := 0;
IF xAnyAb THEN
    nState := 9;
ELSIF xAnyHeld THEN
    nState := 11;
ELSIF nC = 5 OR nC = 6 THEN
    nState := nC;
ELSIF xStopped THEN
    nState := 2;
ELSIF xIdle THEN
    nState := 4;
ELSIF xDone THEN
    nState := 17;
END_IF
p := Mach(CFG.kCount);
OeeL(On := p^.Mode = 1, Exe := p^.nState = 6, PD := PD, Reason := p^.nReason, nTot := SEL(p^.Mode = 1, 0, p^.nAll), nGood := SEL(p^.Mode = 1, 0, p^.nGood), Ideal := CFG.aProd[nP].Rate, nHour := Sh.nHour);
xInit := TRUE;

METHOD Mach : POINTER TO FB_MACHINE // the machine with this number; no pointer lies in the memory, where a client could write it
VAR_INPUT
    k : INT;
END_VAR
Mach := ADR($LAST$);
CASE k OF
//@m     $: Mach := ADR(#);
END_CASE
END_METHOD

METHOD PRIVATE AllProd : BOOL // every machine in Production
VAR
    i : INT;
END_VAR
AllProd := TRUE;
FOR i := 1 TO CFG.nMach DO
    AllProd := AllProd AND Mach(i)^.Mode = 1;
END_FOR
END_METHOD

// everything after which the page looks; once in a cycle
METHOD Show
VAR
    i : INT;
END_VAR
FOR i := 1 TO CFG.nMach DO
    Mach(i)^.Show();
END_FOR
OeeL.Compute();
END_METHOD
END_FUNCTION_BLOCK
