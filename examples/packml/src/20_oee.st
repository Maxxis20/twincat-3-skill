// The OEE account of one machine, or of the line: this shift, the running hour, good bottles by hour. Called in every pass of 0.1 s.
//   planned time = time without planned downtime. A machine that produces is not on a planned downtime, whatever the calendar says.
//   A = run time / planned time    P = bottles / (run time x ideal rate)    Q = good / bottles    OEE = A x P x Q
// PERSISTENT: the sums.
FUNCTION_BLOCK FB_OEE
VAR_INPUT
    On : BOOL; // unit mode Production: the account runs
    Exe : BOOL; // the machine is in Execute
    PD : INT; // planned downtime: 0 none, 30 changeover, 31 no order, 32 break
    Reason : INT; // stop reason, while not in Execute
    nTot : INT; // bottles in this pass
    nGood : INT;
    Ideal : REAL; // bottles/min
    nHour : INT; // hour of the shift, 1 to 8
END_VAR
VAR_OUTPUT PERSISTENT
    Sh : ST_OeeSum; // this shift
    Hr : ST_OeeSum; // the running hour
    aGood : ARRAY[1..8] OF DINT; // good bottles by hour of the shift
    aTgt : ARRAY[1..8] OF LREAL; // what the ideal rate would have made in the planned time of that hour
END_VAR
VAR_OUTPUT
    A : REAL; // 0 to 1, this shift
    P : REAL;
    Q : REAL;
    Oee : REAL;
    HA : REAL; // the running hour
    HP : REAL;
    HQ : REAL;
    HOee : REAL;
    aTop : ARRAY[1..3] OF ST_Top; // the three largest unplanned stop reasons of the shift
END_VAR
VAR PERSISTENT
    nHrOld : INT;
    xExeOld : BOOL;
END_VAR
VAR
    rZero : ST_OeeSum;
END_VAR
VAR_TEMP // no client reaches these
    k : INT;
    rId : LREAL;
    nH : INT;
END_VAR
rId := REAL_TO_LREAL(LIMIT(0.0, F_Num(Ideal, 0.0), 10000.0)) / 600.0; // bottles in a pass
nH := LIMIT(1, nHour, 8);
Sh.rIdeal := F_NumL(Sh.rIdeal, 0.0);
Hr.rIdeal := F_NumL(Hr.rIdeal, 0.0);
aTgt[nH] := F_NumL(aTgt[nH], 0.0);
IF nH <> nHrOld THEN
    Hr := rZero;
    nHrOld := nH;
END_IF
IF On THEN
    k := LIMIT(0, SEL(PD > 0, Reason, PD), 32);
    Sum(Su := Sh, k := k, rId := rId);
    Sum(Su := Hr, k := k, rId := rId);
    aGood[nH] := aGood[nH] + nGood;
    IF Exe OR PD = 0 THEN
        aTgt[nH] := aTgt[nH] + rId;
    END_IF
END_IF
xExeOld := Exe;

METHOD PRIVATE Sum
VAR_IN_OUT
    Su : ST_OeeSum;
END_VAR
VAR_INPUT
    k : INT;
    rId : LREAL;
END_VAR
IF Exe THEN
    Su.tRun := Su.tRun + 1;
    Su.tPlan := Su.tPlan + 1;
    Su.rIdeal := Su.rIdeal + rId;
ELSE
    Su.aBy[k] := Su.aBy[k] + 1;
    IF PD = 0 THEN
        Su.tPlan := Su.tPlan + 1;
    END_IF
    IF xExeOld AND PD = 0 AND Reason > 0 AND Reason < 30 THEN // the end of a run-out has no reason: that was planned
        Su.nStops := Su.nStops + 1;
    END_IF
END_IF
Su.nTot := Su.nTot + nTot;
Su.nGood := Su.nGood + nGood;
END_METHOD

// the figures, from the sums
METHOD Compute
VAR
    i : INT;
    j : INT;
    m : INT;
END_VAR
Ratio(Su := Sh, rA => A, rP => P, rQ => Q, rO => Oee);
Ratio(Su := Hr, rA => HA, rP => HP, rQ => HQ, rO => HOee);
FOR i := 1 TO 3 DO
    aTop[i].ID := 0;
    aTop[i].t := 0;
END_FOR
FOR j := 1 TO 29 DO
    m := 0;
    FOR i := 3 TO 1 BY -1 DO
        IF Sh.aBy[j] > aTop[i].t THEN
            m := i;
        END_IF
    END_FOR
    IF m > 0 THEN
        FOR i := 3 TO m + 1 BY -1 DO
            aTop[i] := aTop[i - 1];
        END_FOR
        aTop[m].ID := j;
        aTop[m].t := Sh.aBy[j];
    END_IF
END_FOR
END_METHOD

METHOD PRIVATE Ratio
VAR_IN_OUT
    Su : ST_OeeSum;
END_VAR
VAR_OUTPUT
    rA : REAL;
    rP : REAL;
    rQ : REAL;
    rO : REAL;
END_VAR
VAR
    rI : LREAL;
END_VAR
rP := 0.0;
rA := DINT_TO_REAL(Su.tRun) / DINT_TO_REAL(MAX(Su.tPlan, 1));
rI := F_NumL(Su.rIdeal, 0.0);
Su.rIdeal := rI;
IF rI > 0.5 THEN
    rP := LREAL_TO_REAL(MIN(DINT_TO_LREAL(Su.nTot) / rI, 1000.0));
END_IF
rQ := DINT_TO_REAL(Su.nGood) / DINT_TO_REAL(MAX(Su.nTot, 1));
rO := rA * rP * rQ;
END_METHOD

// a new shift
METHOD Clear_
VAR
    i : INT;
END_VAR
Sh := rZero;
Hr := rZero;
FOR i := 1 TO 8 DO
    aGood[i] := 0;
    aTgt[i] := 0.0;
END_FOR
END_METHOD

// the shift as a line of the record
METHOD Rec : ST_RecLine
VAR
    i : INT;
END_VAR
Compute();
Rec.nTot := Sh.nTot;
Rec.nGood := Sh.nGood;
Rec.A := A;
Rec.P := P;
Rec.Q := Q;
Rec.Oee := Oee;
FOR i := 1 TO 3 DO
    Rec.aTop[i] := aTop[i];
END_FOR
END_METHOD
END_FUNCTION_BLOCK
