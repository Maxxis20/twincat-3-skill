"""Tests of one room and of the floor: tc.sh test <AMS NetId> confroom_tests.py > out.txt; python3 results.py out.txt
All times are model time. Each test runs on one of six separate copies of the room (RIGS.R1 to R6) or three of the floor (RIGS.F1 to F3), from a
cold start, so no test depends on another one. A copy runs until RunTo and stands still: what a test reads or writes there does not move. "Never both valves open" and the
largest valve step are latched in the PLC in every pass of 0.5 s."""
import calendar
import json
import math
import sys
import threading
import time

PARALLEL = True
LOCK = threading.Lock()
Fail = getattr(sys.modules["__main__"], "Failed", AssertionError)   # ads.py runs this file and calls that a failed test
NAN, INF, HUGE = float("nan"), float("inf"), 3.0e38
QMAX, QOCC, QSTBY = 96.0, 38.0, 12.0                                # CR103 in rooms.json


def rnd(v):
    return float(f"{v:.5g}") if isinstance(v, float) else v


class Bench:
    def __init__(self, p, name, lane, what, **sim):
        self.p, self.name, self.base, self.what = p, name, f"RIGS.{lane}" if isinstance(lane, str) else f"RIGS.R{lane}", what
        self.checks, self.notes, self.data = [], {}, {}
        self.put("Cold", True)
        p.wait(f"{self.base}.Cold", False, 10)
        self.sim(**sim)

    def get(self, n):
        return self.p.get(f"{self.base}.{n}")

    def put(self, n, v):
        self.p.c.write_by_name(f"{self.base}.{n}", v)

    def h(self, n):
        return self.get("A.H." + n)

    def sim(self, **kv):
        for k, v in kv.items():
            self.put("Sim." + k, v)

    def env(self, **kv):
        for k, v in kv.items():
            self.put("Env." + k, v)

    def op(self, **kv):
        for k, v in kv.items():
            self.put("A.Op." + k, v)

    def cfg(self, **kv):
        for k, v in kv.items():
            self.put("A.Cfg." + k, v)

    def run(self, secs):
        to = self.get("Clock.MT") + secs
        self.put("Clock.RunTo", to)
        t0 = time.monotonic()
        while self.get("Clock.MT") < to - 0.25:
            if time.monotonic() - t0 > 60:
                raise Fail(f"the model stopped at {self.get('Clock.MT'):.0f} s of {to:.0f}")
            time.sleep(0.005)

    def until(self, cond, most, step=10.0):
        t = 0.0
        while not cond():
            if t >= most:
                return None
            self.run(step)
            t += step
        return t

    def mark(self):
        """the recorder starts anew"""
        self.put("Tr.RST", True)
        self.run(0.5)

    def tr(self, n):
        return self.get("Tr." + n)

    # ---- verdict
    def check(self, what, got, lo, hi=None):
        """got == lo, or lo <= got <= hi"""
        ok = got == lo if hi is None else not (isinstance(got, float) and math.isnan(got)) and lo <= got <= hi
        self.checks.append({"check": what, "expected": rnd(lo) if hi is None else f"{rnd(lo)} to {rnd(hi)}", "got": rnd(got), "ok": bool(ok)})

    def hc(self, n, lo, hi=None, when=""):
        self.check(n + (", " + when if when else ""), self.h(n), lo, hi)

    def delay(self, n, secs, tol=2.0, want=True):
        """H.<n> gets the value want after secs from now: not yet shortly before, there shortly after"""
        self.run(secs - tol)
        self.check(f"{n} {tol:g} s before the end of {secs:g} s", self.h(n), not want)
        self.run(2 * tol)
        self.check(f"{n} {tol:g} s after it", self.h(n), want)

    def delay_of(self, n, secs, tol=3.0):
        """the same for any BOOL of the rig"""
        self.run(secs - tol)
        self.check(f"{n} {tol:g} s before the end of {secs:g} s", self.get(n), False)
        self.run(2 * tol)
        self.check(f"{n} {tol:g} s after it", self.get(n), True)

    def keep(self, every=1):
        n = self.tr("N")
        a = [self.tr(x)[:n:every] for x in ("aTmp", "aHv", "aCv", "aQ", "aCO2")]
        self.data = {"columns": ["T", "heating", "cooling", "l/s", "CO2"], "rows": [[round(v, 1) for v in r] for r in zip(*a)]}

    def done(self):
        r = {"test": self.name, "what": self.what, "bench": "TwinCAT 4026.29, user-mode runtime, model time in passes of 0.5 s", "when": time.strftime("%Y-%m-%d %H:%M"), "program": self.p.get("MAIN.Source"),
             "pass": all(c["ok"] for c in self.checks), "checks": self.checks}
        if self.notes:
            r["notes"] = {k: rnd(v) for k, v in self.notes.items()}
        if self.data:
            r["data"] = self.data
        with LOCK:
            print("@" + self.name + " " + json.dumps(r))
        bad = [c for c in self.checks if not c["ok"]]
        if bad:
            raise Fail("; ".join(f"{c['check']}: {c['got']}, expected {c['expected']}" for c in bad))


# ------------------------------------------------------------------------------------------------ the six tests of the specification
def test_1_R1(p):
    b = Bench(p, "R1", 1, "unoccupied: settles on its own set values, no airflow")
    b.env(Sched=False)
    b.run(12 * 3600)
    b.hc("Mode", 3)
    b.hc("SpH", 16.0)
    b.hc("SpC", 28.0)
    b.hc("T", 15.7, 16.3)
    b.check("cooling valve", b.get("A.Cv"), 0.0)
    b.check("airflow set value", b.get("A.QSp"), 0.0)
    b.hc("nAlm", 0)
    b.done()


def test_1_R2(p):
    b = Bench(p, "R2", 1, "somebody comes in: occupied, set values, airflow at the occupied minimum")
    b.run(60)
    b.hc("Mode", 2, when="empty, building in use")
    b.hc("SpH", 19.0)
    b.hc("SpC", 26.0)
    b.check("airflow set value, standby", b.get("A.QSp"), QSTBY)
    b.sim(People=1)
    b.run(1)
    b.hc("Mode", 1)
    b.hc("SpH", 21.0)
    b.hc("SpC", 24.0)
    b.check("airflow set value", b.get("A.QSp"), QOCC)
    b.check("air requested", b.get("A.AirReq"), True)
    b.run(300)
    b.hc("Q", QOCC - 1, QOCC + 1)
    b.done()


def test_1_R3(p):
    b = Bench(p, "R3", 1, "all seats taken: CO2 raises the airflow and is held between set value and limit", People=8)
    b.run(2 * 3600)
    b.hc("CO2", 800.0, 1000.0)
    b.hc("Q", QOCC + 10, QMAX - 1)
    b.hc("QWhy", 1)
    b.hc("AlmCO2", False)
    b.keep(6)
    b.done()


def test_2_R4(p):
    b = Bench(p, "R4", 2, "heating, dead band, cooling, dead band, heating: never both valves open", People=2)
    b.put("Tr.Every", 60)
    seen = []
    for name, gain, hrs in (("heating", -600.0, 3), ("dead band", 850.0, 5), ("cooling", 2200.0, 5), ("dead band", 850.0, 5), ("heating", -600.0, 5)):
        b.sim(Gain=gain)
        b.run(hrs * 3600 - 900)
        b.put("Tr.HvMax", 0.0), b.put("Tr.CvMax", 0.0), b.put("Tr.HvMin", 100.0), b.put("Tr.CvMin", 100.0)
        b.run(900)
        seen.append((name, b.tr("HvMin"), b.tr("HvMax"), b.tr("CvMin"), b.tr("CvMax"), b.h("T")))
    for i, (name, hl, hh, cl, ch, t) in enumerate(seen):
        k = f"{i + 1} {name}: "
        if name == "heating":
            b.check(k + "least heating, %", hl, 20.0, 100.0), b.check(k + "most cooling, %", ch, 0.0), b.check(k + "T", t, 20.5, 21.5)
        elif name == "cooling":
            b.check(k + "least cooling, %", cl, 20.0, 100.0), b.check(k + "most heating, %", hh, 0.0), b.check(k + "T", t, 23.5, 24.5)
        else:
            b.check(k + "most heating, %", hh, 0.0), b.check(k + "most cooling, %", ch, 0.0), b.check(k + "T", t, 21.0, 24.0)
    b.check("both valves open in the same pass, latched", b.get("A.BothOpen"), False)
    b.keep()
    b.done()


def test_3_R5(p):
    b = Bench(p, "R5", 3, "the last one leaves: occupied for 15 min more, then standby", People=2)
    b.run(120)
    b.sim(People=0)
    b.run(898)
    b.hc("Mode", 1, when="2 s before the end of 900 s")
    b.run(4)
    b.hc("Mode", 2, when="2 s after it")
    b.hc("SpH", 19.0)
    b.check("airflow set value", b.get("A.QSp"), QSTBY)
    b.env(Sched=False)
    b.run(1)
    b.hc("Mode", 3, when="building closed")
    b.done()


def test_3_R6(p):
    b = Bench(p, "R6", 3, "alarm CO2 high with its delay and hysteresis; alarm sensor fault")
    b.run(60)
    b.sim(FixCO2=1250.0)
    b.delay("AlmCO2", 600 + 6, 6)                               # 6 s: the filter of the measurement
    b.hc("Unack", True)
    b.put("A.Op.Ack", True)
    b.run(1)
    b.hc("Unack", False, when="acknowledged")
    b.sim(FixCO2=1170.0)
    b.run(60)
    b.hc("AlmCO2", True, when="1170 ppm")
    b.sim(FixCO2=1140.0)
    b.run(60)
    b.hc("AlmCO2", False, when="1140 ppm")
    b.sim(ErrT=1)
    b.delay("AlmSens", 5)
    b.hc("AlmTemp", False)
    b.sim(ErrT=0)
    b.run(10)
    b.hc("AlmSens", False)
    b.done()


# ------------------------------------------------------------------------------------------------ valves and interlocks
def test_2_V1(p):
    b = Bench(p, "V1", 2, "a valve by hand: the other one is shut whoever asks for it, and the page says so", People=2, T=19.0)
    b.run(600)
    b.check("heating, automatic", b.get("A.Hv"), 20.0, 100.0)
    b.put("A.CvPid.OpMode", 1)
    b.put("A.CvPid.OpOut", 40.0)
    b.run(1)
    b.check("cooling by hand", b.get("A.Cv"), 40.0)
    b.check("heating held shut", b.get("A.Hv"), 0.0)
    b.run(300)
    b.check("heating held shut, 5 min later", b.get("A.Hv"), 0.0)
    b.hc("Ilk", True, when="5 min later")
    b.hc("CvMan", True)
    b.put("A.HvPid.OpMode", 1)
    b.put("A.HvPid.OpOut", 60.0)
    b.run(1)
    b.check("both by hand: heating", b.get("A.Hv"), 60.0)
    b.check("both by hand: cooling", b.get("A.Cv"), 0.0)
    b.hc("Ilk", True)
    b.sim(ErrT=1)
    b.run(8)
    b.check("temperature faulted: heating goes to its fault position", b.get("A.Hv"), 30.0)
    b.sim(ErrT=0)
    b.run(8)
    b.check("and back to the hand value", b.get("A.Hv"), 60.0)
    b.run(90)                                                  # the condensation guard, on with a faulted temperature, holds 60 s longer
    b.put("A.HvPid.OpMode", 2)
    b.run(1)
    b.check("cooling by hand again", b.get("A.Cv"), 40.0)
    b.check("both valves open, latched", b.get("A.BothOpen"), False)
    b.done()


def test_2_V2(p):
    b = Bench(p, "V2", 2, "back to automatic: shut at once without demand, never a step towards open", People=2, T=22.5)
    b.run(60)
    b.put("A.HvPid.OpMode", 1)
    b.put("A.HvPid.OpOut", 100.0)
    b.run(30)
    b.check("heating by hand", b.get("A.Hv"), 100.0)
    b.put("A.HvPid.OpMode", 2)
    b.run(1)
    b.check("no demand: shut within a second", b.get("A.Hv"), 0.0)
    b.sim(FixT=20.5)
    b.put("A.HvPid.OpMode", 1)
    b.put("A.HvPid.OpOut", 40.0)
    b.run(120)
    b.mark()
    b.put("A.HvPid.OpMode", 2)
    b.run(60)
    b.check("with demand: goes on from 40 %", b.get("A.Hv"), 40.0, 45.0)
    b.check("largest step towards open, %", b.tr("HvUp"), 0.0, 2.0)
    b.check("least heating", b.tr("HvMin"), 38.0, 41.0)
    b.done()


