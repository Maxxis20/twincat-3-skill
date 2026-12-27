#!/usr/bin/env python3
"""results.py <output of tc.sh test>: the records of the tests -> results/<test>.json (one line for each point of a trace), the rest to the screen"""
import json
import re
import sys
from pathlib import Path

out = Path(__file__).parent / "results"
if sys.argv[2:] == ["before"]:  # nothing is written; every check to the screen, one a line: for a run of new tests on the blocks before a repair
    recs = [json.loads(m.group(2)) for m in (re.match(r"@(\w+) (\{.*)", x) for x in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()) if m]
    print("program:", ", ".join(sorted({r["program"] for r in recs})))
    for r in recs:
        print(f"\n{r['test']} {'passes' if r['pass'] else 'FAILS'}, {r['when']}: {r['what']}")
        for c in r["checks"]:
            print(f"  {'ok  ' if c['ok'] else 'FAIL'} {c['check']} | expected: {c['expected']} | got: {json.dumps(c['got'])}")
    sys.exit()
for line in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines():
    m = re.match(r"@(\w+) (\{.*)", line)
    if not m:
        print(line)
        continue
    r = json.loads(m.group(2))
    text = json.dumps(r, indent=1)
    text = re.sub(r"\[\s+(-?[\d.e-]+),\s+(-?[\d.e-]+),\s+(-?[\d.e-]+),\s+(-?[\d.e-]+)\s+\]", r"[\1, \2, \3, \4]", text)
    (out / f"{m.group(1)}.json").write_text(text + "\n")
