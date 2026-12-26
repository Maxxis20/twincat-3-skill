"""The operator pages of the demo plant: tc.sh hmi page.py <AMS NetId>
Desktop.view = style 1, high performance: grey, colour only for what is not normal. Style2.view = style 2, traditional.
One faceplate for each type and style, a user control; every device of the type uses it with its own block as parameter Dev."""
import json
import sys
from pathlib import Path

from hmi_page import Control, Page

D = json.loads((Path(__file__).parent / "devices.json").read_text())
DEV = {d["tag"]: d for d in D["devices"] if not d.get("test")}
KIND = {"LibMotor": "FpMotor", "LibValve": "FpValve", "LibAnalog": "FpAnalog", "LibPid": "FpPid"}
RED, AMBER, YELLOW, BLUE = "#d0021b", "#e8820c", "#f2d024", "#2f6fd0"
INK, GREY, WHITE, CLEAR = "#22272d", "#5d666f", "#ffffff", "rgba(0,0,0,0)"
STYLE = {1: dict(bg="#dadddf", card="#e9ebec", pipe="#9aa1a8", on="#4a5058", off="#f4f5f6", ilk=None, water="#8b98a5", half="#b3b9bf", line="#4a5058"),
         2: dict(bg="#eef2f5", card="#ffffff", pipe="#6f8aa3", on="#2e9e4f", off="#b9c1c8", ilk=AMBER, water="#4f9ede", half="#8fd0a3", line=INK)}
FX, FY, FW, FH = 1130, 62, 460, 690                         # the place of the faceplates
MARK = {"LibMotor": [("M", "{%s.Mode} == 1", YELLOW), ("L", "{%s.Mode} == 3", YELLOW), ("I", "{%s.IlkAct}", AMBER), ("S", "{%s.Sim}", BLUE), ("MNT", "{%s.MaintDue}", BLUE)],
        "LibValve": [("M", "{%s.Mode} == 1", YELLOW), ("I", "{%s.IlkAct}", AMBER), ("S", "{%s.Sim}", BLUE)],
        "LibAnalog": [("S", "{%s.Sim}", BLUE), ("A", "{%s.Supp}", YELLOW)],
        "LibPid": [("M", "{%s.Mode} == 1", YELLOW), ("C", "{%s.Mode} == 3", GREY), ("T", "{%s.Trk}", GREY), ("I", "{%s.Forced}", AMBER), ("S", "{%s.Sim}", BLUE)]}
MODES = {"LibMotor": ["Off", "Manual", "Auto", "Local"], "LibValve": ["", "Manual", "Auto"], "LibPid": ["", "Manual", "Auto", "Cascade"]}


def pick(sym, texts):
    """an expression: text number {sym} of the list"""
    e = "''"
    for i, t in reversed(list(enumerate(texts))):
        e = f"({{{sym}}} == {i} ? '{t}' : {e})"
    return e


def markers(p, st, typ, dev, x, y):
    """letter boxes, a fixed place for each; style 1 draws them grey unless the state is not normal"""
    for i, (t, when, color) in enumerate(MARK[typ]):
        fill = color if st == 2 or color in (AMBER, BLUE) else WHITE
        w = 34 if t == "MNT" else 20
        p.rect(x + i * 23, y, w, 18, fill, INK, 1, radius=2, when=when % dev)
        p.text(x + i * 23, y, w, 18, t, size=12, bold=True, align="Center", color=WHITE if fill in (BLUE, GREY) else INK, when=when % dev)


def ring(p, dev, x, y, w, h, flash):
    """not acknowledged: a frame, thin and thick in turn, so it is there at every moment"""
    p.rect(x, y, w, h, CLEAR, RED, 1, radius=6, when=f"{{{dev}.Unack}} && !{{{flash}}}")
    p.rect(x, y, w, h, CLEAR, RED, 3, radius=6, when=f"{{{dev}.Unack}} && {{{flash}}}")