def test_4_V3(p):
    b = Bench(p, "V3", 4, "temperature faulted: fault position after 5 s; a spike out of the range moves nothing; the way back", People=2, FixT=20.5)
    b.run(1800)
    b.mark()
    b.sim(ErrT=2)
    b.run(3)
    b.sim(ErrT=0)
    b.run(20)
    b.check("spike of -40 for 3 s: heating moved by, %", b.tr("HvMax") - b.tr("HvMin"), 0.0, 2.0)
    b.hc("AlmSens", False)
    b.sim(ErrT=2)
    b.run(4)
    b.hc("TBad", False, when="after 4 s")
    b.run(3)
    b.hc("TBad", True, when="after 7 s")
    b.check("heating at its fault position", b.get("A.Hv"), 30.0)
    b.check("cooling", b.get("A.Cv"), 0.0)
    b.hc("Ilk", False, when="a sensor fault is not an interlock")
    b.run(1800)
    b.mark()
    b.sim(ErrT=0)
    b.run(60)
    b.hc("TBad", False)
    b.check("0.5 K too cold on return: heating", b.get("A.Hv"), 30.0, 36.0)
    b.check("largest step towards open, %", b.tr("HvUp"), 0.0, 2.0)
    b.sim(ErrT=2)
    b.run(60)
    b.sim(FixT=22.0, ErrT=0)
    b.run(6)
    b.hc("TBad", False)
    b.check("above the heating set value on return: heating", b.get("A.Hv"), 0.0)
    b.done()


def far(d):
    """the difference farthest from 0, with its sign. Valves: + = more open than the one it is compared with, the room goes beyond its set value; - = less open, the room falls short"""
    return max(d, key=abs)


def upset(b, what, k, secs, dt, most):
    """the sensor reads dt too much for secs seconds: 30 s later the valve is back where it was, plus the P part of what the room has really cooled (or warmed) while the valve was shut"""
    before, t0 = b.get(f"A.{k}v"), b.get("A.SnT.V")
    b.sim(FixT=b.get("Sim.T") + dt)
    b.run(secs)
    b.sim(FixT=-999.0)
    b.run(30)
    v, t1 = b.get(f"A.{k}v"), b.get("A.SnT.V")
    p = (t0 - t1 if k == "H" else t1 - t0) * 2 * b.get(f"A.{k}vPid.Kp")
    b.check(f"{what}, {dt:+g} K for {secs:g} s: valve 30 s after against before ({before:.1f} %), without the P part of {p:.1f} %: difference in %, + = too open", v - min(max(before + p, 0.0), 100.0), -most, most)
    b.run(1800)
    return before


def test_4_L29(p):
    b = Bench(p, "L29", 4, "one wrong reading of the temperature inside the range of the sensor: the integral that carries the load stays")
    b.op(ModeOvr=1); b.cfg(OvrTime=0.0)
    for oa, name in ((12.0, "low load"), (0.0, "half load")):
        b.env(Oa=oa); b.run(4 * 3600)
        for dt in (3.0, 10.0):
            hv = upset(b, f"heating, {name}", "H", 0.5, dt, 4.0)
        b.notes[f"heating at {name}, %"] = hv
        for secs in (2, 10, 30, 60):                            # a wrong value that stays until the next reading
            upset(b, f"heating, {name}", "H", secs, 10.0, 4.0)
        upset(b, f"heating, {name}", "H", 30, 3.0, 12.0)
    b.env(Oa=28.0); b.sim(People=10); b.run(4 * 3600)
    b.notes["cooling, %"] = upset(b, "cooling", "C", 0.5, -10.0, 6.0)
    for secs in (2, 10, 30, 60):
        upset(b, "cooling", "C", secs, -10.0, 6.0)
    b.check("both valves open, latched", b.get("A.BothOpen"), False)
    b.done()


def test_5_L29b(p):
    """beside two plain PI on the same temperature, for hours"""
    b = Bench(p, "L29b", 5, "the valves beside two plain PI without any tracking: one wrong reading, then extra heat for 15 min; set value from 19 to 21")
    b.op(ModeOvr=1); b.cfg(OvrTime=0.0); b.env(Oa=0.0); b.put("PlOn", True); b.run(4 * 3600)
    b.put("RefOn", True); b.run(10)                            # the plain ones are in control before anything happens
    b.sim(FixT=b.get("Sim.T") + 10.0); b.run(0.5); b.sim(FixT=-999.0); b.run(20)
    d = []
    for _ in range(60):
        b.run(30); d.append(b.get("A.Hv") - b.get("RefH.Out"))
    b.check("one call +10 K: largest difference to the plain PI from 20 s to 30 min after it, %, + = too open", far(d), -2.0, 2.0)
    b.put("RefOn", False); b.run(3600)
    b.put("RefOn", True); b.sim(Gain=1500.0); b.put("SimP.Gain", 1500.0); b.run(900); b.sim(Gain=0.0); b.put("SimP.Gain", 0.0)
    d, lo, lop = [], 99.0, 99.0
    for _ in range(120):
        b.run(60); d.append(b.get("A.Hv") - b.get("RefH.Out")); lo = min(lo, b.get("Sim.T")); lop = min(lop, b.get("SimP.T"))
    b.notes["1.5 kW for 15 min: valve against the plain PI, from and to, %, + = too open"] = f"{min(d):+.1f}, {max(d):+.1f}"; b.notes["minutes more than 5 % too closed, too open"] = f"{sum(x < -5 for x in d)}, {sum(x > 5 for x in d)}"; b.notes["coldest, degC"] = lo; b.notes["a second room on a plain PI, coldest, degC"] = lop
    b.op(ModeOvr=2); b.sim(FixT=20.0); b.run(3600)             # 20 degC: no demand in standby (19), 1 K too cold when occupied (21). A PI lets go of 30 % in 1200 s here, then the 120 s
    b.check("standby, no demand: heating", b.get("A.Hv"), 0.0)
    b.op(ModeOvr=1); b.run(2)
    want = min(max((21.0 - b.get("A.H.T")) * 2 * b.get("A.HvPid.Kp"), 0.0), 100.0)
    b.check(f"standby to occupied: heating starts with its P part of {want:.1f} %, difference in %, + = too open", b.get("A.Hv") - want, -5.0, 5.0)
    b.check("and that is more than nothing, %", want, 10.0, 100.0)
    b.done()


def test_5_L31(p):
    """a temperature signal out of range or without quality for a moment, beside two plain PI that read the value the room uses"""
    b = Bench(p, "L31", 5, "the temperature signal is bad for one call, for 2 s and for 10 s; heating in a cold room, beside the plain PI")
    b.op(ModeOvr=1); b.cfg(OvrTime=0.0); b.env(Oa=0.0); b.run(4 * 3600)
    for err, name in ((1, "no quality"), (2, "reads -40"), (3, "no number")):
        for s in (0.5, 2.0):
            b.put("RefOn", True); b.run(10)
            b.sim(ErrT=err); b.run(s); b.sim(ErrT=0)
            d = []
            for _ in range(60):
                b.run(10); d.append(b.get("A.Hv") - b.get("RefH.Out"))
            b.check(f"{name} for {s:g} s: largest difference to the plain PI in 10 min, every pass, size only, %", b.get("DifH"), 0.0, 1.0)
            b.check(f"{name} for {s:g} s: the same every 10 s, %, + = too open", far(d), -1.0, 1.0)
            b.check(f"{name} for {s:g} s: no fault", b.h("AlmSens"), False)
            b.put("RefOn", False); b.run(1)
    u = b.get("A.Hv")
    b.sim(ErrT=1); b.run(10); b.check("10 s: a fault, the valve is in its fault position", [b.h("AlmSens"), b.get("A.Hv")], [True, 30.0])
    b.sim(ErrT=0); d = []
    for _ in range(180):
        b.run(10); d.append(b.get("A.Hv") - u)
    b.notes["10 s without the signal: output before, %"] = u; b.notes["from it, from and to, %, + = too open"] = f"{min(d):+.1f}, {max(d):+.1f}"; b.notes["last time more than 5 % from it, s"] = 10 * max([i + 1 for i, x in enumerate(d) if abs(x) > 5] or [0]); b.notes["coldest, degC"] = b.get("Sim.T")
    b.done()


def test_B_L31b(p):
    """the running feedback of the supply fan missing in one call: two runs of the same floor from a cold start, with it and without"""
    def one(name, n):
        b = Floor(p, name, 2, "the running feedback of the fan is missing in one call of 0.5 s; the same floor from the same start without that beside it", CR103=5, CR107=8)
        b.run(3600)
        b.put("Sim.Ahu.nFbLost", n)
        out = []
        for _ in range(240):
            b.run(0.5); out.append((b.get("Sim.Ahu.PIC01.Out"), b.get("Sim.Ahu.P")))
        return b, out
    _, x = one("L31b", 0)
    b, y = one("L31b", 1)
    b.check("the fan runs on, no fault", [b.get("Sim.Ahu.SF01.Out"), b.get("Sim.Ahu.SF01.Fault")], [True, False])
    b.check("speed of the fan, largest difference to the other run in 2 min, %, + = faster", far([j[0] - i[0] for i, j in zip(x, y)]), -1.0, 1.0)
    b.check("duct pressure, largest difference, Pa, + = higher", far([j[1] - i[1] for i, j in zip(x, y)]), -2.0, 2.0)
    b.done()


class Twin(Bench):
    """the room under test and, beside it, the same room with a plain PI controller on the valve under test (no tracking, no sequence) and the other valve shut, each with its own model; both settled"""

    def __init__(self, p, name, lane, what, side, oa):
        super().__init__(p, name, lane, what)
        self.side, self.sp, self.sg = side, (21.0 if side == "H" else 24.0), (1 if side == "H" else -1)
        self.op(ModeOvr=1); self.cfg(OvrTime=0.0); self.env(Oa=oa); self.put("PlOn", True)
        idle = "PlC" if side == "H" else "PlH"                 # the other valve of the plain room stays shut: two plain PI without a sequence work against each other, and the rooms would not be alike when let go
        self.put(idle + ".OpOut", 0.0); self.put(idle + ".OpMode", 1)
        self.both("People", 0 if side == "H" else 10)
        self.run(4 * 3600)
        self.v = self.get(f"A.{side}v")

    def both(self, k, v):
        self.put("Sim." + k, v); self.put("SimP." + k, v)

    def hand(self, v=None):
        for pid in (f"A.{self.side}vPid", f"Pl{self.side}"):
            if v is None:
                self.put(pid + ".OpMode", 2)
            else:
                self.put(pid + ".OpOut", v); self.put(pid + ".OpMode", 1)

    def hand_plain(self, v):
        """the plain room only; None = automatic"""
        if v is not None:
            self.put(f"Pl{self.side}.OpOut", v)
        self.put(f"Pl{self.side}.OpMode", 2 if v is None else 1)

    def move(self, off):
        """a heater (or a cooler) of 2 kW until the room really stands off K beyond the set value"""
        self.both("Gain", 2000.0 * self.sg)
        t = 0
        while (self.get("Sim.T") - self.sp) * self.sg < off and t < 7200:
            self.run(2); t += 2
        self.both("Gain", 0.0)

    def watch(self, secs=5400):
        """what the room and the plain one beside it do from here on"""
        d, e, s = [], [], 0
        while s < secs:
            k = 10 if s < 300 else 30
            self.run(k); s += k
            e.append([(self.get(x + ".T") - self.sp) * self.sg for x in ("Sim", "SimP")])
            d.append((k, self.get(f"A.{self.side}v") - self.get(f"Pl{self.side}.Out")))
        return Seen(e, d)


class Seen:
    """of the room and of the plain one, K, never below 0: short of the set value at most; beyond it at most in the whole time; beyond it again, counted from the moment that room first asked. Valves in %, + = more open than the plain one"""

    def __init__(self, e, d):
        a, q = zip(*e)
        self.short, self.pshort = max(0.0, -min(a)), max(0.0, -min(q))
        self.top, self.ptop = max(0.0, max(a)), max(0.0, max(q))
        first = lambda x: next((i for i, v in enumerate(x) if v < 0), None)
        self.asked = first(a) is not None
        self.again, self.pagain = (max([0.0] + list(x[first(x):])) if first(x) is not None else 0.0 for x in (a, q))
        self.lo, self.hi = min(v for _, v in d), max(v for _, v in d)
        self.closed, self.open = sum(k for k, v in d if v < -5) / 60, sum(k for k, v in d if v > 5) / 60

    def note(self):
        return {"room short of its set value, plain PI, K": f"{self.short:.2f}, {self.pshort:.2f}", "room beyond its set value in the whole time, plain PI, K": f"{self.top:.2f}, {self.ptop:.2f}",
                "beyond it again after it first asked, plain PI, K": f"{self.again:.2f}, {self.pagain:.2f}", "valve against the plain PI, from and to, %, + = too open": f"{self.lo:+.0f}, {self.hi:+.0f}",
                "minutes more than 5 % too closed, too open": f"{self.closed:.0f}, {self.open:.0f}"}


