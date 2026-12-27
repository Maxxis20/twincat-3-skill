// Plant model of one station: wet well, inflow of the day, storm, three pumps on their curves into one rising main, weir, floats,
// transmitter, mains and generator, with switches for faults. Explicit Euler with TS, 0.1 to 1 s. A teaching model, not calibrated.
//   pump  H = H0 n2 (1 - 0.5 rag) - A Q2      main  H = ZOut - level + K Qtotal2      the common head by bisection
//   power 9.81 Q H / 1000 / 0.62 + n3 + 10 rag n2 kW      weir 1.84 x 1.0 x h^1.5 m3/s
FUNCTION_BLOCK FB_WELL
VAR_INPUT
    Par : ST_Par;
    Cmd : ARRAY[1..3] OF ST_PumpCmd;
    QUp : REAL; // from the station upstream, l/s
    Tm : ST_Time;
    // switches for tests
    InflowFix : REAL := -1.0; // l/s instead of the daily curve; below 0: the curve
    LvlForce : REAL := -1.0; // m, holds the level
    StormOn : BOOL; // the rising edge starts one storm
    MainsFail : BOOL;
    LtFreeze : BOOL;
    LtLow : BOOL; // 3.0 mA
    LoHigh : BOOL; // the low float never comes down: it hangs lifted
    HiStuck : BOOL; // the high float hangs lifted
    DrvNo1 : BOOL; // the ready contact of the drive is open
    DrvNo2 : BOOL;
    DrvNo3 : BOOL;
    FbStick1 : BOOL; // the run feedback stays, the pump stops
    FbStick2 : BOOL;
    FbStick3 : BOOL;
    Weld1 : BOOL; // the contactor is welded: the pump turns without a command
    Weld2 : BOOL;
    Weld3 : BOOL;
    Dip : BOOL; // no voltage at the pumps, and no signal says so
    Loose : INT; // the impeller of this pump is off its shaft: it turns, draws little and moves nothing
    Weak : INT; // the start of this pump beside another one pulls the voltage down 5 s later, for 2 s
    WeakSig : BOOL; // and the supply signal shows it
    Seal1 : BOOL;
    Seal2 : BOOL;
    Seal3 : BOOL;
    Rag1 : REAL; // 0 to 1
    Rag2 : REAL;
    Rag3 : REAL;
    Sticky : BOOL; // reversing does not clear the rag
    FlowZero : BOOL; // the flow meter reads 0 with a good status
    FlowSt : BOOL; // the flow meter reports a fault
    SupplyOff : BOOL; // no voltage at the pumps, the mains are there
    SpdStick : BOOL; // the speed feedback of pump 1 keeps its value
    LoStuck : BOOL; // the low float reads down: broken wire
    XNan : REAL; // a test writes a NaN here; NanAt says which signal gets it
    NanAt : INT; // 1 flow, 2 pressure, 3 level, 4 current, 5 speed, 6 power of pump 1
END_VAR
VAR_INPUT PERSISTENT
    Trip1 : BOOL; // the thermal contact of a hot motor is still open after a restart of the PLC
    Trip2 : BOOL;
    Trip3 : BOOL;
END_VAR
VAR_OUTPUT
    F : ST_Field;
    Lvl : LREAL := 0.8; // the true level, m
    QIn : REAL; // l/s
    QOwn : REAL; // without storm and upstream
    QStorm : REAL;
    QOut : REAL;
    QOvf : REAL;
    VIn : LREAL; // m3 since the start, the truth for the balance
    VOut : LREAL;
    VOvf : LREAL;
