"""tc.sh test <AMS NetId> devlib_tests.py : the device library on the runtime. The lanes run at the same time, one device each.
Real time, except where a test says so: TM2, TM3 and TP2 get TS from the test (block seconds), the plant runs SPEED passes a cycle."""
import json
import math
import time

PARALLEL = True
CYC = 0.1


class Dev:
    """one device of MAIN, with the record of one test"""

    def __init__(self, p, tag, what):
        self.p, self.t = p, f"MAIN.{tag}".rstrip(".")
        self.rec = {"library": p.get("MAIN.sLib"), "stimulus": what, "samples": [], "checks": []}

    def get(self, pin):
        return self.p.get(f"{self.t}.{pin}")

    def set(self, **k):
        for pin, v in k.items():
            self.p.set(f"{self.t}.{pin}", v)

    def pulse(self, pin):
        """an operator pulse; back when the block has taken it and has seen it gone"""
        self.p.set(f"{self.t}.{pin}", True)
        end = time.time() + 2
        while self.get(pin) and time.time() < end:
            time.sleep(0.01)
        time.sleep(1.5 * CYC)

    def ok(self, what, good, *pins):
        seen = {x: self.get(x) for x in pins}
        self.rec["checks"].append({"check": what, "ok": bool(good), "seen": seen})

    def eq(self, what, **want):
        time.sleep(1.5 * CYC)
        self.ok(what, all(self.get(k) == v for k, v in want.items()), *want)

    def clock(self, ts=CYC):
        """a stopwatch on the clock of the PLC: cycles x ts. The clocks of a user-mode runtime follow its cycles, not the wall"""
        c0 = self.p.get("MAIN.nCycle")
        return lambda: (self.p.get("MAIN.nCycle") - c0) * ts

    def until(self, what, cond, secs, lo=0.0, ts=CYC, clock=None):
        """cond() true between lo and secs from now, or from the start of the given clock"""
        clock = clock or self.clock(ts)
        last, seen = None, time.time()
        while True:
            hit, t = cond(), clock()
            if t != last:
                last, seen = t, time.time()
            elif time.time() - seen > 5:
                raise RuntimeError("the PLC does not count cycles any more")
            if hit or t > secs:
                break
            time.sleep(0.005)
        self.rec["checks"].append({"check": what, "ok": bool(hit) and t >= lo, "after_s": round(t, 2), "allowed_s": [round(lo, 2), round(secs, 2)]})
        return t

    def cycles(self, what, pin, want, most=2):
        """the pin has the value within one cycle; most 2: the write itself falls into a running cycle"""
        c0 = self.p.get("MAIN.nCycle")
        while self.get(pin) != want and self.p.get("MAIN.nCycle") - c0 <= most:
            pass
        n = self.p.get("MAIN.nCycle") - c0
        self.rec["checks"].append({"check": what, "ok": self.get(pin) == want and n <= most, "cycles": n})

    def watch(self, secs, *pins):
        """samples of every PLC cycle; the largest step of the first pin between two samples"""
        rows, t0, c = [], time.time(), None
        while time.time() - t0 < secs:
            n = self.p.get("MAIN.nCycle")
            if n != c:
                c = n
                rows.append([round(time.time() - t0, 2)] + [self.get(x) for x in pins])
            time.sleep(0.01)
        self.rec["samples"] += [dict(zip(("t",) + pins, r)) for r in rows]
        return max([abs(b[1] - a[1]) for a, b in zip(rows, rows[1:])] or [9e9])


def case(tag, what):
    """a test function(d) becomes test(p); prints its record as one line for results.py; fails when a check failed"""
    def wrap(f):
        def test(p):
            d = Dev(p, tag, what)
            try:
                f(d)
            finally:
                bad = [c for c in d.rec["checks"] if not c["ok"]]
                d.rec["verdict"] = "pass" if d.rec["checks"] and not bad else "fail"
                print("@" + f.__name__[5:] + " " + json.dumps(d.rec), flush=True)
            assert not bad, "; ".join(json.dumps(c) for c in bad)
        return test
    return wrap


def motor(d, mode=0, **k):
    """healthy, stopped, no latch, no start in the history"""
    d.set(OpMode=0, RunFb=False, OvlOk=True, LocRem=True, LocStart=False, LocStop=True, Sim=False, AutoCmd=False, MaxStarts=0, **k)
    for i in range(1, 5):
        d.set(**{f"SafIlk{i}": True, f"PrcIlk{i}": True, f"Perm{i}": True})
    d.p.c.write_list_by_name({f"{d.t}.aAge[{i}]": 1.0e9 for i in range(1, 33)})  # the history is persistent: the starts of the last run are in it
    time.sleep(2 * CYC)
    d.pulse("OpReset")
    d.set(OpMode=mode)
    d.eq("start of the test: healthy and off", Fault=False, Tripped=False, FirstOut=0, RunCmd=False)


# ---------------------------------------------------------------------------------------------------------------- MOTOR, TM1
@case("TM1", "Man start with the feedback blocked; later the feedback lost while running")
def test_TM1_M1(d):
    motor(d, 1)
    d.set(OpStart=True)
    d.until("fault 1 at 5 s", lambda: d.get("Fault"), 5.6, 4.5)
    d.eq("code 1, off", FaultCode=1, Out=False)
    d.pulse("OpReset"); d.eq("reset: healthy, stays off in Man", Fault=False, FaultCode=0, Out=False)
    d.pulse("OpStart"); d.set(RunFb=True); d.eq("runs", Out=True, Running=True, Fault=False)
    time.sleep(1)
    d.set(RunFb=False)
    d.until("fault 3 at 1 s", lambda: d.get("Fault"), 1.3, 0.8)
    d.eq("code 3, off", FaultCode=3, Out=False)
    d.pulse("OpReset"); d.eq("reset: stays off", Fault=False, Out=False)


@case("TM1", "Auto; PrcIlk2 0, 0.5 s later SafIlk1 0; both healed; reset")
def test_TM1_M2(d):
    motor(d, 2)
    d.set(AutoCmd=True, RunFb=True); d.eq("runs", Out=True)
    d.set(PrcIlk2=False); d.cycles("off in one cycle", "Out", False)
    d.set(RunFb=False); time.sleep(0.5)
    d.set(SafIlk1=False); d.eq("first-out stays 6, tripped", FirstOut=6, Tripped=True)
    d.set(SafIlk1=True, PrcIlk2=True); time.sleep(0.5)
    d.eq("healed: still off", Out=False, Tripped=True, FirstOut=6)
    d.pulse("OpReset"); d.eq("reset: Auto runs again, first-out cleared", Tripped=False, Out=True, FirstOut=0)


@case("TM1", "Auto, Man stop, Local start, PrcIlk1 0, SafIlk1 0")
def test_TM1_M3(d):
    motor(d, 2)
    d.set(AutoCmd=True, RunFb=True); d.eq("Auto runs", Out=True, Mode=2)
    d.set(OpMode=1); d.eq("to Man: still runs", Out=True, Mode=1)
    d.pulse("OpStop"); d.set(RunFb=False); d.eq("Man stop", Out=False)
    d.set(LocStart=True); time.sleep(0.2); d.set(LocRem=False); d.eq("a button held on entering Local does not start", Mode=3, Out=False)
    d.set(LocStart=False); d.set(LocStop=False); time.sleep(0.2); d.set(LocStop=True, RunFb=False); d.eq("local stop", Out=False)
    d.set(LocStart=True); time.sleep(0.2); d.set(LocStart=False, RunFb=True); d.eq("local start", Out=True)
    d.set(PrcIlk1=False, Perm1=False); time.sleep(0.5); d.eq("Local runs on PrcIlk1 0", Out=True, Tripped=False)
    d.set(SafIlk1=False); d.cycles("SafIlk1 stops in one cycle", "Out", False); d.set(RunFb=False)
    d.eq("tripped, first-out 1", Tripped=True, FirstOut=1)


@case("TM1", "faults 2 and 4, a held start button, a missing permissive, a trip while stopped")
def test_TM1_M6(d):
    motor(d, 1)
    d.set(RunFb=True); d.until("fault 2 at 5 s with feedback while off", lambda: d.get("FaultCode") == 2, 5.4, 4.8)
    d.pulse("OpReset"); d.eq("reset refused, the cause is there", Fault=True)
    d.set(RunFb=False); time.sleep(0.2); d.pulse("OpReset"); d.eq("reset", Fault=False)
    d.set(OvlOk=False); d.cycles("overload: fault at once", "Fault", True); d.eq("code 4", FaultCode=4)
    d.pulse("OpReset"); d.eq("reset refused", Fault=True)
    d.set(OvlOk=True); time.sleep(0.2); d.pulse("OpReset"); d.eq("reset", Fault=False, Unack=False)
    d.set(Perm1=False); d.pulse("OpStart"); d.eq("a permissive refuses the start", Out=False)
    d.set(Perm1=True); time.sleep(0.3); d.eq("and it is not remembered", Out=False)
    d.pulse("OpStart"); d.set(RunFb=True, Perm1=False); time.sleep(0.3); d.eq("a permissive does not stop", Out=True)
    d.set(LocRem=False, LocStart=True); d.eq("Local keeps the run state", Out=True)
    d.set(SafIlk2=False); time.sleep(0.2); d.set(RunFb=False, SafIlk2=True); d.pulse("OpReset"); time.sleep(0.5)
    d.eq("a held start button does not start after a trip and reset", Out=False, Tripped=False)
    d.set(SafIlk3=False); d.eq("first-out of a trip while stopped", FirstOut=3, Tripped=True, Unack=True)
    d.pulse("OpAck"); d.eq("acknowledged, still tripped", Unack=False, Tripped=True)


@case("TM1", "Auto: overload with a contactor that stays in; the overload heals, reset")
def test_TM1_M8(d):
    motor(d, 2)
    d.set(AutoCmd=True, RunFb=True); time.sleep(0.3); d.set(OvlOk=False); d.eq("fault 4", FaultCode=4, Out=False)
    time.sleep(5.6); d.set(OvlOk=True); d.pulse("OpReset"); d.eq("the feedback is still there: now fault 2, no start", Fault=True, FaultCode=2, Out=False)
    d.set(RunFb=False); time.sleep(0.2); d.pulse("OpReset"); d.eq("contactor out: reset, Auto starts", Fault=False, FaultCode=0, Out=True)


