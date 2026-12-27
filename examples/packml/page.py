"""The operator pages of the bottling line: tc.sh hmi page.py <AMS NetId>
Desktop = line overview; a click on a machine opens the one pop-up that all machines share (page_face.py). Oee = bars, Pareto chart, hours against the
target. Shift = this shift and the last six. Events = the log. Styles = the line in three numbered looks; STYLE is the one in use.
Every page is there twice, dark and light (names ending in Light), from the same drawing code; the browser keeps the choice."""
import json
import sys
from pathlib import Path

from hmi_page import Page

import page_face

HERE = Path(__file__).parent
STYLE = 1                                                       # 1, 2 or 3
LOOK = "packml.look"                                            # where the browser keeps the choice dark or light
MACH = json.loads((HERE / "machines.json").read_text())["machines"]
PROD = json.loads((HERE / "products.json").read_text())["products"]
W, H = 1600, 900
WHITE, INK, CLEAR = "#ffffff", "#16202a", "rgba(0,0,0,0)"
DARK = dict(bg="#0e1217", card="#19202a", line="#34404d", ink="#f1f4f7", dim="#9aa6b2", val="#7fd0ff", well="#0b0f14", belt="#56616d", accent="#1897a6", btn="#c9d0d7", box="#0b0f14", bottle="#7fd0ff", part="#0e1217", bar="#2f9fd0", bad="#f0922b")
PALE = dict(bg="#eef1f4", card="#ffffff", line="#d3d9df", ink="#1e252b", dim="#66707a", val="#2f6fd0", well="#e4e9ee", belt="#aab2ba", accent="#0f8b8d", btn="#e3e8ed", box="#ffffff", bottle="#2f6fd0", part="#ffffff", bar="#2b7fa8", bad="#d9731a")
# colour of the state: 1 Execute, 2 Idle and Complete, 3 Suspended, 4 Held, 5 Stopped, 6 Aborted; all of them carry dark ink
COLOR = ["#35c46a", "#8cc8f0", "#f2d024", "#f0922b", "#98a3ae", "#ee6a5f"]
LOOKS = {1: ("1  Block filled with the colour of the state", COLOR), 2: ("2  Grey, colour only for what is not normal", ["#dfe5ea", "#b9c7d2", "#f2d024", "#f0922b", "#8b96a1", "#ee6a5f"]),
         3: ("3  Machine drawn on the card, colour as a band and a frame", COLOR)}
C, SUF, LIT, FACE = {}, "", False, 3
PAGES = [("Desktop", "Line"), ("Oee", "OEE"), ("Shift", "Shift report"), ("Events", "Events"), ("Styles", "Styles")]
CAP = {b["id"]: b["cap"] for b in json.loads((HERE / "line.json").read_text())["buffers"]}
LINESTATE = [(1, (6,)), (2, (4, 16, 17)), (3, (5, 13, 14)), (4, (10, 11, 12)), (5, (0, 2, 3, 7, 15)), (6, (1, 8, 9))]


def theme(light):
    return dict(PALE if light else DARK)


def minutes(sym):
    return f"Math.floor({{{sym}}} / 60) + ':' + ('0' + {{{sym}}} % 60).slice(-2)"


class P:
    """drawing helpers with a theme on top of a page"""

    def __init__(self, page, c):
        self.p, self.c = page, c

    def card(self, x, y, w, h):
        self.p.rect(x, y, w, h, self.c["card"], self.c["line"], 1, radius=8)

    def t(self, x, y, w, h, text, size=14, color=None, **k):
        self.p.text(x, y, w, h, text, size=size, color=color or self.c["ink"], **k)

    def b(self, x, y, w, h, text, symbol, value, size=13, **k):
        self.p.button(x, y, w, h, text, symbol, value, size=size, **{"fill": self.c["btn"], **k})

    def bar(self, x, y, w, h, sym, color=None, top=100):
        """a bar from the left; sym in % of top"""
        self.p.rect(x, y, w, h, self.c["well"], self.c["line"], 1)
        self.p.rect(x + 1, y + 1, f"=Math.max(0, Math.min({w - 2}, {{{sym}}} * {(w - 2) / top:.4f}))", h - 2, color or self.c["bar"])


