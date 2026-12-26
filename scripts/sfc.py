"""sfc.py - a sequential function chart from a plain JSON description, as PLCopenXML (tc6_0200).

    python3 sfc.py chart.json [--target plain|codesys|twincat] [-o out.xml]
    python3 sfc.py chart.json --check          only report what is wrong with the description

The same input always gives the same bytes. The JSON is described in README.md beside it, in a published skill in reference/sfc.md. Standard library only, Python 3.8+.

Targets:
  plain    the standard only: entry / main / exit become actions with the qualifiers P1 / N / P0 (refused by both tools)
  codesys  entry / main / exit as attributes of the step, declaration also as plain text, chart settings
  twincat  as codesys, without the chart settings
"""
import argparse
import json
import re
import sys

NS = "http://www.plcopen.org/xml/tc6_0200"
XHTML = "http://www.w3.org/1999/xhtml"
VENDOR = "http://www.3s-software.com/plcopenxml/"      # CODESYS and TwinCAT both write these names
A_NAME = "38391c6d-6d4a-42f8-8ee7-9f45e5adafa8"
A_INIT = "6844a48e-46c2-4cc8-a185-a478f3b99cc0"
A_ENTRY = "a6b08bd8-b696-47e3-9cbf-7408b61c9ff8"
A_MAIN = "700a583f-b4d4-43e4-8c14-629c7cd3bec8"
A_EXIT = "a2621e18-7de3-4ea6-ae6d-89e9e0b7befd"
A_PARALLEL = "23bdaa98-72ec-41f7-817b-9dede5697086"
A_QUALIFIER = "e174fc0d-80b0-4a9e-a530-ca239c249a50"

TARGETS = ("plain", "codesys", "twincat")
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
UNTIMED, TIMED = ("N", "S", "R", "P"), ("L", "D", "SD", "DS", "SL")
TOP = {"pou", "type", "vars", "steps", "body", "actions", "comment"}
STEP = {"name", "initial", "entry", "main", "exit", "actions", "comment"}
KINDS = ("step", "transition", "alternative", "parallel", "jump")
SECTIONS = {"VAR": "localVars", "VAR_INPUT": "inputVars", "VAR_OUTPUT": "outputVars", "VAR_IN_OUT": "inOutVars",
            "VAR_TEMP": "tempVars", "VAR_EXTERNAL": "externalVars"}
ELEMENTARY = "BOOL BYTE WORD DWORD LWORD SINT INT DINT LINT USINT UINT UDINT ULINT REAL LREAL TIME DATE DT TOD".split()
LONG_NAMES = {"DATE_AND_TIME": "DT", "TIME_OF_DAY": "TOD"}


class ChartError(Exception):
    """The description is wrong; the text lists every problem found, one per line."""


# ---- XML: a node is (tag, attributes, children or text) ---------------------------------------------------------------

def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def n(tag, attrs=None, *children):
    return (tag, attrs or {}, children)


def write(node, depth=0):
    tag, attrs, children = node
    head = tag + "".join(' %s="%s"' % (k, esc(v).replace('"', "&quot;")) for k, v in attrs.items())
    pad = "  " * depth
    if not children:
        return "%s<%s />\n" % (pad, head)
    if len(children) == 1 and isinstance(children[0], str):
        return "%s<%s>%s</%s>\n" % (pad, head, esc(children[0]), tag)
    return "%s<%s>\n%s%s</%s>\n" % (pad, head, "".join(write(c, depth + 1) for c in children), pad, tag)


def xhtml(text):
    return n("xhtml", {"xmlns": XHTML}, text) if text else n("xhtml", {"xmlns": XHTML})


def vendor(name, child):
    return n("data", {"name": VENDOR + name, "handleUnknown": "implementation"}, child)


# ---- the ST declaration -> <interface> --------------------------------------------------------------------------------

