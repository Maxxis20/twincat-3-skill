// Alarm numbers of a station: 1 to 11 the station, then eight for each pump (12 to 19, 20 to 27, 28 to 35), 36 the flow meter, 37 a number that is none
FUNCTION F_AlmPrio : INT
VAR_INPUT
    n : INT;
END_VAR
CASE n OF
    1, 2, 3, 4, 5: F_AlmPrio := 1;
    6, 7, 8, 9, 36, 37: F_AlmPrio := 2;
    10, 11: F_AlmPrio := 3;
ELSE
    F_AlmPrio := SEL((n - 12) MOD 8 <= 4, 3, 2);
END_CASE
END_FUNCTION

FUNCTION F_AlmText : STRING(60)
VAR_INPUT
    n : INT;
END_VAR
CASE n OF
    1: F_AlmText := 'Overflow to the receiving water';
    2: F_AlmText := 'High level';
    3: F_AlmText := 'High float lifted';
    4: F_AlmText := 'No pump available';
    5: F_AlmText := 'Mains failure without generator';
    6: F_AlmText := 'Level transmitter fault, float backup';
    7: F_AlmText := 'Mains failure, or no voltage at the pumps';
    8: F_AlmText := 'No communication';
    9: F_AlmText := 'Storm mode, all pumps';
    10: F_AlmText := 'Holding back, downstream station full';
    11: F_AlmText := 'Start limit of a pump reached';
    36: F_AlmText := 'Flow meter fault';
    37: F_AlmText := 'No number in a signal or set value, last one used';
ELSE
    CASE (n - 12) MOD 8 OF
        0: F_AlmText := 'Pump fault';
        1: F_AlmText := 'Blocked by rags';
        2: F_AlmText := 'Thermal lockout, 3 trips in 24 h';
        3: F_AlmText := 'Dry run, 3 times';
        4: F_AlmText := 'Capacity 25 % below its baseline';
        5: F_AlmText := 'Capacity 15 % below its baseline';
        6: F_AlmText := 'Seal leak';
        7: F_AlmText := 'Dry run, waits for the retry';
    END_CASE
END_CASE
END_FUNCTION

TYPE ST_AlmLine :
STRUCT
    Prio : INT; // 0 = empty line
    Act : BOOL;
    Unack : BOOL;
    Day : DINT;
    Time_ : STRING(8); // model time
    Tag : STRING(20);
    Text : STRING(60);
END_STRUCT
END_TYPE

// The alarm list of all stations: an alarm stays until it is gone and acknowledged. Not acknowledged first, then by priority, then the newest.
FUNCTION_BLOCK FB_ALMLIST
VAR_INPUT
    Tm : ST_Time;
    AckAll : BOOL; // operator pulse; the block clears it
END_VAR
VAR_OUTPUT
    nAct : INT;
    nUnack : INT;
    Flash : BOOL; // 1 Hz of the wall clock
    Line1 : ST_AlmLine; // single variables: the page cannot map array elements
    Line2 : ST_AlmLine;
    Line3 : ST_AlmLine;
    Line4 : ST_AlmLine;
    Line5 : ST_AlmLine;
    Line6 : ST_AlmLine;
    Line7 : ST_AlmLine;
    Line8 : ST_AlmLine;
    Line9 : ST_AlmLine;
    Line10 : ST_AlmLine;
    Line11 : ST_AlmLine;
    Line12 : ST_AlmLine;
END_VAR
VAR
    aAct : ARRAY[1..C.nStations, 1..37] OF BOOL;
    aUna : ARRAY[1..C.nStations, 1..37] OF BOOL;
    aDay : ARRAY[1..C.nStations, 1..37] OF DINT;
    aClk : ARRAY[1..C.nStations, 1..37] OF LREAL;
    aNo : ARRAY[1..C.nStations, 1..37] OF DINT; // running number
    aLine : ARRAY[1..12] OF ST_AlmLine;
    stNone : ST_AlmLine;
    nNo : DINT;
    nLast : DINT;
    nKey : DINT;
    nBest : DINT;
END_VAR
VAR_TEMP // no client reaches these
    i : INT;
    k : INT;
    n : INT;
    iB : INT;
    kB : INT;
    xAck : BOOL; // the button, cleared only when it was seen
END_VAR
xAck := AckAll;
IF xAck THEN
    AckAll := FALSE;
END_IF
Flash := TIME_TO_UDINT(TIME()) MOD 1000 < 500;
nAct := 0;
nUnack := 0;
FOR i := 1 TO C.nStations DO
    FOR k := 1 TO 37 DO
        aUna[i, k] := aUna[i, k] AND NOT xAck;
        F_FixL(ADR(aClk[i, k]), 0.0, 86401.0, 0.0);
        nAct := nAct + SEL(aAct[i, k], 0, 1);
        nUnack := nUnack + SEL(aUna[i, k], 0, 1);
    END_FOR
