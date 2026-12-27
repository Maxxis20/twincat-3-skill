// The plant model: no I/O behind this example. Bottles are counts: each one only moves from one count to another, so
//   Src = buffers + inside the machines + rejects + packed + sunk + lost      holds in every pass; Balance is the difference, BalBad counts passes with one.
// A machine whose drive turns moves speed x design / 600 pockets in a pass, with the fraction carried over. PERSISTENT: everything a power loss does not move.
FUNCTION_BLOCK FB_PLANT
VAR_INPUT
    aCmd : ARRAY[1..CFG.nMach] OF ST_MCmd;
    SrcRun : BOOL; // the source feeds the first conveyor
    SrcSpd : REAL; // bottles/min
END_VAR
VAR_INPUT
    aBlind : ARRAY[1..CFG.nMach] OF INT; // test: for so many passes the signals of this machine and its conveyors read 0
    aLevel : ARRAY[1..CFG.nMach] OF DINT; // test: for one pass the level of its infeed conveyor reads this; 0 = off
    aCount : ARRAY[1..CFG.nMach] OF INT; // test: for one pass its count of bottles in reads this; 0 = off
END_VAR
VAR_INPUT PERSISTENT // switches for faults
    Random : BOOL; // drive faults by chance
    Rejects : BOOL := TRUE; // defects by chance
    SrcCut : BOOL; // no bottles from the source
    Solo : INT; // bench: the machine with this number has an endless infeed and outfeed; 0 = the whole line
    aJam : ARRAY[1..CFG.nMach] OF BOOL; // the exit of this machine's infeed conveyor is blocked
    aFail : ARRAY[1..CFG.nMach] OF BOOL; // drive fault by hand
    aLose : ARRAY[1..CFG.nMach] OF INT; // so many bottles fall off the infeed conveyor
    aNext : ARRAY[1..CFG.nMach] OF INT; // the next so many bottles are bad
    aEvery : ARRAY[1..CFG.nMach] OF INT; // each so-manieth bottle is bad and no other; 0 = by chance
    FmtPass : DINT := CFG.FmtPass; // passes that a change of format takes
END_VAR
VAR_OUTPUT PERSISTENT
    aBuf : ARRAY[1..CFG.nMach] OF DINT; // bottles on the infeed conveyor of each machine
    aIn : ARRAY[1..CFG.nMach] OF DINT; // inside
    aRej : ARRAY[1..CFG.nMach] OF DINT;
    aFmt : ARRAY[1..CFG.nMach] OF DINT;
    Src : DINT;
    Packed : DINT;
    Sunk : DINT;
    Lost : DINT;
    BalBad : DINT;
    aFaults : ARRAY[1..CFG.nMach] OF DINT; // random faults so far
END_VAR
VAR_OUTPUT
    aF : ARRAY[1..CFG.nMach] OF ST_MField;
    Balance : DINT;
    aFault : ARRAY[1..CFG.nMach] OF BOOL;
END_VAR
VAR PERSISTENT
    aCarry : ARRAY[1..CFG.nMach] OF REAL;
    rSrc : REAL;
    aSeen : ARRAY[1..CFG.nMach] OF DINT; // bottles inspected
    aTf : ARRAY[1..CFG.nMach] OF DINT; // passes of running to the next fault
    aTr : ARRAY[1..CFG.nMach] OF DINT; // passes until it is repaired; 0 = no fault
    aFm : ARRAY[1..CFG.nMach] OF DINT;
    aRnd : ARRAY[1..CFG.nMach] OF FB_RND;
    xSeed : BOOL;
END_VAR
VAR
    aSpd : ARRAY[1..CFG.nMach] OF REAL;
END_VAR
VAR_TEMP // no client reaches these
    k : INT;
    j : INT;
    n : INT;
    nF : DINT; // product
    rT : REAL;
    rNow : REAL; // speed, or the fraction carried over
    xTake : BOOL;
    nSum : DINT;
END_VAR
IF NOT xSeed THEN
    xSeed := TRUE;
    FOR k := 1 TO CFG.nMach DO
        aRnd[k].Seed := CFG.aMach[k].Seed;
        aFmt[k] := 1;
        aTf[k] := aRnd[k].Wait(CFG.aMach[k].Mtbf);
    END_FOR
END_IF