def strip_comments(st):
    """Comments and pragmas out, string literals kept."""
    out, i = [], 0
    while i < len(st):
        two = st[i:i + 2]
        if st[i] in "'\"":
            j = i + 1
            while j < len(st) and st[j] != st[i]:
                j += 2 if st[j] == "$" else 1
            out.append(st[i:j + 1])
            i = j + 1
        elif two == "//":
            j = st.find("\n", i)
            i = len(st) if j < 0 else j
        elif two == "(*" or st[i] == "{":
            end = "*)" if two == "(*" else "}"
            j = st.find(end, i)
            if j < 0:
                raise ChartError("vars: a comment or pragma is not closed")
            out.append(" ")
            i = j + len(end)
        else:
            out.append(st[i])
            i += 1
    return "".join(out)


def split_outside(text, sep):
    """Split at sep, but not inside brackets or string literals."""
    parts, depth, quote, cur, i = [], 0, "", "", 0
    while i < len(text):
        c = text[i]
        if quote:
            if c == "$":
                cur += text[i:i + 2]
                i += 2
                continue
            if c == quote:
                quote = ""
        elif c in "'\"":
            quote = c
        elif c in "([":
            depth += 1
        elif c in ")]":
            depth -= 1
        elif depth == 0 and text.startswith(sep, i):
            parts.append(cur)
            cur = ""
            i += len(sep)
            continue
        cur += c
        i += 1
    return parts + [cur]


def type_node(t):
    t = t.strip()
    up = LONG_NAMES.get(t.upper(), t.upper())
    if up in ELEMENTARY:
        return n(up)
    m = re.match(r"(W?STRING)\s*(?:[(\[]\s*(\d+)\s*[)\]])?\Z", t, re.I)
    if m:
        return n("wstring" if m.group(1).upper() == "WSTRING" else "string", {"length": m.group(2)} if m.group(2) else {})
    m = re.match(r"ARRAY\s*\[(.+?)\]\s*OF\s+(.+)\Z", t, re.I | re.S)
    if m:
        dims = []
        for d in m.group(1).split(","):
            lo, dots, hi = d.partition("..")
            if not dots:
                raise ChartError("vars: array range '%s' needs lower..upper" % d.strip())
            dims.append(n("dimension", {"lower": lo.strip(), "upper": hi.strip()}))
        return n("array", {}, *dims, n("baseType", {}, type_node(m.group(2))))
    m = re.match(r"POINTER\s+TO\s+(.+)\Z", t, re.I | re.S)
    if m:
        return n("pointer", {}, n("baseType", {}, type_node(m.group(1))))
    if re.match(r"[A-Za-z_][\w.]*\Z", t):
        return n("derived", {"name": t})
    raise ChartError("vars: type '%s' is not understood" % t)


def parse_vars(st):
    """[(section element, attributes, [(name, type node, start value or None)])]"""
    text, blocks, pos = strip_comments(st), [], 0
    block = re.compile(r"\s*(VAR(?:_[A-Z_]+)?)\b((?:\s+(?:CONSTANT|RETAIN|PERSISTENT)\b)*)(.*?)\bEND_VAR\b\s*;?", re.I | re.S)
    while text[pos:].strip():
        m = block.match(text, pos)
        if not m or m.group(1).upper() not in SECTIONS:
            raise ChartError("vars: expected VAR ... END_VAR blocks only (the PROGRAM or FUNCTION_BLOCK line is added), found '%s'"
                             % text[pos:].strip()[:40])
        pos, variables = m.end(), []
        for decl in split_outside(m.group(3), ";"):
            if not decl.strip():
                continue
            head, init = (split_outside(decl, ":=") + [None])[:2]
            names, colon, typ = head.partition(":")
            if not colon:
                raise ChartError("vars: '%s' has no type" % decl.strip())
            fb = re.match(r"\s*([A-Za-z_][\w.]*)\s*(\(.*\))\s*\Z", typ, re.S)      # inst : TON(PT := T#1S);
            if fb and fb.group(1).upper() not in ("STRING", "WSTRING"):
                typ, init = fb.group(1), fb.group(2)
            for name in names.split(","):
                if not IDENT.match(name.strip()):
                    raise ChartError("vars: '%s' is not a plain variable name (AT addresses are not supported)" % name.strip())
                variables.append((name.strip(), type_node(typ), init.strip() if init else None))
        flags = {w.lower(): "true" for w in m.group(2).split()}
        if variables:
            blocks.append((SECTIONS[m.group(1).upper()], flags, variables))
    return blocks


