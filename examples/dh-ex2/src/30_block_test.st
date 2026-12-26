// Belongs to the tests. Copying the controller to a real plant: leave this program out, and its call in MAIN.
// xRun makes every cycle long: 10 000 calls of each block. Never set it where a plant is controlled.
// Test of filter, PI and delay alone, at the real ratio of cycle and time constant but many calls in a cycle. Does nothing unless xRun is set (dh_tests.py).
// It stands between the check of the set values and the controllers and makes the cycle long: test E writes into that gap
PROGRAM BLOCK_TEST
VAR
    xRun : BOOL;
    nCalls : UDINT; // of each block
    fbLag10 : FB_LAG1; // 900 s, called as in a cycle of 10 ms: from 20 to 15.5
    fbLag1 : FB_LAG1; // the same as in a cycle of 1 ms
    fbPI : FB_PI; // TI 600 s in a cycle of 1 ms, 0.6 degC below the set value: the integral rises by 2.5 % in a million calls
    fbDly10 : FB_DELAY; // an hour in a cycle of 10 ms
    fbDly1 : FB_DELAY; // an hour in a cycle of 1 ms
    nDly10 : UDINT; // calls until its output came
    nDly1 : UDINT;
    i : INT;
END_VAR
IF NOT xRun THEN
    nCalls := 0;
    fbLag10(X := 20.0, TAU := 0.0, TS := 1.0);
    fbLag1(X := 20.0, TAU := 0.0, TS := 1.0);
    fbPI(EN_CTRL := FALSE);
    fbDly10(X := FALSE);
    fbDly1(X := FALSE);
    nDly10 := 0;
    nDly1 := 0;
    RETURN;
END_IF
IF nCalls = 0 THEN
    fbPI(PV := 44.0, SP := 45.0, EN_CTRL := TRUE, PBAND := 40.0, TI := 1.0, DZ := 0.5, TS := 36.0); // brings the integral to 90 %
END_IF
FOR i := 1 TO 10000 DO
    fbLag10(X := 15.5, TAU := 900.0, TS := 0.01);
    fbLag1(X := 15.5, TAU := 900.0, TS := 0.001);
    IF nCalls < 2000000 THEN
        fbPI(PV := 44.4, SP := 45.0, EN_CTRL := TRUE, PBAND := 40.0, TI := 600.0, DZ := 0.5, TS := 0.001);
    END_IF
    IF NOT fbDly10.Q THEN
        fbDly10(X := TRUE, DELAY := 3600.0, TS := 0.01);
        nDly10 := nDly10 + 1;
    END_IF
    IF NOT fbDly1.Q THEN
        fbDly1(X := TRUE, DELAY := 3600.0, TS := 0.001);
        nDly1 := nDly1 + 1;
    END_IF
END_FOR
IF nCalls < 4000000000 THEN
    nCalls := nCalls + 10000;
END_IF
END_PROGRAM

// Belongs to the tests as well. xGo: two PI controllers alike, 2000 calls, 0.1 s apart, in one cycle; one of them gets a measurement that is rJump off in one single call.
// Afterwards both must show the same again. Does nothing unless xGo is set.
PROGRAM PI_TEST
VAR
    xGo : BOOL;
    rErr : REAL; // set value minus measurement, degC
    rJump : REAL;
    nJump : INT := 1000; // the call with the jump
    rMax : REAL; // largest difference of the two outputs after that call, %
    rAt : REAL; // output of the disturbed one in that call: at a limit, or the test proves nothing
    A : FB_PI;
    B : FB_PI;
END_VAR
VAR_TEMP
    i : INT;
END_VAR
IF xGo THEN
    A(EN_CTRL := FALSE);
    B(EN_CTRL := FALSE);
    rMax := 0.0;
    A(PV := 44.0, SP := 45.0, EN_CTRL := TRUE, PBAND := 40.0, TI := 1.0, DZ := 0.5, TS := 20.0); // brings the integral to 50 %
    B(PV := 44.0, SP := 45.0, EN_CTRL := TRUE, PBAND := 40.0, TI := 1.0, DZ := 0.5, TS := 20.0);
    FOR i := 1 TO 2000 DO
        A(PV := 45.0 - rErr + SEL(i = nJump, 0.0, rJump), TI := 600.0, TS := 0.1);
        B(PV := 45.0 - rErr, TI := 600.0, TS := 0.1);
        IF i = nJump THEN
            rAt := A.Y;
        ELSIF i > nJump THEN
            rMax := MAX(rMax, ABS(A.Y - B.Y));
        END_IF
    END_FOR
    xGo := FALSE;
END_IF
END_PROGRAM
