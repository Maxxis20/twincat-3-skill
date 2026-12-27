// Float backup, started by the high float alone (in a real station a relay circuit beside the PLC). High float: one pump, a second
// if the high float is still lifted after 120 s; the low float stops everything and wins over a high float that hangs: then the next run
// waits for the rest time of the pumps, or they would start and stop at the low float without end. A transmitter
// that is believed, and that saw this high level too, also ends the backup at the stop level: a low float that never comes down would let the
// pumps run dry. Without a transmitter the first dry run ends it, before the other pumps follow.
FUNCTION_BLOCK FB_FLOATBK
VAR_INPUT
    HiFloat : BOOL;
    LoFloat : BOOL;
    Lvl : REAL;
    LvlOk : BOOL; // the transmitter can be believed
    LStop : REAL;
    Dry : BOOL; // a pump was stopped by a dry run in the last pass
    TS : REAL;
END_VAR
VAR_OUTPUT
    Act : BOOL;
    Cnt : INT; // pumps wanted, at 100 %
END_VAR
VAR
    xTrue : BOOL; // the transmitter saw the high level of this backup as well
    fbSecond : FB_DLY;
    xSecond : BOOL;
    fbWait : FB_DLY;
    xLow : BOOL; // the low float came down while the high float was still lifted
END_VAR
xLow := (xLow OR NOT LoFloat) AND HiFloat;
fbWait(X := xLow AND LoFloat, DLY := C.min_rest, TS := TS);
xLow := xLow AND NOT fbWait.Q;
Act := (Act OR (HiFloat AND NOT xLow)) AND LoFloat;
xTrue := Act AND LvlOk AND (xTrue OR Lvl >= C.lt_contra_level);
Act := Act AND (HiFloat OR NOT (Dry OR (xTrue AND Lvl <= LStop)));
fbSecond(X := Act AND HiFloat, DLY := C.float_backup_t2, TS := TS);
xSecond := Act AND (xSecond OR fbSecond.Q);
Cnt := SEL(Act, 0, SEL(xSecond, 1, 2));
END_FUNCTION_BLOCK

// Can the level transmitter be believed? Code 1 bad signal for 10 s, gone 60 s after it is good again; 2 frozen, which means: the
// pumped flow changed and the level did not for 10 min after it (a level that stands still at a steady flow is normal: inflow = pumped flow); 3 high float lifted
// while it reads low; 4 low float down while it reads above the stop level. 2, 3 and 4 stay until the operator resets.
FUNCTION_BLOCK FB_LTCHECK
VAR_INPUT
    Lvl : REAL;
    Bad : BOOL;
    HiFloat : BOOL;
    LoFloat : BOOL;
    OvfSens : BOOL; // the weir holds the level still: no frozen check
    FullRun : BOOL; // a pump runs at full speed
    Flow : REAL; // l/s
    FlowBad : BOOL; // the meter cannot be believed: its change says nothing about the level, no frozen check
    LStop : REAL;
    Rst : BOOL;
    TS : REAL;
END_VAR
VAR_OUTPUT
    Fault : BOOL;
    Code : INT;
END_VAR
VAR PERSISTENT
    xL2 : BOOL;
    xL3 : BOOL;
    xL4 : BOOL;
END_VAR
VAR
    fbBad : FB_DLY;
    fbGood : FB_DLY;
    fbFrz : FB_DLY;
    fbHi : FB_DLY;
    fbLo : FB_DLY;
    xL1 : BOOL;
    rRef : REAL;
    xMoved : BOOL;
    rFlw : REAL; // flow, 10 s filter
    rMin : REAL; // since the level last moved
    rMax : REAL;
END_VAR
F_Fix(ADR(rFlw), -1.0E5, 1.0E5, Flow); // memory that is no number
F_Fix(ADR(rRef), -100.0, 100.0, Lvl);
F_Fix(ADR(rMin), -1.0E5, 1.0E5, rFlw);
F_Fix(ADR(rMax), -1.0E5, 1.0E5, rFlw);
fbBad(X := Bad, DLY := C.alm_lt_delay, TS := TS);
fbGood(X := NOT Bad, DLY := 60.0, TS := TS);
xL1 := (xL1 AND NOT fbGood.Q) OR fbBad.Q;
rFlw := SEL(FlowBad, rFlw + (Flow - rFlw) * TS / (10.0 + TS), Flow);
xMoved := ABS(Lvl - rRef) >= C.lt_frozen_m OR NOT FullRun OR Bad OR OvfSens OR FlowBad;
IF xMoved THEN
    rRef := Lvl;
    rMin := rFlw;
    rMax := rFlw;
END_IF
rMin := MIN(rMin, rFlw);
rMax := MAX(rMax, rFlw);
fbFrz(X := NOT xMoved AND NOT Rst AND rMax - rMin > 0.1 * rMax, DLY := C.lt_frozen_time, TS := TS);
fbHi(X := HiFloat AND Lvl < C.lt_contra_level AND NOT Bad AND NOT Rst, DLY := 2.0, TS := TS); // 2 s: splash
fbLo(X := NOT LoFloat AND Lvl > LStop AND NOT Bad AND NOT Rst, DLY := 2.0, TS := TS);
xL2 := (xL2 AND NOT Rst) OR fbFrz.Q;
xL3 := (xL3 AND NOT Rst) OR fbHi.Q;
xL4 := (xL4 AND NOT Rst) OR fbLo.Q;
Code := 0;
IF xL1 THEN
    Code := 1;
ELSIF xL2 THEN
    Code := 2;
ELSIF xL3 THEN
    Code := 3;
ELSIF xL4 THEN
    Code := 4;
END_IF
Fault := Code > 0;
END_FUNCTION_BLOCK

// Can the flow meter be believed? No: its status is bad; or a pump runs at full speed with a flow like that of a blocked one, and the well falls
// faster than that flow, or the pressure in the main shows a flow for 10 s that the meter does not. The pressure decides where the well stands
// still because the inflow is that of the pump. Good again: status good and a normal flow for 30 s, or a reset.
FUNCTION_BLOCK FB_FLOWCHECK
VAR_INPUT
    Flow : REAL; // l/s
    QPress : REAL; // l/s, worked out from the pressure; 0 = not known
    StatOk : BOOL;
    FullRun : BOOL;
    Lvl : REAL;
    LvlOk : BOOL;
    QNom : REAL;
    Area : REAL;
    Rst : BOOL;
    TS : REAL;
END_VAR
VAR_OUTPUT
    Fault : BOOL;
END_VAR
VAR
    fbGood : FB_DLY;
    fbOdd : FB_DLY;
    xLow : BOOL;
    xSeen : BOOL;
    rT : REAL;
    rL0 : REAL;
    rQMax : REAL;
END_VAR
IF F_Fix(ADR(rT), 0.0, 1.0E6, 0.0) OR F_Fix(ADR(rL0), -100.0, 100.0, Lvl) OR F_Fix(ADR(rQMax), 0.0, 1.0E5, 0.0) THEN // spoiled: a new window
    rT := 0.0;
    rL0 := Lvl;
    rQMax := MAX(Flow, 0.0);
END_IF
xLow := FullRun AND LvlOk AND Flow < C.rag_flow_rel / 100.0 * QNom;
IF NOT xLow OR rT >= C.rag_time - 10.0 THEN // windows of 20 s: the verdict comes before that of the blockage
    IF xLow AND (rL0 - Lvl) * Area * 1000.0 / MAX(rT, 0.1) > rQMax + 0.15 * QNom THEN
        xSeen := TRUE;
    END_IF
    rT := 0.0;
    rL0 := Lvl;
    rQMax := 0.0;
