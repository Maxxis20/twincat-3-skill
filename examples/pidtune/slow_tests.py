"""tc.sh test <AMS NetId> slow_tests.py : not at the same time as tune_tests.py, it fills the cycles"""
import time

NAN, BIG = float("nan"), 3.0e38
R, D = "RIGS.R1.", "RIGS.D1."
DHSETS = {"TOUT_FALLBACK": 0.0, "TOUT_FILT_T": 900.0, "DHW_SP": 58.0, "DHW_PID_P": 60.0, "DHW_PID_I": 15.0, "DHW_HI_LIM": 65.0, "DHW_LO_LIM": 50.0, "DHW_ALM_DLY": 300.0, "SUM_START": 16.0, "SUM_STOP": 18.0,
          "SUM_DLY": 3600.0, "CRV_N20": 58.0, "CRV_0": 41.0, "CRV_P20": 20.0, "TS_MIN": 18.0, "TS_MAX": 70.0, "HEAT_PID_P": 40.0, "HEAT_PID_I": 60.0, "HEAT_HI_LIM": 80.0, "HEAT_LO_LIM": 8.0,
          "HEAT_ALM_DLY": 600.0, "SIM_TOUT": -5.0, "SIM_TAP": 6.0, "SIM_SPEED": 1.0, "DEAD1": 3.0, "DEAD2": 10.0}
TYPED = {"Pid.Kp": 2.0, "Pid.Ti": 120.0, "Pid.Td": 0.0, "Pid.OpSp": 50.0}


def cold(p, *rigs):
    for r in rigs:
        p.c.write_by_name(r + "Cold", True); p.wait(r + "Cold", False, 10)
        p.c.write_by_name(r + "Clock.PASSES", 200); p.c.write_by_name(r + "Clock.RunTo", 1.0e9)
    time.sleep(1)


def stop(p, *rigs):
    for r in rigs:
        p.c.write_by_name(r + "Clock.RunTo", 0.0)
    time.sleep(0.5)


def test_M0_program(p):
    print("   program:", p.get("MAIN.Source"))


def test_M1_inside_the_pass(p):
    """no number and far too large numbers into the pop-up, the controller and the set values of the district heating, while the loops are being worked out: 200 passes in a cycle"""
    cold(p, R, D)
    w = p.c.write_by_name
    n, t0, m0, c0 = 0, time.time(), p.get(R + "Clock.MT"), p.get("MAIN.Evt.nCount")
    while time.time() < t0 + 45:
        for v in (NAN, BIG):
            for k in DHSETS:
                w(D + "Dh." + k, v); n += 1
            for k in ("Kp", "Ti", "Td", "OpOut"):
                w(R + "A.Tune.H." + k, v); n += 1
            for k in ("Kp", "Ti"):
                w(D + "Dh.T1.H." + k, v); n += 1
            for k in TYPED:
                w(R + "A." + k, v); n += 1
        for k, v in (("A.Tune.H.Rule", 32767), ("A.Tune.H.Rule", -5), ("A.Tune.H.Mode", -32768), ("A.Tune.H.Mode", 77)):
            w(R + k, v); n += 1
        for r in (R, D):
            w(r + "Clock.RunTo", NAN); w(r + "Clock.RunTo", 1.0e9); n += 1
        s = p.c.read_state()[0]
        assert s == 5, f"the PLC has stopped (state {s}) after {n} writes"
    m1 = p.get(R + "Clock.MT")
    stop(p, R, D)
    wrong = [(k, v, p.get(D + "Dh." + k)) for k, v in DHSETS.items() if not abs(p.get(D + "Dh." + k) - v) < 1e-4]
    wrong += [(k, v, p.get(R + "A." + k)) for k, v in TYPED.items() if not abs(p.get(R + "A." + k) - v) < 1e-4]
    y = p.get(R + "A.Plant.Y"), p.get(D + "Dh.TE1")
    print(f"   {n} writes in {time.time() - t0:.0f} s, {(m1 - m0) * 10:.0f} passes, the PLC runs; values not back: {wrong}; model A at {y[0]:.2f} % (50), hot water {y[1]:.2f} degC (58)")
    assert not wrong and m1 - m0 > 1000 and abs(y[0] - 50) < 0.5 and abs(y[1] - 58) < 1


def test_M3_buttons(p):
    """Start, Abort and Undo pressed at any moment of a pass: none is lost. Apply is read by the same lines"""
    cold(p, R)
    p.c.write_by_name(R + "Grp", 9)                          # another tuner has the group: every start is refused with reason 16
    q, h = R + "A.Tune.Core.", R + "A.Tune.H."
    rounds = [("OpStart", "Refused", 0, 16), ("OpAbort", "Refused", 5, 0), ("OpUndo", "xOld", True, False)]
    n, lost, t0 = 0, {}, time.time()
    p.c.write_by_name(q + "rOldKp", 2.0); p.c.write_by_name(q + "rOldTi", 120.0)
    while time.time() < t0 + 45:
        for b, v, pre, want in rounds:
            p.c.write_by_name(q + v, pre); time.sleep(0.004)
            if p.get(q + v) != pre:
                continue
            p.c.write_by_name(h + b, True); n += 1
            for _ in range(200):
                if not p.get(h + b):
                    break
                time.sleep(0.002)
            else:
                raise AssertionError(f"{b} was never taken")
            time.sleep(0.03)
            if p.get(q + v) != want:
                lost[b] = lost.get(b, 0) + 1
    p.c.write_by_name(R + "Grp", 0)
    stop(p, R)
    print(f"   {n} presses of 3 buttons, without effect: {lost}")
    assert n > 300 and not lost
