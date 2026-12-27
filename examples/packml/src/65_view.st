// What the pages show beside the values of the machines: single variables, because a page cannot read the element of an array of texts. Once in a cycle.

TYPE ST_OeeRow :
STRUCT
    Name : STRING(32);
    nTot : DINT;
    nGood : DINT;
    A : REAL; // %
    P : REAL;
    Q : REAL;
    Oee : REAL;
    T1 : STRING(48); // the three largest stop reasons
    T2 : STRING(48);
    T3 : STRING(48);
END_STRUCT
END_TYPE

TYPE ST_Bar :
STRUCT
    Name : STRING(40);
    Txt : STRING(16);
    Pct : REAL; // length, % of the longest
END_STRUCT
END_TYPE

TYPE ST_Hour :
STRUCT
    Name : STRING(8);
    nGood : DINT;
    nTgt : DINT;
    PctGood : REAL; // height, % of the highest
    PctTgt : REAL;
END_STRUCT
END_TYPE

FUNCTION_BLOCK FB_VIEW
VAR_INPUT
    Unit : INT := 0; // of the pages OEE and Shift: 0 the line, 1 the first machine
END_VAR
VAR_IN_OUT
    Lin : FB_LINE;
END_VAR
VAR_OUTPUT
    StateText : STRING(16);
    StepText : STRING(48);
    WhyText : STRING(64); // the last refused command of the line
    ProdName : STRING(4);
    NextName : STRING(4);
    Clock : STRING(19);
    ShiftText : STRING(48);
    PDText : STRING(40);
    SrcFlow : INT;
    LineOee : ST_OeeRow; // this shift
    HourOee : ST_OeeRow; // the running hour
    U : ST_OeeRow; // the selected unit, this shift
    R1 : ST_OeeRow; // and in the last six shifts
    R2 : ST_OeeRow;
    R3 : ST_OeeRow;
    R4 : ST_OeeRow;
    R5 : ST_OeeRow;
    R6 : ST_OeeRow;
    UnitName : STRING(12);
    B1 : ST_Bar; // time by stop reason, the longest first
    B2 : ST_Bar;
    B3 : ST_Bar;
    B4 : ST_Bar;
    B5 : ST_Bar;
    B6 : ST_Bar;
    Stops : DINT;
    Mtbs : REAL; // min
    PlanText : STRING(64);
    H1 : ST_Hour;
    H2 : ST_Hour;
    H3 : ST_Hour;
    H4 : ST_Hour;
    H5 : ST_Hour;
    H6 : ST_Hour;
    H7 : ST_Hour;
    H8 : ST_Hour;
    aE : ARRAY[1..14] OF STRING(80); // the event log, the newest first
    E1 : STRING(80);
    E2 : STRING(80);
    E3 : STRING(80);
    E4 : STRING(80);
    E5 : STRING(80);
    E6 : STRING(80);
    E7 : STRING(80);
    E8 : STRING(80);
    E9 : STRING(80);
    E10 : STRING(80);
    E11 : STRING(80);
    E12 : STRING(80);
    E13 : STRING(80);
    E14 : STRING(80);
END_VAR
VAR
    aR : ARRAY[1..6] OF ST_OeeRow;
    aB : ARRAY[1..6] OF ST_Bar;
    aH : ARRAY[1..8] OF ST_Hour;
    rZero : ST_OeeRow;
    bZero : ST_Bar;
    aTm : ARRAY[0..32] OF DINT;
    nEvOld : DINT := -1;
END_VAR
VAR_TEMP // no client reaches these
    p : POINTER TO FB_OEE;
    i : INT;
    j : INT;
    nSh : INT;
    nBest : INT;
    nMax : DINT;
    n : DINT;
    rMax : REAL;
    nU : INT;
    nUn : INT;
    nW : INT;
END_VAR
n := Unit;
nUn := LIMIT(0, DINT_TO_INT(n), CFG.nMach);
IF nUn <> n THEN
    Unit := nUn;
