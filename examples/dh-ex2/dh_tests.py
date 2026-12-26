"""tc.sh test <AMS NetId> dh_tests.py : DH-ex2 on the runtime, all controllers at the same time.
A loop rests anywhere inside the PI dead band (0.5 degC): "at the set value" means within 0.8 here."""
import time

PROGS = ["PROG_ST", "PROG_FBD", "PROG_LD"]
SPEED = 10.0                                                 # ten times faster than real time; the limits below are in plant seconds
FAST = {"SIM_SPEED": SPEED, "TOUT_FILT_T": 10.0, "SUM_DLY": 20.0, "HEAT_ALM_DLY": 20.0, "DHW_ALM_DLY": 20.0}


def put(p, name, value):
    for g in PROGS:
        p.set(f"{g}.{name}", value)


def until(p, what, cond, secs, agree=False):
    """cond(get) true three times in a row in every controller. agree: settled, so the controllers must show the same values"""
    end, hits, t0 = time.time() + secs / SPEED + 1, 0, time.time()
    while time.time() < end:
        ok = [cond(lambda n, g=g: p.get(f"{g}.{n}")) for g in PROGS]
        hits = hits + 1 if all(ok) else 0
        if hits == 3:
            break
        time.sleep(0.1)
    vals = {g: {n: round(float(p.get(f"{g}.{n}")), 2) for n in ("TE1", "TV1", "HEAT_SP", "TE2A", "TV2", "ALARM_SUM")} for g in PROGS}
    print(f"   {what}: {(time.time() - t0) * SPEED:.0f} s of plant time", *(f"\n      {g} {v}" for g, v in vals.items()))
    assert hits == 3, f"{what}: not reached in {secs} s"
    a = vals[PROGS[0]]
    for g, b in vals.items() if agree else ():
        assert all(abs(a[n] - b[n]) <= 0.5 for n in ("TE1", "HEAT_SP", "TE2A")) and all(abs(a[n] - b[n]) <= 2 for n in ("TV1", "TV2")), f"{g} differs from {PROGS[0]}"


def stays(p, what, cond, secs):
    """cond(get) true in every controller for secs of real time"""
    end = time.time() + secs
    while time.time() < end:
        for g in PROGS:
            assert cond(lambda n: p.get(f"{g}.{n}")), f"{what}: not so in {g}"
    print(f"   {what}: in all three for {secs} s")


def settled(sp):
    return lambda g: abs(g("TE1") - 58) < 0.8 and abs(g("HEAT_SP") - sp) < 0.2 and abs(g("TE2A") - g("HEAT_SP")) < 0.8


def start(p):
    for n, v in FAST.items():
        put(p, n, v)
    until(p, "settled at -5", lambda g: settled(45.25)(g) and not g("ALARM_SUM"), 300, True)


def test_1_pump_faults(p):
    start(p)
    put(p, "SIM_P2_TRIP", True); until(p, "P2 tripped", lambda g: g("P2_FAULT") and g("ALARM_SUM") and g("TV2") == 0 and not g("P2_ON"), 5)
    put(p, "SIM_P2_TRIP", False); until(p, "P2 reset", lambda g: settled(45.25)(g) and not g("ALARM_SUM"), 300, True)
    put(p, "SIM_P1_TRIP", True); until(p, "P1 tripped, TV1 controls", lambda g: g("P1_FAULT") and g("ALARM_SUM") and g("TV1") > 1 and abs(g("TE1") - 58) < 0.8, 10, True)
    put(p, "SIM_P1_TRIP", False); until(p, "P1 reset", lambda g: not g("ALARM_SUM"), 5)


def test_2_tapping(p):
    start(p); v = p.get(f"{PROGS[0]}.TV1")
    put(p, "SIM_TAP", 10.0); until(p, "TE1 dips", lambda g: g("TE1") < 57, 15)
    until(p, "TE1 back at 10 l/min", lambda g: abs(g("TE1") - 58) < 0.8 and g("TV1") > v + 10, 120, True)


def test_3_outdoor(p):
    start(p)
    put(p, "SIM_TOUT", -20.0); until(p, "outdoor -20", settled(58.0), 300, True)
    put(p, "TS_MAX", 50.0); until(p, "TS_MAX 50 cuts the curve", lambda g: g("HEAT_SP") == 50, 5); put(p, "TS_MAX", 70.0)
    put(p, "SIM_TOUT", 10.0); until(p, "outdoor +10", settled(30.5), 300, True)
    put(p, "TS_MIN", 35.0); until(p, "TS_MIN 35 lifts the curve", lambda g: g("HEAT_SP") == 35, 5)


