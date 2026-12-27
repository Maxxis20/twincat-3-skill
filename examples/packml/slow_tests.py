"""tc.sh test <AMS NetId> slow_tests.py : not at the same time as line_tests.py, it fills the cycles"""
import time

NAN, INF, BIG = float("nan"), float("inf"), 3.0e38
R = "RIGS.R1."
M = ["FILLER", "CAPPER", "LABELLER", "PACKER"]


def cold(p):
    p.c.write_by_name(R + "Cold", True); p.wait(R + "Cold", False, 10)
    p.c.write_by_name(R + "Clock.PASSES", 200); p.c.write_by_name(R + "Clock.RunTo", 1000000000)
    time.sleep(0.5)


def stop(p):
    p.c.write_by_name(R + "Clock.RunTo", 0)
    time.sleep(0.3)


def test_M0_program(p):
    print("   program:", p.get("MAIN.Source"))


def test_M1_inside_the_pass(p):
    """no number, far too large numbers and wild indexes into the running line while it is being worked out: 200 passes in a cycle"""
    cold(p)
    w = p.c.write_by_name
    w(R + "Lin.OpCmd", 1); p.wait(R + "Lin.nStep", 3, 20)
    n, t0, m0 = 0, time.time(), p.get(R + "Clock.MT")
    while time.time() < t0 + 45:
        for v in (NAN, INF, BIG):
            for m in M:
                for k in ("PT.Command.MachSpeed", "Pg.MaxSpeed", "rCur", "rSet", "rPct", "Drv.Spd", "Oee.Sh.rIdeal", "Oee.Hr.rIdeal"):
                    w(f"{R}Lin.{m}.{k}", v); n += 1
            for k in ("Pl.aSpd[2]", "Pl.aCarry[3]", "Pl.rSrc"):
                w(R + k, v); n += 1
        for v in (-32768, 0, 99, 32767):
            for k in ("Lin.CAPPER.iImb", "Lin.CAPPER.No", "Lin.CAPPER.nState", "Lin.CAPPER.Prod", "Lin.nWait", "Lin.Prod", "Pl.aFmt[2]", "Lin.CAPPER.PT.Command.Product[0].ProductID", "Lin.PACKER.Pck.CaseSize",
                      "Lin.CAPPER.Oee.nHour", "Lin.CAPPER.Oee.Reason", "Lin.CAPPER.Oee.PD", "Lin.CAPPER.nAge", "Lin.Sh.Sod", "Clock.Warp", "Clock.nPass"):
                w(R + k, v); n += 1
        for v in (-1, -2147483648, 2147483647):
            w(R + "Lin.Evt.N", v); n += 1
        w("MAIN.View.Unit", 32767); w("MAIN.View.Unit", -5); n += 2
        s = p.c.read_state()[0]
        assert s == 5, f"the PLC has stopped (state {s}) after {n} writes"
    m1 = p.get(R + "Clock.MT")
    stop(p)
    u = p.get("MAIN.View.Unit"); w("MAIN.View.Unit", 0)
    cold(p); w(R + "Lin.OpCmd", 1); p.wait(R + "Lin.nStep", 3, 20)
    b = p.get(R + "Pl.Balance"), p.get(R + "Pl.BalBad"); stop(p)
    print(f"   {n} writes in {time.time() - t0:.0f} s, {m1 - m0} passes, the PLC runs; after a cold start the line comes up, balance {b}; unit of the page {u}")
    assert m1 - m0 > 100000 and b == (0, 0) and 0 <= u <= 4


def test_M4_jog(p):
    """Jog written TRUE at any moment of a pass into a machine that may not jog (Stopped, in Production): its motor never gets a run command"""
    cold(p)
    L = R + "Lin.CAPPER."
    s0, n, t0, m0 = p.get(L + "Drv.M.Starts"), 0, time.time(), p.get(R + "Clock.MT")
    while time.time() < t0 + 45:
        for _ in range(50):
            p.c.write_by_name(L + "Pg.Jog", True); n += 1
    s, m1 = p.get(L + "Drv.M.Starts") - s0, p.get(R + "Clock.MT")
    stop(p)
    print(f"   {n} writes in {m1 - m0} passes, starts of the motor: {s}")
    assert n > 3000 and s == 0


def test_M3_buttons(p):
    """a command of the page, one over the PackTags, a new reel, a command to the line, pressed at any moment of a pass: none is lost"""
    cold(p)
    L = R + "Lin."
    rows = [("Pg.OpCmd", lambda: p.c.write_by_name(L + "CAPPER.Pg.OpCmd", 9), "CAPPER.Pg.OpCmd", 0, "CAPPER.nRejCmd", 0, 9),
            ("PackTags", lambda: p.c.write_by_name(L + "CAPPER.PT.Command.CmdChangeRequest", True), "CAPPER.PT.Command.CmdChangeRequest", False, "CAPPER.nRejCmd", 0, 5),
            ("ReelNew", lambda: p.c.write_by_name(L + "LABELLER.Pg.ReelNew", True), "LABELLER.Pg.ReelNew", False, "LABELLER.Lab.nLeft", 50, 3000),
            ("OpMode", lambda: p.c.write_by_name(L + "FILLER.Pg.OpMode", 2), "FILLER.Pg.OpMode", 0, "FILLER.Mode", 1, 2),
            ("Lin.OpCmd", lambda: p.c.write_by_name(L + "OpCmd", 5), "OpCmd", 0, "nWhy", 0, 7)]
    n, lost, t0 = 0, {}, time.time()
    while time.time() < t0 + 45:
        for name, press, box, empty, var, pre, want in rows:
            if name == "PackTags":
                p.c.write_by_name(L + "CAPPER.PT.Command.CntrlCmd", 5)
            p.c.write_by_name(L + var, pre); time.sleep(0.004)
            if p.get(L + var) != pre:
                continue
            press(); n += 1
            for _ in range(200):
                if p.get(L + box) == empty:
                    break
                time.sleep(0.002)
            else:
                raise AssertionError(f"{name} was never taken")
            time.sleep(0.03)
            if p.get(L + var) != want:
                lost[name] = lost.get(name, 0) + 1
    stop(p)
    print(f"   {n} presses of {len(rows)} buttons, without effect: {lost}")
    assert n > 300 and not lost
