// What the pages show of a room. Nothing here is written by a page: that is Op, Cfg and the two controllers.
TYPE ST_RoomHmi :
STRUCT
    T : REAL;
    CO2 : REAL;
    RH : REAL;
    TBad : BOOL; // faulted: the number is the last good one, do not show it
    TWait : BOOL; // no value yet since the start: the valves are shut, not in the fault position
    CO2Bad : BOOL;
    RHBad : BOOL;
    Pir : BOOL;
    PirOk : BOOL;
    Hold : REAL; // s the room still counts as occupied without movement
    Mode : INT; // 1 occupied, 2 standby, 3 unoccupied
    Forced : BOOL; // by the operator
    OvrLeft : REAL; // h until a forced mode ends; 0 = it does not
    SpH : REAL; // set values in force
    SpC : REAL;
    Comfort : INT; // -1 below the heating set value, 0 comfortable, 1 above the cooling set value
    Hv : REAL; // % to the valves
    Cv : REAL;
    HvMan : BOOL;
    CvMan : BOOL;
    Ilk : BOOL; // one valve holds the other shut
    Guard : BOOL; // the condensation guard holds a wanted cooling back
    GuardOn : BOOL; // it is on, wanted or not
    Dew : REAL; // °C
    QSp : REAL; // l/s
    Q : REAL;
    QOk : BOOL;
    QMin : REAL; // of the mode
    QMax : REAL;
    QWhy : INT; // what asks for the airflow: 0 minimum, 1 CO2, 2 cooling, 3 humidity, 4 fallback for a faulted sensor
    Damper : REAL;
    DamperOk : BOOL;
    TSup : REAL;
    TSupOk : BOOL;
    AlmCO2 : BOOL;
    AlmTemp : BOOL;
    AlmSens : BOOL;
    AlmVav : BOOL;
    AlmCond : BOOL;
    AlmHv : BOOL;
    AlmCv : BOOL;
    AlmLink : BOOL;
    AlmW : WORD; // the eight alarms as bits, in this order: CO2, temperature, sensor, airflow, condensation, heating valve, cooling valve, input
    WrnFlat : BOOL; // maintenance: a sensor value stands still
    nAlm : INT; // alarms on
    Unack : BOOL;
    Acked : BOOL; // acknowledged in this pass
    Rogue : BOOL; // left out of the pressure reset
    ParLim : BOOL; // a pair of set values is too close; the block uses a safe one
    ParCut : BOOL; // in the last minute a setting was no number or outside its limits, and was put back or cut
    TrLo : REAL; // trend: scale, and points for polylines of 320 x 200
    TrHi : REAL;
    PtsT : STRING(1287);
    PtsH : STRING(1287);
    PtsC : STRING(1287);
END_STRUCT
END_TYPE

// One conference room: occupancy and mode, sensor checks, heating and cooling valve, airflow, alarms. All rooms are instances of this block.
// PERSISTENT: Op, Cfg, the two controllers' settings, the age of a forced mode, the hold of the occupancy, the trend.
FUNCTION_BLOCK FB_ROOM
VAR_INPUT
    Par : ST_RoomPar;
    Fld : ST_RoomIn;
    TS : REAL := 0.5; // s since the last call
    Utc : LREAL; // s, 0 = no valid clock
    LatchRst : BOOL; // pulse: clears BothOpen
END_VAR
VAR_INPUT PERSISTENT
    Op : ST_RoomSet;
    Cfg : ST_RoomCfg;
END_VAR
VAR_OUTPUT
    Hv : REAL; // heating valve, %
    Cv : REAL; // cooling valve, %
    QSp : REAL; // airflow set value to the VAV box, l/s
    AirReq : BOOL; // the mode is occupied: the air handling unit must run
    BothOpen : BOOL; // latched: both valves were open in the same pass. Must never come
    H : ST_RoomHmi;
    HvPid : LibPid;
    CvPid : LibPid;
    SnT : FB_SENS := (Lo := 0.0, Hi := 50.0, LimH := 50.0, FlatBand := 0.1);
    SnC : FB_SENS := (Lo := 250.0, Hi := 5000.0, FlatBand := 1.0);
    SnH : FB_SENS := (Lo := 0.0, Hi := 105.0, LimH := 105.0, FlatBand := 0.1);
