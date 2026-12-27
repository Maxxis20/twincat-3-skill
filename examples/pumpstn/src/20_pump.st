// Capacity of one pump: ring of the last 10 measurements; the median of the first 10 is the baseline, of the current too.
// The mean of the last 10 against the baseline gives the warning and the alarm. PERSISTENT.
FUNCTION_BLOCK FB_CAPSTAT
VAR_INPUT
    Stb : BOOL; // Val is a new measurement in this pass
    Val : REAL; // l/s at 100 %
    Cur : REAL; // A at that moment
    Rst : BOOL; // a new pump or impeller: start again
END_VAR
VAR_OUTPUT PERSISTENT
    N : DINT; // measurements since the reset
    Base : REAL; // 0 = not known yet
    IBase : REAL;
END_VAR
VAR_OUTPUT
    Avg : REAL;
    Last : REAL;
    Rel : REAL; // % of the baseline, 0 = not known yet
    Warn : BOOL;
    Alm : BOOL;
END_VAR
VAR PERSISTENT
    aQ : ARRAY[1..10] OF REAL;
    aI : ARRAY[1..10] OF REAL;
END_VAR
VAR
    rSum : REAL;
END_VAR
VAR PERSISTENT
    rBaseK : REAL; // the baselines once more: they are measured only once
    rIBaseK : REAL;
END_VAR
VAR_TEMP // no client reaches these
    i : INT;
    n_ : INT;
END_VAR
Check();
IF Rst THEN
    N := 0;
    Base := 0.0;
    IBase := 0.0;
END_IF
IF Stb THEN
    FOR i := 10 TO 2 BY -1 DO
        aQ[i] := aQ[i - 1];
        aI[i] := aI[i - 1];
    END_FOR
    aQ[1] := Val;
    aI[1] := Cur;
    N := N + 1;
    IF N = 10 THEN
        Base := F_Median10(aQ);
        IBase := F_Median10(aI);
    END_IF
END_IF
rBaseK := Base;
rIBaseK := IBase;
n_ := DINT_TO_INT(MIN(N, 10));
rSum := 0.0;
FOR i := 1 TO n_ DO
    rSum := rSum + aQ[i];
END_FOR
Avg := SEL(n_ > 0, 0.0, rSum / MAX(n_, 1));
Last := SEL(n_ > 0, 0.0, aQ[1]);
Rel := SEL(Base > 0.0, 0.0, Avg / MAX(Base, 0.1) * 100.0);
Warn := Base > 0.0 AND Rel <= 100.0 - C.cap_warn_pct;
Alm := Base > 0.0 AND Rel <= 100.0 - C.cap_alm_pct;
// memory that is no number. The pump reads the baselines before it calls this block, so it calls this first
METHOD Check
VAR
    i : INT;
END_VAR
F_Fix(ADR(rBaseK), 0.0, 1.0E5, 0.0);
F_Fix(ADR(rIBaseK), 0.0, 1.0E5, 0.0);
F_Fix(ADR(Base), 0.0, 1.0E5, rBaseK);
F_Fix(ADR(IBase), 0.0, 1.0E5, rIBaseK);
F_Fix(ADR(Avg), 0.0, 1.0E5, 0.0);
FOR i := 1 TO 10 DO // a spoiled measurement: the mean of the last call, at a start the baseline; the base current
    F_Fix(ADR(aQ[i]), 0.0, 1.0E5, SEL(Avg > 0.0, Base, Avg));
    F_Fix(ADR(aI[i]), 0.0, 1.0E5, IBase);
END_FOR
END_METHOD
END_FUNCTION_BLOCK

FUNCTION F_Median10 : REAL
VAR_INPUT
    a : ARRAY[1..10] OF REAL; // a copy: it is sorted here
END_VAR
VAR
    i : INT;
    j : INT;
    rX : REAL;
END_VAR
FOR i := 1 TO 9 DO
    FOR j := 1 TO 10 - i DO
        IF a[j] > a[j + 1] THEN
            rX := a[j];
            a[j] := a[j + 1];
            a[j + 1] := rX;
        END_IF
    END_FOR
END_FOR
F_Median10 := (a[5] + a[6]) / 2.0;
END_FUNCTION

