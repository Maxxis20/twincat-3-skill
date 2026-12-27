// What all rooms share: weather, building schedule, air handling unit.
TYPE ST_Env :
STRUCT
    Oa : REAL := 0.0; // outdoor, °C
    Sched : BOOL := TRUE;
    TSup : REAL := 18.0; // supply air, °C
    XSup : REAL := 5.4; // its moisture, g/kg
    PDuct : REAL := 80.0; // Pa
    Run : BOOL := TRUE;
    AhuOk : BOOL := TRUE; // the link to the air handling unit
END_STRUCT
END_TYPE

// Plant model of one room with its field devices: heat, CO2 and moisture balance, radiator, cooling panel, VAV box, room sensor.
FUNCTION_BLOCK FB_ROOMSIM
VAR_INPUT
    Par : ST_RoomPar;
    Env : ST_Env;
    Hv : REAL; // % from the room block
    Cv : REAL;
    QSp : REAL; // l/s
    TS : REAL := 0.5;
    People : INT; // test inputs from here on
    PirOff : BOOL; // people sit, but the sensor sees nothing
    Gain : REAL; // extra heat, W
    XAdd : REAL; // extra moisture, g/s
    ErrT : INT; // 1 status bad, 2 reads -40, 3 no number, 4 the value stands still, 5 no new readings
    ErrCO2 : INT; // 2 reads 9999
    ErrRH : INT; // 2 reads -40
    ErrQ : BOOL; // no status
    ErrDmp : BOOL;
    ErrPir : BOOL;
    FixT : REAL := -999.0; // the sensor reads this; -999 = the model
    FixCO2 : REAL := -999.0;
    FixRH : REAL := -999.0;
    Stuck : BOOL; // the damper stays where it is
    Narrow : REAL := 1.0; // share of the air the branch lets through
    AddDmp : REAL; // the damper reports this much more, %
    AddQ : REAL; // zero error of the airflow, l/s
    HvFlt : BOOL;
    CvFlt : BOOL;
END_VAR
VAR_INPUT PERSISTENT
    FirstT : REAL := -999.0; // what the sensor reads in the first pass after the next start, once; -999 = the model
END_VAR
VAR_OUTPUT
    Fld : ST_RoomIn;
    T : LREAL := 21.0; // °C
    CO2 : LREAL := 420.0; // ppm
    X : LREAL := 5.4; // g water per kg air: a room that warms up keeps it, and its relative humidity falls
    Q : LREAL; // l/s
    Pos : LREAL; // damper, %
    HvPos : LREAL; // valve and radiator, %
    CvPos : LREAL;
END_VAR
VAR
    rVol : REAL; // m3
    rAvail : REAL;
    rLeak : REAL; // air through doors and walls, l/s
    e : LREAL; // vapour pressure, hPa
    rRH : REAL;
    nRnd : UDINT := 4711;
    nCnt : UINT;
    rTick : LREAL;
    xInit : BOOL;
END_VAR
// a valve, a damper: whatever the output says, they stay inside their travel
F_Fix(ADR(Hv), 0.0, 100.0, 0.0);
F_Fix(ADR(Cv), 0.0, 100.0, 0.0);
F_Fix(ADR(QSp), 0.0, 1.0E5, 0.0);
// test inputs and memory: no wrong number stays
F_Fix(ADR(Env.Oa), -60.0, 60.0, 0.0);
F_Fix(ADR(Env.TSup), -30.0, 80.0, 18.0);
F_Fix(ADR(Env.XSup), 0.0, 30.0, 5.4);
F_Fix(ADR(Env.PDuct), -100.0, 1000.0, 0.0);
F_Fix(ADR(Gain), -1.0E5, 1.0E5, 0.0);
F_Fix(ADR(XAdd), -100.0, 100.0, 0.0);
F_Fix(ADR(Narrow), 0.0, 1.0, 1.0);
F_Fix(ADR(AddDmp), -200.0, 200.0, 0.0);
F_Fix(ADR(AddQ), -1.0E4, 1.0E4, 0.0);
F_Fix(ADR(FixT), -999.0, 1.0E6, -999.0);
F_Fix(ADR(FirstT), -999.0, 1.0E6, -999.0);
F_Fix(ADR(FixCO2), -999.0, 1.0E6, -999.0);
F_Fix(ADR(FixRH), -999.0, 1.0E6, -999.0);
F_FixL(ADR(T), -60.0, 200.0, 21.0);
F_FixL(ADR(CO2), 0.0, 1.0E6, 420.0);
F_FixL(ADR(X), 0.0, 100.0, 5.4);
F_FixL(ADR(Q), 0.0, 1.0E4, 0.0);
F_FixL(ADR(Pos), 0.0, 100.0, 0.0);
F_FixL(ADR(HvPos), 0.0, 100.0, 0.0);
F_FixL(ADR(CvPos), 0.0, 100.0, 0.0);
F_FixL(ADR(rTick), 0.0, 100.0, 0.0);
People := LIMIT(0, People, 500);
rVol := Par.Area * 2.7;
rLeak := rVol * 0.03; // 0.1 air changes an hour
// VAV box: drives its own damper to the wanted airflow. Fully open it passes 1.25 x QMax at 80 Pa
rAvail := MAX(1.25 * Par.QMax * SQRT(MAX(Env.PDuct, 0.0) / 80.0) * Narrow, 0.01);
IF NOT Stuck THEN
    Pos := LIMIT(Pos - TS / 0.9, MIN(QSp / rAvail * 100.0, 100.0), Pos + TS / 0.9); // 90 s from end to end
