"""After restart_1.py and a restart of TwinCAT"""
import time


def test_0_program(p):
    print("   program:", p.get("MAIN.Source"))


def test_after(p):
    w = p.c.write_by_name
    a, b, t = "MAIN.LoopA.", "MAIN.LoopB.", "MAIN.Dh.T1."
    time.sleep(2)
    p.check(a + "Pid.Kp", 3.011, 0.02)                        # the applied tuning
    p.check(a + "Tune.H.Ku", 6.69, 0.05)                      # the result
    p.check(a + "Tune.H.Rule", 2)
    p.check(a + "Tune.H.PKp", 3.011, 0.02)                    # and its proposal
    p.check(a + "Tune.H.OldKp", 2.0)
    p.check(a + "Tune.H.CanUndo", True)
    p.check(a + "Tune.H.Step", 0)
    if len(p.get(a + "Tune.H.TimeApp")) != 19 or not p.get("MAIN.Evt.Line1.What"):
        raise AssertionError("times or log lost")
    p.check("MAIN.Dh.DHW_PID_P", 40.0, 0.01)                  # typed tuning of the district heating loop
    p.check("MAIN.Dh.DHW_PID_I", 22.0)
    p.check("MAIN.Dh.HEAT_PID_P", 40.0, 0.01)                 # NaN in the retained tuning: the start values
    p.check("MAIN.Dh.HEAT_PID_I", 60.0, 0.01)
    assert abs(p.get("MAIN.LoopC.Pid.OpSp")) <= 100.0, "NaN in the retained set value stayed"
    p.check("MAIN.LoopC.Pid.OpMode", 1)
    p.check("MAIN.LoopC.Pid.Out", 40.0, 0.01)
    p.check(b + "Tune.H.Step", 0)                             # the test that was cut off: ended, nothing driven, lock free, tuning as before
    p.check(b + "Tune.Core.Drv", False)
    p.check("MAIN.aGrp", [0, 0, 0, 0])
    p.check(b + "Pid.Kp", 2.0)
    print("   B: output after the restart", p.get(b + "Pid.Out"), "PV", p.get(b + "Pid.Pv"))
    p.check(b + "Pid.Out", 25.0, 0.5)                         # that from before the test, not the level of the relay
    p.check(b + "Pid.Pv", 50.0, 0.5)
    w(a + "Tune.H.OpApply", True)                             # an old result cannot be applied
    time.sleep(0.2)
    p.check(a + "Tune.H.OldKp", 2.0)
    w(a + "Tune.H.OpUndo", True)
    time.sleep(0.2)
    p.check(a + "Pid.Kp", 2.0)
    p.check(a + "Pid.Ti", 120.0)
    w(a + "Tune.H.Rule", 1)
    w("MAIN.Dh.T1.H.Kp", 100.0 / 60.0)
    w("MAIN.Dh.DHW_PID_I", 15.0)
    w("MAIN.LoopC.Pid.OpMode", 2)
