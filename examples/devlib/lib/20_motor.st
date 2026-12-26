// LibMotor 1.0: direct-on-line motor, one direction. Off / Man / Auto from the operator, Local from the field.
// Priority, the first match sets the command: (1) safety interlock, Tripped or Fault: off; (2) Local: local buttons, process
// interlocks and permissives ignored; (3) Man: OpStart / OpStop; (4) Auto: on while AutoCmd; (5) Off.
// The start limit blocks every start and never stops a running motor; starts in Sim are not counted. Leaving Sim with the command on is a
// start of the real motor: counted, and refused like any other. NOT a safety function.
// PERSISTENT: latches, counters, start history, operator mode and parameters come back after a restart of TwinCAT.
FUNCTION_BLOCK LibMotor
VAR_INPUT
    AutoCmd : BOOL; // the program's run request
    RunFb : BOOL; // running feedback
    OvlOk : BOOL; // overload relay healthy (NC); no healthy default: not wired = fault 4
    LocRem : BOOL := TRUE; // TRUE remote, FALSE local
    LocStart : BOOL; // local start button
    LocStop : BOOL := TRUE; // local stop button, NC: FALSE = pressed
    ResetIn : BOOL; // reset from the field or a program
    SafIlk1 : BOOL := TRUE; // safety interlocks, TRUE = healthy; they latch Tripped
    SafIlk2 : BOOL := TRUE;
    SafIlk3 : BOOL := TRUE;
    SafIlk4 : BOOL := TRUE;
    PrcIlk1 : BOOL := TRUE; // process interlocks, TRUE = healthy; they stop in Man and Auto, no latch
    PrcIlk2 : BOOL := TRUE;
    PrcIlk3 : BOOL := TRUE;
    PrcIlk4 : BOOL := TRUE;
    Perm1 : BOOL := TRUE; // start permissives; they block a start in Man and Auto only
    Perm2 : BOOL := TRUE;
    Perm3 : BOOL := TRUE;
    Perm4 : BOOL := TRUE;
    Sim : BOOL; // the block simulates its own field side
    OpStart : BOOL; // operator pulses, on the rising edge; the block clears them
    OpStop : BOOL;
    OpSvcDone : BOOL; // service done: clears the since-service counters
    OpReset : BOOL;
    OpAck : BOOL;
    TS : REAL; // 0 = the block measures its cycle time; > 0 = seconds since the last call, from the caller
END_VAR
VAR_INPUT PERSISTENT
    OpMode : INT; // 0 Off, 1 Man, 2 Auto
    FbTime : REAL := 5.0; // s, feedback after a start, and gone after a stop
    FbLoss : REAL := 1.0; // s, feedback lost while running
    MaxStarts : INT := 6; // starts in the window; 0 = no limit, at most 32
    StartWin : REAL := 3600.0; // s; from 1E9 on (a parked limit) there is no start limit, and ParLim shows it
    MaintHrs : REAL := 4000.0; // h; 0 = not watched
    MaintStarts : DINT := 10000; // 0 = not watched
END_VAR
VAR_OUTPUT
    Out : BOOL; // contactor
    Running : BOOL; // the feedback
    StartInh : BOOL; // start limit reached
    Mode : INT; // 0 Off, 1 Man, 2 Auto, 3 Local
    RunHrs : REAL; // total run hours, never reset
    RunHrsSvc : REAL; // since service
    MaintDue : BOOL;
    ParLim : BOOL; // a parameter cannot work: a negative or too short time, MaxStarts outside 0..32, StartWin 0 or negative (3600 s counts then), below a cycle or parked, a negative service interval
    Status : WORD; // 0 on, 1 fault or trip, 2 interlocked, 3 Man, 4 Local, 5 Sim, 6 unacknowledged, 7 maintenance, 8 start limit, 10 ParLim
    RunCmd : BOOL; // the run command, also in Sim (Out is held off then)
    StartWait : REAL; // s until a start is allowed again
    IlkAct : BOOL; // an interlock holds the motor off now
    Unack : BOOL;
