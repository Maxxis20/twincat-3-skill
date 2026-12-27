"""Tests of the pump stations: tc.sh test <AMS NetId> station_tests.py > out.txt; python3 results.py out.txt
All times are model time. P1 to S11 and X1 to X3 run on the six test copies of Station 1 (RIGS), at the same time and with their own clocks;
N1 to N3 on the chain in MAIN. A copy runs until RunTo and stands still: what a test reads there does not move.
What happened in between comes from the recorder: every change of the station's state with its time and the true level of the plant model."""
import json
import sys
import threading
import time

PARALLEL = True
LOCK = threading.Lock()
BIT = dict(R1=0, R2=1, R3=2, B1=3, B2=4, B3=5, F1=6, F2=7, F3=8, A1=9, A2=10, A3=11, Storm=12, Bk=13, LtFault=14, Hold=15, Pd=16, Sens=17, Ovf=18, High=19,
           HiF=20, LoF=21, Supply=22, Rev=23, Flush=24, CapWarn2=25, CapAlm2=26, Dry1=27)


Fail = getattr(sys.modules["__main__"], "Failed", AssertionError)   # ads.py runs this file and calls that a failed test


class Bench:
    """one test copy, or one station of the chain"""

    def __init__(self, p, name, base, clk, warm=None, **well):
        self.p, self.name, self.base = p, name, base
        self.chain = base == "MAIN"
        self.checks, self.notes = [], []
        self.clock = f"{base}.Clock"
        p.set(f"{self.clock}.STEP", 1.0)
        p.set(f"{base}.Cold", True)
        p.wait(f"{base}.Cold", False, 5)
        p.changed.clear()                    # a cold start puts everything back: nothing to restore
        if self.chain:
            p.changed[f"{self.clock}.STEP"] = 0.0
        p.c.write_by_name(f"{self.clock}.Tm.Clk", clk * 3600.0)
        p.c.write_by_name(f"{self.clock}.PASSES", 200)
        for k, v in well.items():
            self.well(k, v)

    # ---- names
    def path(self, name, st=1):
        head, tail = name.split(".", 1)
        return f"{self.base}." + ({"W": f"Well{st}", "S": f"St{st}", "Rec": f"Rec{st}", "Tlm": f"Tlm{st}"}[head] if self.chain else {"W": "W", "S": "Sta", "Rec": "Rec"}[head]) + "." + tail

    def get(self, name, st=1):
        return self.p.get(self.path(name, st))

    def put(self, name, value, st=1):
        self.p.c.write_by_name(self.path(name, st), value)

    def well(self, name, value, st=1):
        self.put("W." + name, value, st)

    @property
    def t(self):
        return self.p.get(f"{self.clock}.Tm.MT")

    # ---- time
    def run(self, secs):
        """secs of model time, then everything stands still"""
        to = self.t + secs
        self.p.c.write_by_name(f"{self.clock}.RunTo", to)
        t0 = time.monotonic()
        while self.t < to - 0.4:
            if time.monotonic() - t0 > 150 or time.monotonic() - t0 > 10 and self.p.c.read_state()[0] != 5:
                raise Fail(f"the model stopped at {self.t:.0f} s of {to:.0f}")
            time.sleep(0.02)

    def until(self, cond, most, step=10):
        """run in steps until cond(); the model time it took, or None"""
        t0 = self.t
        while not cond():
            if self.t - t0 >= most:
                return None
            self.run(step)
        return self.t - t0

    # ---- the recorder
    def log(self, st=1):
        """[(time, level, set of bit names)], the oldest first"""
        n = self.get("Rec.N", st)
        t, l, m = (self.get(f"Rec.{x}", st) for x in ("aTime", "aL", "aM"))
        k = [i % 1000 for i in range(max(0, n - 1000), n)]
        return [(t[i], l[i], {b for b, v in BIT.items() if m[i] >> v & 1}) for i in k]

    def edges(self, bit, up=True, st=1, since=0.0):
        """[(time, level)] of the rising or falling edges of a bit"""
        g = self.log(st)
        return [(b[0], b[1]) for a, b in zip(g, g[1:]) if (bit in b[2]) == up and (bit in a[2]) != up and b[0] >= since]

    def starts(self, st=1, since=0.0):
        """[(time, level, pump, pumps that ran before)]"""
        g = self.log(st)
        out = []
        for a, b in zip(g, g[1:]):
            for n in (1, 2, 3):
                if f"R{n}" in b[2] and f"R{n}" not in a[2] and b[0] >= since:
                    out.append((b[0], b[1], n, sum(f"R{k}" in a[2] for k in (1, 2, 3))))
        return out

    # ---- verdict
    def check(self, what, want, got, ok):
        self.checks.append({"check": what, "expected": want, "got": rnd(got), "ok": bool(ok)})

    def done(self):
        r = {"test": self.name, "pass": all(c["ok"] for c in self.checks), "model_s": round(self.t), "when": time.strftime("%Y-%m-%d %H:%M"), "program": source(self.p), "checks": self.checks, "notes": self.notes}
        with LOCK:
            print("@" + self.name + " " + json.dumps(r))
        bad = [c for c in self.checks if not c["ok"]]
        if bad:
            raise Fail("; ".join(f"{c['check']}: {c['got']}, expected {c['expected']}" for c in bad))


def source(p):
    """the checksums of the sources that gen.py built into the running program"""
    try:
        return p.get("MAIN.Source")
    except Exception:
        return "not named"


def rnd(v):
    if isinstance(v, float):
        return round(v, 3)
    if isinstance(v, (list, tuple)):
        return [rnd(x) for x in v]
    return v


def near(v, ref, tol):
    return v is not None and abs(v - ref) <= tol


# ------------------------------------------------------------------------------------------------------------ one pump
def test_R1_P1(p):
    b = Bench(p, "P1", "RIGS.R1", 12.0)
    b.run(4 * 3600)
    on = [s for s in b.starts()]
    off = [e for n in (1, 2, 3) for e in b.edges(f"R{n}", False)]
    b.check("starts, one pump at a time", ">= 8", len(on), len(on) >= 8 and all(s[3] == 0 for s in on))
    b.check("true level at every start", "1.20 +- 0.02 m", [min(s[1] for s in on), max(s[1] for s in on)], all(near(s[1], 1.2, 0.02) for s in on))
    b.check("true level at every stop", "0.60 +- 0.02 m", [min(e[1] for e in off), max(e[1] for e in off)], all(near(e[1], 0.6, 0.02) for e in off))
    n = b.get("S.NMin")
    b.check("lowest speed worked out", "80 to 86 %", n, 80 <= n <= 86)
    b.check("speed set value never below it", f">= {n:.2f} %", b.get("Rec.SpdMin"), b.get("Rec.SpdMin") >= n - 0.01)
    b.done()


def test_R1_P2(p):
    b = Bench(p, "P2", "RIGS.R1", 2.2, InflowFix=4.0, Lvl=1.19, Sticky=True, Rag1=1.0)
    b.run(1800)
    cyc, blk = b.edges("B1"), b.edges("F1")
    first = b.starts()[0]
    b.check("the ragged pump started", "pump 1", first[2], first[2] == 1)
    b.check("cleaning cycles before the fault", "3 within 30 min", [c[0] - first[0] for c in cyc], len(cyc) == 3 and cyc[-1][0] - cyc[0][0] < 1800)
    b.check("reverse runs", 3, len(b.edges("Rev")), len(b.edges("Rev")) == 3)
    b.check("fault: blocked", "code 12", b.get("S.P1.FaultCode"), b.get("S.P1.FaultCode") == 12 and len(blk) == 1)
    nxt = [s for s in b.starts() if blk and s[0] >= blk[0][0]]
    b.check("the next pump runs after the fault", "pump 2 or 3, <= 30 s", nxt[0][0] - blk[0][0] if nxt else None, bool(nxt) and nxt[0][2] != 1 and nxt[0][0] - blk[0][0] <= 30)
    b.well("Rag1", 0.0)
    b.put("S.P1.OpReset", True)
    b.run(5)
    b.check("available after the operator's reset", True, b.get("S.P1.Avail"), b.get("S.P1.Avail"))
    b.done()


def test_R1_P3(p):
    b = Bench(p, "P3", "RIGS.R1", 12.0, InflowFix=12.0, Lvl=1.15)
    b.until(lambda: b.get("S.P1.Running"), 600, 5)
    b.run(30)
    t0 = b.t
    b.well("Trip1", True)
    b.run(60)
    off = b.edges("R1", False, since=t0)
    b.check("stop at the trip", "<= 2 s", off[0][0] - t0 if off else None, bool(off) and off[0][0] - t0 <= 2)
    b.check("another pump took over", True, b.get("S.P2.Running") or b.get("S.P3.Running"), b.get("S.P2.Running") or b.get("S.P3.Running"))
    b.well("Trip1", False)
    t1 = b.t
    b.run(880)
    b.check("still waiting 880 s after the protection closed", False, b.get("S.P1.Avail"), not b.get("S.P1.Avail"))
    back = b.until(lambda: b.get("S.P1.Avail"), 100, 1)
    b.check("reset by itself", "900 s +- 5 s", b.t - t1, back is not None and near(b.t - t1, 900, 5))
    for n in (2, 3):
        b.run(600)
        b.well("Trip1", True)
        b.run(20)
        b.well("Trip1", False)
        b.run(1000)
        b.check(f"lockout after trip {n}", n == 3, b.get("S.P1.ThLock"), b.get("S.P1.ThLock") == (n == 3))
    b.check("alarm: thermal lockout", True, b.get("S.aAlm")[13], b.get("S.aAlm")[13])
    b.put("S.P1.OpReset", True)
    b.run(5)
    b.check("available after the operator's reset", True, b.get("S.P1.Avail"), b.get("S.P1.Avail"))
    b.well("Seal2", True)
    b.run(1800)
    b.check("seal leak: a warning, the pump stays available", [True, True, False], [b.get("S.P2.SealWarn"), b.get("S.P2.Avail"), b.get("S.P2.Fault")],
            b.get("S.P2.SealWarn") and b.get("S.P2.Avail") and not b.get("S.P2.Fault"))
    b.done()


def test_R1_X1(p):
    """dry run by current: the station's data claim a motor of 100 A, so the 23 A look like a pump without water"""
    b = Bench(p, "X1", "RIGS.R1", 12.0, InflowFix=5.0, Lvl=1.19)      # the well stays below the high float: there little current is no dry run (Y19)
    b.put("S.P2.OpMode", 0)
    b.put("S.P3.OpMode", 0)
    b.put("S.Par.INom", 100.0)
    b.run(3600)
    d, s = b.edges("Dry1"), [x for x in b.starts() if x[2] == 1]
    b.check("dry run seen after a start", "10 to 16 s, three times", [a[0] - c[0] for a, c in zip(d, s)], len(s) == 3 and all(10 <= a[0] - c[0] <= 16 for a, c in zip(d, s)))
    b.check("retries", "600 s +- 5 s after each stop", [c[0] - a[0] for a, c in zip(d, s[1:])], len(s) == 3 and all(near(c[0] - a[0], 600, 5) for a, c in zip(d, s[1:])))
    b.check("the third is a fault", 11, b.get("S.P1.FaultCode"), b.get("S.P1.FaultCode") == 11)
    b.check("alarm: no pump available", True, b.get("S.aAlm")[3], b.get("S.aAlm")[3])
    b.done()


# --------------------------------------------------------------------------------------------------------- one station
def test_R2_S1(p):
    b = Bench(p, "S1", "RIGS.R2", 12.0, InflowFix=38.0)
    b.run(3 * 3600)
    s = b.starts()
    b.check("duty start", "1.20 +- 0.02 m", s[0][1], near(s[0][1], 1.2, 0.02))
    b.check("assist start", "1.50 +- 0.02 m", s[1][1], near(s[1][1], 1.5, 0.02) and s[1][3] == 1)
    b.check("time between them", ">= 10 s", s[1][0] - s[0][0], s[1][0] - s[0][0] >= 10)
    most = max(sum(f"R{n}" in g[2] for n in (1, 2, 3)) for g in b.log())
    b.check("pumps at a time, at most", 2, most, most == 2)
    b.done()