@case("TM1", "restart while the old feedback is still there, then a slow run-up; overload behind a fault 1")
def test_TM1_FB(d):
    motor(d, 1)
    d.pulse("OpStart"); d.set(RunFb=True); time.sleep(0.4); d.pulse("OpStop"); d.eq("stopped, the feedback lags", Out=False, Running=True)
    d.pulse("OpStart"); time.sleep(0.4); d.set(RunFb=False); time.sleep(2.5)
    d.eq("2.5 s without feedback in a run-up: no fault", Fault=False, Out=True)
    d.set(RunFb=True); time.sleep(0.4); d.set(RunFb=False); d.until("now seen, so lost at 1 s", lambda: d.get("Fault"), 1.4, 0.8); d.eq("code 3", FaultCode=3)
    d.set(RunFb=True); d.pulse("OpReset"); d.pulse("OpStart"); time.sleep(5.5); d.eq("the old feedback never dropped: accepted", Fault=False, Out=True)
    d.set(RunFb=False); d.until("and its loss counts 1 s", lambda: d.get("Fault"), 1.4, 0.8)
    d.pulse("OpReset"); d.pulse("OpStart"); d.until("no feedback: fault at 5 s", lambda: d.get("Fault"), 5.6, 4.5); d.eq("code 1", FaultCode=1)
    d.set(OvlOk=False); d.pulse("OpReset"); d.eq("reset with the overload tripped: the code says so", Fault=True, FaultCode=4)
    d.set(OvlOk=True); time.sleep(0.2); d.pulse("OpReset"); d.eq("reset", Fault=False, FaultCode=0)


@case("TM1", "Sim on and off, also while running; status bits")
def test_TM1_SIM(d):
    motor(d, 1)
    n = d.get("Starts")
    d.set(Sim=True, OvlOk=False); d.set(OpStart=True)
    d.until("simulated feedback after 1 s", lambda: d.get("Running"), 1.4, 0.9)
    d.eq("contactor held off, no fault, counters frozen", Out=False, RunCmd=True, Fault=False, Starts=n)
    d.eq("status: on, Man, Sim", Status=1 + 8 + 32)
    d.set(OvlOk=True, RunFb=True); d.set(Sim=False); time.sleep(1.5); d.eq("Sim off while running: no fault", Fault=False, Out=True)
    d.set(Sim=True, RunFb=False); time.sleep(2.5); d.eq("Sim on while running: no fault", Fault=False, RunCmd=True)
    d.set(MaxStarts=33); d.eq("MaxStarts above the history: ParLim and bit 10", ParLim=True, Status=1 + 8 + 32 + 1024)
    d.set(MaxStarts=-1); d.eq("below 0", ParLim=True, StartInh=False)
    d.set(MaxStarts=32, FbTime=0.0); d.eq("FbTime below one cycle", ParLim=True)


def restart(d):
    d.pulse("OpStop"); d.pulse("OpStart")


def shown(d, good, bad):
    """each parameter that cannot work shows ParLim and bit 10; with the good one back both are gone"""
    d.set(**good); d.eq("nothing to show", ParLim=False)
    for pin, v in bad:
        d.set(**{pin: v}); time.sleep(1.5 * CYC); d.ok(f"{pin} = {v}: shown", d.get("ParLim") and d.get("Status") & 1024, pin, "ParLim")
        d.set(**{pin: good[pin]}); d.eq("good again", ParLim=False)


@case("TM1", "a parked StartWin: from 1E9 s on there is no start limit, and that shows; just below it counts; a negative one counts as 3600 s")
def test_TM1_M9(d):
    none = {f"aAge[{i}]": 1.0e9 for i in range(1, 33)}
    motor(d, 1, FbTime=1000.0)
    for win in 1.0e11, 1.0e9:
        d.set(StartWin=win, MaxStarts=2, **none); d.eq(f"StartWin {win:g}: shown", ParLim=True, StartInh=False)
        d.pulse("OpStart"); restart(d); restart(d); restart(d); d.eq("four starts, limit 2: all accepted", RunCmd=True, StartInh=False); d.pulse("OpStop")
    for win, par in (9.9e8, False), (0.0, True), (-1.0, True):
        d.set(StartWin=win, **none); d.eq(f"StartWin {win:g}, no start yet: no limit", StartInh=False, ParLim=par)
        d.pulse("OpStart"); restart(d); d.eq("second start", RunCmd=True, StartInh=True)
        restart(d); d.eq("third start refused", RunCmd=False, StartInh=True)
    d.ok("the window of a negative one is 3600 s", 3500 < d.get("StartWait") <= 3600, "StartWait")
    d.set(StartWin=3600.0, FbTime=5.0, MaxStarts=0, **none)


@case("TM1", "every parameter of the motor that cannot work is shown")
def test_TM1_M11(d):
    motor(d, 0)
    shown(d, dict(FbTime=5.0, FbLoss=1.0, MaxStarts=6, StartWin=3600.0, MaintHrs=4000.0, MaintStarts=10000),
          (("FbTime", -1.0), ("FbLoss", -1.0), ("MaxStarts", -1), ("MaxStarts", 33), ("StartWin", -1.0), ("StartWin", 1.0e11), ("MaintHrs", -1.0), ("MaintStarts", -1), ("StartWin", 0.0)))
    d.set(MaxStarts=0, rSecSvc=3.6e6, StartsSvc=50); d.set(MaintHrs=1.0); d.eq("1000 h, interval 1 h: due", MaintDue=True)
    d.set(MaintHrs=0.0); d.eq("interval 0: not watched, nothing to show", MaintDue=False, ParLim=False)
    d.set(MaintStarts=50); d.eq("50 starts, interval 50: due", MaintDue=True); d.set(MaintStarts=0); d.eq("interval 0: not watched", MaintDue=False, ParLim=False)


@case("TM1", "starts in Sim are not in the start history; leaving Sim with the command on closes the contactor and is a start")
def test_TM1_M10(d):
    motor(d, 1, StartWin=3600.0, FbTime=1000.0); d.set(**{f"aAge[{i}]": 1.0e9 for i in range(1, 33)}); d.set(MaxStarts=2, Sim=True)
    d.pulse("OpStart"); restart(d); restart(d); d.eq("three starts in Sim", RunCmd=True, StartInh=False, Out=False); d.ok("history empty", d.get("aAge[1]") >= 1.0e9, "aAge[1]")
    d.set(Sim=False); d.eq("Sim off while running: the contactor closes", RunCmd=True, Out=True); d.ok("that is a start", d.get("aAge[1]") < 10 and d.get("aAge[2]") >= 1.0e9, "aAge[1]")
    restart(d); d.eq("second real start: limit", RunCmd=True, StartInh=True)
    d.set(Sim=True); time.sleep(0.3); d.eq("Sim on while running", RunCmd=True, Out=False)
    d.set(Sim=False); d.eq("Sim off again would be the third start: refused, off", RunCmd=False, Out=False, Fault=False)
    d.set(**{f"aAge[{i}]": 1.0e9 for i in range(1, 33)}); d.set(FbTime=5.0, MaxStarts=0)


@case("TM1", "Sim switched off on a motor that runs in Sim is a start: a missing permissive or an interlock refuses it like any other")
def test_TM1_M12(d):
    for mode in 1, 2:
        for pin in "Perm1", "PrcIlk1", "SafIlk1":
            motor(d, 0); d.set(Sim=True, OpMode=mode, AutoCmd=mode == 2); d.pulse("OpStart"); d.eq(f"mode {mode}: runs in Sim", RunCmd=True, Out=False)
            d.set(**{pin: False}); time.sleep(0.2); d.set(Sim=False); d.eq(f"{pin} missing, Sim off: the contactor stays open", Out=False, RunCmd=False)
            d.set(Sim=True); time.sleep(0.2); d.set(Sim=False); d.eq("and again", Out=False)
    motor(d, 0)


@case("TM1", "a negative number in a delay and in the start history: no supervision that never comes, no motor blocked for years")
def test_TM1_M13(d):
    none = {f"aAge[{i}]": 1.0e9 for i in range(1, 33)}
    motor(d, 1, FbTime=5.0, StartWin=10.0); d.set(MaxStarts=1, **none); t = d.clock(); d.set(OpStart=True); time.sleep(1.0); d.set(**{"fbNoOn.ET": -1.0e9})
    d.until("no feedback: fault, at most one delay later", lambda: d.get("Fault"), 7.0, 4.5, clock=t); d.pulse("OpReset")
    d.set(**{"aAge[1]": -1.0e9}); d.until("the start limit ends after its window", lambda: not d.get("StartInh"), 10.6, 9.0)
    d.set(StartWin=3600.0, MaxStarts=0, **none)


@case("TM2", "StartWin 120 s, 7 starts in 60 s; TS 0.5 from the test: about five times real time")
def test_TM2_M4(d):
    d.set(TS=0.5); motor(d, 1)
    d.set(StartWin=120.0, FbTime=10000.0)  # real starts, without a feedback: no fault in this test
    for i in range(1, 33):
        d.set(**{f"aAge[{i}]": 1e9})
    d.set(MaxStarts=6)
    for i in range(6):
        t0 = time.time(); d.pulse("OpStart"); d.eq(f"start {i + 1}", RunCmd=True); d.pulse("OpStop"); time.sleep(max(0, 1.9 - (time.time() - t0)))
    d.eq("start limit shown", StartInh=True)
    d.pulse("OpStart"); d.eq("7th start refused", RunCmd=False, StartInh=True)
    age = d.get("aAge[6]"); d.ok("inside the window", 50 < age < 120, "aAge[6]", "StartWait")
    d.until("allowed again", lambda: not d.get("StartInh"), 120 - age + 2, 120 - age - 3, 0.5)
    age = d.get("aAge[6]"); d.ok("when the first start is 120 s old", 119.9 < age < 122, "aAge[6]")
    d.pulse("OpStart"); d.eq("7th start accepted", RunCmd=True)
    d.set(MaxStarts=1); time.sleep(0.3); d.eq("the limit does not stop a running motor", RunCmd=True, StartInh=True)


@case("TM3", "hours since service 3999.95, run 4 min; TS 1.0 from the test: about ten times real time")
def test_TM3_M5(d):
    d.set(TS=1.0); motor(d, 1)
    d.set(rSecSvc=3999.95 * 3600, rSec=5000.0 * 3600, StartsSvc=7, Starts=70); d.eq("not due", MaintDue=False)
    t = d.clock(1.0); d.set(OpStart=True, RunFb=True)
    d.until("due after 180 s of running", lambda: d.get("MaintDue"), 184, 176, clock=t)
    while t() < 240:
        time.sleep(0.02)
    d.ok("240 s counted", abs(d.get("rSec") - 5000 * 3600 - 240) < 6, "rSec", "RunHrsSvc")
    d.eq("counted the start, low alarm", Starts=71, StartsSvc=8, Unack=True)
    d.ok("status bit 7", d.get("Status") & 128, "Status")
    d.pulse("OpSvcDone"); d.eq("service done", MaintDue=False, StartsSvc=0, Starts=71)
    d.ok("total hours stay", d.get("RunHrs") > 5000 and d.get("RunHrsSvc") < 0.01, "RunHrs", "RunHrsSvc")
    d.set(StartsSvc=10000); d.eq("due by starts", MaintDue=True)


