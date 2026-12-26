"""netw.py - function block diagrams and ladder networks from a plain JSON description, as PLCopenXML (tc6_0200).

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
"""
import argparse
import json
import re
import sys

from sfc import NS, ChartError, IDENT, interface, n, parse_vars, vendor, write, xhtml

TARGETS = ("codesys", "twincat")
TOP = {"pou", "type", "lang", "vars", "networks", "comment"}
VARIABLE = re.compile(r"[A-Za-z_]\w*(?:\[[^\]]+\])?(?:\.[A-Za-z_]\w*(?:\[[^\]]+\])?)*\Z")
LITERAL = re.compile(r"(?:[+-]?\d[\d_]*(?:\.\d+)?(?:[eE][+-]?\d+)?|TRUE|FALSE|[A-Za-z_]\w*#[\w.+:-]+|'[^']*')\Z", re.I)
NARY = {"AND", "OR", "XOR", "ADD", "MUL", "MAX", "MIN"}
COUNT = {"NOT": 1, "SUB": 2, "DIV": 2, "MOD": 2, "GT": 2, "GE": 2, "LT": 2, "LE": 2, "EQ": 2, "NE": 2, "SEL": 3, "LIMIT": 3, "MOVE": 1,
         "ABS": 1, "SQRT": 1}


def check(d):
    """Raises ChartError with every problem of the description; returns the parsed declaration and {variable: type}."""
    if not isinstance(d, dict):
        raise ChartError("the description must be a JSON object")
    errors = ["unknown key '%s'" % k for k in d if k not in TOP] + ["'%s' is missing" % k for k in ("pou", "type", "lang", "networks") if not d.get(k)]
    if errors:
        raise ChartError("\n".join(errors))
    if d["type"] not in ("program", "functionBlock"):
        errors.append("type: 'program' or 'functionBlock', not '%s'" % d["type"])
    if d["lang"] not in ("fbd", "ld"):
        errors.append("lang: 'fbd' or 'ld', not '%s'" % d["lang"])
    if not isinstance(d["pou"], str) or not IDENT.match(d["pou"]):
        errors.append("pou: '%s' is not a valid name" % d["pou"])
    blocks, types = [], {}
    try:
        blocks = parse_vars(d.get("vars", ""))
    except ChartError as e:
        errors.append(str(e))
    for _, _, variables in blocks:
        for name, typ, _ in variables:
            if name.lower() in types:
                errors.append("vars: %s is declared twice" % name)
            types[name.lower()] = typ[1].get("name") if typ[0] == "derived" else typ[0]

    def variable(v, at):
        if not isinstance(v, str) or not VARIABLE.match(v):
            errors.append("%s: '%s' is not a variable" % (at, v))
        elif re.split(r"[.\[]", v)[0].lower() not in types and "." not in v:
            errors.append("%s: %s is not declared" % (at, v))

    def expr(e, at):
        if isinstance(e, str):
            if not LITERAL.match(e):
                variable(e[1:] if e.startswith("!") else e, at)
        elif isinstance(e, list) and e and isinstance(e[0], str) and IDENT.match(e[0]):
            op, k = e[0].upper(), len(e) - 1
            if op in COUNT and k != COUNT[op] or op in NARY and k < 2 or not k:
                errors.append("%s: %s has %d inputs" % (at, op, k))
            for i, x in enumerate(e[1:]):
                expr(x, "%s.%s[%d]" % (at, op, i + 1))
        elif isinstance(e, dict):
            call(e, at, True)
        else:
            errors.append("%s: not an expression: %s" % (at, json.dumps(e)[:60]))

    def call(c, at, taken):
        if not isinstance(c, dict):
            errors.append("%s: a call is an object with 'fb'" % at)
            return
        errors.extend("%s: unknown key '%s'" % (at, k) for k in c if k not in ("fb", "in", "out", "take"))
        fb = c.get("fb")
        if not isinstance(fb, str) or fb.lower() not in types:
            errors.append("%s: instance %s is not declared" % (at, fb))
        if taken != ("take" in c):
            errors.append("%s: %s" % (at, "'take' names the output that goes on" if taken else "'take' has no use in a 'call'"))
        for name, x in c.get("in", {}).items():
            expr(x, "%s.%s.%s" % (at, fb, name))
        for name, v in c.get("out", {}).items():
            variable(v, "%s.%s.%s" % (at, fb, name))
            if name == c.get("take"):
                errors.append("%s: output %s is taken and in 'out'" % (at, name))

    if not isinstance(d["networks"], list):
        errors.append("networks: must be a list")
        raise ChartError("\n".join(errors))
    for i, w in enumerate(d["networks"]):
        at = "networks[%d]" % i
        if not isinstance(w, dict):
            errors.append("%s: must be an object" % at)
            continue
        errors += ["%s: unknown key '%s'" % (at, k) for k in w if k not in ("title", "comment", "to", "from", "call")]
        if "call" in w and ("to" in w or "from" in w) or "call" not in w and not ("to" in w and "from" in w):
            errors.append("%s: either 'to' and 'from', or 'call'" % at)
            continue
        if "call" in w:
            call(w["call"], at, False)
        else:
            for v in w["to"] if isinstance(w["to"], list) else [w["to"]]:
                variable(v, at)
            expr(w["from"], at)
    if errors:
        raise ChartError("\n".join(errors))
    return blocks, types