def test_R2_S2(p):
    b = Bench(p, "S2", "RIGS.R2", 6.0, InflowFix=14.0)
    b.until(lambda: b.get("S.NStart") >= 12, 6 * 3600, 60)
    d = [x[2] for x in b.starts() if x[3] == 0][:12]
    b.check("duty pumps of 12 cycles", "1 2 3 1 2 3 ..", d, d == [1, 2, 3] * 4)
    b.until(lambda: b.get("S.NRun") == 0, 1800, 10)
    b.put("S.Set_.AltMode", 1)
    n, ok, seen = b.get("S.NStart"), True, []
    for k in range(4):
        h = [b.get(f"S.P{i}.RunHrs") for i in (1, 2, 3)]
        b.until(lambda: b.get("S.NStart") > n, 3600, 5)
        b.run(10)                            # its feedback is there
        n = b.get("S.NStart")
        seen.append([rnd(h), b.get("S.Lead")])
        ok = ok and h[b.get("S.Lead") - 1] == min(h)
        b.until(lambda: b.get("S.NRun") == 0, 3600, 10)
    b.check("by hours: the pump with the fewest hours starts", "4 of 4", seen, ok)
    b.put("S.Set_.AltMode", 0)
    b.well("Trip1", True)
    t0 = b.t
    b.until(lambda: b.get("S.NStart") >= n + 4, 5 * 3600, 30)
    d = [x[2] for x in b.starts(since=t0)]
    b.check("a pump with a fault is skipped", "2 and 3 in turn", d, len(d) >= 4 and 1 not in d and all(x != y for x, y in zip(d, d[1:])))
    b.done()


def test_R2_S3(p):
    b = Bench(p, "S3", "RIGS.R2", 12.0, InflowFix=17.0, Lvl=1.15)
    for i in (1, 2, 3):
        b.put(f"S.P{i}.MaxStarts", 1)
    b.until(lambda: b.get("S.NStart") >= 4, 3500, 10)
    s = b.starts()
    b.check("starts within one hour", "4, one pump each", [[x[0] - s[0][0], x[2]] for x in s], len(s) == 4 and s[3][0] - s[0][0] < 3600)
    b.check("levels of the first three", "1.20 +- 0.02 m", [x[1] for x in s[:3]], all(near(x[1], 1.2, 0.02) for x in s[:3]))
    b.check("the 4th waits for the high level", ">= 2.10 m - 0.02", s[-1][1], len(s) == 4 and 2.08 <= s[3][1] <= 2.2)
    b.done()


def test_R3_S4(p):
    b = Bench(p, "S4", "RIGS.R3", 12.0, InflowFix=12.0, Lvl=1.0)
    b.run(300)
    t0 = b.t
    b.well("LtLow", True)
    b.run(60)
    f = b.edges("LtFault", since=t0)
    b.check("fault after 3.0 mA", "10 s + 2 s", f[0][0] - t0 if f else None, bool(f) and 9 <= f[0][0] - t0 <= 12)
    b.check("fault code", 1, b.get("S.Chk.Code"), b.get("S.Chk.Code") == 1)
    b.put("Rec.LMin", 99.0)
    b.put("Rec.LMax", 0.0)
    b.run(7200)
    b.check("true level in 2 h on the float backup", "0.28 to 2.40 m", [b.get("Rec.LMin"), b.get("Rec.LMax")], b.get("Rec.LMin") >= 0.28 and b.get("Rec.LMax") <= 2.4)
    b.check("the float backup ran", ">= 1 start", len(b.edges("Bk", since=t0)), len(b.edges("Bk", since=t0)) >= 1)
    b.well("LtLow", False)
    b.until(lambda: not b.get("S.Bk.Act"), 3600, 10)
    b.run(120)
    b.check("the fault goes 60 s after the signal is good", False, b.get("S.Chk.Fault"), not b.get("S.Chk.Fault"))
    b.until(lambda: b.get("S.NRun") == 0 and near(b.get("W.Lvl"), 1.0, 0.03), 3600, 5)
    t1 = b.t
    b.well("LtFreeze", True)
    b.until(lambda: b.get("S.Chk.Fault"), 7200, 10)
    hf, f = b.edges("HiF", since=t1), b.edges("LtFault", since=t1)
    # a pump without converter takes the level below the float within the 2 s that a splash is given: then the frozen check or the low float finds it
    g = [b.get("S.Chk.Code"), f[0][0] - hf[0][0] if f and hf else None]
    b.check("frozen at 1.0 m: found after the high float", "code 3 within 5 s, or 2 or 4 within 900 s", g, g[1] is not None and (g[0] == 3 and g[1] <= 5 or g[0] in (2, 4) and g[1] <= 900))
    b.put("Rec.LMin", 99.0)
    b.put("Rec.LMax", 0.0)
    b.run(7200)
    b.check("true level in 2 h, frozen", "0.28 to 2.40 m", [b.get("Rec.LMin"), b.get("Rec.LMax")], b.get("Rec.LMin") >= 0.28 and b.get("Rec.LMax") <= 2.4)
    b.done()


def test_R3_S5(p):
    b = Bench(p, "S5", "RIGS.R3", 10.0, StormOn=True)
    b.run(4 * 3600)
    st, on, off = b.edges("Storm"), b.edges("Sens"), b.edges("Sens", False)
    b.check("storm mode", "comes once and ends", [len(st), b.get("S.Storm")], len(st) == 1 and not b.get("S.Storm"))
    b.check("overflow events logged", 1, b.get("S.Ovf.N"), b.get("S.Ovf.N") == 1)
    e = b.p.get(b.path("S.Ovf.aLog[1].Start")), b.p.get(b.path("S.Ovf.aLog[1].End_")), b.p.get(b.path("S.Ovf.aLog[1].Vol"))
    t0 = 10 * 3600
    b.check("start and end against the sensor", "+- 60 s", [e[0] - t0 - on[0][0], e[1] - t0 - off[-1][0]], near(e[0] - t0, on[0][0], 60) and near(e[1] - t0, off[-1][0], 60))
    v = b.get("W.VOvf")
    b.check("logged volume", f"{v:.1f} m3 +- 20 %", e[2], v > 1 and near(e[2], v, 0.2 * v))
    b.check("alarm list bits: overflow is over", False, b.get("S.aAlm")[0], not b.get("S.aAlm")[0])
    b.done()


def test_R3_S6(p):
    b = Bench(p, "S6", "RIGS.R3", 22.0)
    b.run(600)
    b.put("Rec.QErr", 0.0)
    b.run(7200 - 600 - 1)
    v0, m0 = b.get("W.VOut"), b.get("S.TotM3.Today")
    b.run(2)
    b.check("daily total at midnight", f"{v0:.1f} m3 +- 1 %", b.get("S.TotM3.Prev"), near(b.get("S.TotM3.Prev"), v0, 0.01 * v0 + 0.1))
    b.check("the new day starts at 0", "< 0.1 m3", b.get("S.TotM3.Today"), b.get("S.TotM3.Today") < 0.1)
    b.run(7200)
    b.check("inflow estimate, errors beyond 10 % and 0.5 l/s in 4 h", 0.0, b.get("Rec.QErr"), b.get("Rec.QErr") == 0.0)
    b.notes.append(f"pumped before midnight {m0:.2f} m3")
    b.done()


def test_R3_X3(p):
    """the frozen check: finds a transmitter that stands still while the pumping changes, and lets a level alone that stands still by nature"""
    b = Bench(p, "X3", "RIGS.R3", 12.0, InflowFix=35.2, Lvl=1.19)
    b.run(4 * 3600)
    b.put("Rec.LMin", 99.0)
    b.put("Rec.LMax", 0.0)
    b.run(3600)
    d, n = b.get("Rec.LMax") - b.get("Rec.LMin"), b.get("S.P1.F.Spd")
    b.check("inflow = pumped flow: level in one hour at full speed", "< 10 mm, > 99 %", [d, n], d < 0.01 and n > 99)
    b.check("no fault then", 0, [b.get("S.Chk.Code"), len(b.edges("LtFault"))], b.get("S.Chk.Code") == 0 and not b.edges("LtFault"))
    b.well("InflowFix", 30.0)
    b.well("Lvl", 0.55)                      # the pump stops; at 30 l/s the controller would hold the level for ever
    b.check("stopped", True, b.until(lambda: b.get("S.NRun") == 0, 600, 5) is not None, b.get("S.NRun") == 0)
    b.check("started again", True, b.until(lambda: b.get("S.NRun") == 1, 3600, 1) is not None, b.get("S.NRun") == 1)
    t0 = b.t
    b.well("LtFreeze", True)
    b.until(lambda: b.get("S.Chk.Fault"), 1500, 5)
    b.check("frozen at the start of a pump", "code 2 after 600 to 640 s", [b.get("S.Chk.Code"), b.t - t0], b.get("S.Chk.Code") == 2 and 600 <= b.t - t0 <= 640)
    b.done()


def test_R3_X4(p):
    """a converter pump beside the fixed pump must deliver, not turn against a closed check valve"""
    b = Bench(p, "X4", "RIGS.R3", 12.0, InflowFix=38.0, Lvl=1.19)
    b.put("S.P2.OpMode", 0)
    b.until(lambda: b.get("S.P1.Running") and b.get("S.P3.Running"), 7200, 5)
    b.run(300)
    q = b.p.get("RIGS.R3.W.aQ")
    b.check("true flow of pump 1 and pump 3 together", "each > 10 l/s", [q[0], q[2]], q[0] > 10 and q[2] > 10 and b.get("S.Phase") in (1, 6))
    b.run(2 * 3600)
    b.check("no dry run", 0, len(b.edges("Dry1")), not b.edges("Dry1"))
    b.done()


def test_R4_S7(p):
    b = Bench(p, "S7", "RIGS.R4", 5.0, InflowFix=9.0)
    b.until(lambda: b.get("S.P2.CapN") >= 10 and b.get("S.NRun") == 0, 16 * 3600, 120)
    base = b.get("S.P2.CapBase")
    b.check("baseline of pump 2", "34.7 l/s +- 5 %", base, near(base, 34.7, 1.75))
    v = b.get("S.Cap.Vol")
    b.check("the same from the well, as a check of the meter", "34.7 l/s +- 5 %", v, near(v, 34.7, 1.75))
    b.check("no warning before", False, b.get("S.P2.CapWarn"), not b.get("S.P2.CapWarn"))
    n = b.get("S.P2.Starts")
    b.well("Sticky", True)
    b.well("Rag2", 0.4)
    b.until(lambda: b.get("S.P2.CapWarn") or b.get("S.P2.Starts") > n + 11, 12 * 3600, 60)
    b.check("capacity warning", "within 10 starts", b.get("S.P2.Starts") - n, b.get("S.P2.CapWarn") and b.get("S.P2.Starts") - n <= 10)
    b.check("no anti-ragging", 0, b.get("S.P2.RagTot"), b.get("S.P2.RagTot") == 0)
    b.check("the other pumps", [False, False], [b.get("S.P1.CapWarn"), b.get("S.P3.CapWarn")], not b.get("S.P1.CapWarn") and not b.get("S.P3.CapWarn"))
    b.done()


def test_R5_S8(p):
    b = Bench(p, "S8", "RIGS.R5", 12.0, InflowFix=30.0, Lvl=1.19)
    b.until(lambda: b.get("S.NRun") == 1, 300, 5)
    b.run(60)
    b.well("Lvl", 1.0)
    b.run(5)
    t0 = b.t
    b.well("MainsFail", True)
    b.run(1200)
    off = [e[0] for n in (1, 2, 3) for e in b.edges(f"R{n}", False, since=t0)]
    b.check("pumps stop at the failure", "<= 2 s", off[0] - t0 if off else None, bool(off) and off[0] - t0 <= 2)
    s = b.starts(since=t0)
    b.check("first start on the generator", "120 s (60 ready + 60 stable) + 15 s", s[0][0] - t0 if s else None, bool(s) and 119 <= s[0][0] - t0 <= 135)
    most = max(sum(f"R{n}" in g[2] for n in (1, 2, 3)) for g in b.log() if t0 + 3 <= g[0])
    b.check("pumps on the generator, at most", 1, most, most == 1)
    b.check("alarm: mains failure", True, b.get("S.aAlm")[6], b.get("S.aAlm")[6])
    b.well("Lvl", 1.7)                       # so that two or three pumps are wanted
    b.run(5)
    t1 = b.t
    b.well("MainsFail", False)
    b.run(900)
    s = b.starts(since=t1)
    b.check("first start after the mains are back", "60 to 75 s", s[0][0] - t1 if s else None, bool(s) and 60 <= s[0][0] - t1 <= 75)
    b.check("the next pump follows", ">= 30 s later", s[1][0] - s[0][0] if len(s) > 1 else None, len(s) > 1 and s[1][0] - s[0][0] >= 30)
    b.done()


def test_R5_S9(p):
    b = Bench(p, "S9", "RIGS.R5", 2.9, Lvl=0.85)
    b.run(1800)
    a, z = b.edges("Pd"), b.edges("Pd", False)
    b.check("one pump-down, at 03:00", "360 s +- 5 s", [x[0] for x in a], len(a) == 1 and near(a[0][0], 360, 5))
    why, low = b.get("S.Pd.nEnd"), b.get("S.LPdLast")
    b.check("how it ended", "level 0.35 +- 0.03 m, or current", [why, low], (why == 1 and near(low, 0.35, 0.03)) or why == 2)
    b.check("duration", "<= 180 s", b.get("S.Pd.rTotal"), b.get("S.Pd.rTotal") <= 180)
    b.done()


