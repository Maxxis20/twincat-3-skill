// The clock service of Windows and its time zone. Called once in a PLC cycle.
FUNCTION_BLOCK FB_TIMESVC
VAR_OUTPUT
    Utc : LREAL; // s since 1970
    Ok : BOOL;
    Tz : ST_TimeZoneInformation;
END_VAR
VAR
    fbLoc : FB_LocalSystemTime := (bEnable := TRUE, dwCycle := 5);
    fbTz : FB_GetTimeZoneInformation;
    fbUtc : FB_TzSpecificLocalTimeToSystemTime;
    xTz : BOOL;
END_VAR
fbLoc();
fbTz(bExecute := NOT xTz AND NOT fbTz.bExecute);
IF NOT fbTz.bBusy AND NOT fbTz.bError AND fbTz.tzInfo.standardName <> '' THEN
    xTz := TRUE;
    Tz := fbTz.tzInfo;
END_IF
Ok := xTz AND fbLoc.bValid;
IF Ok THEN
    fbUtc(in := fbLoc.systemTime, tzInfo := Tz);
    Utc := UDINT_TO_LREAL(DT_TO_UDINT(SYSTEMTIME_TO_DT(fbUtc.out)));
END_IF
END_FUNCTION_BLOCK

// Local time with daylight saving, from UTC and the time zone of Windows. Model = TRUE: UTC goes on with the model time, from where it is.
FUNCTION_BLOCK FB_CLOCK
VAR_INPUT
    Model : BOOL;
    TS : REAL;
    Fail : BOOL; // test: no time
END_VAR
VAR_IN_OUT
    Svc : FB_TIMESVC;
END_VAR
VAR_OUTPUT
    Utc : LREAL := 1772445600.0; // s since 1970; the start value is Monday 2 March 2026, 10:00
    Ok : BOOL;
    Loc : TIMESTRUCT; // wDayOfWeek 0 = Sunday
    nMin : INT; // minute of the day
    nDate : INT; // month x 100 + day
    Text : STRING(31);
END_VAR
VAR
    fbLoc : FB_SystemTimeToTzSpecificLocalTime;
    nOld : UDINT;
END_VAR
F_FixL(ADR(Utc), 0.0, 4.2E9, 1772445600.0);
IF Model THEN
    Utc := Utc + TS;
ELSIF Svc.Ok THEN
    Utc := Svc.Utc;
END_IF
Ok := Svc.Ok AND NOT Fail;
IF Ok AND LREAL_TO_UDINT(Utc) / 60 <> nOld THEN
    nOld := LREAL_TO_UDINT(Utc) / 60;
    fbLoc(in := DT_TO_SYSTEMTIME(UDINT_TO_DT(nOld * 60)), tzInfo := Svc.Tz);
    Loc := fbLoc.out;
    nMin := WORD_TO_INT(Loc.wHour) * 60 + WORD_TO_INT(Loc.wMinute);
    nDate := WORD_TO_INT(Loc.wMonth) * 100 + WORD_TO_INT(Loc.wDay);
    Text := CONCAT(MID('SunMonTueWedThuFriSat', 3, WORD_TO_INT(Loc.wDayOfWeek) * 3 + 1), CONCAT(' ', LEFT(SYSTEMTIME_TO_STRING(Loc), 16)));
END_IF
END_FUNCTION_BLOCK

// One day of the week: in use from On to Off. The same time twice, or Off before On: closed
TYPE ST_Day :
STRUCT
    OnH : INT;
    OnM : INT;
    OffH : INT;
    OffM : INT;
END_STRUCT
END_TYPE

// Closed from one day to another, both included; over the end of the year too. Zeros: no entry
TYPE ST_Holiday :
STRUCT
    D1 : INT;
    M1 : INT;
    D2 : INT;
    M2 : INT;
END_STRUCT
END_TYPE