END_IF
rT := rT + TS;
rQMax := MAX(rQMax, Flow);
fbOdd(X := FullRun AND Flow < C.rag_flow_rel / 100.0 * QNom AND QPress > Flow + 0.25 * QNom, DLY := 10.0, TS := TS);
xSeen := xSeen OR fbOdd.Q;
fbGood(X := FullRun AND Flow >= C.rag_flow_rel / 100.0 * QNom, DLY := 30.0, TS := TS);
xSeen := xSeen AND NOT Rst AND NOT fbGood.Q;
Fault := xSeen OR NOT StatOk;
END_FUNCTION_BLOCK

// Slope of the level over 120 s (60 samples, least squares) and the inflow from it: flow meter + area x slope. The least-squares slope is a
// mean of the slopes between the samples with parabolic weights; the flow is averaged with the same weights and filtered like the level, or
// every start and stop of a pump inside the window would show as an inflow that is not there.
FUNCTION_BLOCK FB_INFLOW
VAR_INPUT
    Lvl : REAL;
    Flow : REAL;
    Valid : BOOL; // the level can be believed; if not, the window starts again
    Area : REAL;
    FiltT : REAL; // s, filter of the level
    TS : REAL;
END_VAR
VAR_OUTPUT
    Ok : BOOL;
    Slope : LREAL; // m/s
    QIn : REAL; // l/s
END_VAR
VAR
    aL : ARRAY[0..59] OF REAL;
    aF : ARRAY[0..59] OF REAL;
    nNew : INT; // place of the newest sample
    n : INT;
    rT : LREAL;
    rXY : LREAL;
    rSum : LREAL;
    rFlt : LREAL; // flow after the filter
    rAcc : LREAL; // its integral since the last sample
END_VAR
VAR_TEMP // no client reaches these
    k : INT;
    j : INT;
END_VAR
F_FixL(ADR(rT), 0.0, 10.0, 0.0); // memory that is no number
F_FixL(ADR(rFlt), -1.0E5, 1.0E5, Flow);
F_FixL(ADR(rAcc), -1.0E6, 1.0E6, rFlt * rT);
F_FixL(ADR(Slope), -100.0, 100.0, 0.0);
F_Fix(ADR(QIn), -1.0E6, 1.0E6, Flow);
nNew := LIMIT(0, nNew, 59); // an index: outside its range it would stop the PLC
n := LIMIT(0, n, 60);
rT := rT + TS;
rFlt := rFlt + (Flow - rFlt) * TS / (MAX(FiltT, 0.0) + TS);
rAcc := rAcc + rFlt * TS;
IF NOT Valid THEN
    n := 0;
ELSIF rT >= 1.9999 THEN
    rT := rT - 2.0;
    nNew := (nNew + 1) MOD 60;
    aL[nNew] := Lvl;
    aF[nNew] := LREAL_TO_REAL(rAcc / 2.0); // mean flow between the last sample and this one
    rAcc := 0.0;
    n := MIN(n + 1, 60);
    IF n = 60 THEN
        rXY := 0.0;
        rSum := 0.0;
        FOR k := 0 TO 59 DO // k = 0 is the oldest; time from the middle of the window is 2 k - 59 s, the sum of its squares 71980
            j := (nNew + 1 + k) MOD 60;
            F_Fix(ADR(aL[j]), -100.0, 100.0, SEL(k > 0, Lvl, aL[(j + 59) MOD 60])); // spoiled: the sample before it
            F_Fix(ADR(aF[j]), -1.0E5, 1.0E5, SEL(k > 0, Flow, aF[(j + 59) MOD 60]));
            rXY := rXY + (2 * k - 59) * (aL[j] - Lvl);
            rSum := rSum + k * (60 - k) * aF[j]; // the sum of k (60 - k) is 35990
        END_FOR
        Slope := rXY / 71980.0;
        QIn := LREAL_TO_REAL(rSum / 35990.0 + Area * Slope * 1000.0);
    END_IF
END_IF
rT := MIN(rT, 2.0);
Ok := Valid AND n = 60;
IF NOT Ok THEN
    Slope := 0.0;
    QIn := Flow;
END_IF
END_FUNCTION_BLOCK

// Capacity of a pump: the flow meter's mean from 15 to 60 s after a start, alone and at 100 % speed. A second pump or a lower speed spoils
// it. Beside it the same from the well, as a check of the meter: area x fall + the inflow estimated before the start, after 120 s with every pump
// off. That one is right only while the inflow is steady, so not below another station, whose pumps switch in the meantime.
FUNCTION_BLOCK FB_CAPMEAS
VAR_INPUT
    Lvl : REAL;
    Flow : REAL;
    Ok : BOOL; // the inflow estimate is good
    QIn : REAL;
    Area : REAL;
    nRun : INT; // pumps that run or clean
    nPump : INT; // the only one that runs, else 0
    FullSpd : BOOL; // it runs at full speed
    TS : REAL;
END_VAR
VAR_OUTPUT
    Stb : INT; // number of the pump whose new value is in Val, for one pass
    Val : REAL; // l/s, meter
    Vol : REAL; // l/s, from the well; 0 = this start did not allow it
    P : INT; // being measured now
END_VAR
VAR
    rOff : LREAL := 1000.0;
    rT : LREAL;
    rQ0 : REAL;
    rL0 : REAL;
    nRunOld : INT;
    n : LREAL;
    sX : LREAL;
    sY : LREAL;
    sXX : LREAL;
    sXY : LREAL;
    x : LREAL;
    sF : LREAL;
    xVol : BOOL;
END_VAR
Stb := 0;
F_FixL(ADR(rOff), 0.0, 1001.0, 0.0);
F_Fix(ADR(Val), 0.0, 1.0E6, 0.0);
F_Fix(ADR(Vol), -1.0E6, 1.0E6, 0.0);
IF F_FixL(ADR(rT), 0.0, 1.0E6, 0.0) OR F_FixL(ADR(n), 0.0, 1.0E6, 0.0) OR F_FixL(ADR(sX), -1.0E9, 1.0E9, 0.0) OR F_FixL(ADR(sY), -1.0E9, 1.0E9, 0.0) OR F_FixL(ADR(sXX), 0.0, 1.0E9, 0.0)
    OR F_FixL(ADR(sXY), -1.0E9, 1.0E9, 0.0) OR F_FixL(ADR(sF), -1.0E9, 1.0E9, 0.0) OR F_Fix(ADR(rQ0), -1.0E6, 1.0E6, 0.0) OR F_Fix(ADR(rL0), -100.0, 100.0, 0.0) THEN
    P := 0; // spoiled: this measurement is given up, the next start gives a new one
END_IF
IF nRun > 0 AND nRunOld = 0 AND nPump > 0 THEN
    P := nPump;
    xVol := rOff >= 120.0 AND Ok;
    sF := 0.0;
    rT := 0.0;
    rQ0 := QIn;
    n := 0.0;
    sX := 0.0;
    sY := 0.0;
    sXX := 0.0;
    sXY := 0.0;
ELSIF P > 0 THEN
    rT := rT + TS;
    IF nPump <> P OR nRun <> 1 OR (rT >= C.cap_win_start AND NOT FullSpd) THEN
        P := 0;
    ELSIF rT >= C.cap_win_start THEN
        IF n = 0.0 THEN
            rL0 := Lvl;
        END_IF
        x := rT - 37.5;
        n := n + 1.0;
        sF := sF + Flow;
        sX := sX + x;
        sY := sY + (Lvl - rL0);
        sXX := sXX + x * x;
        sXY := sXY + x * (Lvl - rL0);
        IF rT >= C.cap_win_end THEN
            Val := LREAL_TO_REAL(sF / n);
            Vol := SEL(xVol, 0.0, LREAL_TO_REAL(-Area * (n * sXY - sX * sY) / (n * sXX - sX * sX) * 1000.0) + rQ0);
            Stb := P;
            P := 0;
        END_IF
    END_IF
END_IF
rOff := SEL(nRun = 0, 0.0, MIN(rOff + TS, 1000.0));
nRunOld := nRun;
END_FUNCTION_BLOCK