class Sheet:
    """One body. A source is a list of (element id, output name or None)."""

    def __init__(self, d, types):
        self.ld, self.types, self.nodes, self.late, self.last = d["lang"] == "ld", types, [], [], -1
        if self.ld:
            self.rail = [(self.id(), None)]
            self.emit("leftPowerRail", {"localId": 0}, n("connectionPointOut", {"formalParameter": "none"}))
        for i, w in enumerate(d["networks"]):
            self.network(w, i + 1)
        if self.ld:
            self.emit("rightPowerRail", {"localId": 2147483647}, n("connectionPointIn"))

    def id(self):
        self.last += 1
        return self.last

    def emit(self, tag, attrs, *children):
        self.nodes.append(n(tag, attrs, n("position", {"x": 0, "y": 0}), *children))

    def extra(self, me, text, name, child):
        return n("vendorElement", {"localId": me}, n("position", {"x": 0, "y": 0}), n("alternativeText", {}, xhtml(text)), n("addData", {}, vendor(name, child)))

    @staticmethod
    def pin(src):
        return n("connectionPointIn", {}, *[n("connection", {"refLocalId": i, "formalParameter": o} if o else {"refLocalId": i}) for i, o in src])

    # ---- values
    def box(self, name, inputs, outputs, kind, instance=None):
        """inputs: [(pin, expression)], outputs: [(pin, variable or None)]; returns the element id"""
        pins = []
        for pin, e in inputs:
            neg = isinstance(e, str) and e.startswith("!")
            pins.append(n("variable", {"formalParameter": pin, "negated": "true"} if neg else {"formalParameter": pin}, self.pin(self.value(e[1:] if neg else e))))
        me = self.id()
        outs = [n("variable", {"formalParameter": o}, n("connectionPointOut", {}, *([n("expression", {}, v)] if v else []))) for o, v in outputs]
        head = {"localId": me, "typeName": name}
        if instance:
            head["instanceName"] = instance
        self.emit("block", head, n("inputVariables", {}, *pins), n("inOutVariables"), n("outputVariables", {}, *outs),
                  n("addData", {}, vendor("fbdcalltype", n("CallType", {"xmlns": ""}, kind)), vendor("inputparamtypes", n("InputParamTypes", {"xmlns": ""})),
                    vendor("outputparamtypes", n("OutputParamTypes", {"xmlns": ""}))))
        return me

    def call(self, c):
        outs = ([(c["take"], None)] if "take" in c else []) + list(c.get("out", {}).items())
        return self.box(self.types[c["fb"].lower()], list(c.get("in", {}).items()), outs, "functionblock", c["fb"])

    def value(self, e):
        """any expression as the input of a box or an assignment"""
        if isinstance(e, str):
            me = self.id()
            self.emit("inVariable", {"localId": me}, n("connectionPointOut"), n("expression", {}, e))
            return [(me, None)]
        if isinstance(e, dict):
            return [(self.call(e), e["take"])]
        if self.ld and self.rung(e):
            return self.contacts(e, self.rail)
        op = e[0].upper()
        kind = "operator" if op in NARY or op in COUNT else "function"
        return [(self.box(op if kind == "operator" else e[0], [("In%d" % (i + 1), x) for i, x in enumerate(e[1:])], [("Out1", None)], kind), "Out1")]

    # ---- ladder
    def contact(self, e):
        return isinstance(e, str) and not LITERAL.match(e)

    def rung(self, e, first=True):
        """can this be drawn as contacts? first: at the start of a rung, where a group or a box may stand"""
        if self.contact(e):
            return True
        if isinstance(e, dict) or not isinstance(e, list):
            return False
        op, xs = e[0].upper(), e[1:]
        if op == "AND":
            return all(self.contact(x) for x in xs[1:]) and (self.contact(xs[0]) or first)
        return op == "OR" and first and all(self.rung(x, False) for x in xs)

    def contacts(self, e, src):
        if self.contact(e):
            me, neg = self.id(), e.startswith("!")
            self.emit("contact", {"localId": me, "negated": "true"} if neg else {"localId": me}, self.pin(src), n("connectionPointOut"), n("variable", {}, e.lstrip("!")))
            return [(me, None)]
        op, xs = e[0].upper(), e[1:]
        if op == "AND":
            src = self.contacts(xs[0], src) if self.rung(xs[0]) else self.value(xs[0])
            for x in xs[1:]:
                src = self.contacts(x, src)
            return src
        me = self.id()
        ends = [self.contacts(x, src) for x in xs]
        branch = n("ParallelBranch", {"mode": "sce", "xmlns": ""}, n("BranchInput", {}, self.pin(src)), n("BranchTrees", {}, *[n("Tree", {}, self.pin(x)) for x in ends]))
        self.late.append(self.extra(me, "ParallelBranch", "ldparallelbranch", branch))
        return [x for end in ends for x in end]

    # ---- one network
    def network(self, w, number):
        if not self.ld:
            self.last = number * 10000000000 - 1
        if not self.ld and number == 1:                   # once a sheet: at a later network it becomes a faulty network
            attribute = n("attribute", {"name": "BoxInputFlagsSupported", "value": "true"})
            self.nodes.append(self.extra(self.id(), "FBD Implementation Attributes", "fbd/implementationattributes", n("fbdattributes", {"xmlns": ""}, attribute)))
        self.emit("comment", {"localId": self.id(), "height": 0, "width": 0}, n("content", {}, xhtml(w.get("comment", ""))))
        self.nodes.append(self.extra(self.id(), w.get("title", ""), "fbdelementtype", n("ElementType", {"xmlns": ""}, "networktitle")))
        if "call" in w:
            self.call(w["call"])
        else:
            e, to = w["from"], w["to"] if isinstance(w["to"], list) else [w["to"]]
            coil = self.ld and all(self.types.get(v.lower()) == "BOOL" for v in to)
            if coil and self.rung(e):
                src = self.contacts(e, self.rail)
            elif isinstance(e, str) and e.startswith("!"):
                src = self.value(["NOT", e[1:]])
            else:
                src = self.value(e)
            for v in to:
                tail = n("variable" if coil else "expression", {}, v)
                self.emit("coil" if coil else "outVariable", {"localId": self.id()}, self.pin(src), *([n("connectionPointOut")] if coil else []), tail)
        self.nodes += self.late
        self.late = []