// Written by the page; kept over a restart
TYPE ST_Week :
STRUCT
    Sun : ST_Day; // in the order of the week day of the clock
    Mon : ST_Day := (OnH := 7, OffH := 18);
    Tue : ST_Day := (OnH := 7, OffH := 18);
    Wed : ST_Day := (OnH := 7, OffH := 18);
    Thu : ST_Day := (OnH := 7, OffH := 18);
    Fri : ST_Day := (OnH := 7, OffH := 18);
    Sat : ST_Day;
    Hol1 : ST_Holiday := (D1 := 1, M1 := 1, D2 := 1, M2 := 1);
    Hol2 : ST_Holiday := (D1 := 1, M1 := 5, D2 := 1, M2 := 5);
    Hol3 : ST_Holiday := (D1 := 24, M1 := 12, D2 := 26, M2 := 12);
    Hol4 : ST_Holiday;
    Hol5 : ST_Holiday;
    Hol6 : ST_Holiday;
END_STRUCT
END_TYPE

FUNCTION F_DateOk : BOOL
VAR_INPUT
    nD : INT;
    nM : INT;
END_VAR
F_DateOk := FALSE;
CASE nM OF
    1, 3, 5, 7, 8, 10, 12: F_DateOk := nD >= 1 AND nD <= 31;
    4, 6, 9, 11: F_DateOk := nD >= 1 AND nD <= 30;
    2: F_DateOk := nD >= 1 AND nD <= 29;
END_CASE
END_FUNCTION

// Is an entry empty, or two dates that can be? The last day may be left out
FUNCTION F_HolOk : BOOL
VAR_INPUT
    X : ST_Holiday;
END_VAR
F_HolOk := X.M1 = 0 OR (F_DateOk(X.D1, X.M1) AND ((X.M2 = 0 AND X.D2 = 0) OR F_DateOk(X.D2, X.M2)));
END_FUNCTION

// Weekly schedule with holidays, in local time
FUNCTION_BLOCK FB_SCHED
VAR_INPUT
    nDay : INT; // 0 = Sunday
    nMin : INT; // minute of the day
    nDate : INT; // month x 100 + day
END_VAR
VAR_IN_OUT
    Week : ST_Week;
END_VAR
VAR_OUTPUT
    Q : BOOL; // in use
    Holiday : BOOL;
END_VAR
VAR_TEMP // no client reaches these: pointers and an index
    pD : POINTER TO ST_Day;
    pH : POINTER TO ST_Holiday;
    i : INT;
    nA : INT;
    nB : INT;
END_VAR
Holiday := FALSE;
pH := ADR(Week.Hol1);
FOR i := 0 TO 5 DO
    nA := pH[i].M1 * 100 + pH[i].D1;
    nB := pH[i].M2 * 100 + pH[i].D2;
    IF pH[i].M1 > 0 AND F_HolOk(pH[i]) THEN
        IF nB = 0 THEN // only the first day given
            nB := nA;
        END_IF
        Holiday := Holiday OR SEL(nA <= nB, nDate >= nA OR nDate <= nB, nDate >= nA AND nDate <= nB);
    END_IF
END_FOR
pD := ADR(Week.Sun);
i := LIMIT(0, nDay, 6);
nA := LIMIT(0, pD[i].OnH, 24) * 60 + LIMIT(0, pD[i].OnM, 59);
nB := LIMIT(0, pD[i].OffH, 24) * 60 + LIMIT(0, pD[i].OffM, 59);
Q := NOT Holiday AND nMin >= nA AND nMin < nB;
END_FUNCTION_BLOCK

// Average, lowest and highest of the good values. No good one: Has = FALSE, and the page shows no value
FUNCTION_BLOCK FB_AGG
VAR_OUTPUT
    Avg : REAL;
    Lo : REAL;
    Hi : REAL;
    n : INT;
    Has : BOOL;
END_VAR
VAR
    rSum : REAL;
    rLo : REAL;
    rHi : REAL;
    k : INT;
