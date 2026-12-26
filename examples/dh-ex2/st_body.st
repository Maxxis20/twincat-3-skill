fbCycle(SPEED := SV.SIM_SPEED, TS => TS);
// inputs: no I/O modules, the temperatures are those of the plant model in the last cycle
fbIn1(X := fbPlant.TE2B, Y => TE2B);
fbIn2(X := fbPlant.TE1, Y => TE1);
fbIn3(X := fbPlant.TE2A, Y => TE2A);

// Outdoor temperature: range check, fallback, slow filter
TE2B_FAULT := TE2B < -45.0 OR TE2B > 50.0;
rOut := SEL(TE2B_FAULT, TE2B, SV.TOUT_FALLBACK);
fbOutFilt(X := rOut, TAU := SV.TOUT_FILT_T, TS := TS, Y => TE2B_F);

// Domestic hot water TC1. A fault of P1 is an alarm only: hot water flows through the exchanger without it
TE1_FAULT := TE1 < -20.0 OR TE1 > 120.0;
P1_RUN := DHW_ENABLE;
P1_FAULT := SIM_P1_TRIP;
xEn1 := P1_RUN AND NOT TE1_FAULT;
fbPI1(PV := TE1, SP := SV.DHW_SP, EN_CTRL := xEn1, PBAND := SV.DHW_PID_P, TI := SV.DHW_PID_I, DZ := 0.5, TS := TS, Y => TV1);
fbAlm1(X := xEn1 AND (TE1 > SV.DHW_HI_LIM OR TE1 < SV.DHW_LO_LIM), DELAY := SV.DHW_ALM_DLY, TS := TS, Q => DHW_TEMP_ALM);

// Heating TC2. Summer stop: reset dominant, overlapping limits give heating. A fault of P2 closes TV2
TE2A_FAULT := TE2A < -20.0 OR TE2A > 120.0;
fbSumDly(X := TE2B_F > SV.SUM_STOP, DELAY := SV.SUM_DLY, TS := TS);
fbSummer(SET := fbSumDly.Q, RESET1 := TE2B_F < SV.SUM_START, Q1 => SUMMER);
P2_RUN := HEAT_ENABLE AND NOT SUMMER;
P2_FAULT := SIM_P2_TRIP;
fbCurve(X := TE2B_F, YN20 := SV.CRV_N20, Y0 := SV.CRV_0, YP20 := SV.CRV_P20, TSMIN := SV.TS_MIN, TSMAX := SV.TS_MAX, Y => HEAT_SP);
xEn2 := P2_RUN AND NOT TE2A_FAULT AND NOT P2_FAULT;
fbPI2(PV := TE2A, SP := HEAT_SP, EN_CTRL := xEn2, PBAND := SV.HEAT_PID_P, TI := SV.HEAT_PID_I, DZ := 0.5, TS := TS, Y => TV2);
fbAlm2(X := TE2A > SV.HEAT_HI_LIM OR TE2A < SV.HEAT_LO_LIM, DELAY := SV.HEAT_ALM_DLY, TS := TS, Q => HEAT_TEMP_ALM);

// Common alarm: no latching, no acknowledgement
ALARM_SUM := TE2B_FAULT OR TE1_FAULT OR DHW_TEMP_ALM OR TE2A_FAULT OR HEAT_TEMP_ALM OR P1_FAULT OR P2_FAULT;

// plant model: the temperatures of the next cycle
fbPlant(TV1 := TV1, TV2 := TV2, P1 := P1_RUN, P2 := P2_RUN, TOUT := SV.SIM_TOUT, TAP := SV.SIM_TAP, P1_TRIP := SIM_P1_TRIP,
    P2_TRIP := SIM_P2_TRIP, TS := TS, HOLD := SIM_HOLD, P1_ON => P1_ON, P2_ON => P2_ON);