FOR k := 1 TO CFG.nMach DO
    aF[k].nConv := 0;
    aF[k].nIn := 0;
    aF[k].nMiss := 0;
    aF[k].nOut := 0;
    aF[k].Bad := 0;
    nF := aFmt[k];
    IF nF < 1 OR nF > CFG.nProd THEN
        nF := 1;
        aFmt[k] := 1;
    END_IF
    // change of format
    IF aCmd[k].Fmt <> nF AND aCmd[k].Fmt >= 1 AND aCmd[k].Fmt <= CFG.nProd THEN
        aFm[k] := aFm[k] + 1;
        IF aFm[k] >= FmtPass THEN
            aFmt[k] := aCmd[k].Fmt;
            aFm[k] := 0;
        END_IF
    ELSE
        aFm[k] := 0;
    END_IF
    // drive
    rNow := F_Num(aSpd[k], 0.0);
    IF aTr[k] > 0 THEN
        aTr[k] := aTr[k] - 1;
    ELSIF Random AND rNow > 5.0 THEN
        aTf[k] := aTf[k] - 1;
        IF aTf[k] <= 0 THEN
            aFaults[k] := aFaults[k] + 1;
            aTr[k] := aRnd[k].Wait(CFG.aMach[k].Mttr);
            aTf[k] := aRnd[k].Wait(CFG.aMach[k].Mtbf);
        END_IF
    END_IF
    aFault[k] := aTr[k] > 0 OR aFail[k];
    aF[k].OvlOk := NOT aFault[k];
    aF[k].RunFb := aCmd[k].Run AND NOT aFault[k];
    rT := 0.0;
    IF aF[k].RunFb THEN
        rT := LIMIT(0.0, F_Num(aCmd[k].Spd, 0.0), 100.0);
    END_IF
    rNow := LIMIT(rNow - 10.0, rT, rNow + 5.0); // up 50 %/s, down 100 %/s
    aSpd[k] := rNow;
    aF[k].SpdFb := rNow;
END_FOR

// the source
rNow := LIMIT(0.0, F_Num(rSrc, 0.0), 1.0);
IF SrcRun AND NOT SrcCut AND Solo = 0 THEN
    rNow := rNow + LIMIT(0.0, F_Num(SrcSpd, 0.0), 5000.0) / 600.0;
    n := TRUNC_INT(rNow);
    rNow := rNow - INT_TO_REAL(n);
    n := DINT_TO_INT(MAX(MIN(INT_TO_DINT(n), CFG.aMach[1].Cap - aBuf[1]), 0));
    Src := Src + n;
    Onto(1, n);
END_IF
rSrc := rNow;

// the machines, the last one first: it makes room for the one before
FOR k := CFG.nMach TO 1 BY -1 DO
    rNow := LIMIT(0.0, F_Num(aCarry[k], 0.0), 1.0) + LIMIT(0.0, F_Num(aSpd[k], 0.0), 100.0) / 100.0 * CFG.aProd[LIMIT(1, aFmt[k], CFG.nProd)].Rate * CFG.aMach[k].Factor / 600.0;
    n := MIN(TRUNC_INT(rNow), 32);
    aCarry[k] := rNow - INT_TO_REAL(n);
    FOR j := 1 TO n DO
        IF k < CFG.nMach THEN
            IF aBuf[k + 1] >= CFG.aMach[k + 1].Cap THEN
                EXIT; // no room behind it: the pocket waits
            END_IF
        END_IF
        xTake := aCmd[k].Gate AND aBuf[k] > 0 AND NOT aJam[k];
        IF xTake THEN
            aBuf[k] := aBuf[k] - 1;
            aIn[k] := aIn[k] + 1;
            aF[k].nIn := aF[k].nIn + 1;
        ELSIF aCmd[k].Gate THEN
            aF[k].nMiss := aF[k].nMiss + 1;
        END_IF
        IF aIn[k] > CFG.aMach[k].Wip OR (aCmd[k].Drain AND aIn[k] > 0 AND NOT xTake) THEN
            aIn[k] := aIn[k] - 1;
            Inspect(k);
        END_IF
    END_FOR
END_FOR

// the bench for one machine, bottles that fall off, field signals
FOR k := 1 TO CFG.nMach DO
    IF aLose[k] > 0 AND aBuf[k] > 0 THEN
        aLose[k] := aLose[k] - 1;
        aBuf[k] := aBuf[k] - 1;
        Lost := Lost + 1;
    END_IF
    IF k = Solo AND NOT SrcCut AND aBuf[k] < CFG.aMach[k].Cap / 2 THEN
        n := DINT_TO_INT(MIN(CFG.aMach[k].Cap / 2 - aBuf[k], 30));
        Src := Src + n;
        Onto(k, n);
    END_IF
    IF Solo > 0 AND k = Solo + 1 THEN
        Sunk := Sunk + aBuf[k];
        aBuf[k] := 0;
    END_IF