END_VAR
VAR PERSISTENT
    xSet : BOOL; // the controllers have their first settings
    rOvrAge : LREAL; // s
    nOvrOld : INT;
    rHold : LREAL; // s
END_VAR
VAR
    fbOp : FB_GUARD;
    fbCfg : FB_GUARD;
    fbTrend : FB_TREND;
    fbCut : FB_SHOW;
    fbDewOn : FB_DLY;
    fbDewOff : FB_DLY;
    fbCond : FB_DLY;
    fbTemp : FB_DLY;
    fbVav : FB_DLY;
    fbLink : FB_DLY;
    fbRogue : FB_DLY;
    xInit : BOOL;
    nMode : INT;
    rStab : LREAL; // s in this mode
    rAhu : LREAL; // s the unit runs
    xHDem : BOOL; // the temperature asks for heating
    xCDem : BOOL;
    xHBlk : BOOL; // something else decides about the heating valve
    xCBlk : BOOL;
    xHTrkOld : BOOL := TRUE; // the controller tracked in the last pass
    xHIdle : BOOL; // nobody asks for this valve: its controller tracks until somebody does
    fbHIdle : FB_DLY;
    rSpHOld : REAL;
    xCTrkOld : BOOL := TRUE; // the controller tracked in the last pass
    xCIdle : BOOL; // nobody asks for this valve: its controller tracks until somebody does
    fbCIdle : FB_DLY;
    rSpCOld : REAL;
    rHLet : REAL; // %, where the first demand starts: the valve when the hand, a fault or the other valve let go of it, or the output kept over a restart
    rCLet : REAL;
    fbStart : FB_DLY;
    fbUp : FB_DLY;
    fbUpEnd : FB_DLY;
    rUpRef : REAL; // temperature from which the next move counts
    xMove : BOOL;
    xUp : BOOL; // the temperature has been good and quiet for SETTLE since the start: the controllers may decide
    fbStop : FB_DLY; // samples that are missing for longer than MISS
    fbNoQ : FB_DLY;
    fbNoP : FB_DLY;
    fbNoDmp : FB_DLY;
    fbLnkOk : FB_DLY;
    xLnkBad : BOOL;
    xHManOld : BOOL;
    xCManOld : BOOL;
    xCForce : BOOL;
    xCAsk : BOOL; // the operator wants the cooling valve open, guard or not
    xDew : BOOL; // dew point too near
    xGuard : BOOL;
    xRun : BOOL;
    xQ : BOOL;
    xDmp : BOOL;
    xTSup : BOOL;
    xP : BOOL;
    rP : REAL;
    nOld : WORD;
    nNow : WORD;
END_VAR
VAR CONSTANT
    IDLE : REAL := 120.0; // s without demand before a valve controller lets go of its integral
    QUIET : REAL := 0.2; // K: a filtered temperature that goes further than this within SETTLE is still on its way
    UPMAX : REAL := 120.0; // s with a good temperature after which the controllers decide, quiet or not
    SETTLE : REAL := 15.0; // s with a good and quiet temperature after a start before a controller takes its integral from it: the filter of 2 s has forgotten the first reading
    MISS : REAL := 5.0; // s: a sample that is missing for a shorter time starts no delay again
    REST : REAL := 150.0; // s after a start in which the sensors come up and the guard lets go: the outputs kept over the restart stay
END_VAR
VAR_TEMP // no client reaches these
    oOp : ST_RoomSet; // the settings as this pass uses them: Op and Cfg themselves can be written in the middle of it
    oCfg : ST_RoomCfg;
    nOvrIn : INT;
    nOvr : INT;
    xNew : BOOL; // the buttons of this pass, cleared only when they were seen
    xAck : BOOL;
    xRst : BOOL;
    nM : INT;
    xHMan : BOOL; // the valve is by hand
    xCMan : BOOL;
    rHOut : REAL; // what the controllers gave, checked
    rP2 : REAL; // the P part against the start value, %
    xLnkOk : BOOL;
    rCOut : REAL;
    rSpH : REAL;
    rSpC : REAL;
    rMin : REAL;
    rSpan : REAL;
    rAsk : REAL;
    rCO2Hi : REAL;
    xTrk : BOOL;
    rTrk : REAL;