END_IF
nU := SEL(nUn = 0, nUn, CFG.nMach + 1); // in a record the line stands behind the machines
p := ADR(Lin.OeeL);
UnitName := 'LINE';
IF nUn > 0 THEN
    p := ADR(Lin.Mach(nUn)^.Oee);
    UnitName := CFG.aMach[nUn].Name;
END_IF

// ---- the line
StateText := F_StateText(Lin.nState);
CASE Lin.nStep OF
    0: StepText := 'Off';
    1: StepText := 'Preparing: Reset to all';
    2:
        StepText := 'Starting, waits for ';
        nW := Lin.nWait;
        IF nW >= 1 AND nW <= CFG.nMach THEN
            StepText := CONCAT(StepText, CFG.aMach[nW].Name);
        END_IF
    3: StepText := 'Running';
    4: StepText := 'Run-out';
    5: StepText := 'Stopping all';
ELSE
    StepText := CONCAT(CONCAT('Changeover, ', DINT_TO_STRING(Lin.ChgPass / 600)), ' min');
END_CASE
CASE Lin.nWhy OF
    0: WhyText := '';
    1: WhyText := 'the emergency stop is pressed';
    2: WhyText := 'the line is not off';
    3: WhyText := 'a changeover is running';
    4: WhyText := 'a machine is not in Production';
    5: WhyText := 'a machine is Held, Aborted or changing';
    6: WhyText := 'the line does not run';
    7: WhyText := 'no machine is Aborted';
    8: WhyText := 'no such product';
    9: WhyText := 'the line must be off and every machine Stopped';
    10: WhyText := 'bottles on the line: start it and run it out first';
    11: WhyText := 'this product is set up already';
ELSE
    WhyText := 'no such command';
END_CASE
ProdName := CFG.aProd[LIMIT(1, Lin.Prod, CFG.nProd)].Name;
NextName := CFG.aProd[LIMIT(1, Lin.OpProd, CFG.nProd)].Name;
Clock := Lin.Sh.Stamp;
ShiftText := CONCAT(CONCAT(CONCAT('Shift ', INT_TO_STRING(Lin.Sh.nShift)), ', hour '), INT_TO_STRING(Lin.Sh.nHour));
PDText := '';
IF Lin.PD > 0 THEN
    PDText := F_ReasonText(Lin.PD);
END_IF
SrcFlow := SEL(Lin.SrcRun, 0, SEL(CFG.aProd[LIMIT(1, Lin.Prod, CFG.nProd)].Rate > 260.0, 2, 3));
FromOee(LineOee, Lin.OeeL);
LineOee.Name := 'LINE';
HourOee.A := Lin.OeeL.HA * 100.0;
HourOee.P := Lin.OeeL.HP * 100.0;
HourOee.Q := Lin.OeeL.HQ * 100.0;
HourOee.Oee := Lin.OeeL.HOee * 100.0;
HourOee.nTot := Lin.OeeL.Hr.nTot;
HourOee.nGood := Lin.OeeL.Hr.nGood;

// ---- the selected unit: this shift and the records
FromOee(U, p^);
U.Name := CONCAT(CONCAT(CONCAT('Now: day ', DINT_TO_STRING(Lin.Sh.ShiftDay)), ', shift '), INT_TO_STRING(Lin.Sh.nShift));
FOR i := 1 TO 6 DO
    aR[i] := rZero;
    nSh := Lin.aRec[i].Shift;
    IF nSh >= 1 AND nSh <= 3 THEN
        aR[i].Name := CONCAT(CONCAT(CONCAT('Day ', DINT_TO_STRING(Lin.aRec[i].Day)), ', shift '), INT_TO_STRING(nSh));
        aR[i].nTot := Lin.aRec[i].aM[nU].nTot;
        aR[i].nGood := Lin.aRec[i].aM[nU].nGood;
        aR[i].A := F_Num(Lin.aRec[i].aM[nU].A, 0.0) * 100.0;
        aR[i].P := F_Num(Lin.aRec[i].aM[nU].P, 0.0) * 100.0;
        aR[i].Q := F_Num(Lin.aRec[i].aM[nU].Q, 0.0) * 100.0;
        aR[i].Oee := F_Num(Lin.aRec[i].aM[nU].Oee, 0.0) * 100.0;
        aR[i].T1 := F_TopText(Lin.aRec[i].aM[nU].aTop[1]);
        aR[i].T2 := F_TopText(Lin.aRec[i].aM[nU].aTop[2]);
        aR[i].T3 := F_TopText(Lin.aRec[i].aM[nU].aTop[3]);
    END_IF
