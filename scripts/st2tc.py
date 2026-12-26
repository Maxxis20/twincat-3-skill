#!/usr/bin/env python3
"""st2tc.py <file.st> <out folder> : one IEC text file -> .TcPOU / .TcGVL / .TcDUT files for TwinCAT 3.

A source file holds any number of
  PROGRAM | FUNCTION_BLOCK | FUNCTION name ... END_PROGRAM | END_FUNCTION_BLOCK | END_FUNCTION
      inside, after the body:  METHOD ... END_METHOD   and   ACTION name: ... END_ACTION
  TYPE name : ... END_TYPE        (one type per TYPE block)
  VAR_GLOBAL ... END_VAR          (one block per list, named by a line  // GVL name  above it)
These keywords stand at the start of a line. Pragmas and comments directly above an object belong to it.
Ids are made from the names, so the same source gives the same file."""
import pathlib
import re
import sys
import uuid

NS = uuid.UUID("6f2b1f0e-6f0a-4c39-9d56-0d8a3f6d2c11")
NAME = r"[A-Za-z_]\w*"
MOD = r"(?:(?:PUBLIC|PRIVATE|PROTECTED|INTERNAL|FINAL|ABSTRACT)\s+)*"
START = re.compile(r"(PROGRAM|FUNCTION_BLOCK|FUNCTION|TYPE|VAR_GLOBAL)\b", re.I)
END = {"PROGRAM": "END_PROGRAM", "FUNCTION_BLOCK": "END_FUNCTION_BLOCK", "FUNCTION": "END_FUNCTION",
       "TYPE": "END_TYPE", "VAR_GLOBAL": "END_VAR"}
GVLNAME = re.compile(rf"\s*//\s*GVL\s+({NAME})\s*$", re.I)


def gid(*parts):
    return "{%s}" % uuid.uuid5(NS, "/".join(parts).lower())


def cdata(s):
    return "<![CDATA[" + s.replace("]]>", "]]]]><![CDATA[>") + "]]>"


def mask(text):
    """The text with comments and strings blanked, same length: keywords are looked for here."""
    out, i, n = list(text), 0, len(text)
    while i < n:
        two = text[i:i + 2]
        line = text.count("\n", 0, i) + 1
        if two == "//":
            j = text.find("\n", i)
            j = n if j < 0 else j
        elif two in ("(*", "/*"):
            close, depth, j = ("*)" if two == "(*" else "*/"), 1, i + 2
            while depth and j < n:
                if text[j:j + 2] == two:
                    depth, j = depth + 1, j + 2
                elif text[j:j + 2] == close:
                    depth, j = depth - 1, j + 2
                else:
                    j += 1
            if depth:
                raise SystemExit(f"st2tc: line {line}: comment without an end")
        elif text[i] in "'\"":
            j = i + 1
            while j < n and text[j] not in (text[i], "\n"):
                j += 2 if text[j] == "$" else 1
            if j >= n or text[j] == "\n":
                raise SystemExit(f"st2tc: line {line}: string without an end")
            j += 1
        else:
            i += 1
            continue
        for k in range(i, min(j, n)):
            if out[k] != "\n":
                out[k] = " "
        i = j
    return "".join(out)


def split_body(lines, mlines, where):
    """Declaration = up to the last END_VAR before the first statement; the rest is the body."""
    end, invar = 0, False
    for k, m in enumerate(mlines[1:], 1):
        w = m.strip()
        if not invar and re.match(r"VAR(_\w+)?\b", w, re.I):
            invar = True
        elif not invar and w and not w.startswith("{"):
            break
        if invar and re.search(r"\bEND_VAR\b", w, re.I):
            invar, end = False, k
    if invar:
        raise SystemExit(f"st2tc: {where}: VAR without END_VAR")
    return "\n".join(lines[:end + 1]).rstrip(), "\n".join(lines[end + 1:]).strip("\n").rstrip()


def impl(st, pad):
    return f"{pad}<Implementation>\n{pad}  <ST>{cdata(st)}</ST>\n{pad}</Implementation>\n"


