"""Before pages.steps: MAIN runs two shifts and a half with random faults and a crew that repairs, then one machine is Held and the line stands around it.
tc.sh test <AMS NetId> prep_pages.py"""
import time


def test_prep(p):
    def w(n, v):
        p.c.write_by_name("MAIN." + n, v)
    w("Cold", True)
    p.wait("MAIN.Cold", False, 10)
    w("Pl.Random", True); w("Crew.On", True); w("Lin.OpCmd", 1)
    w("Clock.PASSES", 200); w("Clock.STEP", True); w("Clock.RunTo", p.get("MAIN.Clock.MT") + 18 * 36000)
    t0 = time.monotonic()
    while p.get("MAIN.Clock.MT") < p.get("MAIN.Clock.RunTo") and time.monotonic() - t0 < 300:
        time.sleep(0.5)
    for _ in range(200):                                       # Hold is taken in Execute only: on until the CAPPER produces
        if p.get("MAIN.Lin.CAPPER.nState") == 6:
            break
        w("Clock.RunTo", p.get("MAIN.Clock.MT") + 100); time.sleep(0.1)
    w("Crew.On", False)
    w("Lin.CAPPER.PT.Command.CntrlCmd", 4); w("Lin.CAPPER.PT.Command.CmdChangeRequest", True)
    w("Clock.RunTo", p.get("MAIN.Clock.MT") + 900)
    time.sleep(3)
    w("Clock.Warp", 1); w("Clock.STEP", False)
    p.check("MAIN.Lin.aRec[2].Shift", 1)
    assert p.get("MAIN.Lin.CAPPER.nState") == 11, p.get("MAIN.Lin.CAPPER.nState")