# ---------------------------------------------------------------------------------------------------------------- VALVE, TV1
def valve(d, **k):
    d.set(Sim=False, AutoCmd=False, OpMode=2, ZSO=False, ZSC=True, Ilk1=True, Ilk2=True, Ilk3=True, Ilk4=True, FailPos=False, TravTime=15.0, **k)
    time.sleep(0.3); d.pulse("OpReset"); d.eq("start of the test: healthy and closed", Fault=False, FirstOut=0, Closed=True, Out=False)


@case("TV1", "Auto open, ZSO stuck at 0")
def test_TV1_V1(d):
    valve(d)
    d.set(AutoCmd=True, ZSC=False)
    time.sleep(0.3); d.ok("travelling: bit 8", d.get("Status") == 256, "Status", "Out")
    d.until("fault at 15 s", lambda: d.get("Fault"), 15.9, 13.7)
    d.eq("code 1, fail position", FaultCode=1, Out=False)


@case("TV1", "Man open, Ilk2 0, then 1")
def test_TV1_V2(d):
    valve(d); d.set(OpMode=1)
    d.pulse("OpOpen"); d.set(ZSC=False, ZSO=True); d.eq("open", Out=True, Opened=True)
    d.set(Ilk2=False); d.cycles("fail position in one cycle", "Out", False); d.set(ZSO=False, ZSC=True)
    d.eq("first-out 2, no fault", FirstOut=2, Fault=False, IlkAct=True)
    d.set(Ilk2=True); time.sleep(0.5); d.eq("healed: stays", Out=False)
    d.pulse("OpOpen"); d.eq("opens on the operator", Out=True, FirstOut=0)


@case("TV1", "both limits; an end position lost; not closed; fail open")
def test_TV1_V3(d):
    valve(d)
    d.set(ZSO=True); d.until("both limits: fault at 1 s", lambda: d.get("Fault"), 1.4, 0.9); d.eq("code 3", FaultCode=3)
    d.pulse("OpReset"); d.eq("reset refused, the cause is there", Fault=True)
    d.set(ZSO=False); time.sleep(0.2); d.pulse("OpReset"); d.eq("reset", Fault=False)
    d.set(ZSC=False); d.until("end position lost: fault at 2 s", lambda: d.get("Fault"), 2.4, 1.9); d.eq("code 4", FaultCode=4)
    d.set(ZSC=True); d.pulse("OpReset"); d.eq("reset", Fault=False)
    d.set(TravTime=2.0, AutoCmd=True, ZSC=False, ZSO=True); time.sleep(0.4)
    d.set(AutoCmd=False); d.until("does not close: fault at 2 s", lambda: d.get("Fault"), 2.5, 1.9); d.eq("code 2", FaultCode=2)
    d.set(TravTime=0.0); d.eq("travel time below one cycle: ParLim", ParLim=True)
    d.set(TravTime=15.0, FailPos=True, ZSO=True, ZSC=False); d.pulse("OpReset"); d.set(Ilk1=False)
    d.eq("fail open: open without the solenoid", OpenCmd=True, Out=False, Opened=True)


@case("TV1", "Sim: open and close; Sim off")
def test_TV1_SIM(d):
    valve(d); d.set(Sim=True); time.sleep(5.5); d.eq("closed in Sim, no fault", Closed=True, Fault=False)
    d.set(AutoCmd=True); d.until("limit follows after 5 s", lambda: d.get("Opened"), 5.5, 4.9)
    d.eq("solenoid held off", Out=False, OpenCmd=True, Status=1 + 32)


# --------------------------------------------------------------------------------------------------------------- ANALOG, TA1
def analog(d, **k):
    d.set(Sim=False, Supp=False, Raw=12.0, FiltT=0.0, DlyHL=5.0, DlyHHLL=2.0, SubstMode=0, **k)
    time.sleep(0.8); d.pulse("OpAck"); d.eq("start of the test", Bad=False, H=False, HH=False, L=False, LL=False, Unack=False)


def ma(pv):
    return 4 + 0.16 * pv


@case("TA1", "Raw 4 / 12 / 20 mA; step 4 -> 20 mA with FiltT 2 s")
def test_TA1_A1(d):
    analog(d)
    for raw, pv in ((4.0, 0), (12.0, 50), (20.0, 100)):
        d.set(Raw=raw); time.sleep(0.3); d.ok(f"{raw} mA = {pv}", abs(d.get("Pv") - pv) < 0.1, "Pv")
    d.set(Raw=4.0); time.sleep(0.3); d.set(FiltT=2.0); time.sleep(0.2); d.set(Raw=20.0)
    d.until("63.2 % after 2 s", lambda: d.get("Pv") >= 63.2, 2.3, 1.8)


@case("TA1", "FiltT 0: 81 for 4 s, 79.5, 81 for 6 s, 79.5, 78.9")
def test_TA1_A2(d):
    analog(d)
    d.set(Raw=ma(81)); time.sleep(4); d.ok("no H at 4 s", not d.get("H"), "H", "Pv")
    d.set(Raw=ma(79.5)); time.sleep(0.4); d.set(Raw=ma(81))
    d.until("H at 5 s, the dip restarted the delay", lambda: d.get("H"), 5.4, 4.8)
    time.sleep(1); d.set(Raw=ma(79.5)); d.eq("held inside the hysteresis", H=True)
    d.set(Raw=ma(78.9)); d.eq("clear at 78.9", H=False)


@case("TA1", "91 for 1.5 s; then Supp 1 and 91 for 3 s")
def test_TA1_A3(d):
    analog(d)
    d.set(Raw=ma(91)); time.sleep(1.5); d.ok("no HH", not d.get("HH"), "HH")
    d.set(Raw=ma(50)); time.sleep(0.4); d.set(Supp=True, Raw=ma(91)); time.sleep(3)
    d.eq("HH without its alarm", HH=True, AlmHH=False, Unack=False)
    d.ok("status bit 8", d.get("Status") == 256, "Status")
    d.set(Supp=False); d.eq("the alarm comes with the suppression gone", AlmHH=True, Unack=True)


@case("TA1", "wire break 3.0 mA; substitute; low side; Sim; limits out of order")
def test_TA1_A4(d):
    analog(d)
    d.set(Raw=3.0); d.until("bad after 0.5 s", lambda: d.get("Bad"), 0.8, 0.3)
    time.sleep(2.5); d.eq("value held, no limit alarm", Pv=50.0, AlmBad=True, AlmLL=False, LL=False)
    d.set(SubstMode=1, SubstVal=33.0); d.eq("substitute", Pv=33.0)
    d.set(Raw=ma(5)); d.until("good again after 0.5 s", lambda: not d.get("Bad"), 0.8, 0.3)
    d.until("LL after 2 s", lambda: d.get("LL"), 2.4, 1.6); d.eq("L not yet", L=False)
    d.set(SimVal=60.0, Sim=True, Raw=0.0); d.eq("Sim before bad", Pv=60.0, Bad=False, LL=False)
    d.set(Sim=False, Raw=float("nan")); d.until("a NaN is a bad signal", lambda: d.get("Bad"), 0.8, 0.3)
    d.ok("and the value stays a number", d.get("Pv") == 33.0, "Pv")
    d.set(SimVal=92.0, Sim=True, DlyHL=0.5, DlyHHLL=5.0, LimH=95.0); d.until("LimH above LimHH: H acts at LimHH", lambda: d.get("H"), 0.9, 0.3)
    d.eq("ParLim", ParLim=True, HH=False); d.set(LimH=80.0); d.eq("in order again", ParLim=False)
    d.set(DlyHL=-1.0); d.eq("negative delay: ParLim", ParLim=True); d.set(DlyHL=0.0); d.eq("0 = no delay is allowed", ParLim=False)


@case("TV1", "the travel time of the valve: negative is shown")
def test_TV1_V4(d):
    valve(d); shown(d, dict(TravTime=15.0), (("TravTime", -1.0), ("TravTime", 0.0)))


@case("TA1", "every parameter of the measurement that cannot work is shown; a negative hysteresis acts as 0")
def test_TA1_A5(d):
    analog(d)
    shown(d, dict(RawLo=4.0, RawHi=20.0, EuLo=0.0, EuHi=100.0, BadLo=3.6, BadHi=21.0, BadDly=0.5, FiltT=2.0, LimHH=90.0, LimH=80.0, LimL=20.0, LimLL=10.0, Hyst=1.0, DlyHL=5.0, DlyHHLL=2.0, SubstMode=0),
          (("RawHi", 4.0), ("EuHi", 0.0), ("BadLo", 22.0), ("BadDly", -1.0), ("FiltT", -1.0), ("LimHH", 70.0), ("LimH", 10.0), ("LimLL", 30.0), ("Hyst", -1.0), ("DlyHL", -1.0), ("DlyHHLL", -1.0), ("SubstMode", 2), ("SubstMode", -1)))
    d.set(FiltT=0.0, DlyHL=0.0, Hyst=-5.0, Raw=ma(81)); d.eq("H at 81 with hysteresis -5", H=True); s = d.watch(1.0, "Pv", "H"); d.ok("it does not chatter", all(r["H"] for r in d.rec["samples"]))
    d.set(Hyst=1.0, Raw=12.0)


@case("TA1", "a finite number far out in the filter memory, signal good and signal bad: the value starts again from the measurement, or holds inside what the transmitter can show; no limit alarm")
def test_TA1_A6(d):
    for big in 1.0e11, 107.0, -3.0, -1.0e11:             # 3.6 to 21 mA is -2.5 to 106.25 %
        analog(d); d.set(FiltT=30.0, DlyHL=0.0, DlyHHLL=0.0); time.sleep(0.3); d.p.c.write_by_name("MAIN.TA1.rF", big); time.sleep(0.4)
        d.ok(f"rF {big:g}, signal good: 50 %, no alarm", abs(d.get("Pv") - 50.0) < 0.1 and not any(d.get(x) for x in ("HH", "H", "L", "LL", "Unack")), "Pv", "HH", "LL", "Unack")
        d.set(Raw=0.0); time.sleep(1.0); d.p.c.write_by_name("MAIN.TA1.rF", big); time.sleep(0.4)
        d.ok(f"rF {big:g}, signal bad: held", d.get("Bad") and abs(d.get("Pv") - 50.0) < 0.1, "Pv", "Bad")
    d.set(Raw=12.0, FiltT=0.0, DlyHL=5.0, DlyHHLL=2.0); time.sleep(0.8); d.pulse("OpAck")


