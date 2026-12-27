// One room sensor around LibAnalog of the device library. Faulted = bad status, no new reading for StaleT, no number, or out of Lo..Hi, for
// BadDly; good again after BadDly too. V is the last good value from the first bad pass on: a spike
// out of the range never reaches the controllers. One inside the range does, through the filter of 2 s.
// Flat = a warning only: the value has not moved by FlatBand for FlatH hours of occupied time.
FUNCTION_BLOCK FB_SENS
VAR_INPUT
    Fld : ST_Sens;
    Lo : REAL; // physical range
    Hi : REAL := 100.0;
    LimH : REAL; // high limit with its delay and hysteresis: A.H
    DlyH : REAL;
    HystH : REAL;
    BadDly : REAL := 5.0; // s
    StaleT : REAL := 90.0; // s, 0 = not watched
    FlatBand : REAL := 0.1;
    FlatH : REAL := 8.0; // h, 0 = off
    Occ : BOOL; // the room is occupied
    TS : REAL := 0.5;
END_VAR
VAR_OUTPUT
    A : LibAnalog;
    V : REAL;
    Bad : BOOL;
    Flat : BOOL;
    Seen : BOOL; // there was a good value since the start
    Wait : BOOL; // none yet, and the start is less than a minute ago: a link may come up later than the program
END_VAR
VAR
    nCnt : UINT;
    rAge : LREAL; // s since the last reading
    rRef : REAL;
    rFlat : LREAL; // s
    xInit : BOOL;
    xOk : BOOL;
    rStart : LREAL; // s
END_VAR
F_FixL(ADR(rAge), 0.0, 1.0E7, SEL(Bad, 0.0, 1.0E6)); // spoiled: a sensor that is bad stays so until its next reading
F_FixL(ADR(rFlat), 0.0, 1.0E7, 0.0);
F_FixL(ADR(rStart), 0.0, 1001.0, 1000.0);
IF Fld.Cnt <> nCnt OR NOT xInit THEN
    rAge := 0.0;
ELSE
    rAge := MIN(rAge + TS, 1.0E6);
END_IF
nCnt := Fld.Cnt;
xInit := TRUE;
xOk := Fld.Ok AND NOT (StaleT > 0.0 AND rAge > StaleT);

A.RawLo := Lo; // the signal comes in engineering units, 1 : 1
A.RawHi := Hi;
A.EuLo := Lo;
A.EuHi := Hi;
A.BadLo := Lo;
A.BadHi := Hi;
A.BadDly := BadDly;
A.FiltT := 2.0;
A.LimLL := Lo;
A.LimL := Lo;
A.LimH := LimH;
A.LimHH := MAX(Hi, LimH);
A.DlyHL := DlyH;
A.Hyst := HystH;
A.Supp := FALSE; // what belongs to this block, not to a client
A.Sim := FALSE;
A.SimVal := 0.0;
A.SubstMode := 0;
IF xOk THEN
    A.Raw := Fld.Val; // a NaN is bad there too
ELSE
    A.Raw := -1.0E6;
END_IF
A.SubstVal := 0.0;
A.DlyHHLL := 2.0;
A(TS := TS); // not here: OpReset and OpAck. The block clears them itself, and a FALSE from here would kill an operator's press
V := LIMIT(Lo, A.Pv, Hi); // a filter that a client has written cannot leave the range
Bad := A.Bad;
Seen := Seen OR NOT Bad;
rStart := MIN(rStart + TS, 1000.0);
Wait := NOT Seen AND rStart < 60.0;

IF F_Fix(ADR(rRef), Lo, Hi, V) THEN
    rFlat := 0.0;
END_IF
IF Bad OR FlatH <= 0.0 OR ABS(V - rRef) >= FlatBand THEN
    rRef := V;
    rFlat := 0.0;
ELSIF Occ THEN
    rFlat := MIN(rFlat + TS, 1.0E6);
END_IF
Flat := FlatH > 0.0 AND rFlat >= FlatH * 3600.0;
END_FUNCTION_BLOCK

// Temperature and set values of the last 8 hours as texts for three polylines of 320 x 200: no history server needed. Kept over a restart.
FUNCTION_BLOCK FB_TREND
VAR_INPUT
    T : REAL;
    Seen : BOOL; // T is a measured value; before that no point is stored
    SpH : REAL;
    SpC : REAL;
    Utc : LREAL; // s, 0 = no valid clock. The points have no time of their own: after a stop of more than 10 min the old ones go
    TS : REAL;
END_VAR
VAR_IN_OUT
    H : ST_RoomHmi;
END_VAR
VAR PERSISTENT
    aTmp : ARRAY[0..159] OF REAL;
    aH : ARRAY[0..159] OF REAL;
    aC : ARRAY[0..159] OF REAL;
    n : INT; // points there are
    nPut : INT; // place of the next one
    tLast : LREAL; // s of UTC at the newest point
END_VAR
VAR
    rAcc : LREAL := 180.0; // s; the first point at once
    xNew : BOOL := TRUE;
    xFirst : BOOL := TRUE; // no point since the start
    nWait : INT; // passes since the start without a point
    tOld : TIME;
