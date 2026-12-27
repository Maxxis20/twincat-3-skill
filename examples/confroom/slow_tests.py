"""tc.sh test <AMS NetId> slow_tests.py : not at the same time as confroom_tests.py, it fills the cycles"""
import time

NAN, INF, BIG = float("nan"), float("inf"), 3.0e38
R, F = "RIGS.R1.", "RIGS.F1."
OP = {"HOcc": 21.0, "COcc": 24.0, "HStby": 19.0, "CStby": 26.0, "HUnocc": 16.0, "CUnocc": 28.0, "Offset": 0.0, "CO2Sp": 800.0, "CO2Lim": 1000.0, "RhLim": 60.0}
CFG = {"PirOff": 900.0, "OvrTime": 4.0, "SensDly": 5.0, "StaleT": 90.0, "FlatH": 8.0, "HvFault": 30.0, "ChwT": 15.0, "DewMar": 2.0, "DewDly": 60.0, "CO2Alm": 1200.0, "TempDev": 2.0, "VavDev": 20.0, "RogueT": 1800.0}
FLOOR = {"RunOn": 900.0, "TSet": 18.0, "PDef": 80.0, "PLo": 50.0, "PHi": 150.0, "BandHi": 90.0, "BandLo": 70.0, "StepUp": 4.0, "StepDn": 2.0, "StepT": 120.0, "FreezeT": 300.0}


def cold(p, *rigs):
    for r in rigs:
        p.c.write_by_name(r + "Cold", True); p.wait(r + "Cold", False, 10)
        p.c.write_by_name(r + "Clock.PASSES", 200 if r == R else 60); p.c.write_by_name(r + "Clock.RunTo", 1.0e10)
    time.sleep(1)


def stop(p, *rigs):
    for r in rigs:
        p.c.write_by_name(r + "Clock.RunTo", 0.0)
    time.sleep(0.5)


def test_M0_program(p):
    print("   program:", p.get("MAIN.Source"))


def test_M1_inside_the_pass(p):
    """no number, far too large numbers and wild indexes into a room and the floor while they are being worked out: many passes in a cycle"""
    cold(p, R, F)
    w = p.c.write_by_name
    n, t0, m0 = 0, time.time(), p.get(R + "Clock.MT")
    while time.time() < t0 + 45:
        for v in (NAN, INF, BIG):
            for base, names in ((R + "A.Op.", OP), (R + "A.Cfg.", CFG), (F + "F.CR105.Op.", OP), (F + "F.Sum.Op.", FLOOR)):
                for k in names:
                    w(base + k, v); n += 1
            for k in ("A.HvPid.Out", "A.CvPid.Out", "A.rHold", "A.fbTrend.aTmp[3]", "A.fbTrend.rAcc"):
                w(R + k, v); n += 1
        for v in (-32768, 32767):
            for k in ("A.Op.ModeOvr", "A.HvPid.OpMode", "A.fbTrend.n", "A.fbTrend.nPut"):
                w(R + k, v); n += 1
            w(F + "F.Sum.SchedOvr", v); n += 1
        for r in (R, F):
            w(r + "Clock.RunTo", NAN); w(r + "Clock.RunTo", 1.0e10); n += 1
        s = p.c.read_state()[0]
        assert s == 5, f"the PLC has stopped (state {s}) after {n} writes"
    m1 = p.get(R + "Clock.MT")
    for x in (R + "A.HvPid.OpMode",):
        w(x, 2)
    time.sleep(0.5)
    stop(p, R, F)
    wrong = []
    for base, names in ((R + "A.Op.", OP), (R + "A.Cfg.", CFG), (F + "F.CR105.Op.", OP), (F + "F.Sum.Op.", FLOOR)):
        wrong += [(base + k, v, p.get(base + k)) for k, v in names.items() if not p.get(base + k) == p.get(base + k) or abs(p.get(base + k)) > 1.0e5]
    hv, cv, q = p.get(R + "A.Hv"), p.get(R + "A.Cv"), p.get(R + "A.QSp")
    print(f"   {n} writes in {time.time() - t0:.0f} s, {(m1 - m0) * 2:.0f} passes of the room, the PLC runs; set values outside: {wrong}; valves {hv:.1f} and {cv:.1f} %, air {q:.1f} l/s")
    assert not wrong and m1 - m0 > 10000 and 0 <= hv <= 100 and 0 <= cv <= 100 and not (hv > 0 and cv > 0)


def test_M3_buttons(p):
    """the buttons of a room, of the floor and of the week, pressed at any moment of a pass: none is lost"""
    cold(p, R, F)
    p.c.write_by_name(R + "A.Op.ModeOvr", 1); p.c.write_by_name(R + "A.Cfg.OvrTime", 0.0)   # 0: a forced mode has no end, so its age stands
    p.c.write_by_name(F + "F.Sum.WeekGet", True); time.sleep(0.5)
    rows = [(R + "A.Op.OvrNew", R + "A.rOvrAge", 500.0, 0.0), (R + "A.Op.Ack", R + "A.H.Unack", True, False), (R + "A.LatchRst", R + "A.BothOpen", True, False),
            (F + "F.Sum.AckAll", F + "F.CR101.H.Unack", True, False), (F + "F.Sum.AckAll", F + "F.CR108.H.Unack", True, False),
            (F + "F.Sum.WeekGet", F + "F.Sum.WeekBad", True, False), (F + "F.Sum.WeekSet", F + "F.Sum.WeekBad", True, False)]
    n, lost, t0 = 0, {}, time.time()
    while time.time() < t0 + 60:
        for b, v, pre, want in rows:
            p.c.write_by_name(v, pre); time.sleep(0.004)
            if p.get(v) != pre:
                continue
            p.c.write_by_name(b, True); n += 1
            for _ in range(200):
                if not p.get(b):
                    break
                time.sleep(0.002)
            else:
                raise AssertionError(f"{b} was never taken")
            time.sleep(0.03)
            if p.get(v) != want:
                lost[b + " " + v] = lost.get(b + " " + v, 0) + 1
    stop(p, R, F)
    print(f"   {n} presses of {len(rows)} buttons, without effect: {lost}")
    assert n > 300 and not lost