END_VAR
// ---- settings: numbers inside their limits before anything uses them
fbOp(pX := ADR(Op), nX := C.nSet, pLim := ADR(C.setLim), pUse := ADR(oOp));
fbCfg(pX := ADR(Cfg), nX := C.nCfg, pLim := ADR(C.cfgLim), pUse := ADR(oCfg));
nOvrIn := Op.ModeOvr;
nOvr := SEL(nOvrIn < 0 OR nOvrIn > 3, nOvrIn, 0); // anything else is automatic
xNew := Op.OvrNew;
IF xNew THEN
    Op.OvrNew := FALSE;
END_IF
xAck := Op.Ack;
IF xAck THEN
    Op.Ack := FALSE;
END_IF
xRst := LatchRst;
IF xRst THEN
    LatchRst := FALSE;
END_IF
// ---- memory. What the room acts on comes back from the last value the page got, not from 0: nobody loses heating or air by it
F_FixL(ADR(rOvrAge), 0.0, 1.0E9, SEL(H.Forced AND F_Num(H.OvrLeft, 0.0) > 0.0, 0.0, LIMIT(0.0, oCfg.OvrTime - F_Num(H.OvrLeft, 0.0), 72.0) * 3600.0));
F_FixL(ADR(rHold), 0.0, 1.0E5, LIMIT(0.0, F_Num(H.Hold, 0.0), 1.0E5));
F_FixL(ADR(rStab), 0.0, 1.0E9, 0.0);
F_FixL(ADR(rAhu), 0.0, 1.0E9, 0.0);
F_Fix(ADR(Hv), 0.0, 100.0, LIMIT(0.0, F_Num(H.Hv, 0.0), 100.0));
F_Fix(ADR(Cv), 0.0, 100.0, LIMIT(0.0, F_Num(H.Cv, 0.0), 100.0));
F_Fix(ADR(HvPid.Out), 0.0, 100.0, Hv); // compared below before the controller has put it right itself
F_Fix(ADR(CvPid.Out), 0.0, 100.0, Cv);
F_Fix(ADR(rHLet), 0.0, 100.0, 0.0);
F_Fix(ADR(rCLet), 0.0, 100.0, 0.0);
F_Fix(ADR(rP), -50.0, 2000.0, 0.0);
F_Fix(ADR(H.Q), 0.0, 5000.0, 0.0);
F_Fix(ADR(H.Damper), 0.0, 100.0, 0.0);
F_Fix(ADR(H.TSup), -10.0, 60.0, 0.0);
IF NOT xSet THEN
    xSet := TRUE;
    Tune(P := HvPid);
    Tune(P := CvPid);
END_IF
nM := HvPid.OpMode; // a valve is by hand or automatic; the controller's cascade has no source here
xHMan := nM = 1;
IF nM <> 1 AND nM <> 2 THEN
    HvPid.OpMode := 2;
END_IF
nM := CvPid.OpMode;
xCMan := nM = 1;
IF nM <> 1 AND nM <> 2 THEN
    CvPid.OpMode := 2;
END_IF
HvPid.Dir := FALSE;
CvPid.Dir := TRUE;
HvPid.Sim := FALSE; // what belongs to this block, not to a client
CvPid.Sim := FALSE;

// ---- occupancy and mode
H.PirOk := Fld.Pir.Ok;
H.Pir := Fld.Pir.Ok AND Fld.Pir.Val;
IF H.Pir THEN
    rHold := oCfg.PirOff;
ELSE
    rHold := LIMIT(0.0, rHold - TS, oCfg.PirOff);
END_IF
IF nOvr <> nOvrOld OR xNew THEN
    nOvrOld := nOvr;
    rOvrAge := 0.0;
