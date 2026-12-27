"""After restart_1.py and a restart of TwinCAT, and once more after the ninth room was added: python3 gen.py ninth, sources, build, load"""
import time

F = "MAIN.Floor."
KEEP = {F + "CR102.Op.HOcc": 21.5, F + "CR102.Op.CO2Sp": 750.0, F + "CR105.Op.Offset": 1.0, F + "CR105.Cfg.PirOff": 600.0, F + "CR106.HvPid.OpMode": 1, F + "CR106.HvPid.OpOut": 35.0,
        F + "CR107.Op.ModeOvr": 2, F + "CR108.Op.ModeOvr": 1, F + "CR108.Op.HOcc": 22.0, F + "Sum.Op.TSet": 17.5, F + "Sum.Op.PHi": 140.0, F + "Sum.SchedOvr": 1, F + "Sum.Week.Mon.OnH": 6}
GOOD = {F + "CR101.Op.HOcc": 20.5, F + "CR103.Cfg.PirOff": 840.0, F + "CR104.HvPid.Kp": 14.0, F + "CR108.CvPid.Ti": 1100.0, F + "Sum.Op.StepT": 130.0}


def test_0_program(p):
    print("   program:", p.get("MAIN.Source"))


def test_after(p):
    time.sleep(2)
    assert p.c.read_state()[0] == 5, "the PLC does not run"
    for n, v in {**KEEP, **GOOD}.items():
        p.check(n, v, 0.001 if isinstance(v, float) else 0)
    first = p.get("MAIN.Sim.CR108.FirstT")
    assert first < -900.0, "the first reading of CR108 was not the wrong one"
    psp = p.get(F + "Sum.PReset.PSp")
    assert 50.0 <= psp <= 140.0, f"pressure set value {psp}"
    hold = p.get(F + "CR101.rHold")
    print("   CR101 counts as occupied for", round(hold), "s more")
    p.check(F + "CR101.H.Mode", 1)
    pts = p.get(F + "CR102.H.PtsT").count(",")
    age = p.get(F + "CR107.rOvrAge")
    print("   pressure set value", psp, ", points of the trend", pts, ", age of the forced mode", round(age), "s")
    assert pts >= 2 and age > 300, "trend or age of the forced mode lost"
    idle = []
    for r in range(1, 9):
        hv, cv, both = (p.get(f"{F}CR10{r}.{n}") for n in ("Hv", "Cv", "BothOpen"))
        print(f"   CR10{r}: heating {hv:.1f} %, cooling {cv:.1f} %")
        assert not both
        if r != 6:                                             # CR106 is by hand
            t, lo, hi = (p.get(f"{F}CR10{r}.H.{n}") for n in ("T", "SpH", "SpC"))
            assert t < 24.0 or hv < 1.0, "heating open in a warm room"
            if lo + 0.5 <= t <= hi - 0.5:
                idle.append((r, max(hv, cv)))
    # without demand a valve follows its PI down to 0, as a plain PI does: it may still be open, but it must not open further (0.5 K inside the band: nearer to it the controller is at work)
    p.c.write_by_name("MAIN.Clock.Warp", 10)
    time.sleep(20)                                             # 200 s of the room
    p.c.write_by_name("MAIN.Clock.Warp", 1)
    v, t = p.get(F + "CR108.Hv"), p.get(F + "CR108.H.T")
    print(f"   CR108 heats after the start with {v:.1f} % at {t:.1f} degC, set value 22")
    assert t >= 22.0 or v > 45.0, "the load of the heating valve is forgotten"
    for r, v in idle:
        t, lo, hi = (p.get(f"{F}CR10{r}.H.{n}") for n in ("T", "SpH", "SpC"))
        now = max(p.get(f"{F}CR10{r}.Hv"), p.get(f"{F}CR10{r}.Cv"))
        print(f"   CR10{r}, {t:.1f} degC, between {lo:.0f} and {hi:.0f}: valve {v:.1f} %, 200 s later {now:.1f} %")
        assert not lo + 0.5 <= t <= hi - 0.5 or now <= max(0.5, v), f"CR10{r}: a valve opens without demand"