@case("", "TA2 has a wire break from the first call after the start of the PLC, TM4 in Auto is interlocked on its Bad; healed, broken again")
def test_BOOT_A4b(d):
    d.ok("first 20 cycles: TM4 never on, no start counted", d.get("nCycle") > 20 and d.get("nBootOut") == 0 and d.get("nBootStarts") == 0, "nBootOut", "nBootStarts")
    d.ok("bad, motor off", d.get("TA2.Bad") and not d.get("TM4.Out"), "TA2.Bad", "TM4.Out"); n = d.get("TM4.Starts")
    d.set(**{"TA2.Raw": 12.0}); d.until("good after 0.5 s", lambda: d.get("TM4.Out"), 0.8, 0.3); time.sleep(0.3); d.ok("one start", d.get("TM4.Starts") == n + 1, "TM4.Starts")
    d.set(**{"TA2.Raw": 0.0}); d.until("later BadDly counts: off after 0.5 s", lambda: not d.get("TM4.Out"), 0.8, 0.3)


# --------------------------------------------------------------------------------------------------------------- PID, TP1, TP2
def pid(d, **k):
    d.set(OpMode=1, Sim=False, PvBad=False, TrkOn=False, Kp=2.0, Ti=120.0, Td=0.0, Dir=True, SpRate=0.0, OpSp=50.0, OpOut=40.0, Pv=50.0, OutLo=0.0, OutHi=100.0, **k)
    time.sleep(0.3); d.eq("start of the test: Man 40 %", Out=40.0, Sp=50.0, Mode=1)


@case("TP1", "Man 40 % with Pv 10 off Sp, to Auto, to Man")
def test_TP1_P2(d):
    pid(d); d.set(Pv=60.0); time.sleep(0.2)
    d.set(OpMode=2); s = d.watch(1.5, "Out", "OpMode"); d.ok(f"to Auto: largest step {s:.3f} %", s < 0.5, "Out")
    a = d.get("Out"); d.ok("and it does control", a > 40.0, "Out")
    d.set(OpMode=1); s = d.watch(1.0, "Out", "OpMode"); d.ok(f"to Man: largest step {s:.3f} %", s < 0.5, "Out", "OpOut")


@case("TP1", "cascade in and out, tracking in and out, bad PV with hold, all in Auto range")
def test_TP1_PC(d):
    pid(d, SpExt=52.0); d.set(OpMode=2); time.sleep(0.3); d.set(SpRate=60.0)
    d.set(OpMode=3); s = d.watch(3.0, "Out", "Sp"); d.ok(f"to Cas, set value ramped: largest step {s:.3f} %", s < 0.5, "Sp", "Out")
    d.ok("Sp follows the master, bit 9", d.get("Sp") == 52.0 and d.get("Status") == 512, "Sp", "Status")
    d.set(OpMode=2); d.eq("leaving Cas: OpSp takes Sp", OpSp=52.0, Sp=52.0)
    d.set(TrkVal=25.0, TrkOn=True); d.eq("tracking", Out=25.0, Trk=True, Status=256)
    d.set(TrkOn=False); s = d.watch(1.0, "Out"); d.ok(f"back without a jump: {s:.3f} %", s < 0.5 and abs(d.get("Out") - 25) < 1, "Out")
    d.set(BadAct=0, PvBad=True); time.sleep(0.2); a = d.get("Out"); time.sleep(0.5); d.eq("bad PV: output held, forced", Out=a, Forced=True, Status=2 + 4)
    d.set(PvBad=False); time.sleep(0.3); d.eq("good again", Forced=False)
    d.set(Pv=float("nan")); d.eq("a NaN as PV: forced, the last number kept", Forced=True, PvUsed=50.0); d.set(Pv=50.0)
    d.set(OpMode=1, OpOut=140.0); d.eq("Man clamps to 100", Out=100.0, Forced=False)


@case("TP1", "Td 10: a bad PV heals 10 % away; no number at the other inputs; output limits outside 0..100")
def test_TP1_P5(d):
    nan = float("nan")
    pid(d, BadAct=0, SpExt=52.0); d.set(Td=10.0, OpMode=2); time.sleep(0.3)
    d.set(Pv=nan); time.sleep(0.3); d.eq("forced", Forced=True)
    d.set(Pv=60.0); s = d.watch(2.0, "Out", "rD"); d.ok(f"resumes from the held output: largest step {s:.3f} %", s < 0.5 and abs(d.get("Out") - 40) < 2, "Out", "rD")
    d.set(Td=0.0, OpMode=3); time.sleep(0.3); d.set(SpExt=nan); time.sleep(0.3); d.eq("SpExt: the set value in force stays", Sp=52.0)
    d.set(TrkVal=25.0, TrkOn=True); d.eq("tracking", Out=25.0); d.set(TrkVal=nan); time.sleep(0.3); d.eq("TrkVal: the output stays", Out=25.0)
    d.set(TrkOn=False, OpMode=1); time.sleep(0.2); d.set(OpOut=30.0); time.sleep(0.2); d.set(OpOut=nan, OpSp=nan); time.sleep(0.3); d.ok("OpOut and OpSp too", d.get("Out") == 30.0 and d.get("OpOut") == 30.0 and d.get("OpSp") == d.get("Sp"), "Out", "OpSp")
    d.set(OutLo=-20.0); d.eq("ParLim", ParLim=True); d.set(Ti=2.0, Pv=0.0, OpSp=50.0, OpMode=2); d.until("the output stops at 0", lambda: d.get("Out") == 0.0, 5); time.sleep(0.5); d.eq("not below", Out=0.0)


@case("TP1", "Sim: the loop settles on its own; reverse; derivative; ParLim")
def test_TP1_SIM(d):
    pid(d); d.set(Ti=10.0, Sim=True, OpSp=60.0, OpMode=2)
    d.until("the simulated loop reaches 60", lambda: abs(d.get("PvUsed") - 60) < 1 and abs(d.get("Err")) < 1, 40)
    d.set(Sim=False, OpMode=1, OpOut=40.0, Dir=False, Pv=55.0, OpSp=50.0, Ti=0.0); time.sleep(0.3)
    d.ok("reverse: e = Sp - Pv", abs(d.get("Err") + 5) < 0.01, "Err")
    d.set(Td=5.0, OpMode=2); time.sleep(0.2); a = d.get("Out"); d.set(Pv=56.0); time.sleep(0.15)
    d.ok("the derivative acts against a rising PV", d.get("Out") < a - 4, "Out", "rD")
    d.set(OpMode=1, Td=0.0, Ti=0.01); d.eq("Ti below one cycle: ParLim", ParLim=True); d.set(Ti=0.0); d.eq("0 = no I is allowed", ParLim=False)
    d.set(OutLo=60.0, OutHi=40.0); d.eq("output limits upside down: ParLim", ParLim=True)
    d.set(OutLo=0.0, OutHi=100.0, SpLo=95.0); d.eq("set value limits upside down", ParLim=True)


@case("TP2", "output at OutHi for 300 s by a fixed error, then reversed; TS 1.0 from the test: about ten times real time")
def test_TP2_P3(d):
    pid(d, TS=1.0); d.set(OutHi=80.0, Pv=80.0, OpMode=2)
    d.until("at the limit", lambda: d.get("AtLim"), 120, 0, 1.0)
    i0, t = d.get("rI"), d.clock(1.0)
    while t() < 300:
        time.sleep(0.05)
    d.ok("300 s later: I frozen", d.get("Out") == 80.0 and d.get("rI") == i0, "Out", "rI")
    d.set(Pv=20.0); d.until("leaves OutHi within 5 s", lambda: d.get("Out") < 80.0, 5, 0, 1.0)


@case("TP2", "a gain of 2 and of -2: output at a limit for 300 s, then the error turns; TS 1.0 from the test: about ten times real time")
def test_TP2_P6(d):
    for kp in 2.0, -2.0:
        for pv in 60.0, 40.0:
            pid(d, TS=1.0); d.set(Kp=kp, Ti=30.0); d.eq(f"gain {kp}: shown only when negative", ParLim=kp < 0); d.set(Pv=pv); time.sleep(0.2); d.set(OpMode=2)
            d.until(f"gain {kp}, Pv {pv}: at the limit", lambda: d.get("AtLim"), 120, 0, 1.0); a = d.get("Out"); i0, t = d.get("rI"), d.clock(1.0)
            while t() < 300:
                time.sleep(0.05)
            d.ok("300 s later: still there, I frozen", d.get("Out") == a and d.get("rI") == i0, "Out", "rI")
            d.set(Pv=100.0 - pv); d.until("the error has turned: leaves the limit within 5 s", lambda: abs(d.get("Out") - a) > 1.0, 5, 0, 1.0)


@case("TP1", "from an output outside OutLo..OutHi into Auto: it starts at the limit and leaves it at once when the error asks for it")
def test_TP1_P8(d):
    for out, lo, hi, pv in ((0.0, 20.0, 100.0, 80.0), (100.0, 0.0, 80.0, 20.0)):
        pid(d); d.set(OpOut=out); time.sleep(0.3); d.set(OutLo=lo, OutHi=hi, Pv=pv); time.sleep(0.2); d.set(OpMode=2); end = lo if out < lo else hi
        time.sleep(0.15); d.ok(f"starts at {end}", abs(d.get("Out") - end) < 1, "Out", "rI")
        time.sleep(3); d.ok("3 s later it has moved 1 % or more", abs(d.get("Out") - end) >= 1.0, "Out", "rI")
    d.set(OutLo=0.0, OutHi=100.0)


@case("TP1", "numbers far out, just outside and inside the range written into the integral, with an I part and without: the output goes on from where it was")
def test_TP1_P9(d):
    for ti in 120.0, 0.0:
        for x in (1.0e11, 4000.0, 130.0, 101.0, 60.0, -1.0, -30.0, -1.0e11):
            pid(d); d.set(Ti=ti, Pv=52.0, OpMode=2); time.sleep(0.4); a = d.get("Out"); d.p.c.write_by_name("MAIN.TP1.rI", x); time.sleep(0.4)
            d.ok(f"Ti {ti:g}, {x:g} into rI: the output stays", abs(d.get("Out") - a) < 0.2, "Out", "rI")
        pid(d); d.set(Ti=ti, Pv=52.0, OpMode=2); time.sleep(0.4); a = d.get("Out"); d.p.c.write_by_name("MAIN.TP1.rIOld", 130.0); time.sleep(0.4)
        d.ok(f"Ti {ti:g}, 130 into its copy: the output stays", abs(d.get("Out") - a) < 0.2, "Out", "rI")


def pair(d, **k):
    """one run of PAIR_TEST: 200 s of LibPid and of the plain controller in one cycle"""
    for n, v in {**k, "xGo": True}.items():
        d.p.c.write_by_name("PAIR_TEST." + n, v)
    d.p.wait("PAIR_TEST.xGo", False, 5)