END_IF
IF nOvr > 0 AND oCfg.OvrTime > 0.0 THEN
    rOvrAge := rOvrAge + TS;
    IF rOvrAge >= oCfg.OvrTime * 3600.0 THEN
        nOvr := 0;
        nOvrOld := 0;
        rOvrAge := 0.0;
    END_IF
END_IF
IF nOvr <> nOvrIn THEN
    Op.ModeOvr := nOvr;
END_IF
nMode := nOvr;
IF nMode = 0 THEN
    nMode := SEL(H.Pir OR rHold > 0.0, SEL(Fld.Sched, 3, 2), 1);
END_IF
IF nMode <> H.Mode THEN
    rStab := 0.0;
ELSE
    rStab := MIN(rStab + TS, 1.0E6);
END_IF
H.Mode := nMode;
AirReq := nMode = 1;

// ---- set values in force
CASE nMode OF
    1:
        rSpH := oOp.HOcc;
        rSpC := oOp.COcc;
        rMin := Par.QOcc;
    2:
        rSpH := oOp.HStby;
        rSpC := oOp.CStby;
        rMin := Par.QStby;
ELSE
    rSpH := oOp.HUnocc;
    rSpC := oOp.CUnocc;
    rMin := Par.QUnocc;
END_CASE
H.ParLim := rSpC < rSpH + 1.0 OR oOp.CO2Lim < oOp.CO2Sp + 50.0;
rSpC := MAX(rSpC, rSpH + 1.0);
IF nMode <> 3 THEN
    rSpH := rSpH + oOp.Offset;
    rSpC := rSpC + oOp.Offset;
END_IF

// ---- sensors and links
// the fixed numbers too go in at every call: a client can write the inputs of an inner block
SnT(Fld := Fld.T, Lo := 0.0, Hi := 50.0, LimH := 50.0, DlyH := 0.0, HystH := 0.0, FlatBand := 0.1, BadDly := oCfg.SensDly, StaleT := oCfg.StaleT, FlatH := oCfg.FlatH, Occ := nMode = 1, TS := TS);
SnC(Fld := Fld.CO2, Lo := 250.0, Hi := 5000.0, FlatBand := 1.0, LimH := oCfg.CO2Alm, DlyH := oCfg.CO2Dly, HystH := 50.0, BadDly := oCfg.SensDly, StaleT := oCfg.StaleT, FlatH := oCfg.FlatH, Occ := nMode = 1, TS := TS);
SnH(Fld := Fld.RH, Lo := 0.0, Hi := 105.0, LimH := 105.0, DlyH := 0.0, HystH := 0.0, FlatBand := 0.1, BadDly := oCfg.SensDly, StaleT := oCfg.StaleT, FlatH := oCfg.FlatH, Occ := nMode = 1, TS := TS);
xQ := F_Good(Fld.Q, -20.0, 5000.0); // a little out of range is a zero error, not a dead link
xDmp := F_Good(Fld.Damper, -5.0, 105.0);
xTSup := F_Good(Fld.TSup, -10.0, 60.0);
xP := F_Good(Fld.PDuct, -50.0, 2000.0);
IF xQ THEN
    H.Q := MAX(F_Num(Fld.Q.Val, 0.0), 0.0);
END_IF
IF xDmp THEN
    H.Damper := LIMIT(0.0, F_Num(Fld.Damper.Val, 0.0), 100.0);
END_IF
IF xTSup THEN
    H.TSup := F_Num(Fld.TSup.Val, H.TSup);
END_IF
IF xP THEN
    rP := F_Num(Fld.PDuct.Val, rP);
END_IF
xRun := Fld.Run.Ok AND Fld.Run.Val;
fbStop(X := NOT xRun, DLY := MISS, TS := TS); // a sample that is missing is no stop
fbNoQ(X := NOT xQ, DLY := MISS, TS := TS);
fbNoP(X := NOT xP, DLY := MISS, TS := TS);
fbNoDmp(X := NOT xDmp, DLY := MISS, TS := TS);
IF xRun THEN
    rAhu := MIN(rAhu + TS, 1.0E6);
