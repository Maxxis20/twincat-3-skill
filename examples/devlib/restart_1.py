"""tc.sh test <AMS NetId> restart_1.py, then a restart of TwinCAT, then restart_2.py: what must survive it"""
import time

KEEP = {"TM1.OpMode": 1, "TM1.FbTime": 7.0, "TM1.Starts": 503, "TM1.rSec": 43200.0, "TM2.OpMode": 1, "TM2.MaxStarts": 1, "TV1.OpMode": 1, "TV1.TravTime": 9.0,
        "TA1.LimH": 77.0, "TA1.DlyHL": 3.0, "TP1.OpSp": 61.0, "TP1.Kp": 1.5, "TP1.Ti": 0.0, "TP1.SpRate": 0.0, "TP1.DevLim": 22.0, "TP1.OpMode": 2}


def test_before(p):
    for d in "TM1", "TM2":
        for n, v in (("OpMode", 1), ("RunFb", False), ("OvlOk", True), ("MaxStarts", 0), ("SafIlk1", True), ("Sim", False)):
            p.set(f"MAIN.{d}.{n}", v)
        time.sleep(0.3); p.set(f"MAIN.{d}.OpReset", True); time.sleep(0.3); p.set(f"MAIN.{d}.OpStart", True)
    time.sleep(0.3); p.set("MAIN.TM2.RunFb", True); time.sleep(0.3)   # the start is taken before MaxStarts goes to 1
    # the controller at 37 % in Manual, 11 % beside its set value and without I part: in Auto the output then stands still
    for n, v in (("OpMode", 1), ("Pv", 50.0), ("OpOut", 37.0), ("Dir", True), ("OutLo", 0.0), ("OutHi", 100.0), ("Sim", False), ("TrkOn", False), ("PvBad", False)):
        p.set("MAIN.TP1." + n, v)
    for n, v in KEEP.items():
        if n != "TP1.OpMode":
            p.set("MAIN." + n, v)
    time.sleep(0.5); p.set("MAIN.TP1.OpMode", KEEP["TP1.OpMode"]); time.sleep(0.5); p.check("MAIN.TP1.Out", 37.0, 0.001)
    p.set("MAIN.TV1.ZSC", False); time.sleep(2.6)            # an end position lost: fault 4
    p.set("MAIN.TM1.SafIlk1", False); time.sleep(0.3)
    for n, v in (("TM1.Tripped", True), ("TM1.FirstOut", 1), ("TM2.StartInh", True), ("TM2.RunCmd", True), ("TV1.FaultCode", 4)):
        p.check("MAIN." + n, v)
    print("   the start of TM2 is", round(p.get("MAIN.TM2.aAge[1]"), 1), "s old, TP1 output", round(p.get("MAIN.TP1.Out"), 3), ", cycles", p.get("MAIN.nCycle"))
    p.c.write_by_name("MAIN.nCycle", 1000000000)             # a restart starts it again: restart_2.py looks
    p.changed = {}                                           # keep it for the restart