// One pump unit, with frequency converter (Vsd) or soft starter. The motor itself is LibMotor of the device library: modes, run command,
// feedback supervision, start limit, run hours. This block adds what a sewage pump needs around it:
// - thermal trip (fault 4 of the motor): automatic reset 15 min after the input is back; the 3rd trip in 24 h locks out
// - dry run: current below 50 % of what is expected at this speed for 10 s, or the low float: stop, again after 10 min, the 3rd is a fault
// - anti-ragging: flow below 50 % at full speed with the current of a loaded impeller: SEQ_Rag; a 4th time in 30 min = blocked
// - minimum run and rest; Force (the well is too full) passes over the rest and the start limit
// - counters, capacity. FaultCode: 1..4 of the motor (4 = thermal, waits for its reset), 5 converter, 10 thermal lockout, 11 dry run, 12 blocked,
//   13 no standstill in a cleaning, 14 kept out because its starts pull the supply down
FUNCTION_BLOCK FB_PUMP
VAR_INPUT
    Vsd : BOOL;
    Req : BOOL; // the station wants this pump
    SpdReq : REAL; // %
    Force : BOOL; // the well beats the motor
    NoMinRun : BOOL; // a pump-down ends at its level, not after the minimum run
    Supply : BOOL := TRUE;
    ManOk : BOOL := TRUE; // the supply can carry one more pump: permissive for a start by hand
    Volt : BOOL := TRUE; // voltage at the pumps: a drive without it is not ready, and that is no fault
    LoFloat : BOOL := TRUE;
    Full : BOOL; // the high float is lifted: little current is a shut main or a broken pump, no dry well. Such a stop is not counted
    Last : BOOL; // and no other pump could take over: it runs on
    KeepOut : BOOL; // pulse of the station: this pump pulls the supply down at its start; the block clears it
    F : ST_PumpField;
    NMin : REAL := 50.0; // lowest speed of the station, %
    QShare : REAL; // this pump's part of the flow, l/s
    FlowOk : BOOL := TRUE; // the flow meter can be believed
    CapStb : BOOL;
    CapVal : REAL;
    QNom : REAL := 35.0;
    INom : REAL := 23.0;
    Tm : ST_Time;
    OpStart : BOOL; // operator pulses; the block clears them
    OpStop : BOOL;
    OpReset : BOOL;
    OpAck : BOOL;
    OpCapRst : BOOL; // new capacity baseline, only in Off
END_VAR
VAR_INPUT PERSISTENT
    OpMode : INT := 2; // 0 Off, 1 Man, 2 Auto
    OpSpd : REAL := 100.0; // speed in Man, %
    MaxStarts : INT := 10; // in a sliding hour
END_VAR
VAR_OUTPUT
    Cmd : ST_PumpCmd;
    Running : BOOL;
    Avail : BOOL; // Auto, no fault, no waiting: the station can count on it
    Ready : BOOL; // and it may start now, or runs
    Busy : BOOL; // anti-ragging
    DrvWait : BOOL; // the drive is not ready, not yet for long enough to be a fault
    FbHang : BOOL; // the running feedback stays without a command, and the motor draws no current: it does not run. With current the contactor is welded
    Fault : BOOL; // needs an operator
    FaultCode : INT;
    State : INT; // 0 stopped, 1 running, 2 fault, 3 Off or Man, 4 cleaning, 5 waiting after a trip or a dry run, or for its drive, 6 motor rests
    StartLim : BOOL;
    StartWait : REAL; // s
    RestWait : REAL;
    ThWait : REAL;
    DryWait : REAL;
    SealWarn : BOOL;
    DryStop : BOOL;
    CapWarn : BOOL;
    CapAlm : BOOL;
    StartsHr : INT;
    RagCnt : INT; // cleaning cycles in 30 min
    ThTrips : INT; // in 24 h
    Pwr : REAL; // kW
    CurRel : REAL; // current in % of the expected
    RunHrs : REAL;
    Starts : DINT;
    M3Day : REAL;
    M3Tot : REAL;
    KwhDay : REAL;
    CapRel : REAL;
    CapBase : REAL;
    CapAvg : REAL;
    CapLast : REAL;
    CapN : DINT;
    SeqStep : INT;
    SeqTime : REAL;