TYPE ST_Ovf :
STRUCT
    Day : DINT;
    Start : LREAL; // s of the day
    End_ : LREAL;
    Dur : REAL; // s
    Vol : REAL; // m3
    NoVol : BOOL; // the transmitter failed meanwhile: no volume
END_STRUCT
END_TYPE

// A record of the report with a number that is none comes back from its copy
FUNCTION F_OvfFix : BOOL
VAR_IN_OUT
    Ev : ST_Ovf;
    Keep : ST_Ovf;
END_VAR
F_FixL(ADR(Keep.Start), 0.0, 86401.0, 0.0);
F_FixL(ADR(Keep.End_), 0.0, 86401.0, 0.0);
F_Fix(ADR(Keep.Dur), 0.0, 1.0E9, 0.0);
F_Fix(ADR(Keep.Vol), 0.0, 1.0E9, 0.0);
F_OvfFix := F_FixL(ADR(Ev.Start), 0.0, 86401.0, Keep.Start);
F_OvfFix := F_FixL(ADR(Ev.End_), 0.0, 86401.0, Keep.End_) OR F_OvfFix;
F_OvfFix := F_Fix(ADR(Ev.Dur), 0.0, 1.0E9, Keep.Dur) OR F_OvfFix;
F_OvfFix := F_Fix(ADR(Ev.Vol), 0.0, 1.0E9, Keep.Vol) OR F_OvfFix;
END_FUNCTION

// Overflow for the environmental report: sensor on for 10 s = an event, off for 60 s = its end. Start and end are the sensor's own edges;
// the volume comes from the level over a sharp-crested weir (Francis): 1.84 x width x h^1.5 m3/s. PERSISTENT: the last three.
FUNCTION_BLOCK FB_OVERFLOW
VAR_INPUT
    Sens : BOOL;
    Lvl : REAL;
    LtFault : BOOL;
    Tm : ST_Time;
END_VAR
VAR_OUTPUT PERSISTENT
    Act : BOOL;
    Now : ST_Ovf; // the running or the last event; a restart does not cut it
    N : DINT; // events logged
    aLog : ARRAY[1..3] OF ST_Ovf; // the newest first
END_VAR
VAR_OUTPUT
    Log1 : ST_Ovf; // the same for the page, which cannot map array elements
    Log2 : ST_Ovf;
    Log3 : ST_Ovf;
END_VAR
VAR
    fbOn : FB_DLY;
    fbOff : FB_DLY;
    xOld : BOOL;
    h : LREAL;
END_VAR
VAR PERSISTENT
    rDur : LREAL; // the sums of the event: in REAL they fall behind in a long one
    rVol : LREAL;
    stNow : ST_Ovf; // the event and the log once more: a report must not lose a number
    aKeep : ARRAY[1..3] OF ST_Ovf;
END_VAR
VAR_TEMP // no client reaches these
    i : INT;
END_VAR
F_OvfFix(Ev := Now, Keep := stNow); // memory that is no number
F_FixL(ADR(rDur), 0.0, 1.0E9, Now.Dur);
F_FixL(ADR(rVol), 0.0, 1.0E9, Now.Vol);
FOR i := 1 TO 3 DO
    F_OvfFix(Ev := aLog[i], Keep := aKeep[i]);
END_FOR
IF Sens AND NOT xOld AND NOT Act THEN
    Now.Day := Tm.Day;
    Now.Start := Tm.Clk;
    Now.Vol := 0.0;
    Now.NoVol := FALSE;
    rDur := 0.0;
    rVol := 0.0;
END_IF
IF Sens OR Act THEN
    IF Sens THEN
        Now.End_ := Tm.Clk;
        Now.Dur := LREAL_TO_REAL(rDur);
    END_IF
    rDur := rDur + Tm.TS;
    Now.NoVol := Now.NoVol OR LtFault;
    h := MAX(Lvl - C.weir_crest, 0.0);
    rVol := rVol + 1.84 * C.weir_width * h * SQRT(h) * Tm.TS;
    Now.Vol := LREAL_TO_REAL(rVol);
END_IF
xOld := Sens;
fbOn(X := Sens, DLY := C.ovf_on_delay, TS := Tm.TS);
fbOff(X := Act AND NOT Sens, DLY := C.ovf_off_delay, TS := Tm.TS);
Act := Act OR fbOn.Q;
IF fbOff.Q THEN
    Act := FALSE;
    IF Now.NoVol THEN
        Now.Vol := 0.0;
    END_IF
    aLog[3] := aLog[2];
    aLog[2] := aLog[1];
    aLog[1] := Now;
    N := N + 1;
END_IF
stNow := Now;
aKeep := aLog;
Log1 := aLog[1];
Log2 := aLog[2];
Log3 := aLog[3];
END_FUNCTION_BLOCK

// The operator's set values of a station; FB_STATION keeps them in order and in their limits
TYPE ST_Set :
STRUCT
    LStop : REAL := C.stop; // m from the floor
    LStart1 : REAL := C.start_duty;
    LStart2 : REAL := C.start_assist;
    LStart3 : REAL := C.start_assist2;
    LHigh : REAL := C.high_alarm;
    PdHour : REAL := C.pumpdown_hour; // h of the day
    AltMode : INT; // 0 the next pump at every start, 1 the one with the fewest hours
END_STRUCT
END_TYPE

// The price of the hour against the median of the day: dear from 1.5 times, cheap up to 0.75 times
FUNCTION_BLOCK FB_TARIFF
VAR_INPUT
    Clk : LREAL; // s of the day
END_VAR
VAR_OUTPUT
    Price : REAL; // EUR/MWh
    Median : REAL;
    Dear : BOOL;
    Cheap : BOOL;
END_VAR
VAR
    a : ARRAY[0..23] OF REAL;
    rX : REAL;
END_VAR
VAR_TEMP // no client reaches these
    i : INT;
    j : INT;
END_VAR
F_Fix(ADR(Median), 0.0, 1.0E6, 0.0); // spoiled: worked out again
IF Median <= 0.0 THEN // once: the list is constant here; with new prices every day set Median to 0
    a := C.prices;
    FOR i := 0 TO 22 DO
        FOR j := 0 TO 22 - i DO
            IF a[j] > a[j + 1] THEN
                rX := a[j];
                a[j] := a[j + 1];
                a[j + 1] := rX;
            END_IF
        END_FOR
    END_FOR
    Median := MAX((a[11] + a[12]) / 2.0, 0.01);
END_IF
Price := C.prices[LIMIT(0, TRUNC_INT(Clk / 3600.0), 23)];
Dear := Price > C.tariff_dear * Median;
Cheap := Price <= C.tariff_cheap * Median;
END_FUNCTION_BLOCK

// One pumping station: three pumps, level transmitter, level controller, float backup, supply, daily pump-down, calculations, alarms.
// In a pass: signals and their checks, supply and modes, how many pumps, which ones, their speed, the pumps, the calculations.
FUNCTION_BLOCK FB_STATION
VAR_INPUT
    F : ST_Field;
    Par : ST_Par;
    Tm : ST_Time;
    Ds : ST_Tlm; // what the station downstream sent last
    DsAge : REAL; // s
    OpReset : BOOL; // operator pulses; the block clears them
    OpPdNow : BOOL; // pump-down now
    OpAck : BOOL;
END_VAR
VAR_INPUT PERSISTENT
    Set_ : ST_Set;
    TariffOn : BOOL; // pump less in dear hours: later start and higher set value; lower set value in cheap hours