# ------------------------------------------------------------------------------------------------------------- faceplates
class Face:
    def __init__(self, st, typ, tabs):
        self.st, self.typ, self.c = st, typ, STYLE[st]
        par = {"Dev": "symbol", "Flash": "bool", "Tag": "text", "Desc": "text"}
        if typ in ("LibMotor", "LibValve"):
            self.ilk = [f"SafIlk{i}" for i in range(1, 5)] + [f"PrcIlk{i}" for i in range(1, 5)] + [f"Perm{i}" for i in range(1, 5)] if typ == "LibMotor" else [f"Ilk{i}" for i in range(1, 5)]
            par |= {f"T{k}": "text" for k in self.ilk}
        self.p = p = Control(f"{KIND[typ]}{st}", FW, FH, par, self.c["card"])
        p.rect(0, 0, FW, FH, self.c["card"], self.c["line"], 1, radius=6)
        p.text(14, 8, 90, 32, "={@Tag}", size=24, bold=True)
        p.text(110, 10, 300, 28, "={@Desc}", size=14, color=GREY)
        p.button(FW - 42, 8, 32, 30, "X", "~Sel", "", id="bClose")
        markers(p, st, typ, "@Dev", 14, 46)
        p.rect(180, 45, 120, 20, RED, radius=3, when="{@Dev.Unack}")
        p.text(180, 45, 120, 20, "Not acknowledged", size=12, align="Center", color=WHITE, when="{@Dev.Unack}")
        p.rect(310, 45, 136, 20, AMBER, radius=3, when="{@Dev.ParLim}")
        p.text(310, 45, 136, 20, "Parameter limited", size=12, align="Center", when="{@Dev.ParLim}")
        for i, t in enumerate(tabs):
            p.rect(12 + i * 110, 74, 106, 32, self.c["line"], when=f"{{~Tab}} == {i + 1}")
            p.button(14 + i * 110, 76, 102, 26, t, "~Tab", i + 1, size=13, id=f"Tab{i + 1}")

    def tab(self, n):
        return self.p.group(0, 112, FW, FH - 160, when=f"{{~Tab}} == {n}", id=f"Pane{n}")

    def head(self, y, t):
        self.p.text(16, y, 420, 24, t, size=15, bold=True)

    def show(self, y, label, expr, id=None, size=16):
        self.p.text(16, y, 210, 26, label, size=14, color=GREY)
        self.p.text(226, y, 218, 26, expr, size=size, bold=True, id=id)

    def edit(self, y, label, pin, lo, hi, digits=1, unit=""):
        self.p.text(16, y, 250, 30, label, size=14)
        self.p.number(270, y, 110, 30, f"@Dev.{pin}", lo, hi, digits, size=15, id=f"In{pin}")
        self.p.text(388, y, 60, 30, unit, size=13, color=GREY)

    def state(self, y, rows, when_ok="Healthy"):
        """the state in words on a coloured bar: (when, text expression, colour), the first that is true"""
        no = "true"
        for when, text, color in rows + [("true", f"'{when_ok}'", self.c["off"])]:
            w = f"{no} && ({when})"
            self.p.rect(14, y, FW - 28, 34, color, self.c["line"], 1, radius=4, when=w)
            self.p.text(14, y, FW - 28, 34, "=" + text, size=17, bold=True, align="Center", color=WHITE if color in (RED, self.c["on"]) else INK, when=w)
            no += f" && !({when})"

    def buttons(self, y, items):
        w = (FW - 28 - 8 * (len(items) - 1)) / len(items)
        for i, (t, pin, v) in enumerate(items):
            self.p.button(14 + i * (w + 8), y, w, 40, t, f"@Dev.{pin}", v, id=f"Bt{pin}{v if pin == 'OpMode' else ''}")

    def modes(self, y, names):
        self.head(y, "Mode")
        w = (FW - 28 - 8 * (len(names) - 1)) / len(names)
        for i, (n, t) in enumerate(names):
            self.p.rect(14 + i * (w + 8) - 3, y + 25, w + 6, 46, self.c["line"], radius=4, when=f"{{@Dev.OpMode}} == {n}")
        self.buttons(y + 28, [(t, "OpMode", n) for n, t in names])

    def ilks(self, title, y, pins, first):
        self.head(y, title)
        for i, k in enumerate(pins):
            yy, ok = y + 26 + i * 27, f"{{@Dev.{k}}}"
            self.p.two(self.p.rect, 16, yy + 3, 18, 18, when=ok, on=self.c["on"] if self.st == 2 else self.c["off"], off=RED if first else AMBER, stroke=self.c["line"], line=1)
            self.p.text(42, yy, 290, 24, f"={{@T{k}}} != '' ? {{@T{k}}} : '-'", size=14)
            if first is not None:
                self.p.text(334, yy, 110, 24, "FIRST CAUSE", size=13, bold=True, color=RED, when=f"{{@Dev.FirstOut}} == {first + i}")

    def end(self):
        self.p.button(14, FH - 46, 140, 36, "Reset", "@Dev.OpReset", True, id="bReset")
        self.p.button(162, FH - 46, 140, 36, "Acknowledge", "@Dev.OpAck", True, id="bAck")
        self.p.button(310, FH - 46, 136, 36, "Simulation", "@Dev.Sim", "=!{@Dev.Sim}", id="bSim")
        self.p.save()


