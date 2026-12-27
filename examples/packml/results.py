#!/usr/bin/env python3
"""results.py <output of tc.sh test>: the records of the tests -> results/<test>.json, the rest to the screen, with the program they were made with.
results.py <output> before: nothing is written; every check of every record to the screen, one a line: for a run of new tests on the blocks before a repair"""
import json
import re
import sys
from pathlib import Path

out = Path(__file__).parent / "results"
before = sys.argv[2:] == ["before"]
rows = Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()
recs = [json.loads(m.group(2)) for m in (re.match(r"@(\w+) (\{.*)", x) for x in rows) if m]
print("program:", ", ".join(sorted({r["program"] for r in recs})) or "?")
if before:
    for r in recs:
        print(f"\n{r['test']} {'passes' if r['pass'] else 'FAILS'}, {r['when']}: {r['what']}")
        for c in r["checks"]:
            print(f"  {'ok  ' if c['ok'] else 'FAIL'} {c['check']} | expected: {c['expected']} | got: {json.dumps(c['got'])}")
else:
    for r in recs:
        (out / f"{r['test']}.json").write_text(json.dumps(r, indent=1) + "\n")
    print("\n".join(x for x in rows if not re.match(r"@\w+ \{", x)))
