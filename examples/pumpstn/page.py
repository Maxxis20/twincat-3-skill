"""The operator pages of the pump stations: tc.sh hmi page.py <AMS NetId>
Desktop = the network, drawn only from what the overview received by telemetry (MAIN.TlmN.Rx). Station1..N = one function, station().
FpPump = one faceplate, a user control, for every pump: the block FB_PUMP goes in as its parameter Dev, each browser has its own selection.
Every page is there twice, dark and light (names ending in Light), from the same drawing code; the browser keeps the choice.
Kpi, Trends, Alarms. Styles = the station picture in three numbered looks side by side; STYLE is the one that every page uses."""
import json
import sys
from pathlib import Path

from hmi_page import Control, Page

STYLE, LIGHT = 3, 1                                             # the start value, and the other one behind the switch in the header; LIGHT = None: no switch
LOOK = "pumpstn.look"                                           # where the browser keeps the choice
D = json.loads((Path(__file__).parent / "stations.json").read_text())
LV, ST = D["levels"], D["stations"]
W, H = 1600, 900
RED, AMBER, YELLOW, BLUE, WHITE, CLEAR = "#d2352b", "#e09a1a", "#f2d024", "#2f6fd0", "#ffffff", "rgba(0,0,0,0)"
THEME = {
    1: dict(name="1  Light cards", bg="#eef1f4", card="#ffffff", line="#d3d9df", ink="#1e252b", dim="#66707a", val=BLUE, wall="#c5cbd1", well="#f7f9fb", water="#9cc6ee",
            pipe="#5e6670", mark=WHITE, on="#2e9e5b", off="#b0b6bc", tri=WHITE, accent="#0f8b8d", chip="#e9edf1", btn="#e3e8ed", edge="#3a434c", box=WHITE, cover="rgba(200,205,210,0.75)"),
    2: dict(name="2  High performance, colour only for what is not normal", bg="#d5d8da", card="#e6e8e9", line="#b3b9bf", ink="#22272d", dim="#5d666f", val="#22272d", wall="#aab0b6",
            well="#f1f2f3", water="#a7b6c4", pipe="#7d868e", mark=WHITE, on="#4a5058", off="#f4f5f6", tri="#8a929a", accent="#4a5058", chip="#d5d8da", btn="#d5d8da", edge="#4a5058", box=WHITE, cover="rgba(200,205,210,0.75)"),
    3: dict(name="3  Dark control room", bg="#0e1217", card="#19202a", line="#34404d", ink="#f1f4f7", dim="#9aa6b2", val="#7fd0ff", wall="#4a5562", well="#0b0f14", water="#1e6fc8",
            pipe="#cbd3db", mark="#0e1217", on="#2fd27a", off="#56616d", tri=WHITE, accent="#1897a6", chip="#262f3a", btn="#c9d0d7", edge="#cbd3db", box="#0b0f14", cover="rgba(14,18,23,0.75)"),
}
C, SUF = THEME[STYLE], ""                                       # the colours and the end of the names of the pages that are drawn now
BAR = "#1f2a35"
# state of a station and of a pump: text, colour (a key of the theme or a colour)
S_STATE = [("Idle", "off"), ("Pumping", "on"), ("Pump-down", BLUE), ("Holding back", AMBER), ("Storm", AMBER), ("Float backup", RED), ("No supply", RED), ("Supply comes back", AMBER)]
P_STATE = [("Stopped", "off"), ("Running", "on"), ("Fault", RED), ("Off / Man", "off"), ("Cleaning", AMBER), ("Waiting", AMBER), ("Rests", "off")]
PAGES = [("Desktop", "Network")] + [(f"Station{s['id']}", s["name"]) for s in ST] + [("Kpi", "KPI"), ("Trends", "Trends"), ("Alarms", "Alarms"), ("Styles", "Styles")]


def pick(sym, texts):
    """an expression: text number {sym} of the list"""
    e = "''"
    for i, t in reversed(list(enumerate(texts))):
        e = f"({{{sym}}} == {i} ? '{t}' : {e})"
    return e


def ink_on(color, c):
    return c["ink"] if color in (YELLOW, "#f4f5f6", "#b0b6bc", AMBER) and c is not THEME[3] else WHITE if color != AMBER else "#22272d"