def interface(blocks, target, warnings):
    out = []
    for tag, flags, variables in blocks:
        nodes = []
        for name, typ, init in variables:
            kids = [n("type", {}, typ)]
            if init is not None:
                if init[0] in "([":
                    if target == "plain":
                        raise ChartError("vars: %s: only simple start values can be written with --target plain" % name)
                    warnings.append("%s: start value %s is only in the plain-text declaration" % (name, init))
                else:
                    kids.append(n("initialValue", {}, n("simpleValue", {"value": init})))
            nodes.append(n("variable", {"name": name}, *kids))
        out.append(n(tag, flags, *nodes))
    return n("interface", {}, *out)


# ---- checks -----------------------------------------------------------------------------------------------------------

def kind_of(e, where, errors):
    found = [k for k in KINDS if isinstance(e, dict) and k in e]
    if len(found) != 1 or len(e) != 1:
        errors.append("%s: each element has exactly one of %s, got %s" % (where, ", ".join(KINDS), json.dumps(e)[:60]))
        return None
    return found[0]


def check(d):
    """Raises ChartError with every problem of the description; returns the parsed declaration."""
    if not isinstance(d, dict):
        raise ChartError("the description must be a JSON object")
    errors, names = [], {}
    errors += ["unknown key '%s'" % k for k in d if k not in TOP]
    errors += ["'%s' is missing" % k for k in ("pou", "type", "steps", "body") if not d.get(k)]
    if errors:
        raise ChartError("\n".join(errors))
    if d["type"] not in ("program", "functionBlock"):
        errors.append("type: 'program' or 'functionBlock', not '%s'" % d["type"])

    def claim(name, what):
        if not isinstance(name, str) or not IDENT.match(name):
            errors.append("%s: '%s' is not a valid name" % (what, name))
        elif "__" in name and what != "generated action":
            errors.append("%s: '%s' has two '_' in a row, which the PLC compilers refuse" % (what, name))
        elif name.lower() in names:
            errors.append("%s '%s' has the same name as %s" % (what, name, names[name.lower()]))
        else:
            names[name.lower()] = what

    claim(d["pou"], "the POU")
    blocks = []
    try:
        blocks = parse_vars(d.get("vars", ""))
    except ChartError as e:
        errors.append(str(e))
    bools = set()
    for _, _, variables in blocks:
        for name, typ, _ in variables:
            claim(name, "variable")
            if typ[0] == "BOOL":
                bools.add(name.lower())
    actions = {}
    for a in d.get("actions", []):
        claim(a.get("name"), "action")
        errors += ["action %s: unknown key '%s'" % (a.get("name"), k) for k in a if k not in ("name", "st", "comment")]
        if not isinstance(a.get("st"), str):
            errors.append("action %s: 'st' is missing" % a.get("name"))
        actions[str(a.get("name")).lower()] = a
    steps, used_actions = {}, set()
    for s in d["steps"]:
        name = s.get("name")
        claim(name, "step")
        if str(name).endswith("_"):
            errors.append("step '%s': a step name must not end in '_', its actions would be called '%s_entry'" % (name, name))
        steps[str(name).lower()] = s
        errors += ["step %s: unknown key '%s'" % (name, k) for k in s if k not in STEP]
        for phase in ("entry", "main", "exit"):
            if s.get(phase):
                claim("%s_%s" % (name, phase), "generated action")
        for a in s.get("actions", []):
            q, at, ref = a.get("qualifier", "N"), "step %s, action %s" % (name, a.get("name")), str(a.get("name")).lower()
            errors += ["%s: unknown key '%s'" % (at, k) for k in a if k not in ("name", "qualifier", "time")]
            if ref not in actions and ref not in bools:
                errors.append("%s: neither in 'actions' nor a BOOL variable" % at)
            used_actions.add(ref)
            if q in ("P1", "P0"):
                errors.append("%s: %s does not exist in CODESYS; use the step's '%s'" % (at, q, "entry" if q == "P1" else "exit"))
            elif q in TIMED and not a.get("time"):
                errors.append("%s: qualifier %s needs 'time', e.g. T#5s" % (at, q))
            elif q in UNTIMED and a.get("time"):
                errors.append("%s: qualifier %s takes no 'time'" % (at, q))
            elif q not in UNTIMED + TIMED:
                errors.append("%s: unknown qualifier '%s'" % (at, q))
    errors += ["action %s is not used by any step" % a.get("name") for k, a in actions.items() if k not in used_actions]
    if sum(1 for s in steps.values() if s.get("initial")) > 1:
        errors.append("more than one step is 'initial'")

    placed, jumps = {}, []

    def walk(seq, state, where, legs):
        """state: what stands before; returns what the sequence ends with: step, transition or jump."""
        if not isinstance(seq, list) or not seq:
            errors.append("%s: must be a list with at least one element" % where)
            return "jump"
        for i, e in enumerate(seq):
            at = "%s[%d]" % (where, i)
            kind = kind_of(e, at, errors)
            if kind is None:
                return "jump"
            if state == "jump":
                errors.append("%s: nothing can follow a jump" % at)
                return "jump"
            if kind == "step":
                key = str(e["step"]).lower()
                if state in ("step", "alternative leg"):
                    errors.append("%s: step %s must follow a transition" % (at, e["step"]))
                if key in placed:
                    errors.append("%s: step %s is placed twice (use a jump)" % (at, e["step"]))
                if key not in steps:
                    errors.append("%s: step %s is not in 'steps'" % (at, e["step"]))
                placed[key] = legs
                state = "step"
            elif kind == "transition":
                if not isinstance(e["transition"], str) or not e["transition"].strip():
                    errors.append("%s: the transition has no condition" % at)
                if state not in ("step", "alternative leg"):
                    errors.append("%s: a transition must follow a step" % at)
                state = "transition"
            elif kind == "jump":
                if state != "transition":
                    errors.append("%s: a jump must follow a transition" % at)
                jumps.append((str(e["jump"]), at, legs))
                state = "jump"
            else:
                before, first = ("step", "alternative leg") if kind == "alternative" else ("transition", "parallel leg")
                if state != before:
                    errors.append("%s: '%s' must follow a %s" % (at, kind, before))
                if not isinstance(e[kind], list) or len(e[kind]) < 2:
                    errors.append("%s: '%s' needs at least two legs" % (at, kind))
                    return "jump"
                ends = [walk(leg, first, "%s.%s[%d]" % (at, kind, k), legs + ((at, k),) if kind == "parallel" else legs)
                        for k, leg in enumerate(e[kind])]
                for k, end in enumerate(ends):
                    if kind == "parallel" and end != "step":
                        errors.append("%s.parallel[%d]: a parallel leg ends with a step" % (at, k))
                    if kind == "alternative" and end == "step":
                        errors.append("%s.alternative[%d]: an alternative leg ends with a transition or a jump" % (at, k))
                state = "step" if kind == "parallel" else "jump" if all(x == "jump" for x in ends) else "transition"
        return state

    if not isinstance(d["body"], list) or not isinstance(d["body"][0], dict) or "step" not in d["body"][0]:
        errors.append("body: must be a list that starts with a step")
    elif walk(d["body"], "start", "body", ()) != "jump":
        errors.append("body: must end with a jump")
    for target, at, legs in jumps:
        if target.lower() not in placed:
            errors.append("%s: jump to '%s', which is not a step of the chart" % (at, target))
        elif placed[target.lower()] != legs:
            errors.append("%s: jump to '%s' goes into or out of a parallel leg" % (at, target))
    errors += ["step %s is not placed in 'body'" % s.get("name") for k, s in steps.items() if k not in placed]
    if errors:
        raise ChartError("\n".join(errors))
    return blocks