def motor(st):
    f = Face(st, "LibMotor", ["Operation", "Interlocks", "Alarms", "Maintenance"])
    fault = pick("@Dev.FaultCode", ["", "No feedback after start", "Feedback after stop", "Feedback lost", "Overload relay"])
    with f.tab(1):
        f.state(4, [("{@Dev.Tripped}", "'TRIPPED, first cause ' + ({@Dev.FirstOut} || '-')", RED), ("{@Dev.Fault}", "'FAULT: ' + " + fault, RED), ("{@Dev.IlkAct}", "'Interlocked, first cause ' + ({@Dev.FirstOut} || '-')", AMBER),
                    ("{@Dev.Running}", "'Running'", f.c["on"])], "Stopped")
        f.modes(48, [(0, "Off"), (1, "Manual"), (2, "Auto")])
        f.head(132, "Manual"); f.buttons(160, [("Start", "OpStart", True), ("Stop", "OpStop", True)])
        f.show(220, "Mode in force", "=" + pick("@Dev.Mode", MODES["LibMotor"]), "vMode")
        f.show(248, "Run command", "={@Dev.RunCmd} ? 'on' : 'off'"); f.show(276, "Running feedback", "={@Dev.Running} ? 'on' : 'off'", "Fb")
        f.show(304, "Start limit", "={@Dev.StartInh} ? 'reached, wait ' + {@Dev.StartWait}.toFixed(0) + ' s' : {@Dev.MaxStarts} == 0 || {@Dev.StartWin} >= 1e9 ? 'switched off' : 'not reached'", "Wait")
    with f.tab(2):
        f.ilks("Safety interlocks (trip, reset needed)", 0, f.ilk[:4], 1); f.ilks("Process interlocks", 140, f.ilk[4:8], 5); f.ilks("Start permissives", 280, f.ilk[8:], None)
    with f.tab(3):
        f.head(0, "Supervision"); f.edit(28, "Feedback time at start and stop", "FbTime", 0.5, 60, 1, "s"); f.edit(64, "Feedback lost while running", "FbLoss", 0.2, 60, 1, "s")
        f.head(110, "Start limit"); f.edit(138, "Starts in the window (0 = no limit)", "MaxStarts", 0, 32, 0); f.edit(174, "Window", "StartWin", 1, 86400, 0, "s")
        f.show(220, "Fault", "=" + fault + " || 'none'"); f.show(248, "Trip", "={@Dev.Tripped} ? 'latched' : 'none'")
    with f.tab(4):
        f.head(0, "Counters"); f.show(28, "Run hours, total", "={@Dev.RunHrs}.toFixed(2) + ' h'"); f.show(56, "Starts, total", "={@Dev.Starts}")
        f.show(84, "Run hours since service", "={@Dev.RunHrsSvc}.toFixed(2) + ' h'", "HrsSvc"); f.show(112, "Starts since service", "={@Dev.StartsSvc}")
        f.show(140, "Maintenance", "={@Dev.MaintDue} ? 'DUE' : 'not due'", "Due")
        f.head(184, "Service interval, whichever comes first (0 = not watched)"); f.edit(212, "Run hours", "MaintHrs", 0, 100000, 0, "h"); f.edit(248, "Starts", "MaintStarts", 0, 1000000, 0)
        f.buttons(300, [("Service done", "OpSvcDone", True)])
    f.end()