END_VAR
VAR_OUTPUT
    State : INT; // 0 idle, 1 pumping, 2 pump-down, 3 holding back, 4 storm, 5 float backup, 6 no supply, 7 supply comes back
    NWant : INT;
    NRun : INT; // running or cleaning
    NAvail : INT;
    Phase : INT; // speed: 0 no converter pump, 1 full speed after a start, 2 level control, 3 flush, 4 forced 100 %, 5 lowest speed (hold), 6 100 % beside a fixed pump
    SpdReq : REAL; // %
    NMin : REAL; // lowest speed, worked out from the main and the pump curve
    QMin : REAL; // l/s that keep the main clean
    Storm : BOOL;
    Hold : BOOL; // the station downstream is full
    HoldOvr : BOOL; // own high level ended the hold
    High : BOOL;
    LStart1Eff : REAL; // start level of the duty pump in force
    Tariff : INT; // 0 not in use or a normal hour, 1 dear hour, 2 cheap hour
    aAlm : ARRAY[1..37] OF BOOL; // 1..11 station, then 8 for each pump, 36 and 37 station; numbers as in F_AlmText
    SpecE : REAL; // kWh/m3 today
    SpecEPrev : REAL;
    LStartLast : REAL; // level at the last duty start, at the last common stop
    LStopLast : REAL;
    LPdLast : REAL; // at the end of the last pump-down
END_VAR
VAR_OUTPUT PERSISTENT
    Lead : INT := 3; // the duty pump; the first start takes pump 1
    NStart : DINT;
    NFlush : DINT;
    FlushAcc : LREAL; // h below 90 % speed since the last flush
END_VAR
VAR PERSISTENT
    rSpOwn : REAL := C.vsd_set; // the operator's set value while the tariff sets it
END_VAR
VAR
    P1 : FB_PUMP;
    P2 : FB_PUMP;
    P3 : FB_PUMP;
    LIT : LibAnalog;
    LIC : LibPid := (OpMode := 2, OpSp := C.vsd_set);
    Chk : FB_LTCHECK;
    FlowChk : FB_FLOWCHECK;
    Bk : FB_FLOATBK;
    Pwr : SEQ_Power;
    Pd : SEQ_PumpDown;
    Inflow : FB_INFLOW;
    Cap : FB_CAPMEAS;
    Ovf : FB_OVERFLOW;
    TotM3 : FB_TOTAL;
    TotKwh : FB_TOTAL;
    TotIn : FB_TOTAL;
    TotCost : FB_TOTAL; // EUR
    TotDear : FB_TOTAL; // kWh in dear hours
    Tar : FB_TARIFF;
    rDear : LREAL; // s of this dear period
    Lvl : REAL;
    rH : REAL;
    xRst : BOOL;
    xInit : BOOL;
    // from the pumps, of the last pass
    xFull : BOOL;
    nRunAv : INT;
    // modes
    fbStorm : FB_DLY;
    xHoldReq : BOOL;
    xPdAbort : BOOL;
    xPdDue : BOOL;
    fbPdDue : FB_DLY;
    fbPdCur : FB_DLY;
    rClkOld : LREAL;
    nWhy : INT;
    // how many, which ones
    nLvl : INT;
    nOn : INT;
    aOn : ARRAY[1..3] OF BOOL;
    aSeq : ARRAY[1..3] OF DINT; // order of the starts
    nSeq : DINT;
    rStag : LREAL := 1000.0; // s since the last change
    xFrc : BOOL;
    nDuty : INT;
    nDutyOld : INT;
    rDutyFull : LREAL; // s the duty pump has run at 100 %
    // speed
    aRunOld : ARRAY[1..3] OF BOOL;
    xVsdRun : BOOL;
    xSlow : BOOL;
    xFixRun : BOOL;
    rFull : LREAL := 1000.0; // s since the last start of a converter pump
    xFlush : BOOL;
    xSpBack : BOOL;
    rFlush : LREAL;
    // calculations and alarms
    rW : REAL;
    rPwr : REAL;
    fbNoPump : FB_DLY;
    fbMains : FB_DLY;
    fbNoGen : FB_DLY;
    fbStarts : FB_DLY;
    aFlt : ARRAY[1..3] OF FB_DLY;
    aBlk : ARRAY[1..3] OF FB_DLY;
    aLck : ARRAY[1..3] OF FB_DLY;
    xLim : BOOL;
    nMan : INT; // pumps that run by hand or cannot be stopped
    nMay : INT; // pumps the supply allows the automatic now
    nUsed : INT; // pumps that take a place at the supply: commanded, wanted, or not stopped yet
    aUse : ARRAY[1..3] OF BOOL;
    aRun : ARRAY[1..3] OF BOOL; // the pump runs; a feedback that hangs is none
    nWait : INT; // pumps that only wait for their drive
    nDry : INT; // pumps that a dry run holds
    nDryOld : INT;
    nLost : INT;
    aSeen : ARRAY[1..3] OF BOOL; // this run has had its feedback
    xDip : BOOL;
    xGone : BOOL; // the voltage goes while the mains are there
    xGoneOld : BOOL;
    aCmdOld : ARRAY[1..3] OF BOOL;
    nLast : INT; // the pump that started last
    nSpare : INT; // pumps that rest and could take over from another one
    xDryOld : BOOL;
    rLast : REAL := 1000.0; // s since then
    nDipP : INT; // the pump that started just before the last loss of voltage
    nDipN : INT; // such losses in a row
    rDipRun : REAL; // s that it has run since without one
    fbNoLow : FB_DLY;
    rQPress : REAL;
    xPress : BOOL; // the pressure is a number
    xPwrOk : BOOL;
    xPdCur : BOOL;
    stGood : ST_Field; // last values that were numbers
    stSet : ST_Set; // the set values in force: checked, in order, in their limits. The station uses only these
    xNoNum : BOOL; // a signal or a set value was no number in this pass
    fbNoNum : FB_DLY; // and none for a minute
    xShow : BOOL;
    stPar : ST_Par; // the same for the data of the station
END_VAR
VAR_TEMP // no client reaches these
    stIn : ST_Set; // the operator's values, read once
    xRes : BOOL; // the buttons of this pass, cleared only when they were seen
    xPd : BOOL;
    xAck : BOOL;
    nModeIn : INT;
    nMode : INT;
    pP : ARRAY[1..3] OF POINTER TO FB_PUMP;
    i : INT;
    j : INT;
    k : INT;
    nOne : INT; // the only pump that runs
    nPick : INT;
    rBest : REAL;
END_VAR
pP[1] := ADR(P1);
pP[2] := ADR(P2);
pP[3] := ADR(P3);
IF NOT xInit THEN
    rClkOld := Tm.Clk;
    xInit := TRUE;
END_IF
xRes := OpReset;
IF xRes THEN
    OpReset := FALSE;
END_IF
xPd := OpPdNow;
IF xPd THEN
    OpPdNow := FALSE;
END_IF
xAck := OpAck;
IF xAck THEN
    OpAck := FALSE;
END_IF
xRst := xRes;
// ---- memory that is no number: on from where it was, or on the side that keeps the pumps going
F_FixL(ADR(FlushAcc), 0.0, 1.0E6, C.flush_hours); // the flush comes with the next start
F_Fix(ADR(rSpOwn), -100.0, 100.0, F_Num(LIC.OpSp, C.vsd_set)); // the controller leaves the operator's value alone in cascade
F_Fix(ADR(DsAge), 0.0, 1.1E9, 1.0E9); // spoiled: old, so it holds nothing
F_FixL(ADR(rClkOld), 0.0, 86401.0, Tm.Clk);
F_FixL(ADR(rStag), 0.0, 1001.0, 0.0);
F_FixL(ADR(rDutyFull), 0.0, 1.1E6, 0.0);
F_FixL(ADR(rFull), 0.0, 1.1E6, 1000.0);
F_FixL(ADR(rFlush), 0.0, 1.0E6, 0.0);
F_FixL(ADR(rDear), 0.0, 1.1E6, 1.0E6);
F_Fix(ADR(rLast), 0.0, 1001.0, 1000.0);
F_Fix(ADR(rDipRun), 0.0, 1001.0, 0.0);
F_Fix(ADR(LStartLast), -100.0, 100.0, 0.0);
F_Fix(ADR(LStopLast), -100.0, 100.0, 0.0);
F_Fix(ADR(LPdLast), -100.0, 100.0, 0.0);
F_Fix(ADR(Pd.rTime), 0.0, 1.0E6, 0.0);
F_Fix(ADR(Pd.rTotal), 0.0, 1.0E6, 0.0);
F_Fix(ADR(Pwr.rTime), 0.0, 1.0E6, INT_TO_REAL(MAX(Pwr.nAllow - 1, 0)) * C.power_stagger); // as many pumps as were released
FOR i := 1 TO 3 DO // what the pumps said in the last pass
    F_Fix(ADR(pP[i]^.Pwr), 0.0, 1.0E6, 0.0);
    aRun[i] := F.P[i].RunFb AND NOT pP[i]^.FbHang;
    F_Fix(ADR(pP[i]^.CurRel), 0.0, 1.0E9, 100.0);
    F_Fix(ADR(pP[i]^.RunHrs), 0.0, 1.0E9, F_Num(pP[i]^.Drv.RunHrs, 0.0));
    F_Fix(ADR(stGood.P[i].Spd), -1.0E6, 1.0E6, 0.0);
    F_Fix(ADR(stGood.P[i].Cur), -1.0E6, 1.0E6, 0.0);
    F_Fix(ADR(stGood.P[i].Pwr), -1.0E6, 1.0E6, -1.0);