END_IF
Q := Q + (rAvail * Pos / 100.0 - Q) * TS / 5.0;
HvPos := HvPos + (Hv - HvPos) * TS / 120.0;
CvPos := CvPos + (Cv - CvPos) * TS / 120.0;
// 60 W/m2 radiator, 80 W/m2 cooling panel, 100 W a person, 2 W/K a m2 to the outside, 10 kJ/K a m2 of air and furniture
T := T + (Par.Area * (60.0 * HvPos - 80.0 * CvPos) / 100.0 + 100.0 * People + Gain + SEL(People > 0, 0.0, 10.0) * Par.Area
    + 2.0 * Par.Area * (Env.Oa - T) + 1.2 * Q * (Env.TSup - T)) * TS / (10000.0 * Par.Area);
CO2 := CO2 + ((Q + rLeak) * (420.0 - CO2) + 5200.0 * People) * TS / (rVol * 1000.0);
X := MAX(X + ((Q + rLeak) * 0.0012 * (Env.XSup - X) + 0.0153 * People + XAdd) * TS / (rVol * 1.2), 0.1);
e := X * 1013.0 / (622.0 + X);
rRH := LREAL_TO_REAL(MIN(e / (6.112 * EXP(17.62 * T / (243.12 + T))) * 100.0, 100.0));

// the room sensor reports every 30 s and on a change; here every second pass
rTick := rTick + TS;
IF rTick >= 1.0 THEN
    rTick := 0.0;
    nCnt := nCnt + 1;
END_IF
Fld.T := Sens(rVal := LREAL_TO_REAL(T) + 0.05 * Noise(), rFix := FixT, nErr := ErrT, rWrong := -40.0, Last := Fld.T);
IF NOT xInit AND FirstT > -900.0 THEN
    Fld.T.Val := FirstT;
    FirstT := -999.0;