END_VAR
METHOD Put
VAR_INPUT
    V : REAL;
    Bad : BOOL;
END_VAR
IF NOT Bad THEN
    IF k = 0 THEN
        rLo := V;
        rHi := V;
        rSum := 0.0;
    END_IF
    rLo := MIN(rLo, V);
    rHi := MAX(rHi, V);
    rSum := rSum + V;
    k := k + 1;
END_IF
END_METHOD
METHOD Close
n := k;
Has := k > 0;
IF Has THEN
    Avg := rSum / INT_TO_REAL(k);
    Lo := rLo;
    Hi := rHi;
END_IF
k := 0;
END_METHOD
END_FUNCTION_BLOCK

// Duct pressure reset, trim and respond: every StepT the set value moves by one step at most. It stands still while the air handling unit is
// stopped, for FreezeT after its start, and while no damper counts.
FUNCTION_BLOCK FB_RESET
VAR_INPUT
    On : BOOL;
    Run : BOOL;
    MaxDmp : REAL; // the most open damper of the rooms that count, %
    AnyDmp : BOOL;
    Cfg : ST_FloorSet;
    TS : REAL;
END_VAR
VAR_OUTPUT
    Frozen : BOOL;
    LastStep : REAL; // Pa, what it really moved
END_VAR
VAR_OUTPUT PERSISTENT
    PSp : REAL := 80.0; // Pa
END_VAR
VAR
    fbRun : FB_DLY;
    fbStop : FB_DLY;
    xOn : BOOL; // the unit runs; one missing sample is no stop
    rT : LREAL; // s since the last step
    rOld : REAL;
    rKeep : REAL := -1.0; // PSp of the last pass; -1 = none since the start
END_VAR
F_Fix(ADR(rKeep), 0.0, 1000.0, Cfg.PDef);
F_Fix(ADR(PSp), 0.0, 1000.0, rKeep); // a client can write it: on from where it was
F_FixL(ADR(rT), 0.0, 1.0E5, 0.0);
F_Fix(ADR(LastStep), -1000.0, 1000.0, 0.0);
fbStop(X := NOT Run, DLY := 5.0, TS := TS);
xOn := Run OR (xOn AND NOT fbStop.Q);
fbRun(X := xOn, DLY := Cfg.FreezeT, TS := TS);
Frozen := NOT On OR NOT fbRun.Q OR NOT AnyDmp;
IF NOT On THEN
    PSp := Cfg.PDef;
END_IF
IF Frozen THEN
    rT := 0.0;
    LastStep := 0.0;
ELSIF Run THEN
    rT := rT + TS;
    IF rT >= Cfg.StepT - 0.0005 THEN
        rT := 0.0;
        LastStep := 0.0;
        IF MaxDmp > Cfg.BandHi THEN
            LastStep := Cfg.StepUp;
        ELSIF MaxDmp < Cfg.BandLo THEN
            LastStep := -Cfg.StepDn;
        END_IF
        rOld := PSp;
        PSp := LIMIT(Cfg.PLo, PSp + LastStep, MAX(Cfg.PHi, Cfg.PLo));
        LastStep := PSp - rOld;
    END_IF
END_IF
PSp := LIMIT(Cfg.PLo, PSp, MAX(Cfg.PHi, Cfg.PLo));
rKeep := PSp;
END_FUNCTION_BLOCK

TYPE ST_AlmLine :
STRUCT
    Used : BOOL;
    Act : BOOL;
    Unack : BOOL;
    Time_ : STRING(31);
    Tag : STRING(15);
    Text : STRING(39);
END_STRUCT
END_TYPE

// Alarms of a room, 0 to 7 as in FB_ROOM; row 0 of the list holds those of the floor itself
FUNCTION F_AlmText : STRING(39)
VAR_INPUT
    nRoom : INT;
    n : INT;