END_VAR
VAR
    rX : REAL;
    aTrip : ARRAY[1..3] OF BOOL;
    aNo : ARRAY[1..3] OF BOOL;
    aStick : ARRAY[1..3] OF BOOL;
    aWeld : ARRAY[1..3] OF BOOL;
    aRun : ARRAY[1..3] OF BOOL; // the pump really turns
    aSeal : ARRAY[1..3] OF BOOL;
    rWeak : REAL; // s that the weak pump has run
    rWkDip : REAL; // s that its dip still lasts
    xWkOld : BOOL;
    aRag : ARRAY[1..3] OF REAL;
    aRagOld : ARRAY[1..3] OF REAL;
    aRagNow : ARRAY[1..3] OF REAL;
    aRevT : ARRAY[1..3] OF REAL;
    aH : ARRAY[1..3] OF REAL; // head at no flow
    aQ : ARRAY[1..3] OF REAL;
    rStormT : LREAL := -1.0;
    xStormOld : BOOL;
    rGenT : LREAL;
    rGap : LREAL;
    xFailOld : BOOL;
    rStat : REAL;
    rLo : REAL;
    rHi : REAL;
    rHead : REAL;
    rSum : REAL;
    rSnore : REAL;
    rLag : REAL;
    rFrz : REAL;
    xFrzOld : BOOL;
    nSeed : UDINT := 12345;
    rMax : LREAL;
    rSpd1 : REAL; // the true speed of pump 1
    rStick : REAL;
    stPar : ST_Par;
END_VAR
VAR_TEMP // no client reaches these; the switches with a number are read once
    rFix : REAL;
    rForce : REAL;
    rArea : REAL;
    rK : REAL;
    rA : REAL;
    nWeak : INT;
    i : INT;
    n : INT;
END_VAR
// the model too must live with a number that is none in its memory or its switches (XNan is there for that)
F_ParFix(Par := Par, Keep := stPar);
rArea := MAX(stPar.Area, 0.1); // the model divides by these three
rK := MAX(stPar.K, 1.0E-6);
rA := MAX(stPar.A, 1.0E-6);
F_FixL(ADR(Lvl), 0.0, 100.0, 0.8);
rFix := InflowFix;
IF F_Fix(ADR(rFix), -1.0E5, 1.0E5, -1.0) THEN
    InflowFix := rFix;
END_IF
rForce := LvlForce;
IF F_Fix(ADR(rForce), -1.0E5, 100.0, -1.0) THEN
    LvlForce := rForce;
END_IF
F_FixL(ADR(VIn), 0.0, 1.0E11, 0.0);
F_FixL(ADR(VOut), 0.0, 1.0E11, 0.0);
F_FixL(ADR(VOvf), 0.0, 1.0E11, 0.0);
F_FixL(ADR(rStormT), -1.0, 1.0E6, -1.0);
F_FixL(ADR(rGenT), 0.0, 1.0E9, 0.0);
F_FixL(ADR(rGap), 0.0, 1.0E6, 0.0);
F_Fix(ADR(rFrz), -100.0, 100.0, F_Num(F.LtMa, 7.2));
F_Fix(ADR(rSpd1), 0.0, 100.0, F_Num(rStick, 0.0));
F_Fix(ADR(rStick), 0.0, 100.0, rSpd1);
F_Fix(ADR(QUp), -1.0E5, 1.0E5, 0.0);
FOR i := 1 TO 3 DO
    F_Fix(ADR(aRagOld[i]), -1.0E6, 1.0E6, 0.0);
    F_Fix(ADR(aRagNow[i]), 0.0, 1.0, 0.0);
    F_Fix(ADR(aRevT[i]), 0.0, 1.0E9, 0.0);
    F_Fix(ADR(F.P[i].Spd), 0.0, 100.0, F_Num(Cmd[i].Spd, 0.0));
    F_Fix(ADR(Cmd[i].Spd), -1.0E6, 1.0E6, F.P[i].Spd); // the copy of the last pass, before the pump has put it right
END_FOR
F.P[1].Spd := rSpd1;
aTrip[1] := Trip1;
aTrip[2] := Trip2;
aTrip[3] := Trip3;
aNo[1] := DrvNo1;
aNo[2] := DrvNo2;
aNo[3] := DrvNo3;
aStick[1] := FbStick1;
aStick[2] := FbStick2;
aStick[3] := FbStick3;
aWeld[1] := Weld1;
aWeld[2] := Weld2;
aWeld[3] := Weld3;
aSeal[1] := Seal1;
aSeal[2] := Seal2;
aSeal[3] := Seal3;
aRag[1] := Rag1;
IF F_Fix(ADR(aRag[1]), -1.0E6, 1.0E6, 0.0) THEN
    Rag1 := aRag[1];