# ------------------------------------------------------------------------------------------------------- bar on every page
def topbar(p, current):
    p.rect(0, 0, W, 60, "#1f2a35")
    p.text(16, 14, 150, 32, "Bottling line", size=20, bold=True, color=WHITE)
    for i, (view, label) in enumerate(PAGES):
        x = 170 + i * 118
        if view == current:
            p.rect(x, 12, 112, 36, "#0f8b8d", radius=4)
            p.text(x, 12, 112, 36, label, size=15, bold=True, color=WHITE, align="Center")
        else:
            p.button(x, 12, 112, 36, label, None, p.open_view(view + SUF), size=15, id=f"To{view}Of{current}")
    other = "" if SUF else "Light"
    p.button(780, 12, 110, 36, "Dark mode" if SUF else "Light mode", None, f"localStorage.setItem('{LOOK}', '{'dark' if SUF else 'light'}'); " + p.open_view(current + other), size=14, id=f"Look{current}")
    if current == "Desktop" and not SUF:                        # the first page goes on to the light one when that was chosen
        js = f"if (localStorage.getItem('{LOOK}') === 'light') {{ setTimeout(function () {{ {p.open_view('DesktopLight')} }}, 0); }}"
        p.rect(0, 0, 1, 1, "#1f2a35", id="Start", scripts={"trigger": [{"event": "Start.onAttached", "actions": [{"objectType": "JavaScript", "active": True, "sourceLines": [js]}]}]})
    p.text(920, 6, 230, 18, "{MAIN.View.ShiftText}", size=12, color="#afbbc6")
    p.text(920, 24, 230, 30, "{MAIN.View.Clock}", size=19, bold=True, color=WHITE, id="ClockText")
    p.text(1160, 6, 120, 18, "Time factor", size=12, color="#afbbc6")
    p.text(1160, 24, 70, 30, "x {MAIN.Clock.Warp}", size=19, bold=True, color=WHITE)
    for i, k in enumerate((1, 10, 50)):
        x = 1240 + i * 56
        p.rect(x - 3, 11, 56, 38, "#0f8b8d", radius=4, when=f"{{MAIN.Clock.Warp}} == {k}")
        p.button(x, 14, 50, 32, f"x{k}", "MAIN.Clock.Warp", k, size=13, id=f"Warp{k}Of{current}")
    alarm = " || ".join(f"{{MAIN.Lin.{m['id']}.Pg.Group}} == 4 || {{MAIN.Lin.{m['id']}.Pg.Group}} == 6 || {{MAIN.Lin.{m['id']}.Pg.A1}} != ''" for m in MACH)
    p.rect(1430, 14, 154, 32, "#35c46a", radius=16, when=f"!({alarm})"); p.text(1430, 14, 154, 32, "NO ALARM", size=14, bold=True, align="Center", color=INK, when=f"!({alarm})")
    p.rect(1430, 14, 154, 32, "#ee6a5f", radius=16, when=alarm); p.text(1430, 14, 154, 32, "ALARM", size=14, bold=True, align="Center", color=INK, when=alarm, id=f"Alarm{current}")