# How far a room may go beyond its set value: as far as the plain PI in the same case, plus 0.5 K, the step at which the page stops calling a room comfortable. Not taken from what the block does today.
# After it asked again never more than 2 K either, where the temperature alarm of the room begins: a room let go far beyond its set value would otherwise hide a second swing of that size.
# The plain PI has no second swing in these cases: it never lets the room fall short. The block has one, its price for shutting the valve at once; the record gives both sizes.
# Which side costs what. Heating: short is comfort, people sit in the cold; beyond is energy, and from 3 K on the cooling starts against it. Cooling: short is comfort, a warm room; beyond is energy and a cold room.
# The condensation guard does not limit that: it compares the dew point with the chilled water, not the room with its set value. So both sides have a limit, for heating and for cooling.
BEYOND, ALARM = 0.5, 2.0


def beyond(b, title, w):
    b.check(f"{title}: room beyond its set value in the whole time, more than the plain PI, K", w.top - w.ptop, -5.0, BEYOND)
    b.check(f"{title}: beyond it again after it first asked, K", w.again, 0.0, min(w.ptop + BEYOND, ALARM))
    b.check(f"{title}: the room asked again, so that was counted", w.asked, True)


def let_go(p, name, lane, what, side, rows):
    bad = []; notes = {}
    for title, oa, how, off, *first in rows:
        b = Twin(p, name, lane, what, side, oa)
        if how == "wrong":                                     # one wrong reading for 5 s; the plain room does not get it
            b.hand(round(b.v, 1)); b.run(60); b.sim(FixT=b.sp + off * b.sg); b.hand(); b.run(5); b.sim(FixT=-999.0)
        elif how == "hand":
            b.hand(round(b.v, 1)); b.move(off); b.hand()
        elif how == "fault":
            b.cfg(HvFault=round(b.v, 1)); b.both("ErrT", 2); b.run(10); b.move(off); b.both("ErrT", 0)
        elif how == "100":                                     # off = minutes
            b.hand(100.0); b.run(off * 60); b.hand()
        elif how == "restart":
            if off:
                b.move(off)
            if first:                                          # the first pass after the start reads wrong; the room beside it does not
                b.sim(FixT=first[0])
            b.put("Warm", True); p.wait(b.base + ".Warm", False, 10)
            if first:
                b.run(0.5); b.sim(FixT=-999.0)
        t0 = b.get("Sim.T")
        w = b.watch()
        if how == "100":
            notes[f"{title}: room beyond its set value when let go, K"] = round((t0 - b.sp) * b.sg, 2)
        notes[f"{title}: valve before, %"] = b.v
        notes.update({f"{title}: {k}": v for k, v in w.note().items()})
        bad.append((title, b.v, w))
    for title, v, w in bad:
        b.check(f"{title}: the valve before, %", v, 10.0, 95.0)
        b.check(f"{title}: room short of its set value, more than with the plain PI, K", w.short - w.pshort, -0.5, 0.6)
        beyond(b, title, w)
    b.check("both valves open, latched", b.get("A.BothOpen"), False)
    b.notes.update(notes)
    b.done()


def test_1_L29d(p):
    let_go(p, "L29d", 1, "heating let go by hand while the room reads or stands beyond the set value: its load is not forgotten; beside a second room on plain PI controllers", "H",
           [("reads +0.1 K for 5 s", 0.0, "wrong", 0.1), ("+0.05 K", 0.0, "hand", 0.05), ("+0.1 K", 0.0, "hand", 0.1), ("+0.5 K", 0.0, "hand", 0.5), ("+2 K", 0.0, "hand", 2.0),
            ("12 degC outdoors, +0.3 K", 12.0, "hand", 0.3), ("100 % by hand for 3 min", 0.0, "100", 3), ("100 % by hand for 10 min", 0.0, "100", 10), ("12 degC outdoors, 100 % for 3 min", 12.0, "100", 3)])


def test_2_L29e(p):
    let_go(p, "L29e", 2, "cooling let go by hand while the room reads or stands below the cooling set value, beside a second room on plain PI controllers", "C",
           [("reads -0.1 K for 5 s", 28.0, "wrong", 0.1), ("-0.05 K", 28.0, "hand", 0.05), ("-0.1 K", 28.0, "hand", 0.1), ("-0.5 K", 28.0, "hand", 0.5), ("-2 K", 28.0, "hand", 2.0), ("100 % by hand for 10 min", 28.0, "100", 10)])


def test_3_L29f(p):
    let_go(p, "L29f", 3, "heating after a sensor fault, the room truly beyond the set value when the sensor heals, beside a second room on plain PI controllers", "H",
           [("+0.05 K", 0.0, "fault", 0.05), ("+0.1 K", 0.0, "fault", 0.1), ("+0.5 K", 0.0, "fault", 0.5), ("12 degC outdoors, +0.3 K", 12.0, "fault", 0.3)])


def test_4_L29r(p):
    let_go(p, "L29r", 4, "a restart of the program with heating at work, beside a second room on plain PI controllers that did not restart", "H",
           [("half load", 0.0, "restart", 0), ("low load", 12.0, "restart", 0), ("half load, 0.3 K beyond the set value", 0.0, "restart", 0.3),
            ("first reading 0 degC", 0.0, "restart", 0, 0.0), ("first reading 11 degC", 0.0, "restart", 0, 11.0), ("first reading 18 degC", 0.0, "restart", 0, 18.0), ("low load, first reading 0 degC", 12.0, "restart", 0, 0.0)])


def test_5_L29s(p):
    let_go(p, "L29s", 5, "a restart of the program with cooling at work, beside a second room on plain PI controllers that did not restart", "C",
           [("cooling", 28.0, "restart", 0), ("cooling, 0.3 K beyond the set value", 28.0, "restart", 0.3), ("first reading 27 degC", 28.0, "restart", 0, 27.0), ("first reading 50 degC", 28.0, "restart", 0, 50.0)])


def test_6_L29g(p):
    let_go(p, "L29g", 6, "heating by hand at 100 % until the room stands above its cooling set value, or a short time in mild weather; then automatic; beside a second room on plain PI controllers", "H",
           [("12 degC outdoors, 20 min", 12.0, "100", 20), ("12 degC outdoors, 60 min", 12.0, "100", 60), ("6 degC outdoors, 60 min", 6.0, "100", 60), ("20 degC outdoors, 1 min", 20.0, "100", 1)])


def test_3_L29h(p):
    let_go(p, "L29h", 3, "cooling by hand at 100 % until the room stands below its heating set value; then automatic; beside a second room on plain PI controllers", "C",
           [("20 min", 28.0, "100", 20), ("60 min", 28.0, "100", 60)])


def test_3_L29i(p):
    """the kept load of the day before after a long stop, and a first start from empty memory: sizes for the README"""
    out, notes = [], {}
    for oa, at in ((16.0, 21.2), (20.0, 21.5)):
        b = Twin(p, "L29i", 3, "a start with the load of a colder day (heating 79 %, then warmer outdoors); a first start from empty memory in a room of 15 degC", "H", 0.0)
        b.env(Oa=oa); b.both("T", at); b.both("HvPos", 0.0); b.put("Warm", True); p.wait(b.base + ".Warm", False, 10)
        top, ptop, s = at, at, 0
        while s < 3 * 3600:
            b.run(60); s += 60; top = max(top, b.get("Sim.T")); ptop = max(ptop, b.get("SimP.T"))
        out.append((f"load of 0 degC kept, start at {oa:.0f} degC outdoors: room beyond its set value, more than a plain PI with the same load, K", top - ptop, -5.0, BEYOND))
        notes[f"{oa:.0f} degC outdoors: room beyond its set value, plain PI, K"] = f"{top - 21.0:.2f}, {ptop - 21.0:.2f}"
    for oa in (0.0, 12.0):
        b = Bench(p, "L29i", 3, b.what, T=15.0)
        b.op(ModeOvr=1); b.cfg(OvrTime=0.0); b.env(Oa=oa)
        out.append((f"empty memory, {oa:.0f} degC outdoors: from 15 to 20.8 degC, min", (b.until(lambda: b.get("Sim.T") >= 20.8, 3 * 3600, 30) or 99999) / 60, 20.0, 90.0))
    for c in out:
        b.check(*c)
    b.notes.update(notes)
    b.done()


def price(p, name, lane, side, oa, wrong):
    """known weakness, its size for the README: the wait after a start does not cover a sensor that is wrong for longer than 15 s, and in cooling one that is away for longer than 60 s; beside it the cases that it covers"""
    rows, notes = [], {}
    for title, secs, most in ((f"reads {wrong:g} degC for the first 20 s", 20.0, 9.0 if side == "H" else 2.5), (f"reads {wrong:g} degC once, 14 s after the start", 0.5, 2.0), ("no signal for the first 90 s", 90.0, 1.5)):
        b = Twin(p, name, lane, "what the wait after a start does not cover, " + ("heating: a sensor wrong for longer than the wait; with it two cases that it covers, wrong just before its end and away for 90 s" if side == "H" else
                 "cooling: a sensor wrong for longer than the wait or away for 90 s; with it a case that it covers, wrong just before its end") + "; beside a second room that did not restart", side, oa)
        bad, good = (dict(ErrT=1), dict(ErrT=0)) if secs == 90.0 else (dict(FixT=wrong), dict(FixT=-999.0))
        if secs != 0.5:
            b.sim(**bad)
        b.put("Warm", True); p.wait(b.base + ".Warm", False, 10)
        if secs == 0.5:
            b.run(14); b.sim(**bad)
        b.run(secs); b.sim(**good)
        w = b.watch()
        notes[f"{title}: valve before, %"] = b.v
        notes.update({f"{title}: {k}": v for k, v in w.note().items()})
        rows.append((title, w, most))
    for title, w, most in rows:
        b.check(f"{title}: room short of its set value, K" + ("" if "14 s after" in title or (side == "H" and "90 s" in title) else " (a known weakness, not a target)"), w.short, 0.0, most)
        beyond(b, title, w)
    b.check("both valves open, latched", b.get("A.BothOpen"), False)
    b.notes.update(notes)
    b.done()


def test_4_L29k(p):
    price(p, "L29k", 4, "H", 0.0, 0.0)


def test_5_L29l(p):
    price(p, "L29l", 5, "C", 28.0, 27.0)


def start(p, name, lane, side, oa, wrong):
    """what the start covers: the 15 s begin again while the temperature moves, and a late sensor costs the time without heat, not the load of the valve.
    The limit, fixed before the first run: 0.2 K shorter than the plain room, a little more than the worst restart with one wrong first reading (0.15 K, L29s)"""
    rows, notes = [], {}
    cases = [(f"reads {wrong:g} degC for the first 10 s", 10.0), (f"reads {wrong:g} degC once, 14 s after the start", 0.5)]
    if side == "H":
        cases.append(("no signal for the first 90 s", 90.0))
    for title, secs in cases:
        b = Twin(p, name, lane, f"what the start of the program covers, {'heating' if side == 'H' else 'cooling'}: a sensor wrong for 10 s or wrong once after 14 s" + ("; one that comes up after 90 s" if side == "H" else "") + "; beside a second room that did not restart", side, oa)
        b.put("Warm", True); p.wait(b.base + ".Warm", False, 10)
        if secs == 90.0:                                       # the plain valve goes the same way by hand: shut while the sensor may still come up, then the fault position; then it gets its load back
            b.sim(ErrT=1); b.hand_plain(0.0); b.run(60); b.hand_plain(b.get("A.Cfg.HvFault")); b.run(30); b.sim(ErrT=0); b.hand_plain(b.v); b.run(1); b.hand_plain(None)
        else:
            if secs == 0.5:
                b.run(14)
            b.sim(FixT=wrong); b.run(secs); b.sim(FixT=-999.0)
        w = b.watch()
        notes[f"{title}: valve before, %"] = b.v
        notes.update({f"{title}: {k}": v for k, v in w.note().items()})
        rows.append((title, w))
    for title, w in rows:
        b.check(f"{title}: room short of its set value, more than with the plain PI, K", w.short - w.pshort, -0.5, 0.2)
        beyond(b, title, w)
    b.check("both valves open, latched", b.get("A.BothOpen"), False)
    b.notes.update(notes)
    b.done()


