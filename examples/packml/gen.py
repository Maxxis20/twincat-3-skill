#!/usr/bin/env python3
"""gen.py: machines.json, line.json, products.json -> src/05_data.st (the numbers as constants) and src/50_line.st (from gen/50_line.st: a line that
starts with //@m is written once for each machine, # is its id, $ its number, @ the condition "the machine before it is Complete").
A new machine = one entry in machines.json and its conveyor in line.json, then run this again. allowed() reads the transitions of the chart, so that
the buttons of the page follow the chart."""
import hashlib
import json
import re
from pathlib import Path

HERE = Path(__file__).parent
MACH = json.loads((HERE / "machines.json").read_text())["machines"]
LINE = json.loads((HERE / "line.json").read_text())
PROD = json.loads((HERE / "products.json").read_text())
KIND = {"fill": 1, "cap": 2, "label": 3, "pack": 4}
STATE = {"Clearing": 1, "Stopped": 2, "Starting": 3, "Idle": 4, "Suspended": 5, "Execute": 6, "Stopping": 7, "Aborting": 8, "Aborted": 9, "Holding": 10,
         "Held": 11, "Unholding": 12, "Suspending": 13, "Unsuspending": 14, "Resetting": 15, "Completing": 16, "Complete": 17}
COMMAND = {"xReset": 1, "xStart": 2, "xStop": 3, "xHold": 4, "xUnhold": 5, "xSuspend": 6, "xUnsuspend": 7, "xAbort": 8, "xClear": 9}


def check():
    bad = []
    caps = {b["id"]: b["cap"] for b in LINE["buffers"]}
    ids = [m["id"] for m in MACH]
    if not 1 <= len(MACH) <= 8 or len(set(ids)) != len(ids):
        bad.append("1 to 8 machines, each id once")
    for i, m in enumerate(MACH):
        w = m["id"]
        if not re.fullmatch(r"[A-Z][A-Z0-9]*(_[A-Z0-9]+)*", w) or len(w) > 12:
            bad.append(f"{w}: an id has capitals, digits and single _, at most 12 characters")
        if m["kind"] not in KIND:
            bad.append(f"{w}: kind {m['kind']}")
        if m["buf_in"] not in caps:
            bad.append(f"{w}: no conveyor {m['buf_in']} in line.json")
        want = MACH[i + 1]["buf_in"] if i + 1 < len(MACH) else None
        if m["buf_out"] != want:
            bad.append(f"{w}: buf_out is {m['buf_out']}, the infeed of the next machine is {want}")
        if (m["kind"] == "pack") != (i + 1 == len(MACH)):
            bad.append(f"{w}: the last machine, and only that, packs")
        if not (m["wip"] >= 0 and m["mtbf_min"] > 0 and m["mttr_min"] > 0 and 0 <= m["p_reject"] < 1 and 0 < m["seed"] < 2147483647):
            bad.append(f"{w}: wip, mtbf_min, mttr_min, p_reject or seed makes no sense")
        fastest = max(p["rate"] for p in PROD["products"]) * m["speed_factor"]
        if not 0 < fastest <= 600:
            bad.append(f"{w}: {fastest:.0f} bottles/min; at most 600, one in a pass of 0.1 s")
    if sorted(m["buf_in"] for m in MACH) != sorted(caps) or min(caps.values()) < 20:
        bad.append("each conveyor belongs to one machine and holds 20 bottles or more")
    if [m["kind"] for m in MACH].count("fill") != 1 or MACH[0]["kind"] != "fill":
        bad.append("one filler, and it is the first machine")
    if LINE["count_at"] not in ids:
        bad.append(f"count_at: no machine {LINE['count_at']}")
    if set(LINE["acting_s"]) != {"Clearing", "Starting", "Stopping", "Aborting", "Holding", "Unholding", "Suspending", "Unsuspending", "Resetting", "Completing"}:
        bad.append("acting_s: the ten acting states")
    if not 4 <= LINE["acting_more_s"] <= 60:
        bad.append("acting_more_s: 4 to 60; a drive without feedback needs 3 s to say so")
    for i, p in enumerate(PROD["products"], 1):
        r = PROD["valves"] * 60 / (p["fill_s"] + PROD["handling_s"])
        if p["id"] != i or abs(r - p["rate"]) > 1 or p["case"] < 1:
            bad.append(f"product {p['name']}: id {i} expected; the filler makes {r:.0f} bottles/min, not {p['rate']}; a case has 1 bottle or more")
    if bad:
        raise SystemExit("\n".join(bad))