@case("TP2", "side by side with a plain controller that has no limit on its integral, 200 s in the PLC: Manual to Auto at +45, 0 and -45 %, one sample of the measurement 60 % off, both ways, Td 0 and 10, just before Auto, early and late; other gains, Ti 0, the other direction, narrow limits; a jump of 1.5 spans")
def test_TP2_P15(d):
    base = dict(rKp=2.0, rTi=120.0, xDir=True, rLo=0.0, rHi=100.0)
    runs = [({}, err, td, jump, at) for err in (45.0, 0.0, -45.0) for td in (0.0, 10.0) for jump in (60.0, -60.0) for at in (98, 102, 150, 600)]    # Auto comes in call 101
    runs += [(k, err, 10.0, jump, at) for k in (dict(rKp=0.5, rTi=30.0, xDir=False, rLo=20.0, rHi=60.0), dict(rTi=0.0), dict(rKp=5.0, rTi=10.0, xDir=False))
             for err in (20.0, 0.0, -20.0) for jump in (60.0, -60.0) for at in (98, 150)]
    runs += [(k, 0.0, td, jump, 150) for k, td in (({}, 10.0), ({}, 100.0), (dict(rKp=0.05), 100.0)) for jump in (150.0, -150.0)]     # more than one span: a real measurement can do that
    for k, err, td, jump, at in runs:
        pair(d, rErr=err, rTd=td, rJump=jump, nJump=at, nWrite=0, **{**base, **k}); a, b, lo, hi = (d.p.get("PAIR_TEST." + x) for x in ("rMax", "rEnd", "rLow", "rHigh")); q = {**base, **k}
        d.ok(f"{k or ''} error {err:g}, Td {td:g}, jump {jump:g} in call {at}: largest difference of Out {a:.4f} %, after Td {b:.4f} %; plain one {lo:.0f} to {hi:.0f} %",
             a < 0.02 and (at < 101 or lo < q["rLo"] + 0.01 or hi > q["rHi"] - 0.01 or q["rKp"] < 0.1))
    for k, v in base.items():
        d.p.c.write_by_name("PAIR_TEST." + k, v)


@case("TP2", "side by side as in P15, and a client writes one of the copies of the integral, or of the memory that tells whether it was in control: 0.1 s after the jump, in the middle of the kick of the D part, and at rest")
def test_TP2_P16(d):
    off = lambda n: d.p.c.get_symbol("PAIR_TEST.A." + n).index_offset - d.p.c.get_symbol("PAIR_TEST.A").index_offset
    jumps = (45.0, -60.0), (-45.0, 60.0), (0.0, 60.0), (0.0, 10.0), (0.0, -10.0)   # 10 %: at the limit in the kick, and the right output is not there
    runs = [(n, x, at, err, jump) for n in ("rI", "rIOld", "rIOld2") for err, jump in jumps for x in (60.0, 1.0e11, float("nan")) for at in (151, 154, 600)]
    runs += [(n, x, at, err, jump) for n in ("xPidOld", "xPidOld2", "xPidOld3") for err, jump in jumps for x, at in ((False, 151), (False, 154), (False, 600), (True, 101))]   # TRUE in the call that goes to Auto
    n0 = d.p.get("PAIR_TEST.nDone")
    for n, x, at, err, jump in runs:
        b = isinstance(x, bool)
        pair(d, rErr=err, rTd=10.0, rJump=jump, nJump=150, nWrite=at, nOff=off(n), xByte=b, xWrite=b and x, rWrite=0.0 if b else x); a, lo, hi = (d.p.get("PAIR_TEST." + k) for k in ("rMax", "rLow", "rHigh"))
        d.ok(f"{x} into {n} in call {at}, error {err:g}, jump {jump:g}: largest difference of Out {a:.4f} %; plain one {lo:.0f} to {hi:.0f} %", a < 0.02)
    d.ok(f"all {len(runs)} writes were done", d.p.get("PAIR_TEST.nDone") - n0 == len(runs))
    d.p.c.write_by_name("PAIR_TEST.nWrite", 0); d.p.c.write_by_name("PAIR_TEST.xByte", False)


@case("TP2", "side by side as in P16, and what a client writes is no number: NaN, both infinities and 1E13, beyond the band of the guard, into each copy of the integral and into the output, its copy and OpOut")
def test_TP2_P17(d):
    off = lambda n: d.p.c.get_symbol("PAIR_TEST.A." + n).index_offset - d.p.c.get_symbol("PAIR_TEST.A").index_offset
    jumps = (45.0, -60.0), (-45.0, 60.0), (0.0, 60.0), (0.0, 10.0), (0.0, -10.0)    # the output at its limit; and jumps whose right output is not at the limit
    bad = float("nan"), float("inf"), float("-inf"), 1.0e13
    runs = [(n, x, at, err, jump) for n in ("rI", "rIOld", "rIOld2", "Out", "rOutOld", "OpOut") for err, jump in jumps for x in bad for at in (151, 154, 600)]
    n0, worst = d.p.get("PAIR_TEST.nDone"), {}
    for n, x, at, err, jump in runs:
        real = not n.startswith("rI")
        pair(d, rErr=err, rTd=10.0, rJump=jump, nJump=150, nWrite=at, nOff=off(n), xByte=False, xReal=real, rWrite4=x if real else 0.0, rWrite=0.0 if real else x)
        a, lo, hi = (d.p.get("PAIR_TEST." + k) for k in ("rMax", "rLow", "rHigh")); worst[n] = max(worst.get(n, 0.0), a)
        d.ok(f"{x} into {n} in call {at}, error {err:g}, jump {jump:g}: largest difference of Out {a:.4f} %; plain one {lo:.0f} to {hi:.0f} %", a < 0.02)
    d.ok(f"all {len(runs)} writes were done", d.p.get("PAIR_TEST.nDone") - n0 == len(runs))
    for n, k in (("OpOut", dict(xReal=True, rWrite4=60.0, nWrite=50)), ("rD", dict(xReal=False, rWrite=1000.0, nWrite=151))):     # the counter-check: writes that must show, a manual output and a D part
        pair(d, rErr=0.0, rTd=10.0, rJump=0.0, nJump=150, nOff=off(n), xByte=False, **k); a = d.p.get("PAIR_TEST.rMax")
        d.ok(f"counter-check, a number into {n} that has an effect: the stand sees a difference of {a:.1f} %", a > 10.0)
    print("   P17, largest difference of Out, %:", {k: round(v, 5) for k, v in worst.items()})
    d.p.c.write_by_name("PAIR_TEST.nWrite", 0); d.p.c.write_by_name("PAIR_TEST.xReal", False)


@case("TP2", "side by side as in P17, and two of the three copies of the integral get the same value that is no number in one moment: the third, the only good one, counts")
def test_TP2_P18(d):
    off = lambda n: d.p.c.get_symbol("PAIR_TEST.A." + n).index_offset - d.p.c.get_symbol("PAIR_TEST.A").index_offset
    cases = ("at the limit", 45.0, 0.0), ("at the limit", -45.0, 0.0), ("free", 0.0, 0.0), ("free", 5.0, 0.0), ("at the limit with a jump", 45.0, -60.0), ("at the limit with a jump", -45.0, 60.0), ("at the limit by the jump", 0.0, 60.0), ("at the limit by the jump", 0.0, -10.0)
    runs = [(a, b, x, at, *c) for a, b in (("rI", "rIOld"), ("rI", "rIOld2"), ("rIOld", "rIOld2")) for x in (float("nan"), float("inf"), float("-inf"), 1.0e13) for c in cases for at in (151, 154, 1200)]
    n0, worst = d.p.get("PAIR_TEST.nDone"), 0.0
    for n, m, x, at, name, err, jump in runs:
        pair(d, rErr=err, rTd=10.0, rJump=jump, nJump=150, nWrite=at, nOff=off(n), nOff2=off(m), xByte=False, xReal=False, rWrite=x)
        a, lo, hi = (d.p.get("PAIR_TEST." + k) for k in ("rMax", "rLow", "rHigh")); worst = max(worst, a)
        d.ok(f"{x} into {n} and {m} in call {at}, {name}, error {err:g}, jump {jump:g}: largest difference of Out {a:.4f} %; plain one {lo:.0f} to {hi:.0f} %", a < 0.02)
    d.ok(f"all {len(runs)} pairs were written", d.p.get("PAIR_TEST.nDone") - n0 == len(runs))
    print(f"   P18, {len(runs)} pairs, largest difference of Out: {worst:.5f} %")
    d.p.c.write_by_name("PAIR_TEST.nWrite", 0); d.p.c.write_by_name("PAIR_TEST.nOff2", 0)


@case("TP2", "the measurement jumps by 60 % for a moment, D part 1200 % and none, right after Manual to Auto with an error of 45 %: 10 s later the output is where it would be without the jump")
def test_TP2_P14(d):
    # TS 0: the block takes the time of the task, 100 ms (values that a test sets go back after it, so TS 1.0 of P3 and P6 does not stay).
    # "want" integrates without a pause; the block rightly stands still while the kick holds the output at its limit, up to 3 s = 2.3 %. P15 compares exactly
    for err, td, jump in ((45.0, 0.0, -60.0), (-45.0, 10.0, 60.0)):
        pid(d, TS=0.0); d.set(Td=td, DevLim=1000.0, Pv=50.0 + err); time.sleep(0.4); t0 = time.time(); d.set(OpMode=2); time.sleep(1.0)
        d.p.c.write_by_name("MAIN.TP2.Pv", 50.0 + err + jump); time.sleep(0.25); d.p.c.write_by_name("MAIN.TP2.Pv", 50.0 + err); time.sleep(10.0)
        want = 40.0 + 2.0 * err / 120.0 * (time.time() - t0); d.ok(f"error {err:g}, Td {td:g}, jump {jump:g}: {want:.1f} % +/- 4", abs(d.get("Out") - want) < 4.0, "Out", "rI")
    d.set(Td=0.0, Pv=50.0, DevLim=10.0, OpMode=1)


@case("TP1", "the operator tightens SpLo or SpHi with a ramp of 6 %/min: the set value steps to the new limit at once, and comes back on the ramp when the limit opens")
def test_TP1_P13(d):
    for lim, far in ((dict(SpHi=40.0), dict(SpHi=90.0)), (dict(SpLo=60.0), dict(SpLo=10.0))):
        pid(d); d.set(SpLo=10.0, SpHi=90.0, SpRate=6.0); time.sleep(0.2); want = next(iter(lim.values()))
        d.set(**lim); time.sleep(0.25); d.ok(f"{lim}: at the limit", abs(d.get("Sp") - want) < 0.05, "Sp")
        d.set(**far); time.sleep(0.2); d.set(OpSp=50.0); time.sleep(2.0); s = abs(d.get("Sp") - want); d.ok(f"open again, 2 s of ramp: moved {s:.2f} %", 0.1 < s < 0.35, "Sp")
    d.set(SpRate=0.0, OpSp=50.0)


