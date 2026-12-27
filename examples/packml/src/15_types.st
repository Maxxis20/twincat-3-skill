// PackTags, a reduced set with the names of the standard (ISA-TR88.00.02)
TYPE ST_PTProduct :
STRUCT
    ProductID : DINT := 1;
END_STRUCT
END_TYPE

TYPE ST_PTCommand :
STRUCT
    CntrlCmd : DINT; // 1 Reset, 2 Start, 3 Stop, 4 Hold, 5 Unhold, 6 Suspend, 7 Unsuspend, 8 Abort, 9 Clear
    CmdChangeRequest : BOOL; // take CntrlCmd; the machine clears it
    UnitMode : DINT := 1; // 1 Production, 2 Maintenance, 3 Manual
    UnitModeChangeRequest : BOOL; // take UnitMode; the machine clears it
    MachSpeed : REAL; // bottles/min, upper limit from the operator; 0 = none
    Product : ARRAY[0..0] OF ST_PTProduct;
END_STRUCT
END_TYPE

TYPE ST_PTInterlock :
STRUCT
    Starved : BOOL;
    Blocked : BOOL;
END_STRUCT
END_TYPE

TYPE ST_PTStatus :
STRUCT
    StateCurrent : DINT := 2;
    UnitModeCurrent : DINT := 1;
    CurMachSpeed : REAL; // bottles/min
    MachSpeed : REAL; // set value in use
    EquipmentInterlock : ST_PTInterlock;
END_STRUCT
END_TYPE

TYPE ST_PTAlarm :
STRUCT
    ID : DINT;
    Value : DINT; // the state in which it came
    Message : STRING(40);
    DateTime : STRING(19);
END_STRUCT
END_TYPE

TYPE ST_PTReason :
STRUCT
    ID : DINT;
END_STRUCT
END_TYPE

TYPE ST_PTAdmin :
STRUCT
    ProdProcessedCount : DINT; // this shift
    ProdDefectiveCount : DINT;
    StopReason : ST_PTReason; // first out: what ended Execute
    MachDesignSpeed : REAL;
    Alarm : ARRAY[0..7] OF ST_PTAlarm;
    Warning : ARRAY[0..7] OF ST_PTAlarm;
END_STRUCT
END_TYPE

TYPE ST_PackTags :
STRUCT
    Command : ST_PTCommand;
    Status : ST_PTStatus;
    Admin : ST_PTAdmin;
END_STRUCT
END_TYPE

// numbers from machines.json and products.json
TYPE ST_MachCfg :
STRUCT
    Name : STRING(12);
    Kind : INT; // 1 fill, 2 cap, 3 label, 4 pack
    Factor : REAL; // design speed = Factor x line rate
    Wip : DINT;
    Cap : DINT; // of its infeed conveyor
    Mtbf : LREAL; // min
    Mttr : LREAL; // min
    pRej : LREAL;
    Seed : LINT;
END_STRUCT
END_TYPE

TYPE ST_Product :
STRUCT
    Name : STRING(4);
    Fill : REAL; // s
    Rate : REAL; // bottles/min
    CaseSize : DINT;
END_STRUCT
END_TYPE

// from the machine's sensors, new in every pass
TYPE ST_MField :
STRUCT
    RunFb : BOOL;
    OvlOk : BOOL;
    SpdFb : REAL; // % of design
    nConv : INT; // bottles that came onto the infeed conveyor in this pass
    nIn : INT; // bottles that left it into the machine
    nMiss : INT; // pockets that got none
    nOut : INT; // bottles inspected at the outlet, at most 32
    Bad : DWORD; // bit i: the bottle i of them was rejected
    BufIn : DINT; // bottles on the infeed conveyor
    BufOut : DINT; // on the outfeed conveyor
    CapOut : DINT; // 0 = there is none
    Inside : DINT;
    Fmt : DINT; // the product the machine is set up for
END_STRUCT
END_TYPE

// to the machine
TYPE ST_MCmd :
STRUCT
    Run : BOOL;
    Spd : REAL; // % of design
    Gate : BOOL; // the infeed lets bottles in
    Drain : BOOL; // run-out: go on without new bottles
    Fmt : DINT := 1; // set up for this product
END_STRUCT
END_TYPE

