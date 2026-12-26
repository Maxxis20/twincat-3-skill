#!/usr/bin/env python3
"""check_src.py <folder> : look at .TcPOU / .TcGVL / .TcDUT files before the XAE Shell gets them. The shell is reported
to take a broken file without an error message, and the build may still pass: such files are refused here."""
import collections
import pathlib
import re
import sys
import xml.etree.ElementTree as ET

GUID = re.compile(r"\{[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\}$")
ROOT = {".tcpou": "POU", ".tcgvl": "GVL", ".tcdut": "DUT"}
MEMBER = ("Method", "Action", "Property", "Transition")
# operators of the instruction list are reserved in ST too; as a variable each gives dozens of follow-on errors in the build
RESERVED = set("S R ST STN LD LDN AT LT LE GT GE EQ NE ADD SUB MUL DIV MOD AND OR XOR NOT JMP JMPC CAL CALC RET RETC".split())
# so are the standard functions: a block instance named Log gave 347 errors
RESERVED |= set("ABS SQRT LN LOG EXP EXPT SIN COS TAN ASIN ACOS ATAN SEL MUX MIN MAX LIMIT MOVE TRUNC SHL SHR ROL ROR SIZEOF ADR ANY".split())
RESERVED |= set("FINAL ABSTRACT PUBLIC PRIVATE PROTECTED INTERNAL".split())   # and the access words: a variable Final gave 28 errors
# and the names of types: a variable DT (DATE_AND_TIME) gave 7 errors
RESERVED |= set("DT TOD DATE TIME LTIME DATE_AND_TIME TIME_OF_DAY BOOL BYTE WORD DWORD LWORD SINT USINT INT UINT DINT UDINT LINT ULINT REAL LREAL STRING WSTRING".split())
DECLARED = re.compile(r"^\s*(\w+(?:\s*,\s*\w+)*)\s*(?:AT\s*%\S+\s*)?:(?!=)", re.M)


def check(folder):
    """(number of files, list of faults)"""
    bad, ids, names, n = [], collections.defaultdict(list), collections.defaultdict(list), 0
    for f in sorted(pathlib.Path(folder).iterdir()):
        tag = ROOT.get(f.suffix.lower())
        if not tag:
            continue
        n += 1
        try:
            r = ET.fromstring(f.read_bytes())
        except ET.ParseError as e:
            bad.append(f"{f.name}: not well-formed: {e}")
            continue
        o = r.find(tag)
        if r.tag != "TcPlcObject" or o is None:
            bad.append(f"{f.name}: no <{tag}> in <TcPlcObject>")
            continue
        if o.get("Name") != f.stem:
            bad.append(f"{f.name}: the object inside is named {o.get('Name')}")
        names[f.stem.lower()].append(f.name)
        if not (o.findtext("Declaration") or "").strip():
            bad.append(f"{f.name}: empty declaration")
        for d in o.iter("Declaration"):
            text = re.sub(r"\(\*.*?\*\)|//[^\n]*|'[^'\n]*'", "", d.text or "", flags=re.S)
            bad += [f"{f.name}: '{w}' is a reserved word, not a name" for g in DECLARED.findall(text) for w in re.split(r"\s*,\s*", g) if w.upper() in RESERVED]
        bad += [f"{f.name}: '{c.get('Name')}' is a reserved word, not a name" for c in o if c.tag in MEMBER and (c.get("Name") or "").upper() in RESERVED]
        for x in [o] + [c for c in o.iter() if c.tag in MEMBER + ("Get", "Set", "Folder")]:
            g = x.get("Id", "")
            if not GUID.match(g):
                bad.append(f"{f.name}: {x.tag} {x.get('Name')}: bad Id {g!r}")
            ids[g.lower()].append(f"{f.name}:{x.get('Name')}")
        kids = collections.Counter((c.get("Name") or "").lower() for c in o if c.tag in MEMBER)
        bad += [f"{f.name}: {c} members named {k}" for k, c in kids.items() if c > 1]
    bad += [f"Id {g} used by {', '.join(w)}" for g, w in ids.items() if len(w) > 1]
    bad += [f"one name, several files: {', '.join(w)}" for w in names.values() if len(w) > 1]
    if not n:
        bad.append("no .TcPOU, .TcGVL or .TcDUT file")
    return n, bad


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    count, faults = check(sys.argv[1])
    if faults:
        print("\n".join(faults))
        raise SystemExit(f"check_src: {len(faults)} fault(s) in {count} files")
    print(f"check_src: {count} files ok")