END_FOR
R1 := aR[1];
R2 := aR[2];
R3 := aR[3];
R4 := aR[4];
R5 := aR[5];
R6 := aR[6];

// ---- its Pareto chart; planned downtime is a line of its own, no loss
aTm := p^.Sh.aBy;
nMax := 0;
FOR i := 1 TO 6 DO
    aB[i] := bZero;
    nBest := -1;
    n := 0;
    FOR j := 0 TO 29 DO
        IF aTm[j] > n THEN
            n := aTm[j];
            nBest := j;
        END_IF
    END_FOR
    IF nBest >= 0 THEN
        nMax := MAX(nMax, n);
        aB[i].Name := F_ReasonText(nBest);
        aB[i].Txt := F_MinText(n);
        aB[i].Pct := DINT_TO_REAL(n) * 100.0 / DINT_TO_REAL(MAX(nMax, 1));
        aTm[nBest] := 0;
    END_IF
END_FOR
B1 := aB[1];
B2 := aB[2];
B3 := aB[3];
B4 := aB[4];
B5 := aB[5];
B6 := aB[6];
Stops := p^.Sh.nStops;
Mtbs := DINT_TO_REAL(p^.Sh.tRun) / 600.0 / DINT_TO_REAL(MAX(p^.Sh.nStops, 1));
PlanText := CONCAT(CONCAT('Planned downtime ', F_MinText(p^.Sh.aBy[30] + p^.Sh.aBy[31] + p^.Sh.aBy[32])), CONCAT(', in Execute ', F_MinText(p^.Sh.tRun)));

// ---- its hours
rMax := 1.0;
FOR i := 1 TO 8 DO
    aH[i].Name := CONCAT(F_Two((INT_TO_DINT(Lin.Sh.nShift) * 8 - 3 + i) MOD 24), 'h');
    aH[i].nGood := p^.aGood[i];
    aH[i].nTgt := LREAL_TO_DINT(MIN(F_NumL(p^.aTgt[i], 0.0), 1000000.0));
    rMax := MAX(rMax, DINT_TO_REAL(aH[i].nGood), DINT_TO_REAL(aH[i].nTgt));
END_FOR
FOR i := 1 TO 8 DO
    aH[i].PctGood := DINT_TO_REAL(MAX(aH[i].nGood, 0)) * 100.0 / rMax;
    aH[i].PctTgt := DINT_TO_REAL(MAX(aH[i].nTgt, 0)) * 100.0 / rMax;
END_FOR
H1 := aH[1];
H2 := aH[2];
H3 := aH[3];
H4 := aH[4];
H5 := aH[5];
H6 := aH[6];
H7 := aH[7];
H8 := aH[8];

// ---- the log, when there is something new
n := Lin.Evt.N;
IF n <> nEvOld THEN
    nEvOld := n;
    FOR i := 1 TO 14 DO
        aE[i] := '';
        IF n >= i AND n <= 2000000000 THEN
            aE[i] := F_EvtText(Lin.Evt.aE[(n - i) MOD 200], (Lin.Sh.Day - 1) * 864000 + Lin.Sh.Sod - Lin.MT);
        END_IF
    END_FOR
    E1 := aE[1];
    E2 := aE[2];
    E3 := aE[3];
    E4 := aE[4];
    E5 := aE[5];
    E6 := aE[6];
    E7 := aE[7];
    E8 := aE[8];
    E9 := aE[9];
    E10 := aE[10];
    E11 := aE[11];
    E12 := aE[12];
    E13 := aE[13];
    E14 := aE[14];