def test_R5_S11(p):
    b = Bench(p, "S11", "RIGS.R5", 12.0, InflowFix=5.0, Lvl=1.0)
    b.run(60)
    t0 = b.t
    b.well("HiStuck", True)
    b.run(60)
    s = b.starts(since=t0)
    b.check("the float backup starts a pump", "<= 5 s", s[0][0] - t0 if s else None, bool(s) and s[0][0] - t0 <= 5 and b.get("S.Bk.Act"))
    b.check("contradiction found", "code 3, alarm 6", [b.get("S.Chk.Code"), b.get("S.aAlm")[5]], b.get("S.Chk.Code") == 3 and b.get("S.aAlm")[5])
    b.put("Rec.LMin", 99.0)
    b.run(3600)
    b.check("the low float wins over the hanging high float", ">= 0.28 m", b.get("Rec.LMin"), b.get("Rec.LMin") >= 0.28)
    s = [x[0] for x in b.starts(since=t0 + 60)]
    gap = min((y - x for x, y in zip(s, s[1:])), default=None)
    b.check("starts in that hour, shortest time between two", ">= 180 s", [len(s), gap], gap is None or gap >= 180)
    b.done()


def test_R5_X2(p):
    """the operator: Off, Man with its speed, back to Auto; a stop level out of range is limited"""
    b = Bench(p, "X2", "RIGS.R5", 12.0, InflowFix=12.0, Lvl=0.9)
    b.put("S.P1.OpMode", 1)
    b.put("S.P1.OpSpd", 90.0)
    b.run(2)
    b.put("S.P1.OpStart", True)
    b.run(20)
    b.check("Man: runs at its own speed, not counted as available", [True, 90.0, False], [b.get("S.P1.Running"), b.get("S.P1.Cmd.Spd"), b.get("S.P1.Avail")],
            b.get("S.P1.Running") and near(b.get("S.P1.Cmd.Spd"), 90, 0.1) and not b.get("S.P1.Avail"))
    b.put("S.P1.OpStop", True)
    b.run(5)
    b.check("Man: stops at once, no minimum run", False, b.get("S.P1.Running"), not b.get("S.P1.Running"))
    b.put("S.P1.OpMode", 0)
    b.until(lambda: b.get("S.NStart") >= 2, 7200, 10)
    d = [x[2] for x in b.starts()[1:]]
    b.check("Off: skipped", "2, 3", d, d[:2] == [2, 3])
    b.put("S.Set_.LStop", 0.1)
    b.run(2)
    b.check("stop level of 0.10 m is refused", 0.45, b.get("S.Set_.LStop"), near(b.get("S.Set_.LStop"), 0.45, 0.001))
    b.done()


def test_R5_E1(p):
    """the tariff: two equal days with and without it; the wells are small, so the saving is small"""
    res = []
    for on in (False, True):
        b = Bench(p, "E1", "RIGS.R5", 0.0)
        b.put("S.TariffOn", on)
        b.run(7 * 3600 + 1200)
        seen = [b.get("S.Tariff"), round(b.get("S.LStart1Eff"), 2), round(b.get("S.LIC.Sp"), 2)]
        b.run(3 * 3600 - 1200)               # 10:00, an hour with a normal price, more than 2 h dear before it
        after = [b.get("S.Tariff"), round(b.get("S.LStart1Eff"), 2), round(b.get("S.LIC.Sp"), 2), round(b.get("S.LIC.OpSp"), 2)]
        b.run(14 * 3600 - 2)
        res.append([b.get(f"S.{x}.Today") for x in ("TotM3", "TotKwh", "TotDear", "TotCost")] + [b.get("Rec.LMax"), seen, after])
    a, c = res
    b.check("07:20, dear hour with the tariff: start 1.40, set value 1.20", [1, 1.4, 1.2], c[5], c[5] == [1, 1.4, 1.2])
    b.check("after it: the operator's own values again", [0, 1.2, 0.9, 0.9], c[6], c[6] == [0, 1.2, 0.9, 0.9])
    b.check("same volume in a day", f"{a[0]:.0f} m3 +- 1 %", c[0], near(c[0], a[0], 0.01 * a[0]))
    b.check("cost per m3, without and with", "lower with it", [1000 * a[3] / a[0], 1000 * c[3] / c[0]], c[3] / c[0] < a[3] / a[0])
    b.check("highest level", "< 1.60 m", c[4], c[4] < 1.6)
    b.notes.append(f"without: {rnd(a[:4])}, with: {rnd(c[:4])} (m3, kWh, kWh in dear hours, EUR)")
    b.done()


def test_R6_S10(p):
    b = Bench(p, "S10", "RIGS.R6", 0.0)
    low = 0.0
    for day in range(7):
        b.run(86400)
    n, m = b.get("S.NFlush"), b.get("Rec.FlushMax")
    b.check("flushes in 7 days", ">= 5", n, n >= 5)
    b.check("highest count of low-speed hours before a flush", "6 to 8 h", m, 6 <= m <= 8)
    e = b.get("S.TotKwh.Total") / b.get("S.TotM3.Total")
    b.check("specific energy of 7 days", "0.08 to 0.14 kWh/m3", e, 0.08 <= e <= 0.14)
    h = [b.get(f"S.P{i}.RunHrs") for i in (1, 2, 3)]
    a = [k + 1 for k, x in enumerate(b.get("Rec.aSeen")) if x]
    b.check("alarms at any time in 7 days, pumps available, overflow", [[], 3, 0.0], [a, b.get("S.NAvail"), b.get("W.VOvf")], not a and b.get("S.NAvail") == 3 and b.get("W.VOvf") == 0.0)
    b.notes.append(f"run hours {rnd(h)}, pump-downs {b.get('S.Pd.nCount')}, starts {b.get('S.NStart')}")
    b.done()


# ------------------------------------------------------------------- faults a second reader found in the blocks, one test for each
def seen(b, *n):
    a = b.get("Rec.aSeen")
    return [k for k in n if k <= len(a) and a[k - 1]]


def test_R4_X5(p):
    """Auto to Man in the middle of the reverse run"""
    b = Bench(p, "X5", "RIGS.R4", 2.2, InflowFix=4.0, Lvl=1.19, Rag1=1.0, Sticky=True)
    t = b.until(lambda: b.get("S.P1.SeqStep") == 3 and b.get("S.P1.Cmd.Rev") and b.get("S.P1.Running"), 1200, 1)
    b.check("pump 1 runs in reverse", "within 1200 s", t, t is not None)
    b.put("S.P1.OpMode", 1)
    b.run(10)
    g = [b.get("S.P1.Running"), b.get("S.P1.Cmd.Rev")]
    b.check("Man in the reverse run: it stops", [False, False], g, g == [False, False])
    b.run(200)
    b.put("S.P1.OpStart", True)
    b.run(20)
    g = [b.get("S.P1.Running"), b.get("S.P1.Cmd.Rev"), b.get("S.P1.Cmd.Spd")]
    b.check("the operator's start: forwards", [True, False, 100.0], g, g[0] and not g[1] and near(g[2], 100, 0.1))
    b.done()


def test_R2_X6(p):
    """a flow meter that fails must not take the pumps out"""
    b = Bench(p, "X6", "RIGS.R2", 12.0, InflowFix=17.0, Lvl=1.0, FlowZero=True)
    b.run(4 * 3600)
    g = [[b.get(f"S.P{i}.Blocked") for i in (1, 2, 3)], sum(b.get(f"S.P{i}.RagTot") for i in (1, 2, 3)), seen(b, 36)]
    b.check("meter reads 0 for 4 h: blocked, cleaning cycles, its alarm", [[False] * 3, 0, [36]], g, g == [[False] * 3, 0, [36]])
    b.check("highest level", "< 1.60 m", b.get("Rec.LMax"), b.get("Rec.LMax") < 1.6)
    b.well("FlowZero", False)
    b.run(1800)
    a = b.get("S.aAlm")
    b.check("the meter is back: alarm gone", False, a[35], len(a) == 37 and not a[35])
    b.well("FlowSt", True)
    b.run(5)
    a = b.get("S.aAlm")
    b.check("the meter reports a fault: alarm", True, a[35], len(a) == 37 and a[35])
    b.done()


def test_R2_X11(p):
    """the speed feedback hangs: cleaning cannot see the standstill"""
    b = Bench(p, "X11", "RIGS.R2", 2.2, InflowFix=4.0, Lvl=1.19, Rag1=1.0, Sticky=True)
    b.until(lambda: b.get("S.P1.Running") and b.get("S.P1.Cmd.Spd") > 99, 600, 1)
    b.run(5)
    b.well("SpdStick", True)
    b.run(300)
    g = [b.get("S.P1.Busy"), b.get("S.P1.FaultCode"), b.get("S.aAlm")[11]]
    b.check("cleaning given up, fault, alarm", [False, 13, True], g, g == [False, 13, True])
    s = [x[2] for x in b.starts() if x[2] != 1]
    b.check("another pump took over", "2 or 3", s, bool(s))
    b.done()


def test_R1_X8(p):
    """a converter pump beside a pump at full speed that the level control does not count"""
    b = Bench(p, "X8", "RIGS.R1", 12.0, InflowFix=34.0, Lvl=1.55)
    b.put("S.P1.OpMode", 0)
    t = b.until(lambda: b.get("S.P2.Running") and b.get("S.P3.Running"), 900, 1)
    b.run(10)
    b.put("S.Ds.High", True)
    b.run(60)
    g = [t is not None, b.get("S.Hold"), b.get("S.P3.Running"), seen(b, 19, 27, 35)]
    b.check("hold while the fixed pump still runs: no dry run", [True, True, True, []], g, g == [True, True, True, []])
    b.done()


def test_R1_X7(p):
    """the same beside a pump in Man"""
    b = Bench(p, "X7", "RIGS.R1", 12.0, InflowFix=17.0, Lvl=1.21)
    b.put("S.P3.OpMode", 0)
    b.put("S.P1.OpMode", 1)
    b.until(lambda: b.get("S.P2.Running"), 60, 1)
    b.put("S.P1.OpStart", True)
    b.run(5)
    b.well("LvlForce", 0.75)
    b.run(240)
    g = [b.get("S.P1.Running"), b.get("S.P2.Running"), seen(b, 19, 27, 35)]
    b.check("pump 1 in Man at 100 %, pump 2 on level control: no dry run", [True, True, []], g, g == [True, True, []])
    b.done()


def test_R4_X9(p):
    """voltage lost at the pumps, the mains signal stays"""
    b = Bench(p, "X9", "RIGS.R4", 12.0, LvlForce=1.9)
    b.until(lambda: b.get("S.NRun") == 3, 600, 5)
    b.well("SupplyOff", True)
    b.run(300)
    b.check("alarm", True, b.get("S.aAlm")[6], b.get("S.aAlm")[6])
    t = b.t
    b.well("SupplyOff", False)
    b.run(300)
    s = [x[0] - t for x in b.starts(since=t)]
    b.check("starts after it is back", "from 60 s, 30 s apart", s, len(s) == 3 and s[0] >= 60 and all(y - x >= 29 for x, y in zip(s, s[1:])))
    b.done()


def test_R4_X10(p):
    """one pump allowed on the generator: hand operation counts"""
    b = Bench(p, "X10", "RIGS.R4", 12.0, LvlForce=1.3, MainsFail=True)
    b.until(lambda: b.get("S.NRun") == 1, 600, 5)
    b.run(5)
    n = next(i for i in (1, 2, 3) if b.get(f"S.P{i}.Running"))
    b.put(f"S.P{n}.OpMode", 1)
    b.run(60)
    g = [b.get(f"S.P{i}.Running") for i in (1, 2, 3)]
    b.check("the running pump goes to Man: no second one starts", 1, g, sum(g) == 1 and g[n - 1])
    k = n % 3 + 1
    b.put(f"S.P{k}.OpMode", 1)
    b.run(5)
    b.put(f"S.P{k}.OpStart", True)
    b.run(10)
    g = [b.get(f"S.P{i}.Running") for i in (1, 2, 3)]
    b.check("a second start by hand is refused", 1, g, sum(g) == 1)
    b.done()


