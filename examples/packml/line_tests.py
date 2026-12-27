"""Tests of the bottling line: tc.sh test <AMS NetId> line_tests.py > out.txt; python3 results.py out.txt
All times are line time. The lanes R1 to R4 are separate copies of the line with its plant (RIGS), each with its own clock: a copy runs until RunTo and
stands still, so what a test reads there does not move. What happened in between comes from the event log. The state table below is typed from the specification,
not read from the chart."""
import json
import math
import struct
import sys
import threading
import time

PARALLEL = True
LOCK = threading.Lock()
Fail = getattr(sys.modules["__main__"], "Failed", AssertionError)
RESET, START, STOP, HOLD, UNHOLD, SUSPEND, UNSUSPEND, ABORT, CLEAR = range(1, 10)
CLEARING, STOPPED, STARTING, IDLE, SUSPENDED, EXECUTE, STOPPING, ABORTING, ABORTED, HOLDING, HELD, UNHOLDING, SUSPENDING, UNSUSPENDING, RESETTING, COMPLETING, COMPLETE = range(1, 18)
M = ["FILLER", "CAPPER", "LABELLER", "PACKER"]
L_START, L_EMPTY, L_STOP, L_ESTOP, L_CLEAR, L_CHANGE, L_NOORDER = range(1, 8)
CAP = [200, 300, 150, 300]
NAN, INF = float("nan"), float("inf")

# the table of the specification: state -> {command: next state}; everything else leaves the state as it is
TABLE = {STOPPED: {RESET: RESETTING}, RESETTING: {}, IDLE: {START: STARTING}, STARTING: {}, EXECUTE: {HOLD: HOLDING, SUSPEND: SUSPENDING}, COMPLETING: {},
         COMPLETE: {RESET: RESETTING}, HOLDING: {}, HELD: {UNHOLD: UNHOLDING}, UNHOLDING: {}, SUSPENDING: {}, SUSPENDED: {UNSUSPEND: UNSUSPENDING}, UNSUSPENDING: {},
         STOPPING: {}, ABORTING: {}, ABORTED: {CLEAR: CLEARING}, CLEARING: {}}
for _s in TABLE:
    if _s not in (STOPPED, STOPPING, ABORTING, ABORTED, CLEARING):
        TABLE[_s][STOP] = STOPPING
    if _s not in (ABORTING, ABORTED):
        TABLE[_s][ABORT] = ABORTING
DONE = {RESETTING: (IDLE, 2), STARTING: (EXECUTE, 3), COMPLETING: (COMPLETE, 2), HOLDING: (HELD, 2), UNHOLDING: (EXECUTE, 2), SUSPENDING: (SUSPENDED, 1),
        UNSUSPENDING: (EXECUTE, 2), STOPPING: (STOPPED, 3), ABORTING: (ABORTED, 1), CLEARING: (STOPPED, 2)}
SC = 0
_X = [RESET, SC, START, SC]
WAY = {STOPPED: [], RESETTING: [RESET], IDLE: [RESET, SC], STARTING: [RESET, SC, START], EXECUTE: _X, COMPLETING: _X + [SC], COMPLETE: _X + [SC, SC], HOLDING: _X + [HOLD],
       HELD: _X + [HOLD, SC], UNHOLDING: _X + [HOLD, SC, UNHOLD], SUSPENDING: _X + [SUSPEND], SUSPENDED: _X + [SUSPEND, SC], UNSUSPENDING: _X + [SUSPEND, SC, UNSUSPEND],
       STOPPING: _X + [STOP], ABORTING: [ABORT], ABORTED: [ABORT, SC], CLEARING: [ABORT, SC, CLEAR]}


class Rig:
    def __init__(self, p, lane, name, text):
        self.p, self.b, self.name, self.text = p, "RIGS." + lane, name, text
        self.checks, self.notes, self.cases = [], [], []
        self.w("Cold", True)
        p.wait(self.b + ".Cold", False, 10)
        self.w("Clock.PASSES", 200)
        self.run(0.5)

    def w(self, name, value):
        self.p.c.write_by_name(f"{self.b}.{name}", value)

    def g(self, name):
        return self.p.get(f"{self.b}.{name}")

    @property
    def t(self):
        return self.g("Clock.MT") / 10

    def run(self, secs):
        to = self.g("Clock.MT") + max(round(secs * 10), 1)
        self.w("Clock.RunTo", to)
        last, seen, t0 = -1, time.monotonic(), time.monotonic()
        while (now := self.g("Clock.MT")) < to:
            if now != last:
                last, seen = now, time.monotonic()
            if time.monotonic() - seen > 10:          # the PLC is stopped: no use in waiting
                raise Fail(f"no pass for 10 s at {now}, wanted {to}: is the PLC in run?")
            if time.monotonic() - t0 > 140:
                raise Fail(f"the line stands at pass {now} of {to}")
            time.sleep(0.005)

    def until(self, cond, most, step=1.0):
        """run in steps until cond(); the time it took, or None"""
        t0 = self.t
        while not cond():
            if self.t - t0 >= most:
                return None
            self.run(step)
        return self.t - t0

    def cmd(self, m, c):
        """a command the way a MES gives it, by the PackTags"""
        self.w(f"Lin.{m}.PT.Command.CntrlCmd", c)
        self.w(f"Lin.{m}.PT.Command.CmdChangeRequest", True)
        self.run(0.1)

    def line(self, c):
        self.w("Lin.OpCmd", c)
        self.run(0.1)

    def st(self, m):
        return self.g(f"Lin.{m}.PT.Status.StateCurrent")

    def all(self):
        return [self.st(m) for m in M]

    def reason(self, m):
        return self.g(f"Lin.{m}.PT.Admin.StopReason.ID")

    def buf(self):
        return list(self.g("Pl.aBuf"))

    def bal(self):
        return [self.g("Pl.Balance"), self.g("Pl.BalBad")]

    def events(self, since=0.0, src=None, code=None):
        """[(time, source, code, value)], the oldest first"""
        import pyads
        n = self.g("Lin.Evt.N")
        raw = bytes(self.p.c.read_by_name(f"{self.b}.Lin.Evt.aE", pyads.PLCTYPE_BYTE * 2400))
        e = [struct.unpack_from("<ihhi", raw, (i % 200) * 12) for i in range(max(0, n - 200), n)]
        return [(a / 10, s, c, v) for a, s, c, v in e if a / 10 >= since and (src is None or s == src) and (code is None or c == code)]

    def entered(self, m, state, since=0.0):
        return next((e[0] for e in self.events(since, M.index(m) + 1, 1) if e[3] == state), None)

    def bench(self, coupled=True, prod=1):
        """the filler alone, with an endless source and sink"""
        self.w("Lin.Alone", True); self.w("Pl.Solo", 1); self.w("Pl.Rejects", False); self.pin("loose", "FILLER", not coupled)
        self.run(0.2)

    def pin(self, kind, m, on):
        """the test pins of a machine: loose (it does not look at its conveyors), hold (its acting states do not end), sc (state complete, once), deaf (its chart takes no command).
        They are rows of the line and count on a rig only; on the blocks before that the pins of the machine itself were open"""
        import pyads
        try:
            self.w({"loose": "Lin.aLoose", "hold": "Lin.aHold", "sc": "Lin.aSC", "deaf": "Lin.aDeaf"}[kind] + f"[{M.index(m) + 1}]", on)
        except pyads.ADSError:
            self.w(f"Lin.{m}." + {"loose": "Coupled", "hold": "TstHold", "sc": "TstSC"}[kind], not on if kind == "loose" else on)

    def make(self, m="FILLER"):
        self.cmd(m, RESET); self.run(3); self.cmd(m, START)
        self.until(lambda: self.st(m) == EXECUTE, 10, 0.1)

    def up(self, secs=60, rejects=False):
        """the whole line runs"""
        self.w("Pl.Rejects", rejects)
        self.line(L_START)
        self.until(lambda: self.g("Lin.nStep") == 3, 60)
        self.run(secs)

    def check(self, what, want, got, ok):
        self.checks.append({"check": what, "expected": want, "got": rnd(got), "ok": bool(ok)})

    def done(self):
        r = {"test": self.name, "what": self.text, "bench": "TwinCAT 4026.29, user-mode runtime", "when": time.strftime("%Y-%m-%d %H:%M"), "program": self.p.get("MAIN.Source"), "pass": all(c["ok"] for c in self.checks), "line_s": round(self.t), "checks": self.checks, "notes": self.notes}
        if self.cases:
            r["cases"] = self.cases
        with LOCK:
            print("@" + self.name + " " + json.dumps(r))
        bad = [c for c in self.checks if not c["ok"]]
        if bad:
            raise Fail("; ".join(f"{c['check']}: {c['got']}, expected {c['expected']}" for c in bad))


def rnd(v):
    return round(v, 4) if isinstance(v, float) else [rnd(x) for x in v] if isinstance(v, (list, tuple)) else v


# ---- end of the rig
# ------------------------------------------------------------------------------------------------ stage 1: one machine
def go(r, state):
    """from any state to this one: over Aborted and Stopped, then the way of the table"""
    if r.st("FILLER") != STOPPED:
        for c in (ABORT, SC, CLEAR, SC):
            step(r, c)
    for c in WAY[state]:
        step(r, c)
    return r.st("FILLER") == state


def step(r, c):
    if c == SC:
        r.pin("sc", "FILLER", True); r.run(0.1)
    else:
        r.cmd("FILLER", c)


def test_R1_T1(p):
    r = Rig(p, "R1", "T1", "from each of the 17 states each of the 9 commands; then state complete from each acting state")
    r.bench(coupled=False)
    r.pin("hold", "FILLER", True)
    bad, lost = [], []
    for s in sorted(TABLE):
        for c in range(1, 10):
            if not go(r, s):
                lost.append([s, r.st("FILLER")])
            n0 = r.g("Lin.FILLER.Pg.nRef")
            r.cmd("FILLER", c)
            got, ref, want = r.st("FILLER"), r.g("Lin.FILLER.Pg.nRef") - n0, TABLE[s].get(c, s)
            ok = got == want and ref == (0 if c in TABLE[s] else 1)
            r.cases.append(f"state {s} command {c}: {got}, table {want}, refused {ref}: {'ok' if ok else 'WRONG'}")
            if not ok:
                bad.append([s, c, got, want, ref])
    r.check("153 cases: the state of the table, or unchanged and logged as refused", "0 wrong", [len(r.cases), bad, lost], len(r.cases) == 153 and not bad and not lost)
    for s, (to, secs) in sorted(DONE.items()):
        go(r, s)
        r.run(secs + 3)                                           # less than its limit of 5 s more
        a = r.st("FILLER") == s
        r.pin("hold", "FILLER", False); go(r, STOPPED)
        r.pin("hold", "FILLER", True)
        for c in WAY[s]:
            step(r, c)
        t0 = r.t
        r.pin("hold", "FILLER", False)
        got = r.until(lambda: r.st("FILLER") != s, 15, 0.1)
        r.check(f"state {s}: held 3 s longer by the test switch, then complete", f"to {to} after {secs} to {secs + 1} s", [a, r.st("FILLER"), got], a and got is not None and secs - 0.15 <= got <= secs + 1)
        n = r.until(lambda: r.st("FILLER") == to, 1, 0.1)
        r.pin("hold", "FILLER", True)
    r.done()