END_VAR
VAR_OUTPUT PERSISTENT
    SupFlt : BOOL; // kept out, because its starts pull the supply down: until an operator resets it
    ThLock : BOOL;
    Blocked : BOOL;
    NoStop : BOOL; // no standstill seen in a cleaning cycle
    DryFlt : BOOL;
    DryCnt : INT; // dry-run stops in a row
    RagTot : DINT;
    StartsDay : DINT;
END_VAR
VAR
    Drv : LibMotor;
    Seq : SEQ_Rag;
    fbCap : FB_CAPSTAT;
    fbM3 : FB_TOTAL;
    fbKwh : FB_TOTAL;
    fbTrips : FB_HIST;
    fbCycles : FB_HIST;
    fbStarts : FB_HIST;
    fbThBack : FB_DLY;
    fbDry : FB_DLY;
    fbRetry : FB_DLY;
    fbRag : FB_DLY;
    fbRest : FB_DLY;
    fbRun : FB_DLY;
    xInit : BOOL;
    xRst : BOOL;
    xOvlOld : BOOL;
    xFbOld : BOOL;
    xCmdOld : BOOL;
    xThNew : BOOL;
    xDry : BOOL;
    xDryHold : BOOL; // stopped by a dry run, waits
    xRagNew : BOOL;
    xRagStart : BOOL;
    rDrvNo : REAL; // s without the ready contact of the drive; it runs back ten times as slowly. Below 0: the voltage has just come back
    xDrvFlt : BOOL;
    xProt : BOOL; // nothing holds the pump off
    xHold : BOOL; // minimum run
    xRev : BOOL;
    xAuto : BOOL;
    xRested : BOOL;
    rIBase : REAL;
    rQBase : REAL;
    rSpd : REAL;
    rN : REAL;
    rTgt : REAL;
    rRef : REAL; // speed reference after the ramp
    rManOk : REAL := 100.0; // the speed for Man in force
    rSeqT : REAL; // time in the step of the cleaning, once more
END_VAR
VAR_TEMP // the operator's values, read once
    rSpdIn : REAL;
    nModeIn : INT;
    nMaxIn : INT;
    nMax : INT; // starts in an hour, 1 to 32: an index
    xSta : BOOL; // the buttons of this pass. Each is cleared only when it was seen: one that is pressed in the meantime stays for the next pass
    xSto : BOOL;
    xRes : BOOL;
    xAck : BOOL;
    xCap : BOOL;
END_VAR
xSta := OpStart;
IF xSta THEN
    OpStart := FALSE;
END_IF
xSto := OpStop;
IF xSto THEN
    OpStop := FALSE;
END_IF
xRes := OpReset;
IF xRes THEN
    OpReset := FALSE;
END_IF
xAck := OpAck;
IF xAck THEN
    OpAck := FALSE;
END_IF
xCap := OpCapRst;
IF xCap THEN
    OpCapRst := FALSE;
END_IF
rSpdIn := OpSpd;
nModeIn := OpMode;
nMaxIn := MaxStarts;
nMax := LIMIT(1, nMaxIn, 32);
IF NOT xInit THEN // a protection that is open at the start is no new trip; a pump comes up rested
    xOvlOld := F.OvlOk;
    xFbOld := F.RunFb;
    xRested := TRUE;
    xInit := TRUE;
END_IF
// memory that is no number: the speed goes on from what the converter got last, everything else starts again
F_Fix(ADR(rRef), 0.0, 100.0, F_Num(Cmd.Spd, F_Num(F.Spd, 100.0)));
F_Fix(ADR(rManOk), 0.0, 100.0, F_Num(rSpdIn, 100.0));
F_Fix(ADR(rSeqT), 0.0, 1.0E6, 0.0);
F_Fix(ADR(Seq.rTime), 0.0, rSeqT, rSeqT); // the time in the step is kept twice and the smaller one counts: written forward it would look like a pump that does not stop
F_Fix(ADR(rDrvNo), -C.drive_boot, C.drive_not_ready, 0.0);
fbCap.Check();
xRst := xRes;
rSpd := SEL(Vsd, SEL(F.RunFb, 0.0, 100.0), ABS(F.Spd));
rQBase := SEL(fbCap.Base > 0.0, QNom, fbCap.Base);
rIBase := SEL(fbCap.IBase > 0.0, INom, fbCap.IBase);
rN := rSpd / 100.0;
CurRel := SEL(F.RunFb AND rN > 0.1, 0.0, F.Cur / MAX(rIBase * rN * rN * rN, 0.01) * 100.0); // the load of a pump goes with the cube of its speed
Pwr := MAX(SEL(F.Pwr >= 0.0, 1.7320508 * 0.4 * F.Cur * 0.85, F.Pwr), 0.0);

