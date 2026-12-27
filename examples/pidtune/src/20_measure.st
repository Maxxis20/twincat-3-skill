// Step Settle: the loop must be steady for TSet without a break. Measures the mean output and the noise, and from them the relay.
FUNCTION_BLOCK FB_SETTLE
VAR_INPUT
    RST : BOOL;
    X : ST_TuneIn;
    Par : ST_TunePar;
    TS : REAL;
END_VAR
VAR_OUTPUT
    Done : BOOL;
    Fail : INT; // 9 no room for the relay, 19 too noisy: a swing of twice the hysteresis would pass the guard
    SetT : REAL; // s steady so far
    Out0 : REAL; // mean output, %
    Noise : REAL; // half of peak to peak, % of span
    Hz : REAL; // hysteresis, % of span
    Dz : REAL; // relay amplitude, %
    Sp0 : REAL; // the set value the loop was steady at
END_VAR
VAR
    rSum : LREAL;
    rT : LREAL;
    rSlow : LREAL; // error behind a filter of 5 s: a slow drift is no noise
    rHi : REAL;
    rLo : REAL;
    rX : REAL;
    rKeep : REAL; // Out0 twice more, written together with it: two of the three that agree are right. The way back to the loop must not depend on one number
    rKeep2 : REAL;
    rHzK : REAL; // the relay once more: a difference ends the test
    rDzK : REAL;
END_VAR
Done := FALSE;
IF RST OR ABS(X.E) >= Par.Band OR ABS(X.Sp - Sp0) > 0.5 * Par.H0 THEN
    rSum := 0.0;
    rT := 0.0;
    rSlow := X.E;
    rHi := -1000.0;
    rLo := 1000.0;
    Sp0 := X.Sp;
    Fail := 0;
    SetT := 0.0;
    Noise := 0.0;
    Out0 := X.U; // nothing of the last test stays: written past the steps, it would drive the output there
    rKeep := X.U;
    rKeep2 := X.U;
    Hz := 0.0;
    Dz := 0.0;
    rHzK := 0.0;
    rDzK := 0.0;
    RETURN;
END_IF
rT := rT + TS;
rSum := rSum + X.U * TS;
rSlow := rSlow + (X.E - rSlow) * TS / (5.0 + TS);
IF rT > 5.0 THEN
    rX := LREAL_TO_REAL(X.E - rSlow);
    rHi := MAX(rHi, rX);
    rLo := MIN(rLo, rX);
    Noise := (rHi - rLo) / 2.0;
END_IF
SetT := LREAL_TO_REAL(rT);
IF rT >= Par.TSet - 0.001 THEN
    Out0 := LREAL_TO_REAL(rSum / rT);
    rKeep := Out0;
    rKeep2 := Out0;
    Hz := MAX(Par.H0, 3.0 * Noise);
    Dz := MIN(Par.D0, MIN(Out0 - X.OutLo, X.OutHi - Out0));
    rHzK := Hz;
    rDzK := Dz;
    IF Dz < 2.0 THEN
        Fail := 9;
    ELSIF 2.0 * Hz >= Par.Guard THEN
        Fail := 19;
    ELSE
        Done := TRUE;
    END_IF
END_IF
// TRUE: a number of this block was none, or the output from before the test or the relay is not what this block has written. All are right again; the test they belonged to is worth nothing
METHOD Check : BOOL
VAR_INPUT
    rU : REAL; // the output now
END_VAR
VAR // of a method: on the stack, no client reaches these
    a : REAL;
    b : REAL;
    c_ : REAL;
    xa : BOOL;
    xb : BOOL;
    xc : BOOL;
END_VAR
Check := F_FixL(ADR(rSum), 0.0) OR F_FixL(ADR(rT), 0.0) OR F_FixL(ADR(rSlow), 0.0) OR F_Fix(ADR(rHi), 0.0) OR F_Fix(ADR(rLo), 0.0) OR F_Fix(ADR(SetT), 0.0)
    OR F_Fix(ADR(Noise), 0.0) OR F_Fix(ADR(Hz), 0.0) OR F_Fix(ADR(Dz), 0.0) OR F_Fix(ADR(Sp0), 0.0) OR F_Fix(ADR(rX), 0.0) OR F_Fix(ADR(rHzK), 0.0) OR F_Fix(ADR(rDzK), 0.0);