def test_R1_T2(p):
    r = Rig(p, "R1", "T2", "unit modes: change only in Stopped or Aborted, Maintenance at 30 %, Manual jog")
    r.bench()

    def mode(m):
        r.w("Lin.FILLER.PT.Command.UnitMode", m); r.w("Lin.FILLER.PT.Command.UnitModeChangeRequest", True); r.run(0.1)
        return r.g("Lin.FILLER.PT.Status.UnitModeCurrent")
    r.cmd("FILLER", RESET); r.run(3)
    a = [r.st("FILLER"), mode(2)]
    r.cmd("FILLER", START); r.run(5)
    b = [r.st("FILLER"), mode(3)]
    r.check("change in Idle and in Execute", "refused: mode 1", [a, b, len(r.events(0, 1, 4))], a == [IDLE, 1] and b == [EXECUTE, 1] and len(r.events(0, 1, 4)) == 2)
    r.cmd("FILLER", STOP); r.run(5)
    r.check("no such mode, in Stopped", "refused", [mode(0), mode(4)], [mode(0), mode(4)] == [1, 1])
    n0, pl = r.g("Lin.FILLER.PT.Admin.ProdProcessedCount"), r.g("Lin.FILLER.Oee.Sh.tPlan")
    r.check("Maintenance in Stopped", "2", mode(2), r.g("Lin.FILLER.Mode") == 2)
    r.make(); r.run(5)
    r.w("Pl.SrcCut", True); r.w("Pl.aBuf[1]", 0); r.run(10)
    s = r.st("FILLER"); r.w("Pl.SrcCut", False)
    life = r.g("Lin.FILLER.ProdProcessedTotal"); r.run(60)
    d = r.g("Lin.FILLER.ProdProcessedTotal") - life
    r.check("speed in Maintenance", "at most 30 % of 300: 90 bottles/min", [r.g("Lin.FILLER.PT.Status.MachSpeed"), r.g("Lin.FILLER.PT.Status.CurMachSpeed"), d], r.g("Lin.FILLER.PT.Status.CurMachSpeed") <= 90.01 and 85 <= d <= 91)
    r.check("starved in Maintenance", "no Suspend", s, s == EXECUTE)
    r.check("nothing to the OEE", "count and planned time stand", [r.g("Lin.FILLER.PT.Admin.ProdProcessedCount") - n0, r.g("Lin.FILLER.Oee.Sh.tPlan") - pl], r.g("Lin.FILLER.PT.Admin.ProdProcessedCount") == n0 and r.g("Lin.FILLER.Oee.Sh.tPlan") - pl <= 1)
    r.cmd("FILLER", ABORT); r.run(3)
    r.check("Manual in Aborted", "3", mode(3), r.g("Lin.FILLER.Mode") == 3)
    r.cmd("FILLER", CLEAR); r.run(4)
    r.cmd("FILLER", RESET)
    a = [r.st("FILLER"), r.g("Pl.aIn[1]"), r.g("Pl.aBuf[1]")]
    r.w("Lin.FILLER.Pg.Jog", True); r.run(3); b = [r.g("Lin.aCmd[1].Run"), r.g("Pl.aSpd[1]"), r.st("FILLER")]
    r.w("Lin.FILLER.Pg.Jog", False); r.run(1); c = [r.g("Lin.aCmd[1].Run"), r.g("Pl.aSpd[1]")]
    r.w("Lin.FILLER.Pg.Jog", True); r.run(12); d = r.g("Lin.aCmd[1].Run")
    r.check("Manual: Reset refused, jog turns at 20 % while held down", "Stopped throughout, still when let go, at most 10 s", [a[0], b, c, d], a[0] == STOPPED and b == [True, 20.0, STOPPED] and c == [False, 0.0] and not d)
    r.check("bottles do not move in the jog", "as before", [r.g("Pl.aIn[1]"), r.g("Pl.aBuf[1]")], [r.g("Pl.aIn[1]"), r.g("Pl.aBuf[1]")] == a[1:])
    r.done()


def test_R1_T3(p):
    r = Rig(p, "R1", "T3", "source cut: Suspended, no fills; source back; Abort, Clear, Reset, Start")
    r.bench(); r.make(); r.run(30)
    r.w("Pl.SrcCut", True)
    r.until(lambda: r.g("Pl.aBuf[1]") <= 2, 60, 0.1); t0 = r.t
    r.until(lambda: r.st("FILLER") == SUSPENDED, 20, 0.1)
    a = [r.entered("FILLER", SUSPENDING, t0 - 1) - t0, r.t - t0, r.reason("FILLER"), r.g("Lin.FILLER.PT.Status.EquipmentInterlock.Starved")]
    r.check("starved", "Suspended within 5 s, reason 1", a, a[1] <= 5 and a[2:] == [1, True])
    n = [r.g("Lin.FILLER.Fil.nFill"), r.g("Pl.aIn[1]"), r.g("Pl.Src")]; r.run(60)
    r.check("no bottle, no fill", "fill count stands", [n[0], r.g("Lin.FILLER.Fil.nFill")], r.g("Lin.FILLER.Fil.nFill") == n[0])
    r.w("Pl.SrcCut", False)
    s = r.until(lambda: r.st("FILLER") == EXECUTE, 30, 0.1)
    r.run(20)
    r.check("source back", "Execute, no bottle lost: balance 0", [s, r.bal(), r.g("Lin.FILLER.Fil.nFill") - n[0]], s is not None and r.bal() == [0, 0] and r.g("Lin.FILLER.Fil.nFill") > n[0])
    out = []
    for c, to in ((ABORT, ABORTED), (CLEAR, STOPPED), (RESET, IDLE), (START, EXECUTE)):
        r.cmd("FILLER", c); out.append([to, r.until(lambda: r.st("FILLER") == to, 10, 0.1), r.reason("FILLER")])
    r.check("Abort, Clear, Reset, Start", "Aborted, Stopped, Idle, Execute; reason 16 until Execute", out, all(x[1] is not None for x in out) and [x[2] for x in out] == [16, 16, 16, 0])
    r.check("bottles", "balance 0", r.bal(), r.bal() == [0, 0])
    r.done()


def test_R1_T10(p):
    r = Rig(p, "R1", "T10", "OEE by hand: 60 min planned, 270 bottles/min, a 6 min fault, every 90th bottle short filled")
    r.bench(); r.w("Pl.aEvery[1]", 90); r.w("Lin.FILLER.PT.Command.MachSpeed", 270.0)
    r.make(); t0 = r.entered("FILLER", EXECUTE)
    r.run(1200)
    r.w("Pl.aFail[1]", True); r.run(360)
    s = [r.st("FILLER"), r.reason("FILLER")]
    r.w("Pl.aFail[1]", False); r.run(0.1); r.cmd("FILLER", UNHOLD)
    r.run(3600 - (r.t - t0))
    o = [r.g(f"Lin.FILLER.Oee.{x}") for x in "APQ"] + [r.g("Lin.FILLER.Oee.Oee")]
    n = [r.g("Lin.FILLER.Oee.Sh.tPlan") / 600, r.g("Lin.FILLER.Oee.Sh.tRun") / 600, r.g("Lin.FILLER.PT.Admin.ProdProcessedCount"), r.g("Lin.FILLER.PT.Admin.ProdDefectiveCount")]
    r.check("the fault", "Held, reason 15", s, s == [HELD, 15])
    for name, want, got in zip(("A", "P", "Q", "OEE"), (0.900, 0.900, 0.9889, 0.801), o):
        r.check(name, f"{want} +- 0.005", got, abs(got - want) <= 0.005)
    r.check("planned, run, total, defective", "60 min, 54 min, 14 580, 162", n, abs(n[0] - 60) < 0.2 and abs(n[1] - 54) < 0.2 and abs(n[2] - 14580) < 60 and abs(n[3] - 162) <= 2)
    r.check("time by reason", "6 min under 15, one stop", [r.g("Lin.FILLER.Oee.Sh.aBy[15]") / 600, r.g("Lin.FILLER.Oee.Sh.nStops")], abs(r.g("Lin.FILLER.Oee.Sh.aBy[15]") / 600 - 6) < 0.1 and r.g("Lin.FILLER.Oee.Sh.nStops") == 1)
    r.done()