END_FOR
// the lines by a key: the smallest first; each line looks for the next key above the last one
nLast := -1;
FOR n := 1 TO 12 DO
    nBest := 2147483647;
    FOR i := 1 TO C.nStations DO
        FOR k := 1 TO 37 DO
            IF aAct[i, k] OR aUna[i, k] THEN
                nKey := (F_AlmPrio(k) + SEL(aUna[i, k], 3, 0)) * 100000000 + 90000000 - aNo[i, k];
                IF nKey > nLast AND nKey < nBest THEN
                    nBest := nKey;
                    iB := i;
                    kB := k;
                END_IF
            END_IF
        END_FOR
    END_FOR
    IF nBest = 2147483647 THEN
        aLine[n] := stNone;
    ELSE
        nLast := nBest;
        aLine[n].Prio := F_AlmPrio(kB);
        aLine[n].Act := aAct[iB, kB];
        aLine[n].Unack := aUna[iB, kB];
        aLine[n].Day := aDay[iB, kB];
        aLine[n].Time_ := F_Clock(aClk[iB, kB]);
        aLine[n].Tag := C.stations[iB].Name;
        IF kB >= 12 AND kB <= 35 THEN
            aLine[n].Tag := CONCAT(aLine[n].Tag, CONCAT(' Pump0', INT_TO_STRING((kB - 12) / 8 + 1)));
        END_IF
        aLine[n].Text := F_AlmText(kB);
    END_IF
END_FOR
Line1 := aLine[1];
Line2 := aLine[2];
Line3 := aLine[3];
Line4 := aLine[4];
Line5 := aLine[5];
Line6 := aLine[6];
Line7 := aLine[7];
Line8 := aLine[8];
Line9 := aLine[9];
Line10 := aLine[10];
Line11 := aLine[11];
Line12 := aLine[12];
// the alarms of one station; a new one gets the time
METHOD Report
VAR_INPUT
    nSt : INT;
    aIn : ARRAY[1..37] OF BOOL;
    Link : BOOL; // without the link the list keeps what it had; only alarm 8, no communication, is its own
END_VAR
VAR
    j : INT;
    x : BOOL;
END_VAR
FOR j := 1 TO 37 DO
    x := SEL(Link OR j = 8, aAct[nSt, j], aIn[j]);
    IF x AND NOT aAct[nSt, j] THEN
        nNo := nNo + 1;
        aNo[nSt, j] := nNo;
        aUna[nSt, j] := TRUE;
        aDay[nSt, j] := Tm.Day;
        aClk[nSt, j] := Tm.Clk;
    END_IF
    aAct[nSt, j] := x;
END_FOR
END_METHOD
END_FUNCTION_BLOCK

// hh:mm:ss from the seconds of the day
FUNCTION F_Clock : STRING(8)
VAR_INPUT
    sec : LREAL;
END_VAR
VAR
    n : DINT;
END_VAR
n := LREAL_TO_DINT(MAX(sec - 0.5, 0.0));
F_Clock := CONCAT(CONCAT(F_Two(n / 3600), ':'), CONCAT(CONCAT(F_Two(n / 60 MOD 60), ':'), F_Two(n MOD 60)));
END_FUNCTION

FUNCTION F_Two : STRING(2)
VAR_INPUT
    n : DINT;
END_VAR
F_Two := RIGHT(CONCAT('0', DINT_TO_STRING(n)), 2);
END_FUNCTION

// what a station sends
FUNCTION F_Tlm : ST_Tlm
VAR_IN_OUT
    Sta : FB_STATION;
END_VAR
VAR
    k : INT;
END_VAR
F_Tlm.Lvl := Sta.LIT.Pv;
F_Tlm.Flow := Sta.F.Flow;
F_Tlm.Press := Sta.F.Press;
F_Tlm.State := Sta.State;
F_Tlm.NRun := Sta.NRun;
F_Tlm.NFault := SEL(Sta.P1.Fault, 0, 1) + SEL(Sta.P2.Fault, 0, 1) + SEL(Sta.P3.Fault, 0, 1);
F_Tlm.High := Sta.aAlm[2] OR Sta.aAlm[3];
F_Tlm.M3Day := LREAL_TO_REAL(Sta.TotM3.Today);
F_Tlm.KwhDay := LREAL_TO_REAL(Sta.TotKwh.Today);
F_Tlm.LStop := Sta.stSet.LStop;
F_Tlm.LStart := Sta.LStart1Eff;
F_Tlm.LHigh := Sta.stSet.LHigh;
F_Tlm.Prio := 0;
FOR k := 1 TO 37 DO
    IF Sta.aAlm[k] AND (F_Tlm.Prio = 0 OR F_AlmPrio(k) < F_Tlm.Prio) THEN
        F_Tlm.Prio := F_AlmPrio(k);
    END_IF
END_FOR
END_FUNCTION