@case("TP1", "a finite number far out in the D part, and in the measurement it compares with: never more than a jump of the measurement over its whole span gives")
def test_TP1_P12(d):
    for big in 1.0e11, 20001.0, -20001.0, -1.0e11:        # the range at Kp 2: 20 000 %, ten spans
        pid(d); d.set(Td=10.0, OpMode=2); time.sleep(0.5); a = d.get("Out"); d.p.c.write_by_name("MAIN.TP1.rD", big); time.sleep(0.4)
        d.ok(f"rD {big:g}: thrown away, the output stays", abs(d.get("Out") - a) < 0.5, "Out", "rD")
    pid(d); d.set(Td=10.0, OpMode=2); time.sleep(0.5); a = d.get("Out"); d.p.c.write_by_name("MAIN.TP1.rXOld", 1.0e11); time.sleep(12.0)
    d.ok("rXOld 1E11: 12 s later the output is back", abs(d.get("Out") - a) < 2.0, "Out", "rD")
    d.set(Td=0.0)


@case("TP1", "a finite number far out in the set value ramp: inside SpLo to SpHi in the same call, back to the target on the ramp")
def test_TP1_P10(d):
    for big, lim in ((1.0e11, 90.0), (91.0, 90.0), (9.0, 10.0), (-1.0e11, 10.0)):
        pid(d); d.set(SpLo=10.0, SpHi=90.0, SpRate=600.0); time.sleep(0.2); d.p.c.write_by_name("MAIN.TP1.rSp", big); time.sleep(0.25)
        d.ok(f"rSp {big:g}: at most {lim:g}", 10.0 <= d.get("Sp") <= 90.0, "Sp"); d.until("back at 50", lambda: abs(d.get("Sp") - 50.0) < 0.01, 5.0)


@case("TP1", "a client writes the output pin while the block holds its output, by a bad PV and by a tracked value that is no number: one call later the held one is back")
def test_TP1_P11(d):
    pid(d); d.set(BadAct=0, OpMode=2, TrkVal=40.0); time.sleep(0.3)
    for name, how in (("bad PV", dict(PvBad=True)), ("tracking a NaN", dict(PvBad=False, TrkOn=True))):
        d.set(**how); time.sleep(0.3)
        if "TrkOn" in how:
            d.set(TrkVal=float("nan")); time.sleep(0.3)
        for bad in 90.0, 0.0:
            a = d.get("Out"); d.p.c.write_by_name("MAIN.TP1.Out", bad); time.sleep(0.3); d.ok(f"{name}: {bad} written, held", abs(d.get("Out") - a) < 0.01 and abs(a - 40.0) < 1.0, "Out")
    d.set(TrkVal=0.0, TrkOn=False, BadAct=1)


@case("TP1", "every parameter of the controller that cannot work is shown")
def test_TP1_P7(d):
    pid(d)
    shown(d, dict(Kp=2.0, Ti=120.0, Td=0.0, PvLo=0.0, PvHi=100.0, SpLo=10.0, SpHi=90.0, SpRate=10.0, OutLo=0.0, OutHi=100.0, SafeOut=0.0, DevLim=10.0, DevDly=60.0, BadAct=1),
          (("Kp", -2.0), ("Kp", 0.0), ("Ti", -1.0), ("Ti", 0.01), ("Td", -1.0), ("PvHi", 0.0), ("SpLo", 95.0), ("SpRate", -1.0), ("OutLo", -1.0), ("OutHi", 101.0), ("OutHi", -1.0), ("SafeOut", -1.0), ("SafeOut", 101.0),
           ("DevLim", -1.0), ("DevDly", -1.0), ("BadAct", 2), ("BadAct", -1)))


@case("TP2", "OpSp 50 -> 70 at 10 per minute; deviation alarm after DevDly; TS 1.0 from the test")
def test_TP2_P4(d):
    pid(d, TS=1.0); d.set(OpMode=2, SpRate=10.0); time.sleep(0.3)
    t = d.clock(1.0); d.set(OpSp=70.0); s = d.watch(2.0, "Out", "Sp"); d.ok(f"largest step in a cycle of 1 s: {s:.3f} %", s < 0.5, "Out")
    d.until("Sp at 70 after 120 s", lambda: d.get("Sp") >= 70.0, 126, 114, clock=t)
    d.set(DevDly=60.0, Pv=70.0); d.eq("no deviation", AlmDev=False)
    d.set(Pv=95.0); d.until("deviation alarm at 60 s", lambda: d.get("AlmDev"), 63, 58, 1.0); d.eq("unacknowledged", Unack=True)


# ------------------------------------------------------------------------------------------ a NaN or an infinity at a parameter
def no_number(d, pins, sound):
    """each pin alone: the last good number is back in it, the PLC runs on, the output did not move"""
    p = d.p
    for bad, name in ((float("nan"), "NaN"), (float("inf"), "infinity"), (float("-inf"), "minus infinity"), (3.0e38, "3E38")):
        for pin, good in pins.items():
            d.set(**{pin: good}); time.sleep(0.25); a = {x: d.get(x) for x in sound}; n = p.get("MAIN.nCycle"); s = p.get("MAIN.nLim" + d.t[5:])
            d.set(**{pin: bad}); time.sleep(0.25); v = d.get(pin); m = p.get("MAIN.nCycle"); s = p.get("MAIN.nLim" + d.t[5:]) - s
            ok = m > n and s > 0 and all(d.get(x) == y for x, y in a.items()) and (pin == "TS" or abs(v - good) < 1e-5)
            d.rec["checks"].append({"check": f"{name} at {pin}", "ok": ok, "seen": {pin: v if math.isfinite(v) else str(v), "cycles": m - n, "calls with ParLim": s}})
            if pin == "TS":
                d.set(TS=0.0)


@case("TP1", "NaN and infinities at every parameter of the controller, in Auto and with a bad PV")
def test_TP1_N1(d):
    pins = {"Kp": 2.5, "Ti": 90.0, "Td": 5.0, "PvLo": 1.0, "PvHi": 99.0, "SpLo": 11.0, "SpHi": 89.0, "SpRate": 12.0, "OutLo": 2.0, "OutHi": 98.0,
            "SafeOut": 7.0, "DevLim": 9.0, "DevDly": 55.0, "TS": 0.0}
    pid(d); d.set(**pins); d.set(OpMode=2); time.sleep(0.5)
    no_number(d, pins, ("Out", "Sp", "Mode"))
    d.set(BadAct=1, PvBad=True); time.sleep(0.3); d.eq("bad PV: SafeOut", Out=7.0)
    no_number(d, {"SafeOut": 7.0}, ("Out", "Forced"))


@case("TP1", "3E38 as measured value, set value, manual output and tracked value: finite, but it would overflow in the sums")
def test_TP1_N5(d):
    pid(d); d.set(OpMode=2, BadAct=1, SafeOut=7.0, Ti=90.0); time.sleep(0.5)
    good = d.get("Pv")
    d.set(Pv=3.0e38); time.sleep(0.3); d.eq("Pv: a bad PV, safe output", Forced=True, Out=7.0)
    d.set(Pv=good); time.sleep(0.5); d.ok("good again", not d.get("Forced") and math.isfinite(d.get("Out")))
    for mode, pin in ((2, "OpSp"), (3, "SpExt"), (1, "OpOut")):
        d.set(OpMode=mode); time.sleep(0.3); d.set(**{pin: 3.0e38}); time.sleep(0.4); n = d.p.get("MAIN.nCycle"); time.sleep(0.2)
        d.ok(f"{pin}: runs on with numbers in range", d.p.get("MAIN.nCycle") > n and abs(d.get("Out")) <= 100 and abs(d.get("Sp")) <= 1000, "Out", "Sp")
        d.set(**{pin: 50.0})
    d.set(OpMode=2, TrkOn=True, TrkVal=3.0e38); time.sleep(0.4); d.ok("TrkVal: output in range", 0 <= d.get("Out") <= 100, "Out"); d.set(TrkVal=0.0, TrkOn=False)


@case("TM1", "NaN and infinities at every parameter of the motor")
def test_TM1_N2(d):
    motor(d, 2)
    no_number(d, {"FbTime": 6.0, "FbLoss": 1.5, "StartWin": 3000.0, "MaintHrs": 3900.0, "TS": 0.0}, ("Out", "Fault"))


@case("TV1", "NaN and infinities at every parameter of the valve")
def test_TV1_N3(d):
    no_number(d, {"TravTime": 14.0, "TS": 0.0}, ("Out", "Fault"))


@case("TA1", "NaN and infinities at every parameter of the measurement")
def test_TA1_N4(d):
    d.set(Sim=False, Raw=12.0)
    no_number(d, {"RawLo": 4.1, "RawHi": 20.1, "EuLo": 1.0, "EuHi": 101.0, "BadLo": 3.5, "BadHi": 21.1, "BadDly": 0.4, "FiltT": 0.5, "LimHH": 91.0, "LimH": 81.0,
                  "LimL": 19.0, "LimLL": 9.0, "Hyst": 1.1, "DlyHL": 5.1, "DlyHHLL": 2.1, "SubstVal": 33.0, "TS": 0.0}, ("Bad", "HH", "LL"))


# ------------------------------------------------------------------------- A4d: no number in the memory of the blocks, past the pins
# every REAL and LREAL inside each type, written here by gen.py from lib/*.st
# MEMORY BEGIN
MEMORY = {
    "LibMotor": """RunHrs RunHrsSvc StartWait aAge[1] aAge[2] aAge[6] aAge[32] rSec rSecSvc fbTs.OVR fbTs.TS fbNoOn.DLY fbNoOn.TS fbNoOn.ET fbNoOff.DLY fbNoOff.TS fbNoOff.ET fbLost.DLY fbLost.TS fbLost.ET fbSim.DLY fbSim.TS fbSim.ET fbKFbTime.Old fbKFbLoss.Old fbKStartWin.Old fbKMaintHrs.Old""".split(),
    "LibValve": """fbTs.OVR fbTs.TS fbSim.DLY fbSim.TS fbSim.ET fbTrav.DLY fbTrav.TS fbTrav.ET fbLeft.DLY fbLeft.TS fbLeft.ET fbBoth.DLY fbBoth.TS fbBoth.ET fbKTravTime.Old""".split(),
    "LibAnalog": """Pv PvMeas fbTs.OVR fbTs.TS fbBad.DLY fbBad.TS fbBad.ET fbGood.DLY fbGood.TS fbGood.ET fbHH.DLY fbHH.TS fbHH.ET fbH.DLY fbH.TS fbH.ET fbL.DLY fbL.TS fbL.ET fbLL.DLY fbLL.TS fbLL.ET rF fbKRawLo.Old fbKRawHi.Old fbKEuLo.Old fbKEuHi.Old fbKBadLo.Old fbKBadHi.Old fbKBadDly.Old fbKFiltT.Old fbKLimHH.Old fbKLimH.Old fbKLimL.Old fbKLimLL.Old fbKHyst.Old fbKDlyHL.Old fbKDlyHHLL.Old fbKSubstVal.Old""".split(),
    "LibPid": """Out Sp Err PvUsed fbTs.OVR fbTs.TS fbDev.DLY fbDev.TS fbDev.ET fbKKp.Old fbKTi.Old fbKTd.Old fbKPvLo.Old fbKPvHi.Old fbKSpLo.Old fbKSpHi.Old fbKSpRate.Old fbKOutLo.Old fbKOutHi.Old fbKSafeOut.Old fbKDevLim.Old fbKDevDly.Old rXOld rSimX rI rIOld rIOld2 rOutOld rOpSpOld rD rSp""".split(),
}
# MEMORY END