def test_R1_X1(p):
    r = Rig(p, "R1", "X1", "rows of rejects at filler and capper, refused commands, a Hold with its cause still there, Suspend from outside")
    r.bench(); r.make(); r.run(20)
    r.w("Pl.aNext[1]", 4); r.run(5); a = [r.st("FILLER"), r.g("Lin.FILLER.PT.Admin.ProdDefectiveCount")]
    r.w("Pl.aNext[1]", 5); r.run(5); b = [r.st("FILLER"), r.reason("FILLER"), r.g("Lin.FILLER.PT.Admin.Alarm[0].ID")]
    r.check("4, then 5 short fills in a row", "nothing; Held, reason and alarm 10", [a, b], a == [EXECUTE, 4] and b == [HELD, 10, 10])
    r.cmd("FILLER", UNHOLD); r.run(4)
    r.check("Unhold", "Execute, alarm and reason gone", [r.st("FILLER"), r.reason("FILLER"), r.g("Lin.FILLER.PT.Admin.Alarm[0].ID")], [r.st("FILLER"), r.reason("FILLER"), r.g("Lin.FILLER.PT.Admin.Alarm[0].ID")] == [EXECUTE, 0, 0])
    r.w("Pl.aFail[1]", True); r.run(5); r.cmd("FILLER", UNHOLD); r.run(1)
    a = [r.st("FILLER"), r.reason("FILLER"), r.events(0, 1, 2)[-1][3]]
    r.w("Pl.aFail[1]", False); r.run(0.2); r.cmd("FILLER", UNHOLD); r.run(4)
    r.check("drive fault: Unhold with the fault there, then without", "refused 51102, Held; Execute", [a, r.st("FILLER")], a == [HELD, 15, 51102] and r.st("FILLER") == EXECUTE)
    r.cmd("FILLER", SUSPEND); r.run(20); a = [r.st("FILLER"), r.reason("FILLER")]
    r.cmd("FILLER", UNSUSPEND); r.run(4)
    r.check("Suspend from outside", "Suspended until Unsuspend, reason 21", [a, r.st("FILLER")], a == [SUSPENDED, 21] and r.st("FILLER") == EXECUTE)
    n = r.g("Lin.FILLER.Pg.nRef")
    for c in (0, 10, -1, 2147483647):
        r.cmd("FILLER", c)
    r.check("commands 0, 10, -1, 2147483647", "4 refused, Execute", [r.g("Lin.FILLER.Pg.nRef") - n, r.st("FILLER")], [r.g("Lin.FILLER.Pg.nRef") - n, r.st("FILLER")] == [4, EXECUTE])
    r.w("Lin.FILLER.PT.Command.Product[0].ProductID", 3); r.run(1); a = [r.g("Lin.FILLER.Prod"), r.g("Lin.FILLER.PT.Command.Product[0].ProductID")]
    r.cmd("FILLER", STOP); r.run(5)
    r.w("Lin.FILLER.PT.Command.Product[0].ProductID", 7); r.run(1); b = r.g("Lin.FILLER.Prod")
    r.w("Pl.FmtPass", 100); r.w("Lin.FILLER.PT.Command.Product[0].ProductID", 3); r.run(1); r.cmd("FILLER", RESET); r.run(4); c = [r.g("Lin.FILLER.Prod"), r.st("FILLER"), r.g("Lin.FILLER.PT.Admin.MachDesignSpeed")]
    r.run(10)
    r.check("another product in Execute; no such product; product 3 in Stopped", "refused; refused; taken, Resetting until the format is ready", [a, b, c, r.st("FILLER")], a == [1, 1] and b == 1 and c == [3, RESETTING, 150.0] and r.st("FILLER") == IDLE)
    r.w("Pl.Solo", 2); r.w("Lin.CAPPER.PT.Command.Product[0].ProductID", 1); r.run(1); r.make("CAPPER"); r.run(10)
    r.w("Pl.aNext[2]", 2); r.run(4); a = r.st("CAPPER"); r.w("Pl.aNext[2]", 3); r.run(4)
    r.check("capper: 2, then 3 bad torques in a row", "nothing; Held, reason 11", [a, r.st("CAPPER"), r.reason("CAPPER")], [a, r.st("CAPPER"), r.reason("CAPPER")] == [EXECUTE, HELD, 11])
    r.done()


# ------------------------------------------------------------------------------------------------ stages 2 and 3: the line
def test_R2_T4(p):
    r = Rig(p, "R2", "T4", "PACKER Held: the line blocks from its end; Unhold")
    r.up(); t0 = r.t
    r.cmd("PACKER", HOLD)
    s = r.until(lambda: r.all() == [SUSPENDED] * 3 + [HELD] and not r.g("Lin.SrcRun"), 900)
    t = [r.entered(m, SUSPENDING, t0) for m in ("LABELLER", "CAPPER", "FILLER")]
    r.check("Suspended-blocked from the end to the front, the source stops", "LABELLER, CAPPER, FILLER; reason 2", [s, t, [r.reason(m) for m in M]], s is not None and None not in t and t == sorted(t) and [r.reason(m) for m in M] == [2, 2, 2, 20])
    n = [r.buf(), r.g("Pl.Src"), r.g("Pl.Packed")]
    r.run(60)
    r.check("it stands", "nothing moves", [r.buf(), r.g("Pl.Src")], [r.buf(), r.g("Pl.Src"), r.g("Pl.Packed")] == n)
    r.cmd("PACKER", UNHOLD); t1 = r.t
    s = r.until(lambda: r.all() == [EXECUTE] * 4, 200, 0.5)
    back = [r.entered(m, EXECUTE, t1) for m in M]
    r.check("Unhold", "all back in Execute within 120 s", [round(x - t1, 1) if x else None for x in back], None not in back and max(back) - t1 <= 120)
    r.run(60)
    r.check("no bottle lost", "balance 0 in every pass", r.bal(), r.bal() == [0, 0])
    r.done()


def test_R2_T5(p):
    r = Rig(p, "R2", "T5", "source cut: the line starves from its front")
    r.up(); t0 = r.t
    r.w("Pl.SrcCut", True)
    s = r.until(lambda: r.all() == [SUSPENDED] * 4, 900)
    e = [[x[0] for x in r.events(t0, k, 1) if x[3] == SUSPENDING] for k in (1, 2, 3, 4)]
    r.check("Suspended-starved front to back", "in the order of the line, reason 1", [s, e, [r.reason(m) for m in M]], s is not None and all(e) and [x[0] for x in e] == sorted(x[0] for x in e) and [r.reason(m) for m in M] == [1] * 4)
    r.run(120)
    e = [len([x for x in r.events(t0, k, 1) if x[3] == SUSPENDING]) for k in (1, 2, 3, 4)]
    r.check("Suspends", "one for each machine", e, e == [1] * 4)
    r.w("Pl.SrcCut", False)
    s = r.until(lambda: r.all() == [EXECUTE] * 4, 300)
    r.check("source back", "all in Execute, balance 0", [s, r.bal()], s is not None and r.bal() == [0, 0])
    r.done()


def test_R3_T6(p):
    r = Rig(p, "R3", "T6", "2 h with random faults: the balance of the bottles")
    r.w("Pl.Random", True); r.w("Crew.On", True)
    r.up(0, rejects=True)
    log = []
    for m in range(120):
        r.run(60)
        src, pk = r.g("Pl.Src"), r.g("Pl.Packed")
        inn, rej = list(r.g("Pl.aIn")), list(r.g("Pl.aRej"))
        log.append([src, r.buf(), inn, rej, pk, src - sum(r.buf()) - sum(inn) - sum(rej) - pk])
    r.check("balance worked out by the test at each minute", "120 times 0", [len(log), [k for k, x in enumerate(log) if x[5]]], len(log) == 120 and not any(x[5] for x in log))
    r.check("balance in every pass", "0 passes off", r.bal(), r.bal() == [0, 0])
    f = list(r.g("Pl.aFaults"))
    r.check("random faults", "at least one at each machine", f, min(f) >= 1)
    r.check("defects", "about p of the bottles", [log[-1][3], log[-1][0]], all(0.3 * q < n / log[-1][0] < 2.5 * q for n, q in zip(log[-1][3], (0.001, 0.002, 0.003))) and log[-1][3][3] == 0)
    o = [r.g(f"Lin.OeeL.{x}") for x in ("A", "P", "Q", "Oee")]
    r.check("the line's OEE", "between 0.5 and 1, equals good / (planned time x line rate)", o, 0.5 < o[3] < 1 and abs(o[3] - r.g("Lin.OeeL.Sh.nGood") / (r.g("Lin.OeeL.Sh.tPlan") / 600 * 300)) < 0.01)
    r.notes += [f"last minute: source, conveyors, inside, rejects, packed, balance = {log[-1]}", f"line A, P, Q, OEE = {rnd(o)}", f"faults by machine {f}, labels left {r.g('Lin.LABELLER.Lab.nLeft')}"]
    r.done()


def test_R2_T7(p):
    r = Rig(p, "R2", "T7", "vision rejects in a row at the LABELLER; the reel")
    r.up()
    r.w("Pl.aNext[3]", 4); r.run(10); a = [r.st("LABELLER"), len([1 for e in r.events(0, 3, 1) if e[3] == HOLDING])]
    r.w("Pl.aNext[3]", 5); r.until(lambda: r.st("LABELLER") == HELD, 20)
    r.check("4, then 5 in a row", "nothing; Held, reason 13", [a, r.st("LABELLER"), r.reason("LABELLER")], a == [EXECUTE, 0] and [r.st("LABELLER"), r.reason("LABELLER")] == [HELD, 13])
    r.cmd("LABELLER", UNHOLD); r.run(20); a = r.st("LABELLER")
    r.w("Lin.LABELLER.Lab.nLeft", 160); r.run(10); w = [r.g("Lin.LABELLER.Lab.nLeft"), r.g("Lin.LABELLER.PT.Admin.Warning[0].ID")]
    n = [r.g("Lin.LABELLER.Lab.nLeft"), r.g("Pl.aIn[3]"), r.g("Pl.aRej[3]")]
    t0 = r.t; r.until(lambda: r.st("LABELLER") == HELD, 120)
    out = [r.st("LABELLER"), r.reason("LABELLER"), r.g("Lin.LABELLER.Lab.nLeft")]
    r.check("5 % of the reel left; empty", "warning 101; Held, reason 12, no label below 0", [a, w, out], a == EXECUTE and w[0] < 150 and w[1] == 101 and out == [HELD, 12, 0])
    r.cmd("LABELLER", UNHOLD); r.run(3); a = r.st("LABELLER")
    r.w("Lin.LABELLER.Pg.ReelNew", True); r.run(4)
    r.check("Unhold with the empty reel; new reel", "refused; goes on by itself", [a, r.st("LABELLER"), r.g("Lin.LABELLER.Lab.nLeft"), r.g("Lin.LABELLER.PT.Admin.Warning[0].ID")],
            a == HELD and r.st("LABELLER") == EXECUTE and r.g("Lin.LABELLER.Lab.nLeft") > 2900 and r.g("Lin.LABELLER.PT.Admin.Warning[0].ID") == 0)
    r.done()


def test_R2_T8(p):
    r = Rig(p, "R2", "T8", "jam at the exit of C2; bottles that fall off a conveyor")
    r.up()
    r.w("Pl.aJam[3]", True); t0 = r.t; b = r.g("Pl.aBuf[3]")
    r.until(lambda: r.st("LABELLER") == HELD, 20, 0.1)
    t = r.entered("LABELLER", HOLDING, t0)
    a = [t - t0 if t else None, r.st("LABELLER"), r.reason("LABELLER"), r.g("Lin.LABELLER.PT.Admin.Alarm[0].ID")]
    r.check("jam", "LABELLER Holding within 5 s, Held, reason 14", a, t is not None and t - t0 <= 5 and a[1:] == [HELD, 14, 14])
    r.check("bottles", "none left C2, balance 0", [b, r.g("Pl.aBuf[3]"), r.bal()], r.g("Pl.aBuf[3]") >= b and r.bal() == [0, 0])
    r.w("Pl.aJam[3]", False); r.cmd("LABELLER", UNHOLD); r.run(30)
    r.check("cleared, Unhold", "Execute", r.st("LABELLER"), r.st("LABELLER") == EXECUTE)
    w0 = r.g("Lin.CAPPER.PT.Admin.Warning[0].ID")
    r.w("Pl.aLose[2]", 3); r.run(3); w1 = r.g("Lin.CAPPER.PT.Admin.Warning[0].ID"); r.run(12)
    r.w("Pl.aLose[2]", 4); r.run(3); w2 = r.g("Lin.CAPPER.PT.Admin.Warning[0].ID"); r.run(12)
    r.check("3, then 4 bottles fall off C1", "nothing; warning 102 for 10 s", [w0, w1, w2, r.g("Lin.CAPPER.PT.Admin.Warning[0].ID"), r.g("Pl.Lost")], [w0, w1, w2, r.g("Lin.CAPPER.PT.Admin.Warning[0].ID"), r.g("Pl.Lost")] == [0, 0, 102, 0, 7])
    r.done()


