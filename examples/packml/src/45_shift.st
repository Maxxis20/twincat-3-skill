// The calendar: shifts 06-14, 14-22, 22-06, with a break of 30 min four hours after the beginning of each. The clock counts passes, so it follows the
// time factor of the model and stands still while the controller is off; a real line takes the clock of the controller. PERSISTENT.
FUNCTION_BLOCK FB_SHIFT
VAR_INPUT
    Tick : BOOL := TRUE; // one pass
END_VAR
VAR_OUTPUT PERSISTENT
    Day : DINT := 1;
    Sod : DINT := 216000; // passes since midnight; starts at 06:00
    ShiftDay : DINT := 1; // day on which the running shift began
    nShift : INT := 1;
END_VAR
VAR PERSISTENT
    nRun : INT := 1; // the running shift; nShift only shows it, so a number written there closes nothing
END_VAR
VAR_OUTPUT
    nHour : INT := 1; // hour of the shift, 1 to 8
    Pause : BOOL; // break
    Closed : BOOL; // for one pass: the shift nOld is over
    nOld : INT;
    OldDay : DINT;
    Stamp : STRING(19); // 'day 3 14:05:09'
END_VAR
VAR
    nSec : DINT := -1;
END_VAR
VAR_TEMP // no client reaches these
    nIn : DINT; // passes since the beginning of the shift
    n : INT;
END_VAR
IF Tick THEN
    Sod := Sod + 1;
END_IF
IF Sod >= 864000 THEN
    Sod := 0;
    Day := Day + 1;
END_IF
Sod := MAX(Sod, 0);
IF Day < 1 OR Day > 1000000 THEN
    Day := 1;
END_IF
nIn := (Sod + 864000 - 216000) MOD 864000;
n := DINT_TO_INT(nIn / 288000) + 1;
nIn := nIn MOD 288000;
nHour := DINT_TO_INT(nIn / 36000) + 1;
Pause := nIn >= 144000 AND nIn < 162000;
IF nRun < 1 OR nRun > 3 THEN
    nRun := n;
END_IF
Closed := n <> nRun;
IF Closed THEN
    nOld := nRun;
    OldDay := ShiftDay;
    nRun := n;
    ShiftDay := SEL(Sod < 216000, Day, Day - 1); // the night shift began yesterday
END_IF
nShift := nRun;
IF Sod / 10 <> nSec THEN
    nSec := Sod / 10;
    Stamp := CONCAT(CONCAT(CONCAT('day ', DINT_TO_STRING(Day)), ' '), CONCAT(CONCAT(F_Two(nSec / 3600), ':'), CONCAT(CONCAT(F_Two(nSec / 60 MOD 60), ':'), F_Two(nSec MOD 60))));
END_IF
END_FUNCTION_BLOCK

FUNCTION F_Two : STRING(4)
VAR_INPUT
    n : DINT;
END_VAR
F_Two := RIGHT(CONCAT('0', DINT_TO_STRING(n)), 2);
END_FUNCTION
