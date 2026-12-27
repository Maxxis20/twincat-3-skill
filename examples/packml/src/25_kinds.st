// The parts of Execute that differ from kind to kind. All have the same pins: what came past in this pass goes in, a stop reason comes out
// (0 = none). They count in every state, for a machine that is drained still inspects its bottles.

// Rejects one after the other: Q when Lim bottles in a row were bad
FUNCTION_BLOCK FB_ROW
VAR_INPUT
    nOut : INT; // bottles inspected in this pass
    Bad : DWORD; // bit i: the bottle i was rejected
    Lim : INT;
    Clr : BOOL; // the operator has seen to it
END_VAR
VAR_OUTPUT
    Q : BOOL;
    nBad : INT; // rejected in this pass
END_VAR
VAR_OUTPUT PERSISTENT
    nRow : INT;
END_VAR
VAR_TEMP // no client reaches these
    i : INT;
END_VAR
IF Clr OR nRow < 0 THEN
    nRow := 0;
END_IF
Q := FALSE;
nBad := 0;
FOR i := 0 TO MIN(nOut, 32) - 1 DO
    IF (SHR(Bad, i) AND 1) = 1 THEN
        nBad := nBad + 1;
        nRow := MIN(nRow + 1, 1000);
    ELSE
        nRow := 0;
    END_IF
    Q := Q OR nRow >= Lim;
END_FOR
Q := Q OR nRow >= Lim;
END_FUNCTION_BLOCK

// FILL: a valve opens only for a bottle: no bottle, no fill. A pocket without one is missed, it is no defect.
FUNCTION_BLOCK FB_FILL
VAR_INPUT
    nIn : INT;
    nMiss : INT;
    nOut : INT;
    Bad : DWORD;
    Clr : BOOL;
END_VAR
VAR_OUTPUT
    Stop_ : INT;
    nBad : INT;
END_VAR
VAR_OUTPUT PERSISTENT
    nFill : DINT; // valves opened
    nMissed : DINT;
END_VAR
VAR
    Row : FB_ROW;
END_VAR
nFill := nFill + nIn;
nMissed := nMissed + nMiss;
Row(nOut := nOut, Bad := Bad, Lim := 5, Clr := Clr);
nBad := Row.nBad;
Stop_ := SEL(Row.Q, 0, 10);
END_FUNCTION_BLOCK

// CAP: torque out of its window rejects the bottle, three in a row stop the machine
FUNCTION_BLOCK FB_CAP
VAR_INPUT
    nOut : INT;
    Bad : DWORD;
    Clr : BOOL;
END_VAR
VAR_OUTPUT
    Stop_ : INT;
    nBad : INT;
END_VAR
VAR
    Row : FB_ROW;
END_VAR
Row(nOut := nOut, Bad := Bad, Lim := 3, Clr := Clr);
nBad := Row.nBad;
Stop_ := SEL(Row.Q, 0, 11);
END_FUNCTION_BLOCK

// LABEL: one label for each bottle that comes in, counted down from the reel; the vision station behind it, five rejects in a row stop
FUNCTION_BLOCK FB_LABEL
VAR_INPUT
    nIn : INT;
    nOut : INT;
    Bad : DWORD;
    Clr : BOOL;
    NewReel : BOOL;
END_VAR
VAR_OUTPUT
    Stop_ : INT;
    nBad : INT;
    Low : BOOL; // below 5 % of a reel
END_VAR
VAR_OUTPUT PERSISTENT
    nLeft : DINT := CFG.Reel;
END_VAR
VAR
    Row : FB_ROW;
END_VAR
IF NewReel THEN
    nLeft := CFG.Reel;
END_IF
nLeft := LIMIT(0, nLeft - nIn, CFG.Reel);
Low := nLeft * 20 < CFG.Reel;
Row(nOut := nOut, Bad := Bad, Lim := 5, Clr := Clr);
nBad := Row.nBad;
Stop_ := SEL(nLeft = 0, SEL(Row.Q, 0, 13), 12);
END_FUNCTION_BLOCK

// PACK: good bottles into cases
FUNCTION_BLOCK FB_PACK
VAR_INPUT
    nOut : INT;
    Bad : DWORD;
    CaseSize : DINT;
END_VAR
VAR_OUTPUT
    Stop_ : INT;
    nBad : INT;
END_VAR
VAR_OUTPUT PERSISTENT
    nOpen : DINT; // bottles in the open case
    nCases : DINT;
    nPart : DINT; // cases that were closed before they were full, at a change of format
END_VAR
VAR
    Row : FB_ROW;
END_VAR
VAR_TEMP // no client reaches these
    nSize : DINT;
    n : DINT;
END_VAR
Row(nOut := nOut, Bad := Bad, Lim := 1000, Clr := TRUE);
nBad := Row.nBad;
nSize := MAX(CaseSize, 1);
n := LIMIT(0, nOpen, 1000) + nOut - nBad;
WHILE n >= nSize DO
    n := n - nSize;
    nCases := nCases + 1;
END_WHILE
nOpen := n;
METHOD CloseCase
IF nOpen > 0 THEN
    nPart := nPart + 1;
END_IF
nOpen := 0;
END_METHOD
END_FUNCTION_BLOCK