END_FOR
nSum := 0;
FOR k := 1 TO CFG.nMach DO
    aF[k].BufIn := aBuf[k];
    aF[k].Inside := aIn[k];
    aF[k].Fmt := aFmt[k];
    IF k < CFG.nMach THEN
        aF[k].BufOut := aBuf[k + 1];
        aF[k].CapOut := CFG.aMach[k + 1].Cap;
    ELSE
        aF[k].BufOut := 0;
        aF[k].CapOut := 0;
    END_IF
    IF aBlind[k] > 0 THEN
        aBlind[k] := aBlind[k] - 1;
        aF[k].BufIn := 0;
        aF[k].BufOut := 0;
        aF[k].Fmt := 0;
        aF[k].SpdFb := 0.0;
        aF[k].RunFb := FALSE;
    END_IF
    IF aLevel[k] <> 0 THEN
        aF[k].BufIn := aLevel[k];
        aLevel[k] := 0;
    END_IF
    IF aCount[k] <> 0 THEN
        aF[k].nIn := aCount[k];
        aCount[k] := 0;
    END_IF
    nSum := nSum + aBuf[k] + aIn[k] + aRej[k];
END_FOR
Balance := Src - nSum - Packed - Sunk - Lost;
IF Balance <> 0 THEN
    BalBad := BalBad + 1;
END_IF

METHOD PRIVATE Onto // bottles onto the infeed conveyor of machine m
VAR_INPUT
    m : INT;
    nB : INT;
END_VAR
aBuf[m] := aBuf[m] + nB;
aF[m].nConv := aF[m].nConv + nB;
END_METHOD

METHOD PRIVATE Inspect // one bottle at the outlet of machine m: on, or into the reject bin
VAR_INPUT
    m : INT;
END_VAR
VAR
    xBad : BOOL;
    nEach : INT;
END_VAR
aSeen[m] := aSeen[m] + 1;
nEach := aEvery[m];
IF aNext[m] > 0 THEN
    aNext[m] := aNext[m] - 1;
    xBad := TRUE;
ELSIF nEach > 0 THEN
    xBad := aSeen[m] MOD nEach = 0;
ELSIF Rejects THEN
    xBad := aRnd[m].Draw() < CFG.aMach[m].pRej;
END_IF
IF xBad THEN
    aRej[m] := aRej[m] + 1;
    aF[m].Bad := aF[m].Bad OR SHL(DWORD#1, aF[m].nOut);
ELSIF m = CFG.nMach THEN
    Packed := Packed + 1;
ELSE
    Onto(m + 1, 1);
END_IF
aF[m].nOut := aF[m].nOut + 1;
END_METHOD
END_FUNCTION_BLOCK

// The crew of the plant model, so that the line can run for hours without a hand: resets a machine 1 s after its fault is gone, and after a minute
// changes an empty reel or puts right what else holds a machine. It uses the same commands as the operator.
FUNCTION_BLOCK FB_CREW
VAR_INPUT
    On : BOOL;
END_VAR
VAR_IN_OUT
    Lin : FB_LINE;
END_VAR
VAR
    aHeld : ARRAY[1..CFG.nMach] OF DINT;
END_VAR
VAR_TEMP // no client reaches these
    k : INT;
    p : POINTER TO FB_MACHINE;
END_VAR
FOR k := 1 TO CFG.nMach DO
    p := Lin.Mach(k);
    IF p <> 0 THEN
        IF On AND p^.nState = 11 AND p^.nReason <> 20 AND NOT (p^.nReason = 15 AND NOT p^.F.OvlOk) THEN
            aHeld[k] := aHeld[k] + 1;
        ELSE
            aHeld[k] := 0;
        END_IF
        IF aHeld[k] >= SEL(p^.nReason = 15, 600, 10) THEN
            aHeld[k] := 0;
            IF p^.nReason = 12 THEN
                p^.Pg.ReelNew := TRUE;
            ELSE
                p^.Pg.OpCmd := 5;
            END_IF
        END_IF
    END_IF
END_FOR
END_FUNCTION_BLOCK