# ------------------------------------------------------------------------------------------------------------ line picture
def drawing(p, kind, x, y, w, ink, part):
    """what the machine does, as a simple drawing 60 high"""
    m = x + w // 2
    if kind == "fill":                                          # valves over bottles
        p.rect(m - 78, y, 156, 10, ink, radius=3)
        for i in range(6):
            a = m - 70 + i * 26
            p.rect(a + 3, y + 10, 4, 10, ink); p.rect(a + 2, y + 24, 6, 8, part, ink, 1); p.rect(a - 2, y + 32, 14, 26, part, ink, 2, radius=3)
            p.rect(a, y + 56 - 3 * (i + 1), 10, 3 * (i + 1), ink)
    elif kind == "cap":                                         # head that comes down, caps on
        for i in range(4):
            a = m - 58 + i * 34
            p.rect(a + 4, y + (6 if i % 2 else 0), 6, 14, ink); p.rect(a, y + (16 if i % 2 else 10), 14, 7, ink, radius=2)
            p.rect(a, y + 30, 14, 28, part, ink, 2, radius=3)
    elif kind == "label":                                       # reel, web, bottles with labels
        p.ellipse(m - 80, y, 46, 46, part, ink, 3); p.ellipse(m - 64, y + 16, 14, 14, ink)
        p.polyline(m - 80, y, 160, 60, [(24, 46), (84, 46)], ink, 3)
        for i in range(3):
            a = m + 6 + i * 26
            p.rect(a, y + 14, 16, 44, part, ink, 2, radius=4); p.rect(a + 1, y + 30, 14, 14, ink)
    else:                                                       # a case with bottles
        p.rect(m - 60, y + 18, 120, 42, part, ink, 3)
        for i in range(6):
            p.rect(m - 52 + i * 18, y + 4, 12, 24, part, ink, 2, radius=3)
        p.rect(m - 57, y + 30, 114, 27, ink)


def bottles(p, x, y, w, color, sym):
    """bottles on a belt: they stand, or move at one of three paces"""
    n = w // 16 + 2
    marks = "".join(f'<rect x="{i * 16 - 13}" y="5" width="9" height="19" rx="2" fill="{color}"/><rect x="{i * 16 - 10}" y="1" width="3" height="5" fill="{color}"/>' for i in range(n))
    svg = '    <svg width="{w}" height="26" style="display:block;pointer-events:none;overflow:hidden"><g>{m}{a}</g></svg>'
    for k, dur in ((0, None), (1, 1.0), (2, 0.55), (3, 0.35)):
        a = f'<animateTransform attributeName="transform" type="translate" from="0 0" to="16 0" dur="{dur}s" repeatCount="indefinite"/>' if dur else ""
        p.html(x, y, w, 26, svg.format(w=w, m=marks, a=a), when=f"{sym[0]} == {k} && {sym[1]}")