def test_R2_X12(p):
    """a NaN in any signal or set value must not stop the PLC"""
    b = Bench(p, "X12", "RIGS.R2", 12.0, InflowFix=17.0, Lvl=1.19)
    b.until(lambda: b.get("S.P1.Running"), 300, 5)
    b.run(20)
    b.well("XNan", float("nan"))
    for k in (1, 2, 3, 4, 5, 6):
        b.well("NanAt", k)
        b.run(5)
        b.well("NanAt", 0)
        b.run(3)
    for n in ("Set_.LStop", "Set_.LStart1", "Set_.LStart2", "Set_.LStart3", "Set_.LHigh", "Set_.PdHour", "P1.OpSpd", "LIC.OpSp"):
        b.put("S." + n, float("nan"))
        b.run(2)
    g = [b.get("S." + n) for n in ("Set_.LStop", "Set_.LStart1", "Set_.LStart2", "Set_.LStart3", "Set_.LHigh", "Set_.PdHour", "P1.OpSpd", "LIC.OpSp")]
    b.check("set values keep the last number", [0.6, 1.2, 1.5, 1.8, 2.1, 3.0, 100.0, 0.9], g, all(near(x, y, 0.001) for x, y in zip(g, [0.6, 1.2, 1.5, 1.8, 2.1, 3.0, 100.0, 0.9])))
    b.run(3600)
    g = [b.get(n) for n in ("S.TotM3.Total", "S.TotKwh.Total", "S.TotIn.Total", "S.P1.CurRel", "S.Inflow.QIn", "S.LIT.Pv")]
    b.check("an hour later: totals and signals are numbers, all pumps available", 3, g + [b.get("S.NAvail")], all(x == x and abs(x) < 1e6 for x in g) and b.get("S.NAvail") == 3)
    b.done()


NAN, INF = float("nan"), float("inf")
MEM = """rSpOwn FlushAcc rClkOld rStag rDutyFull rFull rFlush rDear LStartLast LStopLast LPdLast rW rPwr rH QMin NMin SpdReq SpecE LStart1Eff Lvl
stGood.Press stGood.P[1].Spd stGood.P[1].Pwr stSet.LStop stSet.LStart1 stSet.PdHour Par.Area Par.H0 Par.QNom Par.INom stPar.ZOut stPar.A
Pd.rTime Pd.rTotal Pwr.rTime Bk.fbSecond.ET Bk.fbWait.ET fbStorm.ET fbPdDue.ET fbPdCur.ET fbNoPump.ET fbStarts.ET aFlt[2].ET fbNoNum.ET
Chk.rRef Chk.rFlw Chk.rMin Chk.rMax Chk.fbBad.ET Chk.fbFrz.ET Chk.fbHi.ET FlowChk.rT FlowChk.rL0 FlowChk.rQMax FlowChk.fbGood.ET
Inflow.rT Inflow.rFlt Inflow.rAcc Inflow.aL[0] Inflow.aL[31] Inflow.aL[59] Inflow.aF[0] Inflow.aF[30] Inflow.Slope Inflow.QIn
Cap.rOff Cap.rT Cap.rQ0 Cap.rL0 Cap.n Cap.sX Cap.sY Cap.sXX Cap.sXY Cap.sF Cap.Val Cap.Vol Tar.Median Tar.Price
Ovf.rDur Ovf.rVol Ovf.stNow.Vol Ovf.aKeep[1].Dur Ovf.Now.Vol Ovf.Now.Dur Ovf.Now.Start Ovf.Now.End_ Ovf.aLog[2].Vol Ovf.aLog[2].Dur Ovf.aLog[2].Start Ovf.fbOff.ET
TotM3.Total TotM3.Today TotM3.Prev TotM3.aKeep[1] TotKwh.Total TotIn.Today TotCost.Total TotDear.Total
LIT.rF LIT.Pv LIT.fbHH.ET LIC.rI LIC.Out LIC.OpOut LIC.Sp LIC.rXOld LIC.PvUsed
P1.rRef P1.rDrvNo P1.rManOk P1.Cmd.Spd P1.Pwr P1.CurRel P1.RunHrs P1.rIBase P1.rTgt P1.Seq.rTime P1.fbCap.Base P1.fbCap.IBase P1.fbCap.rBaseK P1.fbCap.aQ[1] P1.fbCap.aQ[10] P1.fbCap.aI[3] P1.fbCap.Avg
P1.fbM3.Total P1.fbKwh.Today DsAge P1.fbTrips.aAge[1] P1.fbTrips.aAge[32] P1.fbStarts.aAge[2] P1.fbCycles.aAge[1] P1.fbThBack.ET P1.fbDry.ET P1.fbRetry.ET P1.fbRag.ET P1.fbRest.ET P1.fbRun.ET
P1.Drv.rSec P1.Drv.aAge[1] P1.Drv.fbNoOn.ET P2.fbRest.ET P2.fbStarts.aAge[1] P2.Drv.rSec""".split()
WELL = """Lvl VIn VOut VOvf rStormT rGenT rGap rFrz rSpd1 rStick aRagOld[1] aRagNow[2] aRevT[1] LvlForce Rag2 Par.K Par.A Par.QBase stPar.H0""".split()


def test_R3_A4d(p):
    """no number into everything that a station remembers, while pump 1 holds the level at its own speed: nothing stops, starts or jumps"""
    b = Bench(p, "A4d", "RIGS.R3", 12.0, InflowFix=27.0, Lvl=1.19)
    b.run(3600)
    g = [b.get("S.Phase"), b.get("S.NRun"), b.get("S.SpdReq")]
    b.check("before: one pump on level control, between its lowest speed and 100 %", "2, 1, 84 to 99", g, g[:2] == [2, 1] and b.get("S.NMin") < g[2] < 99)
    n0, spd, wrong = b.get("S.NStart"), g[2], []
    for n in MEM:
        for v in (NAN, INF, -INF, 3.0e38):
            b.put("S." + n, v)
            b.run(3 if n.startswith(("Inflow.aL", "Inflow.aF")) else 1)     # the row of samples is looked at with each new one, every 2 s
            x, s, q = b.get("S." + n), b.get("S.P1.Cmd.Spd"), [b.get("S.NRun"), b.get("S.NStart"), b.get("S.P1.Running")]
            if not abs(x) < 1.2e12 or not abs(s - spd) < 3 or q != [1, n0, True]:
                wrong.append([n, str(v), x, s, q])
            spd = s if abs(s) <= 100 else spd
    b.notes.append(f"{len(MEM)} variables, 4 kinds each")
    b.check("wrong: number that stayed, speed that jumped, pump that stopped or started", [], wrong, not wrong)
    b.run(1800)
    g = [b.get("S.NAvail"), [k + 1 for k, a in enumerate(b.get("S.aAlm")) if a]]
    b.check("half an hour later: pumps available, alarms", [3, []], g, g == [3, []])
    b.done()


def test_R3_A4dW(p):
    """the same into the memory of the plant model: the PLC runs on"""
    b = Bench(p, "A4dW", "RIGS.R3", 12.0, InflowFix=27.0, Lvl=1.19)
    b.run(600)
    wrong = []
    for n in WELL:
        for v in (NAN, INF, -INF, 3.0e38):
            b.put("W." + n, v)
            b.run(1)
            if not abs(b.get("W." + n)) < 1.2e12:
                wrong.append([n, str(v)])
    b.check("numbers that stayed", [], wrong, not wrong)
    b.run(7200)
    g = [b.get("W.Lvl"), b.get("S.NAvail")]
    b.check("two hours later: level, pumps available", "0.5 to 1.6 m, 3", g, 0.5 < g[0] < 1.6 and g[1] == 3)
    b.done()


def test_R6_G2(p):
    """what a thrown away number costs: the speed, the totals, the baseline, the volume of an overflow come back from where they were"""
    b = Bench(p, "G2", "RIGS.R6", 12.0, InflowFix=27.0, Lvl=1.19)
    b.run(3600)
    for n, v in (("P1.fbCap.Base", 33.0), ("P1.fbCap.N", 20), ("TotM3.Prev", 777.0), ("P1.fbM3.Total", 5000.0)):
        b.put("S." + n, v)
    b.run(2)
    for v in (NAN, INF, 3.0e38):
        for n, tol in (("P1.rRef", 2.0), ("TotM3.Total", 0.2), ("TotM3.Today", 0.2), ("TotM3.Prev", 0.01), ("P1.fbM3.Total", 0.2), ("P1.fbCap.Base", 0.01), ("LIC.Out", 2.0)):
            x = b.get("S." + n)
            b.put("S." + n, v)
            b.run(1)
            b.check(f"{v} in {n}", rnd(x), b.get("S." + n), near(b.get("S." + n), x, tol))
    b.put("S.FlushAcc", NAN)
    b.run(1)
    b.check("NaN in the hours since the flush: due with the next start", 6.0, b.get("S.FlushAcc"), near(b.get("S.FlushAcc"), 6.0, 0.01))
    b.put("S.LIC.OpSp", 1.05)
    b.run(1)
    for v in (NAN, INF, 3.0e38):
        b.put("S.LIC.OpSp", v)
        b.run(1)
        b.check(f"{v} in the operator's level set value: his own stays, alarm 37", [1.05, True], [b.get("S.LIC.OpSp"), b.get("S.aAlm")[36]], near(b.get("S.LIC.OpSp"), 1.05, 0.001) and b.get("S.aAlm")[36])
        b.put("S.rSpOwn", v)
        b.run(1)
        b.check(f"{v} in its copy for the tariff", 1.05, b.get("S.rSpOwn"), near(b.get("S.rSpOwn"), 1.05, 0.001))
    b.put("S.P1.MaxStarts", 2)
    for k in (1, 2):
        b.put(f"S.P1.fbStarts.aAge[{k}]", 300.0 * k)
    b.run(1)
    b.check("start limit reached", True, b.get("S.P1.StartLim"), b.get("S.P1.StartLim"))
    for k in (2, 1):
        b.put(f"S.P1.fbStarts.aAge[{k}]", NAN)
        b.run(1)
        b.check(f"NaN in start {k} of the history: still reached", True, b.get("S.P1.StartLim"), b.get("S.P1.StartLim"))
    b.well("LvlForce", 2.8)
    b.run(300)
    for v in (NAN, INF, 3.0e38):
        x = b.get("S.Ovf.Now.Vol")
        b.put("S.Ovf.Now.Vol", v)
        b.run(1)
        b.check(f"{v} in the volume of the overflow", rnd(x), b.get("S.Ovf.Now.Vol"), x > 10 and near(b.get("S.Ovf.Now.Vol"), x, 1.5))
        x = b.get("S.Ovf.Now.Start")
        b.put("S.Ovf.Now.Start", v)
        b.run(1)
        b.check(f"{v} in its start", rnd(x), b.get("S.Ovf.Now.Start"), x == b.get("S.Ovf.Now.Start"))
    b.well("LvlForce", -1.0)
    b.until(lambda: b.get("S.Ovf.N") == 1, 7200, 30)
    old = [b.get("S.Ovf.aLog[1]." + n) for n in ("Start", "End_", "Dur", "Vol")]
    for v in (NAN, INF, 3.0e38):
        for n in ("Start", "End_", "Dur", "Vol"):
            b.put("S.Ovf.aLog[1]." + n, v)
        b.run(1)
        x = [b.get("S.Ovf.aLog[1]." + n) for n in ("Start", "End_", "Dur", "Vol")]
        b.check(f"{v} in the four numbers of the logged overflow", rnd(old), x, x == old and old[3] > 10)
    b.done()


def test_R6_G4(p):
    """a signal or a set value that was replaced shows: alarm 37 for a minute, for a signal as long as it lasts"""
    b = Bench(p, "G4", "RIGS.R6", 12.0, InflowFix=17.0, Lvl=1.0)
    b.run(120)
    a = lambda: b.get("S.aAlm")[36]
    b.check("before", False, a(), not a())
    for n in ("Set_.LStart1", "P1.OpSpd", "Par.Area"):
        b.put("S." + n, NAN)
        b.run(1)
        x = a()
        b.run(63)
        b.check(f"NaN in {n}: alarm, a minute later", [True, False], [x, a()], x and not a())
    b.well("XNan", NAN)
    for k, what in ((2, "pressure"), (4, "current"), (5, "speed"), (6, "power")):
        b.well("NanAt", k)
        b.run(200)
        x = a()
        b.well("NanAt", 0)
        b.run(63)
        b.check(f"{what} no number for 200 s: alarm, a minute after it", [True, False], [x, a()], x and not a())
    b.done()


def test_R1_X13(p):
    """from Man to Auto above the start level: the place must not be kept for a pump that rests"""
    b = Bench(p, "X13", "RIGS.R1", 12.0, LvlForce=1.3)
    for i in (2, 3):
        b.put(f"S.P{i}.OpMode", 0)
    b.put("S.P1.OpMode", 1)
    b.run(2)
    b.put("S.P1.OpStart", True)
    b.run(200)
    b.put("S.P1.OpMode", 2)
    b.run(12)
    b.put("S.P2.OpMode", 2)
    b.run(15)
    b.check("pump 2, set to Auto after it, runs", True, b.get("S.P2.Running"), b.get("S.P2.Running"))
    b.done()


def test_R1_X14(p):
    """the wire of the low float breaks: nothing can pump, and that is a call-out"""
    b = Bench(p, "X14", "RIGS.R1", 12.0, LvlForce=1.0)
    b.run(60)
    b.well("LoStuck", True)
    t = b.until(lambda: b.get("S.aAlm")[3], 60, 1)
    b.check("alarm: no pump available", "<= 10 s", t, t is not None and t <= 10)
    b.done()