def test_4_L29m(p):
    start(p, "L29m", 4, "H", 0.0, 0.0)


def test_5_L29n(p):
    start(p, "L29n", 5, "C", 28.0, 27.0)


def test_6_L29o(p):
    """the wait after a start has an end"""
    b = Bench(p, "L29o", 6, "the wait after a start: 15 s with a quiet temperature, 120 s at most with one that never stands still", FixT=20.0)
    b.op(ModeOvr=1)
    for title, move, lo, hi in (("quiet", False, 14.0, 18.0), ("up and down by 2 K every 5 s", True, 14.0, 125.0)):
        b.sim(FixT=20.0); b.put("Warm", True); p.wait(b.base + ".Warm", False, 10)
        s = 0.0
        while not b.get("A.xUp") and s < 300.0:
            if move and s % 5 == 0:
                b.sim(FixT=20.0 if s % 10 else 22.0)
            b.run(0.5); s += 0.5
        b.check(f"{title}: the controllers decide after, s", s, lo, hi)
    b.done()


def test_6_L31c(p):
    """what an outage of the temperature signal of more than 5 s costs: the fault position replaces the load of the valve"""
    notes, rows = {}, []
    for side, oa, name in (("H", 0.0, "heating"), ("C", 28.0, "cooling")):
        for secs in (10, 60):
            b = Twin(p, "L31c", 6, "the temperature signal missing for 10 s and 60 s: fault position and the way back, beside a second room on plain PI controllers with a good signal", side, oa)
            b.sim(ErrT=1); b.run(secs); b.sim(ErrT=0)
            w = b.watch()
            rows.append((f"{name}, {secs} s", w, b.h("AlmSens")))
            notes[f"{name}, {secs} s: valve before, %"] = b.v
            notes.update({f"{name}, {secs} s: {k}": v for k, v in w.note().items()})
    for name, w, bad in rows:
        b.check(f"{name}: room short of its set value, K", w.short, 0.0, 1.5)
        beyond(b, name, w)
        b.check(f"{name}: no sensor alarm any more", bad, False)
    b.notes.update(notes)
    b.done()


def test_5_L29c(p):
    b = Bench(p, "L29c", 5, "what the wait of 120 s must not break: heating to cooling and back, by hand, a sensor fault, no valve open without demand", FixT=20.5)
    b.op(ModeOvr=1); b.cfg(OvrTime=0.0); b.run(900)
    b.check("0.5 K too cold: heating", b.get("A.Hv"), 5.0, 100.0)
    b.sim(FixT=25.0); b.run(60)
    b.check("a minute after the change to 1 K too warm: heating", b.get("A.Hv"), 0.0)
    b.check("cooling opens without waiting", b.get("A.Cv"), 0.5, 100.0)
    b.run(900); b.sim(FixT=20.0); b.run(60)
    b.check("and back, a minute later: cooling", b.get("A.Cv"), 0.0)
    b.check("heating opens without waiting", b.get("A.Hv"), 0.5, 100.0)
    b.put("A.CvPid.OpMode", 1); b.put("A.CvPid.OpOut", 40.0); b.run(300)
    b.check("cooling by hand in a cold room", b.get("A.Cv"), 40.0)
    b.put("A.CvPid.OpMode", 2); b.run(1)
    b.check("back to automatic: cooling shut within a second", b.get("A.Cv"), 0.0)
    b.run(30)
    b.check("and heating works again within 30 s", b.get("A.Hv"), 0.5, 100.0)
    b.sim(FixT=22.5); b.run(20)
    b.check("no demand: heating", b.get("A.Hv"), 0.0)
    b.sim(ErrT=1); b.run(10)
    b.check("sensor fault inside the 120 s: heating at its fault position", b.get("A.Hv"), 30.0)
    b.sim(ErrT=0); b.run(10)
    b.check("healed without demand: heating", b.get("A.Hv"), 0.0)
    b.mark()
    for t in (22.0, 21.5, 21.2, 21.05, 21.5, 23.0, 23.8, 23.95, 23.0):
        b.sim(FixT=t); b.run(200)
    b.check("half an hour between the set values: heating at most", b.tr("HvMax"), 0.0, 0.5)
    b.check("cooling at most", b.tr("CvMax"), 0.0, 0.5)
    b.check("both valves open, latched", b.get("A.BothOpen"), False)
    b.done()


def test_4_V4(p):
    b = Bench(p, "V4", 4, "first minute after a cold start: no fault position, no proportional step", People=2, FixT=20.0)
    b.mark()
    b.check("heating in the first pass", b.get("A.Hv"), 0.0, 1.0)
    b.run(60)
    b.check("largest step towards open, %", b.tr("HvUp"), 0.0, 2.0)
    b.check("heating after a minute", b.get("A.Hv"), 0.0, 10.0)
    b.done()


def test_4_V5(p):
    b = Bench(p, "V5", 4, "condensation guard: dew point against the chilled water, 60 s on and off, fails to the safe side, no wind-up", People=2, FixT=25.5, FixRH=40.0)
    b.run(1800)
    b.check("cooling", b.get("A.Cv"), 20.0, 100.0)
    b.sim(FixRH=60.0)                                          # dew point 17.2 °C, limit 13.0
    b.run(5)
    g = math.log(0.6) + 17.62 * 25.5 / (243.12 + 25.5)
    b.run(10)
    dew = 243.12 * g / (17.62 - g)
    b.hc("Dew", dew - 0.3, dew + 0.3)
    b.hc("GuardOn", False, when="after 15 s")
    b.run(60)
    b.hc("GuardOn", True, when="after 75 s")
    b.check("cooling shut", b.get("A.Cv"), 0.0)
    b.hc("Guard", True)
    b.hc("AlmCond", False, when="just begun")
    b.run(600)
    b.hc("AlmCond", True, when="10 min later")
    b.hc("Ilk", False)
    b.mark()
    b.sim(FixRH=40.0)
    b.run(45)
    b.hc("GuardOn", True, when="dry for 45 s")
    b.run(40)
    b.hc("GuardOn", False, when="dry for 85 s")
    b.run(60)
    b.check("cooling opens from 0: largest step, %", b.tr("CvUp"), 0.0, 10.0)
    b.check("cooling a minute later", b.get("A.Cv"), 0.5, 20.0)
    b.sim(ErrRH=1)
    b.run(8)
    b.hc("GuardOn", True, when="humidity faulted")
    b.check("cooling", b.get("A.Cv"), 0.0)
    b.run(300)
    b.hc("AlmCond", False, when="the sensor alarm is enough")
    b.hc("AlmSens", True)
    b.sim(ErrRH=0, FixRH=70.0, FixT=22.5)
    b.run(300)
    b.hc("GuardOn", True, when="humid, no cooling wanted")
    b.hc("Guard", False)
    b.hc("AlmCond", False)
    b.done()


# ------------------------------------------------------------------------------------------------ airflow
def test_5_Q1(p):
    b = Bench(p, "Q1", 5, "three times the seats for two hours: full airflow, CO2 alarm, never a sensor fault", People=24)
    b.run(1800)
    for _ in range(6):
        b.run(900)
        b.check("airflow set value", b.get("A.QSp"), QMAX)
        b.hc("AlmSens", False)
    b.hc("AlmCO2", True)
    b.hc("Rogue", False)
    b.notes["CO2"] = b.h("CO2")
    b.done()


def test_5_Q2(p):
    b = Bench(p, "Q2", 5, "a faulted CO2 or humidity sensor asks for a fixed airflow, not for all of it", People=2, FixT=22.5)
    b.run(300)
    half = QOCC + (QMAX - QOCC) / 2
    b.sim(ErrCO2=2)
    b.run(10)
    b.check("CO2 out of range, occupied", b.get("A.QSp"), half - 0.1, half + 0.1)
    b.hc("QWhy", 4)
    b.sim(ErrCO2=0, ErrRH=1)
    b.run(10)
    b.check("humidity with bad status, occupied", b.get("A.QSp"), half - 0.1, half + 0.1)
    b.op(ModeOvr=2)
    b.run(1)
    b.check("standby", b.get("A.QSp"), QSTBY)
    b.sim(ErrRH=0)
    b.run(10)
    b.hc("AlmSens", False)
    b.done()


def test_5_Q3(p):
    b = Bench(p, "Q3", 5, "cooling assist, humidity demand, and set values that would give no ramp", People=1, FixT=27.0, FixRH=35.0)
    b.run(1800)
    b.check("cooling", b.get("A.Cv"), 95.0, 100.0)
    b.check("cooling assist: airflow", b.get("A.QSp"), QMAX - 15, QMAX)
    b.hc("QWhy", 2)
    b.env(TSup=28.0)
    b.run(5)
    b.check("supply air warmer than the room: no assist", b.get("A.QSp"), QOCC, QOCC + 8)
    b.env(TSup=18.0)
    b.sim(FixT=22.5, FixRH=65.0)
    b.run(60)
    b.check("65 %RH: half of the ramp", b.get("A.QSp"), QOCC + 28, QOCC + 30)
    b.hc("QWhy", 3)
    b.sim(FixRH=40.0, FixCO2=900.0)
    b.op(CO2Sp=1000.0, CO2Lim=900.0)
    b.run(30)
    b.hc("ParLim", True, when="limit below the set value")
    b.check("900 ppm: minimum", b.get("A.QSp"), QOCC)
    b.sim(FixCO2=1060.0)
    b.run(30)
    b.check("1060 ppm: maximum", b.get("A.QSp"), QMAX)
    b.done()


def test_5_Q4(p):
    b = Bench(p, "Q4", 5, "airflow alarm: only with the unit running for 5 min and pressure in the duct; rogue zone after 30 min", People=2, FixT=22.5)
    b.run(900)
    b.hc("AlmVav", False)
    b.sim(Narrow=0.2)
    b.run(15)
    b.delay("AlmVav", 300, 15)
    b.run(60)
    b.hc("Damper", 99.0, 100.0)
    b.hc("Rogue", False)
    b.run(1650)
    b.hc("Rogue", False, when="28.5 min with the alarm")
    b.run(150)
    b.hc("Rogue", True, when="31 min")
    b.env(PDuct=30.0)
    b.run(5)
    b.hc("AlmVav", False, when="30 Pa in the duct")
    b.hc("Rogue", False)
    b.env(Run=False, PDuct=80.0)
    b.run(900)
    b.hc("AlmVav", False, when="unit stopped")
    b.env(Run=True)
    b.run(590)
    b.hc("AlmVav", False, when="590 s after its start")
    b.run(20)
    b.hc("AlmVav", True, when="610 s after it")
    b.done()


# ------------------------------------------------------------------------------------------------ mode, set values
def test_3_M1(p):
    b = Bench(p, "M1", 3, "forced mode: only 1, 2, 3; it ends after its time and does not come back; 0 hours = never")
    b.env(Sched=False)
    b.run(10)
    b.hc("Mode", 3)
    for m in (1, 2, 3):
        b.op(ModeOvr=m)
        b.run(1)
        b.hc("Mode", m)
        b.hc("Forced", True)
        b.check("air requested", b.get("A.AirReq"), m == 1)
    for m in (7, -1):
        b.op(ModeOvr=m)
        b.run(1)
        b.hc("Mode", 3, when=f"{m} written")
        b.hc("Forced", False)
    b.op(ModeOvr=1)
    b.run(4 * 3600 - 5)
    b.hc("Mode", 1, when="5 s before the end of 4 h")
    b.run(10)
    b.hc("Mode", 3, when="5 s after it")
    b.cfg(OvrTime=8.0)
    b.run(60)
    b.hc("Mode", 3, when="time made longer afterwards")
    b.op(ModeOvr=2)
    b.cfg(OvrTime=0.0)
    b.run(24 * 3600)
    b.hc("Mode", 2, when="a day later with 0 h")
    b.done()


def test_3_M2(p):
    b = Bench(p, "M2", 3, "offset of the set values, dead band of at least 1 K", People=1)
    b.run(1)
    b.op(Offset=2.0)
    b.run(1)
    b.hc("SpH", 23.0)
    b.hc("SpC", 26.0)
    b.op(Offset=9.0)
    b.run(1)
    b.check("offset cut", b.get("A.Op.Offset"), 3.0)
    b.op(ModeOvr=3)
    b.run(1)
    b.hc("SpH", 16.0, when="unoccupied, without the offset")
    b.op(ModeOvr=1, Offset=0.0, HOcc=24.0, COcc=22.0)
    b.run(1)
    b.hc("SpH", 24.0)
    b.hc("SpC", 25.0)
    b.hc("ParLim", True)
    b.done()