def picture(p, c, x, y, style, key="", hot=False):
    """the line, 1560 x 250"""
    q, colors = P(p, c), LOOKS[style][1]
    bw, cw = 232, 122
    q.t(x, y + 74, 62, 20, "Source", 14, bold=True, align="Center")
    p.rect(x + 4, y + 96, 54, 62, c["belt"], c["line"], 1, radius=4)
    q.t(x + 4, y + 96, 54, 62, "={MAIN.Lin.SrcRun} ? 'ON' : 'OFF'", 16, WHITE if not LIT else INK, bold=True, align="Center", id=f"Src{key}" if key == "" else None)
    q.t(x - 6, y + 160, 74, 20, "={MAIN.Lin.SrcRun} ? {MAIN.Lin.SrcSpd}.toFixed(0) + ' /min' : ''", 13, c["dim"], align="Center")
    for i, m in enumerate(MACH):
        s = f"MAIN.Lin.{m['id']}.Pg"
        cx = x + 66 + i * (bw + cw + 8)
        bx = cx + cw + 4
        # conveyor with its fill bar
        q.t(cx, y + 72, cw, 22, f"{m['buf_in']}   {{{s}.nBuf}} / {CAP[m['buf_in']]}", 13, align="Center", id=f"Buf{m['buf_in']}" if key == "" else None)
        q.bar(cx, y + 96, cw, 12, f"{s}.BufPct", c["bar"])
        bottles(p, cx, y + 118, cw, c["bottle"], (f"{{{s}.Flow}}", f"{{{s}.nBuf}} > 0"))
        p.rect(cx, y + 144, cw, 7, c["belt"]); [p.ellipse(cx + 6 + j * 26, y + 152, 9, 9, c["belt"]) for j in range(5)]
        # the block
        if style == 3:
            p.rect(bx, y, bw, 246, c["card"], c["line"], 1, radius=8)
            for g, col in enumerate(colors, 1):
                on = f"{{{s}.Group}} == {g}"
                p.rect(bx, y, bw, 246, CLEAR, col, 3, radius=8, when=on); p.rect(bx, y, bw, 66, col, radius=8, when=on)
            low = c["ink"]
        else:
            for g, col in enumerate(colors, 1):
                p.rect(bx, y, bw, 246, col, c["line"], 1, radius=8, when=f"{{{s}.Group}} == {g}")
            low = INK
        p.html(bx, y, bw, 246, f'    <svg width="{bw}" height="246" style="display:block;pointer-events:none"><rect x="3" y="3" width="{bw - 6}" height="240" rx="7" fill="none" stroke="{WHITE if not LIT else "#1e252b"}" stroke-width="5">'
               '<animate attributeName="stroke-opacity" values="0.1;1;0.1" dur="1.6s" repeatCount="indefinite"/></rect></svg>', when=f"{{{s}.Acting}}")
        q.t(bx + 12, y + 6, 130, 28, m["id"], 20, INK, bold=True)
        q.t(bx + 120, y + 8, bw - 132, 24, f"={{{s}.Mode}} == 1 ? '' : {{{s}.Mode}} == 2 ? 'Maintenance' : 'Manual'", 13, INK, align="Right")
        q.t(bx + 12, y + 34, bw - 24, 28, f"{{{s}.StateText}}", 19, INK, id=f"State{m['id']}{key}")
        drawing(p, m["kind"], bx, y + 76, bw, low, c["part"] if style == 3 else WHITE)
        q.t(bx + 12, y + 142, 120, 40, f"={{{s}.Speed}}.toFixed(0)", 32, low, bold=True, id=f"Speed{m['id']}{key}")
        q.t(bx + 92, y + 150, bw - 104, 28, f"='/ ' + {{{s}.SetSpeed}}.toFixed(0) + ' per min'", 14, low, align="Right")
        q.t(bx + 12, y + 184, bw - 24, 24, f"={{{s}.nTot}} + ' made,  ' + {{{s}.nBad}} + ' rejected'", 14, low)
        # starved: an arrow at the infeed side; blocked: at the outfeed
        q.t(bx + 12, y + 212, bw - 24, 26, f"={{{s}.State}} == 6 || {{{s}.State}} == 3 ? '' : {{{s}.Reason}}", 14, low, bold=True, id=f"Why{m['id']}{key}")
        held = f"({{{s}.Group}} == 3)"
        p.polygon(bx - 26, y + 6, 30, 40, [(0, 12), (14, 12), (14, 0), (30, 20), (14, 40), (14, 28), (0, 28)], "#f2d024", INK, 1, when=f"{held} && {{{s}.Reason}} == 'Starved'")
        p.polygon(bx + bw - 4, y + 6, 30, 40, [(0, 0), (6, 0), (6, 40), (0, 40)], "#f2d024", INK, 1, when=f"{held} && {{{s}.Reason}} == 'Blocked'")
        p.polygon(bx + bw + 4, y + 6, 30, 40, [(30, 12), (16, 12), (16, 0), (0, 20), (16, 40), (16, 28), (30, 28)], "#f2d024", INK, 1, when=f"{held} && {{{s}.Reason}} == 'Blocked'")
        if hot:
            p.button(bx, y, bw, 246, "", None, page_face.popup(p, FACE, "Desktop" + SUF, s, m), fill=CLEAR, border_width={"left": 0, "right": 0, "top": 0, "bottom": 0}, id=f"Go{m['id']}")