// the ready contact of the drive. It goes with the voltage, sometimes before the supply signal does, and comes back some seconds after it: the pump
// waits. Missing for 15 s it is a fault, 30 s more after the voltage came back; a contact that comes and goes adds up. The fault ends when the
// contact has held for some minutes.
IF NOT Volt THEN
    rDrvNo := -C.drive_boot;
ELSIF NOT F.DrvOk THEN
    rDrvNo := MIN(rDrvNo + Tm.TS, C.drive_not_ready);
ELSIF rDrvNo > 0.0 THEN
    rDrvNo := MAX(rDrvNo - 0.1 * Tm.TS, 0.0);
ELSE
    rDrvNo := MIN(rDrvNo + Tm.TS, 0.0);
END_IF
xDrvFlt := (xDrvFlt AND rDrvNo > 0.0) OR rDrvNo >= C.drive_not_ready;
DrvWait := NOT F.DrvOk AND NOT xDrvFlt;

// thermal trips
xThNew := NOT F.OvlOk AND xOvlOld;
xOvlOld := F.OvlOk;
IF xRst AND F.OvlOk THEN
    ThLock := FALSE;
END_IF
fbTrips(Ev := xThNew, Clr := xRst AND F.OvlOk AND Drv.Fault, WIN := C.thermal_window, TS := Tm.TS);
ThTrips := fbTrips.N;
ThLock := ThLock OR (xThNew AND ThTrips >= C.thermal_trips);
fbThBack(X := Drv.Fault AND Drv.FaultCode = 4 AND F.OvlOk AND NOT ThLock, DLY := C.thermal_auto_reset, TS := Tm.TS);
ThWait := SEL(Drv.Fault AND Drv.FaultCode = 4 AND NOT ThLock, 0.0, LREAL_TO_REAL(C.thermal_auto_reset - fbThBack.ET));

// dry run; in reverse the current says nothing
IF xRst THEN
    DryFlt := FALSE;
    DryCnt := 0;
    xDryHold := FALSE;
END_IF
fbDry(X := F.RunFb AND Drv.RunCmd AND rSpd >= NMin - 0.5 AND CurRel < C.dry_cur_rel AND NOT xRev AND NOT (Full AND Last), DLY := C.dry_time, TS := Tm.TS);
xDry := fbDry.Q OR (NOT LoFloat AND ((Drv.Mode = 2 AND Req) OR (Drv.Mode = 1 AND Drv.RunCmd)));
IF xDry AND NOT xDryHold AND NOT DryFlt THEN
    DryCnt := DryCnt + SEL(Full AND LoFloat, 1, 0);
    DryFlt := DryCnt >= C.dry_faults;
    xDryHold := NOT DryFlt;
END_IF
fbRetry(X := xDryHold, DLY := C.dry_retry, TS := Tm.TS);
IF fbRetry.Q THEN
    xDryHold := FALSE;
END_IF
DryWait := SEL(xDryHold, 0.0, LREAL_TO_REAL(C.dry_retry - fbRetry.ET));
DryStop := xDryHold OR DryFlt;

// blockage: little flow at full speed, and the current of a loaded impeller (a dry one would draw less)
IF xRst AND Blocked THEN
    Blocked := FALSE;
END_IF
fbRag(X := FlowOk AND Seq.nStep = 0 AND Drv.Mode = 2 AND Req AND F.RunFb AND rSpd >= C.rag_speed AND QShare < C.rag_flow_rel / 100.0 * rQBase
    AND F.Cur >= C.rag_cur_rel / 100.0 * rIBase, DLY := C.rag_time, TS := Tm.TS);