def valve(st):
    f = Face(st, "LibValve", ["Operation", "Interlocks", "Alarms", "Parameters"])
    fault = pick("@Dev.FaultCode", ["", "Did not open", "Did not close", "Both limit switches", "Left its end position"])
    with f.tab(1):
        f.state(4, [("{@Dev.Fault}", "'FAULT: ' + " + fault, RED), ("{@Dev.IlkAct}", "'Interlocked, first cause ' + ({@Dev.FirstOut} || '-')", AMBER), ("{@Dev.Opened}", "'Open'", f.c["on"]), ("{@Dev.Travel}", "'Travelling'", f.c["half"])], "Closed")
        f.modes(48, [(1, "Manual"), (2, "Auto")])
        f.head(132, "Manual"); f.buttons(160, [("Open", "OpOpen", True), ("Close", "OpClose", True)])
        f.show(220, "Commanded position", "={@Dev.OpenCmd} ? 'open' : 'closed'"); f.show(248, "Open limit switch", "={@Dev.ZSO} ? 'on' : 'off'")
        f.show(276, "Closed limit switch", "={@Dev.ZSC} ? 'on' : 'off'"); f.show(304, "Solenoid", "={@Dev.Out} ? 'energised' : 'off'")
    with f.tab(2):
        f.ilks("Interlocks to the fail position", 0, f.ilk, 1)
    with f.tab(3):
        f.show(4, "Fault", "=" + fault + " || 'none'"); f.show(32, "Fault code", "={@Dev.FaultCode}")
    with f.tab(4):
        f.edit(4, "Travel time supervision", "TravTime", 0.5, 600, 1, "s"); f.show(44, "Fail position", "={@Dev.FailPos} ? 'open' : 'closed'")
    f.end()


def analog(st):
    f = Face(st, "LibAnalog", ["Operation", "Signal", "Limits", "Trend"])
    with f.tab(1):
        f.state(4, [("{@Dev.Bad}", "'BAD SIGNAL'", RED), ("{@Dev.HH}", "'High-high'", RED), ("{@Dev.LL}", "'Low-low'", RED), ("{@Dev.H}", "'High'", AMBER), ("{@Dev.L}", "'Low'", AMBER)], "Normal")
        f.p.text(16, 56, 428, 60, "={@Dev.Pv}.toFixed(1) + ' ' + {@Dev.Unit}", size=40, bold=True, align="Center", id="vPv")
        f.show(140, "Raw signal", "={@Dev.Raw}.toFixed(2) + ' mA'"); f.show(168, "Before the filter", "={@Dev.PvMeas}.toFixed(1)")
        f.show(196, "Quality", "={@Dev.Bad} ? 'bad' : 'good'"); f.edit(240, "Value in simulation", "SimVal", -1000, 1000, 1)
    with f.tab(2):
        for i, (t, k, lo, hi, n, u) in enumerate((("Raw at 0 %", "RawLo", 0, 20, 1, "mA"), ("Raw at 100 %", "RawHi", 0, 20, 1, "mA"), ("Value at 0 %", "EuLo", -10000, 10000, 1, ""), ("Value at 100 %", "EuHi", -10000, 10000, 1, ""),
                                                  ("Bad below", "BadLo", 0, 20, 1, "mA"), ("Bad above", "BadHi", 0, 25, 1, "mA"), ("Bad delay", "BadDly", 0, 60, 1, "s"), ("Filter time", "FiltT", 0, 600, 1, "s"),
                                                  ("On bad: 0 hold, 1 substitute", "SubstMode", 0, 1, 0, ""), ("Substitute value", "SubstVal", -10000, 10000, 1, ""))):
            f.edit(2 + i * 36, t, k, lo, hi, n, u)
    with f.tab(3):
        for i, (t, k, on) in enumerate((("High-high", "LimHH", "HH"), ("High", "LimH", "H"), ("Low", "LimL", "L"), ("Low-low", "LimLL", "LL"))):
            f.p.rect(4, 4 + i * 36, 8, 26, RED if len(on) > 1 else AMBER, when=f"{{@Dev.{on}}}"); f.edit(2 + i * 36, t, k, -10000, 10000, 1)
        f.edit(150, "Hysteresis", "Hyst", 0, 1000, 1); f.edit(186, "Delay of high and low", "DlyHL", 0, 3600, 1, "s"); f.edit(222, "Delay of HH and LL", "DlyHHLL", 0, 3600, 1, "s")
        f.show(268, "Alarms of this signal", "={@Dev.Supp} ? 'SUPPRESSED' : 'in use'"); f.p.button(14, 300, 212, 40, "Suppress on / off", "@Dev.Supp", "=!{@Dev.Supp}", id="Supp")
    f.end()


