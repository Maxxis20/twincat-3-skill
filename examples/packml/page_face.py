"""The pop-up of a machine: one user control for all of them. It gets the struct Pg of the machine as its only live value.
The state diagram is drawn from the table below, the buttons are open where the PLC's own table (Pg.Allow) has the command."""
from hmi_page import Control

X, Y, W, H = 940, 70, 648, 820
BW, BH, GX, GY = 98, 32, 34, 62                                 # boxes of the diagram and their grid
STATES = {12: ("Unholding", 1, 0), 11: ("Held", 2, 0), 10: ("Holding", 3, 0), 4: ("Idle", 0, 1), 3: ("Starting", 1, 1), 6: ("Execute", 2, 1), 16: ("Completing", 3, 1), 17: ("Complete", 4, 1),
          14: ("Unsuspending", 1, 2), 5: ("Suspended", 2, 2), 13: ("Suspending", 3, 2), 15: ("Resetting", 0, 3), 2: ("Stopped", 1, 3), 7: ("Stopping", 3, 3), 1: ("Clearing", 1, 4), 9: ("Aborted", 2, 4), 8: ("Aborting", 3, 4)}
GROUP = {6: 1, 4: 2, 16: 2, 17: 2, 5: 3, 13: 3, 14: 3, 10: 4, 11: 4, 12: 4, 2: 5, 3: 5, 7: 5, 15: 5, 1: 6, 8: 6, 9: 6}
CMDS = [(1, "Reset"), (2, "Start"), (4, "Hold"), (5, "Unhold"), (3, "Stop"), (6, "Suspend"), (7, "Unsuspend"), (9, "Clear"), (8, "Abort")]
WORDS = {"fill": ("Fills of the valves", "Missed pockets"), "cap": ("Bad torques in a row", ""), "label": ("Labels on the reel", "Vision rejects in a row"), "pack": ("Cases closed", "Bottles in the open case")}