def test_R1_X15(p):
    """a pump-down after one that ended on the pump's current: the old verdict must not end it"""
    b = Bench(p, "X15", "RIGS.R1", 12.0, InflowFix=2.0, Lvl=0.8)
    for i in (1, 2):
        b.put(f"S.P{i}.OpMode", 0)
    b.run(5)
    for n, v in (("xOld", True), ("ET", 5.0), ("Q", True)):
        b.put("S.fbPdCur." + n, v)
    b.put("S.OpPdNow", True)
    b.run(240)
    g = [b.get("S.Pd.nEnd"), b.get("S.LPdLast")]
    b.check("it ends at its level", "1, 0.35 +- 0.03 m", g, g[0] == 1 and near(g[1], 0.35, 0.03))
    b.done()


# --------------------------------------------------------------------------- faults that were found in the same station on another controller
def again(p, old, *a, **k):
    """a fresh cold start that keeps the checks so far"""
    b = Bench(p, *a, **k)
    if old:
        b.checks, b.notes = old.checks, old.notes
    return b


def test_R4_Y2(p):
    """two faults at once: the high float hangs and the transmitter is dead"""
    b = Bench(p, "Y2", "RIGS.R4", 12.0, InflowFix=20.0, HiStuck=True, LtLow=True)
    b.run(4 * 3600)
    n = [b.get(f"S.P{i}.StartsHr") for i in (1, 2, 3)]
    b.check("4 h: highest level, overflow", "< 2.60 m, 0 m3", [b.get("Rec.LMax"), b.get("W.VOvf")], b.get("Rec.LMax") < 2.6 and b.get("W.VOvf") < 0.1)
    b.check("starts in the last hour", "<= 10 each", n, max(n) <= 10)
    b = again(p, b, "Y2", "RIGS.R4", 12.0, InflowFix=20.0, HiStuck=True)
    b.run(3 * 3600)
    b.well("LtLow", True)
    b.put("Rec.LMax", 0.0)
    b.run(2 * 3600)
    b.check("the transmitter dies 3 h later: highest level", "< 2.60 m", b.get("Rec.LMax"), b.get("Rec.LMax") < 2.6)
    b = again(p, b, "Y2", "RIGS.R4", 12.0, InflowFix=60.0, LtLow=True, Lvl=2.35)
    b.run(120)
    for _ in range(2):
        b.well("LoStuck", True)
        b.run(1)
        b.well("LoStuck", False)
        b.run(100)
    t = b.until(lambda: b.get("S.NRun") >= 1, 900, 1)
    b.check("storm, dead transmitter, the wire of the low float flickers twice: a pump runs again", "<= 360 s", t, t is not None and t <= 360)
    b.done()


def test_R4_Y4(p):
    """the meter fails while the level stands still, because the inflow is what the pumps give: a fault of the meter, not of the transmitter"""
    b = None
    for what, sw in (("no number", ("NanAt", 1)), ("reads 0", ("FlowZero", True))):
        b = again(p, b, "Y4", "RIGS.R4", 12.0, InflowFix=35.2, Lvl=1.19)
        b.well("XNan", NAN)
        b.run(4 * 3600)
        b.well("InflowFix", b.get("W.QOut"))
        b.run(300)
        b.put("Rec.LMin", 99.0)
        b.put("Rec.LMax", 0.0)
        b.run(600)
        d = b.get("Rec.LMax") - b.get("Rec.LMin")
        t0 = b.t
        b.well(*sw)
        b.run(1800)
        g = [b.get("S.Chk.Code"), len(b.edges("LtFault", since=t0)), b.get("S.aAlm")[35]]
        b.check(f"meter {what}, 30 min, level within {1000 * d:.1f} mm before: code of the transmitter, its faults, alarm of the meter", [0, 0, True], g, d < 0.005 and g == [0, 0, True])
        g = [sum(b.get(f"S.P{i}.RagTot") for i in (1, 2, 3)), any(b.get(f"S.P{i}.Blocked") for i in (1, 2, 3))]
        b.check(f"meter {what}: cleaning cycles, a blocked pump", [0, False], g, g == [0, False])
        b.well("NanAt", 0)
        b.well("FlowZero", False)
        b.run(1800)
        g = [b.get("S.Chk.Code"), b.get("S.aAlm")[35]]
        b.check("the meter is back, half an hour later: code of the transmitter, alarm of the meter", [0, False], g, g == [0, False])
    b.done()


def most(b, since):
    g = b.log()
    g = [x for x in g if x[0] < since][-1:] + [x for x in g if x[0] >= since]
    return max(sum(f"R{n}" in x[2] for n in (1, 2, 3)) for x in g)


def test_R5_Y5(p):
    """the pump limit of the generator"""
    b = Bench(p, "Y5", "RIGS.R5", 12.0, LvlForce=1.3, MainsFail=True)
    b.until(lambda: b.get("S.NRun") == 1, 900, 1)
    b.run(15)
    t0 = b.t
    b.well("LtLow", True)
    b.run(3)
    b.well("LtLow", False)
    b.run(100)
    b.check("limit 1, 3 s glitch of the transmitter just after a start: running at most", 1, most(b, t0), most(b, t0) == 1)
    b = again(p, b, "Y5", "RIGS.R5", 12.0, LvlForce=1.3, MainsFail=True)
    b.until(lambda: b.get("S.NRun") == 1, 900, 1)
    b.run(10)
    t0 = b.t
    b.well("LvlForce", 0.5)
    b.run(8)
    b.well("LvlForce", 1.3)
    b.run(60)
    b.check("limit 1, level down and up inside the minimum run: running at most", 1, most(b, t0), most(b, t0) == 1)
    out = []
    for k in range(4):
        b = again(p, b, "Y5", "RIGS.R5", 12.0, LvlForce=1.0, MainsFail=True)
        b.put("S.Par.GenMax", 2)
        b.until(lambda: b.get("S.Pwr.nStep") == 4, 900, 5)
        t0 = b.t
        b.put("S.P1.OpMode", 1)
        b.put("S.P2.OpMode", 1)
        b.run(2)
        b.put("S.P1.OpStart", True)
        b.run(30)
        b.well("LvlForce", 1.4)
        if k:
            b.run(k)
        b.put("S.P2.OpStart", True)
        b.run(60)
        out.append(most(b, t0))
    b.check("limit 2, one pump in Man, a second start by hand 0 to 3 s after the start level: running at most", [2] * 4, out, out == [2] * 4)
    b = again(p, b, "Y5", "RIGS.R5", 12.0, LvlForce=1.0, MainsFail=True)
    b.until(lambda: b.get("S.Pwr.nStep") == 4, 900, 5)
    t0 = b.t
    for i in (1, 2, 3):
        b.put(f"S.P{i}.OpMode", 1)
    b.run(2)
    for i in (1, 2, 3):
        b.put(f"S.P{i}.OpStart", True)
    b.run(20)
    b.check("limit 1, three starts by hand in one moment: running at most", 1, most(b, t0), most(b, t0) == 1)
    b.done()


def test_R5_Y6(p):
    """a running feedback hangs on the generator (one pump allowed): the others go on, and the way back to the mains too"""
    b = Bench(p, "Y6", "RIGS.R5", 12.0, InflowFix=20.0, MainsFail=True)
    b.until(lambda: b.get("S.NRun") == 1, 3600, 1)
    b.run(20)
    n = next(i for i in (1, 2, 3) if b.get(f"S.P{i}.Running"))
    b.well(f"FbStick{n}", True)
    b.run(5)
    b.well("MainsFail", False)
    t = b.until(lambda: b.get("S.Pwr.nStep") == 0, 1800, 5)
    b.check("back on the mains", "<= 1800 s", t, t is not None)
    b.run(3 * 3600)
    b.check("overflow in 3 h", "0 m3", b.get("W.VOvf"), b.get("W.VOvf") < 0.1)
    b.done()


def test_R5_Y17(p):
    """a welded contactor on the generator with one place: that pump really runs, no second one may start"""
    b = Bench(p, "Y17", "RIGS.R5", 12.0, InflowFix=20.0, MainsFail=True)
    for i in (1, 2):
        b.put(f"S.P{i}.OpMode", 0)
    b.until(lambda: b.get("S.P3.Running"), 3600, 1)
    b.run(20)
    for i in (1, 2):
        b.put(f"S.P{i}.OpMode", 2)
    b.well("Weld3", True)
    t0 = b.t
    b.well("LvlForce", 0.55)                 # its command goes, the pump does not
    b.run(150)
    b.well("LvlForce", 1.3)
    b.run(600)
    b.check("the level is up again: running at most, fault code of the welded one", [1, 2], [most(b, t0), b.get("S.P3.FaultCode")], most(b, t0) == 1 and b.get("S.P3.FaultCode") == 2)
    b.done()


def test_R5_Y20(p):
    """one write into an output of a sequence chart: two passes later it is right again, in every step where the chart stands still"""
    b = Bench(p, "Y20", "RIGS.R5", 12.0, InflowFix=8.0, Lvl=1.0)
    b.run(60)

    def hit(where, rows):
        for n, bad, right in rows:
            b.put("S." + n, bad)
            b.run(2)
            g = b.get("S." + n)
            b.check(f"{where}: {bad} into {n}", right, g, g == right)
    hit("mains, no cleaning", (("Pwr.nAllow", 0, 3), ("Pwr.nStep", 1, 0), ("Pwr.xGen", True, False), ("P1.Seq.xBusy", True, False), ("P1.Seq.nStep", 1, 0), ("Pd.nStep", 3, 0)))
    b.put("S.P1.rDrvNo", -31.0)              # just outside its range: it would swallow a fault of the drive for longer than the drive needs to start
    b.run(2)
    b.check("-31 s into the time without the ready contact", 0, b.get("S.P1.rDrvNo"), b.get("S.P1.rDrvNo") == 0)
    b.well("MainsFail", True)
    b.until(lambda: b.get("S.Pwr.nStep") == 4, 900, 5)
    hit("on the generator, one place", (("Pwr.nAllow", 3, 1), ("Pwr.nAllow", 0, 1), ("Pwr.nStep", 0, 4), ("Pwr.xGen", False, True)))
    b.done()


def test_R5_Y12(p):
    """the same while the mains stay off; that pump also in Off, in Man, and with its thermal contact open"""
    b = None
    for how in ("Auto", "Off", "Man", "thermal contact"):
        b = again(p, b, "Y12", "RIGS.R5", 12.0, InflowFix=20.0, MainsFail=True)
        b.until(lambda: b.get("S.NRun") == 1, 3600, 1)
        b.run(20)
        n = next(i for i in (1, 2, 3) if b.get(f"S.P{i}.Running"))
        b.well(f"FbStick{n}", True)
        if how == "thermal contact":
            b.well(f"Trip{n}", True)
        b.run(900)
        if how in ("Off", "Man"):
            b.put(f"S.P{n}.OpMode", 0 if how == "Off" else 1)
        b.run(3 * 3600)
        g = [b.get("Rec.LMax"), b.get("W.VOvf"), [b.get(f"S.P{i}.Blocked") for i in (1, 2, 3)]]
        b.check(f"pump with the hanging feedback in {how}, 3 h: highest level, overflow, blocked", "< 2.40 m, 0 m3, none", g, g[0] < 2.4 and g[1] < 0.1 and not any(g[2]))
    b.done()


def test_R6_Y7(p):
    """no number into the set values of the library blocks inside the station: it goes on pumping"""
    names = """LIT.FiltT LIT.BadDly LIT.LimH LIT.LimL LIT.Hyst LIT.DlyHL LIT.DlyHHLL LIT.SubstVal LIT.RawLo LIT.RawHi LIT.EuLo LIT.EuHi LIC.Td LIC.Ti LIC.Kp LIC.SpRate LIC.SafeOut LIC.DevDly LIC.DevLim
LIC.OutLo LIC.OutHi LIC.PvLo LIC.PvHi LIC.SpExt LIC.TrkVal P1.Drv.FbTime P1.Drv.FbLoss P1.Drv.StartWin P1.Drv.MaintHrs P1.Drv.TS LIT.TS LIC.TS P1.NMin P1.QNom Tm.TS""".split()
    b = Bench(p, "Y7", "RIGS.R6", 12.0, InflowFix=20.0, Lvl=1.19)
    b.run(900)
    wrong = []
    for n in names:
        for v in (NAN, INF, -INF, 3.0e38):
            b.put("S." + n, v)
            try:
                b.run(5)
            except Fail:
                raise Fail(f"{n} = {v} stopped the PLC")
            g = [b.get("S." + x) for x in (n, "Lvl", "SpdReq", "Inflow.QIn", "P1.Cmd.Spd", "TotM3.Total", "P1.RunHrs")]
            if not all(abs(x) < 1e12 for x in g):
                wrong.append([n, str(v), g])
    b.check(f"{len(names)} set values, 4 kinds each: a number that stayed spoiled", [], wrong, not wrong)
    b.put("S.LIT.FiltT", -1.0)               # the filter of the inflow divides by it
    b.run(3600)
    g = [b.get("Rec.LMax"), b.get("S.NAvail")]
    b.check("an hour later: highest level, pumps available", "< 1.60 m, 3", g, g[0] < 1.6 and g[1] == 3)
    b.done()


