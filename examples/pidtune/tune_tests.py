"""Tests of the PID tuner: tc.sh test <AMS NetId> tune_tests.py > out.txt; python3 results.py out.txt
All times are model time. T1 to T12, X1 to X21 and L28 run on the seven test copies of a model loop (RIGS.R1 to R7), T13 and T14 on the two copies of the
district heating example (RIGS.D1, D2), all at the same time, each with its own clock. A copy runs until RunTo and stands still: what a test reads
or writes there does not move. The trace holds every pass of 0.1 s, so no edge can be missed."""
import json
import math
import sys
import threading
import time

PARALLEL = True
LOCK = threading.Lock()
Fail = getattr(sys.modules["__main__"], "Failed", AssertionError)   # ads.py runs this file and calls that a failed test
A, B, C = 1, 2, 3


def rnd(v):
    if isinstance(v, float):
        return float(f"{v:.5g}")
    if isinstance(v, (list, tuple)):
        return [rnd(x) for x in v]
    return v


class Bench:
    """one test copy; H and Pid lead to the pop-up block and the controller of the loop under test"""

    def __init__(self, p, name, base, what, loop=None):
        self.p, self.name, self.base, self.what = p, name, base, what
        self.checks, self.notes, self.data = [], {}, {}
        if loop:
            self.put("nLoop", loop)
        self.put("Cold", True)
        p.wait(f"{base}.Cold", False, 10)
        self.model = loop is not None
        self.H = "A.Tune.H." if self.model else "Dh.T1.H."
        self.Q = "A.Tune.Core." if self.model else "Dh.T1.Core."
        self.tr = "Tr" if self.model else "Tr1"

    def use(self, k):
        """district heating: loop 1 hot water, 2 heating"""
        self.H, self.Q, self.tr = f"Dh.T{k}.H.", f"Dh.T{k}.Core.", f"Tr{k}"

    def get(self, n):
        return self.p.get(f"{self.base}.{n}")

    def put(self, n, v):
        self.p.c.write_by_name(f"{self.base}.{n}", v)

    def h(self, n):
        return self.get(self.H + n)

    def run(self, secs):
        to = self.get("Clock.MT") + secs
        self.put("Clock.RunTo", to)
        t0 = time.monotonic()
        while self.get("Clock.MT") < to - 0.05:
            if time.monotonic() - t0 > 100:
                raise Fail(f"the model stopped at {self.get('Clock.MT'):.0f} s of {to:.0f}")
            time.sleep(0.01)

    def until(self, cond, most, step=5.0):
        t = 0.0
        while not cond():
            if t >= most:
                return None
            self.run(step)
            t += step
        return t

    def press(self, what):
        self.put(f"{self.H}Op{what}", True)

    def test(self, most=2000, step=5.0):
        """start, wait for the end; the last step"""
        self.press("Start")
        self.run(0.5)
        self.until(lambda: self.h("Step") in (0, 4, 9), most, step)
        return self.h("Step")

    def relay(self, cycles=1):
        """start and go on into the swing"""
        self.press("Start")
        self.run(0.5)
        if self.until(lambda: self.h("Step") == 3 and self.h("Cycle") >= cycles, 600, 1.0) is None:
            raise Fail(f"no swing: step {self.h('Step')}, {self.h('Info')}")

    # ---- the trace
    def clear(self):
        self.put(f"{self.tr}.N", 0)

    def trace(self):
        """[(pv, sp, out, step, driven)] for every 0.1 s since clear()"""
        n = self.get(f"{self.tr}.N")
        pv, sp, out, st = (self.get(f"{self.tr}.a{x}")[:n] for x in ("Pv", "Sp", "Out", "Step"))
        return [(a, b, c, s % 100, s >= 100) for a, b, c, s in zip(pv, sp, out, st)]

    def step(self, sym, size, secs, keep=None, wide=0.5):
        """a set value step: overshoot in % of the step, s until inside +-wide for good, peak to peak at the end"""
        self.clear()
        old = self.get(sym)
        self.run(2)
        self.put(sym, old + size)
        self.run(secs)
        t = self.trace()[20:]
        sp = t[-1][1]
        over = max(0.0, max(x[0] for x in t) - sp) / size * 100
        out = [i for i, x in enumerate(t) if abs(x[0] - sp) > wide]
        tail = [x[0] for x in t[-len(t) // 3:]]
        if keep:
            self.data[keep] = [[round(i / 10, 1), round(t[i][0], 3), round(t[i][1], 3), round(t[i][2], 3)] for i in range(0, len(t), 10)]
        return over, (out[-1] + 1) / 10 if out else 0.0, max(tail) - min(tail)

    # ---- verdict
    def check(self, what, got, lo, hi=None):
        """got == lo, or lo <= got <= hi"""
        ok = got == lo if hi is None else not (isinstance(got, float) and math.isnan(got)) and lo <= got <= hi
        self.checks.append({"check": what, "expected": lo if hi is None else f"{rnd(lo)} to {rnd(hi)}", "got": rnd(got), "ok": bool(ok)})

    def done(self):
        r = {"test": self.name, "what": self.what, "bench": "TwinCAT 4026.29, user-mode runtime, model time in passes of 0.1 s", "when": time.strftime("%Y-%m-%d %H:%M"), "program": self.p.get("MAIN.Source"), "pass": all(c["ok"] for c in self.checks), "checks": self.checks}
        if self.notes:
            r["notes"] = {k: rnd(v) for k, v in self.notes.items()}
        if self.data:
            r["data"] = self.data
        with LOCK:
            print("@" + self.name + " " + json.dumps(r))
        bad = [c for c in self.checks if not c["ok"]]
        if bad:
            raise Fail("; ".join(f"{c['check']}: {c['got']}, expected {c['expected']}" for c in bad))


def result(b, ku, tu):
    b.check("Ku", b.h("Ku"), *ku)
    b.check("Tu, s", b.h("Tu"), *tu)
    b.notes.update(a=b.h("Amp"), h=b.h("Hz"), d=b.h("Dz"), Kp=b.h("PKp"), Ti=b.h("PTi"))


def t1(p, name, base, loop, what):
    b = Bench(p, name, base, what, loop)
    b.run(60)
    b.clear()
    b.check("last step", b.test(), 4)
    t = b.trace()
    steps = [t[0][3]] + [y[3] for x, y in zip(t, t[1:]) if x[3] != y[3]]
    b.check("steps in order", steps, [0, 1, 2, 3, 4])
    result(b, (5.5, 11), (36, 56))
    b.check("lowest PV, %", min(x[0] for x in t), 45, 55)
    b.check("highest PV, %", max(x[0] for x in t), 45, 55)
    b.check("duration, s", b.get(b.Q + "RunT"), 0, 600)
    b.done()


# ------------------------------------------------------------------------------------------------------------- lane 1: the measurement
def test_1_T1(p):
    t1(p, "T1", "RIGS.R1", A, "model A: relay test")


def test_1_T2(p):
    b = Bench(p, "T2", "RIGS.R1", "model B: relay test", B)
    b.run(60)
    b.check("last step", b.test(), 4)
    result(b, (1.9, 3.8), (17, 27))
    b.done()


def test_1_T3(p):
    b = Bench(p, "T3", "RIGS.R1", "no jump at the start and at the end, tuning untouched", A)
    b.run(60)
    old = [b.get("A.Pid." + k) for k in ("Kp", "Ti", "Td")]
    b.clear()
    b.check("last step", b.test(step=1.0), 4)
    b.run(30)
    t, out0 = b.trace(), b.get(b.Q + "Seq.Settle.Out0")
    i = next(k for k, x in enumerate(t) if x[4])
    e = max(k for k, x in enumerate(t) if x[4])
    b.check("first move of the output, %", abs(t[i][2] - t[i - 1][2]), 9.9, 10.1)
    b.check("last driven output minus the output before the test, %", t[e][2] - out0, -0.001, 0.001)
    b.check("first output of the PID minus the same, %", t[e + 1][2] - out0, -1, 1)
    b.check("largest move from pass to pass in the 30 s after it, %", max(abs(x[2] - y[2]) for x, y in zip(t[e + 1:], t[e + 2:])), 0, 1)
    b.check("Kp, Ti, Td", [b.get("A.Pid." + k) for k in ("Kp", "Ti", "Td")], old)
    b.check("PID in Auto", b.get("A.Pid.OpMode"), 2)
    b.done()


def test_1_T11(p):
    b = Bench(p, "T11", "RIGS.R1", "noise of +-0.3 % on the PV", A)
    b.put("A.Plant.Noise", 0.3)
    b.run(120)
    b.check("last step", b.test(), 4)
    n = b.get(b.Q + "Seq.Settle.Noise")
    b.check("noise measured, %", n, 0.2, 0.4)
    b.check("hysteresis / noise", b.h("Hz") / n, 2.99, 3.01)
    b.check("shortest half cycle, s (dead time 10 s)", b.get(b.Q + "Seq.Relay.HalfMin"), 10, 100)
    result(b, (5.5 * 0.75, 11 * 1.25), (36 * 0.75, 56 * 1.25))
    b.done()


# ------------------------------------------------------------------------------------------------------- lane 2: what the proposals do
def tuned(p, name, base, loop, rule, what):
    b = Bench(p, name, base, what, loop)
    b.run(60)
    b.put(b.H + "Rule", rule)
    b.check("last step", b.test(), 4)
    want = b.h("PKp"), b.h("PTi"), b.h("PTd")
    b.press("Apply")
    b.run(0.5)
    b.check("Kp, Ti, Td in the PID", rnd([b.get("A.Pid." + k) for k in ("Kp", "Ti", "Td")]), rnd(list(want)))
    b.notes.update(Kp=want[0], Ti=want[1], Td=want[2])
    b.run(600)
    return b, b.h("Tu")


def test_2_T4(p):
    b, tu = tuned(p, "T4", "RIGS.R2", A, 1, "calm PI on model A, set value step of 10 %")
    over, ins, tail = b.step("A.Pid.OpSp", 10, 700, "after")
    b.check("overshoot, % of the step", over, 0, 5)
    b.check("s until inside +-0.5 %", ins, 0, 6 * tu)
    b.check("peak to peak in the last third, %", tail, 0, 0.5)
    b.done()


def test_2_T5(p):
    b, tu = tuned(p, "T5", "RIGS.R2", A, 2, "fast PI on model A, set value step of 10 %")
    over, ins, tail = b.step("A.Pid.OpSp", 10, 700, "after")
    b.check("overshoot, % of the step", over, 0, 25)
    b.check("s until inside +-0.5 %", ins, 0, 3 * tu)
    b.check("peak to peak in the last third, %", tail, 0, 0.5)
    b.done()


def test_2_X9(p):
    b, tu = tuned(p, "X9", "RIGS.R2", A, 3, "PID rule on model A, set value step of 10 %")
    b.check("Td = Tu / 6.3, s", b.get("A.Pid.Td"), tu / 6.3 - 0.01, tu / 6.3 + 0.01)
    over, ins, tail = b.step("A.Pid.OpSp", 10, 700, "after")
    b.check("overshoot, % of the step", over, 0, 25)
    b.check("s until inside +-0.5 %", ins, 0, 6 * tu)
    b.check("peak to peak in the last third, %", tail, 0, 0.5)
    b.done()


# -------------------------------------------------------------------------------------------------------- lane 3: before and after, limits
def test_3_T6(p):
    b = Bench(p, "T6", "RIGS.R3", "model B, set value step of 10 % with Kp 2.0 / Ti 120 s, and after tuning with calm PI", B)
    b.run(60)
    over, ins, tail = b.step("A.Pid.OpSp", 10, 400, "before")
    b.check("overshoot before, % of the step", over, 15, 35)
    b.notes["inside before, s"] = ins
    b.put("A.Pid.OpSp", 50.0)
    b.run(600)
    b.check("last step", b.test(), 4)
    b.press("Apply")
    b.run(600)
    b.notes.update(Kp=b.get("A.Pid.Kp"), Ti=b.get("A.Pid.Ti"))
    over, ins, tail = b.step("A.Pid.OpSp", 10, 400, "after")
    b.check("overshoot after, % of the step", over, 0, 5)
    b.check("peak to peak in the last third, %", tail, 0, 0.5)
    b.notes["inside after, s"] = ins
    b.done()


def test_3_T12a(p):
    b = Bench(p, "T12a", "RIGS.R3", "output at 95 %: d is cut to 5 %; at 99 %: refused", A)
    b.run(0.2)                                               # the first pass writes the start values
    b.put("A.Pid.OpSp", 95.0)
    b.run(1500)
    b.check("last step", b.test(), 4)
    b.check("d, %", b.h("Dz"), 4.8, 5.2)
    b.put("A.Pid.OpSp", 99.0)
    b.press("Abort")
    b.run(1500)
    b.press("Start")
    b.run(2)
    b.check("step", b.h("Step"), 0)
    b.check("refused with reason", b.get(b.Q + "Refused"), 14)
    b.check("group lock free", b.get("Grp"), 0)
    b.done()


def test_3_T12b(p):
    t1(p, "T12b", "RIGS.R3", C, "model A as cooling: direct acting controller, plant gain -1")


# --------------------------------------------------------------------------------------------------- lane 4: the guards of the specification
def ended(b, reason, out=None):
    """the test ended for this reason; the output of the pass of the end"""
    b.check("step", b.h("Step"), 9)
    b.check("reason", b.get(b.Q + "Reason"), reason)
    b.check("group lock free", b.get("Grp"), 0)
    b.check("Kp, Ti, Td", [b.get("A.Pid." + k) for k in ("Kp", "Ti", "Td")], [2.0, 120.0, 0.0])
    t = b.trace()
    e = max(k for k, x in enumerate(t) if x[3] == 3)
    if out is not None:
        b.check("output when the test had ended, %", min((x[2] for x in t[e:e + 3]), key=lambda v: abs(v - out)), out - 0.01, out + 0.01)
    return t, e


def test_4_T7(p):
    b = Bench(p, "T7", "RIGS.R4", "plant gain x5: a result; x8: PV guard", A)
    b.run(60)
    b.press("Start")
    b.run(5)
    b.put("A.Plant.GF", 5.0)                                 # while the loop rests: the gain changes around the present output
    b.until(lambda: b.h("Step") in (0, 4, 9), 1000)
    b.check("x5: last step", b.h("Step"), 4)
    b.notes.update({"x5: Ku": b.h("Ku"), "x5: a": b.h("Amp")})
    b.put("Cold", True)
    p.wait("RIGS.R4.Cold", False, 10)
    b.run(60)
    b.clear()
    b.relay()
    b.put("A.Plant.GF", 8.0)
    b.until(lambda: b.h("Step") != 3, 1000, 1.0)
    out0 = b.get(b.Q + "Seq.Settle.Out0")
    b.run(1)
    t, e = ended(b, 3, out0)
    x = next(k for k, v in enumerate(t) if abs(v[0] - v[1]) > 10)
    last = max(k for k, v in enumerate(t) if v[4])
    b.check("s from the crossing to the hand-back", (last - x) / 10, 0, 1)
    b.done()


def test_4_T8(p):
    b = Bench(p, "T8", "RIGS.R4", "stuck valve (gain 0): time-out, TMax set to 240 s for the test", A)
    b.put("TMax", 240.0)
    b.run(60)
    b.clear()
    b.put("A.Plant.GF", 0.0)
    b.test()
    out0 = b.get(b.Q + "Seq.Settle.Out0")
    b.run(1)
    ended(b, 4, out0)
    b.check("s to the time-out", b.get(b.Q + "RunT"), 239, 241)
    b.done()


def test_4_T9(p):
    b = Bench(p, "T9", "RIGS.R4", "Abort; then Man with a manual output of 40 % in the test", A)
    b.run(60)
    b.clear()
    b.relay()
    b.press("Abort")
    b.run(1)
    ended(b, 1, b.get(b.Q + "Seq.Settle.Out0"))
    b.put("Cold", True)
    p.wait("RIGS.R4.Cold", False, 10)
    b.run(60)
    b.clear()
    b.relay()
    b.put("A.Pid.OpMode", 1)
    b.put("A.Pid.OpOut", 40.0)
    b.run(5)
    ended(b, 5)
    b.check("output, %", b.get("A.Pid.Out"), 40.0)
    b.check("mode", b.get("A.Pid.OpMode"), 1)
    b.done()


def test_4_T10(p):
    b = Bench(p, "T10", "RIGS.R4", "PV bad in the test: the PID's own action, output to its safe value 0", A)
    b.run(60)
    b.clear()
    b.relay()
    b.put("A.BadOn", True)
    b.run(1)
    t, e = ended(b, 2)
    b.check("output, %", b.get("A.Pid.Out"), 0.0)
    b.check("PID says forced", b.get("A.Pid.Forced"), True)
    b.done()


# ------------------------------------------------------------------------------------------- lane 5: aborts that no earlier build has tested
def test_5_X2(p):
    b = Bench(p, "X2", "RIGS.R5", "Man pressed in the test, no manual output given: not the last level of the relay", A)
    b.run(60)
    b.clear()
    b.relay()
    b.put(b.H + "Mode", 1)
    b.run(5)
    ended(b, 5)
    b.check("output, %", b.get("A.Pid.Out"), b.get(b.Q + "Seq.Settle.Out0") - 0.01, b.get(b.Q + "Seq.Settle.Out0") + 0.01)
    b.done()


def test_5_X3(p):
    b = Bench(p, "X3", "RIGS.R5", "interlock in the test", A)
    b.run(60)
    b.clear()
    b.relay()
    b.put("A.Ilk", True)
    b.run(0.1)
    b.check("output in the same pass, %", b.get("A.Pid.Out"), 0.0)
    b.run(1)
    ended(b, 6)
    b.press("Start")
    b.run(1)
    b.check("a start is refused with reason", b.get(b.Q + "Refused"), 15)
    b.check("output, %", b.get("A.Pid.Out"), 0.0)
    b.done()


def test_5_X4(p):
    b = Bench(p, "X4", "RIGS.R5", "set value changed by 3 % in the test", A)
    b.run(60)
    b.clear()
    b.relay()
    b.put("A.Pid.OpSp", 53.0)
    b.run(1)
    ended(b, 18, b.get(b.Q + "Seq.Settle.Out0"))
    b.done()


def test_5_X6(p):
    b = Bench(p, "X6", "RIGS.R5", "a loop that never becomes steady; then no room for the relay after settling; then cycles that differ", A)
    b.put("TMax", 200.0)
    b.put("A.Plant.Noise", 4.0)
    b.run(60)
    b.clear()
    b.check("last step", b.test(), 9)
    b.check("never steady: reason", b.get(b.Q + "Reason"), 8)
    b.check("never driven", any(x[4] for x in b.trace()), False)
    b.put("Cold", True)
    p.wait("RIGS.R5.Cold", False, 10)
    b.run(60)
    b.press("Start")
    b.run(10)
    b.put("A.OutHi", 51.0)
    b.until(lambda: b.h("Step") == 9, 300)
    b.check("no room: reason", b.get(b.Q + "Reason"), 9)
    b.put("Cold", True)
    p.wait("RIGS.R5.Cold", False, 10)
    b.run(60)
    b.relay()
    g = 2.5
    n = b.h("Cycle")
    while b.h("Step") == 3:
        if b.h("Cycle") != n:
            n = b.h("Cycle")
            b.put("A.Plant.GF", g)
            g = 3.5 - g
        b.run(1)
    b.check("cycles differ: reason", b.get(b.Q + "Reason"), 7)
    b.check("cycles", b.h("Cycle"), 10)
    b.done()


def test_5_X7(p):
    b = Bench(p, "X7", "RIGS.R5", "d 2.5 %: swing below twice the hysteresis", A)
    b.put("D0", 2.5)
    b.run(60)
    b.check("last step", b.test(), 9)
    b.check("reason", b.get(b.Q + "Reason"), 10)
    b.check("swing / hysteresis", b.get(b.Q + "Seq.Relay.Amp") / b.get(b.Q + "Seq.Settle.Hz"), 1.0, 2.0)
    b.check("no result", b.h("Valid"), False)
    b.done()


# -------------------------------------------------------------------------------------------------- lane 6: commands, typed values, Undo
def test_6_X1(p):
    b = Bench(p, "X1", "RIGS.R6", "Apply only from a new result and only once, without a jump; Undo", B)
    b.run(60)
    pid = lambda: [b.get("A.Pid." + k) for k in ("Kp", "Ti", "Td")]
    b.press("Apply")
    b.run(1)
    b.check("Apply without a result", pid(), [2.0, 120.0, 0.0])
    b.check("last step", b.test(step=1.0), 4)
    b.run(4)
    b.clear()
    b.run(0.2)
    b.press("Apply")
    b.run(1)
    t = b.trace()
    new = pid()
    b.notes["error at Apply, %"] = t[1][1] - t[1][0]
    b.check("Kp was changed", abs(new[0] - 2.0) > 0.5, True)
    b.check("largest move of the output in a pass, %", max(abs(x[2] - y[2]) for x, y in zip(t, t[1:])), 0, 0.5)
    b.check("closed after Apply: step", b.h("Step"), 0)
    b.press("Apply")
    b.run(1)
    b.check("second Apply", pid(), new)
    b.check("the pop-up says applied, not undone", b.h("Undone"), False)
    b.put(b.Q + "sApp", "x")
    b.clear()
    b.press("Undo")
    b.run(1)
    t = b.trace()
    b.check("Undo", pid(), [2.0, 120.0, 0.0])
    b.check("the pop-up says undone, with the time of the Undo", [b.h("Undone"), len(b.h("TimeApp"))], [True, 19])
    b.check("largest move of the output in a pass at Undo, %", max(abs(x[2] - y[2]) for x, y in zip(t, t[1:])), 0, 0.5)
    b.put("A.Pid.Kp", 1.5)
    b.press("Undo")
    b.run(1)
    b.check("second Undo does nothing", pid(), [1.5, 120.0, 0.0])
    b.relay()
    b.press("Abort")
    b.run(1)
    b.press("Apply")
    b.run(1)
    b.check("Apply after an abort", pid(), [1.5, 120.0, 0.0])
    b.done()


def test_6_X5(p):
    b = Bench(p, "X5", "RIGS.R6", "starts that are refused", A)
    b.run(60)
    ref = lambda: b.get(b.Q + "Refused")

    def start():
        b.press("Start")
        b.run(1)
        return ref()
    b.put("A.Pid.OpMode", 1)
    b.check("Man", start(), 11)
    b.put("A.Pid.OpMode", 2)
    b.put("A.BadOn", True)
    b.check("PV bad", start(), 12)
    b.put("A.BadOn", False)
    b.run(600)
    b.put("Grp", 9)
    b.check("another tuner of the group", start(), 16)
    b.check("its lock stays", b.get("Grp"), 9)
    b.put("Grp", 0)
    b.put(b.H + "OpStart", True)
    b.press("Abort")
    b.run(5)
    b.check("Start and Abort in one cycle: step", b.h("Step"), 0)
    b.check("accepted", start(), 0)
    b.check("step", b.h("Step"), 2)
    b.check("while it runs", start(), 17)
    b.check("the test goes on: step", b.h("Step"), 2)
    b.clear()
    b.press("Abort")
    b.run(1)
    b.check("Abort while settling: reason", b.get(b.Q + "Reason"), 1)
    b.check("never driven", any(x[4] for x in b.trace()), False)
    b.done()


def test_6_X10(p):
    b = Bench(p, "X10", "RIGS.R6", "proposal outside its limits", A)
    b.put("KpMax", 1.0)
    b.run(60)
    b.check("last step", b.test(), 4)
    b.check("Kp cut to", b.h("PKp"), 1.0)
    b.check("shown", b.h("Clamp"), True)
    b.done()


def test_6_X11(p):
    b = Bench(p, "X11", "RIGS.R6", "NaN as PV in the test, NaN and other typed values", A)
    b.run(60)
    nan = float("nan")
    for k in ("Kp", "Ti", "Td", "OpOut"):
        b.put(b.H + k, nan)
    b.run(1)
    b.check("NaN typed", [b.get("A.Pid." + k) for k in ("Kp", "Ti", "Td")], [2.0, 120.0, 0.0])
    b.clear()
    b.put(b.H + "Kp", 3.0)
    b.run(1)
    b.check("Kp typed: only Kp changes", [b.get("A.Pid." + k) for k in ("Kp", "Ti", "Td")], [3.0, 120.0, 0.0])
    b.put(b.H + "Kp", 99.0)
    b.run(1)
    b.check("Kp above its limit", b.get("A.Pid.Kp"), 20.0)
    b.put(b.H + "Kp", 2.0)
    b.run(300)
    b.relay()
    b.put(b.H + "Kp", 5.0)
    b.run(1)
    b.check("typed while the test runs", b.get("A.Pid.Kp"), 2.0)
    b.put("A.NanOn", True)
    b.run(1)
    b.check("NaN as PV: reason", b.get(b.Q + "Reason"), 2)
    b.run(5)
    b.check("the PLC still runs, output, %", b.get("A.Pid.Out"), 0.0)
    b.done()


# --------------------------------------------------------------------------------------------- the faults that the second reader found
def test_2_X14(p):
    b = Bench(p, "X14", "RIGS.R2", "PV bad in the test, the PID set to hold its output: it must hold the one before the test", A)
    b.run(60)
    b.put("A.BadAct", 0)
    b.relay()
    b.put("A.BadOn", True)
    b.run(5)
    b.check("reason", b.get(b.Q + "Reason"), 2)
    b.check("output held, %", b.get("A.Pid.Out"), 49.9, 50.1)
    b.done()


def test_2_X15(p):
    b = Bench(p, "X15", "RIGS.R2", "output limit narrowed in the test: no result from a relay that was cut", B)
    b.run(60)
    b.relay()
    b.put("A.OutHi", 27.0)
    b.until(lambda: b.h("Step") in (0, 4, 9), 1000)
    b.check("last step", b.h("Step"), 9)
    b.check("reason", b.get(b.Q + "Reason"), 9)
    b.done()


def test_3_X16(p):
    b = Bench(p, "X16", "RIGS.R3", "a refused start: its text goes, and it does not cost the result", A)
    b.run(60)
    b.relay()
    b.press("Start")
    b.run(1)
    b.check("start while it runs", b.get(b.Q + "Refused"), 17)
    b.until(lambda: b.h("Step") in (0, 4, 9), 1000)
    b.check("last step", b.h("Step"), 4)
    b.check("no old refusal at the result", b.h("Fault"), False)
    b.put("Grp", 9)
    b.press("Start")
    b.run(1)
    b.check("start of the next test refused", b.get(b.Q + "Refused"), 16)
    b.check("the result is still there: step", b.h("Step"), 4)
    b.put("Grp", 0)
    b.press("Apply")
    b.press("Start")
    b.run(0.1)
    b.check("Apply and Start in one pass: Apply counts, Kp", b.get("A.Pid.Kp"), 2.09, 2.092)
    b.done()


def test_3_X17(p):
    b = Bench(p, "X17", "RIGS.R3", "Abort, Man and a manual output in the same pass; PV bad and Man in the same pass", A)
    b.run(60)
    b.relay()
    b.press("Abort")
    b.put("A.Pid.OpMode", 1)
    b.put("A.Pid.OpOut", 40.0)
    b.run(5)
    b.check("his manual output stands, %", b.get("A.Pid.Out"), 40.0)
    b.put("Cold", True)
    p.wait("RIGS.R3.Cold", False, 10)
    b.run(60)
    b.relay()
    b.put("A.BadOn", True)
    b.put("A.Pid.OpMode", 1)
    b.run(5)
    b.check("PV bad and Man: the output before the test, %", b.get("A.Pid.Out"), 49.9, 50.1)
    b.done()


def test_4_X18(p):
    b = Bench(p, "X18", "RIGS.R4", "Abort in the pass after a refused start does not stop the next test", A)
    b.run(60)
    b.put("Grp", 9)
    b.press("Start")
    for _ in range(5):
        b.run(0.1)
        if b.h("Step") == 1:
            break
    b.check("caught in the step Check", b.h("Step"), 1)
    b.press("Abort")
    b.run(1)
    b.put("Grp", 0)
    b.press("Start")
    b.run(5)
    b.check("step", b.h("Step"), 2)
    b.done()


def test_4_X19(p):
    b = Bench(p, "X19", "RIGS.R4", "noise of +-2.4 %, band 2 % made wider: refused before the valve moves", A)
    b.put("Band", 6.0)
    b.put("A.Plant.Noise", 2.4)
    b.run(60)
    b.clear()
    b.check("last step", b.test(), 9)
    b.check("reason", b.get(b.Q + "Reason"), 19)
    b.check("never driven", any(x[4] for x in b.trace()), False)
    b.done()


def test_6_X20(p):
    b = Bench(p, "X20", "RIGS.R6", "cycles that differ are not counted as alike; a negative Ti is not 'no I'", A)
    b.run(60)
    b.put(b.H + "Ti", -5.0)
    b.run(1)
    b.check("Ti typed -5: the least one, s", b.get("A.Pid.Ti"), 5.0)
    b.put(b.H + "Ti", 120.0)
    b.run(300)
    b.relay()
    g, n, most = 2.5, b.h("Cycle"), 0
    while b.h("Step") == 3:
        most = max(most, b.h("Good"))
        if b.h("Cycle") != n:
            n = b.h("Cycle")
            b.put("A.Plant.GF", g)
            g = 3.5 - g
        b.run(1)
    b.check("most cycles shown as alike", most, 0, 2)
    b.done()


def test_8_X21(p):
    b = Bench(p, "X21", "RIGS.D2", "heating switched off in its test: the valve closes at once; Ti 0 typed at a PI")
    b.run(900)
    b.use(2)
    b.relay()
    b.clear()
    b.put("Dh.HEAT_ENABLE", False)
    b.run(2)
    b.check("reason", b.get(b.Q + "Reason"), 5)
    b.check("highest valve position after it, %", max(x[2] for x in b.trace()), 0.0)
    b.use(1)
    b.put(b.H + "Ti", 0.0)
    b.run(1)
    b.check("Ti, s", b.get("Dh.DHW_PID_I"), 5.0)
    b.done()


def test_4_X22(p):
    b = Bench(p, "X22", "RIGS.R4", "no number written straight to the pins of the controller, at rest and in the test", A)
    good = {"Kp": 2.0, "Ti": 120.0, "Td": 0.0, "PvLo": 0.0, "PvHi": 100.0, "OutLo": 0.0, "OutHi": 100.0}
    b.run(60)
    for when in ("at rest", "in the relay"):
        for k in good:
            for v in (float("nan"), float("inf")):
                b.put("A.Pid." + k, v)
                b.run(0.2)
        b.check(f"{when}: the last good ones", [b.get("A.Pid." + k) for k in good], list(good.values()))
        b.check(f"{when}: step", b.h("Step"), 0 if when == "at rest" else 3)
        if when == "at rest":
            b.check("output, %", b.get("A.Pid.Out"), 49.9, 50.1)
            b.relay()
    b.until(lambda: b.h("Step") in (0, 4, 9), 1000)
    b.check("Ku as ever", b.h("Ku"), 6.6, 6.8)
    b.done()


def test_8_X23(p):
    b = Bench(p, "X23", "RIGS.D2", "no number written to band and Ti of the district heating PI")
    b.run(300)
    old = [b.get("Dh.DHW_PID_P"), b.get("Dh.DHW_PID_I")]
    for v in (float("nan"), float("inf")):
        b.put("Dh.DHW_PID_P", v)
        b.put("Dh.DHW_PID_I", v)
        b.run(1)
        b.check("the last good ones", [b.get("Dh.DHW_PID_P"), b.get("Dh.DHW_PID_I")], old)
    b.done()


SETTLE = ["Settle." + n for n in ("rSum", "rT", "rSlow", "rHi", "rLo", "SetT", "Noise", "Hz", "Dz", "Out0", "Sp0", "rX", "rKeep")]
RELAY = ["Relay." + n for n in ("rT", "rTSw", "rTUp", "rHi", "rLo", "HalfMin", "Ku", "Tu", "Amp", "aP[0]", "aA[2]", "rPm", "rAm", "rP", "rA", "Turn", "rTn", "rTnH", "rTnL", "aTurn[1]")]


def finite(b, names):
    return [n for n in names if not math.isfinite(b.get(n)) or abs(b.get(n)) > 1.1e13]


def test_5_G17(p):
    b = Bench(p, "G17", "RIGS.R5", "a client writes no number into the memory of the tuner in the test: the test ends with its own reason and gives the loop back", A)
    b.run(60)
    wrong, n = [], 0
    for k, sym in enumerate(["Seq." + x for x in SETTLE + RELAY] + ["Seq.rTime", "RunT"]):
        v = (float("nan"), float("inf"), float("-inf"), 3.0e38)[k % 4]
        b.relay()
        out0 = b.get(b.Q + "Seq.Settle.Out0")
        b.put(b.Q + sym, v)
        b.run(0.1)
        n += 1
        got = [b.h("Step"), b.get(b.Q + "Reason"), b.h("Running"), b.get("Grp")]
        b.run(1)
        out = b.get("A.Pid.Out")
        if got[1:] != [20, False, 0] or b.get(b.Q + "Drv") or not abs(out - out0) <= 4.0 or finite(b, [b.Q + sym]):
            wrong.append([sym, v, got, out, out0])
        b.press("Abort")
        b.run(1)
        b.until(lambda: abs(b.get("A.Plant.Y") - b.get("A.Pid.Sp")) < 0.3, 900, 20.0)
    b.check("numbers written", n, 35)
    b.check("test did not end with reason 20, or the loop was not given back", wrong, [])
    b.check("a test afterwards: step", b.test(), 4)
    b.check("Ku as ever", b.h("Ku"), 6.6, 6.8)
    b.done()


def test_5_X24(p):
    """whole numbers that end in an array index, written by a client: the PLC runs on"""
    b = Bench(p, "X24", "RIGS.R5", "the cycle counter of the relay test set below 0 or far too high: the PLC runs on, the test ends", A)
    b.run(60)
    ends = []
    for v in (-32768, -7, 32767):
        b.relay()
        b.put(b.Q + "Seq.Relay.Cycle", v)
        b.until(lambda: b.h("Step") in (0, 4, 9), 2000, 5.0)
        ends.append(b.h("Step"))
        b.press("Abort")
        b.run(1)
        b.until(lambda: abs(b.get("A.Plant.Y") - b.get("A.Pid.Sp")) < 0.3, 900, 20.0)
    b.check("the PLC runs", p.c.read_state()[0], 5)
    b.check("tests that did not end", [x for x in ends if x not in (0, 4, 9)], [])
    b.check("a test afterwards: step", b.test(), 4)
    b.done()


def test_6_G17b(p):
    b = Bench(p, "G17b", "RIGS.R6", "the same at rest, with a result that waits, and in the loop: controller, binding, model, trend", A)
    b.run(60)
    b.check("test: step", b.test(), 4)
    for n in ("rKu", "rTu", "rTurn"):
        b.put(b.Q + n, float("nan"))
    b.press("Apply")
    b.run(0.2)
    b.check("a spoiled result is none and cannot be applied: valid, Kp", [b.h("Valid"), b.get("A.Pid.Kp")], [False, 2.0])
    b.press("Abort")
    b.run(60)
    b.check("test again: step", b.test(), 4)
    b.press("Apply")
    b.run(0.5)
    kp = b.get("A.Pid.Kp")
    b.check("applied, there is a way back", [kp != 2.0, b.h("CanUndo")], [True, True])
    b.put(b.Q + "rOldKp", float("nan"))
    b.press("Undo")
    b.run(0.5)
    b.check("G14: Undo with a spoiled old value: refused, Kp stays", [b.h("CanUndo"), b.get("A.Pid.Kp") == kp], [False, True])
    names = [b.Q + n for n in ("rKu", "rAmp", "rHz", "rDz", "rOldTi", "Val", "WKp", "rPKp", "rPTi", "rCtr", "Trend.aE[3]", "Trend.aU[5]", "Trend.rInt", "Trend.rAcc", "Trend.rCtr")]
    names += ["A.Tune." + n for n in ("rPvLo", "rPvHi", "rOutHi", "rPv", "rSp", "rKpM", "rTiM", "rTdM", "rOutM", "X.U", "X.Kp", "X.Sp", "X.E")]
    names += ["A.Pid." + n for n in ("rI", "rD", "rSp", "rSimX", "rXOld", "Out", "Sp", "PvUsed", "fbDev.ET")]
    names += ["A.Plant." + n for n in ("True_", "rGF", "rU0", "rBase", "GF", "Noise", "Load", "fbDead.aX[7]")] + ["A.rWarm", "A.rU0", "A.rOutS"]
    wrong = []
    for n in names:
        for v in (float("nan"), float("inf"), float("-inf"), 3.0e38):
            b.put(n, v)
            b.run(0.1)
            out = b.get("A.Pid.Out")
            if not (math.isfinite(out) and 0.0 <= out <= 100.0):
                wrong.append([n, v, "output", out])
        b.run(70)                                             # over the dead time and the whole delay line
        if finite(b, [n, "A.Pid.Out", "A.Plant.Y"]):
            wrong.append([n, "stays"])
    b.check("numbers that stayed, or an output outside 0 to 100 %", wrong, [])
    # the state of the plant itself was thrown away last, so the loop starts from far off: it must come in, and stay
    e = []
    for _ in range(4):
        b.run(900)
        e.append(b.get("A.Plant.Y") - b.get("A.Pid.Sp"))
    b.check(f"the loop controls: PV minus set value after an hour ({[round(x, 2) for x in e]} on the way, output {b.get('A.Pid.Out'):.1f} %)", e[-1], -0.2, 0.2)
    b.done()


DHSETS = "TOUT_FALLBACK TOUT_FILT_T DHW_SP DHW_PID_P DHW_PID_I DHW_HI_LIM DHW_LO_LIM DHW_ALM_DLY SUM_START SUM_STOP SUM_DLY CRV_N20 CRV_0 CRV_P20 TS_MIN TS_MAX HEAT_PID_P HEAT_PID_I " \
         "HEAT_HI_LIM HEAT_LO_LIM HEAT_ALM_DLY SIM_TOUT SIM_TAP SIM_SPEED DEAD1 DEAD2".split()


def test_6_G17e(p):
    b = Bench(p, "G17e", "RIGS.R6", "what the first pass after a restart finds in the retained memory of the controller, and the time base", A)
    b.run(60)
    sp = b.get("A.Pid.OpSp")
    for v in (float("nan"), float("inf"), 3.0e38):
        for n in ("OpSp", "OpOut", "Kp", "Ti", "OutHi", "PvHi"):
            b.put("A.rWarm", 1.0)
            b.put("A.Pid." + n, v)
            b.run(2)
            b.check(f"{v} in {n} at a start: numbers again, output", finite(b, ["A.Pid." + n, "A.Pid.Out", "A.Plant.Y"]), [])
        b.check("the set value", b.get("A.Pid.OpSp"), sp - 0.01, sp + 0.01)
        for n in ("TS", "rAcc"):
            b.put("Clock." + n, v)
            b.run(1)
            b.check(f"{v} in Clock.{n}", finite(b, ["Clock." + n]), [])
    b.done()


def test_8_G17d(p):
    b = Bench(p, "G17d", "RIGS.D2", "the same for the PI controllers of the district heating example")
    b.run(300)
    names = [f"Dh.{n}" for n in ("TV1", "TV2", "TE1", "TE2A", "TE2B_F", "HEAT_SP", "fbPI1.rI", "fbPI2.rI", "fbOutFilt.rMem", "fbAlm1.rT", "fbAlm2.rT", "fbSumDly.rT", "fbPlant.fbTe1.rMem", "fbPlant.fbTe2.rMem",
                                "fbDead1.aX[9]", "T1.rPBand", "T1.rTi", "T1.rPv", "T1.rSp", "T1.rKpM", "T1.rTiM", "T1.X.U", "T2.rPv", "T2.Core.rKu", "T2.Core.Val")]
    wrong = []
    for n in names:
        for v in (float("nan"), float("inf"), 3.0e38):
            b.put(n, v)
            b.run(0.1)
        b.run(61)
        if finite(b, [n, "Dh.TV1", "Dh.TV2", "Dh.TE1", "Dh.TE2A"]):
            wrong.append(n)
    b.check("numbers that stayed", wrong, [])
    b.run(900)
    b.check("hot water, °C", b.get("Dh.TE1"), 57.0, 59.0)
    names = [f"Dh.{n}" for n in DHSETS]
    good, wrong = {n: b.get(n) for n in names}, []
    for n in names:
        for v in (float("nan"), float("inf"), 3.0e38, 1e-38):
            b.put(n, v)
            b.run(0.1)
            if b.get(n) != good[n]:
                wrong.append([n, v, b.get(n)])
    b.check("set values that did not come back (NaN, infinity, 3E38, 1E-38)", wrong, [])
    for n in ("TE2B", "TE1", "TE2A"):
        for v in (float("nan"), float("inf"), 3.0e38):
            b.put(f"Dh.fbPlant.{n}", v)
            b.run(20)
            if finite(b, ["Dh.TE1", "Dh.TE2A", "Dh.TE2B", "Dh.TV1", "Dh.TV2"]):
                wrong.append([n, v])
    b.check("a sensor that gives no number stayed in the program", wrong, [])
    for v in (float("nan"), float("inf"), 3.0e38):            # the copy stands still: this is what the first pass after a restart finds
        b.put("Dh.T1.xOwn", True)
        b.put("Dh.T1.rPBand", v)
        b.put("Dh.T1.rTi", v)
        b.put("Dh.T1.xInit", False)
        b.run(1)
        b.check(f"{v} in the retained tuning at a start: band and Ti", [b.get("Dh.DHW_PID_P"), b.get("Dh.DHW_PID_I")], [good["Dh.DHW_PID_P"], good["Dh.DHW_PID_I"]])
    b.run(900)
    b.check("hot water afterwards, °C", b.get("Dh.TE1"), 57.0, 59.0)
    b.done()


# ------------------------------------------------------------------------------------------------- lanes 7 and 8: the district heating loops
LOOP = {1: ("DHW_PID_P", "DHW_PID_I"), 2: ("HEAT_PID_P", "HEAT_PID_I")}


def dhstep(b, k, keep):
    """5 K more; the hot water by its set value, the heating by its curve"""
    b.use(k)
    if k == 1:
        r = b.step("Dh.DHW_SP", 5.0, 400, keep, 1.0)
        b.put("Dh.DHW_SP", 58.0)
    else:
        b.put("Dh.CRV_N20", b.get("Dh.CRV_N20") + 5)
        r = b.step("Dh.CRV_0", 5.0, 700, keep, 1.0)
        b.put("Dh.CRV_N20", 58.0)
        b.put("Dh.CRV_0", 41.0)
    b.run(900)
    return r


def test_7_T13a(p):
    b = Bench(p, "T13a", "RIGS.D1", "district heating as it is, without dead time: nothing to measure")
    b.put("Dh.DEAD1", 0.0)
    b.put("Dh.DEAD2", 0.0)
    b.run(900)
    for k in (1, 2):
        b.use(k)
        b.check(f"TC{k}: last step", b.test(step=1.0), 9)
        b.check(f"TC{k}: reason", b.get(b.Q + "Reason"), 10)
        b.notes[f"TC{k}: swing, %"] = b.get(b.Q + "Seq.Relay.Amp")
        b.run(300)
    b.done()


def test_7_T13(p):
    b = Bench(p, "T13", "RIGS.D1", "district heating with 3 s and 10 s of dead time: both loops tuned, 5 K steps before and after")
    b.run(900)
    tu = {}
    for k in (1, 2):
        before = dhstep(b, k, f"TC{k} before")
        b.clear()
        b.check(f"TC{k}: last step", b.test(step=1.0), 4)
        b.run(10)
        t = b.trace()
        e = max(i for i, x in enumerate(t) if x[4])
        tu[k] = b.h("Tu")
        b.notes[f"TC{k}"] = {x: rnd(b.h(x)) for x in ("Ku", "Tu", "Amp", "Kp", "Ti", "PBand", "PKp", "PTi", "PPBand")}
        jump, err = t[e + 1][2] - t[e][2], t[e + 1][1] - t[e + 1][0]
        b.notes[f"TC{k}: move of the output at the hand-back, %, error in K"] = [jump, err]
        share = 100 / b.h("PBand") * (err if abs(err) >= 0.5 else 0)     # the I part stood still: what is left is the P part of the error
        b.check(f"TC{k}: move of the output at the hand-back minus the P part of the PI, %", jump - share, -0.3, 0.3)
        old = [b.get("Dh." + x) for x in LOOP[k]]
        b.check(f"TC{k}: tuning before Apply", old, [60.0, 15.0] if k == 1 else [40.0, 60.0])
        b.press("Apply")
        b.run(900)
        b.check(f"TC{k}: band = 100 K / Kp", b.get("Dh." + LOOP[k][0]) * b.h("PKp"), 99.9, 100.1)
        after = dhstep(b, k, f"TC{k} after")
        b.notes[f"TC{k}: overshoot before, %"] = before[0]
        b.check(f"TC{k}: overshoot after, % of the step", after[0], 0, 10)
        b.check(f"TC{k}: peak to peak in the last third, K", after[2], 0, 1.0)
    b.check("Tu of the hot water / Tu of the heating", tu[1] / tu[2], 0, 0.7)
    b.done()


def test_8_T14(p):
    b = Bench(p, "T14", "RIGS.D2", "two loops of one plant: one tuner at a time, the other loop is left alone")
    b.run(900)
    b.relay()
    before = [b.get("Dh." + x) for x in ("TV2", "HEAT_PID_P", "HEAT_PID_I")]
    b.press("Start")
    b.run(1)
    b.check("second start of TC1", b.get("Dh.T1.Core.Refused"), 17)
    b.put("Dh.T2.H.OpStart", True)
    b.run(10)
    b.check("start of TC2", b.get("Dh.T2.Core.Refused"), 16)
    b.check("TC1 goes on: step", b.h("Step"), 3)
    b.check("valve of TC2, change in %", b.get("Dh.TV2") - before[0], -0.1, 0.1)
    b.check("tuning of TC2", [b.get("Dh." + x) for x in ("HEAT_PID_P", "HEAT_PID_I")], before[1:])
    b.press("Abort")
    b.run(1)
    b.put("Dh.T2.H.OpStart", True)
    b.run(2)
    b.check("after the end of TC1 TC2 may: step", b.get("Dh.T2.H.Step"), 2)
    b.put("Dh.SIM_P2_TRIP", True)
    b.run(1)
    b.check("pump trip in the test of TC2: reason", b.get("Dh.T2.Core.Reason"), 6)
    b.check("valve of TC2, %", b.get("Dh.TV2"), 0.0)
    b.done()


def test_8_X13(p):
    b = Bench(p, "X13", "RIGS.D2", "sensor of the hot water breaks in the test: the valve closes; a PI without D part has no PID rule")
    b.put(b.H + "Rule", 3)
    b.run(900)
    b.check("rule 3 is not taken, the calm one is", b.h("Rule"), 1)
    b.relay()
    b.put("Dh.fbPlant.fbTe1.rMem", 500.0)
    b.run(4)
    b.check("reason", b.get(b.Q + "Reason"), 2)
    b.check("valve, %", b.get("Dh.TV1"), 0.0)
    b.done()


# ------------------------------------------------------------------------------------ lane 9: a dead time that is long against the lag; the chart
def test_9_L28(p):
    """lag 5 s, dead time 1 to 10 lags, noise: the measured dead time is right, the PID rule loses its D part where it would swing, the proposal holds the loop calm"""
    b, rows, small = None, [], []
    for r in (1, 2, 3, 4, 6, 10):
        for nz in (0.0, 0.6, 1.2):
            c = Bench(p, "L28", "RIGS.R7", "PID rule on loops with a long dead time, lag 5 s, step 8.5 %: apparent dead time against the true one, D part, the loop closed with the proposal", A)
            if b:
                c.checks, c.notes = b.checks, b.notes
            b = c
            b.put("Tau", 5.0); b.put("Dead", 5.0 * r); b.put("D0", 8.5)
            b.run(0.1)                                       # the first pass writes the start values
            b.put("A.Pid.Kp", 0.2); b.put("A.Pid.Ti", 60.0); b.put("A.Plant.Noise", nz); b.put(b.H + "Rule", 3)
            b.run(60)
            who = f"dead time {5 * r} s, noise {nz} %"
            step = b.test()
            if (r, nz) == (1, 1.2) and step != 4:            # a limit, see the README: the swing is too small beside this noise, and a step of 12 % runs into the guard of the PV
                small.append(who)
                b.check(f"{who}: refused as too noisy: last step, reason", [step, b.get(b.Q + "Reason")], [9, 10])
                b.check(f"{who}: tuning untouched, output released", [rnd(b.get("A.Pid.Kp")), rnd(b.get("A.Pid.Ti")), b.get("A.Pid.TrkOn")], [0.2, 60.0, False])
                continue
            b.check(f"{who}: last step, reason", [step, b.get(b.Q + "Reason")], [4, 0])
            if step != 4:
                continue
            tu, turn, nod = b.h("Tu"), b.h("Turn"), b.h("NoD")
            b.check(f"{who}: apparent minus true dead time, s", turn - 5 * r, 0.0, 1.6)
            if r != 2:                                       # two lags lie at the bound; with and without D the loop is calm there
                b.check(f"{who}: PID rule without its D part", nod, r > 2)
            b.check(f"{who}: Td, s", b.h("PTd"), *((0.0, 0.0) if nod else (tu / 6.3 - 0.01, tu / 6.3 + 0.01)))
            hand = [b.h("Ku") / 2.2, 2.2 * tu, tu / 6.3]
            b.press("Apply")
            b.run(5)
            b.put("A.Plant.Load", 3.0)
            pp = calm(b, 1500)
            b.check(f"{who}: closed with the proposal, a load of 3 %: peak to peak after 25 min, %", pp, 0, 2.6 * nz + 0.5)       # the noise alone is 2 nz from peak to peak
            rows.append([5 * r, nz, b.h("Ku"), tu, turn, turn / tu, nod, pp])
            if r == 6 and nz == 0:                           # what the rule was before: the same with its D part, by hand
                for k, v in zip(("Kp", "Ti", "Td"), hand):
                    b.put("A.Pid." + k, v)
                b.run(5)
                b.put("A.Plant.Load", 0.0)
                b.check(f"{who}: with Td = Tu / 6.3 the loop swings: peak to peak, %", calm(b, 1500), 5, 200)
    b.notes["no result, the swing is too small beside the noise"] = small
    b.notes["dead time s, noise %, Ku, Tu, apparent dead time, the same / Tu, D left out, peak to peak"] = [rnd(x) for x in rows]
    b.done()


def calm(b, secs):
    b.run(secs)
    b.clear()
    b.run(300)
    y = [x[0] for x in b.trace()]
    return max(y) - min(y)


def test_9_L30(p):
    """an input of the controller that nobody uses here, written once by a client: back in the next pass"""
    b = Bench(p, "L30", "RIGS.R7", "every input of the controller that is not the operator's, written from outside", A)
    b.run(10)
    d, stay = b.get("A.Pid.Dir"), []
    for n, bad, good in (("Sim", True, False), ("Dir", not d, d), ("SpExt", 77.0, 0.0), ("SpLo", 60.0, 0.0), ("SpHi", 40.0, 100.0), ("SpRate", 0.001, 0.0), ("PvLo", 20.0, 0.0), ("PvHi", 1000.0, 100.0), ("OutLo", 30.0, 0.0), ("OutHi", 40.0, 100.0), ("BadAct", 2, 1), ("SafeOut", 80.0, 0.0), ("DevLim", 0.001, 10.0), ("DevDly", 0.0, 60.0), ("TrkOn", True, False), ("PvBad", True, False)):
        b.put("A.Pid." + n, bad); b.run(0.3)
        if b.get("A.Pid." + n) != good:
            stay.append(n); b.put("A.Pid." + n, good)
    b.check("those that kept it", stay, [])
    b.done()


def test_8_L30b(p):
    """the span of the binding for a proportional band, and the dead times of the model: written once by a client, and a gain typed after it"""
    b = Bench(p, "L30b", "RIGS.D2", "the inputs of the binding that nobody uses: the span written from outside, then the proposed gain typed")
    b.run(60)
    stay = []
    for n, bad, good in (("Dh.T1.Span", 10.0, 100.0), ("Dh.T2.Span", 1000.0, 100.0)):
        b.put(n, bad); b.run(0.3)
        if b.get(n) != good:
            stay.append(n)
    b.check("those that kept it", stay, [])
    b.put("Dh.T1.H.Kp", 2.19); b.run(0.3)
    b.check("gain 2.19 % per % typed: proportional band, K", b.get("Dh.DHW_PID_P"), 45.5, 45.8)
    b.put("Dh.T1.Span", 100.0); b.put("Dh.T2.Span", 100.0); b.put("Cold", True)
    b.done()


def test_9_L30c(p):
    """the clock of the program: PASSES and RunTo, made for the tests, would stop every loop and every tuner"""
    b = Bench(p, "L30c", "RIGS.R7", "the test inputs of the clock and the dead times written into the main program, not into a test copy", A)
    for n, v in (("PASSES", 1), ("RunTo", 5.0)):
        p.c.write_by_name("MAIN.Clock." + n, v)
    time.sleep(0.3)
    t0 = p.get("MAIN.Clock.MT"); time.sleep(2); t1 = p.get("MAIN.Clock.MT")
    b.check("the model time of the main program goes on, s in 2 s", t1 - t0, 1.0, 300.0)
    b.check("PASSES, RunTo", [p.get("MAIN.Clock.PASSES"), p.get("MAIN.Clock.RunTo")], [0, 0.0])
    for n in ("DEAD1", "DEAD2"):
        p.c.write_by_name("MAIN.Dh." + n, 50.0)
    time.sleep(0.3)
    b.check("dead times of the model, s", [p.get("MAIN.Dh.DEAD1"), p.get("MAIN.Dh.DEAD2")], [3.0, 10.0])
    p.c.write_by_name("MAIN.Clock.PASSES", 0); p.c.write_by_name("MAIN.Clock.RunTo", 0.0)
    b.done()


def test_9_S6(p):
    """an operator's value written between the read and the write back stays for the next call"""
    b = Bench(p, "S6", "RIGS.R7", "the function that writes a limited value back, called with a value that has changed since it was read", A)
    nan = float("nan")
    for x, took, new, want, what in ((1000.0, 1000.0, 50.0, 50.0, "still what was read: the limit goes in"), (2.5, 1000.0, 50.0, 2.5, "typed anew in the meantime: stays"),
                                     (2.5, nan, 50.0, 2.5, "read no number, typed in the meantime: stays"), (nan, nan, 50.0, 50.0, "no number: replaced"), (2.5, 2.5, 2.5, 2.5, "nothing to write")):
        for n, v in (("PutX", x), ("PutTook", took), ("PutNew", new), ("PutGo", True)):
            p.c.write_by_name("RIGS." + n, v)
        p.wait("RIGS.PutGo", False, 5)
        b.check(what, p.get("RIGS.PutX"), want)
    b.done()


def test_9_S1(p):
    """a finite number that no test measures, written into the result that waits for Apply"""
    b = Bench(p, "S1", "RIGS.R7", "period, gain and dead time of the result written from outside, then Apply", A)
    for n, v in (("rTu", 1.0e11), ("rTu", 5000.0), ("rTu", -47.8), ("rKu", -6.7)):
        b.put("Cold", True); p.wait("RIGS.R7.Cold", False, 10)
        b.put(b.H + "Rule", 3); b.run(60)
        b.check("the test: step", b.test(), 4)
        b.put(b.Q + n, v); b.run(0.2)
        b.press("Apply"); b.run(0.5)
        b.check(f"{n} := {v:g}: Kp, Ti, Td after Apply", [b.get("A.Pid." + k) for k in ("Kp", "Ti", "Td")], [2.0, 120.0, 0.0])
        b.check(f"{n} := {v:g}: no result any more", b.h("Valid"), False)
    b.done()


def test_9_S2(p):
    """one number written into what the relay stands on: the test ends, the loop gets the output from before the test"""
    b = Bench(p, "S2", "RIGS.R7", "mean output and relay written from outside in the relay, beside the same test ended with Abort", A)
    def one(what, sym=None, v=0.0):
        b.put("Cold", True); p.wait("RIGS.R7.Cold", False, 10)
        b.run(60); b.relay(2)
        b.clear()
        if sym:                                              # the model stands still here: several writes come between the same two passes
            for s in sym.split("+"):
                b.put(b.Q + "Seq.Settle." + s, v)
        else:
            b.press("Abort")
        b.run(120)
        t = b.trace()
        return [x[2] for x in t], [x[0] for x in t], b.get(b.Q + "Reason")
    u0, y0, r0 = one("Abort")
    b.check("the twin, ended with Abort: reason", r0, 1)
    for sym, v in (("Out0", 85.0), ("rKeep", 85.0), ("rKeep2", 85.0), ("Out0", 20.0), ("Dz", 40.0), ("Hz", 4.0), *((s, x) for s in ("Out0+rKeep", "Out0+rKeep2", "rKeep+rKeep2") for x in (float("nan"), float("inf"), 1.0e13))):
        u, y, r = one("write", sym, v)
        b.check(f"{sym} := {v:g}: reason", r, 20)
        b.check(f"{sym} := {v:g}: largest difference of the output to the twin, %", max(abs(p_ - q) for p_, q in zip(u, u0)), 0.0, 0.5)
        b.check(f"{sym} := {v:g}: largest difference of the PV, %", max(abs(p_ - q) for p_, q in zip(y, y0)), 0.0, 0.2)
    b.done()


def test_9_C20(p):
    """a client writes the outputs of the step chart and the end marks of the measurement: the valve does not move, no result that was not measured"""
    b = Bench(p, "C20", "RIGS.R7", "step number and end marks of the chart written from outside, at rest, in the relay and at a result", A)
    b.run(60)
    b.check("a test: step", b.test(), 4)
    ku = b.h("Ku")
    b.press("Abort")
    b.run(600)
    for k in (1, 2, 3, 4, 9):
        b.clear()
        b.put(b.Q + "Seq.nStep", k)
        b.run(1)
        o = [x[2] for x in b.trace()]
        b.check(f"at rest, step {k} written: move of the output, %; step; lock", [max(o) - min(o) < 0.1, b.h("Step"), b.get("Grp")], [True, 0, 0])
    for sym in ("Seq.xDone", "Seq.Relay.Done"):
        b.relay()
        b.put(b.Q + sym, True)
        b.run(0.2)
        b.check(f"in the relay, {sym} written: no result of the last test: step, new result", [b.h("Step"), b.h("Fresh")], [3, False])
        b.until(lambda: b.h("Step") in (0, 4, 9), 1000)
        b.check(f"{sym}: the test goes on: step, Ku as ever", [b.h("Step"), abs(b.h("Ku") - ku) < 0.1], [4, True])
        b.press("Abort")
        b.run(600)
    b.done()
