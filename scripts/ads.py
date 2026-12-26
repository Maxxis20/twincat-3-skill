#!/usr/bin/env python3
"""ads.py - read, write and test values of a TwinCAT PLC over ADS. See reference/findings.md.

  ads.py <AMS NetId> state
  ads.py <AMS NetId> read <symbol> ...            e.g. MAIN.fTemp GVL_Plant.xRun
  ads.py <AMS NetId> write <symbol>=<value> ...   values: TRUE FALSE 12 1.5 'text'
  ads.py <AMS NetId> test <file.py> [regex]       the file has  def test_xxx(p):  functions, p is a Plc; only the tests whose name matches
                                                  (PARALLEL = True in it: see lanes() below)

Run it on the TwinCAT machine itself: local ADS needs no route. Needs Python with the package pyads, PLC port 851.
Writing is refused unless the target says that it is a user-mode runtime (a test bench); --any-target lifts that."""
import concurrent.futures
import importlib.util
import re
import sys
import time
import traceback

PORT = 851


class Failed(Exception):
    pass


class Plc:
    """p.get / p.set by symbol name; p.check, p.wait and p.stays judge and raise Failed with the values seen."""

    def __init__(self, conn, may_write=False):
        self.c, self.may_write, self.changed = conn, may_write, {}

    def get(self, name):
        return self.c.read_by_name(name)

    def set(self, name, value):
        if not self.may_write:
            raise PermissionError("the target is not a user-mode runtime: nothing written")
        self.changed.setdefault(name, self.get(name))
        self.c.write_by_name(name, value)

    def restore(self):
        """What the test changed gets its old value back, last change first."""
        for name, value in reversed(list(self.changed.items())):
            self.c.write_by_name(name, value)
        self.changed = {}

    def check(self, name, want, tol=0.0):
        v = self.get(name)
        if not same(v, want, tol):
            raise Failed(f"{name} is {v!r}, expected {want!r}" + (f" +/- {tol}" if tol else ""))
        return v

    def wait(self, name, want, secs, tol=0.0):
        """Wait until the value is there; returns the seconds it took."""
        t0 = time.monotonic()
        while True:
            v, t = self.get(name), time.monotonic() - t0
            if same(v, want, tol):
                return round(t, 2)
            if t > secs:
                raise Failed(f"{name} is {v!r} after {secs} s, expected {want!r}")
            time.sleep(0.05)

    def stays(self, name, want, secs, tol=0.0):
        """The value must be there now and for the whole time."""
        t0 = time.monotonic()
        while True:
            self.check(name, want, tol)
            if time.monotonic() - t0 >= secs:
                return
            time.sleep(0.05)


def same(v, want, tol=0.0):
    if callable(want):
        return bool(want(v))
    if isinstance(v, bool) or isinstance(want, bool):       # 1 is not TRUE: a wrong type is a fault
        return isinstance(v, bool) and isinstance(want, bool) and v == want
    if isinstance(v, (int, float)) and isinstance(want, (int, float)):
        return abs(v - want) <= tol
    return v == want


def value(s):
    if s.upper() in ("TRUE", "FALSE"):
        return s.upper() == "TRUE"
    if len(s) > 1 and s[0] == s[-1] == "'":
        return s[1:-1]
    try:
        return int(s)
    except ValueError:
        return float(s)


def run(p, tests, out=print):
    """Every test on its own; returns the number that did not pass."""
    bad = 0
    for name, f in tests:
        t0 = time.monotonic()
        try:
            f(p)
            res = "PASS"
        except Failed as e:
            res = f"FAIL  {e}"
        except Exception as e:                               # a broken test is not a passed one
            res = "ERROR " + traceback.format_exception_only(type(e), e)[-1].strip()
        try:
            p.restore()
        except Exception as e:
            res = f"ERROR values not restored: {e}" if res == "PASS" else res + f" (values not restored: {e})"
        bad += res != "PASS"
        out(f"{name:32} {time.monotonic() - t0:7.1f} s  {res}")
    out(f"{len(tests) - bad} of {len(tests)} passed")
    return bad if tests else 1                               # no test found is no success


def lanes(tests, connect, may_write):
    """PARALLEL = True in the test file: test_<lane>_<name>; the lanes run at the same time, each with its own connection, the
    tests of one lane one after the other. Two lanes must not write the same values."""
    by = {}
    for name, f in tests:
        by.setdefault(name.split("_")[1], []).append((name, f))

    def one(ts):
        said = []
        try:
            with connect() as c:
                return run(Plc(c, may_write), ts, said.append), said
        except Exception as e:
            return len(ts), said + [f"ERROR lane stopped: {e}"]
    with concurrent.futures.ThreadPoolExecutor(len(by) or 1) as ex:
        done = list(ex.map(one, by.values()))
    for (lane, _), (_, said) in zip(by.items(), done):
        print(f"--- {lane}", *said, sep="\n")
    bad = sum(b for b, _ in done)
    print(f"{len(tests) - bad} of {len(tests)} passed, {len(by)} lanes")
    return bad if tests else 1


def user_mode(pyads, netid):
    """The real-time server (ADS port 200) of a user-mode runtime calls itself RTime(Um). No answer or another name: no."""
    try:
        with pyads.Connection(netid, 200) as s:
            return "(um)" in str(s.read_device_info()[0]).lower()
    except pyads.ADSError:
        return False


def main(a):
    anyt = "--any-target" in a
    a = [x for x in a if x != "--any-target"]
    if len(a) < 2 or a[1] not in ("state", "read", "write", "test") or (a[1] != "state" and len(a) < 3):
        raise SystemExit(__doc__)
    import pyads
    netid, verb, rest = a[0], a[1], a[2:]
    ok = verb in ("write", "test") and (anyt or user_mode(pyads, netid))
    with pyads.Connection(netid, PORT) as c:
        p = Plc(c, ok)
        if verb == "state":
            s = c.read_state()[0]
            print("ADS state", s, "(run)" if s == pyads.ADSSTATE_RUN else "(not in run)")
        elif verb == "read":
            for n in rest:
                print(n, "=", p.get(n))
        elif verb == "write":
            pairs = [x.split("=", 1) for x in rest]
            if any(len(x) != 2 for x in pairs):
                raise SystemExit("write <symbol>=<value>")
            for n, v in pairs:
                p.set(n, value(v))
                print(n, "=", p.get(n))
        else:
            spec = importlib.util.spec_from_file_location("bench_tests", rest[0])
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            tests = [(k, f) for k, f in vars(m).items() if k.startswith("test_") and callable(f) and re.search(rest[1] if len(rest) > 1 else "", k)]
            try:
                with pyads.Connection(netid, 10000) as sysm:        # the system service: it knows the build
                    name, v = sysm.read_device_info()
                said = f"{name} {v.version}.{v.revision}.{v.build}"
            except pyads.ADSError:
                said = "runtime gives no version"
            print(f"# {said}, {time.strftime('%Y-%m-%d %H:%M')}")
            if not getattr(m, "PARALLEL", False):
                raise SystemExit(1 if run(p, tests) else 0)
            raise SystemExit(1 if lanes(tests, lambda: pyads.Connection(netid, PORT), ok) else 0)


if __name__ == "__main__":
    main(sys.argv[1:])