def test_R4_T9(p):
    r = Rig(p, "R4", "T9", "start from the last machine to the first, run-out")
    r.up(180)
    t = [r.entered(m, STARTING) for m in reversed(M)] + [e[0] for e in r.events(0, 0, 11)][:1]
    e = [r.entered(m, EXECUTE) for m in reversed(M)]
    r.check("PACKER, LABELLER, CAPPER, FILLER, source", "each 2 s behind the Execute of the one after it", [t, e], len(t) == 5 and None not in t + e and all(1.9 <= b - a <= 2.4 for a, b in zip(e, t[1:])))
    r.w("Pl.aNext[1]", 1); t0 = r.t
    r.line(L_EMPTY)
    s = r.until(lambda: r.g("Lin.nStep") == 0, 900)
    c = [r.entered(m, COMPLETE, t0) for m in M]
    r.check("run-out", "Complete front to back, then all Stopped", [s, c, r.all()], s is not None and None not in c and c == sorted(c) and r.all() == [STOPPED] * 4)
    r.check("conveyors and machines", "empty", [r.buf(), list(r.g("Pl.aIn")), r.bal()], r.buf() == [0] * 4 and list(r.g("Pl.aIn")) == [0] * 4 and r.bal() == [0, 0])
    pk = [r.g("Lin.PACKER.Pck.nCases") * 24 + r.g("Lin.PACKER.Pck.nOpen"), r.g("Pl.Packed"), r.g("Pl.Src")]
    r.check("cases x 24 and the open one", "the packed bottles; source minus the rejected one", pk, pk[0] == pk[1] == pk[2] - 1)
    r.check("the order is done", "no order: planned downtime 31", [r.g("Lin.Order"), r.g("Lin.PD")], [r.g("Lin.Order"), r.g("Lin.PD")] == [False, 31])
    r.done()


def test_R4_T11(p):
    r = Rig(p, "R4", "T11", "end of a shift at 14:00, then at 22:00 and 06:00")
    r.up(600)
    r.w("Lin.Sh.Sod", 14 * 36000 - 600); r.run(59.8)
    n = [r.g(f"Lin.{m}.PT.Admin.ProdProcessedCount") for m in M]; g = r.g("Lin.OeeL.Sh.nGood"); life = r.g("Lin.FILLER.ProdProcessedTotal"); s0 = r.g("Lin.Sh.nShift")
    r.run(1.2)
    rec = [r.g("Lin.aRec[1].Shift"), r.g("Lin.aRec[1].Day")] + [r.g(f"Lin.aRec[1].aM[{k}].nTot") for k in (1, 2, 3, 4)] + [r.g("Lin.aRec[1].aM[5].nGood")]
    r.check("record", "shift 1 of day 1 with the counts of the machines and of the line", [n, g, rec], rec[:2] == [1, 1] and all(0 <= a - b <= 8 for a, b in zip(rec[2:], n + [g])))
    now = [r.g(f"Lin.{m}.PT.Admin.ProdProcessedCount") for m in M]
    r.check("counters", "from 0; the total goes on", [s0, r.g("Lin.Sh.nShift"), now, r.g("Lin.FILLER.Oee.Sh.tPlan"), life, r.g("Lin.FILLER.ProdProcessedTotal")],
            [s0, r.g("Lin.Sh.nShift")] == [1, 2] and max(now) <= 10 and r.g("Lin.FILLER.Oee.Sh.tPlan") <= 12 and r.g("Lin.FILLER.ProdProcessedTotal") >= life)
    old = rec[2]
    r.run(120); r.w("Lin.Sh.Sod", 22 * 36000 - 10); r.run(2); r.run(60); r.w("Lin.Sh.Sod", 24 * 36000 - 10); r.run(2); d = [r.g("Lin.Sh.Day"), r.g("Lin.Sh.nShift"), r.g("Lin.Sh.ShiftDay"), r.g("Lin.aRec[3].Shift")]
    r.w("Lin.Sh.Sod", 6 * 36000 - 10); r.run(2)
    k = [[r.g(f"Lin.aRec[{i}].Shift"), r.g(f"Lin.aRec[{i}].Day")] for i in (1, 2, 3, 4)]
    r.check("two more ends of shifts; midnight in the night shift", "records 3, 2, 1 of day 1; midnight closes nothing", [d, k, r.g("Lin.aRec[3].aM[1].nTot")], d == [2, 3, 1, 0] and k == [[3, 1], [2, 1], [1, 1], [0, 0]] and r.g("Lin.aRec[3].aM[1].nTot") == old)
    for i in range(5):
        r.w("Lin.Sh.Sod", [14, 22, 6, 14, 22][i] * 36000 - 10); r.run(3)
    k = [r.g(f"Lin.aRec[{i}].Shift") for i in range(1, 7)]
    r.check("eight ends", "the last six are kept", k, k == [2, 1, 3, 2, 1, 3])
    r.done()


def test_R4_T12(p):
    r = Rig(p, "R4", "T12", "changeover from A to C")
    r.up(300)
    w = lambda: [r.g("Lin.nRef"), r.g("Lin.nWhy")]
    r.w("Lin.OpProd", 3); r.line(L_CHANGE); a = w() + [r.g("Lin.Prod")]
    r.line(L_STOP); r.until(lambda: r.g("Lin.nStep") == 0, 30); r.line(L_CHANGE); b = w() + [r.all() == [STOPPED] * 4, r.g("Lin.Prod")]
    r.check("while the line runs; behind Stop now, bottles still on the line", "refused 9; refused 10", [a, b], a == [1, 9, 1] and b == [2, 10, True, 1])
    r.up(20); r.line(L_EMPTY); r.until(lambda: r.g("Lin.nStep") == 0, 900)
    pl = [[r.g(f"Lin.{m}.Oee.Sh.tPlan"), r.g(f"Lin.{m}.Oee.Sh.aBy[30]")] for m in M]; av = r.g("Lin.OeeL.A")
    t0 = r.t; r.line(L_CHANGE)
    r.run(300); c = [r.g("Lin.nStep"), r.g("Lin.PD"), r.all()]
    s = r.until(lambda: r.g("Lin.nStep") == 3, 900)
    q = [[r.g(f"Lin.{m}.Oee.Sh.tPlan"), r.g(f"Lin.{m}.Oee.Sh.aBy[30]")] for m in M]
    r.check("changeover", "Stopped, reason 30; line runs again after 10 to 11 min", [c, r.t - t0], c == [6, 30, [STOPPED] * 4] and s is not None and 600 <= r.t - t0 <= 660)
    v = [r.g(f"Lin.{m}.PT.Admin.MachDesignSpeed") for m in M] + [r.g("Lin.SrcSpd"), r.g("Lin.FILLER.Prod"), r.g("Lin.FILLER.PT.Command.Product[0].ProductID")]
    r.check("speeds of C", "150, 165, 172.5, 180, source 180; product 3", v, [round(x, 1) for x in v] == [150, 165, 172.5, 180, 180, 3, 3])
    r.check("time of the changeover", "about 10 min under reason 30, not in the planned time", [[y[1] - x[1], y[0] - x[0]] for x, y in zip(pl, q)], all(6000 <= y[1] - x[1] <= 6400 and y[0] - x[0] <= 400 for x, y in zip(pl, q)))
    n = r.g("Lin.PACKER.Pck.nCases"); k = r.g("Pl.Packed"); r.run(300)
    dn, dk = r.g("Lin.PACKER.Pck.nCases") - n, r.g("Pl.Packed") - k
    r.check("cases of C", "12 bottles", [dn, dk, r.bal()], abs(dk / 12 - dn) <= 1 and dn > 20 and r.bal() == [0, 0])
    r.line(L_EMPTY); r.until(lambda: r.g("Lin.nStep") == 0, 900); r.w("Lin.OpAuto", False); r.w("Lin.OpProd", 2); r.line(L_CHANGE); r.run(620)
    r.check("without the start behind it", "off, Stopped, product 2, no order", [r.g("Lin.nStep"), r.all(), r.g("Lin.Prod"), r.g("Lin.PD")], [r.g("Lin.nStep"), r.all(), r.g("Lin.Prod"), r.g("Lin.PD")] == [0, [STOPPED] * 4, 2, 31])
    r.done()


def test_R4_X2(p):
    r = Rig(p, "R4", "X2", "emergency stop, refused commands of the line, planned downtime")
    why = []

    def no(c):
        n = r.g("Lin.nRef"); r.line(c); why.append(r.g("Lin.nWhy") if r.g("Lin.nRef") == n + 1 else 0)
    a = r.g("Lin.PD")
    no(L_EMPTY); no(L_CLEAR); no(9); r.w("Lin.OpProd", 1); no(L_CHANGE); r.w("Lin.OpProd", 5); no(L_CHANGE)
    r.w("Lin.CAPPER.Pg.OpMode", 2); r.run(0.2); no(L_START); r.w("Lin.CAPPER.Pg.OpMode", 1); r.run(0.2)
    r.check("commands that make no sense now", "refused with 6, 7, 12, 11, 8, 4; no order is planned downtime", [a, why], a == 31 and why == [6, 7, 12, 11, 8, 4])
    r.up(60); b = r.buf()
    r.w("Lin.EStopOk", False); r.run(0.2); s = r.all(); r.run(3)
    r.check("emergency stop pressed", "Abort to all at once, Aborted, line off", [s, r.all(), r.g("Lin.nStep"), r.g("Lin.nState")], s == [ABORTING] * 4 and r.all() == [ABORTED] * 4 and [r.g("Lin.nStep"), r.g("Lin.nState")] == [0, 9])
    why.clear(); no(L_START); no(L_CLEAR); r.cmd("FILLER", CLEAR); a = r.st("FILLER"); r.w("Lin.EStopOk", True); r.run(1); c = r.all(); no(L_START)
    r.check("Start, Clear while it is pressed; let go; Start", "refused, stays Aborted, refused", [why, a, c], why == [1, 1, 5] and a == ABORTED and c == [ABORTED] * 4)
    r.line(L_CLEAR); r.run(4); a = r.all(); r.up(30)
    r.check("Clear, Start", "Stopped, then the line runs with the bottles it had", [a, r.g("Lin.nStep"), r.bal()], a == [STOPPED] * 4 and r.g("Lin.nStep") == 3 and r.bal() == [0, 0])
    r.line(L_STOP); r.run(8)
    x = [r.all(), r.g("Lin.nStep"), r.g("Lin.PD"), r.reason("FILLER"), r.g("Lin.nState")]
    n = r.g("Lin.FILLER.Oee.Sh.tPlan"); r.run(60); d1 = r.g("Lin.FILLER.Oee.Sh.tPlan") - n
    r.line(L_NOORDER); n = r.g("Lin.FILLER.Oee.Sh.tPlan"); r.run(60); d2 = r.g("Lin.FILLER.Oee.Sh.tPlan") - n
    r.check("Stop now", "Stopped, reason 22, a loss; no order: planned", [x, d1, d2], x == [[STOPPED] * 4, 0, 0, 22, 2] and d1 >= 600 and d2 == 0)
    r.up(5); r.w("Lin.Sh.Sod", 10 * 36000 - 10); r.run(5); n = r.g("Lin.PACKER.Oee.Sh.tPlan"); u = r.g("Lin.PACKER.Oee.Sh.tRun"); r.run(20)
    e = [r.g("Lin.PD"), r.g("Lin.PACKER.Oee.Sh.tPlan") - n - (r.g("Lin.PACKER.Oee.Sh.tRun") - u)]
    r.cmd("PACKER", HOLD); r.run(3); n = r.g("Lin.PACKER.Oee.Sh.tPlan"); r.run(60)
    r.check("break: a machine that produces, then one that is Held", "counts as run time; planned downtime 32", [e, r.g("Lin.PACKER.Oee.Sh.tPlan") - n], e == [32, 0] and r.g("Lin.PACKER.Oee.Sh.tPlan") == n)
    r.done()