Check := F_Fix(ADR(Out0), -1.0) OR Check; // -1 is no output of a valve
Check := F_Fix(ADR(rKeep), -1.0) OR Check;
Check := F_Fix(ADR(rKeep2), -1.0) OR Check;
a := Out0;
b := rKeep;
c_ := rKeep2;
xa := a >= 0.0 AND a <= 100.0; // what is no output has no vote: two infinities are equal too
xb := b >= 0.0 AND b <= 100.0;
xc := c_ >= 0.0 AND c_ <= 100.0;
IF NOT xa OR NOT xb OR NOT xc OR a <> b OR a <> c_ THEN
    Check := TRUE;
    IF xa AND ((xb AND a = b) OR (xc AND a = c_) OR (NOT xb AND NOT xc)) THEN
        ; // two agree, or it is the only one left
    ELSIF xb AND ((xc AND b = c_) OR (NOT xa AND NOT xc)) THEN
        a := b;
    ELSIF xc AND NOT xa AND NOT xb THEN
        a := c_;
    ELSE
        a := rU; // no two agree
    END_IF
    Out0 := a;
    rKeep := a;
    rKeep2 := a;
END_IF
IF Hz <> rHzK OR Dz <> rDzK THEN
    Check := TRUE;
    rHzK := Hz;
    rDzK := Dz;
END_IF
END_METHOD
END_FUNCTION_BLOCK

// Step Relay (Astrom and Hagglund): High while the error is above -Hz, Low while it is below +Hz. A cycle runs from one switch to High
// to the next. The first cycle is dropped; then three in a row whose period and amplitude agree within 10 % make a result:
// Turn = the apparent dead time: s from a switch to the LAST moment at which the PV is within 0.7 Hz of the extreme that follows. Hz is three times the noise,
// so noise does not move that moment; the highest point itself would, the top of the swing is flat where the dead time is long.
// Ku = 4 Dz / (pi sqrt(a2 - Hz2)), Tu = the period. A swing below 2 Hz is no result: the root is noise, there is no dead time to find.
FUNCTION_BLOCK FB_RELAY
VAR_INPUT
    RST : BOOL;
    E : REAL;
    Hz : REAL;
    Dz : REAL;
    TS : REAL;
END_VAR
VAR_OUTPUT
    High : BOOL;
    Done : BOOL;
    Fail : INT; // 7 not repeatable, 10 swing too small
    Cycle : INT; // full cycles so far
    Good : INT; // the last cycles that agree with each other, 0 to 3; the first cycle never counts
    HalfMin : REAL; // shortest half cycle, s
    Ku : REAL;
    Tu : REAL;
    Amp : REAL; // half of peak to peak, mean of the last three cycles, also of a swing that was refused
    Turn : REAL; // s, the longest of the last three cycles (each the mean of its two halves)
END_VAR
VAR
    rT : LREAL;
    rTSw : LREAL := -1.0; // last switch
    rTUp : LREAL := -1.0; // last switch to High
    rHi : REAL;
    rLo : REAL;
    aP : ARRAY[0..2] OF REAL; // periods and amplitudes of the last three cycles
    aA : ARRAY[0..2] OF REAL;
    aTurn : ARRAY[0..2] OF REAL; // the same for Turn
    rTn : REAL; // of this half cycle, so far
    rTnH : REAL; // of the last half with the output high, and low
    rTnL : REAL;
    rPm : REAL;
    rAm : REAL;
    rP : REAL;
    rA : REAL;
    xSw : BOOL;
    xSame : BOOL;
END_VAR
VAR_TEMP // no client reaches these: they are indexes
    k : INT;
    j : INT;
END_VAR
IF RST THEN
    High := E >= 0.0;
    Done := FALSE;
    Fail := 0;
    Cycle := 0;
    Good := 0;
    HalfMin := 0.0;
    Amp := 0.0;
    Ku := 0.0; // nothing of the last test stays: a client that writes Done would hand it out as new
    Tu := 0.0;
    Turn := 0.0;
    rTn := 0.0;
    rTnH := 0.0;
    rTnL := 0.0;
    rT := 0.0;
    rTSw := -1.0;
    rTUp := -1.0;
    rHi := E;
    rLo := E;
    RETURN;
