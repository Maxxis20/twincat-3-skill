"""tc.sh test <AMS NetId> restart_1.py, then a restart of TwinCAT, then restart_2.py: what the floor must still know after it.
At the end the PLC is stopped and a NaN, an infinity and 3E38 are written into retained numbers: nothing can repair them before the restart."""
import time

F = "MAIN.Floor."
KEEP = {F + "CR102.Op.HOcc": 21.5, F + "CR102.Op.CO2Sp": 750.0, F + "CR105.Op.Offset": 1.0, F + "CR105.Cfg.PirOff": 600.0, F + "CR106.HvPid.OpMode": 1, F + "CR106.HvPid.OpOut": 35.0,
        F + "CR107.Op.ModeOvr": 2, F + "CR108.Op.ModeOvr": 1, F + "CR108.Op.HOcc": 22.0, F + "Sum.Op.TSet": 17.5, F + "Sum.Op.PHi": 140.0, F + "Sum.SchedOvr": 1, F + "Sum.Week.Mon.OnH": 6}
BAD = {F + "CR101.Op.HOcc": (float("nan"), 20.5), F + "CR103.Cfg.PirOff": (float("inf"), 840.0), F + "CR104.HvPid.Kp": (float("nan"), 14.0), F + "CR108.CvPid.Ti": (3.0e38, 1100.0),
       F + "Sum.Op.StepT": (float("nan"), 130.0), F + "Sum.PReset.PSp": (float("nan"), None)}


def test_0_program(p):
    print("   program:", p.get("MAIN.Source"))


def test_before(p):
    w = p.c.write_by_name
    w("MAIN.Clock.Warp", 60)
    for n, v in KEEP.items():
        w(n, v)
    for n, (_, good) in BAD.items():
        if good is not None:
            w(n, good)
    w("MAIN.Sim.CR102.FixT", 12.0)                             # heating, and then no demand: the restart comes inside the 120 s in which the controller still waits
    time.sleep(8)                                              # two points of the trend at least; not longer: model time runs ahead, and points more than 10 min off the clock go
    for n, v in KEEP.items():
        p.check(n, v)
    for n, (_, good) in BAD.items():
        if good is not None:
            p.check(n, good)
    print("   points of the trend", p.get(F + "CR102.H.PtsT").count(","), ", age of the forced mode of CR107", round(p.get(F + "CR107.rOvrAge")), "s")
    w("MAIN.Sim.CR101.People", 1)
    time.sleep(0.5)
    w("MAIN.Sim.CR101.People", 0)
    print("   CR102 heats:", round(p.get(F + "CR102.Hv"), 1), "%")
    w("MAIN.Clock.Warp", 1)
    w("MAIN.Sim.CR102.FixT", 22.5)
    w(F + "CR108.HvPid.OpOut", 60.0); w(F + "CR108.HvPid.OpMode", 1)   # a load to remember: the room is colder than its 22 degC, by hand to 60 %, then automatic
    time.sleep(1)
    w(F + "CR108.HvPid.OpMode", 2)
    time.sleep(3)
    print("   CR108 heats:", round(p.get(F + "CR108.Hv"), 1), "% at", round(p.get(F + "CR108.H.T"), 1), "degC")
    p.check(F + "CR108.Hv", 60.0, 3.0)
    w("MAIN.Sim.CR108.FirstT", 0.0)                            # and the first reading after the start will be 0 degC with a good status
    p.check(F + "CR102.fbHIdle.Q", False)
    p.check(F + "CR101.H.Mode", 1)
    p.c.write_control(6, 0, 0, __import__("pyads").PLCTYPE_INT)   # 6 = stop
    time.sleep(0.5)
    assert p.c.read_state()[0] == 6, "the PLC did not stop"
    for n, (bad, _) in BAD.items():
        w(n, bad)
        print("   stopped,", n, "=", p.get(n))