def test_R3_X3(p):
    r = Rig(p, "R3", "X3", "speed bands with their hysteresis, one machine stopped by hand in the running line")
    r.up(5)
    out = []
    r.w("Pl.Solo", 9)                                             # nothing is fed: the test sets the conveyors itself
    for m, k, cap in (("CAPPER", 2, 300), ("PACKER", 4, 300)):
        for pct in (10, 19, 21, 16, 14, 30, 49, 52, 46, 44):
            r.w(f"Pl.aBuf[{k}]", round(cap * pct / 100)); r.run(0.1)
            out.append([m, pct, round(r.g(f"Lin.{m}.PT.Status.MachSpeed"))])
    want = [270, 270, 300, 300, 270, 300, 300, 330, 330, 300, 270, 270, 300, 300, 270, 300, 300, 360, 360, 300]
    r.check("CAPPER and PACKER by the infeed", str(want), out, [x[2] for x in out] == want)
    out = []
    for pct in (50, 79, 81, 76, 74):
        r.w("Pl.aBuf[2]", round(3 * pct)); r.run(0.1); out.append(round(r.g("Lin.FILLER.PT.Status.MachSpeed")))
    r.check("FILLER by its outfeed at 50, 79, 81, 76, 74 %", "300, 300, 270, 270, 300", out, out == [300, 300, 270, 270, 300])
    out = []
    for v in (200.0, 10.0, 1000.0, 0.0, -5.0):
        r.w("Lin.FILLER.PT.Command.MachSpeed", v); r.run(0.1); out.append(round(r.g("Lin.FILLER.PT.Status.MachSpeed")))
    r.check("operator limit 200, 10, 1000, 0, -5", "200, 150, 300, 300, 300", out, out == [200, 150, 300, 300, 300])
    r.w("Pl.Solo", 0); r.w("Cold", True); p.wait(r.b + ".Cold", False, 10); r.w("Clock.PASSES", 200); r.run(0.5)
    r.up(60)
    r.cmd("CAPPER", STOP); r.run(5); a = [r.st("CAPPER"), r.g("Lin.nStep"), r.g("Lin.nState")]
    r.cmd("CAPPER", RESET); r.run(3); r.cmd("CAPPER", START); r.run(120)
    r.check("CAPPER stopped and started by hand", "the line stays on, all in Execute again", [a, r.all(), r.bal()], a[:2] == [STOPPED, 3] and r.all() == [EXECUTE] * 4 and r.bal() == [0, 0])
    r.cmd("CAPPER", HOLD); r.run(5); r.line(L_EMPTY); r.run(200); a = [r.g("Lin.nStep"), r.st("FILLER"), r.st("CAPPER"), r.g("Lin.nState")]
    r.cmd("CAPPER", UNHOLD); s = r.until(lambda: r.g("Lin.nStep") == 0, 900)
    r.check("run-out with CAPPER Held, then Unhold", "waits for it; then empty", [a, s, r.buf(), r.bal()], a[0] == 4 and a[2] == HELD and s is not None and r.buf() == [0] * 4 and r.bal() == [0, 0])
    r.done()


def test_R3_X4(p):
    r = Rig(p, "R3", "X4", "two commands in one pass; a refusal that is over is no longer shown")
    r.up(60)
    r.w("Lin.FILLER.PT.Command.CntrlCmd", STOP); r.w("Lin.FILLER.Pg.OpCmd", HOLD); r.w("Lin.FILLER.PT.Command.CmdChangeRequest", True); r.run(0.1)
    a = r.st("FILLER"); r.run(0.2)
    r.check("Stop from the MES and Hold on the page in the same pass", "Stopping; the Hold is refused behind it", [a, r.st("FILLER"), r.events(0, 1, 2)[-1:]], a == STOPPING and [e[3] for e in r.events(0, 1, 2)[-1:]] == [HOLD * 10000 + STOPPING * 100 + 1])
    r.run(4); r.cmd("FILLER", RESET); r.run(3); r.cmd("FILLER", START); r.run(30)
    r.check("a refusal is no longer shown once a command is taken", "empty", r.g("Lin.FILLER.Pg.Refusal"), r.g("Lin.FILLER.Pg.Refusal") == "")
    r.line(L_START); a = r.g("Lin.nWhy"); r.line(L_EMPTY); a = [a, r.g("Lin.nWhy")]
    r.check("the same for the line", "2, then 0", a, a == [2, 0])
    r.done()


def test_R3_X5(p):
    for state in (COMPLETE, COMPLETING):
        r = Rig(p, "R3", f"X5{'a' if state == COMPLETE else 'b'}", f"run-out: Stop by hand on the FILLER in state {state}, the others still empty")
        r.up(60); r.line(L_EMPTY)
        r.until(lambda: r.st("FILLER") == COMPLETING, 600, 0.1); r.until(lambda: r.st("FILLER") == state, 5, 0.1)
        r.cmd("FILLER", STOP); r.run(5); a = r.st("FILLER")
        s = r.until(lambda: r.g("Lin.nStep") == 0, 900)
        r.check("the run-out", "ends, the order is done", [a, s, r.buf(), r.g("Lin.Order"), r.bal()], a == STOPPED and s is not None and r.buf() == [0] * 4 and not r.g("Lin.Order") and r.bal() == [0, 0])
        r.done()


def test_R3_X6(p):
    r = Rig(p, "R3", "X6", "Reset by hand on a machine in the changeover, in Production and in Maintenance")
    r.w("Pl.FmtPass", 300); r.w("Lin.OpProd", 3); r.line(L_CHANGE); r.run(3)
    b = [r.reason("FILLER"), r.g("Lin.FILLER.Pg.Reason")]
    r.w("Lin.LABELLER.Pg.OpMode", 2); r.run(0.2); r.cmd("LABELLER", RESET); r.run(15); m = [r.st("LABELLER"), r.g("Lin.nStep")]
    r.cmd("LABELLER", STOP); r.run(4); r.w("Lin.LABELLER.Pg.OpMode", 1)
    r.cmd("CAPPER", RESET); a = r.st("CAPPER"); why = []
    for _ in range(50):
        why.append(r.reason("CAPPER")); r.run(0.1)
    r.until(lambda: r.st("FILLER") == RESETTING, 60, 0.1); q = [r.st("FILLER"), r.reason("FILLER")]
    up = set()
    for _ in range(600):
        if r.g("Lin.nStep") == 3:
            break
        if r.g("Lin.nStep") == 2:
            up |= {(x, r.reason(m)) for m in M if (x := r.st(m)) in (IDLE, STARTING, SUSPENDING, SUSPENDED)}
        r.run(0.1)
    s = r.until(lambda: r.g("Lin.nStep") == 3, 1)
    r.check("stop reason in the start behind the changeover: Starting, then waiting for bottles", "30, as in the account", sorted(up), {x for x, _ in up} >= {STARTING, SUSPENDED} and all(n == 30 for _, n in up))
    r.check("Reset on the CAPPER", "it is stopped again, the line runs", [a, s], a == RESETTING and s is not None)
    r.check("Reset on the LABELLER in Maintenance", "the line leaves it alone and waits", m, m == [RESETTING, 6])
    r.check("stop reason while the line stops the CAPPER", "30 in every pass", why, why and all(x == 30 for x in why))
    r.check("stop reason in the PackTags and in the pop-up, and in Resetting after it", "30, Changeover", [b, q], b == [30, "Changeover"] and q == [RESETTING, 30])
    r.done()


def test_R3_X7(p):
    r = Rig(p, "R3", "X7", "a refusal stays on the page until a command is taken, whatever the machine does by itself")
    r.up(60); r.cmd("PACKER", HOLD); r.until(lambda: r.st("LABELLER") == SUSPENDED, 300)
    r.cmd("LABELLER", HOLD); r.cmd("PACKER", UNHOLD); r.until(lambda: r.st("LABELLER") == EXECUTE, 200)
    a = r.g("Lin.LABELLER.Pg.Refusal")
    r.check("Hold in Suspended, then it goes on by itself", "Hold refused in Suspended", [r.st("LABELLER"), a], r.st("LABELLER") == EXECUTE and a == "Hold refused in Suspended")
    r.w("Lin.FILLER.PT.Command.CntrlCmd", START); r.w("Lin.FILLER.PT.Command.CmdChangeRequest", True); r.run(0.1); r.line(L_STOP); r.run(5)
    r.check("Start in Execute, then Stop of the line", "nothing left", [r.st("FILLER"), r.g("Lin.FILLER.Pg.Refusal")], [r.st("FILLER"), r.g("Lin.FILLER.Pg.Refusal")] == [STOPPED, ""])
    # both in one cycle of the PLC, before the page has shown the refusal: the button waits one pass behind the PackTags
    r.w("Lin.CAPPER.PT.Command.CntrlCmd", START); r.w("Lin.CAPPER.PT.Command.CmdChangeRequest", True); r.w("Lin.CAPPER.Pg.OpCmd", RESET); r.run(1); b = [r.st("CAPPER"), r.g("Lin.CAPPER.Pg.Refusal")]
    r.check("Start in Stopped, Reset one pass later", "Reset is taken, nothing left", b, b == [RESETTING, ""])
    r.done()


