#!/usr/bin/env python3
"""results.py <output of tc.sh test>: the records of devlib_tests.py -> results/<lane>_<test>.json, the rest to the screen.
The first line of the output (runtime, date) and the library go into every record; the library stands in the program as MAIN.sLib, see gen.py"""
import json
import re
import sys
from pathlib import Path

out = Path(__file__).parent / "results"
text = Path(sys.argv[1]).read_text(encoding="utf-8")
run = next((x[2:] for x in text.splitlines() if x.startswith("# ")), "")
library = ""
rows = []
for line in text.splitlines():
    m = re.match(r"@(\w+) (\{.*)", line)
    if not m:
        rows.append(line)
        continue
    r = json.loads(m.group(2))
    library = r["library"]
    s = r["samples"]
    r["samples"] = s[::max(1, len(s) // 60)]                 # enough for a curve
    (out / f"{m.group(1)}.json").write_text(json.dumps({"run": run, **r}, indent=1) + "\n")
if library:
    rows.insert(1, "# " + library)
print("\n".join(rows))
