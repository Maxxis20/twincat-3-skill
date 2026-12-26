# FBD and ladder as JSON, the input of `scripts/netw.py`

```
netw.py - function block diagrams and ladder networks from a plain JSON description, as PLCopenXML (tc6_0200).

    python3 netw.py networks.json [--target codesys|twincat] [-o out.xml]
    python3 netw.py networks.json --check      only report what is wrong with the description

  {"pou": "PROG_LD", "type": "program", "lang": "ld", "vars": "VAR ... END_VAR",
   "networks": [
     {"title": "Motor", "to": "xMotor", "from": ["AND", ["OR", "xStart", "xMotor"], "!xStop"]},
     {"title": "Delay", "to": "xLate", "from": {"fb": "tonDelay", "take": "Q", "in": {"IN": "xMotor", "PT": "T#1S"}, "out": {"ET": "tEt"}}},
     {"title": "Plant", "call": {"fb": "fbPlant", "in": {"X": "rX"}, "out": {"Y": "rY"}}}]}

Expressions: "x" a variable or literal; "!x" negated; ["GT", a, b] an operator or function box, nested as needed; {"fb": instance, "in": {input: expression},
"out": {output: variable}, "take": the output that goes on}. "to": a variable, or a list of them. lang: "fbd" or "ld".
In ladder AND and OR of variables become contacts in series and in parallel, a BOOL target becomes a coil, everything else a box. The type
of a target is taken from vars: a BOOL inside a structure (stOut.xRun) or in a global list is not found there and gets a box; for a coil declare a plain BOOL. A
parallel group or a box can only be the FIRST member of a series: a contact in front of one is reported to compile and then not
to open in the editor. An AND or OR that cannot be drawn so becomes a box.
The same input always gives the same bytes. Needs sfc.py beside it. Standard library only, Python 3.8+.
```