def test_R3_X8(p):
    r = Rig(p, "R3", "X8", "Stop of the line in a changeover while a machine in Maintenance runs")
    r.w("Pl.FmtPass", 300); r.w("Lin.OpProd", 3); r.line(L_CHANGE); r.run(1)
    r.w("Lin.FILLER.Pg.OpMode", 2); r.run(0.2); r.cmd("FILLER", RESET); r.until(lambda: r.st("FILLER") == IDLE, 120, 0.1); r.cmd("FILLER", START); n = r.until(lambda: r.st("FILLER") == EXECUTE, 30, 0.1); r.run(3)
    a = [r.st("FILLER"), r.g("Lin.nStep")]
    r.check("before", "it runs, the line is in the changeover and leaves it alone", a, n is not None and a == [EXECUTE, 6])
    r.line(L_STOP); b = r.st("FILLER"); r.w("Pl.aFmt[2]", 1); r.run(8); c = [r.st("FILLER"), r.g("Lin.nWhy")]
    r.check("Stop of the line", "Stopping at once, then Stopped", [b, c], b in (STOPPING, STOPPED) and c == [STOPPED, 0])
    r.cmd("FILLER", RESET); r.run(5)
    d = [r.st("FILLER"), r.g("Lin.nStep")]
    r.check("Reset by hand afterwards, the CAPPER is still being set up", "it is left alone again", d, d[0] in (RESETTING, IDLE) and d[1] == 6)
    r.done()


def test_R3_X9(p):
    for what in ("Stop", "Abort"):
        r = Rig(p, "R3", "X9" + what[0].lower(), f"run-out: {what} by hand on the empty FILLER before it has gone to Completing")
        r.up(60); r.line(L_EMPTY)
        n = r.until(lambda: r.g("Lin.aF[1].BufIn") == 0 and r.g("Lin.aF[1].Inside") == 0, 600, 0.1)
        a = r.st("FILLER")
        r.cmd("FILLER", STOP if what == "Stop" else ABORT)
        s = r.until(lambda: r.g("Lin.nStep") == 0, 900)
        r.check("the run-out", "the FILLER was empty in Execute; the run-out ends, the order is done, no bottle lost", [n, a, s, r.buf(), r.g("Lin.Order"), r.bal()],
                n is not None and a == EXECUTE and s is not None and r.buf() == [0] * 4 and not r.g("Lin.Order") and r.bal() == [0, 0])
        r.done()
    r = Rig(p, "R3", "X9r", "run-out: Stop by hand on the empty FILLER, Reset 1 s after it stands")
    r.up(60); r.line(L_EMPTY); r.until(lambda: r.g("Lin.aF[1].BufIn") == 0 and r.g("Lin.aF[1].Inside") == 0, 600, 0.1)
    r.cmd("FILLER", STOP); r.until(lambda: r.st("FILLER") == STOPPED, 10, 0.1); r.run(1); r.cmd("FILLER", RESET)
    s = r.until(lambda: r.g("Lin.nStep") == 0, 900)
    r.check("the run-out", "ends, the order is done", [s, r.buf(), r.g("Lin.Order"), r.bal()], s is not None and r.buf() == [0] * 4 and not r.g("Lin.Order") and r.bal() == [0, 0])
    r.done()
    r = Rig(p, "R3", "X9i", "run-out: Stop by hand on the FILLER with bottles inside it only")
    r.up(60); r.line(L_EMPTY); n = r.until(lambda: r.g("Lin.aF[1].BufIn") == 0 and r.g("Lin.aF[1].Inside") > 0, 600, 0.1)
    r.cmd("FILLER", STOP); r.run(60); a = [r.g("Lin.aF[1].Inside"), r.g("Lin.aDone[1]"), r.g("Lin.nStep")]
    r.check("a minute later", "it is not through", [n, a], n is not None and a[0] > 0 and a[1:] == [False, 4])
    r.done()
    r = Rig(p, "R3", "X9p", "run-out: the FILLER is held, the CAPPER behind it is empty and stopped by hand")
    r.up(60); r.line(L_EMPTY); r.run(1); r.cmd("FILLER", HOLD)
    n = r.until(lambda: r.g("Lin.aF[2].BufIn") == 0 and r.g("Lin.aF[2].Inside") == 0, 600, 0.5)
    r.cmd("CAPPER", STOP); r.run(30); a = [r.st("CAPPER"), r.g("Lin.aF[1].BufIn") + r.g("Lin.aF[1].Inside"), r.g("Lin.aDone[2]"), r.g("Lin.nStep")]
    r.check("half a minute later", "the CAPPER is not through: bottles are still to come", [n, a], n is not None and a[0] == STOPPED and a[1] > 0 and a[2:] == [False, 4])
    r.cmd("CAPPER", RESET); r.run(5); r.cmd("CAPPER", START); r.run(5); r.cmd("FILLER", UNHOLD)
    s = r.until(lambda: r.g("Lin.nStep") == 0, 900)
    r.check("both go on", "the run-out ends, no bottle on the line", [s, r.buf(), r.g("Lin.Order"), r.bal()], s is not None and r.buf() == [0] * 4 and not r.g("Lin.Order") and r.bal() == [0, 0])
    r.done()
    r = Rig(p, "R3", "X9c", "run-out: Stop by hand on the FILLER with bottles in front of it")
    r.up(60); r.line(L_EMPTY); r.run(1); r.cmd("FILLER", STOP); r.run(120)
    a = [r.g("Lin.nStep"), r.g("Lin.aF[1].BufIn")]
    r.check("two minutes later", "the run-out waits: there are still bottles", a, a[0] == 4 and a[1] > 0)
    r.done()


def test_R2_L30(p):
    r = Rig(p, "R2", "L30", "an input of the motor block that a machine does not use, written once by a client: back in the next pass")
    r.bench()
    rows = [(n, bad, not bad) for n, bad in (("LocRem", False), ("LocStart", True), ("LocStop", False), ("Sim", True), *((f"{k}{i}", False) for k in ("SafIlk", "PrcIlk", "Perm") for i in (1, 2, 3, 4)))] + [("FbTime", 1.0e6, 3.0), ("FbLoss", 1.0e6, 1.0), ("StartWin", 1.0, 3600.0), ("MaxStarts", 1, 0), ("OpMode", 0, 2), ("MaintHrs", 0.001, 0.0), ("MaintStarts", 1, 0)]
    out = []
    for n, bad, good in rows:
        r.w("Lin.FILLER.Drv.M." + n, bad); r.run(0.2)
        v = r.g("Lin.FILLER.Drv.M." + n)
        if abs(v - good) > 1e-4:
            out.append(f"{n} = {v}"); r.w("Lin.FILLER.Drv.M." + n, good)
    r.check(f"{len(rows)} inputs, those that kept it", [], out, not out)
    r.done()


def test_R2_X10(p):
    r = Rig(p, "R2", "X10", "a client writes the unit mode first and its request some passes later")
    r.bench()
    r.w("Lin.FILLER.PT.Command.UnitMode", 2); r.run(0.5)
    a = r.g("Lin.FILLER.Mode")
    r.w("Lin.FILLER.PT.Command.UnitModeChangeRequest", True); r.run(0.1)
    b = [r.g("Lin.FILLER.Mode"), r.g("Lin.FILLER.PT.Command.UnitModeChangeRequest")]
    r.check("5 passes between them", "mode 1 before the request, 2 after it", [a, b], a == 1 and b == [2, False])
    r.w("Lin.FILLER.PT.Command.UnitMode", 7); r.w("Lin.FILLER.PT.Command.UnitModeChangeRequest", True); r.run(0.1)
    c = [r.g("Lin.FILLER.Mode"), r.g("Lin.FILLER.PT.Command.UnitMode")]
    r.check("no such mode", "refused, the tag shows 2 again", c, c == [2, 2])
    r.done()


def test_R1_X11(p):
    r = Rig(p, "R1", "X11", "the signals of a machine and its conveyors read 0 for one pass, each machine in turn, the line at work")
    r.up(120); t0 = r.t; a = []
    for i, m in enumerate(M):
        r.w(f"Pl.aBlind[{i + 1}]", 1); r.run(15); a.append(r.st(m))
    e = [x for x in r.events(t0) if x[2] in (1, 2, 5, 8, 9)]
    r.check("15 s after each", "all in Execute", a, a == [EXECUTE] * 4)
    r.check("in the log", "no change of state, no refusal, no alarm, no warning", e, not e)
    r.check("bottles", "none lost", r.bal(), r.bal() == [0, 0])
    r.done()


def test_R1_X12(p):
    for every in (0, 2):
        r = Rig(p, "R1", f"X12{'b' if every else 'a'}", "jam in front of the CAPPER" + (", its signals read 0 for one pass every 2 s" if every else ""))
        r.up(120); t0 = r.t; r.w("Pl.aJam[2]", True)
        for _ in range(10):
            r.run(2)
            if r.st("CAPPER") != EXECUTE:
                break
            if every:
                r.w("Pl.aBlind[2]", 1)
        t = r.entered("CAPPER", HOLDING, t0); a = [None if t is None else round(t - t0, 1), r.reason("CAPPER")]
        r.check("Holding with the jam alarm", "within 5 s, reason 14", a, t is not None and t - t0 <= 5 and a[1] == 14)
        r.done()


def test_R2_X13(p):
    for what in ("blocked", "starved"):
        r = Rig(p, "R2", "X13" + what[0], f"the CAPPER is suspended, {what}; its signals read 0 for one pass")
        r.up(60)
        if what == "blocked":
            r.cmd("LABELLER", HOLD)
        else:
            r.w("Pl.SrcCut", True)
        n = r.until(lambda: r.st("CAPPER") == SUSPENDED, 300); r.run(20); t0 = r.t; s0 = r.st("CAPPER")
        r.w("Pl.aBlind[2]", 1); r.run(15)
        e = r.events(t0, 2)
        r.check("15 s after it", "still Suspended, nothing in the log", [s0, r.st("CAPPER"), e], n is not None and s0 == SUSPENDED == r.st("CAPPER") and not e)
        r.done()


def into(r, m, state):
    """the machine alone on the bench, from Execute into a state in which its drive runs; there it stays, held by the test pin"""
    back = {STARTING: (STOP, RESET, START), UNHOLDING: (HOLD, UNHOLD), UNSUSPENDING: (SUSPEND, UNSUSPEND), COMPLETING: ()}[state]
    for c in back[:-1]:
        r.cmd(m, c); r.run(5)
    return back[-1] if back else None


def alone(p, lane, name, text, m):
    r = Rig(p, lane, name, text)
    r.bench(); r.w("Pl.Solo", M.index(m) + 1); r.w(f"Lin.{m}.PT.Command.Product[0].ProductID", 1); r.run(1); r.make(m); r.run(10)
    return r