def test_4_outdoor_sensor(p):
    start(p)
    put(p, "SIM_TOUT", -60.0); until(p, "sensor fault, fallback 0", lambda g: g("TE2B_FAULT") and g("ALARM_SUM") and abs(g("HEAT_SP") - 41) < 0.3, 60)
    put(p, "SIM_TOUT", -5.0); until(p, "sensor good again, no latch", lambda g: not g("TE2B_FAULT") and not g("ALARM_SUM"), 5)


def test_5_summer_stop(p):
    start(p)
    put(p, "SIM_TOUT", 25.0); until(p, "outdoor above SUM_STOP", lambda g: g("TE2B_F") > 18, 60)
    stays(p, "no summer stop before SUM_DLY", lambda g: not g("SUMMER"), 1.0)
    until(p, "summer stop", lambda g: g("SUMMER") and not g("P2_RUN") and g("TV2") == 0, 60)
    put(p, "SIM_TOUT", 17.0); until(p, "17: still stopped", lambda g: g("SUMMER") and g("TE2B_F") < 17.5, 30)
    put(p, "SIM_TOUT", 10.0); until(p, "heating again", lambda g: not g("SUMMER") and g("P2_RUN"), 30)


def test_6_temperature_alarms(p):
    start(p)
    for heat, dhw in ((("HEAT_HI_LIM", 40.0, 80.0), ("DHW_LO_LIM", 60.0, 50.0)), (("HEAT_LO_LIM", 60.0, 8.0), ("DHW_HI_LIM", 50.0, 65.0))):
        put(p, heat[0], heat[1]); put(p, dhw[0], dhw[1])
        stays(p, f"{heat[0]} and {dhw[0]} passed, no alarm before the delay", lambda g: not g("HEAT_TEMP_ALM") and not g("DHW_TEMP_ALM") and not g("ALARM_SUM"), 1.2)
        until(p, "alarms after the delay", lambda g: g("HEAT_TEMP_ALM") and g("DHW_TEMP_ALM") and g("ALARM_SUM"), 10)
        put(p, heat[0], heat[2]); put(p, dhw[0], dhw[2])
        until(p, "limits back, no latch", lambda g: not g("ALARM_SUM"), 5)


NONE = (float("nan"), float("inf"), float("-inf"), 3.0e38)
REALS = "TOUT_FALLBACK TOUT_FILT_T DHW_SP DHW_PID_P DHW_PID_I DHW_HI_LIM DHW_LO_LIM DHW_ALM_DLY SUM_START SUM_STOP SUM_DLY CRV_N20 CRV_0 CRV_P20 TS_MIN TS_MAX " \
        "HEAT_PID_P HEAT_PID_I HEAT_HI_LIM HEAT_LO_LIM HEAT_ALM_DLY SIM_TOUT SIM_TAP SIM_SPEED".split()


def spoil(p, names, kinds, tol=5.0):
    """each kind into each name of each controller; a tenth of a second (1 s of plant) after it the number is good and both valves are within tol of where they were"""
    wrong, n = [], 0
    for x in names:
        for bad in kinds:
            for g in PROGS:
                was, old = [p.get(f"{g}.{v}") for v in ("TV1", "TV2")], p.get(f"{g}.{x}")
                p.c.write_by_name(f"{g}.{x}", bad)
                n += 1
                if x in ("TV1", "TV2"):                      # the command itself: what was written stands there until the next cycle
                    time.sleep(0.05)
                end, far = time.time() + 0.1, 0.0
                while time.time() < end:
                    far = max(far, *(abs(p.get(f"{g}.{v}") - w) for v, w in zip(("TV1", "TV2"), was)))
                got = p.get(f"{g}.{x}")
                if not abs(got) < 1e12 or not far < tol or (x in REALS and got != old):
                    wrong.append([f"{g}.{x}", bad, old, got, round(far, 1)])
    print(f"   {n} numbers written, wrong: {wrong}")
    assert not wrong, wrong


def test_8_memory(p):
    """a client writes numbers that are none into the memory of the blocks: the PLC runs on, no valve moves"""
    start(p)
    spoil(p, ("fbPI1.rI", "fbPI2.rI", "fbPI1.rIOld", "fbPI2.rIOld", "fbPI1.Y", "fbPI2.Y", "fbPI1.rYOld", "fbPI2.rYOld", "fbOutFilt.Y", "fbOutFilt.rMem", "fbOutFilt.rMemOld", "fbAlm1.rT", "fbAlm2.rT", "fbSumDly.rT", "fbPlant.fbTe1.rMem", "fbPlant.fbTe2.rMem", "SV.DHW_SP",
              "fbCycle.TS", "TS", "rOut", "TV1", "TV2", "TE1", "TE2A", "TE2B", "TE2B_F", "HEAT_SP"), NONE)
    until(p, "settled again", settled(45.25), 300)