END_FOR
F_Fix(ADR(stGood.Press), -1.0E6, 1.0E6, 0.0);
F_Fix(ADR(stSet.LStop), 0.0, 100.0, C.stop);
F_Fix(ADR(stSet.LStart1), 0.0, 100.0, C.start_duty);
F_Fix(ADR(stSet.LStart2), 0.0, 100.0, C.start_assist);
F_Fix(ADR(stSet.LStart3), 0.0, 100.0, C.start_assist2);
F_Fix(ADR(stSet.LHigh), 0.0, 100.0, C.high_alarm);
F_Fix(ADR(stSet.PdHour), 0.0, 24.0, C.pumpdown_hour);
Lead := LIMIT(1, Lead, 3); // indexes, two of them from the last pass
nDuty := LIMIT(0, nDuty, 3);
nLast := LIMIT(0, nLast, 3);
nDipP := LIMIT(0, nDipP, 3);
stIn := Set_;
// a signal or a set value that is no number is replaced, and says so: alarm 37 for a minute
xNoNum := NOT F_IsNum(F.Press) OR NOT F_IsNum(stIn.LStop) OR NOT F_IsNum(stIn.LStart1) OR NOT F_IsNum(stIn.LStart2) OR NOT F_IsNum(stIn.LStart3) OR NOT F_IsNum(stIn.LHigh) OR NOT F_IsNum(stIn.PdHour) OR NOT F_IsNum(LIC.OpSp) OR NOT F_IsNum(LIC.OpOut);
xNoNum := F_ParFix(Par := Par, Keep := stPar) OR xNoNum;
FOR i := 1 TO 3 DO
    xNoNum := xNoNum OR NOT F_IsNum(F.P[i].Spd) OR NOT F_IsNum(F.P[i].Cur) OR NOT F_IsNum(F.P[i].Pwr) OR NOT F_IsNum(pP[i]^.OpSpd);
END_FOR
fbNoNum(X := NOT xNoNum, DLY := 60.0, TS := Tm.TS);
xShow := xNoNum OR (xShow AND NOT fbNoNum.Q);
// a signal or a set value that is no number would stop the PLC in the first comparison: the last good one stays
IF F_Num(F.Flow, -1.0E6) < -9.0E5 THEN
    F.Flow := 0.0;
    F.FlowOk := FALSE;
END_IF
xPress := F_IsNum(F.Press);
F.Press := F_Num(F.Press, stGood.Press);
FOR i := 1 TO 3 DO
    F.P[i].Spd := F_Num(F.P[i].Spd, stGood.P[i].Spd);
    F.P[i].Cur := F_Num(F.P[i].Cur, stGood.P[i].Cur);
    F.P[i].Pwr := F_Num(F.P[i].Pwr, stGood.P[i].Pwr);
END_FOR
stGood := F;
stSet.LStop := LIMIT(0.45, F_Num(stIn.LStop, stSet.LStop), 1.0);
stSet.LStart1 := LIMIT(stSet.LStop + 0.2, F_Num(stIn.LStart1, stSet.LStart1), 1.6);
stSet.LStart2 := LIMIT(stSet.LStart1 + 0.1, F_Num(stIn.LStart2, stSet.LStart2), 1.9);
stSet.LStart3 := LIMIT(stSet.LStart2 + 0.1, F_Num(stIn.LStart3, stSet.LStart3), 2.05);
stSet.LHigh := LIMIT(stSet.LStart3 + 0.05, F_Num(stIn.LHigh, stSet.LHigh), 2.25);
stSet.PdHour := LIMIT(0.0, F_Num(stIn.PdHour, stSet.PdHour), 23.99);
stSet.AltMode := LIMIT(0, stIn.AltMode, 1);
F_Put(X := Set_.LStop, TOOK := stIn.LStop, NEW := stSet.LStop);
F_Put(X := Set_.LStart1, TOOK := stIn.LStart1, NEW := stSet.LStart1);
F_Put(X := Set_.LStart2, TOOK := stIn.LStart2, NEW := stSet.LStart2);
F_Put(X := Set_.LStart3, TOOK := stIn.LStart3, NEW := stSet.LStart3);
F_Put(X := Set_.LHigh, TOOK := stIn.LHigh, NEW := stSet.LHigh);
F_Put(X := Set_.PdHour, TOOK := stIn.PdHour, NEW := stSet.PdHour);
IF stSet.AltMode <> stIn.AltMode THEN
    Set_.AltMode := stSet.AltMode;
END_IF

// ---- signals. The pumps as the field shows them now; their availability is of the last pass
LIT(Raw := F.LtMa, EuLo := C.lt_lo, EuHi := C.lt_hi, Unit := 'm', BadLo := C.lt_bad_lo_ma, BadHi := C.lt_bad_hi_ma, LimHH := stSet.LHigh, LimH := stSet.LHigh,
    LimL := C.low_float, LimLL := C.pump_intake, Hyst := 0.02, DlyHHLL := C.alm_high_delay, OpAck := xAck, TS := Tm.TS,
    RawLo := 4.0, RawHi := 20.0, BadDly := C.lt_bad_delay, FiltT := C.lt_filter, DlyHL := 5.0, // these and the unused ones in every call: an input that is left out keeps what a client writes into it
    Sim := FALSE, SimVal := 0.0, OpReset := FALSE, Supp := FALSE, SubstMode := 0, SubstVal := 0.0);
Lvl := LIT.Pv;
NAvail := 0;
NRun := 0;
nRunAv := 0;
nOne := 0;
xFull := FALSE;
xLim := FALSE;
nMan := 0;
nWait := 0;
nDry := 0;
nLost := 0;
rPwr := 0.0;
FOR i := 1 TO 3 DO
    IF pP[i]^.Avail THEN
        NAvail := NAvail + 1;
    END_IF
    IF pP[i]^.DryStop THEN
        nDry := nDry + 1;
    END_IF
    aSeen[i] := pP[i]^.Drv.RunCmd AND (aSeen[i] OR F.P[i].RunFb);
    IF aSeen[i] AND NOT F.P[i].RunFb AND F.P[i].OvlOk THEN
        nLost := nLost + 1;
    END_IF
    IF pP[i]^.DrvWait THEN
        nWait := nWait + 1;
    END_IF
    IF aRun[i] OR pP[i]^.Busy THEN
        NRun := NRun + 1;
        nOne := i;
        IF pP[i]^.Avail THEN
            nRunAv := nRunAv + 1;
        END_IF
    END_IF
    IF aRun[i] AND (NOT stPar.Vsd[i] OR F.P[i].Spd >= 99.0) THEN
        xFull := TRUE;
    END_IF
    xLim := xLim OR pP[i]^.StartLim;
    IF (pP[i]^.Drv.Mode = 1 AND (pP[i]^.Drv.RunCmd OR aRun[i])) OR (aRun[i] AND NOT pP[i]^.Drv.RunCmd AND pP[i]^.Drv.Fault) THEN // by hand, or a welded contactor
        nMan := nMan + 1;
    END_IF
    rPwr := rPwr + pP[i]^.Pwr;