END_IF

METHOD PRIVATE FromOee
VAR_IN_OUT
    W : ST_OeeRow;
    O : FB_OEE;
END_VAR
W.nTot := O.Sh.nTot;
W.nGood := O.Sh.nGood;
W.A := O.A * 100.0;
W.P := O.P * 100.0;
W.Q := O.Q * 100.0;
W.Oee := O.Oee * 100.0;
W.T1 := F_TopText(O.aTop[1]);
W.T2 := F_TopText(O.aTop[2]);
W.T3 := F_TopText(O.aTop[3]);
END_METHOD
END_FUNCTION_BLOCK

FUNCTION F_MinText : STRING(16) // '12.3 min' from passes
VAR_INPUT
    t : DINT;
END_VAR
F_MinText := CONCAT(CONCAT(CONCAT(DINT_TO_STRING(t / 600), '.'), DINT_TO_STRING(t MOD 600 / 60)), ' min');
END_FUNCTION

FUNCTION F_TopText : STRING(48)
VAR_INPUT
    T : ST_Top;
END_VAR
F_TopText := '';
IF T.ID > 0 THEN
    F_TopText := CONCAT(CONCAT(F_ReasonText(T.ID), ' '), F_MinText(T.t));
END_IF
END_FUNCTION

FUNCTION F_EvtText : STRING(80)
VAR_INPUT
    E : ST_Evt;
    nOff : DINT; // passes from midnight of day 1 to the cold start
END_VAR
VAR
    sOut : STRING(80);
    t : DINT;
END_VAR
t := (E.MT + nOff) / 10;
sOut := CONCAT(CONCAT('day ', DINT_TO_STRING(t / 86400 + 1)), ' ');
sOut := CONCAT(CONCAT(CONCAT(sOut, F_Two(t / 3600 MOD 24)), ':'), CONCAT(CONCAT(F_Two(t / 60 MOD 60), ':'), F_Two(t MOD 60)));
sOut := CONCAT(sOut, '  ');
IF E.Src >= 1 AND E.Src <= CFG.nMach THEN
    sOut := CONCAT(sOut, CFG.aMach[E.Src].Name);
ELSE
    sOut := CONCAT(sOut, 'LINE');
END_IF
sOut := CONCAT(sOut, ': ');
CASE E.Code OF
    1: sOut := CONCAT(sOut, F_StateText(E.Val));
    2: sOut := CONCAT(CONCAT(CONCAT(sOut, 'command '), DINT_TO_STRING(E.Val / 10000)), CONCAT(' refused in ', F_StateText(E.Val / 100 MOD 100)));
    3: sOut := CONCAT(CONCAT(sOut, 'unit mode '), DINT_TO_STRING(E.Val));
    4: sOut := CONCAT(CONCAT(sOut, 'unit mode refused in '), F_StateText(E.Val MOD 100));
    5: sOut := CONCAT(CONCAT(sOut, 'step '), DINT_TO_STRING(E.Val));
    6: sOut := CONCAT(CONCAT(CONCAT(sOut, 'command '), DINT_TO_STRING(E.Val / 100)), ' refused');
    7: sOut := CONCAT(CONCAT(CONCAT(sOut, 'shift '), DINT_TO_STRING(E.Val)), ' closed');
    8: sOut := CONCAT(CONCAT(sOut, 'ALARM '), F_ReasonText(E.Val));
    9: sOut := CONCAT(CONCAT(sOut, 'warning '), F_ReasonText(E.Val));
    10: sOut := CONCAT(CONCAT(sOut, 'product '), DINT_TO_STRING(E.Val));
    11: sOut := CONCAT(sOut, SEL(E.Val = 1, 'source off', 'source on'));
END_CASE
F_EvtText := sOut;
END_FUNCTION
