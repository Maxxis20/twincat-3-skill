"""tc.sh test <AMS NetId> long_tests.py : the four blocks in a cycle that LONG_TEST fills with 10 000 calls of each. Not beside devlib_tests.py."""
import time

BAD = float("nan")
PINS = {"M": {"FbTime": 5.0, "FbLoss": 1.0, "StartWin": 3600.0, "MaintHrs": 4000.0}, "V": {"TravTime": 15.0},
        "A": {"RawLo": 4.0, "RawHi": 20.0, "EuLo": 0.0, "EuHi": 100.0, "BadLo": 3.6, "BadHi": 21.0, "BadDly": 0.5, "FiltT": 2.0, "LimHH": 90.0, "LimH": 80.0, "LimL": 20.0,
              "LimLL": 10.0, "Hyst": 1.0, "DlyHL": 5.0, "DlyHHLL": 2.0, "SubstVal": 33.0},
        "P": {"Kp": 2.0, "Ti": 120.0, "Td": 3.0, "PvLo": 0.0, "PvHi": 100.0, "SpLo": 10.0, "SpHi": 90.0, "SpRate": 10.0, "OutLo": 0.0, "OutHi": 100.0, "SafeOut": 7.0,
              "DevLim": 10.0, "DevDly": 60.0}}
SIGNALS = {"A.Raw": 12.0, "A.SimVal": 44.0, "P.Pv": 50.0, "P.SpExt": 52.0, "P.TrkVal": 25.0, "P.OpOut": 60.0, "P.OpSp": 50.0}
OUTS = ("M.RunHrs", "M.RunHrsSvc", "M.StartWait", "A.Pv", "A.PvMeas", "P.Out", "P.Sp", "P.Err", "P.PvUsed")  # a client can write these too


def run(p, on):
    p.set("LONG_TEST.xRun", on)
    time.sleep(0.5)


def test_N21_inside_the_block(p):
    """NaN into every REAL pin, inputs and outputs, while the blocks are being called: most writes land between two lines of a block"""
    run(p, False); run(p, True)
    pins = {f"LONG_TEST.{b}.{k}": v for b, ps in PINS.items() for k, v in ps.items()}
    sig = {f"LONG_TEST.{k}": v for k, v in SIGNALS.items()}
    for k, v in {**pins, **sig}.items():
        p.set(k, v)
    time.sleep(0.5)
    n, r, t0 = 0, 0, time.time()
    while time.time() < t0 + 45:
        p.set("LONG_TEST.P.OpMode", r % 3 + 1); p.set("LONG_TEST.P.TrkOn", r % 4 == 3); p.set("LONG_TEST.P.PvBad", r % 5 == 4)
        p.set("LONG_TEST.A.Sim", r % 3 == 2); p.set("LONG_TEST.A.SubstMode", r % 2)
        for k in pins:
            p.c.write_by_name(k, BAD); n += 1
        for k, v in sig.items():
            p.c.write_by_name(k, BAD); p.c.write_by_name(k, v); n += 1
        for k in OUTS:
            for _ in range(3):
                p.c.write_by_name("LONG_TEST." + k, BAD); n += 1
        r += 1
        s = p.c.read_state()[0]
        assert s == 5, f"the PLC has stopped (state {s}) after {n} writes"
    for k, v in {"P.OpMode": 2, "P.TrkOn": False, "P.PvBad": False, "A.Sim": False}.items():
        p.set("LONG_TEST." + k, v)
    time.sleep(0.5)
    seen = {k: p.get(k) for k in pins}
    wrong = [(k, v, seen[k]) for k, v in pins.items() if not abs(seen[k] - v) < 1e-5]
    print(f"   {n} times NaN written in {time.time() - t0:.0f} s, {r} rounds, the PLC runs, parameters not back: {wrong}")
    left = [k for k in OUTS if not abs(p.get("LONG_TEST." + k)) < 1e12]
    assert not wrong and not left, left
    run(p, False)


