// LibValve 1.0: on / off valve, single solenoid with spring return, two limit switches, Man / Auto.
// Priority: interlock or Fault -> fail position; Man; Auto. Interlocks do not latch: Auto follows AutoCmd again, Man waits for the
// operator. Faults latch. NOT a safety function. PERSISTENT: latches, operator mode and parameters.
FUNCTION_BLOCK LibValve
VAR_INPUT
    AutoCmd : BOOL; // the program's open request
    ZSO : BOOL; // open limit switch
    ZSC : BOOL; // closed limit switch
    Ilk1 : BOOL := TRUE; // interlocks to the fail position, TRUE = healthy
    Ilk2 : BOOL := TRUE;
    Ilk3 : BOOL := TRUE;
    Ilk4 : BOOL := TRUE;
    ResetIn : BOOL;
    Sim : BOOL; // the limit switches follow the command after 5 s
    OpOpen : BOOL; // operator pulses, on the rising edge; the block clears them
    OpClose : BOOL;
    OpReset : BOOL;
    OpAck : BOOL;
    TS : REAL; // 0 = measured; > 0 = seconds since the last call
END_VAR
VAR_INPUT PERSISTENT
    OpMode : INT := 2; // 1 Man, 2 Auto
    FailPos : BOOL; // FALSE fail closed, TRUE fail open
    TravTime : REAL := 15.0; // s, travel supervision, about twice the stroke
END_VAR
VAR_OUTPUT
    Out : BOOL; // solenoid, energised = away from FailPos
    Opened : BOOL;
    Closed : BOOL;
    Mode : INT; // 1 Man, 2 Auto
    ParLim : BOOL; // TravTime is no number, 0, negative or below a cycle, or TS is no number
    Status : WORD; // 0 open, 1 fault, 2 interlocked, 3 Man, 5 Sim, 6 unacknowledged, 8 travelling, 10 ParLim
    OpenCmd : BOOL; // commanded position, TRUE = open, also in Sim
    Travel : BOOL; // neither limit made
    IlkAct : BOOL;
    Unack : BOOL;
END_VAR
VAR_OUTPUT PERSISTENT
    Fault : BOOL;
    FaultCode : INT; // 1 not opened, 2 not closed, 3 both limits, 4 left its end position
    FirstOut : INT; // 1..4
END_VAR
VAR
    fbTs : LibCycle;
    fbOpen : LibEdge;
    fbClose : LibEdge;
    fbRst : LibEdge;
    fbRstIn : LibEdge;
    fbAck : LibEdge;
    fbSim : LibDelay;
    fbTrav : LibDelay;
    fbLeft : LibDelay;
    fbBoth : LibDelay;
    fbKTravTime : LibKeep := (Old := 15.0);
    xInit : BOOL;
    xRst : BOOL;
    xIlk : BOOL;
    xO : BOOL;
    xC : BOOL;
    xAt : BOOL;
    xReached : BOOL;
    xCmdOld : BOOL;
    xSimOld : BOOL;
    xManOpen : BOOL;
    xReq : BOOL;
    nModeOld : INT := -1;
    nCode : INT;
    nFo : INT;
    xFltOld : BOOL;
END_VAR
VAR_TEMP // one call only, no client reaches these: o... the outputs, i... the inputs that are used more than once
    iSim : BOOL;
    iFailPos : BOOL;
    iIlk1 : BOOL;
    iIlk2 : BOOL;
    iIlk3 : BOOL;
    iIlk4 : BOOL;
    oOut : BOOL;
    oOpened : BOOL;
    oClosed : BOOL;
    oMode : INT;
    oParLim : BOOL;
    oStatus : WORD;
    oOpenCmd : BOOL;
    oTravel : BOOL;
    oIlkAct : BOOL;
    oUnack : BOOL;
    oFault : BOOL;
    oFaultCode : INT;
    oFirstOut : INT;
END_VAR
// what the call works with: each input that is used more than once is read here, and the outputs that hold a state
iSim := Sim;
iFailPos := FailPos;
iIlk1 := Ilk1;
iIlk2 := Ilk2;
iIlk3 := Ilk3;
iIlk4 := Ilk4;
oOpenCmd := OpenCmd;
oUnack := Unack;
oFault := Fault;
oFaultCode := FaultCode;
oFirstOut := FirstOut;
fbTs(OVR := TS);
fbOpen(X := OpOpen);
fbClose(X := OpClose);
fbRst(X := OpReset);
fbRstIn(X := ResetIn);
fbAck(X := OpAck);
IF fbOpen.X THEN
    OpOpen := FALSE;
END_IF
IF fbClose.X THEN
    OpClose := FALSE;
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
fbKTravTime(X := TravTime); // no number: the last one stays. The pin is read once, here; from here on only the copy fbKTravTime.Old is used
oParLim := fbTs.Bad OR fbKTravTime.Bad OR fbKTravTime.Old < fbTs.TS;
oMode := OpMode; // read once in a call
IF oMode < 1 OR oMode > 2 THEN
    oMode := 2;
    OpMode := 2;