def memory(d, names, fine):
    """each inner value alone, every one of the type: it is a number again, the PLC runs on, fine() says whether the outputs are in order"""
    p = d.p
    for bad, name in ((float("nan"), "NaN"), (float("inf"), "infinity"), (3.0e38, "3E38")):
        for x in names:
            n = p.get("MAIN.nCycle"); p.c.write_by_name(f"{d.t}.{x}", bad); time.sleep(0.25)
            v, m = d.get(x), p.get("MAIN.nCycle"); why = fine()
            d.rec["checks"].append({"check": f"{name} in {x}", "ok": m > n and abs(v) < 1e12 and not why, "seen": {x: v if math.isfinite(v) else str(v), "cycles": m - n, "wrong": why}})
            if m <= n:
                raise RuntimeError(f"the PLC stands after {name} in {x}")


@case("TP1", "A4d: NaN, infinity, 3E38 written into the memory of the controller, in Auto with derivative and ramp")
def test_TP1_N6(d):
    pid(d); d.set(Td=5.0, Ti=600.0, SafeOut=40.0, SpRate=10.0, OpMode=2); time.sleep(0.5)
    memory(d, MEMORY["LibPid"],
           lambda: "" if abs(d.get("Out") - 40.0) < 1.0 and abs(d.get("Sp") - 50.0) < 0.1 and d.get("Mode") == 2 else f"Out {d.get('Out')}, Sp {d.get('Sp')}")


@case("TM1", "A4d: NaN, infinity, 3E38 written into the memory of the motor, which stands in Auto")
def test_TM1_N7(d):
    motor(d, 2); n = d.get("Starts"); h = d.get("RunHrs")
    memory(d, MEMORY["LibMotor"],
           lambda: "" if not d.get("Out") and not d.get("Fault") and d.get("Starts") == n and abs(d.get("RunHrs") - h) < 0.01 else f"Out {d.get('Out')}, Fault {d.get('Fault')}, Starts {d.get('Starts')}, RunHrs {d.get('RunHrs')}")


@case("TV1", "A4d: NaN, infinity, 3E38 written into the timers of the valve")
def test_TV1_N8(d):
    o = d.get("Out")
    memory(d, MEMORY["LibValve"], lambda: "" if d.get("Out") == o and not d.get("Fault") else "Out or Fault changed")


@case("TA1", "A4d: NaN, infinity, 3E38 written into the filter and the timers of the measurement")
def test_TA1_N9(d):
    analog(d)
    memory(d, MEMORY["LibAnalog"], lambda: "" if abs(d.get("Pv") - 50.0) < 0.5 and not d.get("Bad") else f"Pv {d.get('Pv')}, Bad {d.get('Bad')}")


# ------------------------------------------------------------ what a guard itself can break: reference lost, limit too low, no sign
@case("TP1", "NaN, infinity, 3E38 written into the output while it is held, by hand, tracked and controlled at 60 %; SafeOut 0: it stays where it was")
def test_TP1_N10(d):
    pid(d, SafeOut=0.0, SpExt=50.0, TrkVal=60.0, BadAct=0); d.set(OpOut=60.0); time.sleep(0.3)
    for name, how in (("held with a bad PV", dict(OpMode=2, PvBad=True)), ("by hand", dict(OpMode=1, PvBad=False)), ("tracked", dict(OpMode=2, TrkOn=True)), ("controlled", dict(TrkOn=False, OpMode=2))):
        d.set(**how); time.sleep(0.3)
        d.ok(f"{name}: 60 % before", abs(d.get("Out") - 60.0) < 0.5, "Out")
        for bad in (float("nan"), float("inf"), 3.0e38):
            d.set(Out=bad); time.sleep(0.3); d.ok(f"{name}: {bad} in Out", abs(d.get("Out") - 60.0) < 0.5, "Out")


@case("TM1", "two starts allowed in an hour, both used; NaN, infinity, 3E38 in the start history: never one start more")
def test_TM1_N11(d):
    motor(d, 1, StartWin=3600.0); d.set(MaxStarts=2)
    for bad in (float("nan"), float("inf"), 3.0e38):
        for i in (2, 1):
            d.set(**{"aAge[1]": 5.0, "aAge[2]": 100.0}); d.eq("limit reached", StartInh=True)
            d.set(**{f"aAge[{i}]": bad}); time.sleep(0.3); d.ok(f"{bad} in aAge[{i}]: still reached", d.get("StartInh"), "StartInh", "StartWait")
            d.pulse("OpStart"); d.eq("no start", RunCmd=False)
    d.set(**{"aAge[1]": 1.0e9, "aAge[2]": 1.0e9, "MaxStarts": 0})


@case("TP1", "signals and operator values that are no number: they show as ParLim for as long as they are none, the value in force stays")
def test_TP1_N12(d):
    pid(d, SpExt=52.0); d.set(OpMode=3); time.sleep(0.3)
    for bad in (float("nan"), float("inf"), 3.0e38):
        d.set(OpMode=3, SpExt=bad); time.sleep(0.3); d.eq(f"SpExt {bad} in Cas: shown, Sp stays", ParLim=True, Sp=52.0); d.set(SpExt=52.0); d.eq("good again", ParLim=False)
        d.set(TrkVal=25.0, TrkOn=True); time.sleep(0.3); d.set(TrkVal=bad); time.sleep(0.3); d.eq(f"TrkVal {bad}: shown, Out stays", ParLim=True, Out=25.0); d.set(TrkVal=25.0, TrkOn=False); d.eq("good again", ParLim=False)
        for mode, pin in ((2, "OpSp"), (1, "OpOut")):
            d.set(OpMode=mode); time.sleep(0.3); n = d.p.get("MAIN.nLimTP1"); d.set(**{pin: bad}); time.sleep(0.3)
            d.ok(f"{pin} {bad}: put back and shown", d.p.get("MAIN.nLimTP1") > n and math.isfinite(d.get(pin)) and abs(d.get(pin)) < 1000, pin)


@case("TP1", "OpSp that is no number on a ramp: the operator's target stays, by set value and in Cas; a bias without I part (Ti 0) stays when the output is at its limit")
def test_TP1_N18(d):
    for bad in (float("nan"), float("inf"), 3.0e38):
        pid(d); d.set(SpRate=60.0, OpSp=70.0); time.sleep(1.0); d.ok("on the ramp", 50.2 < d.get("Sp") < 60, "Sp")
        d.set(OpSp=bad); time.sleep(0.3); d.eq(f"OpSp {bad}: the target stays", OpSp=70.0); d.ok("still on the ramp", 50.5 < d.get("Sp") < 65, "Sp")
        d.set(SpExt=40.0, OpMode=3); time.sleep(0.3); d.set(OpSp=bad); time.sleep(0.3); d.eq(f"OpSp {bad} in Cas: the operator's own stays", OpSp=70.0)
        d.set(OpMode=2); time.sleep(0.3)  # leaving Cas copies Sp to OpSp: let that happen before the next setup writes OpSp
    pid(d); d.set(Ti=0.0); d.set(OpMode=2); time.sleep(0.3); v = d.get("rI"); d.ok("a bias of 40 %", abs(v - 40.0) < 0.1, "rI")
    d.set(Pv=1000.0); time.sleep(0.3); d.ok("at a limit", d.get("AtLim"), "AtLim", "Out")
    for bad in (float("nan"), float("inf"), 3.0e38):
        d.set(rI=bad); time.sleep(0.3); d.eq(f"rI {bad} at the limit, Ti 0: the bias stays", rI=v)


@case("TA1", "SimVal and SubstVal that are no number: shown; the substitute that was good last is used")
def test_TA1_N13(d):
    analog(d); d.set(SimVal=44.0, Sim=True); d.eq("simulated", Pv=44.0, ParLim=False)
    for bad in (float("nan"), float("inf"), 3.0e38):
        d.set(SimVal=bad); time.sleep(0.3); d.eq(f"SimVal {bad}", Pv=44.0, ParLim=True); d.set(SimVal=44.0); d.eq("good again", ParLim=False)
    d.set(Sim=False, SubstMode=1, SubstVal=33.0, Raw=12.0); time.sleep(1.0)
    for bad in (float("nan"), float("inf"), 3.0e38):
        d.set(Raw=12.0); time.sleep(1.2); n = d.p.get("MAIN.nLimTA1"); d.set(SubstVal=bad); time.sleep(0.3); d.ok(f"SubstVal {bad}: shown", d.p.get("MAIN.nLimTA1") > n)
        d.set(Raw=0.0); time.sleep(1.2); d.eq("then a wire break: the good substitute", Bad=True, Pv=33.0)


def stays(d, big):
    """a guard must not throw away the largest number that its variable may rightly hold"""
    d.set(**big); time.sleep(1.0)
    for k, v in big.items():
        d.ok(f"{k} = {v:g} stays", abs(d.get(k) - v) <= max(20, 1e-5 * v), k)


@case("TM1", "30 years of running hours and a start 30 years ago are numbers that may be there")
def test_TM1_N14(d):
    motor(d); stays(d, {"rSec": 9.5e8, "rSecSvc": 9.5e8, "aAge[32]": 9.5e8})
    d.ok("the hours on the page", abs(d.get("RunHrs") - 9.5e8 / 3600) < 1, "RunHrs")


@case("", "33 parameters that are no number in the very first call of their block: each comes back as the default of its pin")
def test_N19(d):
    d.eq("not at their default", nFirst=0); d.ok("some of them", d.get("TF_A.LimHH") == 90.0 and d.get("TF_P.Kp") == 2.0 and d.get("TF_M.StartWin") == 3600.0, "TF_A.LimHH", "TF_P.Kp", "TF_M.StartWin")