END_IF
aRag[2] := Rag2;
IF F_Fix(ADR(aRag[2]), -1.0E6, 1.0E6, 0.0) THEN
    Rag2 := aRag[2];
END_IF
aRag[3] := Rag3;
IF F_Fix(ADR(aRag[3]), -1.0E6, 1.0E6, 0.0) THEN
    Rag3 := aRag[3];
END_IF

// inflow: the curve of the day between full hours, storm +45 l/s, the station upstream
n := LIMIT(0, TRUNC_INT(Tm.Clk / 3600.0), 23);
rX := LREAL_TO_REAL(Tm.Clk / 3600.0) - n;
QOwn := SEL(rFix >= 0.0, stPar.QBase * (C.hourly_factors[n] + (C.hourly_factors[(n + 1) MOD 24] - C.hourly_factors[n]) * rX), rFix);
IF StormOn AND NOT xStormOld AND rStormT < 0.0 THEN
    rStormT := 0.0;
END_IF
xStormOld := StormOn;
QStorm := 0.0;
IF rStormT >= 0.0 THEN
    rStormT := rStormT + Tm.TS;
    IF rStormT < C.storm_up THEN
        QStorm := C.storm_q * LREAL_TO_REAL(rStormT / C.storm_up);
    ELSIF rStormT < C.storm_up + C.storm_hold THEN
        QStorm := C.storm_q;
    ELSIF rStormT < C.storm_up + C.storm_hold + C.storm_down THEN
        QStorm := C.storm_q * LREAL_TO_REAL((C.storm_up + C.storm_hold + C.storm_down - rStormT) / C.storm_down);
    ELSE
        rStormT := -1.0;
    END_IF
END_IF
QIn := MAX(QOwn + QStorm + QUp, 0.0);

// supply: the generator is ready 60 s after the mains failure; 2 s without voltage when the mains come back
IF MainsFail THEN
    rGenT := SEL(xFailOld, 0.0, rGenT + Tm.TS);
    F.GenReady := rGenT >= C.gen_ready_delay;
ELSE
    IF xFailOld AND F.GenReady THEN
        rGap := C.transfer_gap;
    END_IF
    F.GenReady := FALSE;
END_IF
xFailOld := MainsFail;
F.Mains := NOT MainsFail;
F.Supply := ((F.Mains AND rGap <= 0.0) OR F.GenReady) AND NOT SupplyOff;
rGap := MAX(rGap - Tm.TS, 0.0);
F_Fix(ADR(rWeak), 0.0, 1.0E6, 0.0);
F_Fix(ADR(rWkDip), 0.0, 1.0E6, 0.0);
rWkDip := MAX(rWkDip - Tm.TS, 0.0);
nWeak := LIMIT(0, Weak, 3);
IF nWeak > 0 THEN
    rWeak := SEL(aRun[nWeak], 0.0, MIN(rWeak + Tm.TS, 1.0E5));
    IF rWeak >= 5.0 AND NOT xWkOld AND (aRun[1] AND nWeak <> 1 OR aRun[2] AND nWeak <> 2 OR aRun[3] AND nWeak <> 3) THEN
        rWkDip := 2.0;
    END_IF
    xWkOld := rWeak >= 5.0;
END_IF
F.Supply := F.Supply AND NOT (WeakSig AND rWkDip > 0.0);