def test_R1_X14(p):
    out = []
    for state in (STARTING, UNHOLDING, UNSUSPENDING):
        r = alone(p, "R1", "X14", "a jam that is there before the CAPPER starts, is unheld or goes on after a Suspend: how long the motor runs against it", "CAPPER")
        c = into(r, "CAPPER", state); r.w("Pl.aJam[2]", True); r.cmd("CAPPER", c)
        r.until(lambda: r.g("Lin.aCmd[2].Run"), 2, 0.1); t0 = r.t
        s = r.until(lambda: not r.g("Lin.aCmd[2].Run"), 15, 0.1); r.run(5)
        out.append((state, None if s is None else round(s, 1), r.st("CAPPER"), r.reason("CAPPER"), r.g("Lin.CAPPER.PT.Admin.Alarm[0].ID")))
    for state, s, st, why, al in out:
        r.check(f"through state {state}: s with the motor on; then", "at most 4.5 s; Held, reason and alarm 14", [s, st, why, al], s is not None and s <= 4.5 and [st, why, al] == [HELD, 14, 14])
    r.done()


def test_R4_X15(p):
    """each state in which the drive runs, held by the test pin so that it never ends, and in it each alarm: the motor stands, whatever the chart does"""
    rows = []
    for m, alarms in (("CAPPER", ("jam", "torque", "overload", "emergency stop", "none")), ("LABELLER", ("reel", "vision"))):
        k = M.index(m) + 1
        for state in (STARTING, UNHOLDING, UNSUSPENDING, COMPLETING):
            for al in alarms:
                if al == "jam" and state == COMPLETING:
                    continue                                    # nothing waits in front of it there
                r = alone(p, "R4", "X15", "an acting state that never ends (held by a test pin) and each alarm in it: the motor stands", m)
                c = into(r, m, state)
                if al == "jam":
                    r.w(f"Pl.aJam[{k}]", True)
                r.pin("hold", m, True)
                r.cmd(m, c) if c else (r.pin("sc", m, True), r.run(0.1))
                s0 = r.st(m); r.run(0.5); on = r.g(f"Lin.aCmd[{k}].Run")
                if al == "torque":
                    r.w("Lin.CAPPER.Cp.Row.nRow", 3)
                elif al == "reel":
                    r.w("Lin.LABELLER.Lab.nLeft", 0)
                elif al == "vision":
                    r.w("Lin.LABELLER.Lab.Row.nRow", 5)
                elif al == "overload":
                    r.w(f"Pl.aFail[{k}]", True)
                elif al == "emergency stop":
                    r.w("Lin.EStopOk", False)
                elif al == "none":                             # nothing waits in front of it: with bottles there it would be called a jam first
                    r.w("Pl.SrcCut", True); r.w(f"Pl.aBuf[{k}]", 0)
                s = r.until(lambda: not r.g(f"Lin.aCmd[{k}].Run"), 20, 0.1)
                n = r.g(f"Lin.{m}.Drv.M.Starts"); r.run(15)
                ids = [r.g(f"Lin.{m}.PT.Admin.Alarm[{i}].ID") for i in range(3)]
                rows.append((m, state, al, s0 == state and on, None if s is None else round(s, 1), r.g(f"Lin.aCmd[{k}].Run"), r.g(f"Lin.{m}.Drv.M.Starts") - n, r.st(m), r.reason(m), ids))
                r.pin("hold", m, False); r.run(5)
                rows[-1] += (r.st(m), [r.g(f"Lin.{m}.PT.Admin.Alarm[{i}].ID") for i in range(3)])
    limit = {"jam": 6.0, "none": 8.0}
    code = {"jam": 14, "torque": 11, "reel": 12, "vision": 13, "overload": 15, "emergency stop": 16, "none": 18}
    for m, state, al, was, s, run, more, st, why, ids, st2, ids2 in rows:
        end, to = (ABORTING, ABORTED) if al == "emergency stop" else (STOPPING, STOPPED)
        ok = was and s is not None and s <= limit.get(al, 0.2) and not run and more == 0 and st == end and why == code[al] and code[al] in ids and st2 == to and code[al] in ids2
        r.check(f"{m}, state {state} held, {al}: was there with the motor on; s until it is off; on again, starts; state, reason, alarms 15 s later; state and alarms with the pin gone",
                f"off within {limit.get(al, 0.2)} s and for good; {end}, held there too, alarm {code[al]}; then {to}, the alarm still there", [was, s, run, more, st, why, ids, st2, ids2], ok)
    r.done()


def test_R3_X20(p):
    """the emergency stop acts at the drive: the chart takes no command (test pin), the button is pressed for 1 s only"""
    rows = []
    for state in (STARTING, EXECUTE, UNHOLDING, UNSUSPENDING, COMPLETING, STOPPED):
        r = alone(p, "R3", "X20", "the emergency stop pressed for 1 s while the chart of the machine takes no command: the motor stands and does not start again by itself", "CAPPER")
        if state == STOPPED:
            r.cmd("CAPPER", STOP); r.run(5); r.w("Lin.CAPPER.Pg.OpMode", 3); r.run(1)
        elif state != EXECUTE:
            c = into(r, "CAPPER", state); r.pin("hold", "CAPPER", True)
            r.cmd("CAPPER", c) if c else (r.pin("sc", "CAPPER", True), r.run(0.1))
        r.pin("deaf", "CAPPER", True)
        if state == STOPPED:
            r.w("Lin.CAPPER.Pg.Jog", True)
        r.run(0.5); was = r.st("CAPPER") == state and r.g("Lin.aCmd[2].Run")
        r.w("Lin.EStopOk", False)
        s = r.until(lambda: not r.g("Lin.aCmd[2].Run"), 1, 0.1); r.run(1); r.w("Lin.EStopOk", True)
        n = r.g("Lin.CAPPER.Drv.M.Starts"); st = r.st("CAPPER"); r.run(4)
        al = [r.g(f"Lin.CAPPER.PT.Admin.Alarm[{i}].ID") for i in range(3)]
        r.pin("deaf", "CAPPER", False); r.pin("hold", "CAPPER", False); r.run(15)
        rows.append((state, was, s, st, r.g("Lin.aCmd[2].Run"), r.g("Lin.CAPPER.Drv.M.Starts") - n, al))
    for state, was, s, st, run, more, al in rows:
        r.check(f"state {state}{', jog' if state == STOPPED else ''}: was there with the motor on; s until it is off; state then; on 20 s later, starts; alarms", "off within 0.2 s, the state is still the same, no start" + ("" if state == STOPPED else ", alarm 16"),
                [was, s, st, run, more, al], was and s is not None and s <= 0.2 and st == state and not run and more == 0 and (state == STOPPED or 16 in al))
    r.done()


def test_R3_X21(p):
    """whatever a machine stood for: after an Abort its stop reason is the emergency stop"""
    out = []
    for how, cmds in (("Held by the operator", (HOLD,)), ("Suspended", (SUSPEND,)), ("Stopped", (STOP,)), ("Unholding after an operator's Hold", (HOLD, UNHOLD))):
        r = alone(p, "R3", "X21", "the emergency stop at a machine that stands for another reason already", "CAPPER")
        for i, c in enumerate(cmds):
            r.cmd("CAPPER", c); r.run(5 if i < len(cmds) - 1 or len(cmds) == 1 else 0.5)
        a = r.reason("CAPPER"); r.w("Lin.EStopOk", False); r.run(5)
        out.append((how, a, r.st("CAPPER"), r.reason("CAPPER"), r.g("Lin.CAPPER.PT.Admin.Alarm[0].ID")))
    for how, a, st, why, al in out:
        r.check(f"{how}: reason before; then state, reason, alarm", "another one; Aborted, 16, 16", [a, st, why, al], a != 16 and [st, why, al] == [ABORTED, 16, 16])
    r.done()


def test_R2_X16(p):
    r = Rig(p, "R2", "X16", "the CAPPER is suspended, starved; the level of its infeed reads wrong for one pass")
    r.up(60); r.w("Pl.SrcCut", True)
    n = r.until(lambda: r.st("CAPPER") == SUSPENDED, 300); r.run(20); s0 = r.st("CAPPER"); r.w("Pl.Rejects", False)
    for v in (31, 300, 100000, -5):
        t0 = r.t; a = r.g("Lin.CAPPER.Oee.Sh.nStops"), r.g("Lin.CAPPER.Drv.M.Starts")
        r.w("Pl.aLevel[2]", v); r.run(15); e = [x for x in r.events(t0, 2) if x[2] == 1]
        r.check(f"{v} bottles for one pass", "still Suspended, no change of state in the log, no stop and no start of the motor counted", [s0, r.st("CAPPER"), e, r.g("Lin.CAPPER.Oee.Sh.nStops") - a[0], r.g("Lin.CAPPER.Drv.M.Starts") - a[1]],
                n is not None and s0 == SUSPENDED == r.st("CAPPER") and not e and (r.g("Lin.CAPPER.Oee.Sh.nStops"), r.g("Lin.CAPPER.Drv.M.Starts")) == a)
    r.done()


def test_R2_X17(p):
    out = []
    for m, k, var, sign in (("LABELLER", 3, "Lab.nLeft", -1), ("FILLER", 1, "Fil.nFill", 1)):
        r = alone(p, "R2", "X17", "the count of bottles into the machine reads wrong for one pass: LABELLER (labels left) and FILLER (fills)", m)
        for v in (3000, 32767, 100, 5, -500):
            n = r.g(f"Lin.{m}.{var}"); r.w(f"Pl.aCount[{k}]", v); r.run(1); d = (r.g(f"Lin.{m}.{var}") - n) * sign
            w = [r.g(f"Lin.{m}.PT.Admin.Warning[{i}].ID") for i in range(3)]; s = r.st(m); r.run(11)
            out.append((m, v, d, s, w, [r.g(f"Lin.{m}.PT.Admin.Warning[{i}].ID") for i in range(3)]))
            if s != EXECUTE:
                r.w(f"Lin.{m}.Pg.ReelNew", True); r.run(5)
    for m, v, d, s, w, w2 in out:
        r.check(f"{m}, {v} for one pass: counted in that second; state; warnings; 11 s later", "4 to 6 bottles; Execute; 103; none", [d, s, w, w2], 3 <= d <= 7 and s == EXECUTE and 103 in w and w2 == [0, 0, 0])
    r.done()