// what the pop-up of a machine shows and writes: single values, a page cannot read elements of an array
TYPE ST_MPage :
STRUCT
    OpCmd : DINT; // buttons; the machine clears them
    OpMode : DINT;
    MaxSpeed : REAL; // bottles/min, limit of the operator; the same as Command.MachSpeed
    Jog : BOOL; // held down
    ReelNew : BOOL;
    State : DINT;
    StateText : STRING(16);
    Mode : DINT;
    Speed : REAL; // bottles/min
    SetSpeed : REAL;
    Design : REAL;
    Starved : BOOL;
    Blocked : BOOL;
    nTot : DINT; // this shift
    nBad : DINT;
    LifeTot : DINT;
    LifeBad : DINT;
    nBuf : DINT; // on the infeed conveyor
    nInside : DINT;
    K1 : DINT; // by kind: fills; rejects in a row; labels left; cases
    K2 : DINT; // missed pockets; -; rejects in a row; bottles in the open case
    Group : INT; // colour: 1 Execute, 2 Idle and Complete, 3 Suspended, 4 Held, 5 Stopped, 6 Aborted; the acting states go with them
    Acting : BOOL;
    Allow : WORD; // bit n: command n has a transition in this state
    Secs : DINT; // in this state
    Reason : STRING(40);
    Refusal : STRING(60);
    nRef : DINT;
    A1 : STRING(64);
    A2 : STRING(64);
    A3 : STRING(64);
    W1 : STRING(64);
    W2 : STRING(64);
    BufPct : REAL;
    Flow : INT; // marks on the infeed conveyor: 0 still, 1 slow, 2, 3 fast
    A : REAL; // shift, %
    P : REAL;
    Q : REAL;
    Oee : REAL;
    HA : REAL; // running hour, %
    HP : REAL;
    HQ : REAL;
    HOee : REAL;
    Mtbs : REAL; // min
    Stops : DINT;
END_STRUCT
END_TYPE

// one period of the OEE account; times in passes
TYPE ST_OeeSum :
STRUCT
    tPlan : DINT; // planned production time
    tRun : DINT; // in Execute
    nTot : DINT;
    nGood : DINT;
    rIdeal : LREAL; // bottles that the ideal rate would have made in tRun
    nStops : DINT; // unplanned ends of Execute
    aBy : ARRAY[0..32] OF DINT; // time outside Execute, by stop reason; 30 to 32 are planned
END_STRUCT
END_TYPE

TYPE ST_Top :
STRUCT
    ID : INT;
    t : DINT; // passes
END_STRUCT
END_TYPE

TYPE ST_RecLine :
STRUCT
    nTot : DINT;
    nGood : DINT;
    A : REAL;
    P : REAL;
    Q : REAL;
    Oee : REAL;
    aTop : ARRAY[1..3] OF ST_Top;
END_STRUCT
END_TYPE

// a closed shift: the machines, then the line
TYPE ST_ShiftRec :
STRUCT
    Shift : INT; // 0 = empty
    Day : DINT; // on which it began
    Closed : STRING(19);
    aM : ARRAY[1..CFG.nMach + 1] OF ST_RecLine;
END_STRUCT
END_TYPE

FUNCTION F_StateText : STRING(16)
VAR_INPUT
    State : DINT;
END_VAR
CASE State OF
    1: F_StateText := 'Clearing';
    2: F_StateText := 'Stopped';
    3: F_StateText := 'Starting';
    4: F_StateText := 'Idle';
    5: F_StateText := 'Suspended';
    6: F_StateText := 'Execute';
    7: F_StateText := 'Stopping';
    8: F_StateText := 'Aborting';
    9: F_StateText := 'Aborted';
    10: F_StateText := 'Holding';
    11: F_StateText := 'Held';
    12: F_StateText := 'Unholding';
    13: F_StateText := 'Suspending';
    14: F_StateText := 'Unsuspending';
    15: F_StateText := 'Resetting';
    16: F_StateText := 'Completing';
    17: F_StateText := 'Complete';
ELSE
    F_StateText := 'changing';
END_CASE
END_FUNCTION

// stop reasons, and the alarms and warnings (from 101 on)
FUNCTION F_ReasonText : STRING(40)
VAR_INPUT
    ID : DINT;
END_VAR
CASE ID OF
    0: F_ReasonText := 'Start or end of a run';
    1: F_ReasonText := 'Starved';
    2: F_ReasonText := 'Blocked';
    10: F_ReasonText := 'Short fills in a row';
    11: F_ReasonText := 'Capper torque, 3 in a row';
    12: F_ReasonText := 'Label reel empty: replace it';
    13: F_ReasonText := 'Vision: 5 rejects in a row';
    14: F_ReasonText := 'Jam at the infeed';
    15: F_ReasonText := 'Machine fault (drive)';
    16: F_ReasonText := 'Emergency stop';
    17: F_ReasonText := 'Power loss';
    18: F_ReasonText := 'State does not come to its end';
    20: F_ReasonText := 'Operator Hold';
    21: F_ReasonText := 'Operator Suspend';
    22: F_ReasonText := 'Operator Stop';
    30: F_ReasonText := 'Changeover';
    31: F_ReasonText := 'No order';
    32: F_ReasonText := 'Break';
    101: F_ReasonText := 'Label reel below 5 %';
    102: F_ReasonText := 'Count mismatch on the infeed';
    103: F_ReasonText := 'Impossible bottle count ignored';
ELSE
    F_ReasonText := '?';
END_CASE
END_FUNCTION