def test_R6_Y8(p):
    """the drives lose their ready contact with the voltage, and get it back some seconds after it: no fault, no call-out, no reset"""
    def begin():
        b = Bench(p, "Y8", "RIGS.R6", 12.0, InflowFix=20.0)
        b.until(lambda: b.get("S.NRun") == 1, 1200, 1)
        b.run(20)
        return b, next(i for i in (1, 2, 3) if b.get(f"S.P{i}.Running"))

    def ready(b, on, which=(1, 2, 3)):
        for i in which:
            b.well(f"DrvNo{i}", not on)
    ck = []
    for name, dip, late, early in (("dip 1 s, ready 5 s later", 1, 5, 0), ("dip 2 s, ready 10 s later", 2, 10, 0), ("contacts gone 1 s before the voltage, 60 s without, ready 20 s later", 60, 20, 1), ("300 s without, ready at once", 300, 0, 0)):
        b, n = begin()
        ready(b, False)
        if early:
            b.run(early)
        b.well("SupplyOff", True)
        b.run(dip)
        b.well("SupplyOff", False)
        if late:
            b.run(late)
        ready(b, True)
        t = b.until(lambda: b.get("S.NRun") >= 1, 900, 5)
        g = [t, seen(b, 4, 12, 20, 28), [b.get(f"S.P{i}.FaultCode") for i in (1, 2, 3)]]
        ck.append((name + ": a pump runs again, alarms 4, 12, 20, 28, fault codes", "<= 900 s, none, 0", g, t is not None and not g[1] and g[2] == [0, 0, 0]))
    b, n = begin()
    t0 = b.t
    ready(b, False, (n,))
    b.run(5)
    g = [b.get(f"S.P{n}.Avail"), b.get(f"S.P{n}.Fault")]
    ck.append(("5 s not ready: that pump available, its fault", [False, False], g, g == [False, False]))
    b.run(120)
    a = b.edges(f"F{n}", since=t0)
    s = [x for x in b.starts(since=t0) if x[2] != n]
    g = [a[0][0] - t0 if a else None, b.get("S.aAlm")[3 + n * 8], s[0][0] - t0 if s else None]
    ck.append(("a real fault of the drive: fault after, alarm, another pump after", "<= 20 s, True, <= 120 s", g, bool(a and s) and g[0] <= 20 and g[1] and g[2] <= 120))
    ready(b, True)
    t = b.until(lambda: not b.get(f"S.P{n}.Fault"), 600, 5)
    ck.append(("the contact is back: the fault goes", "<= 200 s", t, t is not None and t <= 200))
    b, n = begin()
    for _ in range(30):
        ready(b, False, (1,))
        b.run(10)
        ready(b, True, (1,))
        b.run(50)
    ck.append(("contact gone for 10 s in every minute, 30 min: reported", [12], seen(b, 12), seen(b, 12) == [12]))
    b = Bench(p, "Y8", "RIGS.R6", 12.0, LvlForce=1.9)
    b.until(lambda: b.get("S.NRun") == 3, 600, 5)
    b.run(20)
    b.well("Dip", True)
    b.run(4)
    b.well("Dip", False)
    b.run(300)
    g = [b.get("S.NRun"), seen(b, 4, 12, 20, 28), [b.get(f"S.P{i}.FaultCode") for i in (1, 2, 3)]]
    ck.append(("three pumps lose their feedback for 4 s and no signal tells of the voltage: 300 s later pumps, alarms, fault codes", [3, [], [0, 0, 0]], g, g == [3, [], [0, 0, 0]]))
    b, n = begin()
    b.well("Dip", True)
    b.run(6)
    b.well("Dip", False)
    b.run(60)
    g = [b.get(f"S.P{n}.FaultCode"), sum(b.get(f"S.P{i}.Running") for i in (1, 2, 3) if i != n)]
    ck.append(("one pump alone loses it: its own fault, another one runs", [3, 1], g, g == [3, 1]))
    for c in ck:
        b.check(*c)
    b.done()


def test_R6_Y9(p):
    """the totals still count after years"""
    b = Bench(p, "Y9", "RIGS.R6", 12.0, InflowFix=34.0, Lvl=1.19)
    for i in (2, 3):
        b.put(f"S.P{i}.OpMode", 0)
    b.run(100)
    for n, v in (("P1.Drv.rSec", 30000 * 3600.0), ("P1.fbM3.Total", 4.0e6), ("P1.fbKwh.Total", 6.0e5), ("TotM3.Total", 1.0e7)):
        b.put("S." + n, v)
        if ".fb" in n or n.startswith("Tot"):
            b.put("S." + n.rsplit(".", 1)[0] + ".aKeep[1]", v)
    x = [b.get("S." + n) for n in ("P1.Drv.rSec", "P1.fbM3.Total", "P1.fbKwh.Total", "TotM3.Total", "TotM3.Today")]
    b.run(3600)
    y = [b.get("S." + n) for n in ("P1.Drv.rSec", "P1.fbM3.Total", "P1.fbKwh.Total", "TotM3.Total", "TotM3.Today")]
    d = [v - u for u, v in zip(x, y)]
    d[0] /= 3600.0
    b.check("one hour more at 30 000 h, 4 000 000 m3, 600 000 kWh: hours, m3, kWh, m3 of the station, today", "1.00, > 60, > 8, the same m3 twice", d, near(d[0], 1, 0.02) and d[1] > 60 and d[2] > 8 and near(d[3], d[4], 0.01) and near(d[1], d[4], 0.5))
    b.done()


def test_R1_Y10(p):
    """a low float that never comes down, and one that is always down"""
    b = Bench(p, "Y10", "RIGS.R1", 12.0, InflowFix=5.0, Lvl=2.35, LoHigh=True)
    b.run(3 * 3600)
    g = [b.get("Rec.LMin"), [b.get(f"S.P{i}.DryCnt") for i in (1, 2, 3)], seen(b, 15, 19, 23, 27, 31, 35)]
    b.check("after a high float: lowest level, dry runs, their alarms", ">= 0.50 m, none, none", g, g[0] >= 0.5 and g[1] == [0, 0, 0] and not g[2])
    b = again(p, b, "Y10", "RIGS.R1", 12.0, InflowFix=5.0, Lvl=2.25, LoHigh=True, LtLow=True)
    b.run(2400)                              # one emptying; the well fills again in 50 min
    g = [len(b.starts()) > 0, sum(b.get(f"S.P{i}.DryStop") or b.get(f"S.P{i}.DryCnt") > 0 for i in (1, 2, 3))]
    b.check("the same with a dead transmitter, one emptying: it pumped, pumps that ran dry", "True, at most 2 (those that ran together)", g, g[0] and g[1] <= 2)
    b = again(p, b, "Y10", "RIGS.R1", 12.0, InflowFix=4.0, LtLow=True, LoStuck=True)
    t = b.until(lambda: b.get("S.aAlm")[3], 3 * 3600, 30)
    b.check("dead transmitter and broken wire of the low float: call-out, before the high float", "<= 35 min, float False", [t, b.get("S.F.HiFloat")], t is not None and t <= 2100 and not b.get("S.F.HiFloat"))
    b = again(p, b, "Y10", "RIGS.R1", 0.0, InflowFix=2.0, LtLow=True)
    b.run(6 * 3600)
    b.check("dead transmitter, good floats, 6 h at 2 l/s: alarm 4", [], seen(b, 4), not seen(b, 4))
    b.done()


def test_R3_Y15(p):
    """a transmitter that is dead while the pumps run and comes back at the same reading is believed again"""
    b = Bench(p, "Y15", "RIGS.R3", 12.0, InflowFix=20.0)
    b.run(1800)
    b.well("LvlForce", 1.0)                  # the reading stands still while pumps run
    b.run(60)
    b.well("LtLow", True)
    b.run(60)
    b.well("HiStuck", True)
    b.run(3600)
    n = b.get("S.NRun")
    b.well("HiStuck", False)
    b.well("LvlForce", -1.0)
    b.well("InflowFix", 0.0)
    b.well("Lvl", 1.0)
    b.well("LtLow", False)
    b.run(1800)
    g = [n >= 1, b.get("S.Chk.Code"), [k + 1 for k, a in enumerate(b.get("S.aAlm")) if a]]
    b.check("pumps ran meanwhile; half an hour later: code of the transmitter, alarms", [True, 0, []], g, g == [True, 0, []])
    b.done()


def test_R3_Y16(p):
    """what ends in an array index, written by a client: the PLC runs on. Loop variables and the like are VAR_TEMP: no client reaches them"""
    b = Bench(p, "Y16", "RIGS.R3", 12.0, InflowFix=20.0, Lvl=1.19)
    b.run(900)
    ints = """Inflow.nNew Inflow.n nDuty nDutyOld Lead nSeq nLvl nOn P1.MaxStarts P1.fbCap.N P1.Drv.MaxStarts Cap.P Cap.Stb Ovf.N Pd.nStep Pwr.nAllow Pwr.nStep P1.Seq.nStep Par.GenMax""".split()
    for n in ints:
        for v in (-32768, -7, 32767):
            b.put("S." + n, v)
            try:
                b.run(5)
            except Fail:
                raise Fail(f"{n} = {v} stopped the PLC")
        if n == "Par.GenMax":                # data of the station, not memory: the write counts
            b.put("S." + n, 1)
    for v in (NAN, INF, -INF, 3.0e38, -5.0e6):   # the hour of the clock is an index into the day's inflow and the prices
        p.c.write_by_name("RIGS.R3.Clock.Tm.Clk", v)
        b.run(5)
    b.put("Rec.N", -5)
    b.run(30)
    b.put("S.P1.MaxStarts", 10)
    b.put("S.P1.OpReset", True)
    b.run(3600)
    g = [b.get("Rec.LMax"), b.get("S.NAvail"), p.get("RIGS.R3.Clock.Tm.Clk")]
    b.check(f"{len(ints)} whole numbers and the clock; an hour later: highest level, pumps available, clock", "< 1.60 m, 3, a time of the day", g, g[0] < 1.6 and g[1] == 3 and 0 <= g[2] <= 86400)
    b.done()


def test_R2_Y13(p):
    """hours after a storm a glitch of the transmitter must not start the float backup"""
    b = Bench(p, "Y13", "RIGS.R2", 12.0, InflowFix=5.0, Lvl=2.35)
    b.run(3 * 3600)
    g = [b.get("S.Bk.Act"), b.get("S.Bk.Cnt"), b.get("S.Bk.xSecond"), b.get("S.Bk.xLow")]
    b.check("3 h later: backup, its pumps, second step, low float seen", [False, 0, False, False], g, g == [False, 0, False, False])
    b.well("LvlForce", 1.0)
    b.run(200)
    t0 = b.t
    b.well("LtLow", True)
    b.run(1)
    b.well("LtLow", False)
    b.run(120)
    g = [len(b.edges("Bk", since=t0)), len(b.starts(since=t0))]
    b.check("glitch of 1 s: backups, starts", [0, 0], g, g == [0, 0])
    b.done()


def test_R2_Y14(p):
    """the low float takes back every request in the same pass: a wave that lifts it again starts nothing"""
    b = Bench(p, "Y14", "RIGS.R2", 12.0, InflowFix=20.0, HiStuck=True, LtLow=True)
    wrong = []
    for k in range(6):
        t = b.until(lambda: b.get("S.NRun") >= 1, 3600, 5), b.until(lambda: not b.get("S.F.LoFloat"), 3600, 1)
        b.run(1)
        g = b.p.get(b.path("S.aOn")), b.get("S.NRun")
        t0 = b.t
        b.run(150)
        s = b.starts(since=t0)
        if None in t or any(g[0]) or g[1] or s:
            wrong.append([k, t, g, s])
    b.check("six low floats: a request that stayed, a pump that ran, a start within 150 s", [], wrong, not wrong)
    b.done()


