#!/usr/bin/env python3
"""results.py <output of tc.sh test>: the records of the tests -> results/<test>.json, the rest to the screen"""
import json
import re
import sys
from pathlib import Path

out = Path(__file__).parent / "results"
for line in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines():
    m = re.match(r"@(\w+) (\{.*)", line)
    if not m:
        print(line)
        continue
    r = json.loads(m.group(2))
    (out / f"{m.group(1)}.json").write_text(json.dumps(r, indent=1) + "\n")
