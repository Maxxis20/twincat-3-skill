// Seconds since the last call, at most 0.5 (the largest step of the plant model)
FUNCTION_BLOCK FB_CLOCK
VAR_OUTPUT
    TS : REAL;
END_VAR
VAR
    tNow : TIME;
    tOld : TIME;
    xInit : BOOL;
END_VAR
tNow := TIME();
TS := SEL(xInit, 0.0, MIN(TIME_TO_REAL(tNow - tOld) / 1000.0, 0.5));
tOld := tNow;
xInit := TRUE;
END_FUNCTION_BLOCK

// Plant model: tank T01 (0.5 m2, 2.0 m), feed pump P01 (4.0 l/s), outlet valve XV01 (stem 8 s) and control valve FCV01 (10 %/s)
// in series. dh/dt = (Qin - Qout) / 1000 / 0.5;  Qout = 8.0 x FCV x XV x sqrt(h / 2.0).
FUNCTION_BLOCK FB_TANK
VAR_INPUT
    PumpQ : BOOL; // contactor of P01
    XvQ : BOOL; // solenoid of XV01, energised = open
    FcvCmd : REAL; // %
    Supply : BOOL := TRUE;
    HkFbBlk : BOOL; // hooks: running feedback blocked
    HkFbStk : BOOL; // running feedback stuck at 1
    HkOvl : BOOL; // overload relay tripped
    HkXvStk : BOOL; // XV01 stuck
    HkLshh : BOOL; // LSHH01 trips
    HkWire : BOOL; // LT01 wire break
    TS : REAL;
END_VAR
VAR_OUTPUT
    RunFb : BOOL;
    OvlOk : BOOL := TRUE;
    Zso : BOOL;
    Zsc : BOOL := TRUE;
    LtMa : REAL := 4.0;
    LshhOk : BOOL := TRUE; // level below 95 %
    LvlPct : REAL;
    Qin : REAL; // l/s
    Qout : REAL;
    XvPos : REAL; // %
    FcvPos : REAL;
    PumpOn : BOOL;
END_VAR
VAR
    Lvl : LREAL; // m
    rT : REAL;
    xQ : BOOL;
    xRun : BOOL;
END_VAR
VAR_TEMP
    rCmd : REAL;
END_VAR
// what the model remembers, a client can have written: the README does it with Lvl
IF NOT F_IsNum(rT) THEN
    rT := 0.0;
END_IF
IF NOT F_IsNum(XvPos) THEN
    XvPos := 0.0;
END_IF
IF NOT F_IsNum(FcvPos) THEN
    FcvPos := 0.0;
END_IF
IF NOT F_IsNumL(Lvl) THEN
    Lvl := 1.0;
END_IF
rT := MAX(rT, 0.0);
FcvPos := LIMIT(0.0, FcvPos, 100.0);
Lvl := LIMIT(0.0, Lvl, 2.0);
// the pump turns 1.0 s after its contactor, both ways
IF PumpQ <> xQ THEN
    xQ := PumpQ;
    rT := 0.0;
END_IF
rT := MIN(rT + TS, 10.0);
IF rT >= 0.999 THEN
    xRun := xQ;
END_IF
PumpOn := xRun AND NOT HkOvl;
RunFb := (PumpOn AND NOT HkFbBlk) OR HkFbStk;
OvlOk := NOT HkOvl;
IF NOT HkXvStk THEN
    XvPos := LIMIT(0.0, XvPos + SEL(XvQ, -12.5, 12.5) * TS, 100.0);
END_IF
Zso := XvPos > 95.0;
Zsc := XvPos < 5.0;
rCmd := FcvCmd;
IF NOT F_IsNum(rCmd) THEN
    rCmd := FcvPos;
END_IF
FcvPos := LIMIT(FcvPos - 10.0 * TS, LIMIT(0.0, rCmd, 100.0), FcvPos + 10.0 * TS);
Qin := SEL(PumpOn AND Supply, 0.0, 4.0);
Qout := 8.0 * FcvPos / 100.0 * XvPos / 100.0 * LREAL_TO_REAL(SQRT(MAX(Lvl, 0.0) / 2.0));
Lvl := LIMIT(0.0, Lvl + (Qin - Qout) / 500.0 * TS, 2.0);
LvlPct := LREAL_TO_REAL(Lvl * 50.0);
LtMa := SEL(HkWire, 4.0 + 8.0 * LREAL_TO_REAL(Lvl), 0.0);
LshhOk := Lvl < 1.9 AND NOT HkLshh;
END_FUNCTION_BLOCK

// One line of the alarm list
TYPE ST_Alarm :
STRUCT
    Tag : STRING(12);
    Text : STRING(60);
    Prio : INT; // 1 high, 2 medium, 3 low; 0 = empty line
    Act : BOOL; // FALSE: gone, but nobody has acknowledged it yet
    Unack : BOOL;