END_VAR
CASE SEL(nRoom = 0, 0, 10) + n OF
    0: F_AlmText := 'CO2 high';
    1: F_AlmText := 'Temperature off its set values';
    2: F_AlmText := 'Sensor fault';
    3: F_AlmText := 'Airflow off its set value';
    4: F_AlmText := 'Condensation risk, cooling shut';
    5: F_AlmText := 'Heating valve fault';
    6: F_AlmText := 'Cooling valve fault';
    7: F_AlmText := 'Input without a valid source';
    10: F_AlmText := 'Supply fan fault';
    11: F_AlmText := 'Air requested, unit does not run';
    12: F_AlmText := 'No valid clock';
ELSE
    F_AlmText := '';
END_CASE
END_FUNCTION

// The alarm list of the floor: a line stays until the alarm is gone and acknowledged. Not acknowledged first, then the newest.
FUNCTION_BLOCK FB_ALMLIST
VAR_INPUT
    Now : STRING(31);
END_VAR
VAR_OUTPUT
    nAct : INT;
    nUnack : INT;
    Line1 : ST_AlmLine; // single variables: the page cannot map elements of an array
    Line2 : ST_AlmLine;
    Line3 : ST_AlmLine;
    Line4 : ST_AlmLine;
    Line5 : ST_AlmLine;
    Line6 : ST_AlmLine;
END_VAR
VAR
    aAll : ARRAY[0..C.nRooms, 0..7] OF ST_AlmLine;
    aNo : ARRAY[0..C.nRooms, 0..7] OF UDINT;
    nNo : UDINT;
    stNone : ST_AlmLine;
END_VAR
// the states of one room, in every pass; xAck: they were acknowledged in this pass, which does not touch an alarm that comes in the same one
METHOD Put
VAR_INPUT
    nRoom : INT;
    sTag : STRING(15);
    nAlm : WORD;
    xAck : BOOL;
END_VAR
VAR
    k : INT;
    n : INT;
    xOn : BOOL;
END_VAR
nRoom := LIMIT(0, nRoom, C.nRooms);
IF nNo > 16#3FFFF0 THEN // a contact that chatters for weeks, or a client: all old ones become the oldest
    nNo := 1;
    FOR n := 0 TO C.nRooms DO
        FOR k := 0 TO 7 DO
            aNo[n, k] := 0;
        END_FOR
    END_FOR
END_IF
FOR k := 0 TO 7 DO
    xOn := (SHR(nAlm, k) AND 1) <> 0;
    aAll[nRoom, k].Unack := aAll[nRoom, k].Unack AND NOT xAck;
    IF xOn AND NOT aAll[nRoom, k].Act THEN
        nNo := nNo + 1;
        aNo[nRoom, k] := nNo;
        aAll[nRoom, k].Used := TRUE;
        aAll[nRoom, k].Unack := TRUE;
        aAll[nRoom, k].Time_ := Now;
        aAll[nRoom, k].Tag := sTag;
        aAll[nRoom, k].Text := F_AlmText(nRoom, k);
    END_IF
    aAll[nRoom, k].Act := xOn;
    aAll[nRoom, k].Used := xOn OR aAll[nRoom, k].Unack;
    IF aAll[nRoom, k].Used AND aAll[nRoom, k].Time_ = '' THEN // it came before the clock
        aAll[nRoom, k].Time_ := Now;
    END_IF
END_FOR
END_METHOD
// the lines for the page, once in a PLC cycle
METHOD Show
VAR
    i : INT;
    n : INT;
    k : INT;
    nBest : UDINT;
    nVal : UDINT;
    nRoom : INT;
    nBit : INT;
    nLast : UDINT;
    pLine : POINTER TO ST_AlmLine;
END_VAR
nAct := 0;
nUnack := 0;
FOR n := 0 TO C.nRooms DO
    FOR k := 0 TO 7 DO
        nAct := nAct + BOOL_TO_INT(aAll[n, k].Act);
        nUnack := nUnack + BOOL_TO_INT(aAll[n, k].Unack);
    END_FOR