END_VAR
VAR_OUTPUT PERSISTENT
    Fault : BOOL; // latched
    FaultCode : INT; // 1 no feedback after a start, 2 feedback after a stop, 3 feedback lost, 4 overload
    Tripped : BOOL; // safety trip, latched
    FirstOut : INT; // 1..4 SafIlk1..4, 5..8 PrcIlk1..4
    Starts : DINT; // total, never reset
    StartsSvc : DINT; // since service
END_VAR
VAR PERSISTENT
    aAge : ARRAY[1..32] OF LREAL := [32(1.0E9)]; // s since the last starts, the newest first; standstill is not counted
    rSec : LREAL; // run time, s
    rSecSvc : LREAL;
END_VAR
VAR
    fbTs : LibCycle;
    fbStart : LibEdge;
    fbStop : LibEdge;
    fbSvc : LibEdge;
    fbRst : LibEdge;
    fbRstIn : LibEdge;
    fbAck : LibEdge;
    fbLoc : LibEdge;
    fbNoOn : LibDelay;
    fbNoOff : LibDelay;
    fbLost : LibDelay;
    fbSim : LibDelay;
    fbKFbTime : LibKeep := (Old := 5.0);
    fbKFbLoss : LibKeep := (Old := 1.0);
    fbKStartWin : LibKeep := (Old := 3600.0);
    fbKMaintHrs : LibKeep := (Old := 4000.0);
    xNoNum : BOOL; // a parameter was no number in this call
    xInit : BOOL;
    xRst : BOOL;
    xSaf : BOOL;
    xPrc : BOOL;
    xPerm : BOOL;
    xFb : BOOL;
    xFbOld : BOOL;
    xOvl : BOOL;
    xSimFb : BOOL;
    xSimOld : BOOL;
    nMode : INT;
    nModeOld : INT := -1;
    xManRun : BOOL;
    xLocRun : BOOL;
    xWant : BOOL;
    xCmd : BOOL;
    xSeen : BOOL; // this start has its feedback
    xStale : BOOL; // the feedback is still the one from before this start
    xTripNew : BOOL;
    nCode : INT;
    nFo : INT;
    xOn : BOOL; // the contactor in the last call
    xStart : BOOL; // this call closes it, or starts the simulated motor
    xAlmOld : BOOL;
    xMntOld : BOOL;
END_VAR
VAR_TEMP // one call only, no client reaches these: o... the outputs, i... the inputs that are used more than once, array indexes
    rWin : REAL; // the start window in force
    iSim : BOOL;
    iMaxStarts : INT;
    iMaintStarts : DINT;
    iSafIlk1 : BOOL;
    iSafIlk2 : BOOL;
    iSafIlk3 : BOOL;
    iSafIlk4 : BOOL;
    iPrcIlk1 : BOOL;
    iPrcIlk2 : BOOL;
    iPrcIlk3 : BOOL;
    iPrcIlk4 : BOOL;
    oOut : BOOL;
    oRunning : BOOL;
    oStartInh : BOOL;
    oMode : INT;
    oRunHrs : REAL;
    oRunHrsSvc : REAL;
    oMaintDue : BOOL;
    oParLim : BOOL;
    oStatus : WORD;
    oRunCmd : BOOL;
    oStartWait : REAL;
    oIlkAct : BOOL;
    oUnack : BOOL;
    oFault : BOOL;
    oFaultCode : INT;
    oTripped : BOOL;
    oFirstOut : INT;
    oStarts : DINT;
    oStartsSvc : DINT;
    nMax : INT;
    i : INT;