def test_N23_no_jump(p):
    """the same in a settled loop: no NaN may move the output or the measurement by 0.01, also not as a valid number that LIMIT or MIN made of it"""
    run(p, False); run(p, True)
    good = {f"LONG_TEST.{b}.{k}": v for b, ps in PINS.items() for k, v in ps.items()} | {f"LONG_TEST.{k}": v for k, v in SIGNALS.items()}
    for k, v in {**good, "LONG_TEST.P.BadAct": 0, "LONG_TEST.P.OpMode": 1}.items():
        p.set(k, v)
    time.sleep(0.5); p.set("LONG_TEST.P.OpOut", 40.0); time.sleep(0.5); p.set("LONG_TEST.P.OpMode", 2); time.sleep(1.0)
    assert abs(p.get("LONG_TEST.P.Out") - 40.0) < 1e-3 and abs(p.get("LONG_TEST.A.Pv") - 50.0) < 1e-3, "not settled at the start"
    p.set("LONG_TEST.nJump", 0); p.set("LONG_TEST.xWatch", True); c0 = p.get("LONG_TEST.nCalls")
    n, t0 = 0, time.time()
    while time.time() < t0 + 40:
        for k, v in good.items():
            p.c.write_by_name(k, BAD); n += 1
            if k[10:] in SIGNALS and k != "LONG_TEST.P.OpOut":  # in Auto the block writes OpOut itself
                p.c.write_by_name(k, v)
        for k in OUTS:
            p.c.write_by_name("LONG_TEST." + k, BAD); n += 1
        s = p.c.read_state()[0]
        assert s == 5, f"the PLC has stopped (state {s}) after {n} writes"
    p.set("LONG_TEST.xWatch", False); j, o, m, c = (p.get("LONG_TEST." + x) for x in ("nJump", "rOut", "rPv", "nCalls"))
    print(f"   {n} times NaN written, {c - c0} calls of each block, calls with a jump: {j}" + (f", the last with output {o:.3f}, measurement {m:.3f}" if j else ""))
    run(p, False)
    assert c > c0 and j == 0


def test_N24_alarm_list(p):
    """every whole number of the alarm list, written while the list is being worked out in every pass: none is an index"""
    run(p, False); p.set("MAIN.SPEED", 50)
    n, t0 = 0, time.time()
    while time.time() < t0 + 15:
        for bad in (-2, 32000, -32000, 65):
            for x in ("nCount", "nAct", "nUnack", "nPrio", "aAll[3].Prio", "aAll[64].Prio", "aLine[1].Prio", "Line1.Prio"):
                p.c.write_by_name("MAIN.fbAlarms." + x, bad); n += 1
        s = p.c.read_state()[0]
        assert s == 5, f"the PLC has stopped (state {s}) after {n} writes"
    for i in 3, 64:
        p.c.write_by_name(f"MAIN.fbAlarms.aAll[{i}].Prio", 0)
    p.set("MAIN.SPEED", 1); time.sleep(0.5); c = p.get("MAIN.fbAlarms.nCount")
    print(f"   {n} writes, the PLC runs, alarms in the list afterwards {c}")
    assert 0 <= c <= 13


def test_N25_operator_wins(p):
    """to Manual and the output by hand in one request, while Auto writes its output into the same pin: the operator's value stays, but for a write between two instructions of the block (README)"""
    run(p, False); run(p, True)
    for k, v in {"P.Kp": 1.0, "P.Ti": 60.0, "P.Pv": 50.5, "P.OpSp": 50.0, "P.OutLo": 0.0, "P.OutHi": 100.0, "P.TrkOn": False, "P.PvBad": False}.items():
        p.set("LONG_TEST." + k, v)
    p.set("LONG_TEST.P.OpMode", 2); time.sleep(0.3); p.set("LONG_TEST.nMan", 0); p.set("LONG_TEST.nLost", 0); p.set("LONG_TEST.xMan", True)
    n, t0 = 0, time.time()
    while time.time() < t0 + 40:
        want = 20.0 + n % 50; n += 1
        p.c.write_list_by_name({"LONG_TEST.P.OpMode": 1, "LONG_TEST.P.OpOut": want, "LONG_TEST.rWant": want}); time.sleep(0.004)
    time.sleep(0.5); p.set("LONG_TEST.xMan", False); m, lost = p.get("LONG_TEST.nMan"), p.get("LONG_TEST.nLost")
    print(f"   {n} requests, {m} times to Manual and judged, the operator's value lost: {lost}; last one", p.get("LONG_TEST.rLost"), "for", p.get("LONG_TEST.rLostWant"))
    run(p, False)
    assert m > 300 and lost <= 5