def test_9_set_values(p):
    """the same, and a number too small to divide by, into every set value: the last good one comes back"""
    start(p)
    spoil(p, REALS, NONE + (1e-38,))
    until(p, "settled again", settled(45.25), 300)


def test_A_sensor(p):
    """sensors that give no number for as long as the test wants: the plant model stands still, so what is written to its outputs stays"""
    start(p)
    put(p, "SIM_HOLD", True)
    for sensor, fault, then in (("TE2B", "TE2B_FAULT", lambda g: g("rOut") == 0 and g("P2_RUN") and g("TV2") > 0),       # the fallback, heating goes on
                                ("TE1", "TE1_FAULT", lambda g: g("TV1") == 0 and g("TV2") > 0),
                                ("TE2A", "TE2A_FAULT", lambda g: g("TV2") == 0)):
        good = {g: p.get(f"{g}.fbPlant.{sensor}") for g in PROGS}
        for bad in NONE:
            for g in PROGS:
                p.c.write_by_name(f"{g}.fbPlant.{sensor}", bad)
            time.sleep(0.1)
            stays(p, f"{sensor} = {bad}: reads -999, sensor fault, common alarm", lambda g: g(sensor) == -999 and g(fault) and g("ALARM_SUM") and then(g), 0.3)
        for g in PROGS:
            p.c.write_by_name(f"{g}.fbPlant.{sensor}", good[g])
        until(p, f"{sensor} good again", lambda g: not g(fault) and abs(g(sensor)) < 100 and not g("ALARM_SUM"), 5)
    put(p, "SIM_HOLD", False)
    until(p, "settled again", settled(45.25), 300)


def test_B_summer(p):
    """a cool night in summer: the outdoor filter is spoiled while it is far from its input. Heating stays off, its pump does not start"""
    start(p)
    put(p, "SIM_TOUT", 25.0); until(p, "summer stop", lambda g: g("SUMMER") and not g("P2_RUN"), 60)
    put(p, "TOUT_FILT_T", 100000.0); put(p, "SIM_TOUT", 5.0); time.sleep(0.5)
    for bad in NONE:
        for g in PROGS:
            f = p.get(f"{g}.TE2B_F")
            p.c.write_by_name(f"{g}.fbOutFilt.rMem", bad); time.sleep(0.2)
            x = [p.get(f"{g}.{n}") for n in ("TE2B_F", "SUMMER", "P2_RUN")]
            assert abs(x[0] - f) < 0.5 and x[1:] == [True, False], f"{g} {bad}: filter {f} -> {x}"
    print("   filter far from its input, spoiled: outdoor mean, summer stop and P2 stay")


DELAYS = {"fbAlm1": "DHW_TEMP_ALM", "fbAlm2": "HEAT_TEMP_ALM", "fbSumDly": "SUMMER"}


def test_C_delay_memory(p):
    """numbers that are none in the time of a delay that is running: what waits for it comes, not at once and not never"""
    start(p)
    for bad in reversed(NONE):                               # the NaN last: without the check it stops the PLC
        put(p, "DHW_LO_LIM", 60.0); put(p, "HEAT_LO_LIM", 60.0); put(p, "SUM_START", -30.0); put(p, "SUM_STOP", -20.0)
        until(p, "all three delays run", lambda g: all(g(f"{d}.X") and g(f"{d}.rT") > 0 for d in DELAYS), 10)
        for g in PROGS:
            for d in DELAYS:
                p.c.write_by_name(f"{g}.{d}.rT", bad)
        stays(p, f"{bad} written, nothing comes at once", lambda g: not any(g(q) for q in DELAYS.values()), 1.0)
        until(p, "both alarms and the summer stop came", lambda g: all(g(q) for q in DELAYS.values()), 20)
        put(p, "DHW_LO_LIM", 50.0); put(p, "HEAT_LO_LIM", 8.0); put(p, "SUM_STOP", 18.0); put(p, "SUM_START", 16.0)
        until(p, "all three gone", lambda g: not any(g(q) for q in DELAYS.values()), 10)