def machine(c, st, g):
    d = "@Dev"
    p = Control(f"FpMach{st}", W, H, {"Dev": "symbol", "Tag": "text", "Kind": "text", "N1": "text", "N2": "text"}, c["card"])
    q = g.P(p, c)
    p.rect(0, 0, W, H, c["card"], c["line"], 1, radius=6)
    q.t(14, 8, 170, 34, "={@Tag}", 23, bold=True, id="vTag")
    for n, col in enumerate(g.COLOR, 1):
        p.rect(190, 10, 190, 32, col, radius=16, when=f"{{{d}.Group}} == {n}")
    q.t(190, 10, 190, 32, f"={{{d}.StateText}}", 17, g.INK, bold=True, align="Center", id="vState")
    q.t(390, 10, 200, 32, "=" + g.minutes(f"{d}.Secs") + " + ' min in this state'", 13, c["dim"])
    q.b(W - 42, 8, 32, 30, "X", "~Sel", "", id="bClose")

    # ---- the state diagram
    ox, oy = 14, 66
    at = lambda s: (ox + STATES[s][1] * (BW + GX - 4), oy + STATES[s][2] * GY)
    grey = c["dim"]

    def arrow(pts, label="", lx=0, ly=0):
        xs, ys = [a for a, _ in pts], [b for _, b in pts]
        x0, y0 = min(xs) - 6, min(ys) - 6
        p.polyline(x0, y0, max(xs) - x0 + 8, max(ys) - y0 + 8, [(a - x0, b - y0) for a, b in pts], grey, 1.5)
        (a, b), (e, f) = pts[-2:]
        dx, dy = (e > a) - (e < a), (f > b) - (f < b)
        tri = [(e - x0, f - y0), (e - x0 - 7 * dx - 4 * dy, f - y0 - 7 * dy - 4 * dx), (e - x0 - 7 * dx + 4 * dy, f - y0 - 7 * dy + 4 * dx)]
        p.polygon(x0, y0, max(xs) - x0 + 8, max(ys) - y0 + 8, tri, grey)
        if label:
            q.t(lx, ly, 74, 14, label, 10, c["val"])

    def side(a, b, label=""):
        (xa, ya), (xb, _) = at(a), at(b)
        y = ya + BH // 2
        arrow([(xa + BW, y), (xb, y)] if xb > xa else [(xa, y), (xb + BW, y)])
        if label:
            x = min(xa, xb) + BW
            q.t(x - 14, y + 17, GX + 28, 13, label, 10, c["val"], align="Center")
    p.rect(ox - 8, oy - 10, 5 * BW + 4 * (GX - 4) + 16, 3 * GY + 6, "rgba(0,0,0,0)", c["line"], 2, radius=6)              # what Stop leaves
    for a, b, t in ((10, 11, ""), (11, 12, "UNHOLD"), (4, 3, "START"), (3, 6, ""), (6, 16, ""), (16, 17, ""), (13, 5, ""), (5, 14, "UNSUSPEND"), (2, 15, "RESET"), (7, 2, ""), (8, 9, ""), (9, 1, "CLEAR")):
        side(a, b, t)
    ex, ey = at(6)
    x, y = at(10); arrow([(ex + 80, ey), (ex + 80, ey - 9), (x + 30, ey - 9), (x + 30, y + BH)], "HOLD", x + 36, ey - 25)
    x, y = at(12); arrow([(x + 70, y + BH), (x + 70, ey - 9), (ex + 18, ey - 9), (ex + 18, ey)])
    x, y = at(13); arrow([(ex + 80, ey + BH), (ex + 80, y - 10), (x + 30, y - 10), (x + 30, y)], "SUSPEND", x + 36, y - 20)
    x, y = at(14); arrow([(x + 70, y), (x + 70, y - 10), (ex + 18, y - 10), (ex + 18, ey + BH)])
    x, y = at(17); rx, ry = at(15); low = at(14)[1] + BH + 18
    arrow([(x + 70, y + BH), (x + 70, low), (rx + 74, low), (rx + 74, ry)], "RESET", rx + 80, low - 15)
    ix, iy = at(4); arrow([(rx + 24, ry), (rx + 24, iy + BH)])
    x, y = at(7); arrow([(x + 50, oy - 4 + 3 * GY), (x + 50, y)]); p.rect(x + 56, y - 14, 28, 13, c["card"]); q.t(x + 57, y - 14, 74, 13, "STOP", 10, c["val"])
    x, y = at(8); arrow([(x + 50 + 74, oy - 4 + 3 * GY), (x + 50 + 74, y + 16), (x + BW, y + 16)])
    q.t(x + 130, y - 24, 110, 14, "ABORT", 10, c["val"]); q.t(x + 130, y - 10, 110, 14, "(from Stopped too)", 9, c["dim"])
    x, y = at(1); arrow([(x + 49, y), (x + 49, at(2)[1] + BH)])
    for s, (name, _, _) in STATES.items():
        x, y = at(s)
        p.rect(x, y, BW, BH, c["well"], c["line"], 1, radius=5)
        q.t(x, y, BW, BH, name, 12, align="Center")
        lit = f"{{{d}.State}} == {s}"
        p.rect(x, y, BW, BH, g.COLOR[GROUP[s] - 1], c["ink"], 2, radius=5, when=lit)
        q.t(x, y, BW, BH, name, 12, g.INK, bold=True, align="Center", when=lit, id=f"Lit{s}")
    q.t(14, oy + 4 * GY + 2, 116, 14, "Arrow without a word:", 9, c["dim"])
    q.t(14, oy + 4 * GY + 15, 116, 14, "the state is complete", 9, c["dim"])

    # ---- commands, open where the table has them
    y0 = 364
    for i, (n, t) in enumerate(CMDS):
        x, y = 14 + (i % 5) * 125, y0 + (i // 5) * 44
        on = f"Math.floor({{{d}.Allow}} / {2 ** n}) % 2 == 1"
        look = dict(fill="#c2362c", color=g.WHITE) if n == 8 else {}
        q.b(x, y, 119, 38, t, f"{d}.OpCmd", n, 15, id=f"bCmd{n}", when=on, **look)
        p.rect(x, y, 119, 38, c["well"], c["line"], 1, radius=3, when=f"!({on})"); q.t(x, y, 119, 38, t, 15, c["dim"], align="Center", when=f"!({on})", id=f"No{n}")
    q.t(14, y0 + 86, 620, 20, f"{{{d}.Refusal}}", 13, c["bad"], id="vRefusal")

    # ---- mode, speed
    y0 = 474
    q.t(14, y0, 60, 36, "Mode", 14, c["dim"])
    for n, t in ((1, "Production"), (2, "Maintenance"), (3, "Manual")):
        p.rect(69 + (n - 1) * 112, y0 - 3, 112, 42, c["accent"], radius=4, when=f"{{{d}.Mode}} == {n}")
        q.b(72 + (n - 1) * 112, y0, 106, 36, t, f"{d}.OpMode", n, 13, id=f"bMode{n}")
    q.t(412, y0, 222, 36, "changes only in Stopped or Aborted", 11, c["dim"], when=f"{{{d}.State}} != 2 && {{{d}.State}} != 9")
    jog = f"{{{d}.Mode}} == 3 && {{{d}.State}} == 2"
    id = "bJog"
    p.add("TcHmiButton", 412, y0, 222, 36, id=id, text="={@Dev.Jog} ? 'JOG: turns' : 'JOG, hold down'", text_font_size=14, text_color={"color": "#1f2933"}, background_color={"color": c["btn"]}, visibility=p._show(jog),
          scripts={"trigger": [{"event": f"{id}.{e}", "actions": [{"objectType": "WriteToSymbol", "active": True, "symbolExpression": p.sym(f"{d}.Jog"), "value": {"objectType": "StaticValue", "value": v}}]}
                               for e, v in (("onStatePressed", True), ("onStateReleased", False))]})
    y0 = 518
    q.t(14, y0, 130, 30, "Speed, set value", 14, c["dim"]); q.t(150, y0, 170, 30, f"={{{d}.Speed}}.toFixed(0) + ' / ' + {{{d}.SetSpeed}}.toFixed(0) + ' per min'", 16, bold=True, id="vSpeed")
    q.t(330, y0, 190, 30, "Limit of the operator, 0 = none", 12, c["dim"])
    p.number(526, y0, 108, 30, f"{d}.MaxSpeed", 0, 400, 0, size=15, id="InMax", value_color={"color": c["ink"]}, background_color={"color": c["box"]})

    # ---- what it says
    rows = [("Stop reason", f"={{{d}.State}} == 6 ? 'none' : {{{d}.Reason}}", "vReason"), ("Made, rejected this shift", f"={{{d}.nTot}} + ' , ' + {{{d}.nBad}}", "vCount"),
            ("Since it was built", f"={{{d}.LifeTot}} + ' , ' + {{{d}.LifeBad}}", "vLife"), ("Infeed, inside", f"={{{d}.nBuf}} + ' , ' + {{{d}.nInside}} + ' bottles'", "vIn")]
    for i, (t, e, id) in enumerate(rows):
        y = 556 + i * 27
        q.t(14, y, 170, 26, t, 13, c["dim"]); q.t(180, y, 140, 26, e, 14, bold=True, id=id)
    for i in (1, 2):
        y = 556 + (i - 1) * 27
        q.t(330, y, 180, 26, f"={{@N{i}}}", 13, c["dim"]); q.t(510, y, 124, 26, f"={{@N{i}}} != '' ? {{{d}.K{i}}} : ''", 14, bold=True, align="Right", id=f"vK{i}")
    q.b(330, 616, 304, 38, "New label reel (3000)", f"{d}.ReelNew", True, 14, id="bReel", when="{@Kind} == 'label'")
    for i, (t, f) in enumerate((("OEE", "Oee"), ("A", "A"), ("P", "P"), ("Q", "Q"))):
        x = 14 + i * 158
        q.t(x, 670, 44, 28, t, 13, c["dim"]); q.t(x + 34, 670, 110, 28, f"={{{d}.{f}}}.toFixed(1) + ' %'", 17, c["val"] if i == 0 else None, bold=True, id=f"v{f}")
    for i, (f, col) in enumerate((("A1", "#ee6a5f"), ("A2", "#ee6a5f"), ("W1", "#f2d024"), ("W2", "#f2d024"))):
        y = 706 + i * 27
        p.two(p.ellipse, 16, y + 5, 16, 16, when=f"{{{d}.{f}}} != ''", on=col, off=c["well"], stroke=c["line"], line=1)
        q.t(42, y, 590, 26, f"={{{d}.{f}}} != '' ? {{{d}.{f}}} : '{('No alarm', '-', 'No warning', '-')[i]}'", 14, id=f"v{f}")
    p.save()


def popup(page, st, view, sym, m):
    """the script of a click: takes the open pop-up away and makes the one of this machine in the view"""
    page.sym(sym)                                               # noted for the mapping
    n1, n2 = WORDS[m["kind"]]
    a = {"left": X, "top": Y, "width": W, "height": H, "zindex": 50, "target-user-control": f"FpMach{st}.usercontrol", "visibility": "%f%%i%Sel%/i% != '' ? 'Visible' : 'Collapsed'%/f%",
         "dev": f"%s%{page.plc}.{sym}%/s%", "tag": m["id"], "kind": m["kind"], "n1": n1, "n2": n2}
    js = ", ".join(f"'data-tchmi-{k}': {v if isinstance(v, int) else chr(34) + v + chr(34)}" for k, v in a.items())
    return (f"var o = TcHmi.Controls.get('Pop'); if (o) {{ o.destroy(); }} TcHmi.Symbol.writeEx('%i%Ask%/i%', ''); TcHmi.Symbol.writeEx('%i%Sel%/i%', '{m['id']}'); "
            f"var v = TcHmi.Controls.get('{view}'); var c = TcHmi.ControlFactory.createEx('TcHmi.Controls.System.TcHmiUserControlHost', 'Pop', {{ {js} }}, v); if (c) {{ v.addChild(c); }}")