ELSIF fbStop.Q THEN
    rAhu := 0.0;
END_IF

// ---- condensation guard; humidity or temperature faulted = on
H.Dew := F_Dew(SnT.V, SnH.V);
IF H.Dew >= oCfg.ChwT - oCfg.DewMar THEN
    xDew := TRUE;
ELSIF H.Dew < oCfg.ChwT - oCfg.DewMar - 0.5 THEN
    xDew := FALSE;
END_IF
fbDewOn(X := xDew AND NOT xGuard, DLY := oCfg.DewDly, TS := TS);
fbDewOff(X := NOT xDew AND NOT SnT.Bad AND NOT SnH.Bad AND xGuard, DLY := oCfg.DewDly, TS := TS);
xGuard := (xGuard AND NOT fbDewOff.Q) OR fbDewOn.Q OR SnT.Bad OR SnH.Bad OR (NOT xInit AND xDew);

// ---- the two valves. A controller controls only while its valve is free. By hand, on a fault, held shut by the other one's hand or by the guard it
// tracks the value that really goes to the valve, one pass longer than that lasts, so it leaves from there without a step towards open.
// Without demand it tracks its start value too (0 after normal running), but only after IDLE: one wrong reading inside the range of the sensor looks like "no demand" for a moment, and
// tracking throws the integral away that carries the load. Until then the valve is shut and the controller keeps its integral. Once it is
// idle it stays so until there is demand. When a change of the set value brings the demand, it starts with its P part and not from 0.
// Let go by the hand, a fault or a restart without demand, the valve shuts at once, but its load is not forgotten: the first demand starts from
// where the valve was (rHLet), less what the integral would have lost since then. A plain PI does not integrate while its output is at 0, so the
// value wears off only while it is larger than the P part. IDLE does not end it. After normal running there is nothing to keep: with no demand for that long the valve itself was at 0.
// After a start both controllers track their value until xUp: one wrong first reading would set the filter, and with it the integral. A temperature that
// still moves starts these 15 s again, for 120 s at most. A sensor that stands still at a wrong value for longer than 15 s is believed.
// IDLE counts only while the controller decides, not during a fault.
fbStart(X := TRUE, DLY := REST, TS := TS);
IF NOT xInit THEN
    rHLet := LIMIT(0.0, F_Num(HvPid.OpOut, 0.0), 100.0);
    rCLet := LIMIT(0.0, F_Num(CvPid.OpOut, 0.0), 100.0);
END_IF
F_Fix(ADR(rUpRef), 0.0, 50.0, SnT.V);
xMove := ABS(SnT.V - rUpRef) > QUIET;
IF xMove THEN
    rUpRef := SnT.V;
END_IF
fbUp(X := NOT SnT.Bad AND NOT SnT.Wait AND NOT xMove, DLY := SETTLE, TS := TS);
fbUpEnd(X := NOT SnT.Bad AND NOT SnT.Wait, DLY := UPMAX, TS := TS);
xUp := xUp OR fbUp.Q OR fbUpEnd.Q;
xHDem := SnT.V < rSpH;
xCDem := SnT.V > rSpC;
xCAsk := xCMan AND F_Num(CvPid.OpOut, 0.0) > 0.5;
xCForce := xCAsk AND NOT xGuard;

xHBlk := SnT.Bad OR (NOT xHMan AND (xCForce OR xCDem));
fbHIdle(X := NOT xHMan AND NOT SnT.Bad AND NOT xHDem AND (xCDem OR F_Num(HvPid.Out, 0.0) <= 0.5), DLY := IDLE, TS := TS);
xTrk := NOT xUp OR SnT.Bad OR xCForce OR fbHIdle.Q OR (NOT xHDem AND (xHTrkOld OR xHManOld));
rTrk := rHLet;
IF xUp AND xHIdle AND xHDem AND rSpH > F_Num(rSpHOld, rSpH) THEN
    rTrk := MAX(rHLet, LIMIT(0.0, F_Num(HvPid.Kp, 0.0) * (rSpH - SnT.V) * 2.0, 100.0)); // span 50 K