# ---------------------------------------------------------------------------------------------------------- the chain
def test_N_N1(p):
    b = Bench(p, "N1", "MAIN", 12.0)
    b.run(5400)
    t0 = b.t
    b.put("Tlm.Link", False)
    stale = b.until(lambda: b.get("Tlm.Stale"), 400, 5)
    b.check("overview marks the data stale, with its alarm", "120 to 185 s", stale, stale is not None and 115 <= stale <= 185)
    b.run(1800 - (b.t - t0))
    x = [s for s in b.starts(since=t0)], [e for n in (1, 2, 3) for e in b.edges(f"R{n}", False, since=t0)]
    b.check("station 1 went on, starts", ">= 1, at 1.20 +- 0.02 m", [s[1] for s in x[0]], len(x[0]) >= 1 and all(near(s[1], 1.2, 0.02) for s in x[0]))
    b.check("and stops", ">= 1, at 0.60 +- 0.02 m", [e[1] for e in x[1]], len(x[1]) >= 1 and all(near(e[1], 0.6, 0.02) for e in x[1]))
    b.put("Tlm.Link", True)
    back = b.until(lambda: not b.get("Tlm.Stale") and near(b.get("Tlm.Rx.Lvl"), b.get("S.LIT.Pv"), 0.05), 100, 1)
    b.check("values are back", "<= 60 s", back, back is not None and back <= 60)
    b.done()


def test_N_N2(p):
    b = Bench(p, "N2", "MAIN", 12.0)
    b.run(600)
    t0 = b.t
    b.well("LvlForce", 2.2, 2)
    b.until(lambda: b.get("S.Hold"), 200, 5)
    h = b.edges("Hold", since=t0)
    b.check("station 1 holds after station 2 is full", "30 s alarm delay + 60 s", h[0][0] - t0 if h else None, bool(h) and h[0][0] - t0 <= 91)
    b.until(lambda: b.get("S.NRun") == 0, 3600, 10)
    t1 = b.t
    b.until(lambda: b.starts(since=t1), 7200, 20)
    s = b.starts(since=t1)
    b.check("its duty pump starts at the higher level", "1.80 +- 0.02 m", s[0][1] if s else None, bool(s) and near(s[0][1], 1.8, 0.02))
    b.run(150)
    b.check("at the lowest speed, one pump", [round(b.get("S.NMin"), 2), 1], [b.get("S.SpdReq"), b.get("S.NRun")],
            (near(b.get("S.SpdReq"), b.get("S.NMin"), 0.1) or b.get("S.Phase") == 0) and b.get("S.NRun") == 1)
    b.well("InflowFix", 45.0)
    b.until(lambda: b.get("S.HoldOvr"), 7200, 10)
    b.run(120)
    b.check("above its own 2.10 m it pumps as usual", "no hold, >= 2 pumps", [b.get("S.Hold"), b.get("S.NRun")], not b.get("S.Hold") and b.get("S.NRun") >= 2)
    b.done()


def test_N_N3(p):
    b = Bench(p, "N3", "MAIN", 0.0)
    v0 = [b.get("W.Lvl", i) * a for i, a in ((1, 7.5), (2, 12.0), (3, 12.0))]
    b.run(7200)
    b.well("StormOn", True)
    b.run(86400 - 7200 - 1)
    for i, a in ((1, 7.5), (2, 12.0), (3, 12.0)):
        q, m, dv = b.get("W.VIn", i), b.get("S.TotM3.Today", i), b.get("W.Lvl", i) * a - v0[i - 1]
        ov = sum(b.p.get(b.path(f"S.Ovf.aLog[{k}].Vol", i)) for k in (1, 2, 3))
        if i > 1:
            b.check(f"station {i}: no overflow", 0.0, b.get("W.VOvf", i), b.get("W.VOvf", i) == 0.0)
        b.check(f"station {i}: metered + logged overflow + change in the well", f"{q:.1f} m3 +- 5 %", m + ov + dv, near(m + ov + dv, q, 0.05 * q))
    for i in (1, 2, 3):
        b.check(f"station {i}: false transmitter faults and dry runs in the storm", [0, 0], [len(b.edges("LtFault", st=i)), len(b.edges("Dry1", st=i))], not b.edges("LtFault", st=i) and not b.edges("Dry1", st=i))
    b.done()


def test_R4_Y18(p):
    """pump 2 pulls the voltage down each time it starts beside another one: it is kept out, the others pump on"""
    b = None
    for sig in (False, True):
        b = again(p, b, "Y18", "RIGS.R4", 12.0, InflowFix=40.0, Weak=2, WeakSig=sig)
        b.run(6 * 3600)
        n = len(b.starts())
        g = [b.get("W.VOvf"), [b.get(f"S.P{i}.FaultCode") for i in (1, 2, 3)], b.get("S.aAlm")[19], n]
        b.check(f"6 h at 40 l/s, the supply signal {'shows' if sig else 'does not show'} it: overflow, fault codes, alarm 20, starts", "< 10 m3, [0, 14, 0], True, < 60", g, g[0] < 10 and g[1] == [0, 14, 0] and g[2] and n < 60)
    b.well("Trip2", True)
    b.run(60)
    b.well("Trip2", False)
    b.run(1800)
    b.check("a thermal trip and its automatic reset leave it out", 14, b.get("S.P2.FaultCode"), b.get("S.P2.FaultCode") == 14)
    b.well("Weak", 0)
    b.put("S.P2.OpReset", True)
    t0 = b.t
    b.run(3600)
    b.check("after a reset it runs again", True, any(x[2] == 2 for x in b.starts(since=t0)), any(x[2] == 2 for x in b.starts(since=t0)))
    b = again(p, b, "Y18", "RIGS.R4", 12.0, LvlForce=1.9)
    for k in range(6):                       # dips of another cause: a minute after the last start
        b.until(lambda: b.get("S.NRun") == 3, 900, 5)
        b.run(60)
        b.well("Dip", True)
        b.run(3)
        b.well("Dip", False)
        b.run(60)
    t = b.until(lambda: b.get("S.NRun") == 3, 900, 5)
    g = [t, [b.get(f"S.P{i}.FaultCode") for i in (1, 2, 3)]]
    b.check("six dips a minute after the last start: all three run again, none kept out", "<= 900 s, 0", g, t is not None and g[1] == [0, 0, 0])
    for i in (1, 2, 3):
        b.put(f"S.P{i}.MaxStarts", 32)       # the start limit is not the question here
    for k in range(8):                       # a dip after every second start, whichever pump it was
        b.until(lambda: b.get("S.NRun") >= 2, 900, 1)
        b.run(3)
        b.well("Dip", True)
        b.run(3)
        b.well("Dip", False)
        b.run(20)
    b.until(lambda: b.get("S.NRun") >= 2, 900, 5)
    g = [sum(b.get(f"S.P{i}.FaultCode") > 0 for i in (1, 2, 3)), b.get("S.NRun")]
    b.check("a dip after the second start, eight times: pumps kept out, pumps that run", "at most 1, at least 2", g, g[0] <= 1 and g[1] >= 2)
    b.done()


def test_R5_Y19(p):
    """little current is not always a dry pump: a shut main; and a transmitter that is dead or frozen with a low float that never comes down"""
    b = Bench(p, "Y19", "RIGS.R5", 12.0, InflowFix=20.0, Lvl=2.32)
    k = b.get("W.Par.K")
    b.well("Par.K", 1000.0 * k)              # the valve in the main is all but shut
    b.run(3600)
    g = [[b.get(f"S.P{i}.DryCnt") for i in (1, 2, 3)], [b.get(f"S.P{i}.DryFlt") for i in (1, 2, 3)]]
    b.check("main shut for an hour, the high float lifted: dry runs that count, pumps locked", "none", g, g[0] == [0, 0, 0] and not any(g[1]))
    b.well("Par.K", k)
    t = b.until(lambda: b.get("W.Lvl") < 1.0, 7200, 30)
    b.check("the valve is open again: the well is emptied without a reset", "<= 7200 s", t, t is not None)
    b = again(p, b, "Y19", "RIGS.R5", 12.0, InflowFix=20.0, Lvl=1.19, MainsFail=True)
    n = b.until(lambda: b.get("S.NRun") == 1, 3600, 1) is not None and next(i for i in (1, 2, 3) if b.get(f"S.P{i}.Running"))
    b.well("Loose", n)
    b.well("Lvl", 2.32)
    b.run(3600)
    g = [b.get("W.VOvf"), b.get("W.Lvl"), b.get(f"S.P{n}.DryFlt")]
    b.check("generator with one place, full well, the impeller of the running pump comes off: overflow, level after an hour", "< 1 m3, < 2 m", g, g[0] < 1 and g[1] < 2)
    for name, sw in (("dead", dict(LtLow=True)), ("frozen", dict(LtFreeze=True))):
        for q in (8.0, 40.0):
            b = again(p, b, "Y19", "RIGS.R5", 12.0, InflowFix=q, LoHigh=True, Lvl=1.0)
            b.run(60)
            for s, v in sw.items():
                b.well(s, v)
            b.run(3 * 3600)
            b.well("InflowFix", 8.0)
            b.run(21 * 3600)
            g = [b.get("W.VOvf"), [b.get(f"S.P{i}.DryFlt") for i in (1, 2, 3)]]
            b.check(f"transmitter {name}, low float hangs lifted, {q:.0f} l/s for 3 h, then 8 l/s, a day in all: overflow, pumps locked", "< 1 m3, none", g, g[0] < 1 and not any(g[1]))
    b.done()


