// For the tests only: separate copies of the line and its plant, each with its own time, one for each test lane. A copy stands still until a test
// moves RunTo. Delete this file and the call of RIGS in MAIN for a real line.
FUNCTION_BLOCK FB_RIG
VAR_INPUT
    Cold : BOOL; // test: as after the first download; the block clears it. Not TRUE at the start, or a restart test tests nothing
END_VAR
VAR_OUTPUT
    Clock : FB_TIME := (STEP := TRUE);
    Pl : FB_PLANT;
    Lin : FB_LINE;
    Crew : FB_CREW;
END_VAR
VAR_TEMP // no client reaches these
    i : INT;
    nTo : INT;
END_VAR
IF Cold THEN // over the used blocks goes the image of blocks that were never called
    MEMCPY(ADR(Clock), ADR(FRESH.Clock), SIZEOF(Clock));
    MEMCPY(ADR(Pl), ADR(FRESH.Pl), SIZEOF(Pl));
    MEMCPY(ADR(Lin), ADR(FRESH.Lin), SIZEOF(Lin));
    MEMCPY(ADR(Crew), ADR(FRESH.Crew), SIZEOF(Crew));
    Clock.STEP := TRUE;
    Cold := FALSE;
END_IF
Clock();
nTo := LIMIT(0, Clock.nPass, 500);
FOR i := 1 TO nTo DO
    Clock.Tick();
    Pl(aCmd := Lin.aCmd, SrcRun := Lin.SrcRun, SrcSpd := Lin.SrcSpd);
    Lin(aF := Pl.aF, MT := Clock.MT, Rig := TRUE);
    Crew(Lin := Lin);
END_FOR
Lin.Show();
END_FUNCTION_BLOCK

// GVL FRESH
VAR_GLOBAL
    Clock : FB_TIME; // never called: the picture of a cold start
    Pl : FB_PLANT;
    Lin : FB_LINE;
    Crew : FB_CREW;
END_VAR

PROGRAM RIGS
VAR
    R1 : FB_RIG;
    R2 : FB_RIG;
    R3 : FB_RIG;
    R4 : FB_RIG;
END_VAR
R1();
R2();
R3();
R4();
END_PROGRAM
