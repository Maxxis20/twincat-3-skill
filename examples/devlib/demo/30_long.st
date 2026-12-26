// Belongs to the tests (long_tests.py). Leave this program, and its call in MAIN, out of a real plant.
// xRun makes every cycle long: 10 000 calls of each of the four blocks, 1 ms apart in block time. Never set it where a plant is controlled.
// While it runs, most writes over ADS land inside a block; and the hours of a slow filter, integral and delay pass in seconds.
PROGRAM LONG_TEST
VAR
    xRun : BOOL;
    xOld : BOOL;
    nCalls : DINT;
    nHH : DINT; // calls until the delay of 2400 s was over
    xWatch : BOOL; // the output has to stay at 40 %, the measurement at 50 %
    nJump : DINT; // calls after which one of them did not
    rOut : REAL; // the last one that did not
    rPv : REAL;
    xMan : BOOL; // a client writes OpMode 1, OpOut and rWant in one request; 3 calls after the request the output must be rWant
    rWant : REAL;
    nMan : DINT; // times judged
    nLost : DINT; // times the operator's output was not there
    nWait : INT;
    rWantOld : REAL;
    xClose : BOOL; // a client switches M.Sim; MaxStarts 1, StartWin 0.0035: in the call after a closing the start limit must be there
    nClose : DINT; // closings of the contactor
    nMiss : DINT; // closings that are not in the start history
    xOutOld : BOOL;
    xRose : BOOL;
    M : LibMotor := (OvlOk := TRUE);
    V : LibValve := (ZSC := TRUE);
    A : LibAnalog := (Raw := 12.0);
    P : LibPid := (Pv := 50.0);
END_VAR
VAR_TEMP
    i : DINT;
    rO : REAL;
    rA : REAL;
END_VAR
IF xRun AND NOT xOld THEN
    nCalls := 0;
    nHH := 0;
    A.LimHH := 10.0;
    A.DlyHHLL := 2400.0;
    A.FiltT := 0.0;
    A.Raw := 4.0; // 0 %: HH goes out
    A(TS := 0.001);
    A.Raw := 20.0; // 100 %: the filter starts there
    A(TS := 0.001);
    A.FiltT := 300.0;
    A.Raw := 12.0; // and goes to 50 %
    P.Kp := 1.0;
    P.Ti := 3600.0;
    P.Td := 0.0;
    P.OpSp := 50.0;
    P.SpRate := 0.0;
    P.Pv := 50.5; // error 0.5 %
    P.OpMode := 1;
    P.OpOut := 40.0;
    P(TS := 0.001);
    P.OpMode := 2;
END_IF
xOld := xRun;
IF xRun THEN
    FOR i := 1 TO 10000 DO
        M(TS := 0.001);
        V(TS := 0.001);
        A(TS := 0.001);
        P(TS := 0.001);
        nCalls := nCalls + 1;
        IF xWatch THEN
            rO := P.Out;
            rA := A.Pv;
            IF NOT F_IsNum(rO) THEN // a client wrote it after the call: the next call puts it right
                rO := 40.0;
            END_IF
            IF NOT F_IsNum(rA) THEN
                rA := 50.0;
            END_IF
            IF ABS(rO - 40.0) > 0.01 OR ABS(rA - 50.0) > 0.01 THEN
                nJump := nJump + 1;
                rOut := rO;
                rPv := rA;
            END_IF
        END_IF
        IF xClose THEN
            IF xRose THEN
                nClose := nClose + 1;
                nMiss := nMiss + SEL(M.StartInh, 1, 0);
            END_IF
            xRose := M.Out AND NOT xOutOld;
            xOutOld := M.Out;
        END_IF
        IF xMan THEN
            IF rWant <> rWantOld THEN // rWant comes last in a request: the other two are there
                rWantOld := rWant;
                nWait := 1;
            ELSIF nWait > 0 THEN
                nWait := nWait + 1;
            END_IF
            IF nWait >= 4 THEN
                IF P.Mode = 1 THEN // else this program took the mode back at the same moment
                    nMan := nMan + 1;
                    nLost := nLost + SEL(P.Out = rWant, 1, 0);
                END_IF
                nWait := 0;
                P.OpMode := 2;
            END_IF
        END_IF
        IF A.HH AND nHH = 0 THEN
            nHH := nCalls;
        END_IF
    END_FOR
END_IF
END_PROGRAM