END_FOR
pLine := ADR(Line1);
nLast := 16#FFFFFFFF;
FOR i := 0 TO 5 DO
    nBest := 0;
    FOR n := 0 TO C.nRooms DO
        FOR k := 0 TO 7 DO
            IF aAll[n, k].Used THEN
                nVal := LIMIT(1, aNo[n, k], 16#3FFFFF) * 256 + INT_TO_UDINT(n * 8 + k) + // no two alike, up to 31 rooms
                    SEL(aAll[n, k].Unack, 0, 16#40000000);
                IF nVal > nBest AND nVal < nLast THEN
                    nBest := nVal;
                    nRoom := n;
                    nBit := k;
                END_IF
            END_IF
        END_FOR
    END_FOR
    IF nBest > 0 THEN
        pLine[i] := aAll[nRoom, nBit];
        nLast := nBest;
    ELSE
        pLine[i] := stNone;
        nLast := 0;
    END_IF
END_FOR
END_METHOD
END_FUNCTION_BLOCK

// What the page shows of the floor
TYPE ST_FloorHmi :
STRUCT
    Sched : BOOL; // building in use
    Holiday : BOOL;
    AfterHours : BOOL; // rooms in use while the building is closed
    RunReq : BOOL;
    RunOnLeft : REAL; // s
    nRooms : INT;
    nOcc : INT;
    nAlm : INT; // rooms in alarm
    QSum : REAL; // l/s, measured
    nQ : INT; // rooms with a valid airflow
    QSpSum : REAL;
    MaxDmp : REAL;
    AnyDmp : BOOL;
    MaxTag : STRING(15); // whose damper that is
    nRogue : INT;
    Rogues : STRING(79);
    PSp : REAL := 80.0;
    TSet : REAL := 18.0; // checked: other blocks read this one, not Op
    P : REAL;
    TSup : REAL;
    Run : BOOL;
    Link : BOOL; // the air handling unit answers
    TSupOk : BOOL;
    POk : BOOL;
    Frozen : BOOL;
    LastStep : REAL;
    TimeText : STRING(31);
    ClockOk : BOOL;
    ParCut : BOOL; // as in ST_RoomHmi
END_STRUCT
END_TYPE

// The air handling unit as the floor sees it, over a link
TYPE ST_AhuIn :
STRUCT
    Run : ST_Bit;
    Fault : BOOL;
    TSup : ST_Val;
    PDuct : ST_Val;
END_STRUCT
END_TYPE

// What the rooms add up to: averages, requests, pressure reset, alarm list. FB_FLOOR (generated) calls Add for each room, then this block.
FUNCTION_BLOCK FB_SUM
VAR_INPUT
    Ahu : ST_AhuIn;
    AckAll : BOOL; // pulse; FB_FLOOR takes it and hands it to the rooms
    AckNow : BOOL; // it was pressed: this pass
    TS : REAL;
    WeekEd : ST_Week; // the page changes this copy
    WeekGet : BOOL := TRUE; // pulse: fill the copy; also after a start, the copy is not kept
    WeekSet : BOOL; // pulse: take the copy over, if every holiday in it can be
END_VAR
VAR_IN_OUT
    Clk : FB_CLOCK;
END_VAR
VAR_INPUT PERSISTENT
    Op : ST_FloorSet;
    Week : ST_Week;
    SchedOvr : INT; // 0 by the schedule, 1 in use, 2 closed
    ResetOn : BOOL := TRUE;
END_VAR
VAR_OUTPUT
    WeekBad : BOOL; // the copy was refused
    RunReq : BOOL; // to the air handling unit
    H : ST_FloorHmi;
    AggT : FB_AGG;
    AggC : FB_AGG;
    AggH : FB_AGG;
    PReset : FB_RESET;
    Alm : FB_ALMLIST;
END_VAR
VAR_OUTPUT PERSISTENT
    Sched : BOOL := TRUE; // the rooms read it before this block has run once
END_VAR
VAR PERSISTENT
    xLast : BOOL := TRUE; // what the week said when the clock was last valid
    rOn : LREAL; // s of run-on left
END_VAR
VAR
    fbOp : FB_GUARD;
    fbCut : FB_SHOW;
    fbSched : FB_SCHED;
    fbClk : FB_DLY;
    fbStart : FB_DLY;
    fbNoRun : FB_DLY; // a sample that is missing is no lost link
    nAcc : INT;
    nOcc : INT;
    nAlm : INT;
    nRog : INT;
    xAir : BOOL;
    xDmp : BOOL;
    rDmp : REAL;
    sDmp : STRING(15);
    sRog : STRING(79);
    rQ : REAL;
    rQSp : REAL;
    nQ : INT;
    nW : WORD;
    tOld : TIME;
END_VAR
VAR_TEMP // no client reaches these
    oOp : ST_FloorSet; // the settings as this pass uses them
    nOvrIn : INT;
    nOvr : INT;
    xAckAll : BOOL;
    xGet : BOOL;
    xSet : BOOL;
    stNew : ST_Week; // the week that is checked is the one that is taken over
END_VAR
// ---- schedule and run request
fbOp(pX := ADR(Op), nX := C.nFloor, pLim := ADR(C.floorLim), pUse := ADR(oOp));
xAckAll := AckNow; // FB_FLOOR has read the button and handed it to the rooms
F_FixL(ADR(rOn), 0.0, 1.0E5, LIMIT(0.0, F_Num(H.RunOnLeft, 0.0), 1.0E5));
F_Fix(ADR(H.P), -50.0, 2000.0, 0.0);
F_Fix(ADR(H.TSup), -10.0, 60.0, 0.0);
nOvrIn := SchedOvr;
nOvr := SEL(nOvrIn < 0 OR nOvrIn > 2, nOvrIn, 0);
IF nOvr <> nOvrIn THEN
    SchedOvr := nOvr;
END_IF
xGet := WeekGet;
IF xGet THEN
    WeekGet := FALSE;
    WeekEd := Week;
    WeekBad := FALSE;
END_IF
xSet := WeekSet;
IF xSet THEN
    WeekSet := FALSE;
    stNew := WeekEd;
    WeekBad := NOT (F_HolOk(stNew.Hol1) AND F_HolOk(stNew.Hol2) AND F_HolOk(stNew.Hol3) AND F_HolOk(stNew.Hol4) AND F_HolOk(stNew.Hol5) AND F_HolOk(stNew.Hol6));
    IF NOT WeekBad THEN
        Week := stNew;
    END_IF
END_IF
fbSched(nDay := WORD_TO_INT(Clk.Loc.wDayOfWeek), nMin := Clk.nMin, nDate := Clk.nDate, Week := Week);
fbClk(X := NOT Clk.Ok, DLY := 60.0, TS := TS);
IF Clk.Ok THEN
    xLast := fbSched.Q;
END_IF
Sched := xLast OR fbClk.Q; // no valid clock: as before for a minute, then in use, rather too much air than none
IF nOvr > 0 THEN
    Sched := nOvr = 1;
END_IF
IF xAir THEN
    rOn := oOp.RunOn;
ELSE
    rOn := LIMIT(0.0, rOn - TS, oOp.RunOn);
END_IF
RunReq := Sched OR xAir OR rOn > 0.0;

// ---- averages and pressure reset
AggT.Close();
AggC.Close();
AggH.Close();
H.Link := Ahu.Run.Ok; // a lost pressure signal is no unit that does not answer
H.TSupOk := F_Good(Ahu.TSup, -10.0, 60.0);
H.POk := F_Good(Ahu.PDuct, -50.0, 2000.0);
H.Run := Ahu.Run.Ok AND Ahu.Run.Val;
PReset(On := ResetOn, Run := H.Run AND H.POk, MaxDmp := rDmp, AnyDmp := xDmp, Cfg := oOp, TS := TS);

// ---- alarms of the floor itself
fbNoRun(X := NOT Ahu.Run.Ok, DLY := 5.0, TS := TS);
fbStart(X := RunReq AND NOT fbNoRun.Q AND NOT H.Run, // no answer is not a stopped unit: the rooms report the missing input
    DLY := 120.0, TS := TS);
nW := 0;
nW.0 := Ahu.Fault;
nW.1 := fbStart.Q;
nW.2 := fbClk.Q;
Alm.Now := Clk.Text;
IF NOT Clk.Ok AND Clk.Text <> '' THEN
    Alm.Now := 'no valid clock';
END_IF
Alm.Put(nRoom := 0, sTag := 'Floor', nAlm := nW, xAck := xAckAll);
IF TIME() <> tOld THEN
    tOld := TIME();
    Alm.Show();
END_IF

// ---- for the page
H.Sched := Sched;
H.Holiday := fbSched.Holiday;
H.AfterHours := xAir AND NOT Sched;
H.RunReq := RunReq;
H.RunOnLeft := LREAL_TO_REAL(rOn);
H.nRooms := nAcc;
H.nOcc := nOcc;
H.nAlm := nAlm;
H.QSum := rQ;
H.nQ := nQ;
H.QSpSum := rQSp;
H.MaxDmp := rDmp;
H.AnyDmp := xDmp;
H.MaxTag := sDmp;
H.nRogue := nRog;
H.Rogues := sRog;
H.PSp := PReset.PSp;
H.TSet := oOp.TSet;
IF H.POk THEN
    H.P := F_Num(Ahu.PDuct.Val, H.P);
END_IF
IF H.TSupOk THEN
    H.TSup := F_Num(Ahu.TSup.Val, H.TSup);
END_IF
H.Frozen := PReset.Frozen;
H.LastStep := PReset.LastStep;
H.TimeText := Clk.Text;
H.ClockOk := Clk.Ok;
fbCut(X := fbOp.Cut, TS := TS);
H.ParCut := fbCut.Q;
// before the rooms of a pass
METHOD Clear
nAcc := 0;
nOcc := 0;
nAlm := 0;
nRog := 0;
xAir := FALSE;
xDmp := FALSE;
rDmp := 0.0;
sDmp := '';
sRog := '';
rQ := 0.0;
nQ := 0;
rQSp := 0.0;
END_METHOD
METHOD Add_
VAR_INPUT
    sTag : STRING(15);
END_VAR
VAR_IN_OUT
    Rm : ST_RoomHmi;
END_VAR
nAcc := nAcc + 1;
AggT.Put(V := Rm.T, Bad := Rm.TBad);
AggC.Put(V := Rm.CO2, Bad := Rm.CO2Bad);
AggH.Put(V := Rm.RH, Bad := Rm.RHBad);
IF Rm.Mode = 1 THEN
    nOcc := nOcc + 1;
    xAir := TRUE;
END_IF
IF Rm.nAlm > 0 THEN
    nAlm := nAlm + 1;
END_IF
IF Rm.QOk THEN
    rQ := rQ + Rm.Q;
    nQ := nQ + 1;
END_IF
rQSp := rQSp + Rm.QSp;
IF Rm.Rogue THEN
    nRog := nRog + 1;
    IF nRog <= 4 OR LEN(sRog) + LEN(sTag) < 75 THEN
        sRog := CONCAT(sRog, CONCAT(sTag, ' '));
    END_IF
ELSIF Rm.DamperOk THEN
    xDmp := TRUE;
    IF Rm.Damper >= rDmp THEN
        rDmp := Rm.Damper;
        sDmp := sTag;
    END_IF
END_IF
Alm.Put(nRoom := nAcc, sTag := sTag, nAlm := Rm.AlmW, xAck := Rm.Acked);
END_METHOD
END_FUNCTION_BLOCK
