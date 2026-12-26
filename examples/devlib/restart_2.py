"""after the restart: the latches, counters, start history, operator values are there, nothing runs, the rest is fresh"""
import time

KEEP = {"TM1.OpMode": 1, "TM1.FbTime": 7.0, "TM1.Starts": 503, "TM1.rSec": 43200.0, "TM2.OpMode": 1, "TM2.MaxStarts": 1, "TV1.OpMode": 1, "TV1.TravTime": 9.0,
        "TA1.LimH": 77.0, "TA1.DlyHL": 3.0, "TP1.OpSp": 61.0, "TP1.Kp": 1.5, "TP1.Ti": 0.0, "TP1.SpRate": 0.0, "TP1.DevLim": 22.0, "TP1.OpMode": 2}
DEFAULT = {"TM1.OpMode": 0, "TM1.FbTime": 5.0, "TM1.MaxStarts": 6, "TM2.OpMode": 0, "TM2.MaxStarts": 6, "TV1.OpMode": 2, "TV1.TravTime": 15.0,
           "TA1.LimH": 80.0, "TA1.DlyHL": 5.0, "TP1.OpSp": 50.0, "TP1.Kp": 2.0, "TP1.Ti": 120.0, "TP1.SpRate": 10.0, "TP1.OpOut": 0.0, "TP1.DevLim": 10.0, "TP1.OpMode": 1}


def test_after(p):
    n = p.get("MAIN.nCycle"); print("   cycles since the restart", n); assert n < 3000, "it did not restart"
    for k, v in KEEP.items():
        p.check("MAIN." + k, v)
    for k, v in (("TM1.Tripped", True), ("TM1.FirstOut", 1), ("TM1.SafIlk1", True), ("TM1.RunCmd", False), ("TM2.StartInh", True), ("TM2.RunCmd", False),
                 ("TV1.Fault", True), ("TV1.FaultCode", 4), ("TV1.Out", False), ("TM1.Unack", True)):
        p.check("MAIN." + k, v)
    age = p.get("MAIN.TM2.aAge[1]"); print("   the start of TM2 is", round(age, 1), "s old"); assert 2 < age < 300
    out = p.get("MAIN.TP1.Out"); print("   TP1 in Auto, output", round(out, 3)); assert abs(out - 37.0) < 0.01, "not the output from before the restart"


def test_reset(p):
    for d, pin in ("TM1", "Tripped"), ("TV1", "Fault"):
        p.set(f"MAIN.{d}.OpReset", True); time.sleep(0.3); p.check(f"MAIN.{d}.{pin}", False)
    p.check("MAIN.TM1.RunCmd", False)
    for k, v in DEFAULT.items():
        p.set("MAIN." + k, v)
    p.changed = {}