xRagNew := fbRag.Q AND NOT Blocked;
xRagStart := xRagNew AND fbCycles.N < C.rag_max_cycles;
Blocked := Blocked OR (xRagNew AND NOT xRagStart);
fbCycles(Ev := xRagStart, Clr := xRst AND NOT Blocked AND NOT Seq.xBusy, WIN := C.rag_window, TS := Tm.TS);
RagCnt := fbCycles.N;
IF xRagStart THEN
    RagTot := RagTot + 1;
    fbRag(X := FALSE);
END_IF

IF xRst THEN
    NoStop := FALSE;
END_IF
SupFlt := (SupFlt AND NOT xRst) OR KeepOut;
KeepOut := FALSE;
xProt := NOT SupFlt AND NOT ThLock AND NOT Blocked AND NOT NoStop AND NOT DryStop AND LoFloat AND F.DrvOk AND NOT xDrvFlt AND NOT Drv.Fault AND NOT Drv.Tripped;
Seq(xStart := xRagStart AND xProt AND Supply, xAbort := Drv.Mode <> 2 OR NOT Req OR NOT Supply OR NOT xProt,
    xStopped := NOT F.RunFb AND rSpd <= 5.0, xVsd := Vsd, TS := Tm.TS);
rSeqT := Seq.rTime;
// a pump that does not come to rest in the cleaning (feedback hangs, or it turns backwards through the check valve). After the chart: it has just set its step
NoStop := NoStop OR ((Seq.nStep = 1 OR Seq.nStep = 5) AND Seq.rTime >= C.rag_stop_max);

// the request to the motor; the direction changes only near standstill
IF rSpd <= 5.0 AND NOT F.RunFb THEN
    xRev := Vsd AND Seq.nStep = 3;
END_IF
xHold := Drv.RunCmd AND NOT fbRun.Q AND NOT NoMinRun;
CASE Seq.nStep OF
    0: xAuto := (Req OR xHold) AND NOT xRev;
    3: xAuto := xRev;
    4: xAuto := NOT xRev;
ELSE
    xAuto := FALSE;
END_CASE
xCmdOld := Drv.RunCmd;
Drv(AutoCmd := xAuto AND xProt AND Supply, RunFb := F.RunFb, OvlOk := F.OvlOk, ResetIn := fbThBack.Q, OpMode := nModeIn,
    PrcIlk1 := LoFloat AND NOT DryStop, PrcIlk2 := Supply, PrcIlk3 := NOT SupFlt AND NOT Blocked AND NOT ThLock AND NOT NoStop AND (NOT xRev OR Seq.nStep = 3), // a reverse run belongs to the cleaning only
    PrcIlk4 := F.DrvOk AND NOT xDrvFlt,
    Perm1 := xRested OR Force OR Seq.xBusy, Perm2 := NOT xRev OR Seq.nStep = 3, Perm3 := nModeIn <> 1 OR ManOk,
    FbTime := C.motor_feedback, FbLoss := 3.0, MaxStarts := SEL(Seq.xBusy OR Force, nMax, 0), StartWin := 3600.0,
    OpStart := xSta, OpStop := xSto, OpReset := xRes, OpAck := xAck, TS := Tm.TS,
    // not used here, but set in every call: an input that is left out keeps what a client writes into it. Local or simulated for good, the pump would not obey the low float
    LocRem := TRUE, LocStart := FALSE, LocStop := TRUE, SafIlk1 := TRUE, SafIlk2 := TRUE, SafIlk3 := TRUE, SafIlk4 := TRUE, Perm4 := TRUE, Sim := FALSE, OpSvcDone := FALSE, MaintHrs := 0.0, MaintStarts := 0);
IF Drv.OpMode <> nModeIn THEN // the motor did not take it
    OpMode := Drv.OpMode;
END_IF

// speed reference of the converter, 20 % per second
IF nMax <> nMaxIn THEN
    MaxStarts := nMax;
END_IF
rManOk := LIMIT(NMin, F_Num(rSpdIn, rManOk), 100.0);
F_Put(X := OpSpd, TOOK := rSpdIn, NEW := rManOk);
rTgt := SEL(Drv.Mode = 1, SpdReq, rManOk);
IF Seq.nStep = 3 THEN
    rTgt := C.rag_rev_speed;
ELSIF Seq.nStep = 4 THEN
    rTgt := 100.0;
END_IF
IF NOT Drv.RunCmd THEN
    rRef := 0.0;