END_FOR
IF NRun <> 1 THEN
    nOne := 0;
ELSIF pP[nOne]^.Busy THEN
    nOne := 0;
END_IF
Chk(Lvl := Lvl, Bad := LIT.Bad, HiFloat := F.HiFloat, LoFloat := F.LoFloat, OvfSens := F.OvfSens, FullRun := xFull, Flow := F.Flow, FlowBad := FlowChk.Fault OR NOT F.FlowOk, LStop := stSet.LStop, Rst := xRst, TS := Tm.TS);
rQPress := 0.0;
IF xPress THEN // the head above the static one is the loss in the main
    rQPress := SQRT(MAX(F.Press / 9.81 - (stPar.ZOut - C.gauge_height), 0.0) / MAX(stPar.K, 1.0E-6));
END_IF
FlowChk(Flow := F.Flow, QPress := rQPress, StatOk := F.FlowOk, FullRun := xFull, Lvl := Lvl, LvlOk := NOT Chk.Fault AND NOT LIT.Bad, QNom := stPar.QNom, Area := stPar.Area, Rst := xRst, TS := Tm.TS);
High := NOT Chk.Fault AND NOT LIT.Bad AND Lvl >= stSet.LHigh;
Bk(HiFloat := F.HiFloat, LoFloat := F.LoFloat, Lvl := Lvl, LvlOk := NOT Chk.Fault AND NOT LIT.Bad, LStop := stSet.LStop, Dry := nDry > nDryOld, TS := Tm.TS);
nDryOld := nDry;
Inflow(Lvl := Lvl, Flow := F.Flow, Valid := NOT Chk.Fault AND NOT LIT.Bad, Area := stPar.Area, FiltT := C.lt_filter, TS := Tm.TS);

// ---- lowest speed: the flow that keeps the main clean, and the speed at which one pump gives it at the stop level
QMin := C.vel_min * 3.14159265 * stPar.MainD * stPar.MainD / 4.0 * 1000.0;
rH := stPar.ZOut - stSet.LStop + (stPar.K + stPar.A) * QMin * QMin;
NMin := MIN(SQRT(MAX(rH, 0.0) / MAX(stPar.H0, 1.0)) * 100.0 + C.n_min_margin, 100.0);

// ---- supply, storm, hold
xDip := nLost >= 2; // two pumps lose their feedback together: that is the voltage, not two drives. One alone is its own fault
// a pump whose start pulls the voltage down would stop the station again and again, and the rule above hides it: the voltage goes twice in a row within
// 30 s of its start, and it is kept out until a reset. A minute's run without that clears the count. Never more than one pump
rLast := MIN(rLast + Tm.TS, 1000.0);
FOR i := 1 TO 3 DO
    IF pP[i]^.Drv.RunCmd AND NOT aCmdOld[i] THEN
        nLast := i;
        rLast := 0.0;
    END_IF
    aCmdOld[i] := pP[i]^.Drv.RunCmd;
END_FOR
IF nDipP > 0 THEN
    rDipRun := SEL(aRun[nDipP], 0.0, MIN(rDipRun + Tm.TS, 1000.0));
    IF rDipRun >= 60.0 THEN
        nDipP := 0;
    END_IF
END_IF
xGone := xDip OR (F.Mains AND NOT F.Supply);
IF xGone AND NOT xGoneOld THEN
    IF rLast > 30.0 THEN
        nDipP := 0; // no start before it: another cause
    ELSIF nLast = nDipP THEN
        nDipN := MIN(nDipN, 9) + 1;
    ELSE
        nDipP := nLast;
        nDipN := 1;
    END_IF
    rDipRun := 0.0;
    IF nDipP > 0 AND nDipN >= 2 AND NOT P1.SupFlt AND NOT P2.SupFlt AND NOT P3.SupFlt THEN
        pP[nDipP]^.KeepOut := TRUE;
        nDipP := 0;
    END_IF
END_IF
xGoneOld := xGone;
xPwrOk := F.Mains AND F.Supply AND NOT xDip; // the mains are only there when the voltage reaches the pumps
Pwr(xMains := xPwrOk, xGenReady := F.GenReady AND F.Supply AND NOT xDip, nGenMax := stPar.GenMax, TS := Tm.TS);
fbStorm(X := NOT Chk.Fault AND Lvl > stSet.LStart3 AND NAvail > 0 AND nRunAv >= NAvail AND Inflow.Ok AND Inflow.Slope > 0.0, DLY := C.storm_time, TS := Tm.TS);
Storm := (Storm OR fbStorm.Q) AND NOT Chk.Fault AND Lvl >= stSet.LStart2; // it ends below the start of the assist pump
xHoldReq := stPar.HasDown AND Ds.High AND DsAge < C.hold_stale;
IF NOT xHoldReq OR (NOT Chk.Fault AND Lvl <= stSet.LStop) THEN
    HoldOvr := FALSE;
ELSIF High THEN
    HoldOvr := TRUE; // the own safe limit wins, until the well is empty again
END_IF
Hold := xHoldReq AND NOT HoldOvr AND NOT Chk.Fault AND NOT Storm;

// ---- price of the hour. Never in storm, hold, high level or on the float backup; a dear period counts for 2 h at most (septic sewage)
Tar(Clk := Tm.Clk);
rDear := SEL(Tar.Dear, 0.0, MIN(rDear + Tm.TS, 1.0E6));
Tariff := 0;
IF TariffOn AND NOT Storm AND NOT Hold AND NOT High AND NOT Chk.Fault THEN
    IF Tar.Dear AND rDear <= C.tariff_max THEN
        Tariff := 1;
    ELSIF Tar.Cheap THEN
        Tariff := 2;
    END_IF
END_IF
LStart1Eff := SEL(Tariff = 1, stSet.LStart1, LIMIT(stSet.LStart1, C.tariff_start, MAX(stSet.LStart1, stSet.LStart2 - 0.05)));

// ---- daily pump-down. A request that cannot run within an hour lapses: the inflow rises in the morning
IF xPd OR (Tm.Clk >= stSet.PdHour * 3600.0 AND (rClkOld < stSet.PdHour * 3600.0 OR Tm.DayPulse)) THEN
    xPdDue := TRUE;
END_IF
rClkOld := Tm.Clk;
fbPdDue(X := xPdDue, DLY := 3600.0, TS := Tm.TS);
xPdDue := xPdDue AND NOT fbPdDue.Q;
xPdAbort := Storm OR Hold OR Bk.Act OR Chk.Fault OR Pwr.nStep <> 0 OR NOT F.LoFloat;
nWhy := 0;
xPdCur := FALSE;
IF Pd.nStep = 2 AND nDuty > 0 THEN
    xPdCur := pP[nDuty]^.CurRel < C.pumpdown_cur_rel;
END_IF
fbPdCur(X := xPdCur, DLY := C.pumpdown_cur_time, TS := Tm.TS); // in every pass, or it starts with the verdict of the last pump-down
IF xPdAbort OR (Pd.nStep = 2 AND nDuty = 0) THEN
    nWhy := 4;
ELSIF Pd.nStep = 2 THEN
    IF Lvl <= C.snore THEN
        nWhy := 1;
    ELSIF fbPdCur.Q THEN
        nWhy := 2;
    ELSIF Pd.rTotal >= C.pumpdown_max THEN
        nWhy := 3;
    END_IF
END_IF
IF Pd.nStep = 2 AND nWhy > 0 THEN
    LPdLast := Lvl;