END_IF
k := LIMIT(0, Cycle, 30000); // indexes are made of it: below 0 it would stop the PLC
Cycle := k;
j := (k + 2) MOD 3; // the cycle before
rT := rT + TS;
xSw := SEL(High, E > Hz, E < -Hz);
IF xSw THEN
    High := NOT High;
    IF rTSw >= 0.0 AND (HalfMin <= 0.0 OR rT - rTSw < HalfMin) THEN
        HalfMin := LREAL_TO_REAL(rT - rTSw);
    END_IF
    rTSw := rT;
    IF High THEN
        rTnL := rTn;
    ELSE
        rTnH := rTn;
    END_IF
    rTn := 0.0;
END_IF
IF xSw AND High THEN
    IF rTUp >= 0.0 THEN
        rP := LREAL_TO_REAL(rT - rTUp);
        rA := (rHi - rLo) / 2.0;
        IF k >= 1 THEN // like the one before it: one more, else it is the first of a new row
            Good := SEL(Good > 0 AND ABS(rP - aP[j]) <= 0.1 * rP AND ABS(rA - aA[j]) <= 0.1 * rA, 1, MIN(Good + 1, 3));
        END_IF
        aP[k MOD 3] := rP;
        aA[k MOD 3] := rA;
        aTurn[k MOD 3] := (rTnH + rTnL) / 2.0;
        k := k + 1;
        Cycle := k;
    END_IF
    rTUp := rT;
    rHi := E;
    rLo := E;
    IF k >= 4 THEN
        rPm := (aP[0] + aP[1] + aP[2]) / 3.0;
        rAm := (aA[0] + aA[1] + aA[2]) / 3.0;
        Amp := rAm;
        xSame := MAX(aP[0], MAX(aP[1], aP[2])) - MIN(aP[0], MIN(aP[1], aP[2])) <= 0.1 * rPm
            AND MAX(aA[0], MAX(aA[1], aA[2])) - MIN(aA[0], MIN(aA[1], aA[2])) <= 0.1 * rAm;
        IF NOT xSame THEN
            Good := MIN(Good, 2);
        END_IF
        IF xSame THEN
            IF rAm >= 2.0 * Hz THEN
                Tu := rPm;
                Turn := MAX(aTurn[0], MAX(aTurn[1], aTurn[2]));
                Ku := 4.0 * Dz / (3.14159265 * SQRT(rAm * rAm - Hz * Hz));
                Done := TRUE;
            ELSE
                Fail := 10;
            END_IF
        ELSIF k >= 10 THEN
            Fail := 7;
        END_IF
    END_IF
END_IF
rHi := MAX(rHi, E);
rLo := MIN(rLo, E);
IF SEL(High, E <= rLo + 0.7 * Hz, E >= rHi - 0.7 * Hz) THEN
    rTn := LREAL_TO_REAL(rT - rTSw);
END_IF
// as in FB_SETTLE
METHOD Check : BOOL
VAR
    i : INT;
END_VAR
Check := F_FixL(ADR(rT), 0.0) OR F_FixL(ADR(rTSw), -1.0) OR F_FixL(ADR(rTUp), -1.0) OR F_Fix(ADR(rHi), 0.0) OR F_Fix(ADR(rLo), 0.0) OR F_Fix(ADR(HalfMin), 0.0)
    OR F_Fix(ADR(Ku), 0.0) OR F_Fix(ADR(Tu), 0.0) OR F_Fix(ADR(Amp), 0.0) OR F_Fix(ADR(rPm), 0.0) OR F_Fix(ADR(rAm), 0.0) OR F_Fix(ADR(rP), 0.0) OR F_Fix(ADR(rA), 0.0)
    OR F_Fix(ADR(Turn), 0.0) OR F_Fix(ADR(rTn), 0.0) OR F_Fix(ADR(rTnH), 0.0) OR F_Fix(ADR(rTnL), 0.0);