ELSIF Vsd THEN
    rRef := LIMIT(rRef - 20.0 * Tm.TS, rTgt, rRef + 20.0 * Tm.TS);
ELSE
    rRef := 100.0;
END_IF
Cmd.Run := Drv.Out;
Cmd.Rev := xRev;
Cmd.Spd := rRef;

// run and rest
fbRun(X := Drv.RunCmd, DLY := C.min_run, TS := Tm.TS);
fbRest(X := NOT Drv.RunCmd AND NOT F.RunFb, DLY := C.min_rest, TS := Tm.TS);
IF Drv.RunCmd OR F.RunFb THEN
    xRested := FALSE;
ELSIF fbRest.Q THEN
    xRested := TRUE;
END_IF
RestWait := SEL(xRested OR Drv.RunCmd OR F.RunFb, LREAL_TO_REAL(C.min_rest - fbRest.ET), 0.0);
IF F.RunFb AND fbRun.Q THEN
    DryCnt := 0; // a whole minimum run: no longer in a row
END_IF

// counters
fbStarts(Ev := Drv.RunCmd AND NOT xCmdOld, Clr := FALSE, WIN := 3600.0, TS := Tm.TS);
StartsHr := fbStarts.N;
StartLim := StartsHr >= nMax;
StartWait := 0.0;
IF StartLim THEN
    StartWait := LREAL_TO_REAL(MAX(3600.0 - fbStarts.aAge[nMax], 0.0));
END_IF
IF Tm.DayPulse THEN
    StartsDay := 0;
END_IF
IF F.RunFb AND NOT xFbOld THEN
    StartsDay := StartsDay + 1;
END_IF
xFbOld := F.RunFb;
fbM3(Rate := SEL(xRev, QShare, 0.0), DIV_ := 1000.0, DayPulse := Tm.DayPulse, TS := Tm.TS);
fbKwh(Rate := Pwr, DIV_ := 3600.0, DayPulse := Tm.DayPulse, TS := Tm.TS);
fbCap(Stb := CapStb, Val := CapVal, Cur := F.Cur, Rst := xCap AND Drv.OpMode = 0);
M3Day := LREAL_TO_REAL(fbM3.Today);
M3Tot := LREAL_TO_REAL(fbM3.Total);
KwhDay := LREAL_TO_REAL(fbKwh.Today);
RunHrs := Drv.RunHrs;
Starts := Drv.Starts;
CapRel := fbCap.Rel;
CapBase := fbCap.Base;
CapAvg := fbCap.Avg;
CapLast := fbCap.Last;
CapN := fbCap.N;
CapWarn := fbCap.Warn;
CapAlm := fbCap.Alm;
SealWarn := F.Seal;

// what the station and the page see
Running := F.RunFb;
FbHang := F.RunFb AND NOT Drv.RunCmd AND Drv.Fault AND F.Cur < 0.1 * INom;
Busy := Seq.xBusy;
SeqStep := Seq.nStep;
SeqTime := Seq.rTime;
Fault := SupFlt OR ThLock OR Blocked OR NoStop OR DryFlt OR xDrvFlt OR Drv.Tripped OR (Drv.Fault AND Drv.FaultCode <> 4);
IF ThLock THEN
    FaultCode := 10;
ELSIF Blocked THEN
    FaultCode := 12;
ELSIF NoStop THEN
    FaultCode := 13;
ELSIF DryFlt THEN
    FaultCode := 11;
ELSIF SupFlt THEN
    FaultCode := 14;
ELSIF xDrvFlt THEN
    FaultCode := 5;
ELSE
    FaultCode := Drv.FaultCode;
END_IF
Avail := Drv.Mode = 2 AND NOT Fault AND NOT Drv.Fault AND NOT xDryHold AND F.DrvOk;
Ready := Avail AND (Drv.RunCmd OR Busy OR Force OR (NOT StartLim AND xRested));
IF Fault THEN
    State := 2;
ELSIF Busy THEN
    State := 4;
ELSIF F.RunFb THEN
    State := 1;
ELSIF Drv.Mode <> 2 THEN
    State := 3;
ELSIF xDryHold OR Drv.Fault OR DrvWait THEN
    State := 5;
ELSIF NOT xRested THEN
    State := 6;
ELSE
    State := 0;
END_IF
END_FUNCTION_BLOCK