END_IF
// limits that no page shows go in at every call: a wrong one, written by a client, would hold a valve open. SpExt: a written OpMode 3 is Auto for that pass
HvPid(BadAct := 1, SafeOut := 0.0, DevLim := 100.0, DevDly := 60.0, // in every call: an input that is left out keeps what a client writes into it. Only OpReset and OpAck are not here: the block clears them itself
    PvLo := 0.0, PvHi := 50.0, SpLo := 0.0, SpHi := 50.0, SpRate := 0.0, Td := 0.0, OutLo := 0.0, OutHi := 100.0, SpExt := rSpH,
    Pv := SnT.V, PvBad := SnT.Bad, OpSp := rSpH, TrkOn := NOT xHMan AND (xTrk OR xHTrkOld OR xHManOld), TrkVal := rTrk, TS := TS);
xHTrkOld := xTrk AND NOT xHMan;
xHIdle := xHTrkOld AND NOT xHDem AND NOT SnT.Bad;
xHManOld := xHMan;
rSpHOld := rSpH;
rHOut := F_Num(HvPid.Out, Hv);
IF SnT.Wait THEN
    Hv := 0.0;
ELSIF SnT.Bad THEN
    Hv := oCfg.HvFault;
ELSIF xHBlk OR rHOut <= 0.5 OR (NOT xHMan AND xTrk AND NOT xHDem) THEN // open means above 0.5 %, everywhere
    Hv := 0.0;
ELSE
    Hv := rHOut;
END_IF
IF xTrk AND NOT xHMan AND NOT SnT.Bad AND NOT xCForce THEN // let go, no demand yet, or just started
    rP2 := F_Num(HvPid.Kp, 0.0) * 2.0 * (SnT.V - rSpH);
    IF xUp AND NOT xHDem AND rHLet > rP2 THEN
        rHLet := LIMIT(0.0, rHLet - rP2 * TS / MAX(F_Num(HvPid.Ti, 1.0), 1.0), 100.0);
    END_IF
ELSIF xHMan OR xUp THEN // before that the fault position of a late sensor does not replace the load kept over the restart
    rHLet := Hv;
END_IF

xCBlk := SnT.Bad OR xGuard OR Hv > 0.0 OR (NOT xCMan AND xHDem);
fbCIdle(X := NOT xCMan AND NOT SnT.Bad AND NOT xGuard AND NOT xCDem AND (xHDem OR F_Num(CvPid.Out, 0.0) <= 0.5), DLY := IDLE, TS := TS);
xTrk := NOT xUp OR SnT.Bad OR xGuard OR (xHMan AND Hv > 0.0) OR fbCIdle.Q OR (NOT xCDem AND (xCTrkOld OR xCManOld));
rTrk := rCLet;
IF xUp AND xCIdle AND xCDem AND rSpC < F_Num(rSpCOld, rSpC) THEN
    rTrk := MAX(rCLet, LIMIT(0.0, F_Num(CvPid.Kp, 0.0) * (SnT.V - rSpC) * 2.0, 100.0));
END_IF
CvPid(BadAct := 1, SafeOut := 0.0, DevLim := 100.0, DevDly := 60.0, // in every call: an input that is left out keeps what a client writes into it. Only OpReset and OpAck are not here: the block clears them itself
    PvLo := 0.0, PvHi := 50.0, SpLo := 0.0, SpHi := 50.0, SpRate := 0.0, Td := 0.0, OutLo := 0.0, OutHi := 100.0, SpExt := rSpC,
    Pv := SnT.V, PvBad := SnT.Bad, OpSp := rSpC, TrkOn := NOT xCMan AND (xTrk OR xCTrkOld OR xCManOld), TrkVal := rTrk, TS := TS);
xCTrkOld := xTrk AND NOT xCMan;
xCIdle := xCTrkOld AND NOT xCDem AND NOT SnT.Bad AND NOT xGuard;
xCManOld := xCMan;
rSpCOld := rSpC;
rCOut := F_Num(CvPid.Out, Cv);
IF xCBlk OR rCOut <= 0.5 OR (NOT xCMan AND xTrk AND NOT xCDem) THEN
    Cv := 0.0;