def test_3_M3(p):
    b = Bench(p, "M3", 3, "temperature alarm: not for an hour after a change of mode, then after 15 min", FixT=17.5)
    b.env(Sched=False)
    b.run(10)
    b.sim(People=1)
    b.run(3600 + 890)
    b.hc("AlmTemp", False, when="1 h 14:50 after the change")
    b.run(20)
    b.hc("AlmTemp", True, when="1 h 15:10 after it")
    b.sim(FixT=19.2)
    b.run(20)
    b.hc("AlmTemp", False, when="1.8 K below")
    b.done()


# ------------------------------------------------------------------------------------------------ sensors, links, wrong numbers
def test_6_S1(p):
    b = Bench(p, "S1", 6, "every way a sensor can fail, for each of the three", People=2, FixT=22.5)
    b.run(60)
    for q, h, alive in (("T", "TBad", 22.5), ("CO2", "CO2Bad", None), ("RH", "RHBad", None)):
        for err, what, secs in ((1, "bad status", 5), (2, "out of range", 5), (3, "no number", 5), (5, "no new readings", 95)):
            b.sim(**{"Err" + q: err})
            b.run(secs - 2)
            b.check(f"{q}, {what}: 2 s before", b.h(h), False)
            b.run(5)
            b.check(f"{q}, {what}: faulted", b.h(h), True)
            b.sim(**{"Err" + q: 0})
            b.run(8)
            b.check(f"{q}, {what}: good again", b.h(h), False)
    b.done()


def test_6_S2(p):
    b = Bench(p, "S2", 6, "a value that stands still: nothing in standby, a warning after 8 h of occupied time, never a fault")
    b.run(60)
    b.sim(ErrT=4, ErrCO2=4, ErrRH=4)
    b.run(2 * 3600)
    b.hc("AlmSens", False, when="2 h in standby")
    b.hc("WrnFlat", False)
    b.sim(People=1)
    b.run(8 * 3600 - 60)
    b.hc("WrnFlat", False, when="1 min before 8 h occupied")
    hv, q = b.get("A.Hv"), b.get("A.QSp")
    b.run(120)
    b.hc("WrnFlat", True, when="1 min after")
    b.hc("AlmSens", False)
    b.hc("Rogue", False)
    b.check("heating as before", b.get("A.Hv"), hv - 1, hv + 1)
    b.check("airflow as before", b.get("A.QSp"), q)
    b.sim(ErrT=0, ErrCO2=0, ErrRH=0)
    b.run(600)
    b.hc("WrnFlat", False, when="moving again")
    b.done()


def test_6_S3(p):
    b = Bench(p, "S3", 6, "a dead link reads as bad, never as a plausible number", People=2, FixT=22.5)
    b.run(600)
    for name, sym, flag in (("airflow", "ErrQ", "QOk"), ("damper", "ErrDmp", "DamperOk"), ("movement", "ErrPir", "PirOk")):
        b.sim(**{sym: True})
        b.run(1)
        b.hc(flag, False, when=name)
        b.delay("AlmLink", 29)
        b.sim(**{sym: False})
        b.run(6)
        b.hc("AlmLink", False, when=name + " back")
    b.env(AhuOk=False)
    b.sim(Narrow=0.2)
    b.run(1800)
    b.hc("AlmLink", True, when="air handling unit")
    b.hc("AlmVav", False, when="unit unknown: no airflow alarm")
    b.hc("TSupOk", False)
    b.done()


def test_6_S5(p):
    b = Bench(p, "S5", 6, "one sample missing now and then does not start the delays of the airflow alarm, the rogue zone and the link alarm again; one good sample does not end a dead link", People=2, FixT=22.5)
    b.run(900); b.sim(Narrow=0.2); b.run(15)
    def lose(n, s):
        b.put(n, not s); b.run(0.5); b.put(n, s)
    for i, (n, s) in enumerate((("Sim.ErrQ", False), ("Env.AhuOk", True), ("Env.Run", True), ("Sim.ErrQ", False))):
        b.run(70); lose(n, s)
        b.hc("AlmVav", False, when=f"{n}, {(i + 1) * 70} s")
    b.run(40)
    b.hc("AlmVav", True, when="after 320 s")
    for _ in range(6):
        b.run(290); lose("Sim.ErrDmp", False)
    b.run(120)
    b.hc("Rogue", True, when="after 31 min with the alarm")
    b.hc("AlmLink", False, when="only single samples missing")
    b.sim(ErrQ=True); b.run(20); b.sim(ErrQ=False); b.run(0.5); b.sim(ErrQ=True); b.run(15)
    b.hc("AlmLink", True, when="35 s without airflow but for one sample")
    b.sim(ErrQ=False); b.run(6)
    b.hc("AlmLink", False, when="6 s after the link is back")
    b.done()


def test_6_S4(p):
    b = Bench(p, "S4", 6, "the moisture of the room model stays when the room warms up", T=20.0)
    b.env(Run=False, PDuct=0.0)
    b.run(60)
    dew, rh = b.h("Dew"), b.h("RH")
    b.sim(Gain=1500.0)
    b.run(3600)
    b.check("warmer by, K", b.h("T") - 20.0, 3.0, 30.0)
    b.check("dew point moved by, K", b.h("Dew") - dew, -0.6, 0.6)
    b.check("relative humidity fell by, %", rh - b.h("RH"), 4.0, 40.0)
    b.done()


def test_6_N1(p):
    b = Bench(p, "N1", 6, "a NaN, an infinity and 3E38 in every setting: the last good number comes back, the PLC runs", People=2)
    b.op(HOcc=20.5)
    b.cfg(ChwT=14.0)
    b.run(5)
    op = [n for n in ("HOcc COcc HStby CStby HUnocc CUnocc Offset CO2Sp CO2Lim RhLim").split()]
    cf = [n for n in ("PirOff OvrTime SensDly StaleT FlatH HvFault ChwT DewMar DewDly CO2Alm CO2Dly TempDev TempDly ModeHold VavDev VavDly VavPMin AhuDly LinkDly RogueT").split()]
    pid = [f"{c}.{n}" for c in ("HvPid", "CvPid") for n in "Kp Ti Td PvLo PvHi SpLo SpHi SpRate OutLo OutHi SafeOut DevLim DevDly OpSp OpOut TrkVal TS".split()]
    ana = [f"{s}.A.{n}" for s in ("SnT", "SnC", "SnH") for n in "BadDly FiltT LimHH LimH LimL LimLL Hyst DlyHL DlyHHLL RawLo RawHi EuLo EuHi BadLo BadHi".split()]
    # SubstVal of the library's measurement is not used here and is only read through its NaN filter: it stays as written
    n = 0
    for name in ["Op." + x for x in op] + ["Cfg." + x for x in cf] + pid + ana:
        old = b.get("A." + name)
        for v in (NAN, INF, -INF, HUGE):
            b.put("A." + name, v)
            b.run(0.5)
            got = b.get("A." + name)
            n += 1
            if not math.isfinite(got) or abs(got) > 1.0e13 or (name[0] in "OC" and name[:2] in ("Op", "Cf") and got != old):
                b.check(f"{name} after {v}", got, old)
    b.check("numbers written", n, 4 * (len(op) + len(cf) + len(pid) + len(ana)))
    b.check("PLC state", p.c.read_state()[0], 5)
    b.run(600)
    b.check("heating after it is a number", b.get("A.Hv"), 0.0, 100.0)
    b.check("trace latch", b.get("A.BothOpen"), False)
    b.done()


def test_4_K1(p):
    b = Bench(p, "K1", 4, "a damper that reports 100.3 %, an airflow of -1 l/s with the damper shut and 100.3 %RH are good values", People=2, FixCO2=1100.0, Narrow=0.6, AddDmp=0.3)
    b.run(900)
    b.check("damper is good", b.h("DamperOk"), True)
    b.check("damper", b.h("Damper"), 100.0)
    b.env(PDuct=0.0)
    b.sim(AddQ=-1.0, FixRH=100.3)
    b.run(120)
    b.check("airflow is good", b.h("QOk"), True)
    b.check("airflow", b.h("Q"), 0.0, 0.1)
    b.check("humidity is good", b.h("RHBad"), False)
    b.check("no alarm 'input'", b.h("AlmLink"), False)
    b.done()


def test_4_K2(p):
    b = Bench(p, "K2", 4, "a sensor that comes late after the start: valves shut, no alarm, nothing in the trend; one that never comes: fault after a minute", FixT=19.0, ErrT=1, People=2)
    b.run(20)
    b.check("heating, no value yet", b.get("A.Hv"), 0.0)
    b.check("no sensor alarm", b.h("AlmSens"), False)
    b.check("page: waits, not a fault position", b.h("TWait"), True)
    b.check("points of the trend", b.h("PtsT").count(","), 0)
    b.sim(ErrT=0)
    b.run(10)
    b.check("temperature is good", b.h("TBad"), False)
    b.check("heating starts from the bottom", b.get("A.Hv"), 0.0, 40.0)
    b.run(200)
    b.check("lower end of the trend", b.h("TrLo"), 15.0, 19.0)
    b.put("Cold", True)
    b.p.wait(f"{b.base}.Cold", False, 10)
    b.sim(ErrT=1)
    b.run(75)
    b.check("never a value: fault position", b.get("A.Hv"), 30.0)
    b.check("and the page says so", b.h("TWait"), False)
    b.check("and the alarm", b.h("AlmSens"), True)
    b.done()


def test_4_K3(p):
    b = Bench(p, "K3", 4, "a controller mode that the room does not have (cascade) counts as automatic", People=2, FixT=22.5)
    b.run(60)
    b.put("A.CvPid.OpMode", 3)
    b.put("A.HvPid.OpMode", 3)
    b.run(300)
    b.check("cooling controller", b.get("A.CvPid.OpMode"), 2)
    b.check("heating controller", b.get("A.HvPid.OpMode"), 2)
    b.check("cooling inside the dead band", b.get("A.Cv"), 0.0)
    b.done()


def test_4_K4(p):
    b = Bench(p, "K4", 4, "guard still on after a humidity fault, dry air: no condensation alarm", People=2, FixT=26.0, FixRH=40.0)
    b.cfg(DewDly=200.0)
    b.run(60)
    b.sim(ErrRH=1)
    b.run(30)
    b.sim(ErrRH=0)
    b.run(120)
    b.check("guard is still on", b.h("GuardOn"), True)
    b.check("condensation alarm", b.h("AlmCond"), False)
    b.run(120)
    b.check("guard off after its delay", b.h("GuardOn"), False)
    b.done()


def test_4_K5(p):
    b = Bench(p, "K5", 4, "the same forced mode chosen again starts its 4 h again")
    b.op(ModeOvr=1)
    b.run(3.9 * 3600)
    b.op(OvrNew=True)
    b.run(1800)
    b.check("still forced", b.h("Forced"), True)
    b.run(3.6 * 3600)
    b.check("4 h after the second choice", b.h("Forced"), False)
    b.done()


# ------------------------------------------------------------------------------------------------ the floor
ROOMS = [f"CR10{i}" for i in range(1, 9)]
MONDAY = (2026, 3, 2, 10, 0)


class Floor(Bench):
    """F: the floor block, its rooms and Sum; Sim: the models. Local times are worked out by Windows in the test, independent of the PLC."""

    def __init__(self, p, name, lane, what, at=MONDAY, **people):
        super().__init__(p, name, f"F{lane}", what)
        self.at(*at)
        for r, n in people.items():
            self.put(f"Sim.{r}.People", n)

    def at(self, y, mo, d, h=0, mi=0):
        """set the clock to this local time"""
        self.put("Clk.Utc", float(time.mktime((y, mo, d, h, mi, 0, 0, 0, -1))))
        self.run(0.5)

    def s(self, n):
        return self.get("F.Sum.H." + n)

    def r(self, room, n):
        return self.get(f"F.{room}.H.{n}")

    def sc(self, n, lo, hi=None, when=""):
        self.check(n + (", " + when if when else ""), self.s(n), lo, hi)

    def aggregates(self, count, when, skip=()):
        for q, agg, bad in (("T", "AggT", "TBad"), ("CO2", "AggC", "CO2Bad"), ("RH", "AggH", "RHBad")):
            v = [self.r(r, q) for r in ROOMS if not self.r(r, bad)]
            want = (sum(v) / len(v), min(v), max(v))
            for k, w in zip(("Avg", "Lo", "Hi"), want):
                self.check(f"{q} {k}, {when}", self.get(f"F.Sum.{agg}.{k}"), w - 0.1, w + 0.1)
            self.check(f"{q}: rooms that count, {when}", self.get(f"F.Sum.{agg}.n"), count if q == "T" else 8)


