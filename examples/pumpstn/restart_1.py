"""tc.sh test <AMS NetId> restart_1.py, then a restart of TwinCAT, then restart_2.py: what a station must still know after it"""
import time


def model(p, secs):
    """secs of model time as fast as they go, then the clock runs as before"""
    c = "MAIN.Clock."
    p.c.write_by_name(c + "STEP", 1.0); p.c.write_by_name(c + "PASSES", 200)
    to = p.get(c + "Tm.MT") + secs
    p.c.write_by_name(c + "RunTo", to)
    p.wait(c + "Tm.MT", lambda t: t >= to - 0.5, 60)
    p.c.write_by_name(c + "STEP", 0.0)


def test_0_program(p):
    print("   program:", p.get("MAIN.Source"))


def test_a_block(p):
    """station 2: a pump blocked by rags; station 3: a pump at its start limit, another with an open thermal contact, tripped once"""
    p.c.write_by_name("MAIN.Cold", True); p.wait("MAIN.Cold", False, 5)       # not from what other tests have left: with 8 starts in the last hour pump 1 stands at its limit
    model(p, 5)                                              # passes with closed contacts: one that is open in the very first pass is no new trip
    for n, v in (("Well2.Sticky", True), ("Well2.Rag1", 1.0), ("Well2.InflowFix", 9.0), ("Well2.Lvl", 1.19), ("St2.P2.OpMode", 0), ("St2.P3.OpMode", 0),
                 ("St3.P1.MaxStarts", 1), ("St3.P3.OpMode", 0), ("Well3.Trip2", True), ("Well3.Trip3", True), ("St1.P3.SupFlt", True), ("Well3.InflowFix", 9.0), ("Well3.Lvl", 1.19)):
        p.c.write_by_name("MAIN." + n, v)
    model(p, 2400)
    p.c.write_by_name("MAIN.Well3.Trip3", False); time.sleep(0.5)      # the motor has cooled down, its automatic reset is 15 min away
    p.check("MAIN.St2.P1.Blocked", True); p.check("MAIN.St3.P1.StartLim", True); p.check("MAIN.St3.P3.FaultCode", 4); p.check("MAIN.St3.P2.ThTrips", 1); p.check("MAIN.St3.P2.FaultCode", 4)


def test_before(p):
    s = "MAIN.St1."
    for n, v in (("Set_.LStart1", 1.25), ("Set_.PdHour", 4.5), ("Set_.AltMode", 1), ("LIC.OpSp", 0.95), ("P1.OpMode", 1), ("P1.OpSpd", 90.0), ("P1.MaxStarts", 8), ("P3.OpMode", 0),
                 ("P2.fbCap.Base", 33.3), ("P2.fbCap.N", 17), ("P2.fbM3.Total", 1234.5), ("TotM3.Prev", 777.0), ("FlushAcc", 3.5)):
        p.c.write_by_name(s + n, v)
    p.c.write_by_name("MAIN.Well1.Trip2", True)              # three thermal trips lock pump 2 out: one now, two more
    for k in range(3):
        p.c.write_by_name("MAIN.Well1.Trip2", True); time.sleep(0.5)
        p.c.write_by_name("MAIN.Well1.Trip2", False); time.sleep(0.5)
    model(p, 200)                                            # the motor has rested
    p.c.write_by_name(s + "P1.OpStart", True)
    p.wait(s + "P1.Running", True, 5)
    p.check(s + "P2.ThLock", True)
    p.c.write_by_name("MAIN.Clock.Tm.Clk", 50000.0); p.c.write_by_name("MAIN.Clock.Tm.Day", 5); p.c.write_by_name("MAIN.Clock.Warp", 60)
    p.c.write_by_name("MAIN.Well1.LvlForce", 2.8)            # an overflow that is still running at the restart
    p.wait(s + "Ovf.Act", True, 5)
    p.wait(s + "Ovf.Now.Vol", lambda v: v > 5, 20)           # enough that a lost volume shows
    print("   before: overflow since", round(p.get(s + "Ovf.Now.Start")), "s of the day,", round(p.get(s + "Ovf.Now.Vol"), 1), "m3")
    print("   before: starts of pump 1", p.get(s + "P1.Starts"), ", hours", round(p.get(s + "P1.RunHrs"), 3))
    p.c.write_by_name("MAIN.nCycle", 1000000000)             # a restart starts it again: restart_2.py looks
    # the PLC stands still: nothing can repair these retained numbers before the restart
    p.c.write_control(6, 0, 0, __import__("pyads").PLCTYPE_INT)   # 6 = stop
    time.sleep(0.5)
    assert p.c.read_state()[0] == 6, "the PLC did not stop"
    for n, bad in (("P2.fbCap.Base", float("nan")), ("TotM3.Prev", float("nan")), ("Ovf.Now.Start", float("inf")), ("P2.fbM3.Total", float("nan")), ("P3.fbCap.IBase", 3.0e38), ("P3.OpSpd", float("nan"))):
        p.c.write_by_name(s + n, bad)