END_VAR
// what the call works with: each input that is used more than once is read here, and the outputs that hold a state
iSim := Sim;
iMaxStarts := MaxStarts;
iMaintStarts := MaintStarts;
iSafIlk1 := SafIlk1;
iSafIlk2 := SafIlk2;
iSafIlk3 := SafIlk3;
iSafIlk4 := SafIlk4;
iPrcIlk1 := PrcIlk1;
iPrcIlk2 := PrcIlk2;
iPrcIlk3 := PrcIlk3;
iPrcIlk4 := PrcIlk4;
oRunHrs := RunHrs;
oRunHrsSvc := RunHrsSvc;
oUnack := Unack;
oFault := Fault;
oFaultCode := FaultCode;
oTripped := Tripped;
oFirstOut := FirstOut;
oStarts := Starts;
oStartsSvc := StartsSvc;
fbTs(OVR := TS);
fbStart(X := OpStart);
fbStop(X := OpStop);
fbSvc(X := OpSvcDone);
fbRst(X := OpReset);
fbRstIn(X := ResetIn);
fbAck(X := OpAck);
fbLoc(X := LocStart);
IF fbStart.X THEN
    OpStart := FALSE;
END_IF
IF fbStop.X THEN
    OpStop := FALSE;
END_IF
IF fbSvc.X THEN
    OpSvcDone := FALSE;
END_IF
IF fbRst.X THEN
    OpReset := FALSE;
END_IF
IF fbAck.X THEN
    OpAck := FALSE;
END_IF
xRst := fbRst.Q OR fbRstIn.Q;
IF xRst OR fbAck.Q THEN
    oUnack := FALSE;
END_IF

// parameters: each pin is read once, here; a pin that is no number keeps the last one. From here on only the copies fbK<pin>.Old are used
xNoNum := fbTs.Bad;
fbKFbTime(X := FbTime);
xNoNum := xNoNum OR fbKFbTime.Bad;
fbKFbLoss(X := FbLoss);
xNoNum := xNoNum OR fbKFbLoss.Bad;
fbKStartWin(X := StartWin);
xNoNum := xNoNum OR fbKStartWin.Bad;
fbKMaintHrs(X := MaintHrs);
xNoNum := xNoNum OR fbKMaintHrs.Bad;
// parameters: limited and shown
nMax := LIMIT(0, iMaxStarts, 32);
oParLim := xNoNum OR nMax <> iMaxStarts OR fbKFbTime.Old < fbTs.TS OR fbKFbLoss.Old < fbTs.TS
    OR fbKStartWin.Old <= 0.0 OR fbKStartWin.Old < fbTs.TS OR fbKStartWin.Old >= 1.0E9 OR fbKMaintHrs.Old < 0.0 OR iMaintStarts < 0;
rWin := SEL(fbKStartWin.Old <= 0.0, fbKStartWin.Old, 3600.0); // a window of 0 or below must not switch the limit off: that is MaxStarts 0
nMode := OpMode; // read once in a call
IF nMode < 0 OR nMode > 2 THEN
    nMode := 0;
    OpMode := 0;
END_IF

xSaf := iSafIlk1 AND iSafIlk2 AND iSafIlk3 AND iSafIlk4;
xPrc := iPrcIlk1 AND iPrcIlk2 AND iPrcIlk3 AND iPrcIlk4;
xPerm := Perm1 AND Perm2 AND Perm3 AND Perm4;

// the field side, or its simulation: the feedback follows the command after 1 s
fbSim(X := iSim AND xCmd <> xSimFb, DLY := 1.0, TS := fbTs.TS);
IF fbSim.Q THEN
    xSimFb := xCmd;
END_IF
IF iSim THEN
    xFb := xSimFb;
    xOvl := TRUE;
ELSE
    xFb := RunFb;
    xSimFb := xFb;
    xOvl := OvlOk;
END_IF
IF iSim <> xSimOld THEN // the other field side: supervise as after a start
    xSeen := FALSE;
    xSimOld := iSim;
END_IF
IF NOT xInit THEN // a feedback already there in the first cycle is not a start
    xFbOld := xFb;
    xInit := TRUE;
END_IF

// mode; to Man or Local the run state is kept
oMode := SEL(LocRem, 3, nMode);
IF oMode <> nModeOld THEN
    IF oMode = 1 THEN
        xManRun := xCmd;
    ELSIF oMode = 3 THEN
        xLocRun := xCmd;
    END_IF
    nModeOld := oMode;
END_IF