class P:
    """drawing helpers with a theme on top of a page or a user control"""

    def __init__(self, page, c):
        self.p, self.c = page, c

    def card(self, x, y, w, h, title=None):
        self.p.rect(x, y, w, h, self.c["card"], self.c["line"], 1, radius=8)
        if title:
            self.p.text(x + 14, y + 6, w - 28, 22, title, size=13, bold=True, color=self.c["dim"])

    def t(self, x, y, w, h, text, size=14, color=None, **k):
        self.p.text(x, y, w, h, text, size=size, color=color or self.c["ink"], **k)

    def cell(self, x, y, w, label, expr, size=22, color=None, id=None):
        self.t(x, y, w, 18, label, 12, self.c["dim"])
        self.t(x, y + 17, w, size + 10, expr, size, color, bold=True, id=id)

    def pill(self, x, y, w, h, sym, states, size=16, id=None):
        for i, (_, col) in enumerate(states):
            col = self.c.get(col, col)
            self.p.rect(x, y, w, h, col, self.c["edge"], 1, radius=h // 2, when=f"{{{sym}}} == {i}")
            self.t(x, y, w, h, "=" + pick(sym, [s[0] for s in states]) if id and i == 0 else states[i][0], size, ink_on(col, self.c), bold=True, align="Center", when=f"{{{sym}}} == {i}")
        if id:                                               # an own text, invisible, that a page test can read
            self.p.text(x, y, 4, 4, "=" + pick(sym, [s[0] for s in states]), size=1, color=CLEAR, id=id)

    def chips(self, x, y, w, h, sym, steps, size=12):
        cw = (w - 6 * (len(steps) - 1)) / len(steps)
        for i, (n, label) in enumerate(steps):
            cx, on = x + i * (cw + 6), f"{{{sym}}} == {n}"
            self.p.rect(cx, y, cw, h, self.c["chip"], self.c["line"], 1, radius=h // 2)
            self.p.rect(cx, y, cw, h, self.c["accent"], radius=h // 2, when=on)
            self.t(cx, y, cw, h, label, size, self.c["dim"], align="Center", when=f"!({on})")
            self.t(cx, y, cw, h, label, size, WHITE, bold=True, align="Center", when=on)

    def lamp(self, x, y, d, when, color, label=None, w=90):
        self.p.two(self.p.ellipse, x, y, d, d, when=when, on=self.c.get(color, color), off=self.c["off"], stroke=self.c["edge"], line=1)
        if label:
            self.t(x + d + 6, y - 3, w, d + 6, label, 13)

    def b(self, x, y, w, h, text, symbol, value, size=13, **k):
        self.p.button(x, y, w, h, text, symbol, value, size=size, fill=self.c["btn"], **k)

    def switch(self, x, y, w, h, text, symbol, id=None, on=BLUE, value=None, lit=None):
        """a button with a frame while its value is on"""
        self.p.rect(x - 3, y - 3, w + 6, h + 6, on, radius=4, when=lit or f"{{{symbol}}}")
        self.b(x, y, w, h, text, symbol, value or f"=!{{{symbol}}}", 12, id=id)

    def number(self, x, y, label, symbol, lo, hi, digits, unit, w=110):
        """a labelled number box; its id is In + the name of the pin"""
        self.t(x, y, w, 18, label, 12, self.c["dim"])
        self.p.number(x, y + 18, 74, 28, symbol, lo, hi, digits, size=14, id="In" + symbol.rsplit(".", 1)[1], value_color={"color": self.c["ink"]}, background_color={"color": self.c["box"]})
        self.t(x + 78, y + 18, 40, 28, unit, 12, self.c["dim"])


# ------------------------------------------------------------------------------------------------------- bar on every page
def topbar(p, current):
    p.rect(0, 0, W, 60, BAR)
    p.text(14, 14, 180, 32, "Pumping stations", size=19, bold=True, color=WHITE)
    w = 560 // len(PAGES)
    for i, (view, label) in enumerate(PAGES):
        x = 196 + i * (w + 6)
        if view == current:
            p.rect(x, 12, w, 36, "#0f8b8d", radius=4)
            p.text(x, 12, w, 36, label, size=13, bold=True, color=WHITE, align="Center")
        else:
            p.button(x, 12, w, 36, label, None, p.open_view(view + SUF), size=13, id=f"To{view}Of{current}")
    if LIGHT:
        other = "" if SUF else "Light"
        p.button(812, 12, 86, 36, "Dark mode" if SUF else "Light mode", None, f"localStorage.setItem('{LOOK}', '{'dark' if SUF else 'light'}'); " + p.open_view(current + other), size=13, id=f"Look{current}")
        if current == "Desktop" and not SUF:                 # the first page goes on to the light one when that was chosen
            js = f"if (localStorage.getItem('{LOOK}') === 'light') {{ setTimeout(function () {{ {p.open_view('DesktopLight')} }}, 0); }}"
            p.rect(0, 0, 1, 1, BAR, id="Start", scripts={"trigger": [{"event": "Start.onAttached", "actions": [{"objectType": "JavaScript", "active": True, "sourceLines": [js]}]}]})
    p.text(906, 6, 110, 18, "Model time, day {MAIN.Day}", size=11, color="#afbbc6")
    p.text(906, 24, 110, 30, "{MAIN.ClockText}", size=21, bold=True, color=WHITE, id="ClockText")
    p.text(1040, 6, 120, 18, "Time factor", size=11, color="#afbbc6")
    p.text(1040, 24, 70, 30, "x {MAIN.Clock.Warp}", size=21, bold=True, color=WHITE)
    for i, k in enumerate((1, 10, 60, 300)):
        x = 1112 + i * 52
        p.rect(x - 3, 11, 52, 38, "#0f8b8d", radius=4, when=f"{{MAIN.Clock.Warp}} == {k}")
        p.button(x, 14, 46, 32, f"x{k}", "MAIN.Clock.Warp", k, size=13, id=f"Warp{k}Of{current}")
    p.ellipse(1346, 16, 28, 28, "#56616d", WHITE, 1)
    p.ellipse(1346, 16, 28, 28, RED, WHITE, 1, when="{MAIN.Alm.nUnack} > 0 && {MAIN.Alm.Flash} || {MAIN.Alm.nUnack} == 0 && {MAIN.Alm.nAct} > 0")
    p.text(1384, 12, 206, 18, "={MAIN.Alm.nUnack} + ' not acknowledged'", size=13, bold=True, color=WHITE, id="Unack")
    p.text(1384, 31, 206, 18, "={MAIN.Alm.nAct} + ' active alarms'", size=12, color="#afbbc6")


def flow(p, pts, cond, color, u=1.0, pitch=40):
    """marks that move along a line of straight parts, only while cond"""
    a, b, d = 12 * u, 4 * u, pitch * u / 2
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        n = abs(x1 - x0) + abs(y1 - y0)
        sx, sy = (x1 > x0) - (x1 < x0), (y1 > y0) - (y1 < y0)
        k = 0
        while d < n - a / 2:
            cx, cy = x0 + sx * d, y0 + sy * d
            w, h = (a, b) if sx else (b, a)
            p.rect(cx - w / 2, cy - h / 2, w, h, color, when=f"({cond}) && {{MAIN.Anim}} == {k % 3}")
            d += pitch * u / 3 * 1.0
            k += 1
        d = pitch * u / 3


# ---------------------------------------------------------------------------------------------------------- station picture
def picture(p, c, s, x0, y0, u, click=True, key=""):
    """the wet well in section in a box of 930 x 800 units; u = scale. Everything measured comes from the station's own block"""
    q, n = P(p, c), s["id"]
    S = f"MAIN.St{n}"

    def X(v):
        return round(x0 + v * u, 1)

    def Y(v):
        return round(y0 + v * u, 1)

    def L(v):
        return v * u

    def fs(v):
        return max(9, round(v * (u if u > 0.99 else u * 1.25)))

    def txt(x, y, w, h, text, size=13, color=None, **k):
        q.t(X(x), Y(y), L(w), L(h), text, fs(size), color, **k)
    floor, m = 730, 180.0                                    # y of the floor, units per metre
    wl, wr = 190, 610                                        # inside walls

    def lv(v):
        return floor - v * m
    top = lv(3.05)
    # ---- well
    p.rect(X(wl - 14), Y(top), L(14), L(floor - top + 14), c["wall"])
    p.rect(X(wr), Y(top), L(14), L(floor - top + 14), c["wall"])
    p.rect(X(wl - 14), Y(floor), L(wr - wl + 28), L(14), c["wall"])
    p.rect(X(wl), Y(top), L(wr - wl), L(floor - top), c["well"])
    p.rect(X(wl), f"={Y(floor)} - Math.max(0, Math.min(3.0, {{{S}.LIT.Pv}})) * {m * u}", L(wr - wl), f"=Math.max(0, Math.min(3.0, {{{S}.LIT.Pv}})) * {m * u}", c["water"], id=f"Water{key}")
    # ---- inlet sewer, invert 2.40 m
    iv = lv(LV["sewer_invert"])
    p.rect(X(20), Y(iv - 34), L(wl - 20), L(34), c["well"])
    p.rect(X(20), Y(iv - 38), L(wl - 20), L(4), c["pipe"]); p.rect(X(20), Y(iv), L(wl - 20), L(4), c["pipe"])
    p.rect(X(20), Y(iv - 9), L(wl - 14), L(9), c["water"])
    flow(p, [(X(20), Y(iv - 4.5)), (X(wl), Y(iv - 4.5))], f"{{{S}.Inflow.QIn}} > 0.5", c["mark"] if c is not THEME[3] else WHITE, u)
    txt(20, iv - 62, 160, 20, "Inlet sewer", 12, c["dim"])
    txt(20, iv + 10, 150, 18, "Inflow, estimated", 12, c["dim"])
    txt(20, iv + 28, 150, 32, f"={{{S}.Inflow.QIn}}.toFixed(1) + ' l/s'", 22, c["val"], bold=True)
    # ---- weir, crest 2.70 m
    wy = lv(LV["weir_crest"])
    p.rect(X(wr), Y(wy - 30), L(14), L(30), c["well"])
    p.rect(X(wr + 14), Y(wy), L(286), L(5), c["pipe"])
    p.rect(X(wr), Y(wy - 8), L(300), L(8), c["water"], when=f"{{{S}.F.OvfSens}}")
    flow(p, [(X(wr), Y(wy - 4)), (X(wr + 300), Y(wy - 4))], f"{{{S}.F.OvfSens}}", RED, u)
    txt(wr + 24, wy + 6, 290, 18, f"Weir {LV['weir_crest']:.2f} m, to the receiving water", 12, c["dim"])
    # ---- marks with the values in force
    marks = [("High float", LV["high_float"], None, c["dim"]), ("High level alarm", LV["high_alarm"], "Set_.LHigh", RED), ("Start 3", LV["start_assist2"], "Set_.LStart3", c["ink"]),
             ("Start 2", LV["start_assist"], "Set_.LStart2", c["ink"]), ("Start 1", LV["start_duty"], "LStart1Eff", c["ink"]), ("Set value", LV["vsd_set"], "LIC.Sp", c["accent"]),
             ("Stop", LV["stop"], "Set_.LStop", c["ink"]), ("Low float", LV["low_float"], None, c["dim"])]
    for label, v, sym, col in marks:
        y = f"={Y(floor)} - {{{S}.{sym}}} * {m * u}" if sym else Y(lv(v))
        yt = f"={Y(floor - 11)} - {{{S}.{sym}}} * {m * u}" if sym else Y(lv(v) - 11)
        p.rect(X(wl), y, L(wr - wl + 26), 1, col)
        p.text(X(wr + 32), yt, L(130), L(22), label, size=fs(13), color=col)
        p.text(X(wr + 158), yt, L(80), L(22), f"={{{S}.{sym}}}.toFixed(2) + ' m'" if sym else f"{v:.2f} m", size=fs(14), color=col, bold=True, align="Right")
    # ---- floats on their cables: hanging, or tilted and lifted
    for i, (sym, v, label) in enumerate((("LoFloat", LV["low_float"], "Low"), ("HiFloat", LV["high_float"], "High"))):
        fx, fy = wl + 22 + i * 38, lv(v)
        p.rect(X(fx), Y(top - 14), 1.5, L(fy - top - 6), c["edge"])
        p.ellipse(X(fx - 6), Y(fy - 20), L(13), L(27), "#f2c230", c["edge"], 1, when=f"!{{{S}.F.{sym}}}")
        p.polygon(X(fx - 2), Y(fy - 22), L(30), L(22), [(0, 0), (L(10), 0), (L(29), L(12)), (L(26), L(21)), (L(17), L(20))], "#f2c230", c["edge"], 1, when=f"{{{S}.F.{sym}}}")
        txt(fx - 16, top - 34, 36, 18, label, 11, c["dim"], align="Center")
    # ---- rising main, risers with check valves, pumps
    hy, px = 92, [330, 430, 530]
    p.rect(X(px[0] - 5), Y(hy - 5), L(930 - px[0]), L(10), c["pipe"])
    flow(p, [(X(px[2] + 10), Y(hy)), (X(925), Y(hy))], f"{{{S}.F.Flow}} > 1", c["mark"], u)
    down = next((d["name"] for d in ST if d["id"] == s["downstream"]), "treatment plant")
    txt(640, hy - 32, 285, 20, f"Rising main to {down}", 13, c["dim"], align="Right")
    for i, x in enumerate(px):
        d = f"{S}.P{i + 1}"
        p.rect(X(x - 5), Y(hy), L(10), L(floor - 60 - hy), c["pipe"])
        flow(p, [(X(x), Y(floor - 66)), (X(x), Y(hy + 62))], f"{{{d}.Running}} && !{{{d}.Cmd.Rev}}", c["mark"], u, 60)
        # check valve: seat and flap; open while the pump delivers
        p.rect(X(x - 14), Y(hy + 22), L(28), L(34), c["card"], c["edge"], 1.5)
        p.rect(X(x - 14), Y(hy + 42), L(28), 2, c["edge"], when=f"!({{{d}.QShare}} > 0.5)")
        p.polygon(X(x - 14), Y(hy + 24), L(28), L(30), [(0, L(17)), (L(3), L(20)), (L(24), L(3)), (L(20), 0)], c["on"], c["edge"], 1, when=f"{{{d}.QShare}} > 0.5")
        cy, r = floor - 38, 28
        p.ellipse(X(x - r - 5), Y(cy - r - 5), L(2 * r + 10), L(2 * r + 10), CLEAR, RED, 3, when=f"{{{d}.State}} == 2 && {{MAIN.Alm.Flash}}")
        for k, (_, col) in enumerate(P_STATE):
            p.ellipse(X(x - r), Y(cy - r), L(2 * r), L(2 * r), c.get(col, col), c["edge"], 2, when=f"{{{d}.State}} == {k}")
        p.polygon(X(x - 17), Y(cy - 19), L(34), L(32), [(L(17), 0), (L(34), L(31)), (0, L(31))], c["tri"], c["edge"], 1)
        for k, (mode, letter) in enumerate(((0, "OFF"), (1, "M"))):
            p.rect(X(x + 22), Y(cy - 34), L(32), L(19), YELLOW, c["edge"], 1, radius=2, when=f"{{{d}.OpMode}} == {mode}")
            p.text(X(x + 22), Y(cy - 34), L(32), L(19), letter, size=fs(11), bold=True, align="Center", color="#22272d", when=f"{{{d}.OpMode}} == {mode}")
        txt(x - 48, floor + 16, 96, 20, s["pumps"][i]["tag"], 14, bold=True, align="Center")
        txt(x - 50, floor + 34, 100, 18, "=" + pick(f"{d}.State", [t for t, _ in P_STATE]), 12, c["dim"], align="Center", id=f"StP{i + 1}{key}")
        txt(x - 50, floor + 50, 100, 18, f"={{{d}.Running}} ? {{{d}.F.Spd}}.toFixed(0) + ' %' : ''", 12, c["dim"], align="Center")
        if click:
            p.button(X(x - 40), Y(cy - 40), L(80), L(130), "", "~Sel", f"S{n}P{i + 1}", fill=CLEAR, border_width={"left": 0, "right": 0, "top": 0, "bottom": 0}, id=f"GoP{i + 1}")
    # ---- measured values
    txt(20, 470, 140, 18, "Level", 12, c["dim"])
    txt(20, 488, 160, 44, f"={{{S}.LIT.Pv}}.toFixed(2) + ' m'", 32, c["val"], bold=True, id=f"Level{key}")
    p.rect(X(20), Y(536), L(144), L(24), RED, radius=3, when=f"{{{S}.Chk.Fault}} || {{{S}.LIT.Bad}}")
    p.text(X(20), Y(536), L(144), L(24), "Transmitter fault", size=fs(13), bold=True, color=WHITE, align="Center", when=f"{{{S}.Chk.Fault}} || {{{S}.LIT.Bad}}")
    txt(650, hy + 14, 120, 18, "Flow", 12, c["dim"]); txt(650, hy + 32, 140, 32, f"={{{S}.F.Flow}}.toFixed(1) + ' l/s'", 22, c["val"], bold=True)
    txt(800, hy + 14, 120, 18, "Pressure", 12, c["dim"]); txt(800, hy + 32, 126, 32, f"={{{S}.F.Press}}.toFixed(0) + ' kPa'", 22, bold=True)
    # ---- head: name, lamps, banners
    txt(16, 6, 240, 32, s["name"], 20, bold=True)
    for i, (label, when, col) in enumerate((("Mains", f"{{{S}.F.Mains}}", "on"), ("Generator", f"{{{S}.F.GenReady}}", "on"), ("Supply at pumps", f"{{{S}.F.Supply}}", "on"))):
        x = 590 + (0, 84, 190)[i]
        p.two(p.ellipse, X(x), Y(13), L(16), L(16), when=when, on=c.get(col, col), off=RED if i != 1 else c["off"], stroke=c["edge"], line=1)
        txt(x + 20, 10, 130, 22, label, 12)
    for i, (label, when, col) in enumerate((("STORM MODE", f"{{{S}.Storm}}", AMBER), ("FLOAT BACKUP", f"{{{S}.Bk.Act}}", RED), ("HOLDING BACK", f"{{{S}.Hold}}", AMBER))):
        p.rect(X(170 + i * 142), Y(8), L(134), L(28), col, radius=4, when=when)
        p.text(X(170 + i * 142), Y(8), L(134), L(28), label, size=fs(13), bold=True, align="Center", color=WHITE if col == RED else "#22272d", when=when)


# ------------------------------------------------------------------------------------------------------- the pump faceplate
FX, FY, FW, FH = 976, 72, 608, 816


def faceplate():
    p = Control("FpPump" + SUF, FW, FH, {"Dev": "symbol", "Tag": "text", "Drive": "text"}, C["card"])
    q = P(p, C)
    d = "@Dev"
    p.rect(0, 0, FW, FH, C["card"], C["accent"], 2, radius=8)
    q.t(18, 10, 330, 32, "={@Tag}", 22, bold=True); q.t(18, 40, 330, 20, "={@Drive}", 13, C["dim"])
    q.pill(356, 16, 190, 34, f"{d}.State", P_STATE, id="FpState")
    q.b(558, 14, 38, 38, "X", "~Sel", "", id="bClose")
    fault = "={@Dev.FaultCode} == 0 ? 'No fault' : " + pick(f"{d}.FaultCode", ["", "No running feedback after a start", "Still running after a stop", "Running feedback lost", "Thermal trip, resets itself after 15 min", "Frequency converter fault", "", "", "", "",
                                                                             "Thermal lockout: 3 trips in 24 h, reset needed", "Dry run, 3 times: reset needed", "Blocked: 3 cleaning cycles did not help, reset needed", "Does not come to rest in the cleaning, reset needed", "Its starts pull the supply down: kept out, reset needed"])
    p.rect(18, 70, 572, 32, RED, radius=4, when=f"{{{d}.FaultCode}} > 0")
    q.t(28, 70, 552, 32, fault, 15, bold=True, color=C["dim"], when=f"{{{d}.FaultCode}} == 0"); q.t(28, 70, 552, 32, fault, 15, bold=True, color=WHITE, when=f"{{{d}.FaultCode}} > 0", id="FpFault")
    # mode and hand
    for i, t in enumerate(("Off", "Man", "Auto")):
        p.rect(15 + i * 98, 113, 96, 42, C["accent"], radius=4, when=f"{{{d}.OpMode}} == {i}")
        q.b(18 + i * 98, 116, 90, 36, t, f"{d}.OpMode", i, 15, id=f"Mode{i}")
    q.b(332, 116, 76, 36, "Start", f"{d}.OpStart", True, 14, id="bStart"); q.b(414, 116, 76, 36, "Stop", f"{d}.OpStop", True, 14, id="bStop")
    with p.group(500, 104, 90, 48, when="{@Dev.Vsd}", id="ManSpd"):          # a fixed-speed pump has none
        q.t(0, 0, 90, 16, "Man speed, %", 11, C["dim"]); p.number(0, 18, 90, 30, f"{d}.OpSpd", 50, 100, 0, size=14, id="InOpSpd", value_color={"color": C["ink"]}, background_color={"color": C["box"]})
    # running values
    y = 172
    for i, (label, e) in enumerate((("Speed", "{@Dev.F.Spd}.toFixed(1) + ' %'"), ("Current", "{@Dev.F.Cur}.toFixed(1) + ' A'"), ("Power", "{@Dev.Pwr}.toFixed(1) + ' kW'"), ("Current, share of expected", "{@Dev.CurRel}.toFixed(0) + ' %'"))):
        q.cell(18 + i * 144, y, 142, label, "=" + e, 22, C["val"] if i < 3 else None, id=("FpSpd", "FpCur", None, None)[i])
    p.rect(18, 226, 572, 10, C["chip"], C["line"], 1); p.rect(18, 226, f"=Math.max(0, Math.min(572, {{{d}.F.Spd}} * 5.72))", 10, C["accent"])
    # waiting
    q.t(18, 246, 572, 22, "={@Dev.ThWait} > 0 ? 'Thermal reset in ' + {@Dev.ThWait}.toFixed(0) + ' s' : {@Dev.DryWait} > 0 ? 'Dry run, next try in ' + {@Dev.DryWait}.toFixed(0) + ' s' : "
        "{@Dev.StartWait} > 0 ? 'Start limit, next start in ' + {@Dev.StartWait}.toFixed(0) + ' s' : {@Dev.RestWait} > 0 ? 'Motor rests, ' + {@Dev.RestWait}.toFixed(0) + ' s' : 'No waiting time'", 14, id="FpWait")
    # counters
    y = 278
    p.rect(18, y - 4, 572, 1, C["line"])
    for i, (label, e) in enumerate((("Run hours", "{@Dev.RunHrs}.toFixed(1) + ' h'"), ("Starts, last hour", "{@Dev.StartsHr} + ' of ' + {@Dev.MaxStarts}"), ("Starts today", "{@Dev.StartsDay}.toFixed(0)"), ("Starts in total", "{@Dev.Starts}.toFixed(0)"),
                                    ("Pumped today", "{@Dev.M3Day}.toFixed(1) + ' m³'"), ("Pumped in total", "{@Dev.M3Tot}.toFixed(0) + ' m³'"), ("Energy today", "{@Dev.KwhDay}.toFixed(2) + ' kWh'"), ("Thermal trips, 24 h", "{@Dev.ThTrips}.toFixed(0)"))):
        q.cell(18 + i % 4 * 144, y + i // 4 * 54, 142, label, "=" + e, 18, id=("FpHrs", "FpStartsHr", None, "FpStarts", None, None, None, None)[i])
    # capacity against its baseline, 60 to 110 %, with the limits
    y = 396
    p.rect(18, y - 4, 572, 1, C["line"])
    q.t(18, y, 300, 22, "Capacity against its baseline", 14, bold=True)
    q.t(320, y, 270, 22, "={@Dev.CapBase} > 0 ? {@Dev.CapAvg}.toFixed(1) + ' of ' + {@Dev.CapBase}.toFixed(1) + ' l/s' : 'baseline after 10 starts, now ' + {@Dev.CapN}", 13, C["dim"], align="Right")

    def cx(v):
        return 18 + (v - 60) / 50 * 572
    p.rect(18, y + 26, 572, 24, C["chip"], C["line"], 1)
    bar = f"=Math.max(0, Math.min(572, ({{{d}.CapRel}} - 60) / 50 * 572))"
    for when, col in ((f"!{{{d}.CapWarn}}", C["on"]), (f"{{{d}.CapWarn}} && !{{{d}.CapAlm}}", AMBER), (f"{{{d}.CapAlm}}", RED)):
        p.rect(18, y + 26, bar, 24, col, when=when)
    q.t(cx(100) + 8, y + 27, 70, 22, "={@Dev.CapRel} > 0 ? {@Dev.CapRel}.toFixed(0) + ' %' : ''", 14, bold=True, id="FpCap")
    for v, t, col in ((75, "alarm 75 %", RED), (85, "warning 85 %", AMBER), (100, "100 %", C["ink"])):
        p.rect(cx(v), y + 20, 2, 36, col); q.t(cx(v) - 50, y + 56, 102, 18, t, 11, C["dim"], align="Center")
    # anti-ragging
    y = 480
    p.rect(18, y - 4, 572, 1, C["line"])
    q.t(18, y, 200, 22, "Anti-ragging", 14, bold=True)
    q.t(220, y, 370, 22, "={@Dev.RagCnt} + ' of 3 cycles in 30 min, ' + {@Dev.RagTot} + ' in total'", 13, C["dim"], align="Right", id="FpRag")
    q.chips(18, y + 26, 572, 28, f"{d}.SeqStep", [(0, "Ready"), (1, "Stop"), (2, "Rest 15 s"), (3, "Reverse"), (5, "Stop"), (4, "Flush 60 s")])
    # what holds it
    y = 548
    p.rect(18, y - 4, 572, 1, C["line"])
    q.t(18, y, 300, 22, "Protection and conditions", 14, bold=True)
    for i, (label, ok) in enumerate((("Motor protection closed", "{@Dev.F.OvlOk}"), ("Converter healthy", "{@Dev.F.DrvOk}"), ("Pump has power", "{@Dev.Supply}"), ("Low float lifted", "{@Dev.LoFloat}"), ("Not dry", "!{@Dev.DryStop}"),
                                     ("Not blocked", "!{@Dev.Blocked}"), ("No thermal lockout", "!{@Dev.ThLock}"), ("Seal tight", "!{@Dev.SealWarn}"), ("Under the start limit", "!{@Dev.StartLim}"))):
        x, yy = 18 + i % 3 * 192, y + 30 + i // 3 * 28
        p.two(p.ellipse, x, yy, 16, 16, when=ok, on=C["on"], off=AMBER if i > 6 else RED, stroke=C["edge"], line=1); q.t(x + 24, yy - 3, 164, 22, label, 13)
    # operator
    y = 672
    p.rect(18, y - 4, 572, 1, C["line"])
    q.number(18, y + 4, "Most starts in an hour", f"{d}.MaxStarts", 1, 32, 0, "", 160)
    q.t(200, y + 4, 390, 44, "={@Dev.OpMode} == 0 ? 'A new pump or impeller: set a new baseline' : 'New baseline: only in Off'", 13, C["dim"])
    q.b(18, 754, 180, 42, "Reset", f"{d}.OpReset", True, 15, id="bReset")
    q.b(214, 754, 180, 42, "New baseline", f"{d}.OpCapRst", True, 15, id="bBase")
    p.save()


# ------------------------------------------------------------------------------------------------------------- views
def station(s):
    n, S, name = s["id"], f"MAIN.St{s['id']}", f"Station{s['id']}"
    p = Page(name + SUF, W, H, C["bg"])
    p.local("Sel", "")
    q = P(p, C)
    topbar(p, name)
    q.card(16, 72, 944, 816)
    picture(p, C, s, 22, 78, 1.0)
    x = 976
    q.card(x, 72, 608, 152, "STATION")
    q.pill(x + 14, 100, 200, 36, f"{S}.State", S_STATE, 17, id="State")
    q.cell(x + 232, 94, 110, "Duty pump", f"={{{S}.NStart}} > 0 ? 'Pump0' + {{{S}.Lead}} : '-'", 17, id="Lead"); q.cell(x + 350, 94, 120, "Pumps run / wanted", f"={{{S}.NRun}} + ' / ' + {{{S}.NWant}}", 17); q.cell(x + 484, 94, 116, "Available", f"={{{S}.NAvail}} + ' of 3'", 17)
    q.cell(x + 14, 144, 110, "Pumped today", f"={{{S}.TotM3.Today}}.toFixed(0) + ' m³'", 17); q.cell(x + 124, 144, 110, "Energy", f"={{{S}.SpecE}}.toFixed(3)", 17); q.t(x + 124, 188, 100, 18, "kWh/m³ today", 11, C["dim"])
    q.b(x + 234, 158, 128, 40, "Pump down now", f"{S}.OpPdNow", True, id="PdNow"); q.b(x + 370, 158, 106, 40, "Reset", f"{S}.OpReset", True, id="Reset"); q.b(x + 484, 158, 112, 40, "Acknowledge all", "MAIN.Alm.AckAll", True, 13, id="Ack")
    q.card(x, 232, 608, 118, "LEVEL CONTROLLER, SPEED OF THE CONVERTER PUMPS")
    q.number(x + 14, 262, "Set value", f"{S}.LIC.OpSp", 0.5, 1.5, 2, "m")
    q.cell(x + 144, 262, 110, "Speed set value", f"={{{S}.SpdReq}}.toFixed(1) + ' %'", 18, id="Spd"); q.cell(x + 262, 262, 110, "Lowest speed", f"={{{S}.NMin}}.toFixed(1) + ' %'", 18); q.cell(x + 380, 262, 220, "Now", "=" + pick(f"{S}.Phase", ["no converter pump runs", "full speed after a start", "level control", "flush of the main", "forced to 100 %", "held at the lowest", "100 % beside the fixed pump"]), 15)
    p.rect(x + 14, 326, 580, 10, C["chip"], C["line"], 1); p.rect(x + 14, 326, f"={{{S}.Phase}} > 0 ? {{{S}.SpdReq}} * 5.8 : 0", 10, C["accent"]); p.rect(f"={x + 14} + {{{S}.NMin}} * 5.8", 322, 2, 18, AMBER)
    q.card(x, 358, 608, 146, "SET VALUES")
    for i, (label, pin, lo, hi, dig, unit) in enumerate((("Stop", "LStop", 0.45, 1.0, 2, "m"), ("Start 1", "LStart1", 0.6, 1.6, 2, "m"), ("Start 2", "LStart2", 0.7, 1.9, 2, "m"), ("Start 3", "LStart3", 0.8, 2.05, 2, "m"), ("High alarm", "LHigh", 0.9, 2.25, 2, "m"))):
        q.number(x + 14 + i * 118, 386, label, f"{S}.Set_.{pin}", lo, hi, dig, unit)
    q.number(x + 14, 442, "Pump-down at", f"{S}.Set_.PdHour", 0, 23.9, 1, "h")
    q.t(x + 144, 442, 220, 18, "The next duty pump is", 12, C["dim"])
    for i, t in enumerate(("the next in turn", "the one with the fewest hours")):
        p.rect(x + 141 + i * 150, 457, 148 + i * 58, 36, C["accent"], radius=4, when=f"{{{S}.Set_.AltMode}} == {i}")
        q.b(x + 144 + i * 150, 460, 142 + i * 58, 30, t, f"{S}.Set_.AltMode", i, 12, id=f"Alt{i}")
    q.switch(x + 506, 460, 86, 30, "Tariff", f"{S}.TariffOn", "TariffOn", C["accent"])
    q.t(x + 494, 438, 106, 18, "=" + pick(f"{S}.Tariff", ["Price of the hour", "Dear hour", "Cheap hour"]), 12, C["dim"], align="Center")
    q.card(x, 512, 608, 192, "SEQUENCES")
    q.t(x + 14, 538, 200, 20, "Supply", 14, bold=True); q.t(x + 214, 538, 380, 20, f"='pumps allowed now: ' + {{{S}.Pwr.nAllow}}", 12, C["dim"], align="Right")
    q.chips(x + 14, 562, 580, 28, f"{S}.Pwr.nStep", [(0, "Normal"), (1, "No supply"), (2, "Stable 60 s"), (3, "Release"), (4, "Generator")])
    q.t(x + 14, 602, 200, 20, "Pump-down", 14, bold=True)
    q.t(x + 214, 602, 380, 20, "='last one ended by: ' + " + pick(f"{S}.Pd.nEnd", ["none yet", "level", "current", "time", "broken off"]) + f" + ', at ' + {{{S}.LPdLast}}.toFixed(2) + ' m'", 12, C["dim"], align="Right")
    q.chips(x + 14, 626, 580, 28, f"{S}.Pd.nStep", [(0, "Waits"), (1, "Start"), (2, "Pumping down"), (3, "Stop")])
    q.t(x + 14, 666, 580, 24, f"='Flush of the main after 6 h below 90 % speed: ' + {{{S}.FlushAcc}}.toFixed(1) + ' h now, ' + {{{S}.NFlush}} + ' done'", 13, C["dim"])
    q.card(x, 712, 608, 176, "PLANT MODEL: FAULTS FOR TESTS (NOT PART OF A REAL PLANT)")
    M = f"MAIN.Well{n}"
    for i, (label, pin) in enumerate((("Storm", "StormOn"), ("Mains failure", "MainsFail"), ("Transmitter 3 mA", "LtLow"), ("Transmitter frozen", "LtFreeze"), ("High float hangs", "HiStuck"), ("Pump01 trip", "Trip1"), ("Pump02 seal leak", "Seal2"), ("Rag not cleared", "Sticky"))):
        q.switch(x + 16 + i % 4 * 146, 742 + i // 4 * 46, 136, 34, label, f"{M}.{pin}", f"Hk{pin}")
    q.switch(x + 16, 836, 136, 34, "Rag in Pump01", f"{M}.Rag1", "HkRag1", BLUE, f"={{{M}.Rag1}} > 0 ? 0 : 1", f"{{{M}.Rag1}} > 0")
    q.switch(x + 162, 836, 136, 34, "Telemetry cut", f"MAIN.Tlm{n}.Link", "HkLink", BLUE, None, f"!{{MAIN.Tlm{n}.Link}}")
    q.t(x + 310, 836, 288, 34, f"='true level ' + {{{M}.Lvl}}.toFixed(2) + ' m, true inflow ' + {{{M}.QIn}}.toFixed(1) + ' l/s'", 12, C["dim"])
    for i, u in enumerate(s["pumps"]):
        p.use("FpPump" + SUF, FX, FY, FW, FH, when=f"{{~Sel}} == 'S{n}P{i + 1}'", id=f"Fp{i + 1}", Dev=f"{{{S}.P{i + 1}}}", Tag=f"{s['name']}  {u['tag']}", Drive="Frequency converter" if u["vsd"] else "Soft starter, fixed speed")
    return p


def network():
    p = Page("Desktop" + SUF, W, H, C["bg"])
    q = P(p, C)
    topbar(p, "Desktop")
    n = len(ST)
    gap = 24
    w = (W - 32 - gap * n) / (n + 0.75)
    for i, s in enumerate(ST):
        k, x = s["id"], 16 + i * (w + gap)
        R, T = f"MAIN.Tlm{k}.Rx", f"MAIN.Tlm{k}"
        q.card(x, 80, w, 620)
        q.t(x + 18, 92, 220, 34, s["name"], 22, bold=True)
        p.ellipse(x + w - 48, 94, 30, 30, C["off"], C["edge"], 1)
        for prio, col in ((1, RED), (2, AMBER), (3, YELLOW)):
            p.ellipse(x + w - 48, 94, 30, 30, col, C["edge"], 1, when=f"{{{R}.Prio}} == {prio}"); q.t(x + w - 48, 94, 30, 30, str(prio), 15, WHITE if prio == 1 else "#22272d", bold=True, align="Center", when=f"{{{R}.Prio}} == {prio}")
        # level bar, 0 to 3 m
        by, bh = 146, 400
        p.rect(x + 18, by, 64, bh, C["well"], C["line"], 1)
        p.rect(x + 19, f"={by + bh} - Math.max(0, Math.min(3, {{{R}.Lvl}})) * {bh / 3}", 62, f"=Math.max(0, Math.min(3, {{{R}.Lvl}})) * {bh / 3}", C["water"])
        for v, t, col in ((f"{{{R}.LStop}}", "stop", C["dim"]), (f"{{{R}.LStart}}", "start", C["dim"]), (f"{{{R}.LHigh}}", "high", RED), (str(LV["weir_crest"]), "weir", C["dim"])):
            yy = f"={by + bh} - {v} * {bh / 3}"              # the levels in force, as the station sent them
            p.rect(x + 18, yy, 70, 1.5, col, id=f"Mark{t.title()}{k}"); q.t(x + 91, yy + " - 9", 40, 18, t, 11, col)
        cx = x + 140
        q.cell(cx, 144, 180, "Level", f"={{{R}.Lvl}}.toFixed(2) + ' m'", 28, C["val"], id=f"Lvl{k}")
        q.pill(cx, 208, w - 160, 36, f"{R}.State", S_STATE, 16, id=f"State{k}")
        q.t(cx, 254, 100, 18, "Pumps", 12, C["dim"])
        for j in range(3):
            p.two(p.ellipse, cx + j * 44, 276, 36, 36, when=f"{{{R}.NRun}} > {j}", on=C["on"], off=C["off"], stroke=C["edge"], line=1.5)
            p.polygon(cx + j * 44 + 8, 282, 20, 19, [(10, 0), (20, 18), (0, 18)], C["tri"], C["edge"], 1)
        q.t(cx, 316, w - 160, 20, f"={{{R}.NRun}} + ' run' + ({{{R}.NFault}} > 0 ? ', ' + {{{R}.NFault}} + ' with a fault' : '')", 13)
        q.cell(cx, 346, 120, "Flow", f"={{{R}.Flow}}.toFixed(1) + ' l/s'", 22, C["val"]); q.cell(cx, 400, 120, "Pressure", f"={{{R}.Press}}.toFixed(0) + ' kPa'", 20)
        q.cell(cx, 452, 100, "Pumped today", f"={{{R}.M3Day}}.toFixed(0) + ' m³'", 18); q.cell(cx + 108, 452, 100, "Energy today", f"={{{R}.KwhDay}}.toFixed(0) + ' kWh'", 18)
        q.t(cx, 516, w - 160, 24, f"='Data ' + {{{T}.Age}}.toFixed(0) + ' s old'", 13, C["dim"], id=f"Age{k}")
        # hold symbol: two bars on a round ground
        with p.group(x + w - 98, 90, 40, 40, when=f"{{{R}.State}} == 3", id=f"HoldSign{k}"):
            p.ellipse(1, 1, 36, 36, AMBER, C["edge"], 1); p.rect(12, 10, 5, 18, "#22272d"); p.rect(21, 10, 5, 18, "#22272d")
        p.rect(x + 1, 134, w - 2, 420, C["cover"], when=f"{{{T}.Stale}}")
        p.rect(x + 30, 316, w - 60, 52, RED, radius=4, when=f"{{{T}.Stale}}"); q.t(x + 30, 316, w - 60, 52, f"='NO DATA FOR ' + ({{{T}.Age}} / 60).toFixed(0) + ' min'", 17, WHITE, bold=True, align="Center", when=f"{{{T}.Stale}}", id=f"Stale{k}")
        q.t(x + 18, 560, w - 36, 22, f"={{{R}.Prio}} == 0 ? 'No alarm' : 'Alarm, priority ' + {{{R}.Prio}}", 14, C["dim"])
        q.b(x + 18, 594, w - 36, 46, f"Open {s['name']}", None, p.open_view(f"Station{k}" + SUF), 16, id=f"Open{k}")
        # the main to the next one
        ax, bx = x + w * 0.62, x + w + gap + w * 0.3
        for r in ((ax, 700, 10, 60), (ax, 752, bx - ax + 10, 10), (bx, 700, 10, 60)):
            p.rect(*r, C["pipe"])
        flow(p, [(ax + 5, 702), (ax + 5, 757), (bx + 5, 757), (bx + 5, 702)], f"{{{R}.Flow}} > 1", C["mark"], 1.0, 48)
        q.t(ax, 768, bx - ax + 10, 22, f"={{{R}.Flow}} > 1 ? {{{R}.Flow}}.toFixed(0) + ' l/s' : 'no flow'", 13, C["dim"], align="Center")
    x, w4 = 16 + n * (w + gap), w * 0.75
    q.card(x, 80, w4, 620)
    q.t(x + 18, 92, w4 - 30, 34, "Treatment plant", 22, bold=True)
    q.cell(x + 18, 144, w4 - 36, "Inflow from the stations", f"={{MAIN.Tlm{ST[-1]['id']}.Rx.Flow}}.toFixed(1) + ' l/s'", 28, C["val"])
    q.t(x + 18, 230, w4 - 36, 24, "Alarms of the network", 14, bold=True)
    q.t(x + 18, 260, w4 - 36, 24, "={MAIN.Alm.nAct} + ' active'", 15); q.t(x + 18, 286, w4 - 36, 24, "={MAIN.Alm.nUnack} + ' not acknowledged'", 15)
    q.b(x + 18, 330, w4 - 36, 44, "Alarm list", None, p.open_view("Alarms" + SUF), 15, id="OpenAlarms")
    q.t(x + 18, 400, w4 - 36, 110, "The tiles show what came by telemetry. A station without data for 180 s turns grey; it goes on pumping by itself.", 13, C["dim"], word_wrap=True)
    # newest alarms
    q.card(16, 800, W - 32, 88)
    q.t(30, 806, 600, 26, "No alarms", 14, C["dim"], when="{MAIN.Alm.Line1.Prio} == 0")
    for k in (1, 2, 3):
        alarm_line(q, k, 30, 806 + (k - 1) * 26, 24, 14, key="N")
    q.t(1290, 858, 280, 24, "more in the alarm list", 14, C["dim"], align="Right", when="{MAIN.Alm.Line4.Prio} > 0", id="MoreAlarms")
    return p


def alarm_line(q, k, x, y, h, size, key=""):
    a = f"MAIN.Alm.Line{k}"
    q.p.rect(x - 4, y - 1, h + 4, h + 2, q.c["ink"], radius=3, when=f"{{{a}.Unack}} && {{MAIN.Alm.Flash}}")
    for prio, col in ((1, RED), (2, AMBER), (3, YELLOW)):
        q.p.rect(x, y + 3, h - 4, h - 6, col, q.c["edge"], 1, radius=2, when=f"{{{a}.Prio}} == {prio}")
        q.t(x, y, h - 4, h, str(prio), size - 2, WHITE if prio == 1 else "#22272d", bold=True, align="Center", when=f"{{{a}.Prio}} == {prio}")
    q.t(x + 40, y, 170, h, f"={{{a}.Prio}} > 0 ? 'day ' + {{{a}.Day}} + '  ' + {{{a}.Time_}} : ''", size, q.c["dim"])
    q.t(x + 220, y, 210, h, f"={{{a}.Tag}}", size, bold=True, id=f"AlTag{key}{k}")
    q.t(x + 440, y, 560, h, f"={{{a}.Text}}", size, id=f"AlText{key}{k}")
    q.t(x + 1010, y, 420, h, f"={{{a}.Prio}} == 0 ? '' : ({{{a}.Act}} ? 'active' : 'gone') + ({{{a}.Unack}} ? ', not acknowledged' : ', acknowledged')", size, q.c["dim"])


def alarms():
    p = Page("Alarms" + SUF, W, H, C["bg"])
    q = P(p, C)
    topbar(p, "Alarms")
    q.card(16, 72, W - 32, 816)
    q.t(34, 84, 900, 34, "Alarm list: not acknowledged first, then by priority, then the newest", 18, bold=True)
    q.b(1390, 84, 176, 42, "Acknowledge all", "MAIN.Alm.AckAll", True, 15, id="AckAll")
    for x, t in ((34, "Prio"), (78, "Model time"), (258, "Where"), (478, "What"), (1048, "State")):
        q.t(x, 138, 200, 22, t, 13, C["dim"], bold=True)
    for k in range(1, 13):
        y = 166 + (k - 1) * 48
        p.rect(34, y, W - 68, 1, C["line"])
        alarm_line(q, k, 38, y + 10, 30, 16)
    q.t(34, 758, 1530, 110, "Priority 1: call somebody out (overflow, high level, high float, no pump, mains failure without generator). Priority 2: this working day (pump fault, blocked, thermal lockout, dry run, transmitter, flow meter, mains, "
        "communication, storm, capacity 25 % down). Priority 3: plan it (capacity 15 % down, seal leak, holding back, start limit, dry run that retries).", 13, C["dim"], word_wrap=True)
    return p


def kpi():
    p = Page("Kpi" + SUF, W, H, C["bg"])
    q = P(p, C)
    topbar(p, "Kpi")
    rows = [("Pumped today", "TotM3.Today", 1, "m³"), ("Pumped yesterday", "TotM3.Prev", 1, "m³"), ("Inflow today, estimated", "TotIn.Today", 1, "m³"), ("Energy today", "TotKwh.Today", 2, "kWh"), ("Energy yesterday", "TotKwh.Prev", 2, "kWh"),
            ("Specific energy today", "SpecE", 3, "kWh/m³"), ("Specific energy yesterday", "SpecEPrev", 3, "kWh/m³")]
    q.card(16, 72, W - 32, 520)
    cx = [360 + i * (1210 / len(ST)) for i in range(len(ST))]
    for i, s in enumerate(ST):
        q.t(cx[i], 84, 300, 32, s["name"], 20, bold=True)
    y = 124
    for label, sym, dig, unit in rows:
        p.rect(34, y, W - 68, 1, C["line"]); q.t(34, y + 4, 300, 30, label, 15, C["dim"])
        for i, s in enumerate(ST):
            q.t(cx[i], y + 4, 130, 30, f"={{MAIN.St{s['id']}.{sym}}}.toFixed({dig})", 19, bold=True, align="Right"); q.t(cx[i] + 138, y + 6, 80, 28, unit, 13, C["dim"])
        y += 38
    for label, sym, dig in (("Run hours, Pump01 / 02 / 03", "RunHrs", 1), ("Starts today", "StartsDay", 0), ("Starts in total", "Starts", 0), ("Capacity, % of the baseline", "CapRel", 0), ("Cleaning cycles in total", "RagTot", 0)):
        p.rect(34, y, W - 68, 1, C["line"]); q.t(34, y + 4, 310, 30, label, 15, C["dim"])
        for i, s in enumerate(ST):
            for j in range(3):
                q.t(cx[i] + j * 100, y + 4, 92, 30, (f"={{MAIN.St{s['id']}.P{j + 1}.{sym}}} > 0 ? {{MAIN.St{s['id']}.P{j + 1}.{sym}}}.toFixed({dig}) : '-'" if sym == "CapRel" else f"={{MAIN.St{s['id']}.P{j + 1}.{sym}}}.toFixed({dig})"), 17, bold=True, align="Right")
        y += 38
    q.card(16, 604, W - 32, 216, "OVERFLOWS, FOR THE ENVIRONMENTAL REPORT (THE LAST THREE OF EACH STATION)")
    cw = (W - 68) / len(ST)
    clock = "('0' + Math.floor({%s} / 3600)).slice(-2) + ':' + ('0' + Math.floor({%s} / 60) %% 60).slice(-2)"
    for i, s in enumerate(ST):
        x = 34 + i * cw
        q.t(x, 634, 260, 26, f"='{s['name']}: ' + {{MAIN.St{s['id']}.Ovf.N}} + ' in all' + ({{MAIN.St{s['id']}.Ovf.Act}} ? ', one now' : '')", 15, bold=True)
        for j, (t, w) in enumerate((("Day", 40), ("Start", 60), ("End", 60), ("Duration", 90), ("Volume", 100))):
            q.t(x + (0, 50, 120, 190, 290)[j], 666, w, 20, t, 12, C["dim"], bold=True)
        for k in (1, 2, 3):
            o, y = f"MAIN.St{s['id']}.Ovf.Log{k}", 690 + (k - 1) * 40
            on = f"{{{o}.Day}} > 0"
            for j, (e, w) in enumerate(((f"{{{o}.Day}} + ''", 40), (clock % (f"{o}.Start", f"{o}.Start"), 60), (clock % (f"{o}.End_", f"{o}.End_"), 60), (f"({{{o}.Dur}} / 60).toFixed(0) + ' min'", 90),
                                        (f"{{{o}.NoVol}} ? 'not known' : {{{o}.Vol}}.toFixed(1) + ' m³'", 100))):
                q.t(x + (0, 50, 120, 190, 290)[j], y, w, 28, "=" + e, 15, when=on)
    return p


def trends():
    p = Page("Trends" + SUF, W, H, C["bg"])
    q = P(p, C)
    topbar(p, "Trends")
    col = ["#5aa9ff", "#2fd27a", "#ff9a4a"] if C is THEME[3] else [BLUE, "#2e9e5b", "#c2571a"]
    look = dict(ink=C["dim"], ground=C["card"])
    q.card(16, 72, W - 32, 268, "LEVEL, m (the last 24 min of real time: at x60 this is 24 h of the plant)")
    p.trend(24, 100, W - 48, 236, [(f"MAIN.St{s['id']}.LIT.Pv", s["name"], col[i], "Y") for i, s in enumerate(ST)], [("Y", "m", 0, 3, "Left")], span="PT24M", **look, id="TrLvl")
    q.card(16, 348, W - 32, 268, "FLOW IN THE RISING MAIN, l/s")
    p.trend(24, 376, W - 48, 236, [(f"MAIN.St{s['id']}.F.Flow", s["name"], col[i], "Y") for i, s in enumerate(ST)], [("Y", "l/s", 0, 100, "Left")], span="PT24M", **look, id="TrFlow")
    q.card(16, 624, W - 32, 264, "CAPACITY OF THE PUMPS OF STATION 1, % OF THE BASELINE (0 until ten starts are measured)")
    p.trend(24, 652, W - 48, 232, [(f"MAIN.St{ST[0]['id']}.P{j}.CapRel", f"Pump0{j}", col[j - 1], "Y") for j in (1, 2, 3)], [("Y", "%", 60, 110, "Left")], span="PT24M", **look, id="TrCap")
    return p


def styles():
    p = Page("Styles" + SUF, W, H, C["bg"])
    topbar(p, "Styles")
    for i, c in THEME.items():
        x = 12 + (i - 1) * 530
        p.rect(x, 72, 516, 816, c["bg"], c["line"], 1)
        p.text(x + 14, 84, 490, 32, c["name"], size=18, bold=True, color=c["ink"])
        p.rect(x + 8, 124, 500, 470, c["card"], c["line"], 1, radius=6)
        picture(p, c, ST[0], x + 10, 128, 0.53, click=False, key=f"L{i}")
        q = P(p, c)
        q.card(x + 8, 606, 500, 270, "STATION")
        q.pill(x + 24, 636, 220, 38, "MAIN.St1.State", S_STATE, 17)
        q.cell(x + 264, 632, 110, "Pumps", "={MAIN.St1.NRun} + ' run'", 19); q.cell(x + 384, 632, 116, "Flow", "={MAIN.St1.F.Flow}.toFixed(1) + ' l/s'", 19, c["val"])
        q.t(x + 24, 692, 200, 20, "Supply", 13, bold=True); q.chips(x + 24, 716, 468, 28, "MAIN.St1.Pwr.nStep", [(0, "Normal"), (1, "No supply"), (2, "Stable 60 s"), (3, "Release"), (4, "Generator")], 11)
        for j, (t, col) in enumerate(P_STATE[:6]):
            xx = x + 24 + j % 3 * 158
            p.ellipse(xx, 764 + j // 3 * 46, 34, 34, c.get(col, col), c["edge"], 2); p.polygon(xx + 7, 769 + j // 3 * 46, 20, 19, [(10, 0), (20, 18), (0, 18)], c["tri"], c["edge"], 1); q.t(xx + 42, 764 + j // 3 * 46, 110, 34, t, 14)
    return p


def pages():
    faceplate()
    return [network()] + [station(s) for s in ST] + [kpi(), trends(), alarms(), styles()]


if __name__ == "__main__":
    views = pages()
    if LIGHT:
        C, SUF = THEME[LIGHT], "Light"
        views += pages()
    for v in views:
        v.save()
    a = views[0]                                             # one list of symbols for all pages
    for v in views[1:]:
        a.symbols |= v.symbols
        a.history.update(v.history)
        a.locals.update(v.locals)
    (Path(sys.argv[1]) / "symbols.json").write_text(json.dumps({"plc": a.plc, "symbols": sorted(a.symbols), "history": a.history, "locals": a.locals}, indent=1) + "\n")