ELSE
    Cv := rCOut;
END_IF
IF xTrk AND NOT xCMan AND NOT SnT.Bad AND NOT xGuard AND NOT (xHMan AND Hv > 0.0) THEN
    rP2 := F_Num(CvPid.Kp, 0.0) * 2.0 * (rSpC - SnT.V);
    IF xUp AND NOT xCDem AND rCLet > rP2 THEN
        rCLet := LIMIT(0.0, rCLet - rP2 * TS / MAX(F_Num(CvPid.Ti, 1.0), 1.0), 100.0);
    END_IF
ELSIF xCMan OR (fbStart.Q AND xUp) OR NOT (SnT.Bad OR xGuard) THEN // the guard is on until both sensors have been good for a minute
    rCLet := Cv;
END_IF
BothOpen := (BothOpen AND NOT xRst) OR (Hv > 0.5 AND Cv > 0.5);

// ---- airflow: the largest of the demands
rSpan := Par.QMax - rMin;
QSp := rMin;
H.QWhy := 0;
IF SnC.Bad THEN // fallback: the minimum plus half the span when occupied
    rAsk := rMin + SEL(nMode = 1, 0.0, 0.5) * rSpan;
    H.QWhy := 4;
ELSE
    rCO2Hi := MAX(oOp.CO2Lim, oOp.CO2Sp + 50.0);
    rAsk := rMin + rSpan * LIMIT(0.0, (SnC.V - oOp.CO2Sp) / (rCO2Hi - oOp.CO2Sp), 1.0);
    H.QWhy := SEL(rAsk > rMin + 0.1, 0, 1);
END_IF
QSp := MAX(QSp, rAsk);
IF SnH.Bad THEN
    rAsk := rMin + SEL(nMode = 1, 0.0, 0.5) * rSpan;
ELSE
    rAsk := rMin + rSpan * LIMIT(0.0, (SnH.V - oOp.RhLim) / 10.0, 1.0);
END_IF
IF rAsk > QSp THEN
    QSp := rAsk;
    H.QWhy := SEL(SnH.Bad, 3, 4);
END_IF
IF NOT xTSup OR H.TSup < SnT.V - 1.0 THEN // supply air that is no colder than the room does not help the cooling
    rAsk := rMin + rSpan * LIMIT(0.0, (Cv - 80.0) / 20.0, 1.0);
    IF rAsk > QSp THEN
        QSp := rAsk;
        H.QWhy := 2;
    END_IF
END_IF
QSp := LIMIT(0.0, QSp, Par.QMax);

// ---- alarms
H.AlmCO2 := SnC.A.H AND NOT SnC.Bad;
fbTemp(X := NOT SnT.Bad AND rStab >= oCfg.ModeHold AND (SnT.V < rSpH - oCfg.TempDev OR SnT.V > rSpC + oCfg.TempDev), DLY := oCfg.TempDly, TS := TS);
H.AlmTemp := fbTemp.Q;
H.AlmSens := (SnT.Bad AND NOT SnT.Wait) OR (SnC.Bad AND NOT SnC.Wait) OR (SnH.Bad AND NOT SnH.Wait);
fbVav(X := NOT fbNoQ.Q AND NOT fbStop.Q AND rAhu >= oCfg.AhuDly AND NOT fbNoP.Q AND rP >= oCfg.VavPMin AND ABS(H.Q - QSp) > MAX(oCfg.VavDev / 100.0 * QSp, 0.1 * Par.QMax),
    DLY := oCfg.VavDly, TS := TS);