END_STRUCT
END_TYPE

// The alarm list of the page. Report() for every alarm in every pass, then the call sorts: not acknowledged first, then priority.
// An alarm stays in the list while it is active or not acknowledged. The blocks acknowledge by device: Unack is the one of the device.
FUNCTION_BLOCK FB_ALARMS
VAR_OUTPUT
    nCount : INT; // alarms in the list
    nAct : INT; // of these active
    nUnack : INT;
    Flash : BOOL; // 1 Hz, for what is not acknowledged
    nPrio : INT; // the highest priority in the list, 0 = none
    aLine : ARRAY[1..6] OF ST_Alarm;
    Line1 : ST_Alarm; // the same for the page, whose symbols are mapped without array elements
    Line2 : ST_Alarm;
    Line3 : ST_Alarm;
    Line4 : ST_Alarm;
    Line5 : ST_Alarm;
END_VAR
VAR
    aAll : ARRAY[1..64] OF ST_Alarm; // the place is the number of the alarm
    stNone : ST_Alarm;
END_VAR
VAR_TEMP // counters and array indexes: no client reaches them
    i : INT;
    k : INT;
    nKey : INT;
    nC : INT;
    nA : INT;
    nU : INT;
    nP : INT;
    stA : ST_Alarm;
END_VAR
k := 0;
nC := 0;
nA := 0;
nU := 0;
nP := 0;
Flash := TIME_TO_UDINT(TIME()) MOD 1000 < 500;
FOR nKey := 1 TO 6 DO // 1..3 not acknowledged by priority, 4..6 acknowledged
    FOR i := 1 TO 64 DO
        stA := aAll[i];
        IF stA.Prio > 0 AND stA.Prio + SEL(stA.Unack, 3, 0) = nKey THEN
            nC := nC + 1;
            nA := nA + SEL(stA.Act, 0, 1);
            nU := nU + SEL(stA.Unack, 0, 1);
            IF nP = 0 OR stA.Prio < nP THEN
                nP := stA.Prio;
            END_IF
            IF k < 6 THEN
                k := k + 1;
                aLine[k] := stA;
            END_IF
        END_IF
    END_FOR
END_FOR
FOR i := k + 1 TO 6 DO
    aLine[i] := stNone;
END_FOR
nCount := nC;
nAct := nA;
nUnack := nU;
nPrio := nP;
Line1 := aLine[1];
Line2 := aLine[2];
Line3 := aLine[3];
Line4 := aLine[4];
Line5 := aLine[5];
METHOD Report
VAR_INPUT
    No : INT; // its own number, 1 to 64: gen.py counts them
    Act : BOOL;
    Unack : BOOL; // of the device
    Prio : INT;
    Tag : STRING(12);
    Text : STRING(60);
END_VAR
IF No >= 1 AND No <= 64 THEN
    IF Act THEN
        aAll[No].Tag := Tag;
        aAll[No].Text := Text;
        aAll[No].Prio := Prio;
    ELSIF NOT Unack THEN
        aAll[No].Prio := 0;
    END_IF
    aAll[No].Act := Act;
    aAll[No].Unack := Unack;
END_IF
END_METHOD
END_FUNCTION_BLOCK

// FALSE for NaN, infinity and everything from 2^40 on, by the bits. What a program takes from an output pin of a block, a client can have written there
FUNCTION F_IsNum : BOOL
VAR_INPUT
    X : REAL;
END_VAR
VAR
    pBits : POINTER TO DWORD;
END_VAR
pBits := ADR(X);
F_IsNum := (pBits^ AND 16#7F800000) < 16#53800000;
END_FUNCTION

FUNCTION F_IsNumL : BOOL
VAR_INPUT
    X : LREAL;
END_VAR
VAR
    pBits : POINTER TO DWORD; // the upper half
END_VAR
pBits := ADR(X) + 4;
F_IsNumL := (pBits^ AND 16#7FF00000) < 16#42700000;
END_FUNCTION

FUNCTION F_MotorFault : STRING(60)
VAR_INPUT
    Code : INT;
END_VAR
CASE Code OF
    1: F_MotorFault := 'No feedback after start';
    2: F_MotorFault := 'Feedback still there after stop';
    3: F_MotorFault := 'Feedback lost while running';
    4: F_MotorFault := 'Overload relay';
ELSE
    F_MotorFault := '';
END_CASE
END_FUNCTION

FUNCTION F_ValveFault : STRING(60)
VAR_INPUT
    Code : INT;
END_VAR
CASE Code OF
    1: F_ValveFault := 'Did not open';
    2: F_ValveFault := 'Did not close';
    3: F_ValveFault := 'Both limit switches';
    4: F_ValveFault := 'Left its end position';
ELSE
    F_ValveFault := '';
END_CASE
END_FUNCTION