def pid(st):
    f = Face(st, "LibPid", ["Operation", "Tuning", "Limits", "Trend"])
    with f.tab(1):
        f.state(4, [("{@Dev.Forced}", "'FORCED: bad measurement'", RED), ("{@Dev.Trk}", "'Tracking'", f.c["half"]), ("{@Dev.AlmDev}", "'Deviation'", AMBER), ("{@Dev.AtLim}", "'Output at its limit'", f.c["half"])], "Normal")
        f.modes(48, [(1, "Manual"), (2, "Auto"), (3, "Cascade")])
        for i, (t, pin, color) in enumerate((("Measured", "PvUsed", BLUE), ("Set value", "Sp", GREY), ("Output", "Out", f.c["on"]))):
            y = 136 + i * 34
            f.p.text(16, y, 90, 26, t, size=14, color=GREY); f.p.text(106, y, 90, 26, f"={{@Dev.{pin}}}.toFixed(1) + ' %'", size=18, bold=True, id=f"v{pin}")
            f.p.rect(206, y + 5, 236, 16, WHITE, GREY, 1); f.p.rect(207, y + 6, f"=Math.max(0, Math.min(234, {{@Dev.{pin}}} * 2.34))", 14, color)
        f.edit(250, "Set value (Auto)", "OpSp", 0, 100, 1, "%"); f.edit(288, "Output (Manual)", "OpOut", 0, 100, 1, "%")
        f.show(330, "Error", "={@Dev.Err}.toFixed(1) + ' % of span'")
    with f.tab(2):
        for i, (t, k, lo, hi, n, u) in enumerate((("Gain Kp", "Kp", 0, 100, 2, ""), ("Integral time (0 = none)", "Ti", 0, 10000, 0, "s"), ("Derivative time", "Td", 0, 1000, 1, "s"), ("Set value ramp (0 = none)", "SpRate", 0, 1000, 1, "%/min"))):
            f.edit(2 + i * 36, t, k, lo, hi, n, u)
        f.show(150, "Direction", "={@Dev.Dir} ? 'direct (opens when PV is high)' : 'reverse'", size=13)
    with f.tab(3):
        for i, (t, k, lo, hi, n, u) in enumerate((("Set value, lowest", "SpLo", -1000, 1000, 1, "%"), ("Set value, highest", "SpHi", -1000, 1000, 1, "%"), ("Output, lowest", "OutLo", 0, 100, 1, "%"), ("Output, highest", "OutHi", 0, 100, 1, "%"),
                                                  ("On bad: 0 hold, 1 safe output", "BadAct", 0, 1, 0, ""), ("Safe output", "SafeOut", 0, 100, 1, "%"), ("Deviation alarm", "DevLim", 0, 100, 1, "%"), ("Deviation delay", "DevDly", 0, 3600, 0, "s"))):
            f.edit(2 + i * 36, t, k, lo, hi, n, u)
    f.end()