def test_R3_X18(p):
    """what belongs to the test rig does nothing when a client writes it into the machine, or into the line of MAIN"""
    r = Rig(p, "R3", "X18", "the test pins of a machine written by a client; those of the line in MAIN")
    r.up(20)
    for n, bad in (("Coupled", False), ("TstHold", True), ("TstSC", True)):
        t0 = r.t; r.w("Lin.CAPPER." + n, bad); r.run(1); v = r.g("Lin.CAPPER." + n); r.w("Lin.CAPPER." + n, not bad)
        e = [x for x in r.events(t0, 2, 1)]
        r.check(f"CAPPER.{n} written {bad}", f"{not bad} again in the next pass, no change of state", [v, r.st("CAPPER"), e], v == (not bad) and r.st("CAPPER") == EXECUTE and not e)
    import pyads
    for n in ("Rig", "Alone"):
        try:
            p.c.write_by_name("MAIN.Lin." + n, True); time.sleep(0.3); v = p.get("MAIN.Lin." + n); p.c.write_by_name("MAIN.Lin." + n, False)
        except pyads.ADSError:
            v = "no such input"
        r.check(f"MAIN.Lin.{n} written TRUE", "FALSE again in the next pass", v, v is False)
    r.done()


def test_R3_X19(p):
    r = Rig(p, "R3", "X19", "a client writes into outputs that the blocks read again: the state of a machine, the shift; the clock of the calendar stopped")
    r.up(60); r.cmd("CAPPER", HOLD); r.run(5)
    for v in (6, 5, 2, 99, -1):
        t0 = r.t; r.w("Lin.CAPPER.nState", v); r.run(1); e = r.events(t0, 2)
        r.check(f"nState := {v} in Held", "Held, reason 20 still there, nothing in the log", [r.st("CAPPER"), r.reason("CAPPER"), e], [r.st("CAPPER"), r.reason("CAPPER")] == [HELD, 20] and not e)
        if r.reason("CAPPER") != 20:
            r.w("Lin.CAPPER.nReason", 20)
    n = r.g("Lin.FILLER.PT.Admin.ProdProcessedCount")
    for v in (2, 3, 7, 0):
        r.w("Lin.Sh.nShift", v); r.run(0.5)
        a = [r.g("Lin.Sh.nShift"), r.g("Lin.aRec[1].Shift"), r.g("Lin.FILLER.PT.Admin.ProdProcessedCount") >= n]
        r.check(f"nShift := {v}", "shift 1 again, no shift closed, the counters go on", a, a == [1, 0, True])
        if a[1] != 0:
            r.w("Lin.aRec[1].Shift", 0); n = 0
    r.w("Lin.Sh.Tick", False); s = r.g("Lin.Sh.Sod"); r.run(10); d = r.g("Lin.Sh.Sod") - s; r.w("Lin.Sh.Tick", True)
    r.check("Sh.Tick written FALSE", "the clock goes on: 100 passes in 10 s", d, d == 100)
    r.done()


# ------------------------------------------------------------------------------------------------ numbers that are none
MACHINE_REAL = ["rMaxOk", "rPgOld", "rDesign", "rCur", "rPct", "rSet", "Drv.SpdSet", "Drv.Spd", "Drv.M.rSecSvc", "Drv.M.rSec", "Drv.M.aAge[1]", "PT.Status.CurMachSpeed", "PT.Status.MachSpeed",
                "PT.Admin.MachDesignSpeed", "Cmd.Spd", "F.SpdFb"] + ["Pg." + x for x in ("Speed", "SetSpeed", "Design", "BufPct", "A", "P", "Q", "Oee", "HA", "HP", "HQ", "HOee", "Mtbs")]
OEE_REAL = ["Ideal", "Sh.rIdeal", "Hr.rIdeal", "aTgt[1]", "aTgt[5]", "A", "P", "Q", "Oee", "HA", "HP", "HQ", "HOee"]


def alive(r, writes, secs=0.5):
    """write each (symbol, value) into the running line; those after which it does not go on"""
    dead = []
    for name, v in writes:
        r.w(name, v)
        try:
            r.run(secs)
        except Fail:
            dead.append([name, str(v)])
            break
    return dead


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


def everything(p, lane, name, part):
    """every number of the line, its plant model, crew and clock that a client can write, one by one, between two passes"""
    import ctypes, struct
    r = Rig(p, lane, name, "every number that a client can write, with values that are none, huge or outside every row: the PLC runs on")
    r.up(30)
    FMT = dict(INT="<h", DINT="<i", UINT="<H", UDINT="<I", SINT="<b", USINT="<B", BYTE="<B", REAL="<f", LREAL="<d")
    total = kinds = 0
    for root in ("Lin", "Pl", "Crew", "Clock"):
        s, rows = leaves(p, r.b + "." + root)
        for n, off, t in rows[part::4]:                  # shared out over the four lanes, which run at the same time
            total += 1
            f = FMT[t]; typ = ctypes.c_ubyte * struct.calcsize(f)
            vals = (NAN, INF, -1.0e9, 3.0e38) if t in ("REAL", "LREAL") else (0, 33, 127) if t in ("USINT", "BYTE", "SINT") else (0, 33, 32767) if t[0] == "U" else (-32768, -1, 0, 33, 32767)
            for v in vals:
                mt = r.g("Clock.MT")
                old = bytes(p.c.read(s.index_group, s.index_offset + off, typ))
                p.c.write(s.index_group, s.index_offset + off, typ(*struct.pack(f, v)), typ)
                r.w("Clock.RunTo", mt + 2)
                time.sleep(0.025)
                if p.c.read_state()[0] != 5:
                    raise Fail(f"{n} = {v} stopped the PLC ({kinds} writes before)")
                p.c.write(s.index_group, s.index_offset + off, typ(*old), typ)
                kinds += 1
    r.check(f"{total} numbers, {kinds} writes", "the PLC runs, more than 100 numbers", total, total > 100)
    r.w("Cold", True); p.wait(r.b + ".Cold", False, 10); r.w("Clock.PASSES", 200); r.run(0.5)
    r.up(60)
    r.check("after a cold start the line comes up", 3, r.g("Lin.nStep"), r.g("Lin.nStep") == 3)
    r.done()


def test_R1_F22a(p): everything(p, "R1", "F22a", 0)
def test_R2_F22b(p): everything(p, "R2", "F22b", 1)
def test_R3_F22c(p): everything(p, "R3", "F22c", 2)
def test_R4_F22d(p): everything(p, "R4", "F22d", 3)


def test_R4_A4c(p):
    r = Rig(p, "R4", "A4c", "no number in the parameters: MachSpeed over the PackTags and from the page, speeds and limits of the line")
    r.up(60)
    dead, off = [], []
    for v in (NAN, INF, -INF, 3e38, -3e38):
        for name in ("Lin.FILLER.PT.Command.MachSpeed", "Lin.FILLER.Pg.MaxSpeed"):
            r.w("Lin.FILLER.PT.Command.MachSpeed", 250.0); r.run(0.3)
            dead += alive(r, [(name, v)])
            a = [r.g("Lin.FILLER.PT.Command.MachSpeed"), r.g("Lin.FILLER.Pg.MaxSpeed"), r.g("Lin.FILLER.PT.Status.MachSpeed")]
            if a != [250.0, 250.0, 250.0]:
                off.append([name, str(v), a])
    r.check("written 10 times", "the line runs on, 250 stays", [dead, off], not dead and not off)
    r.w("Lin.FILLER.Pg.MaxSpeed", 200.0); r.run(0.3); a = [r.g("Lin.FILLER.PT.Command.MachSpeed"), r.g("Lin.FILLER.PT.Status.MachSpeed")]
    r.w("Lin.FILLER.PT.Command.MachSpeed", 0.0); r.run(0.3); b = [r.g("Lin.FILLER.Pg.MaxSpeed"), r.g("Lin.FILLER.PT.Status.MachSpeed")]
    r.check("200 from the page, 0 over the PackTags", "both places follow", [a, b], a == [200.0, 200.0] and b[0] == 0 and b[1] >= 270)
    r.done()


def test_R4_A4d(p):
    r = Rig(p, "R4", "A4d", "a client writes no number, or a wild one, into the memory of the blocks while the line runs")
    r.up(60)
    names = [f"Lin.LABELLER.{x}" for x in MACHINE_REAL] + [f"Lin.LABELLER.Oee.{x}" for x in OEE_REAL] + [f"Lin.OeeL.{x}" for x in OEE_REAL] + ["Lin.SrcSpd", "Lin.aCmd[3].Spd", "Lin.aRec[1].aM[5].A"]
    names += [f"Pl.{x}" for x in ("SrcSpd", "rSrc", "aCarry[3]", "aSpd[3]", "aF[3].SpdFb")]
    dead = alive(r, [(n, v) for v in (NAN, INF, 3e38) for n in names], 0.3)
    if dead:
        r.check("NaN, infinity, 3E38", "the line runs on", dead, False)
        r.done()
    left = [n for n in names if not dead and not n.startswith("Lin.aRec") and not math.isfinite(r.g(n))]
    r.check(f"NaN, infinity, 3E38 into {len(names)} REAL and LREAL", "the line runs on, every one is a number again", [dead, left], not dead and not left)
    wild = [("Lin.LABELLER.Mode", 99), ("Lin.LABELLER.nReason", 999), ("Lin.LABELLER.nReason", -7), ("Lin.LABELLER.iImb", 5000), ("Lin.LABELLER.nSec", -30000), ("Lin.LABELLER.nTrim", 77), ("Lin.LABELLER.nAge", -5),
            ("Lin.LABELLER.nLast", 99), ("Lin.LABELLER.Lab.nLeft", -100000), ("Lin.LABELLER.Lab.nLeft", 2000000000), ("Lin.LABELLER.Lab.Row.nRow", -9), ("Lin.PACKER.Pck.nOpen", 2000000000),
            ("Lin.LABELLER.Oee.nHour", 99), ("Lin.LABELLER.Oee.nHrOld", 99), ("Lin.Evt.N", -5), ("Lin.Evt.N", 2147483647), ("Lin.nWait", 99), ("Lin.nTry", -30000), ("Lin.Sh.Day", -9), ("Lin.Sh.Sod", -2000000000),
            ("Lin.Sh.Sod", 2000000000), ("Lin.Sh.nShift", 99), ("Lin.PD", 99), ("Pl.aBuf[3]", -5), ("Pl.aIn[3]", 2000000000), ("Pl.aFmt[3]", 99), ("Pl.Solo", 99), ("Pl.aRnd[3].Seed", 0), ("Clock.nPass", 30000), ("Lin.Prod", 99)]
    dead = alive(r, wild, 0.5)
    r.check(f"{len(wild)} wild whole numbers", "the controller runs on", dead, not dead)
    if dead:                                                      # the PLC is stopped: no more to see
        r.done()
    r.w("Cold", True); p.wait(r.b + ".Cold", False, 10); r.w("Clock.PASSES", 200); r.run(0.5); r.up(30)
    r.w("Lin.FILLER.Seq.nState", 9); r.run(0.2)
    r.check("a wrong number in the memory of the chart", "the chart says again what it is", r.st("FILLER"), r.st("FILLER") == EXECUTE)
    r.done()