# ---- the chart --------------------------------------------------------------------------------------------------------

class Chart:
    def __init__(self, d, target):
        self.vendor = target != "plain"
        self.steps = {s["name"].lower(): s for s in d["steps"]}
        self.initial = next((s["name"].lower() for s in d["steps"] if s.get("initial")), d["body"][0]["step"].lower())
        self.next_id, self.nodes = 0, []
        self.actions = [(a["name"], a["st"]) for a in d.get("actions", [])]

    def id(self):
        self.next_id += 1
        return self.next_id - 1

    def emit(self, tag, attrs, *children):
        self.nodes.append(n(tag, attrs, n("position", {"x": 0, "y": 0}), *children))

    def attributes(self, *pairs):
        """The vendor's element attributes; nothing with --target plain."""
        if not self.vendor:
            return []
        items = [n("attribute", {"guid": g}, v) for g, v in pairs]
        return [n("addData", {}, vendor("sfc/element", n("attributes", {"xmlns": ""}, *items)))]

    @staticmethod
    def pin(source, named):
        """An input connected to one source; a transition and a convergence name the source's output."""
        attrs = {"refLocalId": source}
        if named:
            attrs["formalParameter"] = "sfc"
        return n("connectionPointIn", {}, n("connection", attrs))

    def step(self, name, source):
        s, me = self.steps[name.lower()], self.id()
        initial = name.lower() == self.initial
        blocks, attrs = [], [(A_NAME, s["name"]), (A_INIT, "TRUE" if initial else "FALSE")]
        for phase, guid, qualifier in (("entry", A_ENTRY, "P1"), ("main", A_MAIN, "N"), ("exit", A_EXIT, "P0")):
            if s.get(phase):
                action = "%s_%s" % (s["name"], phase)
                self.actions.append((action, s[phase]))
                if self.vendor:
                    attrs.append((guid, action))
                else:
                    blocks.append((action, qualifier, None))
        blocks += [(a["name"], a.get("qualifier", "N"), a.get("time")) for a in s.get("actions", [])]
        head = {"localId": me}
        if initial:
            head["initialStep"] = "true"
        head["name"] = s["name"]
        self.emit("step", head,
                  self.pin(source, False) if source is not None else n("connectionPointIn"),
                  n("connectionPointOut", {"formalParameter": "sfc"}),
                  *([n("connectionPointOutAction", {"formalParameter": "x"})] if blocks else []), *self.attributes(*attrs))
        if blocks:
            nodes = []
            for action, qualifier, time in blocks:
                head = {"localId": self.id(), "qualifier": qualifier}
                if time:
                    head["duration"] = time
                nodes.append(n("action", head, n("relPosition", {"x": 0, "y": 0}), n("reference", {"name": action}),
                               n("connectionPointOut"),
                               *self.attributes((A_NAME, action), (A_QUALIFIER, "%s %s" % (qualifier, time) if time else qualifier))))
            self.emit("actionBlock", {"localId": self.id()}, self.pin(me, False), *nodes)
        return me

    def transition(self, condition, source):
        cond = self.id()
        self.emit("inVariable", {"localId": cond}, n("connectionPointOut"), n("expression", {}, condition))
        me = self.id()
        self.emit("transition", {"localId": me}, self.pin(source, True), n("condition", {}, self.pin(cond, False)),
                  *self.attributes((A_NAME, condition)))
        return me

    def jump(self, target, source):
        me, name = self.id(), self.steps[target.lower()]["name"]
        self.emit("jumpStep", {"localId": me, "targetName": name}, self.pin(source, False), *self.attributes((A_NAME, name)))
        return me

    def branch(self, legs, parallel, source):
        tag, me = "simultaneous" if parallel else "selection", self.id()
        self.emit(tag + "Divergence", {"localId": me}, self.pin(source, False),
                  *[n("connectionPointOut", {"formalParameter": "sfc"}) for _ in legs],
                  *self.attributes((A_PARALLEL, "TRUE" if parallel else "FALSE")))
        ends = [self.sequence(leg, me) for leg in legs]
        # A leg that ends in a jump is connected here too: the tools export it so, and an import loses the leg otherwise.
        me = self.id()
        self.emit(tag + "Convergence", {"localId": me}, *[self.pin(e, True) for e in ends], n("connectionPointOut"))
        return me

    def sequence(self, seq, source):
        for e in seq:
            if "step" in e:
                source = self.step(e["step"], source)
            elif "transition" in e:
                source = self.transition(e["transition"], source)
            elif "jump" in e:
                source = self.jump(e["jump"], source)
            else:
                source = self.branch(e.get("parallel") or e["alternative"], "parallel" in e, source)
        return source