def test_A_FL1(p):
    b = Floor(p, "FL1", 1, "two rooms in use: only they answer; averages, lows and highs; the same with one sensor faulted, and with all of them", CR103=5, CR107=8)
    b.run(3600)
    for r in ROOMS:
        b.check(f"mode of {r}", b.r(r, "Mode"), 1 if r in ("CR103", "CR107") else 2)
    b.sc("nOcc", 2)
    b.aggregates(8, "all good")
    q = sum(b.r(r, "Q") for r in ROOMS)
    b.sc("QSum", q - 0.5, q + 0.5)
    b.sc("nAlm", 0)
    b.put("Sim.CR105.ErrT", 2)
    b.run(60)
    b.aggregates(7, "CR105 reads -40")
    b.sc("nAlm", 1)
    b.sc("Rogues", "CR105 ")
    for r in ROOMS:
        b.put(f"Sim.{r}.ErrT", 1)
    b.run(60)
    b.check("no sensor left: no value", b.get("F.Sum.AggT.Has"), False)
    psp = b.s("PSp")
    b.run(900)
    b.sc("AnyDmp", False)
    b.sc("PSp", psp, when="all rooms rogue: the reset stands still")
    b.done()


def test_A_FL2(p):
    b = Floor(p, "FL2", 1, "schedule: opens at 7, closes at 18, the unit follows; a room in use at night gets air", at=(2026, 3, 2, 6, 58))
    b.sc("Sched", False)
    b.sc("Run", False)
    b.run(60)
    b.sc("Sched", False, when="06:59")
    b.run(65)
    b.sc("Sched", True, when="07:00")
    b.run(30)
    b.sc("Run", True)
    b.check("mode of CR101", b.r("CR101", "Mode"), 2)
    b.at(2026, 3, 2, 17, 59)
    b.sc("Sched", True, when="17:59")
    b.run(65)
    for r in ROOMS:
        b.check(f"mode of {r}, 18:00", b.r(r, "Mode"), 3)
    b.sc("RunReq", False)
    b.run(10)
    b.sc("Run", False)
    b.run(3600)
    b.put("Sim.CR104.People", 1)
    b.run(20)
    b.sc("AfterHours", True)
    b.sc("Run", True, when="movement at 19:00")
    b.run(600)
    b.check("airflow of CR104", b.r("CR104", "Q"), 30.0, 45.0)
    b.put("Sim.CR104.People", 0)
    b.run(1790)
    b.sc("RunReq", True, when="29:50 after the last movement: 15 min hold and 15 min run-on")
    b.sc("nOcc", 0)
    b.run(20)
    b.sc("RunReq", False, when="30:10 after it")
    b.put("F.CR102.Op.ModeOvr", 1)
    b.run(20)
    b.sc("Run", True, when="CR102 forced to occupied")
    b.done()


def test_B_FL3(p):
    b = Floor(p, "FL3", 2, "pressure reset: down on an empty floor, up with full rooms, never more than a step of 4 Pa, frozen when it must be")
    b.run(295)
    b.sc("Frozen", True, when="under 5 min after the start of the unit")
    b.sc("PSp", 80.0)
    b.run(3600)
    b.sc("Frozen", False)
    b.sc("PSp", 50.0, when="an hour with an empty floor")
    b.sc("LastStep", 0.0, when="at its lower limit it does not move")
    b.sc("P", 47.0, 53.0)
    for r, n in (("CR101", 40), ("CR102", 32), ("CR103", 16), ("CR107", 20)):
        b.put(f"Sim.{r}.People", n)
    b.run(1200)
    p1 = b.s("PSp")
    b.check("full rooms: pressure set value", p1, 54.0, 100.0)
    b.run(600)
    p2 = b.s("PSp")
    b.check("10 min more: up by at most 5 steps", p2 - p1, 0.0, 20.0)
    b.check("largest step up", b.get("UpMax"), 4.0)
    b.run(3600)
    b.sc("MaxDmp", 65.0, 92.0, when="where it ends")
    b.sc("PSp", 52.0, 150.0)
    b.notes.update(PSp=b.s("PSp"), MaxDmp=b.s("MaxDmp"), QSum=b.s("QSum"))
    b.put("F.Sum.SchedOvr", 2)
    for r in ROOMS:
        b.put(f"Sim.{r}.People", 0)
    b.run(2 * 900 + 60)
    b.sc("Run", False)
    v = b.s("PSp")
    b.run(1800)
    b.sc("PSp", v, when="unit stopped for 30 min")
    b.put("F.Sum.SchedOvr", 1)
    b.run(290)
    b.sc("PSp", v, when="under 5 min after its start")
    b.put("F.Sum.ResetOn", False)
    b.run(1)
    b.sc("PSp", 80.0, when="reset off")
    b.done()


def test_B_FL4(p):
    b = Floor(p, "FL4", 2, "a rogue zone does not drive the reset and is named; the air is what the unit delivers", CR103=6)
    b.run(1200)
    b.put("Sim.CR103.Narrow", 0.2)
    b.run(900)
    b.sc("MaxTag", "CR103", when="still counted")
    b.run(1900)
    b.sc("Rogues", "CR103 ")
    b.check("damper of CR103", b.r("CR103", "Damper"), 95.0, 100.0)
    b.sc("MaxDmp", 0.0, 90.0)
    v = b.s("PSp")
    b.run(1200)
    b.sc("PSp", 50.0, v, when="20 min later, not driven up")
    b.put("F.Sum.ResetOn", False)
    b.run(300)
    n0 = b.get("Sim.Ahu.PIC01.Out")
    p0, q0 = b.s("P"), b.s("QSum")
    b.put("Sim.Ahu.PIC01.OpMode", 1)
    b.put("Sim.Ahu.PIC01.OpOut", n0)
    for r in ROOMS:
        b.put(f"F.{r}.Op.ModeOvr", 1)
        b.put(f"Sim.{r}.FixCO2", 1000.0)
    b.run(600)
    b.sc("QSum", q0 + 100.0, 2000.0, when="all dampers open, same fan speed")
    b.sc("P", 5.0, p0 - 10.0, when="then the pressure falls")
    b.done()


def test_C_FL5(p):
    b = Floor(p, "FL5", 3, "colder supply air: the heating valves answer; the link to the unit lost", **{r: 1 for r in ROOMS})
    b.put("Sim.Oa", 0.0)
    b.run(4 * 3600)
    old = {r: b.get(f"F.{r}.Hv") for r in ROOMS}
    b.put("F.Sum.Op.TSet", 14.0)
    b.run(2 * 3600)
    up = [r for r in ROOMS if b.get(f"F.{r}.Hv") > old[r] + 3.0]
    b.check("rooms whose heating valve opened by more than 3 %", len(up), 3, 8)
    b.check("never both valves open", [r for r in ROOMS if b.get(f"F.{r}.BothOpen")], [])
    b.put("Sim.Ahu.LinkOff", True)
    v = b.s("PSp")
    b.run(900)
    b.sc("Link", False)
    b.sc("PSp", v, when="15 min without the unit")
    b.sc("nAlm", 8, when="every room says so")
    b.check("text of the alarm", b.get("F.Sum.Alm.Line2.Text"), "Input without a valid source")
    b.check("no alarm that says the unit stands", "Floor" in [b.get(f"F.Sum.Alm.Line{i}.Tag") for i in range(1, 7)], False)
    b.done()


def test_C_FL6(p):
    b = Floor(p, "FL6", 3, "local time and calendar: daylight saving, first of a month, turn of the year, holidays, an empty list")

    def clock(utc, what):
        b.put("Clk.Utc", float(calendar.timegm(utc + (0,))))
        b.run(0.5)
        w = time.localtime(calendar.timegm(utc + (0,)))
        b.check(what + ": minute of the day", b.get("Clk.nMin"), w.tm_hour * 60 + w.tm_min)
        b.check(what + ": date", b.get("Clk.nDate"), w.tm_mon * 100 + w.tm_mday)
        b.check(what + ": day of the week", b.get("Clk.Loc.wDayOfWeek"), (w.tm_wday + 1) % 7)
    clock((2026, 3, 29, 0, 59), "last Sunday of March, before the change")
    clock((2026, 3, 29, 1, 0), "last Sunday of March, after it")
    clock((2026, 10, 25, 0, 59), "last Sunday of October, before the change")
    clock((2026, 10, 25, 1, 0), "last Sunday of October, after it")
    clock((2026, 5, 31, 23, 30), "into Monday 1 June")
    b.at(2026, 12, 31, 23, 59)
    b.check("New Year's Eve", b.get("Clk.nDate"), 1231)
    b.run(120)
    b.check("two minutes later", b.get("Clk.nDate"), 101)
    b.sc("Holiday", True)
    for (y, m, d), use in (((2026, 6, 1), True), ((2026, 6, 6), False), ((2026, 7, 7), True), ((2026, 5, 1), False), ((2026, 12, 24), False), ((2026, 12, 28), True)):
        b.at(y, m, d, 12, 0)
        b.sc("Sched", use, when=f"{y}-{m:02}-{d:02} 12:00")
    b.at(2026, 3, 3, 12, 0)
    b.sc("Sched", True, when="3 March")
    b.put("F.Sum.Week.Hol4.D1", 28), b.put("F.Sum.Week.Hol4.M1", 2), b.put("F.Sum.Week.Hol4.D2", 3), b.put("F.Sum.Week.Hol4.M2", 3)
    b.run(1)
    b.sc("Sched", False, when="28 February to 3 March closed")
    b.at(2026, 3, 4, 12, 0)
    b.sc("Sched", True, when="4 March")
    b.put("F.Sum.Week.Hol4.D1", 20), b.put("F.Sum.Week.Hol4.M1", 12), b.put("F.Sum.Week.Hol4.D2", 6), b.put("F.Sum.Week.Hol4.M2", 1)
    b.at(2027, 1, 5, 12, 0)
    b.sc("Sched", False, when="20 December to 6 January closed")
    for k in range(1, 7):
        b.put(f"F.Sum.Week.Hol{k}.M1", 0)
    b.at(2026, 12, 25, 12, 0)
    b.sc("Sched", True, when="25 December with an empty list")
    b.done()


def test_B_FL7(p):
    b = Floor(p, "FL7", 2, "alarm list: newest first, one acknowledgement for list and room, gone when over and acknowledged")
    b.run(60)
    b.put("Sim.CR102.ErrT", 1)
    b.run(60)
    b.put("Sim.CR106.HvFlt", True)
    b.run(1)
    line = lambda k: (b.get(f"F.Sum.Alm.Line{k}.Tag"), b.get(f"F.Sum.Alm.Line{k}.Text"), b.get(f"F.Sum.Alm.Line{k}.Unack"))
    b.check("line 1", line(1), ("CR106", "Heating valve fault", True))
    b.check("line 2", line(2), ("CR102", "Sensor fault", True))
    b.put("F.CR106.Op.Ack", True)
    b.run(1)
    b.check("CR106 acknowledged in the room: line 1", line(1), ("CR102", "Sensor fault", True))
    b.check("line 2", line(2), ("CR106", "Heating valve fault", False))
    b.put("Sim.CR102.ErrT", 0)
    b.run(10)
    b.check("over, not acknowledged: stays", line(1), ("CR102", "Sensor fault", True))
    b.put("F.Sum.AckAll", True)
    b.run(1.5)
    b.check("all acknowledged: one line left", line(1), ("CR106", "Heating valve fault", False))
    b.check("line 2", line(2)[0], "")
    b.put("Sim.Ahu.Fail", True)
    b.run(1.5)
    b.check("fan fault", line(1), ("Floor", "Supply fan fault", True))
    b.done()


def test_C_FL8(p):
    b = Floor(p, "FL8", 3, "a NaN, an infinity and 3E38 in every number of the floor: the PLC runs, the last good value comes back")
    b.put("F.Sum.Op.PDef", 90.0)
    b.run(5)
    names = ["F.Sum.Op." + n for n in "RunOn TSet PDef PLo PHi BandHi BandLo StepUp StepDn StepT FreezeT".split()]
    n = 0
    for name in names + ["F.Sum.PReset.PSp", "Sim.Ahu.PSp", "Sim.Ahu.TSet", "Sim.Oa"]:
        old = b.get(name)
        for v in (NAN, INF, -INF, HUGE):
            b.put(name, v)
            b.run(0.5)
            got = b.get(name)
            n += 1
            if not math.isfinite(got) or abs(got) > 1e13 or (name in names and got != old):
                b.check(f"{name} after {v}", got, old)
    b.check("numbers written", n, 60)
    b.put("F.Sum.Week.Mon.OnH", -500), b.put("F.Sum.Week.Mon.OffH", 32000), b.put("F.Sum.SchedOvr", 77)
    b.run(5)
    b.check("SchedOvr 77 counts as 0", b.get("F.Sum.SchedOvr"), 0)
    b.check("PLC state", p.c.read_state()[0], 5)
    b.done()