def test_D_time_multiplier(p):
    """a multiplier of 0 or below does not stop the time of the delays: they run at real speed"""
    start(p)
    put(p, "HEAT_ALM_DLY", 2.0); put(p, "DHW_ALM_DLY", 2.0)
    for speed in (0.0, -1.0):
        put(p, "SIM_SPEED", speed)
        put(p, "DHW_LO_LIM", 60.0); put(p, "HEAT_HI_LIM", 40.0)
        stays(p, f"multiplier {speed}, no alarm before the delay of 2 s", lambda g: not g("ALARM_SUM"), 1.0)
        until(p, "alarms", lambda g: g("HEAT_TEMP_ALM") and g("DHW_TEMP_ALM"), 30)
        put(p, "DHW_LO_LIM", 50.0); put(p, "HEAT_HI_LIM", 80.0)
        until(p, "limits back", lambda g: not g("ALARM_SUM"), 5)


def test_E_inside_the_cycle(p):
    """NaN into every set value while the cycle is long: many of the writes land after its check and before the controllers. Without the copies that stops the PLC"""
    start(p)
    old = {f"{g}.{x}": p.get(f"{g}.{x}") for g in PROGS for x in REALS}
    p.set("BLOCK_TEST.xRun", True)
    n, t0 = 0, time.time()
    while time.time() < t0 + 40:
        for name in old:
            p.c.write_by_name(name, NONE[0])
            n += 1
        s = p.c.read_state()[0]
        assert s == 5, f"the PLC has stopped (state {s}) after {n} writes"
    time.sleep(0.1)
    wrong = [(k, v, p.get(k)) for k, v in old.items() if p.get(k) != v]
    print(f"   {n} times NaN written in {time.time() - t0:.0f} s, the PLC runs, set values not back: {wrong}")
    assert not wrong
    p.set("BLOCK_TEST.xRun", False)
    until(p, "settled again", settled(45.25), 300)


def test_F_slow_blocks(p):
    """filter, PI and delay alone, with their real times and the cycles of hours in seconds: a memory in REAL would stand still"""
    p.set("BLOCK_TEST.xRun", False); time.sleep(0.1)
    p.set("BLOCK_TEST.xRun", True)
    p.wait("BLOCK_TEST.nCalls", lambda n: n >= 9000000, 60)
    a, b, y = (p.get(f"BLOCK_TEST.{n}.Y") for n in ("fbLag10", "fbLag1", "fbPI"))
    print(f"   filter of 900 s, 20 to 15.5, after 9 million calls: {a:.4f} (cycle 10 ms), {b:.4f} (1 ms); PI, TI 600 s, 1 ms, 2 million calls from 91.5 %: {y:.3f} %, right 96.5")
    d10, d1 = p.get("BLOCK_TEST.nDly10") * 0.01, p.get("BLOCK_TEST.nDly1") * 0.001
    print(f"   delay of 3600 s: came after {d10:.2f} s (cycle 10 ms), {d1:.3f} s (1 ms)")
    assert abs(a - 15.5) < 0.002 and abs(b - 15.5) < 0.002 and abs(y - 96.5) < 0.05 and abs(d10 - 3600) < 0.1 and abs(d1 - 3600) < 0.1


def test_7_enables(p):
    start(p)
    put(p, "DHW_ENABLE", False); put(p, "HEAT_ENABLE", False)
    until(p, "both off", lambda g: not g("P1_RUN") and not g("P2_RUN") and g("TV1") == 0 and g("TV2") == 0, 5)


def test_G_bad_sample(p):
    """PI alone, beside a twin without the bad sample: one call with a measurement 60 degrees off, then the output is back where the twin is. And a number written into the integral"""
    bad = []
    for err in 0.0, 10.0, -10.0:
        for jump in 60.0, -60.0:
            for at in 2, 1000:
                for k, v in ("rErr", err), ("rJump", jump), ("nJump", at), ("xGo", True):
                    p.c.write_by_name("PI_TEST." + k, v)
                p.wait("PI_TEST.xGo", False, 5); d, y = p.get("PI_TEST.rMax"), p.get("PI_TEST.rAt")
                print(f"   error {err:g}, one call {jump:g} off (output {y:.0f} %): largest difference afterwards {d:.3f} %")
                if d > 0.1 or y not in (0.0, 100.0):
                    bad.append((err, jump, at, d))
    start(p); y0 = {g: p.get(f"{g}.TV1") for g in PROGS}
    for x in 1.0e11, 4000.0, -300.0:
        for g in PROGS:
            p.c.write_by_name(f"{g}.fbPI1.rI", x)
        time.sleep(0.5); y = {g: p.get(f"{g}.TV1") for g in PROGS}; print(f"   {x:g} into the integral of TV1: {y}, before {y0}")
        bad += [(x, g) for g in PROGS if abs(y[g] - y0[g]) > 5]
    assert not bad, bad