// pumps: running, speed with a lag of 1 s, rag (a reverse run of 8 s or more takes 0.25 of it, unless it is sticky)
rStat := stPar.ZOut - LREAL_TO_REAL(Lvl);
rHi := rStat;
rLag := 1.0 - EXP(-Tm.TS);
FOR i := 1 TO 3 DO
    F.P[i].OvlOk := NOT aTrip[i];
    F.P[i].Seal := aSeal[i];
    F.P[i].DrvOk := NOT aNo[i];
    aRun[i] := (Cmd[i].Run OR aWeld[i]) AND NOT Dip AND rWkDip <= 0.0 AND F.Supply AND NOT aTrip[i] AND NOT aNo[i];
    F.P[i].RunFb := aRun[i] OR (F.P[i].RunFb AND aStick[i]);
    F.P[i].Spd := F.P[i].Spd + (SEL(aRun[i], 0.0, SEL(aWeld[i], LIMIT(0.0, Cmd[i].Spd, 100.0), 100.0)) - F.P[i].Spd) * rLag;
    IF F.P[i].Spd < 0.01 THEN
        F.P[i].Spd := 0.0;
    END_IF
    IF aRag[i] <> aRagOld[i] THEN
        aRagOld[i] := aRag[i];
        aRagNow[i] := LIMIT(0.0, aRag[i], 1.0);
    END_IF
    IF aRun[i] AND Cmd[i].Rev THEN
        aRevT[i] := aRevT[i] + Tm.TS;
    ELSE
        IF aRevT[i] >= 8.0 AND NOT Sticky THEN
            aRagNow[i] := MAX(aRagNow[i] - C.rag_clear, 0.0);
        END_IF
        aRevT[i] := 0.0;
    END_IF
    rX := F.P[i].Spd / 100.0;
    aH[i] := SEL(aRun[i] AND NOT Cmd[i].Rev, 0.0, stPar.H0 * rX * rX * (1.0 - 0.5 * aRagNow[i]));
    IF i = Loose THEN
        aH[i] := 0.0;
    END_IF
    rHi := MAX(rHi, aH[i]);
END_FOR

// the head at which the pumps give what the main takes; a pump below it gives nothing (check valve)
rHead := rStat;
IF rHi > rStat THEN
    rLo := rStat;
    FOR n := 1 TO 20 DO
        rHead := 0.5 * (rLo + rHi);
        rSum := -SQRT((rHead - rStat) / rK);
        FOR i := 1 TO 3 DO
            IF aH[i] > rHead THEN
                rSum := rSum + SQRT((aH[i] - rHead) / rA);
            END_IF
        END_FOR
        IF rSum > 0.0 THEN
            rLo := rHead;
        ELSE
            rHi := rHead;
        END_IF
    END_FOR
END_IF
rSnore := LIMIT(0.0, LREAL_TO_REAL(Lvl - C.pump_intake) / (C.snore - C.pump_intake), 1.0); // below the snore level it draws air
QOut := 0.0;
FOR i := 1 TO 3 DO
    aQ[i] := SEL(aH[i] > rHead, 0.0, SQRT(MAX(aH[i] - rHead, 0.0) / rA) * rSnore);
    QOut := QOut + aQ[i];
    rX := F.P[i].Spd / 100.0;
    F.P[i].Pwr := 0.0;
    IF aRun[i] THEN
        F.P[i].Pwr := 9.81 * aQ[i] * rHead / 1000.0 / 0.62 + rX * rX * rX + SEL(Cmd[i].Rev, 10.0, 0.0) * aRagNow[i] * rX * rX;
    END_IF
    F.P[i].Cur := F.P[i].Pwr * 1000.0 / (1.7320508 * 400.0 * 0.85);
    IF NOT stPar.Vsd[i] THEN
        F.P[i].Pwr := -1.0; // no converter, no power signal
    END_IF
END_FOR

// weir; one step must not take the level below the crest
QOvf := 0.0;
IF Lvl > C.weir_crest THEN
    rMax := (Lvl - C.weir_crest) * rArea * 1000.0 / Tm.TS + QIn - QOut;
    QOvf := LREAL_TO_REAL(LIMIT(0.0, 1840.0 * C.weir_width * (Lvl - C.weir_crest) * SQRT(Lvl - C.weir_crest), MAX(rMax, 0.0)));
END_IF
Lvl := MAX(Lvl + (QIn - QOut - QOvf) / 1000.0 / rArea * Tm.TS, 0.0);
IF rForce >= 0.0 THEN
    Lvl := rForce;
END_IF
VIn := VIn + QIn * Tm.TS / 1000.0;
VOut := VOut + QOut * Tm.TS / 1000.0;
VOvf := VOvf + QOvf * Tm.TS / 1000.0;