FOR i := 0 TO 2 DO
    Check := F_Fix(ADR(aP[i]), 0.0) OR F_Fix(ADR(aA[i]), 0.0) OR F_Fix(ADR(aTurn[i]), 0.0) OR Check;
END_FOR
END_METHOD
END_FUNCTION_BLOCK

// The trend of one test as the texts of two polylines. 240 points; when they are full, every second one goes and the interval doubles,
// so the whole test is always in the picture.
FUNCTION_BLOCK FB_TREND
VAR_INPUT
    RST : BOOL;
    Rec : BOOL; // a test runs
    E : REAL; // PV minus set value, % of span
    U : REAL; // %
    Ctr : REAL; // output in the middle of the lower picture, %
    Guard : REAL := 10.0;
    TS : REAL;
END_VAR
VAR_IN_OUT
    H : ST_TuneHmi;
END_VAR
VAR
    aE : ARRAY[0..239] OF REAL;
    aU : ARRAY[0..239] OF REAL;
    n : INT;
    rInt : LREAL := 0.5; // s between two points
    rAcc : LREAL;
    xNew : BOOL;
    rCtr : REAL;
    tOld : TIME;
    kChk : INT;
END_VAR
VAR_TEMP // no client reaches these: indexes and pointers
    i : INT;
    k : INT;
    m : INT; // points so far
    pE : POINTER TO BYTE;
    pU : POINTER TO BYTE;
END_VAR
k := (LIMIT(0, kChk, 239) + 1) MOD 240; // the stored points one after the other
kChk := k;
F_Fix(ADR(aE[k]), 0.0);
F_Fix(ADR(aU[k]), 0.0);
m := LIMIT(0, n, 239);
F_FixL(ADR(rInt), 0.5);
F_FixL(ADR(rAcc), 0.0);
F_Fix(ADR(rCtr), Ctr);
IF RST THEN
    m := 0;
    rInt := 0.5;
    rAcc := 0.5;
    xNew := TRUE;
END_IF
IF Rec THEN
    rAcc := rAcc + TS;
    IF rAcc >= rInt - 0.001 THEN
        rAcc := 0.0;
        m := MIN(m, 239);
        aE[m] := E;
        aU[m] := U;
        m := m + 1;
        xNew := TRUE;
        IF m > 239 THEN
            FOR i := 0 TO 119 DO
                aE[i] := aE[2 * i];
                aU[i] := aU[2 * i];
            END_FOR
            m := 120;
            rInt := rInt * 2.0;
        END_IF
    END_IF
END_IF
IF ABS(Ctr - rCtr) > 0.01 THEN
    rCtr := Ctr;
    xNew := TRUE;
END_IF
// the texts once in a PLC cycle at most, however many passes it has
IF xNew AND TIME() <> tOld THEN
    tOld := TIME();
    xNew := FALSE;
    H.Win := LREAL_TO_REAL(rInt * 240.0);
    pE := ADR(H.PtsE);
    pU := ADR(H.PtsU);
    FOR i := 0 TO m - 1 DO
        F_Fix(ADR(aE[i]), 0.0);
        F_Fix(ADR(aU[i]), rCtr);
        Put(p := pE + INT_TO_DINT(i) * 8, nX := i * 3, rY := 150.0 - aE[i] / MAX(Guard, 1.0) * 150.0, nMax := 300);
        Put(p := pU + INT_TO_DINT(i) * 8, nX := i * 3, rY := 90.0 - (aU[i] - rCtr) * 3.6, nMax := 180);
    END_FOR
    pE := pE + INT_TO_DINT(m) * 8;
    pU := pU + INT_TO_DINT(m) * 8;
    pE^ := 0;
    pU^ := 0;
END_IF
n := m;
// eight characters: xxx,yyy and a blank
METHOD Put
VAR_INPUT
    p : POINTER TO BYTE;
    nX : INT;
    rY : REAL;
    nMax : INT;
END_VAR
VAR
    nY : INT;
END_VAR
nY := REAL_TO_INT(LIMIT(0.0, rY, INT_TO_REAL(nMax)));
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