END_IF
xInit := TRUE;
Fld.CO2 := Sens(rVal := LREAL_TO_REAL(CO2) + 4.0 * Noise(), rFix := FixCO2, nErr := ErrCO2, rWrong := 9999.0, Last := Fld.CO2);
Fld.RH := Sens(rVal := rRH + 0.3 * Noise(), rFix := FixRH, nErr := ErrRH, rWrong := -40.0, Last := Fld.RH);
Fld.Pir.Val := People > 0 AND NOT PirOff;
Fld.Pir.Ok := NOT ErrPir;
Fld.Q.Val := LREAL_TO_REAL(Q) + AddQ;
Fld.Q.Ok := NOT ErrQ;
Fld.Damper.Val := LREAL_TO_REAL(LIMIT(0.0, Pos, 100.0)) + AddDmp;
Fld.Damper.Ok := NOT ErrDmp;
Fld.TSup.Val := Env.TSup;
Fld.TSup.Ok := Env.AhuOk;
Fld.PDuct.Val := Env.PDuct;
Fld.PDuct.Ok := Env.AhuOk;
Fld.Run.Val := Env.Run;
Fld.Run.Ok := Env.AhuOk;
Fld.Sched := Env.Sched;
Fld.HvFlt := HvFlt;
Fld.CvFlt := CvFlt;
METHOD Noise : REAL
nRnd := nRnd * 1103515245 + 12345;
Noise := DWORD_TO_REAL(SHR(UDINT_TO_DWORD(nRnd), 16) AND 16#7FFF) / 16383.5 - 1.0;
END_METHOD
METHOD Sens : ST_Sens
VAR_INPUT
    rVal : REAL;
    rFix : REAL;
    nErr : INT;
    rWrong : REAL;
    Last : ST_Sens;
END_VAR
VAR
    nNan : DWORD;
    pNan : POINTER TO REAL;
END_VAR
Sens := Last;
IF nErr <> 5 THEN
    Sens.Cnt := nCnt;
END_IF
Sens.Ok := nErr <> 1;
IF nErr = 2 THEN
    Sens.Val := rWrong;
ELSIF nErr = 3 THEN
    nNan := 16#7FC00000;
    pNan := ADR(nNan);
    Sens.Val := pNan^;
ELSIF nErr < 4 THEN
    Sens.Val := SEL(rFix > -900.0, rVal, rFix);
END_IF
END_METHOD
END_FUNCTION_BLOCK

// Stand-in for the air handling unit that supplies the floor, with its duct: supply fan and pressure controller from the device library. The
// pressure falls when the dampers take more air, so the floor gets no more than the fan delivers.
FUNCTION_BLOCK FB_AHU
VAR_INPUT
    Req : BOOL; // run request of the floor
    PSp : REAL := 80.0; // Pa
    TSet : REAL := 18.0; // °C
    QTot : REAL; // air the rooms take, l/s
    QNom : REAL := 900.0;
    TS : REAL := 0.5;
    LinkOff : BOOL; // test: no answer
    PLost : BOOL; // test: no duct pressure
    Fail : BOOL; // test: overload of the fan
    nFbLost : DINT; // test: for so many passes the running feedback of the fan is missing
    FixT : REAL := -999.0; // test: supply air
END_VAR
VAR_OUTPUT
    Out : ST_AhuIn;
    P : LREAL; // Pa
    TSup : LREAL := 18.0;
    SF01 : LibMotor;
    PIC01 : LibPid;
END_VAR
VAR PERSISTENT
    xSet : BOOL;
END_VAR
VAR
    fbFb : FB_DLY;
    rN : LREAL; // speed, 0 to 1
    nMode : INT;
END_VAR
IF NOT xSet THEN
    xSet := TRUE;
    PIC01.OpMode := 2;
END_IF
nMode := PIC01.OpMode;
IF nMode <> 1 AND nMode <> 2 THEN // by hand or automatic; its cascade has no source here
    PIC01.OpMode := 2;
END_IF
F_Fix(ADR(PSp), 0.0, 400.0, 80.0);
F_Fix(ADR(TSet), 5.0, 40.0, 18.0);
F_Fix(ADR(QNom), 1.0, 1.0E6, 900.0);
F_Fix(ADR(FixT), -999.0, 1000.0, -999.0);
F_FixL(ADR(P), 0.0, 1000.0, 0.0);
F_FixL(ADR(TSup), -30.0, 80.0, 18.0);
F_FixL(ADR(rN), 0.0, 1.0, 0.0);
fbFb(X := SF01.Out, DLY := 2.0, TS := TS);
SF01(AutoCmd := Req, RunFb := fbFb.Q AND nFbLost <= 0, OvlOk := NOT Fail, OpMode := 2, MaxStarts := 20, FbTime := 5.0, FbLoss := 1.0, StartWin := 3600.0, TS := TS,
    // not used here, but set in every call: an input that is left out keeps what a client writes into it
    LocRem := TRUE, LocStart := FALSE, LocStop := TRUE, SafIlk1 := TRUE, SafIlk2 := TRUE, SafIlk3 := TRUE, SafIlk4 := TRUE, PrcIlk1 := TRUE, PrcIlk2 := TRUE, PrcIlk3 := TRUE, PrcIlk4 := TRUE,
    Perm1 := TRUE, Perm2 := TRUE, Perm3 := TRUE, Perm4 := TRUE, Sim := FALSE,
    ResetIn := FALSE, MaintHrs := 0.0, MaintStarts := 0);
// it follows the command of the fan, not its running feedback: one call without that would throw the integral away. When it stays away, the motor block takes the command back
PIC01(SpExt := PSp, Pv := LREAL_TO_REAL(P), OpSp := PSp, TrkOn := NOT SF01.RunCmd, TrkVal := 0.0, TS := TS,
    Dir := FALSE, Kp := 0.5, Ti := 20.0, Td := 0.0, PvLo := 0.0, PvHi := 200.0, SpLo := 0.0, SpHi := 200.0, SpRate := 0.0, OutLo := 15.0, OutHi := 100.0, DevLim := 100.0, DevDly := 60.0,
    PvBad := FALSE, Sim := FALSE, BadAct := 1, SafeOut := 0.0);
rN := rN + (SEL(fbFb.Q, 0.0, PIC01.Out / 100.0) - rN) * TS / 20.0;
P := MAX(P + (350.0 * rN * rN - 150.0 * (QTot / QNom) * (QTot / QNom) - P) * TS / 5.0, 0.0);
IF FixT > -900.0 THEN
    TSup := FixT;
ELSE
    TSup := TSup + (SEL(fbFb.Q, 21.0, TSet) - TSup) * TS / 300.0;
END_IF
Out.Run.Val := SF01.Running;
nFbLost := MAX(nFbLost - 1, 0);
Out.Run.Ok := NOT LinkOff;
Out.Fault := SF01.Fault AND NOT LinkOff;
Out.PDuct.Val := LREAL_TO_REAL(P);
Out.PDuct.Ok := NOT LinkOff AND NOT PLost;
Out.TSup.Val := LREAL_TO_REAL(TSup);
Out.TSup.Ok := NOT LinkOff;
END_FUNCTION_BLOCK