@case("TA1", "a limit parked far away: 1E11 stays, 1E30 is no number for this library, so the last good one is in force again and is shown")
def test_TA1_N20(d):
    analog(d); d.set(LimHH=1.0e11, LimH=1.0e11, Raw=20.0); time.sleep(3.0); d.eq("parked at 1E11: no alarm at 100 %", HH=False, H=False, ParLim=False)
    d.set(LimHH=90.0, LimH=80.0, DlyHHLL=0.5); time.sleep(0.3); n = d.p.get("MAIN.nLimTA1"); d.set(LimHH=1.0e30); time.sleep(1.0)
    d.eq("parked at 1E30: the last good one, 90", LimHH=90.0, HH=True); d.ok("shown", d.p.get("MAIN.nLimTA1") > n)


@case("TV1", "a travel time of years, and a travel that lasts that long")
def test_TV1_N15(d):
    valve(d); d.set(TravTime=1.0e9, AutoCmd=True, ZSO=False, ZSC=False); time.sleep(0.3); stays(d, {"fbTrav.ET": 5.0e8}); d.eq("no fault", Fault=False)


@case("TA1", "an energy counter as measurement, up to 1E11")
def test_TA1_N16(d):
    analog(d); d.set(EuHi=1.0e11, FiltT=0.5, Raw=20.0); time.sleep(6.0); d.ok("the value, through the filter", abs(d.get("Pv") - 1.0e11) < 1e6, "Pv", "rF")


@case("TP1", "a large gain far from the set value: integral and derivative of a million are numbers that may be there")
def test_TP1_N17(d):
    pid(d); d.set(Kp=1000.0, Ti=0.0, OpSp=50.0, Pv=50.0, OpMode=2); time.sleep(0.3); d.p.c.write_list_by_name({"MAIN.TP1.rI": 1.0e6, "MAIN.TP1.rIOld": 1.0e6, "MAIN.TP1.rIOld2": 1.0e6}); time.sleep(0.3)   # all copies in one request: else the block sees the write
    d.eq("they stay; the output is at its limit", rI=1.0e6, rIOld=1.0e6, Out=100.0)


# ----------------------------------------------------------------------------------------------------- the demo plant, SPEED
SPEED = 30


def plant(d, lvl=1.0):
    p = d.p
    for n, v in (("SPEED", SPEED), ("RUN", False), ("SupplyOk", True), ("LIC01.OpMode", 2), ("LIC01.OpSp", 50.0), ("P01.OpMode", 2), ("XV01.OpMode", 2)):
        p.set("MAIN." + n, v)
    for h in ("HkFbBlk", "HkFbStk", "HkOvl", "HkXvStk", "HkLshh", "HkWire"):
        p.set("MAIN.T01." + h, False)
    p.set("MAIN.T01.Lvl", lvl); time.sleep(0.7)
    for x in ("P01.OpReset", "XV01.OpReset", "AlmAck"):
        p.set("MAIN." + x, True)
    time.sleep(0.3)
    d.ok("start of the test: no trip, no fault, no start limit", not (p.get("MAIN.P01.Tripped") or p.get("MAIN.P01.Fault") or p.get("MAIN.XV01.Fault") or p.get("MAIN.P01.StartInh")))


def lvl(d):
    return d.get("T01.LvlPct")


@case("", "empty tank, plant run; plant time 30 times real time")
def test_PLANT_D1(d):
    plant(d, 0.0); d.p.set("MAIN.RUN", True)
    c0, top, last_out, t = d.get("nCycle"), 0.0, 0.0, 0.0
    while t < 1050:                                         # plant seconds
        v, t = lvl(d), (d.get("nCycle") - c0) * SPEED * 0.1
        top = max(top, v)
        last_out = t if abs(v - 50) > 2 else last_out
        d.rec["samples"].append({"t": round(t, 1), "level": round(v, 2), "fcv": round(d.get("LIC01.Out"), 1)})
        time.sleep(0.09)
    d.ok(f"level inside 50 +-2 % from {last_out:.0f} s on (15 min allowed)", last_out < 900, "T01.LvlPct", "LIC01.Out")
    d.ok(f"never above 60 %: highest {top:.1f}", top < 60)


@case("", "LIC01 in Man at 0 %, then Auto")
def test_PLANT_D2(d):
    plant(d); p = d.p; p.set("MAIN.RUN", True); time.sleep(1)
    p.set("MAIN.LIC01.OpMode", 1); p.set("MAIN.LIC01.OpOut", 0.0)
    d.until("H", lambda: d.get("LT01.H"), 200, 0, SPEED * CYC); d.ok("H before HH", not d.get("LT01.HH") and d.get("P01.Out"), "T01.LvlPct")
    d.until("HH stops P01", lambda: not d.get("P01.Out"), 100, 0, SPEED * CYC); d.ok("first-out 5, no trip", d.get("P01.FirstOut") == 5 and not d.get("P01.Tripped"), "P01.FirstOut", "T01.LvlPct")
    line = p.get("MAIN.fbAlarms.aLine[1].Tag"), p.get("MAIN.fbAlarms.aLine[1].Text"); d.ok(f"first alarm line {line}", line == ("LT01", "High-high"))
    p.set("MAIN.LIC01.OpMode", 2)
    d.until("P01 runs again", lambda: d.get("P01.Out"), 200, 0, SPEED * CYC); d.ok("below 89 %", lvl(d) < 89.1, "T01.LvlPct")


@case("", "LSHH01 trips and heals, then reset")
def test_PLANT_D3(d):
    plant(d); p = d.p; p.set("MAIN.RUN", True); time.sleep(1); d.ok("P01 runs", d.get("P01.Out"), "P01.Status")
    p.set("MAIN.T01.HkLshh", True); time.sleep(0.3); d.ok("tripped, first-out 1", d.get("P01.Tripped") and not d.get("P01.Out") and d.get("P01.FirstOut") == 1, "P01.FirstOut")
    p.set("MAIN.T01.HkLshh", False); time.sleep(0.5); d.ok("healed: still tripped", d.get("P01.Tripped") and not d.get("P01.Out"), "P01.Status")
    p.set("MAIN.P01.OpReset", True); time.sleep(0.4); d.ok("reset: no trip", not d.get("P01.Tripped"), "P01.Status")
    d.ok("no start limit", not d.get("P01.StartInh"), "P01.StartWait"); d.ok("runs again", d.get("P01.Out"), "P01.Status")


@case("", "LT01 wire break with the loop in Auto, real time; healed")
def test_PLANT_D4(d):
    plant(d); p = d.p; p.set("MAIN.RUN", True); time.sleep(8); p.set("MAIN.SPEED", 1); time.sleep(0.3)
    d.ok("in control", d.get("LIC01.Out") > 40 and d.get("P01.Out"), "LIC01.Out")
    p.set("MAIN.T01.HkWire", True)
    d.until("P01 off, output SafeOut in 1 s", lambda: not d.get("P01.Out") and d.get("LIC01.Out") == 0.0, 1.1); d.ok("first-out 6", d.get("P01.FirstOut") == 6, "P01.FirstOut")
    time.sleep(2); p.set("MAIN.T01.HkWire", False)
    s = d.watch(3.0, "LIC01.Out", "LT01.Pv"); d.ok(f"healed: largest step {s:.3f} %", s < 0.5, "LIC01.Out", "LIC01.Forced"); d.ok("P01 runs again", d.get("P01.Out"), "P01.Status")


@case("", "a client writes the TS pin of the plant's blocks: the call gives TS in every cycle, so the time neither stands still nor runs away")
def test_PLANT_D5(d):
    p = d.p; p.set("MAIN.SPEED", 1); time.sleep(0.5); low, high, n = 9.0, 0.0, 0
    for bad in (1.0e-9, 1.0, float("nan")):
        for x in ("P01", "XV01", "LT01", "LIC01"):
            for _ in range(20):
                p.c.write_by_name(f"MAIN.{x}.TS", bad); v = d.get(f"{x}.fbTs.TS"); low, high, n = min(low, v), max(high, v), n + 1
    d.ok(f"{n} writes: the time of a call stays between {low:.3f} and {high:.3f} s", 0.03 < low and high < 0.4)


@case("", "a short wire break that heals: the alarms stay in the list until they are acknowledged; whatever flashes on the page has its line")
def test_PLANT_D6(d):
    plant(d); p = d.p; p.set("MAIN.SPEED", 1); p.set("MAIN.RUN", True); time.sleep(1.0); p.set("MAIN.AlmAck", True); time.sleep(0.5); d.ok("list empty", d.get("fbAlarms.nCount") == 0, "fbAlarms.nCount")
    p.set("MAIN.T01.HkWire", True); time.sleep(1.5); p.set("MAIN.T01.HkWire", False); time.sleep(1.5)

    def lines():
        return [tuple(p.get(f"MAIN.fbAlarms.aLine[{i}].{x}") for x in ("Tag", "Text", "Act", "Unack")) for i in range(1, 7) if p.get(f"MAIN.fbAlarms.aLine[{i}].Prio") > 0]
    li = lines(); d.ok(f"healed, not acknowledged: {li}", ("LT01", "Bad signal", False, True) in li and not d.get("LT01.Bad"), "fbAlarms.nCount", "fbAlarms.nAct", "fbAlarms.nUnack")
    d.ok("each device with a frame has a line", all(any(x[0] == t for x in li) for t in ("LT01", "XV01", "P01", "P02", "LIC01") if d.get(t + ".Unack")))
    p.set("MAIN.AlmAck", True); time.sleep(0.5); li = lines(); d.ok(f"acknowledged: gone from the list {li}", not any(x[0] == "LT01" for x in li) and not d.get("LT01.Unack"))


@case("", "no number and huge numbers written into the plant model, whose level the README tells to write: the PLC runs, the model goes on")
def test_PLANT_D7(d):
    plant(d); p = d.p; p.set("MAIN.SPEED", 1); p.set("MAIN.RUN", True); time.sleep(1.0); n = 0
    for x in ("Lvl", "XvPos", "FcvPos", "rT", "LvlPct", "LtMa", "Qin", "Qout"):
        for bad in (float("nan"), float("inf"), 3.0e38, -1.0e9):
            p.c.write_by_name("MAIN.T01." + x, bad); time.sleep(0.15); v = p.get("MAIN.T01." + x); n += 1
            if not abs(v) < 1e3:
                d.ok(f"{bad} in {x}", False, "T01." + x)
    p.set("MAIN.T01.Lvl", 1.0); time.sleep(0.5); c = p.get("MAIN.nCycle"); time.sleep(0.5); d.ok(f"{n} writes: the PLC runs", p.get("MAIN.nCycle") > c, "T01.LvlPct")


@case("", "the spare P02, added by one entry of devices.json, in Sim")
def test_PLANT_P02(d):
    p = d.p; p.set("MAIN.P02.OpMode", 1); p.set("MAIN.P02.OpStart", True); time.sleep(1.5); d.ok("runs simulated", d.get("P02.Running") and not d.get("P02.Out"), "P02.Status")
    p.set("MAIN.P02.OpStop", True); time.sleep(1.5); d.ok("stops", not d.get("P02.Running"), "P02.Status")