END_IF
IF NOT xInit THEN // it starts at the fail position
    oOpenCmd := iFailPos;
    xCmdOld := iFailPos;
    xManOpen := iFailPos;
    xInit := TRUE;
END_IF
xIlk := iIlk1 AND iIlk2 AND iIlk3 AND iIlk4;

// a new command, or Sim on or off, starts the travel again: both timers see one cycle without their condition
IF oOpenCmd <> xCmdOld OR iSim <> xSimOld THEN
    xReached := FALSE;
    fbTrav(X := FALSE, DLY := fbKTravTime.Old, TS := fbTs.TS);
    fbSim(X := FALSE, DLY := 5.0, TS := fbTs.TS);
    xCmdOld := oOpenCmd;
    xSimOld := iSim;
END_IF
fbSim(X := iSim, DLY := 5.0, TS := fbTs.TS);
xO := SEL(iSim, ZSO, oOpenCmd AND fbSim.Q);
xC := SEL(iSim, ZSC, NOT oOpenCmd AND fbSim.Q);

IF oMode <> nModeOld THEN // Auto -> Man keeps the position
    IF oMode = 1 THEN
        xManOpen := oOpenCmd;
    END_IF
    nModeOld := oMode;
END_IF

// supervision of the command of the last cycle
xAt := SEL(oOpenCmd, xC, xO);
xReached := xReached OR xAt;
fbTrav(X := NOT xReached, DLY := fbKTravTime.Old, TS := fbTs.TS);
fbLeft(X := xReached AND NOT xAt, DLY := 2.0, TS := fbTs.TS);
fbBoth(X := xO AND xC, DLY := 1.0, TS := fbTs.TS);
nCode := 0;
IF fbBoth.Q THEN
    nCode := 3;
ELSIF fbTrav.Q THEN
    nCode := SEL(oOpenCmd, 2, 1);
ELSIF fbLeft.Q THEN
    nCode := 4;
END_IF
IF nCode > 0 AND NOT oFault THEN
    oFault := TRUE;
    oFaultCode := nCode;
END_IF
IF xRst THEN
    IF NOT (oFaultCode = 3 AND xO AND xC) THEN
        IF oFault THEN // the supervision starts again
            fbTrav(X := FALSE, DLY := fbKTravTime.Old, TS := fbTs.TS);
            fbLeft(X := FALSE, DLY := 2.0, TS := fbTs.TS);
        END_IF
        oFault := FALSE;
        oFaultCode := 0;
    END_IF
    IF xIlk THEN
        oFirstOut := 0;
    END_IF
END_IF

IF oMode = 1 THEN
    xManOpen := (xManOpen OR fbOpen.Q) AND NOT fbClose.Q;
    xReq := xManOpen;
ELSE
    xReq := AutoCmd;
END_IF
nFo := 0;
IF NOT iIlk1 THEN
    nFo := 1;
ELSIF NOT iIlk2 THEN
    nFo := 2;
ELSIF NOT iIlk3 THEN
    nFo := 3;
ELSIF NOT iIlk4 THEN
    nFo := 4;
END_IF
IF NOT xIlk OR oFault THEN
    IF oFirstOut = 0 AND (xReq <> iFailPos OR oOpenCmd <> iFailPos) THEN
        oFirstOut := nFo;
    END_IF
    xManOpen := iFailPos;
    oOpenCmd := iFailPos;
ELSE
    IF xReq <> oOpenCmd AND xReq <> iFailPos THEN // the next command away from the fail position
        oFirstOut := 0;
    END_IF
    oOpenCmd := xReq;
END_IF
oOut := oOpenCmd <> iFailPos AND NOT iSim;
oOpened := xO AND NOT xC;
oClosed := xC AND NOT xO;
oTravel := NOT xO AND NOT xC;
oIlkAct := NOT xIlk;
IF oFault AND NOT xFltOld THEN
    oUnack := TRUE;
END_IF
xFltOld := oFault;

oStatus := 0;
oStatus.0 := oOpened;
oStatus.1 := oFault;
oStatus.2 := oIlkAct;
oStatus.3 := oMode = 1;
oStatus.5 := iSim;
oStatus.6 := oUnack;
oStatus.8 := oTravel;
oStatus.10 := oParLim;

// the outputs last: a client can write them too, so none is read back
Out := oOut;
Opened := oOpened;
Closed := oClosed;
Mode := oMode;
ParLim := oParLim;
Status := oStatus;
OpenCmd := oOpenCmd;
Travel := oTravel;
IlkAct := oIlkAct;
Unack := oUnack;
Fault := oFault;
FaultCode := oFaultCode;
FirstOut := oFirstOut;
END_FUNCTION_BLOCK