// trips and faults; the feedback is judged against the command of the last cycle
xTripNew := NOT xSaf AND NOT oTripped;
oTripped := oTripped OR NOT xSaf;
xStale := xStale AND xCmd AND xFb;
xSeen := xCmd AND (xSeen OR (xFb AND NOT xStale));
fbNoOn(X := xCmd AND NOT xSeen, DLY := fbKFbTime.Old, TS := fbTs.TS);
IF fbNoOn.Q AND xFb THEN // it never dropped during the run-up time: it counts as the feedback of this start
    xSeen := TRUE;
    xStale := FALSE;
END_IF
fbLost(X := xCmd AND NOT xFb AND xSeen, DLY := fbKFbLoss.Old, TS := fbTs.TS);
fbNoOff(X := xFb AND NOT xCmd, DLY := fbKFbTime.Old, TS := fbTs.TS);
nCode := 0;
IF NOT xOvl THEN
    nCode := 4;
ELSIF fbNoOn.Q AND NOT xFb THEN
    nCode := 1;
ELSIF fbNoOff.Q THEN
    nCode := 2;
ELSIF fbLost.Q THEN
    nCode := 3;
END_IF
IF nCode > 0 AND NOT oFault THEN
    oFault := TRUE;
    oFaultCode := nCode;
END_IF

// a reset clears only what has no cause left
IF xRst THEN
    IF xSaf THEN
        oTripped := FALSE;
    END_IF
    IF nCode = 4 THEN // the overload is what is left, whatever came first
        oFaultCode := 4;
    ELSIF nCode = 2 OR (oFaultCode = 2 AND xFb) THEN // the contactor has not dropped, whatever came first
        oFaultCode := 2;
    ELSE
        oFault := FALSE;
        oFaultCode := 0;
    END_IF
    IF xSaf AND xPrc THEN
        oFirstOut := 0;
    END_IF
END_IF

// memory that is no number: the hours come back from the last output
rSec := LibNumL(rSec, REAL_TO_LREAL(LibNum(oRunHrs, 0.0)) * 3600.0);
rSecSvc := LibNumL(rSecSvc, REAL_TO_LREAL(LibNum(oRunHrsSvc, 0.0)) * 3600.0);

// start limit: refused while the MaxStarts-th newest start is inside the window
FOR i := 1 TO 32 DO
    IF NOT LibIsNumL(aAge[i]) THEN // no number: as old as the next newer one, the newest as a start just now. Never more starts than allowed
        aAge[i] := 0.0;
        IF i > 1 THEN
            aAge[i] := aAge[i - 1];
        END_IF
    END_IF
    aAge[i] := MAX(aAge[i], 0.0); // a start in the future would block the motor for years
    IF aAge[i] < 1.0E9 THEN
        aAge[i] := aAge[i] + fbTs.TS;
    END_IF
END_FOR
oStartInh := FALSE;
oStartWait := 0.0;
IF nMax > 0 AND rWin < 1.0E9 THEN // the ages stop at 1E9 s, so a longer window would never end: it is a limit that somebody has parked
    IF aAge[nMax] < rWin THEN // no start in this place: its age is 1E9
        oStartInh := TRUE;
        oStartWait := LREAL_TO_REAL(rWin - aAge[nMax]);
    END_IF
END_IF

// run requests of Local and Man; a stop wins over a start
IF oMode = 3 THEN
    xLocRun := (xLocRun OR fbLoc.Q) AND LocStop;
END_IF
IF oMode = 1 THEN
    xManRun := (xManRun OR fbStart.Q) AND NOT fbStop.Q AND xPrc;
END_IF
IF oTripped OR oFault THEN
    xManRun := FALSE;
    xLocRun := FALSE;
END_IF
CASE oMode OF
    1: xWant := xManRun;
    2: xWant := AutoCmd AND xPrc;
    3: xWant := xLocRun;
ELSE
    xWant := FALSE;