// instruments: flow with 1 % noise, pressure 3.5 m above the floor, transmitter, floats
nSeed := (nSeed * 8121 + 28411) MOD 134456;
F.Flow := QOut * (0.99 + 0.02 * UDINT_TO_REAL(nSeed) / 134456.0);
F.Press := 9.81 * (stPar.ZOut - C.gauge_height + rK * QOut * QOut);
IF LtFreeze AND NOT xFrzOld THEN
    rFrz := F.LtMa;
END_IF
xFrzOld := LtFreeze;
F.LtMa := SEL(LtFreeze, MIN(4.0 + 4.0 * LREAL_TO_REAL(Lvl), 20.5), rFrz);
IF LtLow THEN
    F.LtMa := 3.0;
END_IF
F.HiFloat := Lvl >= C.high_float OR HiStuck;
F.LoFloat := (Lvl >= C.low_float OR LoHigh) AND NOT LoStuck;
F.OvfSens := Lvl >= C.weir_crest;
F.FlowOk := NOT FlowSt;
IF FlowZero THEN
    F.Flow := 0.0;
END_IF
rSpd1 := F.P[1].Spd;
IF NOT SpdStick THEN
    rStick := rSpd1;
END_IF
F.P[1].Spd := rStick;
CASE NanAt OF
    1: F.Flow := XNan;
    2: F.Press := XNan;
    3: F.LtMa := XNan;
    4: F.P[1].Cur := XNan;
    5: F.P[1].Spd := XNan;
    6: F.P[1].Pwr := XNan;
END_CASE
END_FUNCTION_BLOCK

// Telemetry of one station, both ends in one block: a message with all values on a change beyond a dead band (at most one a second), every
// 60 s, and at once when the link is back. Without the link the overview keeps the last values and their age grows.
FUNCTION_BLOCK FB_TLM
VAR_INPUT
    Tx : ST_Tlm; // in the station
    Link : BOOL := TRUE;
    TS : REAL;
END_VAR
VAR_OUTPUT
    Rx : ST_Tlm; // in the overview and in the station upstream
    Age : LREAL;
    Stale : BOOL;
    Sent : DINT;
END_VAR
VAR
    xLinkOld : BOOL;
    xChg : BOOL;
END_VAR
F_FixL(ADR(Age), 0.0, 1.1E9, 1.0E9); // spoiled: old, until the next message
IF F_Fix(ADR(Rx.Lvl), -1.0E6, 1.0E6, Tx.Lvl) OR F_Fix(ADR(Rx.Flow), -1.0E6, 1.0E6, Tx.Flow) OR F_Fix(ADR(Rx.Press), -1.0E6, 1.0E6, Tx.Press) OR F_Fix(ADR(Rx.M3Day), -1.0E11, 1.0E11, 0.0)
    OR F_Fix(ADR(Rx.KwhDay), -1.0E11, 1.0E11, 0.0)
    OR F_Fix(ADR(Rx.LStop), -1.0E6, 1.0E6, Tx.LStop) OR F_Fix(ADR(Rx.LStart), -1.0E6, 1.0E6, Tx.LStart) OR F_Fix(ADR(Rx.LHigh), -1.0E6, 1.0E6, Tx.LHigh) THEN
    Age := 1.0E9;
END_IF
Age := MIN(Age + TS, 1.0E9);
xChg := ABS(Tx.Lvl - Rx.Lvl) > 0.02 OR ABS(Tx.Flow - Rx.Flow) > 1.0 OR ABS(Tx.Press - Rx.Press) > 5.0 OR Tx.State <> Rx.State OR Tx.NRun <> Rx.NRun
    OR Tx.NFault <> Rx.NFault OR Tx.Prio <> Rx.Prio OR Tx.High <> Rx.High
    OR Tx.LStop <> Rx.LStop OR Tx.LStart <> Rx.LStart OR Tx.LHigh <> Rx.LHigh;
IF Link AND ((xChg AND Age >= 0.999) OR Age >= C.tlm_heartbeat - 0.001 OR NOT xLinkOld) THEN
    Rx := Tx;
    Sent := Sent + 1;
    Age := 0.0;
END_IF
xLinkOld := Link;
Stale := Age > C.tlm_stale;
END_FUNCTION_BLOCK