def test_A_FL9(p):
    b = Floor(p, "FL9", 1, "no valid clock: the building stays as it was for a minute, then it counts as in use")
    b.run(400)
    b.sc("Run", True)
    b.put("Clk.Fail", True)
    b.run(1)
    b.sc("Sched", True, when="clock lost at 10:00, at once")
    b.run(100)
    b.sc("Sched", True, when="100 s later")
    b.run(0.5)                                                 # the list is drawn once in a PLC cycle, before the other passes of it
    b.check("alarm of the floor", b.get("F.Sum.Alm.Line1.Text"), "No valid clock")
    b.put("Clk.Fail", False)
    b.at(2026, 3, 2, 22, 0)
    b.run(5)
    b.sc("Sched", False, when="22:00")
    b.put("Clk.Fail", True)
    b.run(50)
    b.sc("Sched", False, when="clock lost at 22:00, 50 s")
    b.run(15)
    b.sc("Sched", True, when="65 s")
    b.done()


def test_A_F10(p):
    b = Floor(p, "F10", 1, "duct pressure lost while the unit runs: the reset stands still", CR103=6)
    b.put("Sim.CR103.FixCO2", 1000.0)
    b.put("Sim.CR103.Narrow", 0.7)
    b.run(1200)
    v = b.s("PSp")
    b.sc("MaxDmp", 90.0, 100.0)
    b.put("Sim.Ahu.PLost", True)
    b.run(900)
    b.sc("PSp", v, when="15 min without a duct pressure")
    b.sc("Frozen", True)
    b.done()


def test_A_F13(p):
    b = Floor(p, "F13", 1, "what a client or one lost sample must not do to the unit: its pressure controller set to cascade; the running feedback or the pressure status missing once", CR103=6)
    b.put("Sim.CR103.FixCO2", 1000.0); b.put("Sim.CR103.Narrow", 0.7)
    b.run(1200)
    pr, out = b.s("P"), b.get("Sim.Ahu.PIC01.Out")
    b.put("Sim.Ahu.PIC01.OpMode", 3); b.run(120)
    b.check("cascade written: the mode a minute later", b.get("Sim.Ahu.PIC01.OpMode"), 2)
    b.check("duct pressure against its set value, Pa, + = too high", b.s("P") - b.s("PSp"), -5.0, 5.0)
    b.notes["before, Pa"] = pr
    b.check("speed of the fan, %", b.get("Sim.Ahu.PIC01.Out"), out - 10.0, out + 10.0)
    for name, on, off in (("running feedback", ("nFbLost", 1), None), ("pressure status", ("PLost", True), ("PLost", False))):
        at = b.get("F.CR103.rAhu")
        b.put("Sim.Ahu." + on[0], on[1]); b.run(0.5)
        if off:
            b.put("Sim.Ahu." + off[0], off[1])
        b.run(1.5)
        b.check(f"{name} missing once: the unit has run, s more", b.get("F.CR103.rAhu") - at, 1.0, 2.0)
        b.sc("Frozen", False, when=f"{name} missing once")
    b.put("Sim.Ahu.PLost", True); b.run(8)
    b.sc("Frozen", True, when="no pressure for 8 s")
    b.put("Sim.Ahu.PLost", False); b.run(600)
    b.put("Sim.CR103.Narrow", 0.2); b.run(15)
    for sym in ("nFbLost", "PLost", "LinkOff"):                # one sample every 80 s
        b.run(80)
        b.put("Sim.Ahu." + sym, 1 if sym == "nFbLost" else True); b.run(0.5)
        if sym != "nFbLost":
            b.put("Sim.Ahu." + sym, False)
        b.check(f"airflow alarm of CR103, {sym} once", b.r("CR103", "AlmVav"), False)
    b.run(80)
    b.check("airflow alarm of CR103 after 320 s without its air", b.r("CR103", "AlmVav"), True)
    b.done()


def test_A_F14(p):
    b = Floor(p, "F14", 1, "the alarm of a unit that does not run: one missing answer now and then does not start its 120 s again; no answer at all is no stopped unit", CR103=4)
    b.run(600)
    st = lambda: [b.get(f"F.Sum.Alm.Line{i}.Text") for i in range(1, 7)].count("Air requested, unit does not run")
    b.sc("RunReq", True); b.sc("Run", True)
    b.put("Sim.Ahu.Fail", True); b.run(2)
    b.sc("Run", False, when="the fan stands")
    for _ in range(3):
        b.run(28); b.put("Sim.Ahu.LinkOff", True); b.run(0.5); b.put("Sim.Ahu.LinkOff", False)
    b.run(23.5); b.run(0.5)                                    # the list is drawn once in a PLC cycle
    b.check("alarm after 111 s", st(), 0)
    b.run(15.5); b.run(0.5)
    b.check("alarm after 127 s, three answers missing on the way", st(), 1)
    b.check("it stands now", b.get("F.Sum.fbStart.Q"), True)
    b.put("Sim.Ahu.LinkOff", True); b.run(4)
    b.check("no answer for 4 s: it stands", b.get("F.Sum.fbStart.Q"), True)
    b.run(3)
    b.check("no answer for 7 s: it is gone", b.get("F.Sum.fbStart.Q"), False)
    b.run(200)
    b.check("no answer for 207 s: none", b.get("F.Sum.fbStart.Q"), False)
    b.put("Sim.Ahu.LinkOff", False)
    b.delay_of("F.Sum.fbStart.Q", 120.0)
    b.done()


def test_A_F11(p):
    b = Floor(p, "F11", 1, "week and holidays are edited in a copy: nothing changes before Apply, and an entry that cannot be is refused")
    b.put("F.Sum.WeekGet", True)
    b.run(1)
    for n, v in (("D1", 2), ("M1", 1), ("D2", 26), ("M2", 12)):
        b.put("F.Sum.WeekEd.Hol3." + n, v)
    b.run(5)
    b.sc("Sched", True, when="half typed: 2 January to 26 December")
    b.put("F.Sum.WeekEd.Hol3.M2", 13)
    b.put("F.Sum.WeekSet", True)
    b.run(1)
    b.check("month 13 refused", b.get("F.Sum.Week.Hol3.M2"), 12)
    b.check("and said", b.get("F.Sum.WeekBad"), True)
    for n, v in (("D1", 2), ("M1", 3), ("D2", 6), ("M2", 3)):
        b.put("F.Sum.WeekEd.Hol3." + n, v)
    b.put("F.Sum.WeekSet", True)
    b.run(1)
    b.sc("Sched", False, when="2 to 6 March applied")
    b.put("F.Sum.Week.Hol3.M2", 13)
    b.run(1)
    b.sc("Sched", True, when="month 13 written past the page: the entry does not count")
    b.done()


def test_B_F12(p):
    b = Floor(p, "F12", 2, "acknowledge in the pass of a new alarm; an alarm before the clock is there gets its time later; a fan fault can be reset")
    b.put("Cold", True)
    b.p.wait(f"{b.base}.Cold", False, 10)
    b.put("Clk.Fail", True)
    b.put("Sim.CR102.HvFlt", True)
    b.run(2)
    b.check("no time yet", b.get("F.Sum.Alm.Line1.Time_"), "")
    b.put("Clk.Fail", False)
    b.run(2)
    b.run(0.5)                                                 # the list is drawn once in a PLC cycle
    b.check("the time came", len(b.get("F.Sum.Alm.Line1.Time_")), 10, 31)
    b.put("F.CR102.Op.Ack", True)
    b.put("Sim.CR102.CvFlt", True)
    b.run(1)
    b.check("line 1 is the new alarm", b.get("F.Sum.Alm.Line1.Text"), "Cooling valve fault")
    b.check("line 2 is acknowledged", b.get("F.Sum.Alm.Line2.Unack"), False)
    b.put("F.Sum.SchedOvr", 1)
    b.run(60)
    b.put("Sim.Ahu.Fail", True)
    b.run(2)
    b.sc("Run", False, when="fan fault")
    b.put("Sim.Ahu.Fail", False)
    b.run(60)
    b.sc("Run", False, when="fault over, not reset")
    b.put("Sim.Ahu.SF01.OpReset", True)
    b.run(60)
    b.sc("Run", True, when="after the reset")
    b.done()


# ------------------------------------------------------------------------------------------------ what a second reader found (in the CODESYS build)
def test_1_Z1(p):
    b = Bench(p, "Z1", 1, "wrong but possible limits written into a valve controller: shut in the dead band, free when wanted", People=2, FixRH=30.0)
    b.run(1)
    for c, v, want, out in (("HvPid", "A.Hv", 19.0, 25.0), ("CvPid", "A.Cv", 26.0, 22.5)):
        for n, x in (("OutLo", 60.0), ("OutHi", 70.0), ("PvHi", 5.0), ("SpHi", 10.0), ("SpRate", 0.001), ("Td", 5000.0)):
            b.put(f"A.{c}.{n}", x)
        b.sim(FixT=want)
        b.run(7200)
        b.check(f"{v}, {want} °C for two hours", b.get(v), 95.0, 100.0)
        b.put(f"A.{c}.OutLo", 60.0)
        b.sim(FixT=22.5)
        b.run(300)
        b.check(f"{v}, dead band", b.get(v), 0.0)
        b.check(f"{c}: least output", b.get(f"A.{c}.OutLo"), 0.0)
    b.done()


def test_2_Z9(p):
    b = Bench(p, "Z9", 2, "a valve that the operator shut by hand is not shown as held by the guard or the other valve", People=2, FixT=26.0, FixRH=60.0)
    b.run(1)                                                  # the first pass gives the controllers their settings
    b.put("A.CvPid.OpMode", 1)
    b.put("A.CvPid.OpOut", 0.0)
    b.run(1500)
    b.hc("GuardOn", True)
    b.hc("Guard", False)
    b.hc("AlmCond", False)
    b.put("A.CvPid.OpMode", 2)
    b.run(300)
    b.hc("Guard", True, when="automatic again")
    b.put("A.HvPid.OpMode", 1)
    b.put("A.HvPid.OpOut", 0.0)
    b.put("A.CvPid.OpMode", 1)
    b.put("A.CvPid.OpOut", 40.0)
    b.sim(FixT=19.0, FixRH=20.0)
    b.run(1500)
    b.check("cooling by hand", b.get("A.Cv"), 40.0)
    b.hc("Ilk", False)
    b.put("A.HvPid.OpMode", 2)
    b.run(5)
    b.hc("Ilk", True, when="heating automatic: the cooling by hand holds it shut")
    b.done()


def test_3_Z5(p):
    b = Bench(p, "Z5", 3, "trend: points from before a long gap would stand at a wrong time, so they go")
    points = lambda: b.h("PtsT").count(",")
    b.run(3600)
    n = points()
    b.check("points after an hour", n, 19, 22)
    b.put("A.fbTrend.tLast", 9000.0)
    b.run(181)
    b.check("the clock jumps while the program runs: nothing goes", points(), n + 1, n + 2)
    b.put("A.fbTrend.xFirst", True)                           # as after a start
    b.put("A.fbTrend.tLast", 9000.0)
    b.run(181)
    b.check("points after a gap", points(), 1, 2)
    b.run(1800)
    b.check("points 30 min later", points(), 10, 12)
    b.sim(ErrT=1)
    b.put("A.SnT.Seen", False)                                # as after a start with a dead sensor
    b.put("A.fbTrend.xFirst", True)
    b.run(2)
    b.check("dead sensor, short stop: the points stay", points(), 10, 12)
    b.put("A.fbTrend.tLast", 9000.0)
    b.run(2)
    b.check("dead sensor, long stop: no old curve", points(), 0)
    b.done()


def test_A_Z3(p):
    b = Floor(p, "Z3", 1, "no airflow signal is no 0 l/s; a lost pressure signal is no stopped unit; the first pass already knows that the building is in use")
    b.check("CR101 in the first pass: standby", b.r("CR101", "Mode"), 2)
    b.check("the week's copy for the page is filled", b.get("F.Sum.WeekEd.Mon.OffH"), b.get("F.Sum.Week.Mon.OffH"))
    b.run(400)
    b.sc("nQ", 8)
    b.put("Sim.CR101.ErrQ", True)
    b.run(1)
    b.sc("nQ", 7)
    for r in ROOMS:
        b.put(f"Sim.{r}.ErrQ", True)
    b.run(1)
    b.sc("nQ", 0)
    b.put("Sim.Ahu.PLost", True)
    b.run(300)
    b.sc("Link", True, when="pressure lost")
    b.sc("POk", False)
    b.sc("TSupOk", True)
    b.sc("Run", True)
    b.done()


