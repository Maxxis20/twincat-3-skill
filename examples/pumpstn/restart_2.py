"""after the restart: set values, modes, counters, baseline and the lockout are there; the pump in Man stands"""
import time


def test_0_program(p):
    print("   program:", p.get("MAIN.Source"))


def test_after(p):
    s = "MAIN.St1."
    n = p.get("MAIN.nCycle"); print("   cycles since the restart", n); assert n < 6000, "it did not restart"
    for k, v in (("Set_.LStart1", 1.25), ("Set_.PdHour", 4.5), ("LIC.OpSp", 0.95), ("P1.OpSpd", 90.0), ("P2.CapBase", 33.3), ("TotM3.Prev", 777.0), ("P2.M3Tot", 1234.5)):
        p.check(s + k, v, 0.6 if k == "P2.M3Tot" else 0.001)
    for k, v in (("Set_.AltMode", 1), ("P1.OpMode", 1), ("P1.MaxStarts", 8), ("P3.OpMode", 0), ("P2.CapN", 17), ("P2.ThLock", True), ("P2.FaultCode", 10), ("P1.Running", False), ("P1.Cmd.Run", False)):
        p.check(s + k, v)
    p.check(s + "FlushAcc", 3.5, 0.1)
    p.check(s + "P3.OpSpd", 100.0, 0.001); assert 0 <= p.get(s + "P3.fbCap.IBase") < 1.0e6, "the spoiled baseline of the current is still there"
    day, clk, start, vol = (p.get(n) for n in ("MAIN.Clock.Tm.Day", "MAIN.Clock.Tm.Clk", s + "Ovf.Now.Start", s + "Ovf.Now.Vol"))
    print("   after: day", day, ", clock", round(clk), ", overflow since", round(start), "s of the day,", round(vol, 1), "m3")
    assert day == 5 and 50000 < clk < 52000 and 50000 <= start < 50100 and vol > 5, "the clock or the overflow is lost"
    p.check(s + "Ovf.Act", True)
    print("   after: starts of pump 1", p.get(s + "P1.Starts"), ", hours", round(p.get(s + "P1.RunHrs"), 3))


def test_block(p):
    """a blocked pump stays blocked until its reset, the old starts still count, the motor trip with its contact still open is not counted again"""
    p.check("MAIN.St2.P1.Blocked", True); p.check("MAIN.St2.P1.FaultCode", 12); p.check("MAIN.St3.P1.StartLim", True)
    p.check("MAIN.St3.P3.FaultCode", 4); p.check("MAIN.St1.P3.SupFlt", True)      # no automatic reset by the start itself; a pump that is kept out stays out
    w = p.get("MAIN.St3.P3.ThWait"); assert 1 < w <= 900, f"automatic reset in {w} s"
    p.check("MAIN.St3.P2.F.OvlOk", False); p.check("MAIN.St3.P2.ThTrips", 1); p.check("MAIN.St3.P2.ThLock", False)
    n = p.get("MAIN.St2.P1.Starts")
    p.c.write_by_name("MAIN.Well2.InflowFix", 9.0)
    c = "MAIN.Clock."
    p.c.write_by_name(c + "STEP", 1.0); p.c.write_by_name(c + "PASSES", 200)
    to = p.get(c + "Tm.MT") + 1800
    p.c.write_by_name(c + "RunTo", to); p.wait(c + "Tm.MT", lambda t: t >= to - 0.5, 60); p.c.write_by_name(c + "STEP", 0.0)
    p.check("MAIN.St2.P1.Starts", n); p.check("MAIN.St2.P1.Blocked", True); p.check("MAIN.St3.P2.ThTrips", 1)
    p.c.write_by_name("MAIN.St2.P1.OpReset", True); time.sleep(0.5)
    p.check("MAIN.St2.P1.Blocked", False)


def test_reset(p):
    p.c.write_by_name("MAIN.St1.P2.OpReset", True); time.sleep(0.5)
    p.check("MAIN.St1.P2.ThLock", False); p.check("MAIN.St1.P2.Avail", True)
    p.c.write_by_name("MAIN.Cold", True); time.sleep(0.5)     # everything back to the first values
    p.check("MAIN.St1.Set_.LStart1", 1.2, 0.001); p.check("MAIN.St1.P1.OpMode", 2)
    p.c.write_by_name("MAIN.Clock.STEP", 0.0)