END_CASE
xWant := xWant AND NOT oTripped AND NOT oFault;
xStart := xWant AND (NOT xCmd OR (NOT iSim AND NOT xOn)); // leaving Sim with the command on closes the contactor: a start too
IF xStart AND (oStartInh OR (oMode <> 3 AND NOT xPerm)) THEN // a start is refused
    xStart := FALSE;
    xWant := FALSE;
    xManRun := FALSE;
    xLocRun := FALSE;
END_IF

// first-out: what stopped the motor, or a safety trip while it stood; the lowest number of one cycle
nFo := 0;
IF NOT iSafIlk1 THEN
    nFo := 1;
ELSIF NOT iSafIlk2 THEN
    nFo := 2;
ELSIF NOT iSafIlk3 THEN
    nFo := 3;
ELSIF NOT iSafIlk4 THEN
    nFo := 4;
ELSIF oMode <> 3 THEN
    IF NOT iPrcIlk1 THEN
        nFo := 5;
    ELSIF NOT iPrcIlk2 THEN
        nFo := 6;
    ELSIF NOT iPrcIlk3 THEN
        nFo := 7;
    ELSIF NOT iPrcIlk4 THEN
        nFo := 8;
    END_IF
END_IF
IF oFirstOut = 0 AND ((xCmd AND NOT xWant) OR xTripNew) THEN
    oFirstOut := nFo;
END_IF

IF xStart THEN
    oFirstOut := 0;
    IF NOT iSim THEN // a simulated start does not heat the real motor
        FOR i := 32 TO 2 BY -1 DO
            aAge[i] := aAge[i - 1];
        END_FOR
        aAge[1] := 0.0;
    END_IF
    xStale := xFb;
END_IF
xCmd := xWant;
oRunCmd := xCmd;
oOut := xCmd AND NOT iSim;
xOn := oOut;
oRunning := xFb;
oIlkAct := oTripped OR NOT xSaf OR ((oMode = 1 OR oMode = 2) AND NOT xPrc);

// counters, frozen in Sim
IF NOT iSim THEN
    IF xFb AND NOT xFbOld THEN
        oStarts := oStarts + 1;
        oStartsSvc := oStartsSvc + 1;
    END_IF
    IF xFb THEN
        rSec := rSec + fbTs.TS;
        rSecSvc := rSecSvc + fbTs.TS;
    END_IF
END_IF
xFbOld := xFb;
IF fbSvc.Q THEN
    rSecSvc := 0.0;
    oStartsSvc := 0;
END_IF
oRunHrs := LREAL_TO_REAL(rSec / 3600.0);
oRunHrsSvc := LREAL_TO_REAL(rSecSvc / 3600.0);
oMaintDue := (fbKMaintHrs.Old > 0.0 AND rSecSvc >= REAL_TO_LREAL(fbKMaintHrs.Old) * 3600.0) OR (iMaintStarts > 0 AND oStartsSvc >= iMaintStarts);

IF ((oTripped OR oFault) AND NOT xAlmOld) OR (oMaintDue AND NOT xMntOld) THEN
    oUnack := TRUE;
END_IF
xAlmOld := oTripped OR oFault;
xMntOld := oMaintDue;

oStatus := 0;
oStatus.0 := xFb;
oStatus.1 := oFault OR oTripped;
oStatus.2 := oIlkAct;
oStatus.3 := oMode = 1;
oStatus.4 := oMode = 3;
oStatus.5 := iSim;
oStatus.6 := oUnack;
oStatus.7 := oMaintDue;
oStatus.8 := oStartInh;
oStatus.10 := oParLim;

// the outputs last: a client can write them too, so none is read back
Out := oOut;
Running := oRunning;
StartInh := oStartInh;
Mode := oMode;
RunHrs := oRunHrs;
RunHrsSvc := oRunHrsSvc;
MaintDue := oMaintDue;
ParLim := oParLim;
Status := oStatus;
RunCmd := oRunCmd;
StartWait := oStartWait;
IlkAct := oIlkAct;
Unack := oUnack;
Fault := oFault;
FaultCode := oFaultCode;
Tripped := oTripped;
FirstOut := oFirstOut;
Starts := oStarts;
StartsSvc := oStartsSvc;
END_FUNCTION_BLOCK
