"""tc.sh test <AMS NetId> slow_tests.py : not at the same time as station_tests.py, it fills the cycles"""
import json
import time

BAD = float("nan")
S = "RIGS.R1.Sta."
REALS = {"Set_.LStop": 0.6, "Set_.LStart1": 1.2, "Set_.LStart2": 1.5, "Set_.LStart3": 1.8, "Set_.LHigh": 2.1, "Set_.PdHour": 3.0, "P1.OpSpd": 100.0, "P2.OpSpd": 100.0, "P3.OpSpd": 100.0,
         "LIC.OpSp": 0.9}


def test_M0_program(p):
    print("   program:", p.get("MAIN.Source"))


def test_M1_inside_the_pass(p):
    """no number, huge, negative and too large numbers into the operator's values, and modes that do not exist, while the station is being worked out, 200 passes in a cycle"""
    p.set("RIGS.R1.Cold", True); p.wait("RIGS.R1.Cold", False, 5); p.changed.clear()
    w = p.c.write_by_name
    w("RIGS.R1.W.InflowFix", 27.0); w("RIGS.R1.Clock.PASSES", 200); w("RIGS.R1.Clock.STEP", 1.0); w("RIGS.R1.Clock.RunTo", 1.0e9)
    time.sleep(3)
    for k, v in REALS.items():
        assert abs(p.get(S + k) - v) < 1e-4, (k, p.get(S + k))
    kinds = BAD, 1.0e30, -5.0, 99.0
    n, t0, m0, c0 = 0, time.time(), p.get("RIGS.R1.Clock.Tm.MT"), p.get("MAIN.nCycle")
    while time.time() < t0 + 45:
        for k in REALS:
            for v in kinds:
                w(S + k, v); n += 1
        for i in 1, 2, 3:
            for v in -32768, 32767:
                w(S + f"P{i}.MaxStarts", v); w(S + f"P{i}.OpMode", v); n += 2
        w(S + "Set_.AltMode", 32767); w(S + "LIC.OpMode", -5); w(S + "LIC.OpMode", 2); w(S + "LIT.FiltT", BAD); w(S + "LIC.OpOut", BAD); n += 4
        for k, good in (("Clock.RunTo", 1.0e9), ("Clock.STEP", 1.0), ("W.InflowFix", 27.0), ("W.LvlForce", -1.0), ("W.Rag2", 0.0)):
            w("RIGS.R1." + k, BAD); w("RIGS.R1." + k, good); n += 1
        s = p.c.read_state()[0]
        assert s == 5, f"the PLC has stopped (state {s}) after {n} writes"
    m1, c1 = p.get("RIGS.R1.Clock.Tm.MT"), p.get("MAIN.nCycle")
    for i in 1, 2, 3:
        w(S + f"P{i}.MaxStarts", 10); w(S + f"P{i}.OpMode", 2)
    w(S + "Set_.AltMode", 0)
    for k, v in REALS.items():               # the right values, and once more no number: they stay
        w(S + k, v)
    time.sleep(1)
    for k in REALS:
        w(S + k, BAD)
    time.sleep(1); w("RIGS.R1.Clock.RunTo", 0.0); time.sleep(0.5)
    wrong = [(k, v, p.get(S + k)) for k, v in REALS.items() if not abs(p.get(S + k) - v) < 1e-4]
    print(f"   {n} writes in {time.time() - t0:.0f} s, {m1 - m0:.0f} passes in {c1 - c0} cycles, the PLC runs, set values not back: {wrong}; pumps available {p.get(S + 'NAvail')}")
    assert not wrong and m1 - m0 > 1000 and [p.get(S + f"P{i}.OpMode") for i in (1, 2, 3)] == [2, 2, 2] and p.get(S + "NAvail") == 3