END_VAR
VAR_TEMP // no client reaches these: indexes, pointers, the scale
    i : INT;
    k : INT;
    m : INT; // points there are
    mPut : INT; // place of the next one
    rLo : REAL;
    rHi : REAL;
    pT : POINTER TO BYTE;
    pH : POINTER TO BYTE;
    pC : POINTER TO BYTE;
END_VAR
m := LIMIT(0, n, 160);
mPut := LIMIT(0, nPut, 159);
F_FixL(ADR(rAcc), 0.0, 180.0, 0.0);
F_FixL(ADR(tLast), 0.0, 1.0E11, SEL(xFirst, Utc, 0.0)); // spoiled while it was off: the age of the points is not known, they go
rAcc := MIN(rAcc + TS, 180.0);
IF xFirst THEN // until the first point, so that a dead sensor does not leave the old curve on the page
    nWait := MIN(nWait + 1, 360);
    IF m <> 0 AND (Utc > 0.0 OR nWait >= 360) AND (Utc <= 0.0 OR tLast <= 0.0 OR ABS(Utc - tLast) > 600.0) THEN
        m := 0;
        mPut := 0;
        xNew := TRUE;
    END_IF
END_IF
IF Seen AND rAcc >= 179.99 AND (NOT xFirst OR Utc > 0.0 OR nWait >= 360) THEN // the clock needs some passes after a start: without it nobody knows how old the points are
    rAcc := 0.0;
    nWait := 0;
    xFirst := FALSE;
    tLast := Utc;
    aTmp[mPut] := T;
    aH[mPut] := SpH;
    aC[mPut] := SpC;
    mPut := (mPut + 1) MOD 160;
    m := MIN(m + 1, 160);
    xNew := TRUE;
END_IF
n := m;
nPut := mPut;
IF xNew AND TIME() <> tOld THEN // once in a PLC cycle at most
    tOld := TIME();
    xNew := FALSE;
    rLo := 100.0;
    rHi := -100.0;
    FOR i := 0 TO m - 1 DO
        k := (mPut - m + i + 160) MOD 160;
        F_Fix(ADR(aTmp[k]), -50.0, 100.0, SEL(i > 0, T, aTmp[(k + 159) MOD 160])); // spoiled: the point before it
        F_Fix(ADR(aH[k]), -50.0, 100.0, SEL(i > 0, SpH, aH[(k + 159) MOD 160]));
        F_Fix(ADR(aC[k]), -50.0, 100.0, SEL(i > 0, SpC, aC[(k + 159) MOD 160]));
        rLo := MIN(rLo, MIN(F_Num(aTmp[k], T), F_Num(aH[k], SpH)));
        rHi := MAX(rHi, MAX(F_Num(aTmp[k], T), F_Num(aC[k], SpC)));
    END_FOR
    IF m = 0 THEN
        rLo := 18.0;
        rHi := 26.0;
    END_IF
    rLo := LIMIT(-50.0, rLo, 100.0);
    rHi := LIMIT(-50.0, rHi, 100.0);
    rLo := DINT_TO_REAL(TRUNC(rLo + 100.0)) - 101.0; // whole degrees with room above and below
    rHi := DINT_TO_REAL(TRUNC(rHi + 100.0)) - 98.0;
    H.TrLo := rLo;
    H.TrHi := rHi;
    pT := ADR(H.PtsT);
    pH := ADR(H.PtsH);
    pC := ADR(H.PtsC);
    FOR i := 0 TO m - 1 DO
        k := (mPut - m + i + 160) MOD 160;
        Put(p := pT + INT_TO_DINT(i) * 8, nX := (160 - m + i) * 2, rTop := rHi, rBot := rLo, V := F_Num(aTmp[k], T));
        Put(p := pH + INT_TO_DINT(i) * 8, nX := (160 - m + i) * 2, rTop := rHi, rBot := rLo, V := F_Num(aH[k], SpH));
        Put(p := pC + INT_TO_DINT(i) * 8, nX := (160 - m + i) * 2, rTop := rHi, rBot := rLo, V := F_Num(aC[k], SpC));
    END_FOR
    pT[INT_TO_DINT(m) * 8] := 0;
    pH[INT_TO_DINT(m) * 8] := 0;
    pC[INT_TO_DINT(m) * 8] := 0;
END_IF
// eight characters: xxx,yyy and a blank
METHOD Put
VAR_INPUT
    p : POINTER TO BYTE;
    nX : INT;
    rTop : REAL; // of the scale
    rBot : REAL;
    V : REAL;
END_VAR
VAR
    nY : INT;
END_VAR
nY := REAL_TO_INT(LIMIT(0.0, (rTop - V) / MAX(rTop - rBot, 1.0) * 200.0, 200.0));
p[0] := INT_TO_BYTE(48 + nX / 100);
p[1] := INT_TO_BYTE(48 + nX / 10 MOD 10);
p[2] := INT_TO_BYTE(48 + nX MOD 10);
p[3] := 44;
p[4] := INT_TO_BYTE(48 + nY / 100);
p[5] := INT_TO_BYTE(48 + nY / 10 MOD 10);
p[6] := INT_TO_BYTE(48 + nY MOD 10);
p[7] := 32;
END_METHOD
END_FUNCTION_BLOCK
