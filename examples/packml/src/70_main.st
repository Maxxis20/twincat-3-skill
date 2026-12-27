// The line with its plant model, for the pages
PROGRAM MAIN
VAR
    Source : STRING(80) := CFG.Source; // which sources this program was made of
    Clock : FB_TIME;
    Pl : FB_PLANT;
    Lin : FB_LINE;
    Crew : FB_CREW := (On := TRUE);
    View : FB_VIEW;
    nCycle : DINT;
    Cold : BOOL; // everything as after the first download; the program clears it
END_VAR
VAR_TEMP // no client reaches these
    nPass : INT;
    nTo : INT;
END_VAR
nCycle := nCycle + 1;
IF Cold THEN
    MEMCPY(ADR(Clock), ADR(FRESH.Clock), SIZEOF(Clock));
    MEMCPY(ADR(Pl), ADR(FRESH.Pl), SIZEOF(Pl));
    MEMCPY(ADR(Lin), ADR(FRESH.Lin), SIZEOF(Lin));
    Cold := FALSE;
END_IF
Clock();
nTo := LIMIT(0, Clock.nPass, 500);
FOR nPass := 1 TO nTo DO
    Clock.Tick();
    Pl(aCmd := Lin.aCmd, SrcRun := Lin.SrcRun, SrcSpd := Lin.SrcSpd);
    Lin(aF := Pl.aF, MT := Clock.MT, Rig := FALSE, Alone := FALSE);
    Crew(Lin := Lin);
END_FOR
Lin.Show();
View(Lin := Lin);
RIGS();
END_PROGRAM