# --------------------------------------------------------------------------------------------------------------- overview
def view(st):
    c = STYLE[st]
    p = Page("Desktop" if st == 1 else "Style2", 1600, 900, c["bg"])
    p.local("Sel", ""); p.local("Tab", 1)
    fl = "MAIN.fbAlarms.Flash"

    def hot(tag, x, y, w, h):
        p.button(x, y, w, h, "", "~Sel", tag, fill=CLEAR, border_width={"left": 0, "right": 0, "top": 0, "bottom": 0}, id=f"Go{tag}")

    def pump(tag, x, y):
        d = f"MAIN.{tag}"
        p.ellipse(x - 26, y - 26, 52, 52, c["off"], c["line"], 2)
        for when, color in ((f"{{{d}.Running}}", c["on"]), (f"{{{d}.IlkAct}}", c["ilk"]), (f"{{{d}.Fault}} || {{{d}.Tripped}}", RED)):
            if color:
                p.ellipse(x - 26, y - 26, 52, 52, color, c["line"], 2, when=when)
        p.two(p.polygon, x - 14, y - 16, 36, 32, [(1, 1), (35, 16), (1, 31)], when=f"{{{d}.Running}} || {{{d}.Fault}} || {{{d}.Tripped}}", on=WHITE, off=c["line"])
        markers(p, st, "LibMotor", d, x - 45, y - 52); ring(p, d, x - 34, y - 34, 68, 68, fl)
        p.text(x - 60, y + 30, 120, 22, tag, size=16, bold=True, align="Center")
        p.text(x - 75, y + 50, 150, 20, f"={{{d}.Tripped}} ? 'Tripped' : {{{d}.Fault}} ? 'Fault' : {{{d}.Running}} ? 'Running' : {{{d}.StartInh}} ? 'Start limit' : 'Stopped'", size=13, color=GREY, align="Center", id=f"St{tag}")
        hot(tag, x - 34, y - 34, 68, 88)

    def bow(x, y, layers):
        pts = [(1, 1), (51, 31), (51, 1), (1, 31)]
        p.rect(x - 1, y - 32, 3, 32, c["line"])
        for when, color in layers:
            p.polygon(x - 26, y - 16, 52, 32, pts, color, c["line"], 2, when=when)

    def bubble(tag, x, y, dev=None):
        p.ellipse(x - 30, y - 30, 60, 60, c["card"], c["line"], 2); p.rect(x - 30, y, 60, 1, c["line"])
        a, n = tag[:-2], tag[-2:]
        p.text(x - 30, y - 24, 60, 22, a, size=14, bold=True, align="Center"); p.text(x - 30, y + 2, 60, 20, n, size=14, align="Center")

    # ---- bar on top
    p.rect(0, 0, 1600, 50, c["card"], c["pipe"], 1)
    p.text(16, 8, 330, 34, D["title"], size=18, bold=True)
    p.text(360, 8, 170, 34, "={MAIN.RUN} ? 'Plant: RUN' : 'Plant: STOP'", size=16, bold=True, id="Plant")
    p.button(530, 8, 80, 34, "Run", "MAIN.RUN", True, id="Run"); p.button(616, 8, 80, 34, "Stop", "MAIN.RUN", False, id="StopIt")
    p.text(716, 8, 180, 34, "={MAIN.SupplyOk} ? 'Supply available' : 'NO SUPPLY'", size=15, id="Supply")
    p.button(896, 8, 110, 34, "Supply on / off", "MAIN.SupplyOk", "=!{MAIN.SupplyOk}", size=13, id="SupplyBt")
    for i, (t, v) in enumerate((("1 High performance", "Desktop.view"), ("2 Traditional", "Style2.view"))):
        p.rect(1246 + i * 172, 5, 168, 40, c["line"], radius=4) if i + 1 == st else None
        p.button(1249 + i * 172, 8, 162, 34, t, None, p.open_view(v.removesuffix(".view")), size=14, id=f"ToStyle{i + 1}")
    # ---- pipes, then the plant
    for x, y, w, h in ((40, 330, 380, 8), (110, 330, 8, 158), (110, 480, 230, 8), (332, 330, 8, 158), (412, 210, 8, 128), (412, 210, 90, 8), (720, 580, 390, 8)):
        p.rect(x, y, w, h, c["pipe"])
    p.text(34, 300, 100, 22, "Feed", size=14, color=GREY); p.text(1040, 552, 70, 22, "Outlet", size=14, color=GREY, align="Right")
    for x, y, q in ((60, 334, "Qin"), (440, 214, "Qin"), (740, 584, "Qout"), (1080, 584, "Qout")):
        p.polygon(x, y - 10, 20, 20, [(1, 1), (19, 10), (1, 19)], c["line"], when=f"{{MAIN.T01.{q}}} > 0.05")
    pump("P01", 225, 334); pump("P02", 225, 484)
    p.rect(500, 160, 220, 450, c["off"] if st == 1 else WHITE, c["line"], 3, radius=4)
    p.rect(503, "=605 - {MAIN.T01.LvlPct} * 4.4", 214, "={MAIN.T01.LvlPct} * 4.4 + 2", c["water"], id="Water")
    p.text(512, 166, 60, 30, "T01", size=20, bold=True)
    for pct, t in ((90, "HH"), (80, "H"), (20, "L"), (10, "LL")):
        p.rect(696, 605 - pct * 4.4, 22, 2, INK); p.text(664, 605 - pct * 4.4 - 11, 30, 22, t, size=12, align="Right")
    p.text(545, 380, 130, 40, "={MAIN.T01.LvlPct}.toFixed(1) + ' %'", size=26, bold=True, align="Center", id="Level")
    # level switch and transmitter
    p.rect(720, 189, 60, 2, GREY); bubble("LSHH01", 810, 190)
    p.text(850, 178, 200, 24, "={MAIN.T01.LshhOk} ? 'healthy' : 'HIGH-HIGH 95 %'", size=14, bold=True, color=GREY, when="{MAIN.T01.LshhOk}")
    p.rect(848, 178, 150, 24, RED, radius=3, when="!{MAIN.T01.LshhOk}"); p.text(848, 178, 150, 24, "HIGH-HIGH 95 %", size=14, bold=True, color=WHITE, align="Center", when="!{MAIN.T01.LshhOk}")
    p.rect(720, 339, 60, 2, GREY); bubble("LT01", 810, 340)
    lt = "MAIN.LT01"
    for when, color in ((f"{{{lt}.H}} || {{{lt}.L}}", AMBER), (f"{{{lt}.HH}} || {{{lt}.LL}} || {{{lt}.Bad}}", RED)):
        p.rect(784, 377, 84, 26, color, radius=3, when=when)
    p.text(784, 377, 84, 26, f"={{{lt}.Pv}}.toFixed(1) + ' %'", size=16, bold=True, align="Center", id="LtPv"); markers(p, st, "LibAnalog", lt, 790, 288); ring(p, lt, 774, 306, 72, 68, fl); hot("LT01", 774, 306, 94, 98)
    p.text(784, 377, 84, 26, f"={{{lt}.Pv}}.toFixed(1) + ' %'", size=16, bold=True, align="Center", color=WHITE, when=f"{{{lt}.HH}} || {{{lt}.LL}} || {{{lt}.Bad}}")
    # controller with its values, and the control valve
    li = "MAIN.LIC01"
    p.rect(840, 339, 90, 2, GREY); p.rect(960, 370, 2, 178, GREY); bubble("LIC01", 960, 340); markers(p, st, "LibPid", li, 900, 288); ring(p, li, 924, 304, 72, 72, fl)
    for i, (t, pin) in enumerate((("PV", "PvUsed"), ("SP", "Sp"), ("OUT", "Out"))):
        p.text(1000, 306 + i * 24, 36, 22, t, size=13, color=GREY); p.text(1036, 306 + i * 24, 74, 22, f"={{{li}.{pin}}}.toFixed(1) + ' %'", size=15, bold=True, id=f"Li{pin}")
    hot("LIC01", 924, 304, 186, 76)
    bow(960, 584, [(None, c["off"]), ("{MAIN.T01.FcvPos} >= 1", c["half"] if st == 1 else c["on"])]); p.ellipse(946, 536, 30, 18, c["card"], c["line"], 2)
    p.text(910, 604, 100, 22, "FCV01", size=16, bold=True, align="Center"); p.text(910, 624, 100, 20, "={MAIN.T01.FcvPos}.toFixed(1) + ' %'", size=14, align="Center", id="Fcv")
    xv = "MAIN.XV01"
    bow(820, 584, [(None, c["off"]), (f"{{{xv}.Travel}}", c["half"]), (f"{{{xv}.Opened}}", c["on"])] + ([(f"{{{xv}.IlkAct}}", c["ilk"])] if c["ilk"] else []) + [(f"{{{xv}.Fault}}", RED)])
    p.rect(809, 538, 23, 16, c["card"], c["line"], 2); markers(p, st, "LibValve", xv, 790, 512); ring(p, xv, 786, 534, 70, 72, fl)
    p.text(770, 604, 100, 22, "XV01", size=16, bold=True, align="Center")
    p.text(760, 624, 120, 20, f"={{{xv}.Fault}} ? 'Fault' : {{{xv}.Opened}} ? 'Open' : {{{xv}.Closed}} ? 'Closed' : 'Travelling'", size=13, color=GREY, align="Center", id="StXV01")
    hot("XV01", 786, 534, 70, 92)
    # ---- test hooks of the plant model
    p.rect(16, 664, 1100, 88, c["card"], c["pipe"], 1, radius=6); p.text(28, 668, 400, 24, "Plant model: faults for tests", size=14, bold=True)
    for i, (t, h) in enumerate((("P01 feedback blocked", "HkFbBlk"), ("P01 overload", "HkOvl"), ("XV01 stuck", "HkXvStk"), ("LSHH01 trips", "HkLshh"), ("LT01 wire break", "HkWire"))):
        x = 28 + i * 216
        p.rect(x - 3, 695, 206, 44, BLUE, radius=4, when=f"{{MAIN.T01.{h}}}"); p.button(x, 698, 200, 38, t, f"MAIN.T01.{h}", f"=!{{MAIN.T01.{h}}}", size=14, id=h)
    # ---- alarm list
    p.rect(16, 760, 1574, 132, c["card"], c["pipe"], 1, radius=6)
    p.text(28, 764, 330, 26, "=(({MAIN.fbAlarms.nCount} == 0) ? 'No alarms' : ({MAIN.fbAlarms.nAct} + ' active, ' + {MAIN.fbAlarms.nUnack} + ' not acknowledged'))", size=15, bold=True, id="Count")
    p.button(28, 800, 160, 44, "Acknowledge all", "MAIN.AlmAck", True, id="AckAll")
    for k in range(1, 6):
        a, y = f"MAIN.fbAlarms.Line{k}", 764 + (k - 1) * 25
        for n, color in ((1, RED), (2, AMBER), (3, YELLOW)):
            p.rect(370, y + 3, 18, 18, color, INK, 1, when=f"{{{a}.Prio}} == {n} && (!{{{a}.Unack}} || {{{fl}}})")
            p.rect(370, y + 3, 18, 18, WHITE, color, 3, when=f"{{{a}.Prio}} == {n} && {{{a}.Unack}} && !{{{fl}}}")
        p.text(400, y, 80, 24, f"={{{a}.Tag}}", size=15, bold=True, id=f"AlTag{k}"); p.text(480, y, 420, 24, f"={{{a}.Text}}", size=15, id=f"AlText{k}")
        p.text(890, y, 220, 24, f"={{{a}.Prio}} == 0 ? '' : !{{{a}.Act}} ? 'gone, not acknowledged' : {{{a}.Unack}} ? 'not acknowledged' : 'acknowledged'", size=14, color=GREY)
    # ---- faceplates
    p.text(FX, 300, FW, 30, "Click a symbol to open its faceplate", size=15, color=GREY, align="Center", when="{~Sel} == ''")
    for tag, d in DEV.items():
        texts = {f"T{k}": d["ilk_text"].get(k, "") for k in [f"{a}{i}" for a in ("SafIlk", "PrcIlk", "Perm") for i in range(1, 5)]} if d["type"] == "LibMotor" else \
            {f"TIlk{i}": d["ilk_text"].get(f"Ilk{i}", "") for i in range(1, 5)} if d["type"] == "LibValve" else {}
        p.use(f"{KIND[d['type']]}{st}", FX, FY, FW, FH, when=f"{{~Sel}} == '{tag}'", id=f"Fp{tag}", Dev=f"{{MAIN.{tag}}}", Flash=f"{{{fl}}}", Tag=tag, Desc=d["desc"], **texts)
    for tag, lines in (("LT01", [(f"{lt}.Pv", "PV", BLUE, "Y")]), ("LIC01", [(f"{li}.PvUsed", "PV", BLUE, "Y"), (f"{li}.Sp", "SP", INK, "Y"), (f"{li}.Out", "Output", AMBER, "Y")])):
        with p.group(FX + 8, FY + 116, FW - 16, 500, when=f"{{~Sel}} == '{tag}' && {{~Tab}} == 4", id=f"Tr{tag}"):
            p.trend(0, 0, FW - 16, 500, lines, [("Y", "%", 0, 100, "Left")], span="PT10M", id=f"Chart{tag}S{st}")
    p.save()
    return p


if __name__ == "__main__":
    for s in (1, 2):
        motor(s), valve(s), analog(s), pid(s)
    a, b = view(1), view(2)
    # one list of symbols for both pages
    a.symbols |= b.symbols
    a.history.update(b.history)
    (Path(sys.argv[1]) / "symbols.json").write_text(json.dumps({"plc": a.plc, "symbols": sorted(a.symbols), "history": a.history, "locals": a.locals}, indent=1) + "\n")