def test_B_Z11(p):
    b = Floor(p, "Z11", 2, "alarm list: no old time while the clock is lost; a spoiled counter hides nothing")
    line = lambda i, n: b.get(f"F.Sum.Alm.Line{i}.{n}")
    b.run(5)
    b.put("Clk.Fail", True)
    b.run(300)
    b.put("Sim.CR104.HvFlt", True)
    b.run(1)
    b.check("time of the valve fault", line(1, "Time_"), "no valid clock")
    b.put("Clk.Fail", False)
    b.put("Sim.CR104.HvFlt", False)
    b.put("F.Sum.AckAll", True)
    b.run(2)
    b.put("F.Sum.AckAll", True)
    b.run(2)
    b.check("list empty", b.get("F.Sum.Alm.nAct"), 0)
    b.put("F.Sum.Alm.nNo", 4294967295)
    b.put("Sim.CR105.CvFlt", True)
    b.run(1)
    b.put("F.Sum.AckAll", True)
    b.run(1)
    b.put("Sim.CR106.CvFlt", True)
    b.put("F.Sum.Alm.nNo", 4294967295)
    b.run(1)
    b.check("two alarms with the same number: two lines", sorted([line(1, "Tag"), line(2, "Tag")]), ["CR105", "CR106"])
    b.put("Sim.CR106.CvFlt", False)
    b.put("F.Sum.AckAll", True)
    b.run(1)
    b.check("line 1, acknowledged", [line(1, "Tag"), line(1, "Text")], ["CR105", "Cooling valve fault"])
    for r in ROOMS[1:]:
        b.put(f"Sim.{r}.HvFlt", True)
    b.run(1)
    b.put("F.Sum.Alm.nNo", 0x3FFFF1)
    b.put("Sim.CR101.HvFlt", True)
    b.run(1)
    b.check("the counter starts again: a new alarm is on top of seven older ones", line(1, "Tag"), "CR101")
    b.done()


# ------------------------------------------------------------------------------------------------ A4d: what a client writes past the inputs
ROOM_L = ["rOvrAge", "rStab", "rAhu", "SnT.rAge", "SnT.rFlat", "SnC.rAge", "SnH.rFlat", "fbTrend.rAcc", "fbTrend.tLast", "fbDewOn.ET", "fbTemp.ET", "fbVav.ET", "fbLink.ET",
          "fbRogue.ET", "HvPid.rI", "HvPid.rD", "HvPid.rSp", "HvPid.rSimX", "CvPid.rI", "CvPid.rSp"]
ROOM_R = ["rHLet", "rCLet", "rUpRef", "rHold", "Hv", "Cv", "rP", "H.Q", "H.Damper", "H.TSup", "H.T", "QSp", "SnT.V", "SnT.rRef", "SnT.rStart", "SnT.Lo", "SnT.Hi", "SnT.LimH", "SnT.A.Pv", "SnT.A.BadLo", "SnT.A.FiltT",
          "SnC.V", "SnC.Hi", "SnC.A.Pv", "SnH.V", "SnH.Hi", "SnH.A.Pv", "fbTrend.aTmp[3]", "fbTrend.aH[3]", "fbTrend.aC[3]", "fbOp.aOld[2]", "fbOp.aOld[39]", "fbCfg.aOld[1]",
          "HvPid.Out", "HvPid.Sp", "HvPid.PvUsed", "HvPid.OpOut", "HvPid.OutHi", "HvPid.PvLo", "HvPid.Kp", "CvPid.Out", "CvPid.OutLo", "CvPid.Ti"]
FLOOR_L = ["F.Sum.fbClk.ET", "F.Sum.fbStart.ET", "F.Sum.PReset.fbRun.ET", "Clk.Utc", "Sim.Ahu.P", "Sim.Ahu.TSup", "Sim.Ahu.rN", "Sim.Ahu.PIC01.rI", "Sim.Ahu.fbFb.ET", "Sim.CR101.Q", "Sim.CR108.Q", "Clock.rAcc", "Clock.MT", "Clock.RunTo"]
FLOOR_R = ["F.Sum.rOn", "F.Sum.rDmp", "F.Sum.rQ", "F.Sum.H.P", "F.Sum.H.TSup", "F.Sum.PReset.PSp", "F.Sum.PReset.rT", "F.Sum.PReset.LastStep", "F.Sum.AggT.rSum", "F.Sum.AggT.rLo", "F.Sum.AggC.rHi",
           "F.Sum.fbOp.aOld[1]", "Sim.Oa", "Sim.Ahu.FixT", "Sim.Ahu.QNom", "Sim.Ahu.PIC01.Out", "Sim.Ahu.PIC01.PvUsed", "Clock.TS"]
MODEL_L = ["T", "CO2", "X", "Q", "Pos", "HvPos", "CvPos"]
MODEL_R = ["Gain", "XAdd", "Narrow", "AddDmp", "AddQ", "FixT", "FixCO2", "FixRH", "rTick"]


def memory(b, names, sane):
    """one after the other: NaN, both infinities, 3E38; after one pass the number is one again and the outputs are inside their limits"""
    bad = []
    for n in names:
        for v in (NAN, INF, -INF, HUGE):
            mt = b.get("Clock.MT")
            b.put(n, v)
            if ".fbTrend.a" in n:                             # a point is looked at when the curve is drawn, every 180 s: draw now
                b.put(n[:n.index("fbTrend")] + "fbTrend.xNew", True)
            if n in ("Clock.MT", "Clock.RunTo"):              # nothing runs while they are no number: the clock starts again, the test goes on from there
                time.sleep(0.2)
                g, s = b.get(n), sane()
                b.put("Clock.MT", mt)
                b.put("Clock.RunTo", mt)
            else:
                b.run(0.5)
                g, s = b.get(n), sane()
            if not math.isfinite(g) or abs(g) > 1.1e13 or s:
                bad.append(f"{n} after {v}: {g} {s}")
                b.put(n, 0.0)
                b.run(0.5)
    b.notes["numbers written"] = len(names)
    b.check("numbers that stayed wrong", bad, [])


def room_sane(b):
    hv, cv, q = b.get("A.Hv"), b.get("A.Cv"), b.get("A.QSp")
    ok = 0.0 <= hv <= 100.0 and 0.0 <= cv <= 100.0 and 0.0 <= q <= QMAX and not (hv > 0.0 and cv > 0.0)
    return "" if ok else f"Hv {hv} Cv {cv} QSp {q}"


def kept(b, rows):
    """each input of a library block that nobody uses here, written once by a client: the names of those that keep it after the next call"""
    out = []
    for n, bad, good in rows:
        b.put(n, bad); b.run(1)
        v = b.get(n)
        if (abs(v - good) > 1e-4) if isinstance(good, float) else v != good:
            out.append(f"{n} = {v}"); b.put(n, good)
    return out


def test_6_L30(p):
    b = Bench(p, "L30", 6, "an input of a library block that the room does not use, written once by a client: back in the next pass", FixT=20.0)
    b.op(ModeOvr=1); b.run(120)
    pid = [("Sim", True, False), ("SafeOut", 80.0, 0.0), ("BadAct", 0, 1), ("DevDly", 1.0e6, 60.0), ("Td", 1.0e4, 0.0), ("OutLo", 50.0, 0.0), ("OutHi", 10.0, 100.0), ("PvHi", 1000.0, 50.0), ("SpRate", 0.01, 0.0)]
    ana = [("Sim", True, False), ("SimVal", 35.0, 0.0), ("Supp", True, False), ("SubstMode", 1, 0), ("SubstVal", 35.0, 0.0), ("DlyHHLL", 1.0e6, 2.0), ("FiltT", 1.0e6, 2.0)]
    rows = [(f"A.{c}.{n}", x, y) for c, l in (("HvPid", pid), ("CvPid", pid), ("SnT.A", ana), ("SnC.A", ana), ("SnH.A", ana)) for n, x, y in l] + [("A.HvPid.Dir", True, False), ("A.CvPid.Dir", False, True)]
    b.check(f"{len(rows)} inputs of the room, those that kept it", kept(b, rows), [])
    b.done()


def test_6_A4d(p):
    b = Bench(p, "A4d", 6, "A4d: NaN, infinity and 3E38 into what a room remembers, the insides of the library's blocks included", People=2, Gain=2200.0)
    b.run(1800)
    memory(b, ["A." + n for n in ROOM_L + ROOM_R] + ["Sim." + n for n in MODEL_L + MODEL_R], lambda: room_sane(b))
    b.sim(Gain=0.0)
    b.run(7200)
    b.hc("T", 20.0, 25.0, when="two hours later")
    b.hc("nAlm", 0, when="two hours later")
    b.check("both valves open, latched", b.get("A.BothOpen"), False)
    b.done()


def test_6_G1(p):
    b = Bench(p, "G1", 6, "a number thrown away in the memory of the room starts again where it was: hold, forced time, valves", People=2, Gain=0.0)
    b.run(1800)
    b.sim(People=0)
    b.run(300)
    for v in (NAN, INF, HUGE):
        h = b.h("Hold")
        b.put("A.rHold", v)
        b.run(1)
        b.check(f"{v}: nobody moves, the hold goes on", b.h("Hold"), h - 5.0, h)
        b.hc("Mode", 1)
    b.op(ModeOvr=2)
    b.run(3600)
    for v in (NAN, INF, HUGE):
        b.put("A.rOvrAge", v)
        b.run(1)
        b.hc("OvrLeft", 2.98, 3.0, when=f"{v}: forced mode, an hour gone")
    b.op(ModeOvr=1)
    b.sim(FixT=20.9)
    b.put("A.HvPid.OpMode", 1)
    b.put("A.HvPid.OpOut", 40.0)
    b.run(5)
    for v in (NAN, INF, HUGE):
        b.put("A.HvPid.OpMode", 1)
        b.put("A.HvPid.OpOut", 40.0)
        b.run(5)
        b.put("A.HvPid.OpMode", 2)
        b.put("A.Hv", v)
        b.run(0.5)
        b.check(f"{v}: heating valve, from by hand to automatic", b.get("A.Hv"), 38.0, 42.0)
    b.done()


def test_6_G4(p):
    b = Bench(p, "G4", 6, "a setting that was put back or cut shows for a minute")
    b.run(120)
    b.hc("ParCut", False)
    for what, n, v in (("no number", "A.Op.HOcc", NAN), ("outside its limits", "A.Cfg.TempDev", 90.0), ("no number in a controller", "A.HvPid.Kp", INF)):
        b.put(n, v)
        b.run(1)
        b.hc("ParCut", True, when=what)
        b.run(62)
        b.hc("ParCut", False, when="a minute later")
    b.done()


def test_C_GF(p):
    b = Floor(p, "GF", 3, "the floor: pressure set value and run-on start again where they were; a setting put back shows", at=(2026, 3, 2, 21, 0), CR103=2)
    b.run(1800)
    for v in (NAN, INF, HUGE):
        b.put("F.Sum.PReset.PSp", 131.0)
        b.run(1)
        b.put("F.Sum.PReset.PSp", v)
        b.run(0.5)
        b.sc("PSp", 125.0, 135.0, when=f"{v} in it")
    b.put("Sim.CR103.People", 0)
    b.until(lambda: b.r("CR103", "Mode") != 1, 1800)
    b.run(300)
    for v in (NAN, INF, HUGE):
        o = b.s("RunOnLeft")
        b.put("F.Sum.rOn", v)
        b.run(1)
        b.sc("RunOnLeft", o - 5.0, o, when=f"{v} in the run-on")
        b.sc("RunReq", True)
    b.run(70)
    b.sc("ParCut", False)
    b.put("F.Sum.Op.StepT", NAN)
    b.run(1)
    b.sc("ParCut", True, when="a setting that was no number")
    b.done()


def test_C_A4dF(p):
    b = Floor(p, "A4dF", 3, "A4d: the same for the floor, its clock and the air handling unit")
    b.run(400)

    def sane():
        ps, o = b.get("F.Sum.PReset.PSp"), b.get("Sim.Ahu.PIC01.Out")
        return "" if 0.0 <= ps <= 400.0 and 0.0 <= o <= 100.0 else f"PSp {ps} fan {o}"
    memory(b, FLOOR_L + FLOOR_R, sane)
    b.done()