H.AlmVav := fbVav.Q;
H.Guard := xGuard AND NOT SnT.Bad AND (xCAsk OR (NOT xCMan AND xCDem)); // a valve shut by hand is held by nobody else
fbCond(X := H.Guard AND xDew AND NOT SnH.Bad, DLY := 60.0, TS := TS);
H.AlmCond := fbCond.Q;
H.AlmHv := Fld.HvFlt;
H.AlmCv := Fld.CvFlt;
xLnkOk := xQ AND xDmp AND xTSup AND xP AND Fld.Run.Ok AND Fld.Pir.Ok;
fbLnkOk(X := xLnkOk, DLY := MISS, TS := TS); // one good sample is no link, one missing sample no fault
xLnkBad := NOT xLnkOk OR (xLnkBad AND NOT fbLnkOk.Q);
fbLink(X := xLnkBad, DLY := oCfg.LinkDly, TS := TS);
H.AlmLink := fbLink.Q;
H.WrnFlat := SnT.Flat OR SnC.Flat OR SnH.Flat;
fbRogue(X := NOT fbNoDmp.Q AND H.Damper > 95.0 AND H.AlmVav, DLY := oCfg.RogueT, TS := TS);
H.Rogue := fbRogue.Q OR SnT.Bad OR SnC.Bad OR SnH.Bad;
nNow := 0;
nNow.0 := H.AlmCO2;
nNow.1 := H.AlmTemp;
nNow.2 := H.AlmSens;
nNow.3 := H.AlmVav;
nNow.4 := H.AlmCond;
nNow.5 := H.AlmHv;
nNow.6 := H.AlmCv;
nNow.7 := H.AlmLink;
H.Acked := xAck;
H.Unack := (H.Unack AND NOT xAck) OR (nNow AND NOT nOld) <> 0;
nOld := nNow;
H.AlmW := nNow;
H.nAlm := BOOL_TO_INT(H.AlmCO2) + BOOL_TO_INT(H.AlmTemp) + BOOL_TO_INT(H.AlmSens) + BOOL_TO_INT(H.AlmVav) + BOOL_TO_INT(H.AlmCond) + BOOL_TO_INT(H.AlmHv)
    + BOOL_TO_INT(H.AlmCv) + BOOL_TO_INT(H.AlmLink);

// ---- for the pages
fbCut(X := fbOp.Cut OR fbCfg.Cut OR HvPid.ParLim OR CvPid.ParLim, TS := TS);
H.ParCut := fbCut.Q;
H.T := SnT.V;
H.CO2 := SnC.V;
H.RH := MIN(SnH.V, 100.0);
H.TBad := SnT.Bad;
H.TWait := SnT.Wait;
H.CO2Bad := SnC.Bad;
H.RHBad := SnH.Bad;
H.Hold := LREAL_TO_REAL(rHold);
H.Forced := nOvr > 0;
H.OvrLeft := 0.0;
IF H.Forced AND oCfg.OvrTime > 0.0 THEN
    H.OvrLeft := oCfg.OvrTime - LREAL_TO_REAL(rOvrAge / 3600.0);
END_IF
H.SpH := rSpH;
H.SpC := rSpC;
H.Comfort := SEL(SnT.V > rSpC + 0.5, SEL(SnT.V < rSpH - 0.5, 0, -1), 1);
H.Hv := Hv;
H.Cv := Cv;
H.HvMan := xHMan;
H.CvMan := xCMan;
H.Ilk := NOT SnT.Bad AND ((xCForce AND NOT xHMan AND xHDem) OR (Hv > 0.0 AND NOT xGuard AND (xCForce OR (H.CvMan = FALSE AND xCDem))));
H.GuardOn := xGuard;
H.QSp := QSp;
H.QOk := xQ;
H.QMin := rMin;
H.QMax := Par.QMax;
H.DamperOk := xDmp;
H.TSupOk := xTSup;
fbTrend(T := SnT.V, Seen := SnT.Seen, SpH := rSpH, SpC := rSpC, Utc := Utc, TS := TS, H := H);
xInit := TRUE;
// First settings of a valve controller: % per K on a span of 50 K
METHOD Tune
VAR_IN_OUT
    P : LibPid;
END_VAR
P.OpMode := 2;
P.PvLo := 0.0;
P.PvHi := 50.0;
P.SpLo := 0.0;
P.SpHi := 50.0;
P.SpRate := 0.0;
P.Kp := C.Kp / 2.0;
P.Ti := C.Ti;
P.Td := 0.0;
P.DevLim := 100.0;
END_METHOD
END_FUNCTION_BLOCK