def allowed():
    """{state: {commands}} from the transitions of seq_packml.json"""
    out = {n: set() for n in STATE.values()}

    def walk(items, state):
        for it in items:
            if "step" in it:
                state = STATE[it["step"]]
            elif "transition" in it:
                if it["transition"] in COMMAND:
                    out[state].add(COMMAND[it["transition"]])
            elif "alternative" in it:
                for leg in it["alternative"]:
                    walk(leg, state)
    walk(json.loads((HERE / "src" / "seq_packml.json").read_text())["body"], None)
    return out


def source():
    """which sources a program was made of, for the test records: the hand-written files here and those of the device library"""
    def sha(files):
        return hashlib.sha256(b"".join(f.read_bytes() for f in files)).hexdigest()[:12]
    own = [HERE / f for f in ("machines.json", "line.json", "products.json")] + sorted((HERE / "gen").glob("*.st"))
    own += sorted(f for f in (HERE / "src").iterdir() if f.suffix in (".st", ".json") and f.name not in ("05_data.st", "50_line.st"))
    return f"packml {sha(own)}, DevLib {sha(sorted((HERE.parent / 'devlib' / 'lib').glob('*.st')))}"


def data():
    n, caps = len(MACH), {b["id"]: b["cap"] for b in LINE["buffers"]}
    act = [round(LINE["acting_s"].get(name, 0) * 10) for name, _ in sorted(STATE.items(), key=lambda s: s[1])]
    mask = [sum(1 << c for c in allowed()[s]) for s in range(1, 18)]
    ids = [m["id"] for m in MACH]
    out = ["// Generated by gen.py from machines.json, line.json and products.json: do not edit.", "// GVL CFG", "VAR_GLOBAL CONSTANT",
           f"    Source : STRING(80) := '{source()}'; // checksums of the sources: every test record names them",
           f"    nMach : INT := {n};", f"    nProd : INT := {len(PROD['products'])};", f"    kFill : INT := {[m['kind'] for m in MACH].index('fill') + 1};",
           f"    kCount : INT := {ids.index(LINE['count_at']) + 1}; // the machine whose output is the output of the line",
           f"    Reel : DINT := {LINE['reel']};", f"    SrcFactor : REAL := {float(LINE['source_factor'])};", f"    FmtPass : DINT := {round(LINE['format_min'] * 600)};",
           f"    aAct : ARRAY[1..17] OF DINT := [{', '.join(map(str, act))}]; // passes that an acting state lasts at least",
           f"    ActLim : DINT := {round(LINE['acting_more_s'] * 10)}; // passes that it may last longer",
           f"    aAllow : ARRAY[1..17] OF WORD := [{', '.join(map(str, mask))}]; // bit c: the chart takes command c in this state"]
    rows = [f"        (Name := '{m['id']}', Kind := {KIND[m['kind']]}, Factor := {float(m['speed_factor'])}, Wip := {m['wip']}, Cap := {caps[m['buf_in']]}, Mtbf := {float(m['mtbf_min'])}, "
            f"Mttr := {float(m['mttr_min'])}, pRej := {float(m['p_reject'])}, Seed := {m['seed']})" for m in MACH]
    out += [f"    aMach : ARRAY[1..{n}] OF ST_MachCfg := [", ",\n".join(rows) + "];"]
    rows = [f"        (Name := '{p['name']}', Fill := {float(p['fill_s'])}, Rate := {float(p['rate'])}, CaseSize := {p['case']})" for p in PROD["products"]]
    out += [f"    aProd : ARRAY[1..{len(rows)}] OF ST_Product := [", ",\n".join(rows) + "];", "END_VAR", ""]
    (HERE / "src" / "05_data.st").write_text("\n".join(out))


def line():
    out, block = ["// Generated by gen.py from gen/50_line.st and machines.json: do not edit."], []

    def flush():
        for k, m in enumerate(MACH, 1):
            prev = "TRUE" if k == 1 else f"aDone[{k - 1}]"
            out.extend(b.replace("#", m["id"]).replace("$", str(k)).replace("@", prev) for b in block)
        block.clear()
    for text in (HERE / "gen" / "50_line.st").read_text().splitlines():
        if text.startswith("//@m "):
            block.append(text[5:])
        else:
            flush()
            out.append(text.replace("$LAST$", MACH[-1]["id"]))
    (HERE / "src" / "50_line.st").write_text("\n".join(out) + "\n")


if __name__ == "__main__":
    check()
    data()
    line()
    print(f"src/05_data.st, src/50_line.st: {len(MACH)} machines, {len(PROD['products'])} products")