def leaves(p, root):
    """[(name, index offset, type)] of every number under a variable: the type descriptions of the running program, read over ADS"""
    import ctypes, struct, pyads
    size = struct.unpack("<6I", bytes(p.c.read(0xF00F, 0, ctypes.c_ubyte * 24)))
    raw = bytes(p.c.read(0xF00E, 0, ctypes.c_ubyte * size[3]))

    def entry(at):
        ln, _, _, _, sz, off, dt, fl, nn, nt, nc, dims, subs = struct.unpack_from("<8I5H", raw, at)
        q = at + 42
        name = raw[q:q + nn].decode("latin1"); q += nn + 1
        typ = raw[q:q + nt].decode("latin1"); q += nt + 1 + nc + 1
        dim = [struct.unpack_from("<2I", raw, q + 8 * i) for i in range(dims)]; q += 8 * dims
        sub = []
        for _ in range(subs):
            e = entry(q)
            sub.append(e); q += e["len"]
        return dict(len=ln, name=name, type=typ, size=sz, off=off, dim=dim, sub=sub)
    types, at = {}, 0
    while at < len(raw):
        e = entry(at)
        types[e["name"].upper()] = e; at += e["len"]
    out = []

    def walk(name, t, off, size, depth=0):
        u = t.upper()
        if u in ("INT", "DINT", "UINT", "UDINT", "SINT", "USINT", "BYTE", "REAL", "LREAL"):
            out.append((name, off, u)); return
        e = types.get(u)
        if not e or "POINTER" in u or "REFERENCE" in u or depth > 12:
            return
        if e["dim"]:
            n = 1
            for _, c in e["dim"]:
                n *= c
            step = e["size"] // n
            for i in sorted({0, 1, n // 2, n - 1} if n > 4 else set(range(n))):      # of a long row the ends and the middle
                walk(f"{name}[{i}]", e["type"], off + i * step, step, depth + 1)
        elif e["sub"]:
            for s in e["sub"]:
                walk(f"{name}.{s['name']}", s["type"], off + s["off"], s["size"], depth + 1)
        elif e["type"] and e["type"].upper() != u:
            walk(name, e["type"], off, size, depth + 1)
    s = p.c.get_symbol(root)
    walk(root, s.symbol_type if isinstance(s.symbol_type, str) else s.plc_type, 0, 0)
    return s, out


def everything(p, name, rig, roots, part=0, parts=1):
    """every number that a client can write, one by one, between two passes: no number, infinite, huge, negative, out of any row. The program runs on"""
    import ctypes, struct
    b = Bench(p, name, rig, 12.0, InflowFix=20.0)
    b.run(600)
    FMT = dict(INT="<h", DINT="<i", UINT="<H", UDINT="<I", SINT="<b", USINT="<B", BYTE="<B", REAL="<f", LREAL="<d")
    total, kinds, moved = 0, 0, 0
    for root in roots:
        s, rows = leaves(p, rig + "." + root)
        rows = rows[part::parts]             # shared out over the lanes, which run at the same time
        total += len(rows)
        for n, off, t in rows:
            f = FMT[t]; typ = ctypes.c_ubyte * struct.calcsize(f)
            vals = (NAN, INF, -1.0e9, 3.0e38, 0.0, -1.0) if t in ("REAL", "LREAL") else (0, 33, 127) if t in ("USINT", "BYTE", "SINT") else (0, 33, 32767) if t[0] == "U" else (-32768, -1, 0, 33, 32767)
            for v in vals:
                mt = p.get(rig + ".Clock.Tm.MT")
                old = bytes(p.c.read(s.index_group, s.index_offset + off, typ))
                p.c.write(s.index_group, s.index_offset + off, typ(*struct.pack(f, v)), typ)
                # written while the copy stands still, then two passes: a write in the middle of a pass comes after the guards, no program can catch that
                p.c.write_by_name(rig + ".Clock.RunTo", mt + 2.0)
                time.sleep(0.025)
                if p.c.read_state()[0] != 5:
                    raise Fail(f"{n} = {v} stopped the PLC ({kinds} writes before)")
                p.c.write(s.index_group, s.index_offset + off, typ(*old), typ)
                kinds += 1
    b.check(f"{total} numbers, {kinds} writes: the program runs, its clock goes on", "more than 200 numbers", total, total > 200)
    b = again(p, b, name, rig, 12.0, InflowFix=20.0)
    b.run(7200)
    g = [b.get("Rec.LMax"), b.get("S.NAvail")]
    b.check("after a cold start, 2 h: highest level, pumps available", "< 1.60 m, 3", g, g[0] < 1.6 and g[1] == 3)
    b.done()


def test_R3_F22(p):
    everything(p, "F22", "RIGS.R3", ["Sta"], 0, 5)


def test_R1_F22c(p):
    everything(p, "F22c", "RIGS.R1", ["Sta"], 1, 5)


def test_R2_F22d(p):
    everything(p, "F22d", "RIGS.R2", ["Sta"], 2, 5)


def test_R5_F22e(p):
    everything(p, "F22e", "RIGS.R5", ["Sta"], 3, 5)


def test_R6_F22f(p):
    everything(p, "F22f", "RIGS.R6", ["Sta"], 4, 5)


def test_R2_F22b(p):
    everything(p, "F22b", "RIGS.R2", ["Clock", "W", "Rec"])


def test_N_A4dC(p):
    """no number into the clock, the telemetry and the alarm list of the chain: they go on from where they were"""
    b = Bench(p, "A4dC", "MAIN", 12.0)
    b.run(3600)
    wrong = []
    for n, tol in (("Clock.Tm.MT", 2.0), ("Clock.Tm.Clk", 2.0), ("Clock.Tm.TS", 0.01), ("Clock.rAcc", 1e6), ("Clock.rMT", 2.0), ("Clock.rClk", 2.0), ("Clock.RunTo", 2.0), ("Clock.STEP", 1.0), ("Alm.aClk[1, 3]", 1e9),
                   ("Tlm2.Age", 1.1e9), ("Tlm2.Rx.Lvl", 0.5), ("Tlm2.Rx.Flow", 60.0), ("Tlm2.Rx.Press", 200.0), ("Tlm2.Rx.M3Day", 1e6), ("Tlm2.Rx.KwhDay", 1e6), ("Tlm3.Age", 1.1e9), ("St1.Ds.Lvl", 5.0), ("St3.DsAge", 1.1e9), ("St2.P1.Cmd.Spd", 100.0),
                   ("Rec1.LMin", 5.0), ("Rec1.LMax", 5.0), ("Rec2.SpdMin", 1000.0), ("Rec1.FlushMax", 100.0), ("Rec3.QErr", 200.0)):
        for v in (NAN, INF, -INF, 3.0e38):
            x = p.get("MAIN." + n)
            p.c.write_by_name("MAIN." + n, v)
            time.sleep(0.1)
            if n == "Clock.STEP":
                p.c.write_by_name("MAIN.Clock.STEP", 1.0)
            else:
                b.run(1)
            y = p.get("MAIN." + n)
            if not abs(y - x) <= tol:
                wrong.append([n, str(v), x, y])
    b.check("did not go on from where they were", [], wrong, not wrong)
    b.run(600)
    b.check("telemetry of station 2 is fresh", "< 61 s", b.get("Tlm.Age", 2), b.get("Tlm.Age", 2) < 61)
    b.done()


PINS = {"P1.Drv.": dict(LocRem=(False, True), LocStart=(True, False), LocStop=(False, True), SafIlk1=(False, True), SafIlk2=(False, True), SafIlk3=(False, True), SafIlk4=(False, True), Perm4=(False, True),
                        Sim=(True, False), FbTime=(1.0e6, 5.0), FbLoss=(1.0e6, 3.0), StartWin=(1.0, 3600.0), MaintHrs=(0.001, 0.0), MaintStarts=(1, 0)),
        "P1.": {"fbStarts.Clr": (True, False)},
        "LIT.": dict(Sim=(True, False), SimVal=(3.0, 0.0), Supp=(True, False), RawLo=(19.0, 4.0), RawHi=(5.0, 20.0), BadDly=(1.0e6, 0.5), FiltT=(1.0e6, 2.0), DlyHL=(1.0e6, 5.0), SubstMode=(1, 0), SubstVal=(3.0, 0.0)),
        "LIC.": dict(Sim=(True, False), Td=(1.0e4, 0.0), SafeOut=(100.0, 0.0), DevDly=(1.0e6, 60.0), Dir=(False, True), BadAct=(1, 0))}


def test_R6_L30(p):
    """an input of a library block that the station does not use, written once by a client: the next call has put it back, on a running and on a resting pump"""
    b = Bench(p, "L30", "RIGS.R6", 12.0, LvlForce=1.0)
    for i in (2, 3):
        b.put(f"S.P{i}.OpMode", 0)
    b.run(60)
    for how, lvl in (("resting", 1.0), ("running", 1.3)):
        b.well("LvlForce", lvl)
        b.run(60)
        b.check(f"pump 1 {how}", lvl > 1.1, b.get("S.P1.Running"), b.get("S.P1.Running") == (lvl > 1.1))
        stay = []
        for root, rows in PINS.items():
            for n, (bad, good) in rows.items():
                b.put("S." + root + n, bad)
                b.run(2)
                v = b.get("S." + root + n)
                if not near(v, good, 1e-6):
                    stay.append(f"{root}{n} = {v}")
                    b.put("S." + root + n, good)
        b.check(f"pump 1 {how}: {sum(map(len, PINS.values()))} inputs, those that kept what was written", [], stay, not stay)
    b = again(p, b, "L30", "RIGS.R6", 12.0, LvlForce=1.3)
    for i in (2, 3):
        b.put(f"S.P{i}.OpMode", 0)
    b.run(60)
    b.put("S.P1.Drv.LocRem", False)
    b.run(5)
    b.well("LoStuck", True)
    b.run(5)
    b.check("Local written on a running pump, then the low float comes down: it runs", False, b.get("S.P1.Running"), not b.get("S.P1.Running"))
    for n, v in (("Sim", True), ("Perm4", False)):
        b = again(p, b, "L30", "RIGS.R6", 12.0, InflowFix=40.0)
        b.put("S.P1.Drv." + n, v)
        b.run(3 * 3600)
        g = [b.get("Rec.LMax"), b.get("W.VOvf")]
        b.check(f"{n} := {v} on pump 1, 3 h at 40 l/s: highest level, overflow", "< 2.10 m, 0 m3", g, g[0] < 2.1 and g[1] < 0.01)
    b = again(p, b, "L30", "RIGS.R6", 12.0, InflowFix=20.0)
    b.put("S.LIT.Sim", True)
    b.run(2 * 3600)
    g = [b.get("Rec.LMax"), b.get("S.Chk.Code")]
    b.check("the transmitter set to simulation, 2 h at 20 l/s: highest level, fault of the transmitter", "< 1.60 m, 0", g, g[0] < 1.6 and g[1] == 0)
    b.done()


def test_R6_L30b(p):
    """one write into the supply in use, the time or the number of a step: the sequence goes on as it was"""
    b = Bench(p, "L30b", "RIGS.R6", 12.0, LvlForce=1.0)
    b.run(5)
    b.well("MainsFail", True)
    b.run(20)
    b.well("MainsFail", False)
    b.until(lambda: b.get("S.Pwr.nStep") == 2, 60, 1)
    b.run(30)
    b.put("S.Pwr.xGen", True)
    b.run(2)
    g = [b.get("S.Pwr.nStep"), b.get("S.Pwr.rTime")]
    b.check("generator written while the mains stabilise: step, time in it", "2, > 30 s", g, g[0] == 2 and g[1] > 30)
    b.until(lambda: b.get("S.Pwr.nStep") == 3, 90, 1)
    b.run(5)
    b.put("S.Pwr.xGen", True)
    b.run(2)
    g = [b.get("S.Pwr.nStep"), b.get("S.Pwr.nAllow")]
    b.check("generator written in the release on the mains: step, pumps allowed", [3, 1], g, g == [3, 1])
    b = again(p, b, "L30b", "RIGS.R6", 12.0, LvlForce=1.0)
    b.put("S.Par.GenMax", 3)
    b.well("MainsFail", True)
    b.until(lambda: b.get("S.Pwr.nStep") == 3, 300, 1)
    b.run(5)
    b.put("S.Pwr.xGen", False)
    b.run(2)
    g = [b.get("S.Pwr.nStep"), b.get("S.Pwr.nAllow"), b.get("S.Pwr.xGen")]
    b.check("mains written in the release on the generator: step, pumps allowed, generator", [3, 1, True], g, g == [3, 1, True])
    b = again(p, b, "L30b", "RIGS.R6", 2.2, InflowFix=4.0, Lvl=1.19, Rag1=1.0)
    t = b.until(lambda: b.get("S.P1.Seq.nStep") == 1, 900, 1)
    b.check("a cleaning begins", "<= 900 s", t, t is not None)
    b.put("S.P1.Seq.rTime", 35.0)
    b.run(3)
    g = [b.get("S.P1.NoStop"), b.get("S.P1.FaultCode")]
    b.check("35 s written into its stop step: pump does not stop, fault", [False, 0], g, g == [False, 0])
    b = again(p, b, "L30b", "RIGS.R6", 12.0, InflowFix=0.0, Lvl=0.36)
    b.run(60)
    b.put("S.OpPdNow", True)
    b.run(2)
    b.put("S.Pd.nStep", 3)
    b.run(2)
    b.well("InflowFix", 20.0)
    b.put("W.Lvl", 0.9)
    b.run(30)
    g = [b.get("S.Pd.nStep"), b.get("S.xPdDue")]
    b.check("step 3 written into the pump-down while one is due and waits for water: it runs when there is water", "step 1 or 2", g, g[0] in (1, 2))
    b = again(p, b, "L30b", "RIGS.R6", 12.0)
    p.c.write_by_name("RIGS.R6.Clock.STEP", 0.001)
    b.p.c.write_by_name("RIGS.R6.Clock.RunTo", b.t + 5.0)
    time.sleep(0.5)
    g = p.get("RIGS.R6.Clock.Tm.TS")
    p.c.write_by_name("RIGS.R6.Clock.STEP", 1.0)
    b.check("1 ms written as the length of a pass: s of model time in a pass", 0.1, g, near(g, 0.1, 1e-6))
    b.done()


def test_N_L30c(p):
    """data of a station written by a client: the constants of the program are back in the next pass"""
    b = Bench(p, "L30c", "MAIN", 12.0)
    b.run(60)
    b.put("S.Par.GenMax", 3)
    b.put("S.Par.HasDown", True, 3)
    b.put("S.Par.INom", 0.0)
    b.run(2)
    g = [b.get("S.Par.GenMax"), b.get("S.Par.HasDown", 3), b.get("S.Par.INom")]
    b.check("pumps on the generator, a station downstream of the last one, nominal current", "1, False, 22.9", g, g[:2] == [1, False] and near(g[2], 22.9, 0.01))
    b.well("MainsFail", True)
    b.until(lambda: b.get("S.Pwr.nStep") == 4, 900, 5)
    b.check("pumps the generator gets", 1, b.get("S.Pwr.nAllow"), b.get("S.Pwr.nAllow") == 1)
    b.put("S.Set_.LHigh", 1.95)
    b.run(70)
    try:
        g = [b.get("Tlm.Rx." + n) for n in ("LStop", "LStart", "LHigh")]
    except Exception:
        g = [0, 0, 0]
    b.check("the overview knows the levels in force: stop, start, high", [0.6, 1.2, 1.95], g, all(near(x, y, 0.001) for x, y in zip(g, (0.6, 1.2, 1.95))))
    b.put("S.Set_.LHigh", 2.1)
    b.done()


def test_N_N4(p):
    """five dry days of the chain: nothing may be reported"""
    b = Bench(p, "N4", "MAIN", 6.0)
    for d in range(5):
        b.run(86400)
    for i in (1, 2, 3):
        a = [k + 1 for k, x in enumerate(b.get("Rec.aSeen", i)) if x]
        cap = [b.get(f"S.P{j}.CapRel", i) for j in (1, 2, 3)]
        dry = [b.get(f"S.P{j}.DryCnt", i) for j in (1, 2, 3)]
        b.check(f"station {i}: alarms at any time, dry runs, capacity", "none, 95 to 105 %", [a, dry, cap], not a and dry == [0, 0, 0] and all(95 <= c <= 105 for c in cap))
        b.check(f"station {i}: level in five days", "0.33 to 2.10 m", [b.get("Rec.LMin", i), b.get("Rec.LMax", i)], b.get("Rec.LMin", i) >= 0.33 and b.get("Rec.LMax", i) < 2.1)
    b.done()