def convert(d, target="plain", warnings=None):
    """The PLCopenXML text of a description; raises ChartError."""
    warnings = [] if warnings is None else warnings
    if target not in TARGETS:
        raise ChartError("target: one of %s" % ", ".join(TARGETS))
    blocks = check(d)
    chart = Chart(d, target)
    chart.sequence(d["body"], None)
    if target == "plain" and any(st.get("entry") or st.get("exit") for st in d["steps"]):
        warnings.append("target plain writes entry and exit as P1 and P0, which TwinCAT and CODESYS refuse: use their own targets")
    pou = [interface(blocks, target, warnings)]
    if chart.actions:
        pou.append(n("actions", {}, *[n("action", {"name": a}, n("body", {}, n("ST", {}, xhtml(st)))) for a, st in chart.actions]))
    pou.append(n("body", {}, n("SFC", {}, *chart.nodes)))
    if chart.vendor:
        head = "%s %s\n" % ("PROGRAM" if d["type"] == "program" else "FUNCTION_BLOCK", d["pou"])
        data = [vendor("interfaceasplaintext", n("InterfaceAsPlainText", {}, xhtml(head + d.get("vars", "").strip() + "\n")))]
        if target == "codesys":
            settings = (("LibTitle", "IecSfc"), ("LibCompany", "System"), ("LibVersion", "4.4.0.0"), ("LibNamespace", "IecSfc"),
                        ("CalcActiveTransOnly", "false"), ("UseDefaults", "false"))
            data.insert(0, vendor("sfcsettings", n("SFCSettings", {}, *[n(k, {}, v) for k, v in settings])))
        pou.append(n("addData", {}, *data))
    stamp = "2000-01-01T00:00:00"                         # fixed: the same input gives the same file
    scaling = [n(k, {}, n("scaling", {"x": 1, "y": 1})) for k in ("fbd", "ld", "sfc")]
    project = n("project", {"xmlns": NS},
                n("fileHeader", {"companyName": "", "productName": "sfc.py", "productVersion": "1", "creationDateTime": stamp}),
                n("contentHeader", {"name": d["pou"], "modificationDateTime": stamp}, n("coordinateInfo", {}, *scaling)),
                n("types", {}, n("dataTypes"), n("pous", {}, n("pou", {"name": d["pou"], "pouType": d["type"]}, *pou))),
                n("instances", {}, n("configurations")))
    return '<?xml version="1.0" encoding="utf-8"?>\n' + write(project)


def main():
    ap = argparse.ArgumentParser(description="SFC from JSON as PLCopenXML")
    ap.add_argument("json")
    ap.add_argument("--target", choices=TARGETS, default="plain")
    ap.add_argument("-o", "--output", help="output file (default: standard output)")
    ap.add_argument("--check", action="store_true", help="check only")
    a = ap.parse_args()
    warnings = []
    try:
        with open(a.json, encoding="utf-8") as f:
            xml = convert(json.load(f), a.target, warnings)
    except (ChartError, ValueError) as e:
        sys.exit("%s:\n%s" % (a.json, e))
    for w in warnings:
        print("warning: " + w, file=sys.stderr)
    if a.check:
        print("ok")
    elif a.output:
        with open(a.output, "w", encoding="utf-8", newline="\n") as f:
            f.write(xml)
    else:
        sys.stdout.write(xml)


if __name__ == "__main__":
    main()