END_IF
Pd(xGo := xPdDue AND NOT xPdAbort AND Lvl > C.snore + 0.02 AND (P1.Ready OR P2.Ready OR P3.Ready), xFull := xFull, nWhy := nWhy, xStopped := NRun = 0, TS := Tm.TS);
xPdDue := xPdDue AND Pd.nStep = 0; // after the chart: it has just set its step

// ---- how many pumps
IF Chk.Fault OR LIT.Bad OR Lvl <= stSet.LStop THEN
    IF nLvl > 0 AND NOT Chk.Fault AND NOT LIT.Bad AND Pd.nStep = 0 THEN
        LStopLast := Lvl;
    END_IF
    nLvl := SEL(LIT.Bad AND NOT Chk.Fault, 0, nLvl); // a bad signal keeps what runs until it is judged (10 s)
ELSIF nLvl = 0 THEN
    nLvl := SEL(Lvl >= SEL(Hold, LStart1Eff, C.hold_start), 0, 1);
ELSIF nLvl = 1 AND NOT Hold AND Lvl >= stSet.LStart2 AND rDutyFull >= C.assist_delay THEN
    nLvl := 2;
ELSIF nLvl = 2 AND NOT Hold AND Lvl >= stSet.LStart3 THEN
    nLvl := 3;
ELSIF Hold THEN
    nLvl := 1;
END_IF
NWant := nLvl;
IF Pd.nStep = 1 OR Pd.nStep = 2 THEN
    NWant := MAX(NWant, 1);
END_IF
IF Storm THEN
    NWant := 3;
END_IF
nMay := Pwr.nAllow;
IF nMay < 3 THEN
    nMay := MAX(nMay - nMan, 0); // on the generator a pump that runs by hand counts too
END_IF
NWant := MIN(MAX(NWant, Bk.Cnt), nMay);
IF NOT F.LoFloat THEN
    NWant := 0; // the low float stops everything, in every mode
END_IF

// ---- which pumps. One change at a time, the starts 10 s apart, the stops 5 s
xFrc := High OR Bk.Act;
rStag := MIN(rStag + Tm.TS, 1000.0);
nOn := 0;
FOR i := 1 TO 3 DO
    IF aOn[i] AND NOT pP[i]^.Avail THEN // lost: another one is taken after the stagger
        aOn[i] := FALSE;
        rStag := 0.0;
    END_IF
    IF aOn[i] THEN
        nOn := nOn + 1;
    END_IF
END_FOR
WHILE nOn > NWant AND (NOT F.LoFloat OR nOn > nMay OR rStag >= C.stagger_off) DO
    nPick := 0; // the newest goes first
    FOR i := 1 TO 3 DO
        IF aOn[i] THEN
            IF nPick = 0 THEN
                nPick := i;
            ELSIF aSeq[i] > aSeq[nPick] THEN
                nPick := i;
            END_IF
        END_IF
    END_FOR
    aOn[nPick] := FALSE;
    nOn := nOn - 1;
    rStag := 0.0;
END_WHILE
FOR i := 1 TO 3 DO // a pump that still runs out its minimum time is taken first: no start, and never one pump too many on the generator
    IF nOn < NWant AND NOT aOn[i] AND pP[i]^.Avail AND pP[i]^.Drv.RunCmd THEN
        aOn[i] := TRUE;
        nOn := nOn + 1;
        nSeq := nSeq + 1;
        aSeq[i] := nSeq;
    END_IF
END_FOR
IF nOn < NWant AND rStag >= C.stagger_on THEN
    nPick := 0;
    rBest := 1.0E9;
    FOR k := 1 TO 3 DO
        // a pump-down from standstill takes the duty pump again and does not move the duty on
        j := (Lead - 1 + SEL(nOn = 0 AND nLvl = 0 AND Pd.nStep > 0, k, k - 1)) MOD 3 + 1;
        IF NOT aOn[j] AND pP[j]^.Avail AND (pP[j]^.Ready OR xFrc) THEN
            IF stSet.AltMode = 1 AND nOn = 0 THEN
                IF pP[j]^.RunHrs < rBest THEN
                    rBest := pP[j]^.RunHrs;
                    nPick := j;
                END_IF
            ELSIF nPick = 0 THEN
                nPick := j;
            END_IF
        END_IF
    END_FOR
    IF nPick > 0 THEN
        IF nOn = 0 AND NOT (nLvl = 0 AND Pd.nStep > 0) THEN
            Lead := nPick;
            NStart := NStart + 1;
            LStartLast := Lvl;
        END_IF
        aOn[nPick] := TRUE;
        nOn := nOn + 1;
        nSeq := nSeq + 1;
        aSeq[nPick] := nSeq;
        rStag := 0.0;
    END_IF
END_IF
nDuty := 0; // wanted and started first
FOR i := 1 TO 3 DO
    IF aOn[i] THEN
        IF nDuty = 0 THEN
            nDuty := i;
        ELSIF aSeq[i] < aSeq[nDuty] THEN
            nDuty := i;
        END_IF
    END_IF
END_FOR
IF nDuty <> nDutyOld OR nDuty = 0 THEN
    rDutyFull := 0.0;
ELSIF aRun[nDuty] AND (NOT stPar.Vsd[nDuty] OR F.P[nDuty].Spd >= 99.0) THEN
    rDutyFull := MIN(rDutyFull + Tm.TS, 1.0E6);
END_IF
nDutyOld := nDuty;

// ---- one speed for all pumps with a converter
xVsdRun := FALSE;
xSlow := FALSE;
xFixRun := FALSE;
rFull := MIN(rFull + Tm.TS, 1.0E6);
FOR i := 1 TO 3 DO
    xFixRun := xFixRun OR ((NOT stPar.Vsd[i] OR pP[i]^.Drv.Mode = 1) AND aRun[i]); // a pump that does not follow the common speed
    IF stPar.Vsd[i] AND aRun[i] THEN
        xVsdRun := TRUE;
        xSlow := xSlow OR (F.P[i].Spd < C.flush_speed_below AND NOT pP[i]^.Busy);
        IF NOT aRunOld[i] THEN // a start: full speed opens the check valve and purges air
            rFull := 0.0;
            IF FlushAcc >= C.flush_hours AND NOT xFlush THEN
                xFlush := TRUE;
                rFlush := 0.0;
            END_IF
        END_IF
    END_IF
    aRunOld[i] := aRun[i];
END_FOR
xFlush := xFlush AND xVsdRun; // stopped too early: still due
Phase := 2;
IF NOT xVsdRun THEN
    Phase := 0;
ELSIF Storm OR Bk.Act OR Chk.Fault OR LIT.Bad OR Pd.nStep = 1 OR Pd.nStep = 2 THEN
    Phase := 4;
ELSIF Hold AND NOT xFixRun THEN
    Phase := 5;
ELSIF xFlush THEN
    Phase := 3;
ELSIF rFull < C.full_speed_time THEN
    Phase := 1;
ELSIF xFixRun THEN
    Phase := 6; // at a lower speed its head is below that of the fixed pump: it would turn without any flow
END_IF
IF xVsdRun AND xSlow THEN
    FlushAcc := FlushAcc + Tm.TS / 3600.0;
END_IF
IF xFlush AND (Phase = 3 OR Phase = 4) THEN
    rFlush := rFlush + Tm.TS;
    IF rFlush >= C.flush_time THEN
        xFlush := FALSE;
        FlushAcc := 0.0;
        NFlush := NFlush + 1;
    END_IF
END_IF
nModeIn := LIC.OpMode;
nMode := SEL(Tariff > 0 AND nModeIn = 2, nModeIn, 3); // cascade: the set value comes from the tariff
IF Tariff = 0 AND nMode = 3 THEN
    nMode := 2;
END_IF
IF nMode <> nModeIn THEN
    LIC.OpMode := nMode;
END_IF
IF nMode <> 3 AND LIC.Mode = 3 THEN
    xSpBack := TRUE; // LibPid takes the last set value over; the operator's own one comes back after the call
ELSIF nMode <> 3 THEN
    rSpOwn := F_Num(LIC.OpSp, rSpOwn);