# ------------------------------------------------------------------------------------------------------------------- views
def linepill(p, x, y, w, h, id=None):
    for g, states in LINESTATE:
        p.rect(x, y, w, h, COLOR[g - 1], radius=h // 2, when=" || ".join(f"{{MAIN.Lin.nState}} == {s}" for s in states))
    p.text(x, y, w, h, "{MAIN.View.StateText}", size=20, bold=True, align="Center", color=INK, id=id)


def overview():
    p = Page("Desktop" + SUF, W, H, C["bg"])
    p.local("Ask", ""), p.local("Sel", "")
    q = P(p, C)
    topbar(p, "Desktop")
    q.card(12, 70, 1576, 118)
    linepill(p, 26, 82, 200, 40, id="LineState")
    q.t(240, 80, 330, 26, "{MAIN.View.StepText}", 17, bold=True, id="LineStep")
    q.t(240, 104, 330, 22, "={MAIN.View.PDText} != '' ? 'Planned downtime: ' + {MAIN.View.PDText} : {MAIN.Lin.Order} ? 'Order in work' : 'No order'", 14, C["dim"], id="LineOrder")
    n = "MAIN.Lin.OpCmd"
    for i, (t, v, w) in enumerate((("START", 1, 96), ("RUN-OUT", 2, 96), ("STOP", 3, 96), ("CLEAR", 5, 96), ("NO ORDER", 7, 96))):
        q.b(26 + i * 102, 136, w, 42, t, n, v, 15, id=f"Line{v}")
    q.b(536, 136, 130, 42, "E-STOP", "~Ask", "Stop", 16, fill="#c2362c", color=WHITE, id="LineE", when="{~Ask} != 'Stop'")
    q.b(536, 136, 130, 42, "Sure? Abort all", n, 4, 15, fill="#ffffff", color="#c2362c", id="LineSure", when="{~Ask} == 'Stop'", also=[("~Ask", "")])
    q.t(680, 136, 330, 42, "={MAIN.View.WhyText} != '' ? 'Refused: ' + {MAIN.View.WhyText} : ''", 13, C["dim"], id="LineWhy")
    q.t(590, 80, 200, 22, "Product on the line", 13, C["dim"]); q.t(590, 100, 200, 30, "{MAIN.View.ProdName}", 24, C["val"], bold=True, id="LineProd")
    q.t(760, 80, 250, 22, "Changeover to", 13, C["dim"])
    for i, m in enumerate(PROD):
        p.rect(757 + i * 52, 99, 50, 34, C["accent"], radius=4, when=f"{{MAIN.Lin.OpProd}} == {m['id']}")
        q.b(760 + i * 52, 102, 44, 28, m["name"], "MAIN.Lin.OpProd", m["id"], 15, id=f"Prod{m['name']}")
    q.b(922, 102, 130, 28, "CHANGEOVER", n, 6, 13, id="Line6")
    # OEE of the line, this shift and the running hour
    for i, (t, k) in enumerate((("OEE", "Oee"), ("Availability", "A"), ("Performance", "P"), ("Quality", "Q"))):
        x = 1070 + i * 130
        q.t(x, 78, 126, 20, t, 13, C["dim"]); q.t(x, 98, 126, 38, f"={{MAIN.View.LineOee.{k}}}.toFixed(1) + ' %'", 25 if i == 0 else 21, C["val"] if i == 0 else None, bold=True, id=f"L{k}")
        q.t(x, 136, 126, 20, f"='this hour ' + {{MAIN.View.HourOee.{k}}}.toFixed(1)", 13, C["dim"])
    q.t(1070, 158, 510, 22, "={MAIN.View.LineOee.nGood} + ' good bottles this shift, ' + {MAIN.View.LineOee.nTot} + ' counted at the machine of the line rate'", 13, C["dim"])
    picture(p, C, 20, 202, STYLE, hot=True)
    # one card per machine
    for i, m in enumerate(MACH):
        s, x, y, w = f"MAIN.Lin.{m['id']}.Pg", 12 + i * 396, 466, 388
        q.card(x, y, w, 422)
        q.t(x + 14, y + 8, 150, 28, m["id"], 18, bold=True)
        q.t(x + 170, y + 8, w - 184, 28, "=" + f"{{{s}.StateText}} + ' ' + {minutes(s + '.Secs')}", 14, C["dim"], align="Right")
        for k, (t, f, a) in enumerate((("Speed", "Speed", C["bar"]), ("Set value", "SetSpeed", C["accent"]))):
            q.t(x + 14, y + 44 + k * 28, 76, 22, t, 13, C["dim"])
            top = f"Math.max({{{s}.Design}}, 1)"
            p.rect(x + 92, y + 48 + k * 28, 190, 14, C["well"], C["line"], 1); p.rect(x + 93, y + 49 + k * 28, f"=Math.max(0, Math.min(188, {{{s}.{f}}} * 188 / {top}))", 12, a)
            q.t(x + 288, y + 44 + k * 28, 88, 22, f"={{{s}.{f}}}.toFixed(0) + ' /min'", 14, bold=True, align="Right")
        for k, (t, f) in enumerate((("OEE", "Oee"), ("A", "A"), ("P", "P"), ("Q", "Q"))):
            q.t(x + 14 + k * 92, y + 106, 88, 18, t, 12, C["dim"]); q.t(x + 14 + k * 92, y + 124, 88, 28, f"={{{s}.{f}}}.toFixed(1) + ' %'", 17, C["val"] if k == 0 else None, bold=True)
        rows = [("Made, rejected", f"={{{s}.nTot}} + ' , ' + {{{s}.nBad}}"), ("Stop reason", f"={{{s}.State}} == 6 ? 'none' : {{{s}.Reason}}")] + \
               {"fill": [("Fills, missed pockets", f"={{{s}.K1}} + ' , ' + {{{s}.K2}}")], "cap": [("Bad torques in a row", f"{{{s}.K1}}")], "label": [("Labels on the reel", f"{{{s}.K1}}")],
                "pack": [("Cases, bottles in the open one", f"={{{s}.K1}} + ' , ' + {{{s}.K2}}")]}[m["kind"]] + [("Unplanned stops, min between", f"={{{s}.Stops}} + ' , ' + {{{s}.Mtbs}}.toFixed(1)")]
        for k, (t, e) in enumerate(rows):
            q.t(x + 14, y + 164 + k * 28, 200, 24, t, 13, C["dim"]); q.t(x + 180, y + 164 + k * 28, w - 194, 24, e, 15, bold=True, align="Right", id=f"Row{k}{m['id']}")
        # alarm lamps
        for k, (f, col) in enumerate((("A1", "#ee6a5f"), ("A2", "#ee6a5f"), ("W1", "#f2d024"))):
            yy = y + 286 + k * 32
            p.two(p.ellipse, x + 16, yy + 5, 16, 16, when=f"{{{s}.{f}}} != ''", on=col, off=C["well"], stroke=C["line"], line=1)
            q.t(x + 42, yy, w - 56, 26, f"={{{s}.{f}}} != '' ? {{{s}.{f}}} : '{'No warning' if f == 'W1' else '-' if f == 'A2' else 'No alarm'}'", 14, id=f"{f}{m['id']}")
        q.t(x + 14, y + 386, w - 28, 24, f"{{{s}.Refusal}}", 13, C["dim"])
    p.rect(page_face.X - 8, 62, W - page_face.X + 8, H - 62, C["bg"], when="{~Sel} != ''", id="Behind")   # nothing of the page beside the open pop-up
    return p


def units(p, q, y, current):
    """the buttons that choose the unit: the line or a machine"""
    for i, name in enumerate(["LINE"] + [m["id"] for m in MACH]):
        x = 24 + i * 130
        p.rect(x - 3, y - 3, 126, 42, C["accent"], radius=4, when=f"{{MAIN.View.Unit}} == {i}")
        q.b(x, y, 120, 36, name, "MAIN.View.Unit", i, 14, id=f"Unit{i}Of{current}")


def oee():
    p = Page("Oee" + SUF, W, H, C["bg"])
    q = P(p, C)
    topbar(p, "Oee")
    q.card(12, 70, 1576, 320)
    q.t(28, 78, 400, 28, "This shift", 18, bold=True)
    heads = [("OEE", "Oee", C["accent"]), ("Availability", "A", C["bar"]), ("Performance", "P", C["bar"]), ("Quality", "Q", C["bar"])]
    for k, (t, _, _) in enumerate(heads):
        q.t(190 + k * 290, 80, 270, 26, t, 14, C["dim"])
    q.t(1360, 80, 216, 26, "OEE of the running hour", 14, C["dim"], align="Right")
    for i, (name, s, hr) in enumerate([("LINE", "MAIN.View.LineOee", "MAIN.View.HourOee.Oee")] + [(m["id"], f"MAIN.Lin.{m['id']}.Pg", f"MAIN.Lin.{m['id']}.Pg.HOee") for m in MACH]):
        y = 112 + i * 44
        q.t(28, y, 150, 34, name, 17, bold=True)
        for k, (_, f, col) in enumerate(heads):
            q.bar(190 + k * 290, y + 5, 180, 24, f"{s}.{f}", col); q.t(378 + k * 290, y, 88, 34, f"={{{s}.{f}}}.toFixed(1) + ' %'", 17, bold=True, id=f"O{f}{i}")
        q.t(1380, y, 196, 34, f"={{{hr}}}.toFixed(1) + ' %'", 17, align="Right")
    q.t(28, 334, 1540, 22, "OEE = Availability x Performance x Quality. Availability = time in Execute / planned time; changeover, no order and breaks are planned downtime. The line is counted at the machine that has the line rate.", 13, C["dim"])
    q.t(28, 358, 1540, 22, "CAPPER, LABELLER and PACKER are built faster than the line (110, 115 and 120 %) so that it recovers after a stop: their Performance is lower by design.", 13, C["dim"])
    q.card(12, 398, 1576, 490)
    units(p, q, 410, "Oee")
    q.t(700, 410, 876, 36, "={MAIN.View.PlanText} + ', unplanned stops ' + {MAIN.View.Stops} + ', mean time between them ' + {MAIN.View.Mtbs}.toFixed(1) + ' min'", 14, C["dim"], align="Right", id="Mtbs")
    q.t(28, 458, 700, 26, "Time by stop reason, this shift", 16, bold=True)
    for i in range(1, 7):
        y = 494 + (i - 1) * 62
        q.t(28, y, 560, 22, f"{{MAIN.View.B{i}.Name}}", 14, id=f"Bar{i}")
        p.rect(28, y + 24, 620, 24, C["well"], C["line"], 1); p.rect(29, y + 25, f"=Math.max(0, Math.min(618, {{MAIN.View.B{i}.Pct}} * 6.18))", 22, C["bad"])
        q.t(656, y + 22, 110, 28, f"{{MAIN.View.B{i}.Txt}}", 15, bold=True)
    q.t(810, 458, 400, 26, "Good bottles by the hour", 16, bold=True)
    for x, col, t in ((1230, C["bar"], "good"), (1330, C["belt"], "target of the design speed")):
        p.rect(x, 465, 14, 14, col); q.t(x + 20, 460, 220, 24, t, 13, C["dim"])
    base, high = 836, 300
    for i in range(1, 9):
        x, h = 818 + (i - 1) * 95, f"MAIN.View.H{i}"
        for k, (f, col) in enumerate((("Good", C["bar"]), ("Tgt", C["belt"]))):
            tall = f"Math.max(0, Math.min({high}, {{{h}.Pct{f}}} * {high / 100}))"
            p.rect(x + k * 38, f"={base} - {tall}", 34, f"={tall}", col)
            q.t(x - 6 + k * 40, f"={base} - 20 - {tall}", 44, 18, f"={{{h}.n{f}}} > 0 ? {{{h}.n{f}}} : ''", 11, C["ink"] if k == 0 else C["dim"], align="Center")
        q.t(x, base + 6, 72, 24, f"{{{h}.Name}}", 14, C["dim"], align="Center")
    p.rect(808, base, 768, 2, C["line"])
    return p


def shift():
    p = Page("Shift" + SUF, W, H, C["bg"])
    q = P(p, C)
    topbar(p, "Shift")
    q.card(12, 70, 1576, 818)
    units(p, q, 84, "Shift")
    q.t(700, 84, 876, 36, "={MAIN.View.UnitName} + ': this shift and the last six'", 18, bold=True, align="Right")
    cols = [("Shift", "Name", 28, 210, None), ("Total", "nTot", 250, 90, 0), ("Good", "nGood", 345, 90, 0), ("A %", "A", 450, 70, 1), ("P %", "P", 525, 70, 1), ("Q %", "Q", 600, 70, 1), ("OEE %", "Oee", 675, 80, 1),
            ("Largest stop reasons", "T1", 780, 262, None), ("", "T2", 1047, 262, None), ("", "T3", 1314, 262, None)]
    for t, _, x, w, d in cols:
        q.t(x, 138, w, 26, t, 14, C["dim"], align="Left" if d is None else "Right")
    p.rect(24, 168, 1552, 2, C["line"])
    for i, s in enumerate(["U"] + [f"R{k}" for k in range(1, 7)]):
        y = 182 + i * 98
        if i == 0:
            p.rect(20, y, 1560, 84, C["well"], C["accent"], 2, radius=6)
        there = f"{{MAIN.View.{s}.Name}} != ''"
        for t, f, x, w, d in cols:
            v = f"{{MAIN.View.{s}.{f}}}"
            q.t(x, y, w, 84, "=" + (v if d is None else f"{there} ? {v}.toFixed({d}) : ''"), 13 if f[0] == "T" else 17, C["val"] if f == "Oee" else None, bold=f in ("Oee", "Name"), align="Left" if d is None else "Right", id=f"{s}{f}")
        p.rect(24, y + 90, 1552, 1, C["line"])
    q.t(28, 866, 1540, 20, "Shifts change at 06, 14 and 22 h; the shift that starts at 22 h belongs to the day on which it starts.", 12, C["dim"])
    return p


def events():
    p = Page("Events" + SUF, W, H, C["bg"])
    q = P(p, C)
    topbar(p, "Events")
    q.card(12, 70, 1576, 818)
    q.t(28, 80, 700, 30, "Events, the newest first", 18, bold=True)
    q.t(760, 80, 816, 30, "={MAIN.Lin.Evt.N} + ' since the start, the last 200 are kept in the controller'", 14, C["dim"], align="Right")
    for i in range(1, 15):
        y = 122 + (i - 1) * 54
        q.t(28, y, 1540, 40, f"{{MAIN.View.E{i}}}", 17, id=f"Ev{i}"); p.rect(24, y + 46, 1552, 1, C["line"])
    return p


def styles():
    p = Page("Styles" + SUF, W, H, C["bg"])
    topbar(p, "Styles")
    q = P(p, C)
    for i in LOOKS:
        y = 66 + (i - 1) * 278
        q.t(20, y, 900, 24, LOOKS[i][0] + ("   (in use)" if i == STYLE else ""), 15, bold=True)
        picture(p, C, 20, y + 26, i, key=f"L{i}")
    return p


if __name__ == "__main__":
    g, views = sys.modules[__name__], []
    for C, SUF, LIT, FACE in ((theme(False), "", False, 3), (theme(True), "Light", True, 4)):
        page_face.machine(C, FACE, g)
        views += [overview(), oee(), shift(), events(), styles()]
    for v in views:
        v.save()
    a = views[0]                                                # one list of symbols for all pages
    for v in views[1:]:
        a.symbols |= v.symbols
        a.locals.update(v.locals)
    (Path(sys.argv[1]) / "symbols.json").write_text(json.dumps({"plc": a.plc, "symbols": sorted(a.symbols), "history": a.history, "locals": a.locals}, indent=1) + "\n")