def convert(d, target="twincat", warnings=None):
    """The PLCopenXML text of a description; raises ChartError."""
    if target not in TARGETS:
        raise ChartError("target: one of %s" % ", ".join(TARGETS))
    blocks, types = check(d)
    head = "%s %s\n" % ("PROGRAM" if d["type"] == "program" else "FUNCTION_BLOCK", d["pou"])
    pou = [interface(blocks, target, [] if warnings is None else warnings), n("body", {}, n(d["lang"].upper(), {}, *Sheet(d, types).nodes)),
           n("addData", {}, vendor("interfaceasplaintext", n("InterfaceAsPlainText", {}, xhtml(head + d.get("vars", "").strip() + "\n"))))]
    stamp = "2000-01-01T00:00:00"                         # fixed: the same input gives the same file
    scaling = [n(k, {}, n("scaling", {"x": 1, "y": 1})) for k in ("fbd", "ld", "sfc")]
    return '<?xml version="1.0" encoding="utf-8"?>\n' + write(
        n("project", {"xmlns": NS},
          n("fileHeader", {"companyName": "", "productName": "netw.py", "productVersion": "1", "creationDateTime": stamp}),
          n("contentHeader", {"name": d["pou"], "modificationDateTime": stamp}, n("coordinateInfo", {}, *scaling)),
          n("types", {}, n("dataTypes"), n("pous", {}, n("pou", {"name": d["pou"], "pouType": d["type"]}, *pou))),
          n("instances", {}, n("configurations"))))


def main():
    ap = argparse.ArgumentParser(description="FBD and ladder networks from JSON as PLCopenXML")
    ap.add_argument("json")
    ap.add_argument("--target", choices=TARGETS, default="twincat")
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