def test_N26_sim_inside_the_block(p):
    """Sim switched off in the middle of the block with the command on: the contactor closes, and that start is always in the history"""
    run(p, False); run(p, True)
    M = "LONG_TEST.M."
    for k, v in {"OpMode": 2, "AutoCmd": True, "OvlOk": True, "FbTime": 1.0e9, "FbLoss": 1.0e9, "StartWin": 0.0035, "MaxStarts": 1, "Sim": True}.items():
        p.set(M + k, v)
    p.set(M + "OpReset", True); time.sleep(0.5)
    p.set("LONG_TEST.nClose", 0); p.set("LONG_TEST.nMiss", 0); p.set("LONG_TEST.xClose", True)
    n, t0 = 0, time.time()
    while time.time() < t0 + 40:
        p.c.write_by_name(M + "Sim", n % 2 == 0); n += 1
    p.set(M + "Sim", False); time.sleep(0.5); p.set("LONG_TEST.xClose", False); c, miss, bad = p.get("LONG_TEST.nClose"), p.get("LONG_TEST.nMiss"), p.get(M + "Fault")
    print(f"   Sim switched {n} times, the contactor closed {c} times, closings that are not in the start history: {miss}")
    run(p, False)
    assert c > 300 and miss == 0 and not bad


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


def test_N27_buttons(p):
    """every button of the four blocks pressed at any moment of a call: it is cleared only when the block saw it, so none is lost"""
    run(p, False); run(p, True); yes, no = (lambda x: x), (lambda x: not x)
    for k, v in {"M.OpMode": 1, "M.Sim": True, "M.OvlOk": True, "M.MaxStarts": 0, "V.OpMode": 1, "V.Sim": True}.items():
        p.set("LONG_TEST." + k, v)
    p.c.write_by_name("LONG_TEST.M.OpReset", True); p.c.write_by_name("LONG_TEST.V.OpReset", True); time.sleep(0.3)
    ack = lambda b: {f"{x}.{b}": (f"{x}.Unack", True, no) for x in "MVAP"}
    a = {"M.OpStart": ("M.RunCmd", None, yes), "V.OpOpen": ("V.OpenCmd", None, yes), "M.OpSvcDone": ("M.StartsSvc", 5, lambda x: x < 5), **ack("OpAck")}
    b = {"M.OpStop": ("M.RunCmd", None, no), "V.OpClose": ("V.OpenCmd", None, no), **ack("OpReset")}
    n, lost = presses(p, "LONG_TEST.", [a, b], 60)
    print(f"   {n} presses of {len(a) + len(b)} buttons, without effect: {lost}")
    run(p, False)
    assert n > 400 and not lost, (n, lost)


def test_N22_slow_memories(p):
    """a filter of 300 s, an integral with Ti 3600 s and a delay of 2400 s, called every 1 ms: a memory in REAL would stand still or drift"""
    run(p, False); run(p, True)
    c0, t0 = p.get("LONG_TEST.nCalls"), time.time()
    p.wait("LONG_TEST.nCalls", lambda n: n >= 3600000, 110)
    print(f"   {(p.get('LONG_TEST.nCalls') - c0) / (time.time() - t0):.0f} calls of each block in a second")
    run(p, False)
    n, pv, out, hh = (p.get("LONG_TEST." + x) for x in ("nCalls", "A.Pv", "P.Out", "nHH"))
    want = 40.0 + 0.5 * n * 0.001 / 3600.0  # direct: a PV above the set value opens
    print(f"   after {n} calls: filter 100 to 50: {pv:.4f}; integral from 40 %, right {want:.4f}: {out:.4f} %; delay of 2400 s: came after {hh * 0.001:.3f} s")
    assert abs(pv - 50.0) < 0.002 and abs(out - want) < 0.002 and abs(hh * 0.001 - 2400) < 0.1
