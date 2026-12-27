"""tc.sh test <AMS NetId> prep_floor.py: half a working day of the whole floor in some seconds, so that the pictures have trends and something to
show: rooms in use, one valve by hand, one forced room, one sensor fault"""
import calendar
import time


def test_day(p):
    w = p.c.write_by_name

    def run(hours):
        to = p.get("MAIN.Clock.MT") + hours * 3600
        w("MAIN.Clock.RunTo", to)
        t0 = time.time()
        while p.get("MAIN.Clock.MT") < to - 1:
            assert time.time() - t0 < 60, "the model stands still"
            time.sleep(0.05)
    for r in range(1, 9):
        for n, v in (("People", 0), ("ErrT", 0), ("Gain", 0.0)):
            w(f"MAIN.Sim.CR10{r}.{n}", v)
        for n, v in (("Op.ModeOvr", 0), ("HvPid.OpMode", 2), ("CvPid.OpMode", 2)):
            w(f"MAIN.Floor.CR10{r}.{n}", v)
    w("MAIN.Floor.Sum.SchedOvr", 0)
    w("MAIN.Clock.RunTo", p.get("MAIN.Clock.MT"))
    w("MAIN.Clock.PASSES", 100)
    w("MAIN.Clk.Utc", float(calendar.timegm((2026, 3, 2, 3, 0, 0))))     # Monday morning, before the building opens
    w("MAIN.Sim.Oa", -5.0)
    run(3.0)
    for use, hours in (({3: 6, 1: 12, 7: 5}, 1.5), ({3: 0, 2: 9, 8: 4}, 1.0), ({3: 7, 1: 0, 6: 2}, 1.5)):
        for r, n in use.items():
            w(f"MAIN.Sim.CR10{r}.People", n)
        run(hours)
    w("MAIN.Sim.CR103.Gain", 1500.0)
    w("MAIN.Floor.CR104.Op.ModeOvr", 1)
    w("MAIN.Sim.CR105.ErrT", 1)
    run(0.5)
    w("MAIN.Clock.Warp", 10)                                  # above 1 the clock stays on the day of the model
    w("MAIN.Clock.PASSES", 0)
    p.check("MAIN.Floor.CR103.H.Mode", 1)
    print("   ", p.get("MAIN.Clk.Text"), "airflow", round(p.get("MAIN.Floor.Sum.H.QSum")), "l/s")
