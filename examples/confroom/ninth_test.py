"""After python3 gen.py ninth, sources, build, load: the ninth room, whose temperature does not come from the model but from outside, over ADS"""
import time

R = "MAIN.Floor.CR109."


def test_0_program(p):
    print("   program:", p.get("MAIN.Source"))


def feed(p, v, secs):
    """a source that sends every half second: value, status, message counter"""
    end = time.time() + secs
    while time.time() < end:
        p.c.write_by_name("IO.CR109_T.Val", v)
        p.c.write_by_name("IO.CR109_T.Ok", True)
        p.c.write_by_name("IO.CR109_T.Cnt", (p.get("IO.CR109_T.Cnt") + 1) % 60000)
        time.sleep(0.5)


def test_ninth(p):
    w = p.c.write_by_name
    w(R + "Cfg.StaleT", 10.0)
    p.check("MAIN.Floor.Sum.H.nRooms", 9)
    feed(p, 22.75, 8)                                          # good after 5 s
    p.check(R + "H.T", 22.75, 0.05)
    p.check(R + "H.TBad", False)
    feed(p, 23.5, 10)                                          # the measurement has a filter
    p.check(R + "H.T", 23.5, 0.05)
    others = [round(p.get(f"MAIN.Floor.CR10{i}.H.T"), 2) for i in range(1, 9)]
    print("   the other rooms", others)
    assert 23.5 not in others, "the value reached another room"
    n = p.get("MAIN.Floor.Sum.AggT.n")
    time.sleep(7)
    p.check(R + "H.TBad", False)                               # 7 s of silence: not yet
    time.sleep(12)
    p.check(R + "H.TBad", True)                                # 19 s: silent for 10 s, and 5 s of delay
    p.check("MAIN.Floor.Sum.AggT.n", n - 1)
    feed(p, 23.0, 8)
    p.check(R + "H.TBad", False)