END_IF
LIC(SpExt := SEL(Tariff = 1, stSet.LStop + 0.1, C.tariff_set), Pv := Lvl, PvBad := LIT.Bad, TrkOn := Phase <> 2, TrkVal := SEL(Phase = 5, 100.0, NMin), Kp := C.pi_kp * (C.lt_hi - C.lt_lo) / 100.0, Ti := C.pi_ti, Dir := TRUE,
    PvLo := C.lt_lo, PvHi := C.lt_hi, SpLo := stSet.LStop + 0.1, SpHi := LStart1Eff - 0.1, SpRate := 0.0, OutLo := NMin, OutHi := 100.0, BadAct := 0, DevLim := 100.0, OpAck := xAck, TS := Tm.TS,
    Sim := FALSE, OpReset := FALSE, Td := 0.0, SafeOut := 0.0, DevDly := 60.0);
IF xSpBack THEN
    LIC.OpSp := rSpOwn;
    xSpBack := FALSE;
END_IF
SpdReq := LIC.Out;

// ---- the pumps, and each one's part of the flow: alone all of it, else by nominal flow and speed
rW := 0.0;
FOR i := 1 TO 3 DO
    IF aRun[i] THEN
        rW := rW + SEL(stPar.Vsd[i], 100.0, F.P[i].Spd);
    END_IF
END_FOR
Cap(Lvl := Lvl, Flow := F.Flow, Ok := Inflow.Ok, QIn := Inflow.QIn, Area := stPar.Area, nRun := NRun, nPump := nOne, FullSpd := xFull AND NOT FlowChk.Fault, TS := Tm.TS);
nUsed := 0;
nSpare := MIN(nOn - NWant, 0); // the places that wait for a pump already
FOR i := 1 TO 3 DO
    IF pP[i]^.Avail AND NOT aOn[i] AND NOT pP[i]^.Drv.RunCmd THEN
        nSpare := nSpare + 1;
    END_IF
    aUse[i] := aOn[i] OR pP[i]^.Drv.RunCmd OR aRun[i];
    IF aUse[i] THEN
        nUsed := nUsed + 1;
    END_IF
END_FOR
FOR i := 1 TO 3 DO
    xDryOld := pP[i]^.DryStop;
    pP[i]^(Vsd := stPar.Vsd[i], Req := aOn[i], SpdReq := SpdReq, Force := aOn[i] AND xFrc, NoMinRun := Pd.nStep > 0, Supply := F.Supply AND Pwr.nAllow > 0, ManOk := Pwr.nAllow = 3 OR nUsed < Pwr.nAllow, Volt := F.Supply, Full := F.HiFloat AND (Chk.Fault OR LIT.Bad OR Lvl >= stSet.LStart1), Last := nSpare <= 0, FlowOk := NOT FlowChk.Fault, LoFloat := F.LoFloat,
        F := F.P[i], NMin := NMin, QShare := SEL(aRun[i], 0.0, F.Flow * SEL(stPar.Vsd[i], 100.0, F.P[i].Spd) / MAX(rW, 1.0)), CapStb := Cap.Stb = i, CapVal := Cap.Val,
        QNom := stPar.QNom, INom := stPar.INom, Tm := Tm);
    IF pP[i]^.DryStop AND NOT xDryOld THEN
        nSpare := nSpare - 1; // one at a time: the spare pump is taken
    END_IF
    IF pP[i]^.Drv.RunCmd AND NOT aUse[i] THEN
        nUsed := nUsed + 1; // started by hand in this pass: the next one must know
    END_IF
END_FOR

// ---- calculations
Ovf(Sens := F.OvfSens, Lvl := Lvl, LtFault := Chk.Fault OR LIT.Bad, Tm := Tm);
TotM3(Rate := F.Flow, DIV_ := 1000.0, DayPulse := Tm.DayPulse, TS := Tm.TS);
TotKwh(Rate := rPwr, DIV_ := 3600.0, DayPulse := Tm.DayPulse, TS := Tm.TS);
TotCost(Rate := rPwr * Tar.Price, DIV_ := 3.6E6, DayPulse := Tm.DayPulse, TS := Tm.TS); // kW x EUR/MWh
TotDear(Rate := SEL(Tar.Dear, 0.0, rPwr), DIV_ := 3600.0, DayPulse := Tm.DayPulse, TS := Tm.TS);
TotIn(Rate := Inflow.QIn, DIV_ := 1000.0, DayPulse := Tm.DayPulse, TS := Tm.TS);
SpecE := LREAL_TO_REAL(SEL(TotM3.Today > 0.1, 0.0, TotKwh.Today / MAX(TotM3.Today, 0.1)));
SpecEPrev := LREAL_TO_REAL(SEL(TotM3.Prev > 0.1, 0.0, TotKwh.Prev / MAX(TotM3.Prev, 0.1)));

// ---- alarms, each with its delay
fbNoPump(X := (NAvail = 0 AND nWait = 0) OR (NOT F.LoFloat AND Chk.Code = 4), // the low float is down in a full well: nothing can run
    DLY := C.alm_nopump_delay, TS := Tm.TS);
fbNoLow(X := NOT F.LoFloat AND Chk.Fault, DLY := C.alm_lowfloat_time, TS := Tm.TS); // without a level the same shows by its time: a well fills again
fbMains(X := NOT xPwrOk, DLY := C.alm_mains_delay, TS := Tm.TS);
fbNoGen(X := NOT xPwrOk AND NOT (F.GenReady AND F.Supply), DLY := C.alm_mains_nogen_delay, TS := Tm.TS);
fbStarts(X := xLim, DLY := C.alm_starts_delay, TS := Tm.TS);
aAlm[1] := Ovf.Act AND F.OvfSens;
aAlm[2] := LIT.HH AND NOT LIT.Bad;
aAlm[3] := F.HiFloat;
aAlm[4] := fbNoPump.Q OR fbNoLow.Q;
aAlm[5] := fbNoGen.Q;
aAlm[6] := Chk.Fault;
aAlm[7] := fbMains.Q;
// 8, communication, comes from the telemetry
aAlm[9] := Storm;
aAlm[10] := Hold;
aAlm[11] := fbStarts.Q;
aAlm[36] := FlowChk.Fault;
aAlm[37] := xShow;
FOR i := 1 TO 3 DO
    k := 3 + i * 8;
    aFlt[i](X := (pP[i]^.Fault AND pP[i]^.FaultCode < 10) OR pP[i]^.FaultCode = 4 OR pP[i]^.FaultCode >= 13, DLY := C.alm_pump_delay, TS := Tm.TS);
    aBlk[i](X := pP[i]^.Blocked, DLY := C.alm_pump_delay, TS := Tm.TS);
    aLck[i](X := pP[i]^.ThLock, DLY := C.alm_pump_delay, TS := Tm.TS);
    aAlm[k + 1] := aFlt[i].Q;
    aAlm[k + 2] := aBlk[i].Q;
    aAlm[k + 3] := aLck[i].Q;
    aAlm[k + 4] := pP[i]^.DryFlt;
    aAlm[k + 5] := pP[i]^.CapAlm;
    aAlm[k + 6] := pP[i]^.CapWarn AND NOT pP[i]^.CapAlm;
    aAlm[k + 7] := pP[i]^.SealWarn;
    aAlm[k + 8] := pP[i]^.DryStop AND NOT pP[i]^.DryFlt;
END_FOR

State := SEL(NRun > 0, 0, 1);
IF Pwr.nStep = 1 THEN
    State := 6;
ELSIF Pwr.nStep = 2 OR Pwr.nStep = 3 THEN
    State := 7;
ELSIF Bk.Act THEN
    State := 5;
ELSIF Storm THEN
    State := 4;
ELSIF Pd.nStep > 0 THEN
    State := 2;
ELSIF Hold THEN
    State := 3;
END_IF
END_FUNCTION_BLOCK