def convert(text, src):
    """{file name: XML text} of all objects in the source."""
    text = text.lstrip("\ufeff").replace("\r\n", "\n")
    lines, ml = text.split("\n"), mask(text).split("\n")
    out, i, lead = {}, 0, 0

    def err(k, msg):
        raise SystemExit(f"st2tc: {src}:{k + 1}: {msg}")

    def find_end(a, b, word):
        for k in range(a, b):
            if re.match(word + r"\b", ml[k].strip(), re.I):
                return k
        return err(a, f"no {word}")

    while i < len(lines):
        m = START.match(ml[i])
        if not m:
            if ml[i].strip() and not ml[i].lstrip().startswith("{"):
                err(i, "text outside an object: " + lines[i].strip()[:60])
            if not lines[i].strip():
                lead = i + 1
            i += 1
            continue
        kw = m.group(1).upper()
        j = find_end(i, len(lines), END[kw])
        head = lines[lead:i]
        if kw == "VAR_GLOBAL":
            names = [x.group(1) for x in map(GVLNAME.match, head) if x]
            if len(names) != 1:
                err(i, "VAR_GLOBAL needs one line  // GVL name  directly above it")
            nm, ext, tag = names[0], ".TcGVL", "GVL"
            decl, rest = "\n".join([h for h in head if not GVLNAME.match(h)] + lines[i:j + 1]), ""
        elif kw == "TYPE":
            x = re.match(rf"TYPE\s+{MOD}({NAME})\b", " ".join(ml[i:j + 1]), re.I)
            if not x:
                err(i, "TYPE without a name")
            nm, ext, tag = x.group(1), ".TcDUT", "DUT"
            decl, rest = "\n".join(head + lines[i:j + 1]), ""
        else:
            x = re.match(rf"{kw}\s+{MOD}({NAME})", ml[i], re.I)
            if not x:
                err(i, f"{kw} without a name")
            nm, ext, tag = x.group(1), ".TcPOU", "POU"
            a, first, kids, seen = i + 1, j, "", set()
            while a < j:
                y = re.match(r"(METHOD|ACTION)\b", ml[a], re.I)
                if not y:
                    if first < j and ml[a].strip():
                        err(a, "statements after the first METHOD or ACTION")
                    a += 1
                    continue
                k2 = y.group(1).upper()
                b = find_end(a, j, "END_" + k2)
                z = re.match(rf"{k2}\s+{MOD}({NAME})", ml[a], re.I)
                if not z:
                    err(a, f"{k2} without a name")
                kn = z.group(1)
                if kn.lower() in seen:          # two methods of one name are reported to crash the shell
                    err(a, f"{kn} is there twice")
                seen.add(kn.lower())
                first = min(first, a)
                if k2 == "ACTION":
                    d, st = "", "\n".join(lines[a + 1:b]).strip("\n").rstrip()
                else:
                    d, st = split_body(lines[a:b], ml[a:b], f"{src}: {kn}")
                t2 = k2.capitalize()
                kids += f'    <{t2} Name="{kn}" Id="{gid("pou", nm, kn)}">\n'
                if d:
                    kids += f"      <Declaration>{cdata(d)}</Declaration>\n"
                kids += impl(st, "      ") + f"    </{t2}>\n"
                a = b + 1
            d, st = split_body(lines[i:first], ml[i:first], f"{src}: {nm}")
            decl, rest = "\n".join(head + [d]), impl(st, "    ") + kids
        fn = nm + ext
        if fn.lower() in (o.lower() for o in out):
            err(i, f"{nm} is there twice")
        special = ' SpecialFunc="None"' if tag == "POU" else ""
        out[fn] = ('<?xml version="1.0" encoding="utf-8"?>\n<TcPlcObject Version="1.1.0.1">\n'
                   f'  <{tag} Name="{nm}" Id="{gid(tag, nm)}"{special}>\n'
                   f"    <Declaration>{cdata(decl)}</Declaration>\n{rest}  </{tag}>\n</TcPlcObject>\n")
        i = lead = j + 1
    if not out:
        raise SystemExit(f"st2tc: {src}: no object found")
    return out


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    s, o = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
    o.mkdir(parents=True, exist_ok=True)
    for fn, x in convert(s.read_text(encoding="utf-8"), s.name).items():
        if (o / fn).exists():
            raise SystemExit(f"st2tc: {fn} is already in {o}: the same name in two sources?")
        (o / fn).write_bytes(b"\xef\xbb\xbf" + x.replace("\n", "\r\n").encode())
        print(fn)
