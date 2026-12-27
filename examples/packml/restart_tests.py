"""Power loss. python3 restart_tests.py > one.py puts the rig of line_tests.py and this into one file, because one file goes to the TwinCAT machine;
then tc.sh test <AMS NetId> one.py, restart TwinCAT, the same test again: the first run brings four lines into the middle of something, the second one judges what is left
after the restart. A file beside this script tells the second run that it is the second."""
import sys
import tempfile
import time
from pathlib import Path

if __name__ == "__main__":
    here = Path(__file__).parent
    rig = (here / "line_tests.py").read_text().split("# ---- end of the rig")[0]
    print(rig + "\n\n" + Path(__file__).read_text().replace("# ---- the rig comes here", "LineRig = Rig"))
    sys.exit()
# ---- the rig comes here
PARALLEL = True
Fail = getattr(sys.modules["__main__"], "Failed", AssertionError)
MACH_KEEP = ["ProdProcessedTotal", "ProdDefectiveTotal", "nCntTot", "nCntBad", "Oee.Sh.tPlan", "Oee.Sh.tRun", "Oee.Sh.nStops", "Mode", "Prod"]
OUT = ["Run", "Gate"]


class Rig(LineRig):
    def __init__(self, p, lane):
        self.p, self.b = p, "RIGS." + lane
        self.mark = Path(tempfile.gettempdir()) / f"packml_restart_{lane}"
        self.second = self.mark.exists() and time.time() - self.mark.stat().st_mtime < 900
        self.bad = []
        if self.second:
            lines = self.mark.read_text().split("\n")
            self.mark.unlink()
            print("   second run")
            self.old = eval(lines[0], {"__builtins__": {}})
            if self.g("Clock.PASSES") == 200:
                raise Fail("TwinCAT was not restarted in between")
            self.w("Clock.PASSES", 200)
        else:
            self.w("Cold", True)
            p.wait(self.b + ".Cold", False, 10)
            self.w("Clock.PASSES", 200)
            self.run(0.5)

    def keep(self, names):
        self.mark.write_text(repr({n: self.g(n) for n in names}))
        print(f"   before: {self.all()}, step {self.g('Lin.nStep')}")

    def ok(self, what, got, good):
        print(f"   {'ok ' if good else 'BAD'} {what}: {got}")
        if not good:
            self.bad.append(f"{what}: {got}")

    def same(self):
        now = {n: self.g(n) for n in self.old}
        self.ok("kept over the power loss", [f"{n}: {v} -> {now[n]}" for n, v in self.old.items() if now[n] != v] or f"{len(now)} values", now == self.old)

    def safe(self):
        self.run(0.1)
        on = [f"{i}.{x}" for i in range(1, 5) for x in OUT if self.g(f"Lin.aCmd[{i}].{x}")]
        self.ok("outputs after the restart", on, not on and not self.g("Lin.SrcRun"))

    def end(self):
        if self.bad:
            raise Fail("; ".join(self.bad))


def test_0_program(p):
    print("   program:", p.get("MAIN.Source"))


def test_R1_run(p):
    r = Rig(p, "R1")
    if not r.second:
        r.w("Lin.CAPPER.PT.Command.MachSpeed", 200.0); r.up(400)
        r.keep([f"Lin.{m}.{x}" for m in M for x in MACH_KEEP[:7]] + ["Lin.Prod", "Lin.Order"])
        return
    r.same(); r.safe()
    r.ok("a machine that produced is Stopped, with the reason power loss", [r.all(), r.reason("FILLER")], r.all() == [STOPPED] * 4 and r.reason("FILLER") == 17)
    r.ok("limit of the operator", [r.g("Lin.CAPPER.PT.Command.MachSpeed"), r.g("Lin.CAPPER.PT.Status.MachSpeed")], [r.g("Lin.CAPPER.PT.Command.MachSpeed"), r.g("Lin.CAPPER.PT.Status.MachSpeed")] == [200, 200])
    r.run(60)
    r.ok("nothing starts by itself", [r.all(), r.g("Lin.nStep")], r.all() == [STOPPED] * 4 and r.g("Lin.nStep") == 0)
    n = r.g("Lin.FILLER.ProdProcessedTotal")
    r.up(60)
    r.ok("the operator starts it", [r.g("Lin.nStep"), r.g("Lin.FILLER.ProdProcessedTotal") - n], r.g("Lin.nStep") == 3 and r.g("Lin.FILLER.ProdProcessedTotal") > n)
    r.end()


def test_R2_abort(p):
    r = Rig(p, "R2")
    if not r.second:
        r.up(60)
        r.w("Lin.EStopOk", False); r.run(3); r.w("Lin.EStopOk", True); r.run(1)
        r.w("Lin.CAPPER.Pg.OpMode", 2); r.run(0.5)
        r.keep(["Lin.CAPPER.Mode"])
        return
    r.same(); r.safe(); r.run(2)
    r.ok("Aborted stays Aborted: nobody has cleared it", r.all(), r.all() == [ABORTED] * 4)
    r.line(L_START); r.run(5)
    r.ok("Start without Clear", r.all(), r.all() == [ABORTED] * 4)
    r.line(L_CLEAR); r.run(4)
    r.ok("Clear", r.all(), r.all() == [STOPPED] * 4)
    r.end()


def test_R3_change(p):
    r = Rig(p, "R3")
    if not r.second:
        r.w("Lin.OpAuto", False); r.w("Lin.OpProd", 3); r.line(L_CHANGE); r.run(200)
        r.keep(["Lin.Prod", "Lin.ChgOn", "Lin.OpAuto"])
        return
    r.same(); r.safe()
    r.ok("in the changeover to C", [r.g("Lin.Prod"), r.g("Lin.nStep"), r.g("Lin.PD")], [r.g("Lin.Prod"), r.g("Lin.nStep"), r.g("Lin.PD")] == [3, 6, 30])
    s = r.until(lambda: r.g("Lin.nStep") != 6, 900)
    r.run(30)
    r.ok("it ends, the line waits for the operator", [s, r.g("Lin.nStep"), r.all(), r.g("Lin.FILLER.PT.Admin.MachDesignSpeed")], s is not None and r.g("Lin.nStep") == 0 and r.all() == [STOPPED] * 4 and r.g("Lin.FILLER.PT.Admin.MachDesignSpeed") == 150)
    r.end()


def test_R4_shift(p):
    r = Rig(p, "R4")
    if not r.second:
        r.up(300); r.w("Lin.Sh.Sod", 14 * 36000 - 10); r.run(120)
        r.cmd("LABELLER", HOLD); r.run(5)
        r.keep(["Lin.aRec[1].Shift", "Lin.aRec[1].aM[1].nTot", "Lin.aRec[1].aM[5].nGood", "Lin.aRec[1].aM[3].A", "Lin.Sh.nShift", "Lin.Sh.Day", "Lin.LABELLER.Lab.nLeft", "Lin.PACKER.Pck.nCases", "Lin.PACKER.Pck.nOpen"])
        return
    r.same(); r.safe()
    r.ok("a Held machine is Stopped", r.all(), r.all() == [STOPPED] * 4)
    r.up(60)
    r.ok("the operator starts it", r.all(), r.all() == [EXECUTE] * 4)
    r.end()
