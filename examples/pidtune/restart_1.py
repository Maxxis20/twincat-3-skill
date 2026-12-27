"""tc.sh test <AMS NetId> restart_1.py, then a restart of TwinCAT, then restart_2.py: what the tuners must still know after it.
Loop A is tuned and applied, TC1 is tuned with typed values, loop B is in the middle of a test when TwinCAT stops."""
import time


def test_0_program(p):
    print("   program:", p.get("MAIN.Source"))


def test_before(p):
    w = p.c.write_by_name
    w("MAIN.Clock.Warp", 60)
    a, b, t = "MAIN.LoopA.", "MAIN.LoopB.", "MAIN.Dh.T1."
    for x in (a + "Pid", b + "Pid"):
        w(x + ".Kp", 2.0)
        w(x + ".Ti", 120.0)
    w(a + "Tune.H.Rule", 2)
    time.sleep(0.2)
    w(a + "Tune.H.OpStart", True)
    p.wait(a + "Tune.H.Step", 4, 30)
    w(a + "Tune.H.OpApply", True)
    p.wait(a + "Tune.H.Step", 0, 5)
    time.sleep(0.2)
    print("   A: Kp", p.get(a + "Pid.Kp"), "Ti", p.get(a + "Pid.Ti"), "applied", p.get(a + "Tune.H.TimeApp"))
    p.check(a + "Pid.Kp", 3.011, 0.02)
    w(t + "H.Kp", 2.5)
    time.sleep(0.2)
    p.check("MAIN.Dh.DHW_PID_P", 40.0, 0.01)
    w("MAIN.Dh.DHW_PID_I", 22.0)                              # written past the pop-up, after a typed value
    w("MAIN.LoopC.Pid.OpMode", 1)                             # loop C by hand
    w("MAIN.LoopC.Pid.OpOut", 40.0)
    w("MAIN.Clock.Warp", 1)
    w(b + "Tune.H.OpStart", True)
    p.wait(b + "Tune.H.Step", 3, 45)
    time.sleep(2)
    print("   B: output before the test", round(p.get(b + "Tune.Core.Seq.Settle.Out0"), 3), "%, relay +-", round(p.get(b + "Tune.Core.Seq.Settle.Dz"), 3), "%")
    # the PLC stands still: nothing can repair these retained numbers before the restart
    w("MAIN.Dh.T2.xOwn", True)
    p.c.write_control(6, 0, 0, __import__("pyads").PLCTYPE_INT)   # 6 = stop
    time.sleep(0.5)
    assert p.c.read_state()[0] == 6, "the PLC did not stop"
    u, u0 = p.get(b + "Pid.OpOut"), p.get(b + "Tune.Core.Seq.Settle.Out0")
    print("   B: stopped with the output at", round(u, 3), "%")
    assert p.get(b + "Tune.H.Step") == 3 and abs(u - u0) > 5.0, "B is not in the relay: this restart proves nothing"
    w("MAIN.LoopC.Pid.OpSp", float("nan"))
    w("MAIN.Dh.T2.rPBand", float("nan"))
    w("MAIN.Dh.T2.rTi", 3.0e38)
