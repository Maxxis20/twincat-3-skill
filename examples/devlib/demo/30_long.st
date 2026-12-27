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
    rLost : REAL; // the last output that was there instead, and what was asked for
    rLostWant : REAL;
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
                    rO := P.Out;
                    IF rO <> rWantOld THEN
                        nLost := nLost + 1;
                        rLost := rO;
                        rLostWant := rWantOld;
                    END_IF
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

// Belongs to the tests as well: the plain controller that LibPid is compared with. P, I and filtered D, span 100, set value 50; the integral
// stands still while the output of the call before is at its limit and it pushes further that way. No other limit, no check of anything.
FUNCTION_BLOCK FB_PIDREF
VAR_INPUT
    Pv : REAL;
    Auto : BOOL;
    Man : REAL;
    KP : LREAL;
    TI : LREAL; // s, 0 = no I part
    Td : REAL;
    DIR : BOOL; // TRUE: the output rises with the measurement
    LO : LREAL;
    HI : LREAL;
    TS : REAL;
END_VAR
VAR_OUTPUT
    Out : LREAL;
END_VAR
VAR
    rI : LREAL;
    rD : LREAL;
    rPvOld : REAL;
    xOld : BOOL;
END_VAR
VAR_TEMP
    e : LREAL;
    rStep : LREAL;
    rSign : LREAL;
END_VAR
rSign := SEL(DIR, -1.0, 1.0);
e := rSign * (Pv - 50.0);
IF Td > 0.0 THEN
    rD := rD + (rSign * KP * Td * (Pv - rPvOld) / TS - rD) * TS / (Td / 10.0 + TS);
ELSE
    rD := 0.0;
END_IF
rPvOld := Pv;
IF NOT Auto THEN
    Out := Man;
ELSE
    rStep := 0.0;
    IF TI > 0.0 THEN
        rStep := KP * TS / TI * e;
    END_IF
    IF NOT xOld THEN
        rD := 0.0; // a kick from before the change to Auto dies away, an integral that cancels it does not
        rI := Out - KP * e;
    ELSIF NOT (Out >= HI - 0.0001 AND rStep > 0.0) AND NOT (Out <= LO + 0.0001 AND rStep < 0.0) THEN
        rI := rI + rStep;
    END_IF
    Out := LIMIT(LO, KP * e + rI + rD, HI);
END_IF
xOld := Auto;
END_FUNCTION_BLOCK

// xGo: 2000 calls of both, 0.1 s apart, in one cycle: 100 in Manual at 40 % with the error rErr, then Auto; in one call the measurement is rJump off
PROGRAM PAIR_TEST
VAR
    xGo : BOOL;
    rErr : REAL;
    rJump : REAL;
    rTd : REAL;
    rKp : REAL := 2.0;
    rTi : REAL := 120.0;
    xDir : BOOL := TRUE;
    rLo : REAL := 0.0;
    rHi : REAL := 100.0;
    nJump : INT := 150; // the call with the jump
    nWrite : INT; // before this call rWrite goes into the LREAL nOff bytes behind the start of A, as a client would do it; 0 = never
    nOff : UDINT;
    nOff2 : UDINT; // > 0: rWrite goes there too, in the same moment
    rWrite : LREAL;
    xByte : BOOL; // one byte instead, a BOOL: xWrite
    xWrite : BOOL;
    xReal : BOOL; // a REAL of 4 bytes instead: rWrite4
    rWrite4 : REAL;
    nDone : UDINT; // writes done, so that the test sees that they were
    rMax : LREAL; // largest difference of the two outputs, in any call
    rEnd : LREAL; // the same from Td after the jump on, ten times the time of the D filter
    rLow : LREAL; // lowest and highest output of the plain one: the jump has to reach a limit, or this proves nothing
    rHigh : LREAL;
    A : LibPid;
    B : FB_PIDREF;
END_VAR
VAR_TEMP
    i : INT;
    rPv : REAL;
    rDiff : LREAL;
    pW : POINTER TO LREAL;
    pX : POINTER TO BOOL;
    pR : POINTER TO REAL;
END_VAR
IF xGo THEN
    rMax := 0.0;
    rEnd := 0.0;
    rLow := 100.0;
    rHigh := 0.0;
    A.OpOut := 40.0;
    A.OpSp := 50.0;
    FOR i := 1 TO 2000 DO
        IF i = nWrite AND nOff > 0 AND nOff <= SIZEOF(A) - SEL(xByte, 8, 1) THEN
            nDone := nDone + 1;
            IF xByte THEN
                pX := ADR(A) + nOff;
                pX^ := xWrite;
            ELSIF xReal THEN
                pR := ADR(A) + nOff;
                pR^ := rWrite4;
            ELSE
                pW := ADR(A) + nOff;
                pW^ := rWrite;
                IF nOff2 > 0 AND nOff2 <= SIZEOF(A) - 8 THEN
                    pW := ADR(A) + nOff2;
                    pW^ := rWrite;
                END_IF
            END_IF
        END_IF
        rPv := 50.0 + rErr + SEL(i = nJump, 0.0, rJump);
        A(Pv := rPv, OpMode := SEL(i > 100, 1, 2), Kp := rKp, Ti := rTi, Td := rTd, Dir := xDir, SpRate := 0.0, OutLo := rLo, OutHi := rHi, TS := 0.1);
        B(Pv := rPv, Auto := i > 100, Man := 40.0, KP := rKp, TI := rTi, Td := rTd, DIR := xDir, LO := rLo, HI := rHi, TS := 0.1);
        rDiff := ABS(A.Out - B.Out);
        IF i > 100 THEN
            rMax := MAX(rMax, rDiff);
            rLow := MIN(rLow, B.Out);
            rHigh := MAX(rHigh, B.Out);
        END_IF
        IF i > nJump + REAL_TO_INT(rTd * 10.0) + 1 THEN
            rEnd := MAX(rEnd, rDiff);
        END_IF
    END_FOR
    xGo := FALSE;
END_IF
END_PROGRAM