def test_M2_long_overflow(p):
    """an overflow of 3.5 days in passes of 0.1 s: duration and volume of the report. A sum in REAL drifts"""
    p.c.write_by_name("SLOW.n", 0); p.c.write_by_name("SLOW.xRun", True)
    p.wait("SLOW.xRun", False, 110)
    dur, vol, n = p.get("SLOW.O.aLog[1].Dur"), p.get("SLOW.O.aLog[1].Vol"), p.get("SLOW.O.N")
    want = 1.84 * 1.0 * 0.05 ** 1.5 * 300060  # the level still counts in the 60 s after which the event is over
    print(f"   {n} event; duration {dur:.1f} s, right 299999.9; volume {vol:.2f} m3, right {want:.2f}")
    assert abs(dur - 299999.9) < 1 and abs(vol / want - 1) < 1e-4


def presses(p, root, rounds, secs):
    """rounds: [{button: (variable, value before, test of the value after)}]. Before a press the variable gets a value that only that button changes;
    the button must be taken, and must have acted. -> (presses, [lost ones])"""
    n, lost, t0, k = 0, {}, time.time(), 0
    while time.time() < t0 + secs:
        now = rounds[k % len(rounds)]; k += 1
        pre = {root + v: x for v, x, _ in now.values() if x is not None}
        if pre:
            p.c.write_list_by_name(pre)
        time.sleep(0.004)
        see = p.c.read_list_by_name([root + v for v, _, _ in now.values()])
        for b, (v, _, ok) in now.items():
            if ok(see[root + v]):            # the block has written it at the same moment: this one proves nothing
                continue
            p.c.write_by_name(root + b, True); n += 1
            for _ in range(200):
                if not p.get(root + b):
                    break
                time.sleep(0.002)
            else:
                raise AssertionError(f"{b} was never taken")
            time.sleep(0.004)
            if not ok(p.get(root + v)):
                lost[b] = lost.get(b, 0) + 1
    return n, lost


def test_M3_buttons(p):
    """the buttons of a station and of its pumps, pressed at any moment of a pass: none is lost"""
    p.set("RIGS.R1.Cold", True); p.wait("RIGS.R1.Cold", False, 5); p.changed.clear(); yes, no = (lambda x: x), (lambda x: not x)
    for k, v in (("W.LvlForce", 1.0), ("W.MainsFail", True), ("Sta.P1.OpMode", 1), ("Sta.P2.OpMode", 0), ("Sta.P3.OpMode", 0), ("Sta.P1.MaxStarts", 32), ("Clock.PASSES", 200), ("Clock.STEP", 1.0), ("Clock.RunTo", 1.0e9)):
        p.c.write_by_name("RIGS.R1." + k, v)
    p.wait(S + "Pwr.nStep", 4, 10)           # on the generator: a pump-down that is asked for stays due for an hour, 0.4 s here
    rows = {"P2.OpReset": ("P2.DryFlt", True, no), "P2.OpAck": ("P2.Drv.Unack", True, no), "P3.OpCapRst": ("P3.fbCap.N", 5, lambda x: x < 5),
            "OpReset": ("Chk.xL3", True, no), "OpAck": ("LIT.Unack", True, no), "OpPdNow": ("xPdDue", False, yes)}
    n, lost = presses(p, S, [rows], 45)
    m, gone = 0, 0
    t0 = time.time()
    while time.time() < t0 + 25:             # Start again and again until it runs (rest time, start limit), then one Stop
        p.c.write_by_name(S + "P1.OpStart", True); time.sleep(0.03)
        if p.get(S + "P1.Drv.RunCmd"):
            p.c.write_by_name(S + "P1.OpStop", True); m += 1
            p.wait(S + "P1.OpStop", False, 2); time.sleep(0.005); gone += bool(p.get(S + "P1.Drv.RunCmd"))
    p.c.write_by_name("RIGS.R1.Clock.RunTo", 0.0); time.sleep(0.3)
    print(f"   {n} presses of {len(rows)} buttons, without effect: {lost}; {m} times Stop in Man, the pump ran on: {gone}")
    assert n > 300 and m > 30 and not lost and not gone
