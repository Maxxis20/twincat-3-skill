"""The operator page of the floor: tc.sh hmi page.py <AMS NetId>
Desktop = the floor plan and, right of it, the floor card. A click on a room puts its pop-up over the card: one user control for all rooms
(page_room.py). Which room is open is a value of the browser, so two stations do not steer each other, and every write names its room."""
from hmi_page import Page

from page_room import D, THEMES, Room, use

STYLE = 3                                                       # 3: with dials, a light / dark switch on the page; 1 and 2 (img/room-styles.png) have one look
W, H, K = 1600, 900, 1.1                                        # K: pixels for one unit of the plan in rooms.json
PX, PY = 20, 96                                                 # corner of the plan
CX, CW = 824, 760                                               # the right side
LOOK = "confroom.look"                                          # where the browser keeps the choice


def look(style):
    """the colours of a style for all that is drawn from now on"""
    global TH, INK, DIM, LINE, CARD, BLUE, GREEN, AMBER, RED, TINT, WALL, DUCT, NUM
    TH = THEMES[style]
    INK, DIM, LINE, CARD, BLUE, GREEN, AMBER, RED = TH["ink"], TH["dim"], TH["line"], TH["card"], TH["cool"], TH["occ"], TH["warn"], TH["alarm"]
    TINT, WALL, DUCT = TH["tint"], TH["wall"], TH["duct"]
    NUM = {"value_color": {"color": INK}, "background_color": {"color": TH["box"]}}


S = "MAIN.Floor.Sum"


class Sheet(Page):
    """texts are in the ink of the style unless they say otherwise"""
    def text(self, *a, color=None, **k):
        return super().text(*a, color=color or INK, **k)


def tile(p, r):
    x, y, w, h = (round(v * K) for v in r["plan"])
    x, y, s, tag = x + PX, y + PY, f"MAIN.Floor.{r['tag']}.H", r["tag"]

    def t(a, b, c, d, text, size=13, color=INK, **k):
        p.text(x + a, y + b, c, d, text, size=size, color=color, **k)
    for v, col in TINT.items():
        p.rect(x, y, w, h, col, WALL, 2, when=f"!{{{s}.TBad}} && {{{s}.Comfort}} == {v}")
    p.rect(x, y, w, h, TH["faulty"], WALL, 2, when=f"{{{s}.TBad}}")
    p.rect(x + 4, y + 4, w - 8, h - 8, "rgba(0,0,0,0)", GREEN, 3, when=f"{{{s}.Mode}} == 1")
    t(12, 8, 70, 24, tag, 17, bold=True)
    t(12, 30, w - 20, 18, f"{r['label']}, {r['seats']} seats", 12, DIM)
    for when, col in ((f"{{{s}.Pir}}", GREEN), (f"!{{{s}.Pir}}", TH["idle"])):
        p.ellipse(x + w - 34, y + 10, 13, 13, col, when=when); p.rect(x + w - 39, y + 25, 23, 15, col, radius=7, when=when)
    for bad, text, col in ((f"!{{{s}.TBad}}", f"={{{s}.T}}.toFixed(1) + ' °C'", INK), (f"{{{s}.TBad}}", f"={{{s}.TWait}} ? 'waits' : 'fault'", RED)):
        t(12, 48, 120, 32, text, 24, col, bold=True, when=bad, id=f"T{tag}" if col == INK else f"F{tag}")
    for q, unit, a, ww in (("CO2", "ppm", 12, 74), ("RH", "%RH", 84, 60)):
        t(a, 80, ww, 20, f"={{{s}.{q}}}.toFixed(0) + ' {unit}'", 13, when=f"!{{{s}.{q}Bad}}"); t(a, 80, ww, 20, f"{q} fault", 13, RED, bold=True, when=f"{{{s}.{q}Bad}}")
    t(12, 99, w - 54, 20, f"={{{s}.Mode}} == 1 ? 'occupied' : {{{s}.Mode}} == 2 ? 'standby' : 'unoccupied'", 13, id=f"M{tag}")
    t(12, 118, 90, 20, f"={{{s}.QOk}} ? {{{s}.Q}}.toFixed(0) + ' l/s' : 'no signal'", 13)
    for i, (v, col) in enumerate((("Hv", TH["heat"]), ("Cv", TH["cool"]))):
        p.rect(x + 12, y + 141 + i * 9, 92, 6, TH["track"], LINE, 1); p.rect(x + 12, y + 141 + i * 9, f"={{{s}.{v}}} * 0.92", 6, col)
    # one place for each cause: no word hides another one
    for i, (word, when, col) in enumerate((("FORCED", f"{{{s}.Forced}}", AMBER), ("BY HAND", f"{{{s}.HvMan}} || {{{s}.CvMan}}", AMBER), ("INTERLOCK", f"{{{s}.Ilk}}", AMBER),
                                           ("GUARD", f"{{{s}.Guard}}", AMBER), ("ROGUE", f"{{{s}.Rogue}}", AMBER), ("ALARM", f"{{{s}.nAlm}} > 0", RED))):
        t(12 + i % 2 * 70, 160 + i // 2 * 16, 70, 16, word, 12, col, bold=True, when=when, id=f"W{word[:2]}{tag}")
    p.button(x, y, w, h, "", "~Sel", tag, fill="rgba(0,0,0,0)", id=f"b{tag}", border_width={"left": 0, "right": 0, "top": 0, "bottom": 0, "leftUnit": "px", "rightUnit": "px", "topUnit": "px", "bottomUnit": "px"})
    p.rect(x - 3, y - 3, w + 6, h + 6, "rgba(0,0,0,0)", TH["on"], 5, when=f"{{~Sel}} == '{tag}'", pointer_events="None")


def damper(p, x, y, s, across):
    """the blade lies along the duct when it is open, across it when it is shut"""
    p.rect(x, y, 24, 24, CARD, WALL, 1.5, radius=3)
    a = f"({{{s}.Damper}} * 0.0157)"
    along, over = f"9 * Math.sin{a}", f"9 * Math.cos{a}"
    dx, dy = (along, over) if across else (over, along)
    p.polyline(x, y, 24, 24, f"=(12 - {dx}).toFixed(1) + ',' + (12 + {dy}).toFixed(1) + ' ' + (12 + {dx}).toFixed(1) + ',' + (12 - {dy}).toFixed(1)", TH["on"], 3, when=f"{{{s}.DamperOk}}")
    p.text(x, y, 24, 24, "?", size=15, bold=True, color=RED, align="Center", when=f"!{{{s}.DamperOk}}")


def plan(p):
    u = lambda v: round(v * K)
    p.text(PX, 66, 160, 26, "Floor plan", size=16, bold=True); p.text(PX + 110, 66, 500, 26, "click a room to open it", size=13, color=DIM)
    p.rect(PX - 4, PY - 4, u(704) + 8, u(672) + 8, TH["floor"], WALL, 4)
    # core and lounge
    p.rect(PX + u(214), PY + u(250), u(250), u(172), TH["core"], LINE, 1); p.text(PX + u(330), PY + u(262), 130, 22, "stairs, lifts", size=13, color=DIM, align="Center")
    p.rect(PX + u(480), PY + u(250), u(214), u(172), TH["lounge"], LINE, 1); p.text(PX + u(480), PY + u(320), u(214), 22, "lounge", size=13, color=DIM, align="Center")
    run, air = f"{{{S}.H.Run}}", f"{{{S}.H.QSum}} > 5"
    # ducts: from the unit up the riser, along the corridors
    rx, n, s_ = PX + u(176), PY + u(216), PY + u(456)
    p.rect(PX + u(30), n - 8, u(660), 16, DUCT); p.rect(PX + u(150), s_ - 8, u(540), 16, DUCT); p.rect(rx - 8, n, 16, s_ - n, DUCT)
    mid = PY + u(336)
    p.rect(rx, mid + 44 - 8, u(60), 16, DUCT)
    on = f"{run} && {air}"
    p.flow(rx + 8, mid + 36, u(52), 16, BLUE, back=True, when=on)
    p.flow(rx - 8, n + 8, 16, mid + 36 - n - 8, BLUE, back=True, when=on); p.flow(rx - 8, mid + 52, 16, s_ - mid - 60, BLUE, when=on)
    p.flow(rx + 8, n - 8, PX + u(690) - rx - 8, 16, BLUE, when=on); p.flow(PX + u(30), n - 8, rx - 8 - PX - u(30), 16, BLUE, back=True, when=on)
    p.flow(rx + 8, s_ - 8, PX + u(690) - rx - 8, 16, BLUE, when=on); p.flow(PX + u(150), s_ - 8, rx - 8 - PX - u(150), 16, BLUE, back=True, when=on)
    # the unit
    ax, ay = PX + u(226), mid + 14
    p.rect(ax, ay, 122, 60, CARD, WALL, 2, radius=4); p.text(ax, ay + 4, 122, 22, "AHU", size=15, bold=True, align="Center")
    for when, col, text in ((run, GREEN, "runs"), (f"!{run} && {{{S}.H.Link}}", DIM, "stopped"), (f"!{{{S}.H.Link}}", RED, "no answer")):
        p.text(ax, ay + 28, 122, 24, text, size=14, bold=True, color=col, align="Center", when=when)
    for r in D["rooms"]:
        tile(p, r)
    # the branch of each room, over its tile
    for r in D["rooms"]:
        x, y, w, h = r["plan"]
        s = f"MAIN.Floor.{r['tag']}.H"
        go = f"{run} && {{{s}.Q}} > 1"
        if x == 0 and 200 < y < 400:                            # west side: from the riser to the left
            by, x1 = PY + u(y + h) - 34, PX + u(x + w)
            p.rect(x1 - 30, by - 7, rx - 8 - x1 + 30, 14, DUCT); p.flow(x1 - 30, by - 7, rx - 8 - x1 + 30, 14, BLUE, back=True, when=go)
            damper(p, x1 + 2, by - 12, s, True)
            p.text(x1 - 34, by - 32, 44, 18, f"={{{s}.DamperOk}} ? {{{s}.Damper}}.toFixed(0) + ' %' : ''", size=12)
            continue
        bx = PX + u(x + w) - 24
        up = y < 200
        y0, y1 = (PY + u(y + h) - 60, n - 8) if up else (s_ + 8, PY + u(y) + 60)
        if not up:                                              # the head of a tile holds the movement sign: a short branch there
            y1 = PY + u(y) + 6
        p.rect(bx - 7, y0, 14, y1 - y0, DUCT); p.flow(bx - 7, y0, 14, y1 - y0, BLUE, back=up, when=go)
        damper(p, bx - 12, PY + u(y + h) - 12 if up else PY + u(y) - 14, s, False)
        p.text(bx - 58, PY + u(y + h) + (2 if up else 0) if up else PY + u(y) - 18, 42, 16, f"={{{s}.DamperOk}} ? {{{s}.Damper}}.toFixed(0) + ' %' : ''", size=12, align="Right")
    y = PY + u(672) + 14
    for i, (v, text) in enumerate(((-1, "0.5 K below heating set value"), (0, "comfortable"), (1, "0.5 K above cooling set value"))):
        p.rect(PX + (0, 208, 330)[i], y + 3, 18, 14, TINT[v], WALL, 1); p.text(PX + (24, 232, 354)[i], y, 190, 20, text, size=12)
    p.rect(PX + 556, y + 3, 18, 14, CARD, GREEN, 3); p.text(PX + 580, y, 90, 20, "occupied", size=12)
    p.rect(PX + 660, y + 2, 26, 6, TH["heat"]); p.rect(PX + 660, y + 11, 26, 6, TH["cool"]); p.text(PX + 692, y, 90, 20, "valves", size=12)


def box(p, x, y, w, h, title):
    p.rect(x, y, w, h, CARD, LINE, 1, radius=8); p.text(x + 14, y + 6, w - 28, 24, title, size=14, bold=True, color=DIM)


def btn(p, x, y, w, h, text, sym, val, on=None, id=None, size=13, when=None):
    if on:
        p.button(x, y, w, h, text, sym, val, size=size, fill=TH["on"], color=TH["on_ink"], when=on)
    p.button(x, y, w, h, text, sym, val, size=size, fill=TH["btn"], color=TH["btn_ink"], when=f"!({on})" if on else when, id=id)


def card(p):
    s = f"{S}.H"
    x, y = CX, 66
    box(p, x, y, 374, 204, "Rooms")
    for a, text in ((150, "average"), (226, "lowest"), (296, "highest")):
        p.text(x + a, y + 6, 66, 24, text, size=12, color=DIM, align="Right")
    for i, (label, agg, dig, unit) in enumerate((("Temperature", "AggT", 1, "°C"), ("CO2", "AggC", 0, "ppm"), ("Humidity", "AggH", 0, "%RH"))):
        yy, g = y + 32 + i * 50, f"{S}.{agg}"
        p.text(x + 14, yy, 150, 26, label, size=15); p.text(x + 14, yy + 24, 160, 20, f"={{{g}.n}} + ' of ' + {{{s}.nRooms}} + ' rooms, {unit}'", size=12, color=DIM, id=f"N{agg}")
        for a, e in ((150, "Avg"), (226, "Lo"), (296, "Hi")):
            p.text(x + a, yy, 66, 28, f"={{{g}.Has}} ? {{{g}.{e}}}.toFixed({dig}) : '--'", size=19 if e == "Avg" else 16, bold=e == "Avg", align="Right", id=f"{e}{agg}")
        p.rect(x + 14, yy + 46, 346, 1, LINE)
    p.text(x + 14, y + 181, 350, 18, "a room with a faulted sensor is left out", size=12, color=DIM)
    x2 = x + 386
    box(p, x2, y, 374, 204, "Use of the floor")
    for i, (label, e, id) in enumerate((("Occupied rooms", f"{{{s}.nOcc}} + ' of ' + {{{s}.nRooms}}", "FlOcc"), ("Rooms in alarm", f"{{{s}.nAlm}}", "FlAlm"),
                                        ("Airflow, measured", f"{{{s}.nQ}} > 0 ? {{{s}.QSum}}.toFixed(0) + ' l/s' : 'no signal'", "FlQ"), ("Airflow, set values", f"{{{s}.QSpSum}}.toFixed(0) + ' l/s'", "FlQSp"))):
        p.text(x2 + 14, y + 34 + i * 30, 190, 28, label, size=14); p.text(x2 + 200, y + 34 + i * 30, 160, 28, "=" + e, size=17, bold=True, align="Right", id=id)
    p.text(x2 + 14, y + 160, 346, 28, f"={{{s}.AfterHours}} ? 'AFTER HOURS: rooms in use' + ({{{s}.Link}} ? ', the unit runs for them' : ', the unit gives no answer') : {{{s}.RunReq}} && !{{{s}.Sched}} ? !{{{s}.Link}} ? 'run-on, the unit gives no answer' : 'run-on, ' + Math.ceil({{{s}.RunOnLeft}} / 60) + ' min left' : ''", size=13, bold=True, color=AMBER, id="FlAfter")
    # ---- schedule
    y = 280
    box(p, x, y, 374, 160, "Building schedule")
    for when, col in ((f"{{{s}.Sched}}", GREEN), (f"!{{{s}.Sched}}", DIM)):
        p.text(x + 14, y + 32, 200, 34, f"={{{s}.Sched}} ? 'In use' : 'Closed'", size=22, bold=True, color=col, when=when)
    p.text(x + 150, y + 32, 210, 34, f"={{{S}.SchedOvr}} > 0 ? 'set by the operator' : !{{{s}.ClockOk}} ? 'no valid clock' : {{{s}.Holiday}} ? 'holiday' : 'by the week'", size=13, color=DIM, align="Right")
    for i, m in enumerate(("Auto", "In use", "Closed")):
        btn(p, x + 14 + i * 117, y + 74, 112, 32, m, f"{S}.SchedOvr", i, on=f"{{{S}.SchedOvr}} == {i}", id=f"bSched{i}")
    p.button(x + 14, y + 116, 229, 32, "Week and holidays", "~Sel", "Week", size=13, fill=TH["btn"], color=TH["btn_ink"], id="bWeek", also=[(f"{S}.WeekGet", True)])
    # ---- air handling unit
    box(p, x2, y, 374, 308, "Air handling unit")
    p.text(x2 + 150, y + 5, 210, 20, "a setting was out of range: put back", size=12, color=AMBER, align="Right", when=f"{{{s}.ParCut}}", id="FlPar")
    for i, (label, e, id) in enumerate((("Supply air", f"{{{s}.TSupOk}} ? {{{s}.TSup}}.toFixed(1) + ' °C' : 'no signal'", "FlTSup"), ("Duct pressure", f"{{{s}.POk}} ? {{{s}.P}}.toFixed(0) + ' Pa' : 'no signal'", "FlP"),
                                        ("Pressure set value", f"{{{s}.PSp}}.toFixed(0) + ' Pa'", "FlPSp"), ("Most open damper", f"{{{s}.AnyDmp}} ? {{{s}.MaxTag}} + '   ' + {{{s}.MaxDmp}}.toFixed(0) + ' %' : 'none counts'", "FlDmp"))):
        p.text(x2 + 14, y + 34 + i * 30, 180, 28, label, size=14); p.text(x2 + 180, y + 34 + i * 30, 180, 28, "=" + e, size=17, bold=True, align="Right", id=id)
    p.text(x2 + 14, y + 160, 180, 28, "Supply air set value, °C", size=14); p.number(x2 + 284, y + 160, 76, 28, f"{S}.Op.TSet", 12, 26, 1, size=15, **NUM, id="InTSet")
    p.text(x2 + 14, y + 198, 130, 32, "Pressure reset", size=14)
    btn(p, x2 + 214, y + 198, 70, 32, "Off", f"{S}.ResetOn", False, on=f"!{{{S}.ResetOn}}", id="bRstOff"); btn(p, x2 + 290, y + 198, 70, 32, "On", f"{S}.ResetOn", True, on=f"{{{S}.ResetOn}}", id="bRstOn")
    p.text(x2 + 14, y + 234, 346, 24, f"=!{{{S}.ResetOn}} ? 'off: fixed set value' : {{{s}.Frozen}} ? 'stands still: unit stopped or just started' : 'last step ' + ({{{s}.LastStep}} > 0 ? '+' : '') + {{{s}.LastStep}}.toFixed(0) + ' Pa, one every 2 min'", size=12, color=DIM, id="FlRst")
    p.text(x2 + 14, y + 262, 346, 32, f"={{{s}.nRogue}} > 0 ? 'Left out (rogue): ' + {{{s}.Rogues}} : 'every room counts'", size=13, color=AMBER, bold=True, when=f"{{{s}.nRogue}} > 0", word_wrap=True, id="FlRogue")
    p.text(x2 + 14, y + 262, 346, 24, "every room counts", size=12, color=DIM, when=f"{{{s}.nRogue}} == 0")
    btn(p, x2 + 226, y + 4, 134, 28, "Reset supply fan", "MAIN.Sim.Ahu.SF01.OpReset", True, when="{MAIN.Sim.Ahu.SF01.Fault}", id="bFan")
    # ---- weather of the model
    box(p, x, 450, 374, 138, "Model of the building")
    p.text(x + 14, 484, 220, 30, "Outdoor temperature, °C", size=14); p.number(x + 284, 484, 76, 28, "MAIN.Sim.Oa", -30, 35, 0, size=15, **NUM, id="InOa")
    p.text(x + 14, 526, 130, 34, "Speed", size=14)
    for i, k in enumerate((1, 10, 60)):
        btn(p, x + 150 + i * 71, 526, 68, 32, f"x{k}", "MAIN.Clock.Warp", k, on=f"{{MAIN.Clock.Warp}} == {k}", id=f"bWarp{k}")
    p.text(x + 14, 562, 346, 20, "={MAIN.Clock.Warp} > 1 ? 'the clock runs with the model, not with real time' : 'real time'", size=12, color=DIM)
    # ---- alarms
    y = 598
    box(p, x, y, 760, 288, "Alarms")
    p.text(x + 90, y + 6, 420, 24, f"={{{S}.Alm.nAct}} + ' on, ' + {{{S}.Alm.nUnack}} + ' not acknowledged'", size=13, id="FlList")
    btn(p, x + 610, y + 5, 138, 30, "Acknowledge all", f"{S}.AckAll", True, id="bAckAll")
    for k in range(1, 7):
        l, yy = f"{S}.Alm.Line{k}", y + 42 + (k - 1) * 40
        p.rect(x + 14, yy, 732, 1, LINE)
        p.rect(x + 14, yy + 13, 14, 14, RED, radius=7, when=f"{{{l}.Used}} && {{{l}.Act}}"); p.rect(x + 14, yy + 13, 14, 14, CARD, RED, 2, radius=7, when=f"{{{l}.Used}} && !{{{l}.Act}}")
        p.text(x + 40, yy + 4, 190, 32, f"{{{l}.Time_}}", size=13, color=DIM); p.text(x + 236, yy + 4, 70, 32, f"{{{l}.Tag}}", size=15, bold=True)
        p.text(x + 312, yy + 4, 260, 32, f"{{{l}.Text}}", size=14, id=f"Alm{k}")
        p.text(x + 580, yy + 4, 166, 32, f"=!{{{l}.Used}} ? '' : ({{{l}.Unack}} ? 'new' : 'acknowledged') + ({{{l}.Act}} ? '' : ', over')", size=13, align="Right")


def week(p):
    """the schedule, in the place of a room"""
    with p.group(CX, 66, CW, 820, when="{~Sel} == 'Week'", id="WeekBox"):
        p.rect(0, 0, CW, 820, CARD, LINE, 1); p.rect(0, 0, CW, 54, TH["head"])
        p.text(18, 8, 500, 38, "Week and holidays of the building", size=20, bold=True, color=TH["head_ink"])
        p.button(658, 10, 88, 34, "Close  X", "~Sel", "", size=13, fill=TH["btn"], color=TH["btn_ink"], id="bWeekClose")

        def pair(x, y, a, b, la, lb, lim, ids):
            for i, (n, hi) in enumerate(((a, lim[0]), (b, lim[1]))):
                p.number(x + i * 66, y, 54, 30, f"{S}.WeekEd.{n}", 0, hi, 0, size=15, **NUM, id=ids + n.replace(".", ""))
            p.text(x + 55, y, 10, 30, lb, size=15, bold=True, align="Center")
        p.text(180, 66, 120, 24, "in use from", size=13, color=DIM); p.text(380, 66, 120, 24, "to", size=13, color=DIM)
        for i, (k, d) in enumerate((("Mon", "Monday"), ("Tue", "Tuesday"), ("Wed", "Wednesday"), ("Thu", "Thursday"), ("Fri", "Friday"), ("Sat", "Saturday"), ("Sun", "Sunday"))):
            y = 94 + i * 42
            p.text(24, y, 140, 30, d, size=15)
            pair(180, y, f"{k}.OnH", f"{k}.OnM", "", ":", (24, 59), "In"); pair(380, y, f"{k}.OffH", f"{k}.OffM", "", ":", (24, 59), "In")
            q = [f"{{{S}.WeekEd.{k}.{e}}}" for e in ("OnH", "OnM", "OffH", "OffM")]
            p.text(530, y, 200, 30, f"={q[0]} * 60 + {q[1]} >= {q[2]} * 60 + {q[3]} ? 'closed all day' : ''", size=13, color=DIM)
        p.rect(24, 400, 712, 1, LINE)
        p.text(24, 408, 400, 28, "Closed on holidays, first and last day included", size=15, bold=True)
        p.text(180, 438, 180, 22, "first day . month", size=12, color=DIM); p.text(380, 438, 180, 22, "last day . month", size=12, color=DIM)
        for i in range(1, 7):
            y = 462 + (i - 1) * 42
            p.text(24, y, 140, 30, f"Holiday {i}", size=15)
            pair(180, y, f"Hol{i}.D1", f"Hol{i}.M1", "", ".", (31, 12), "In"); pair(380, y, f"Hol{i}.D2", f"Hol{i}.M2", "", ".", (31, 12), "In")
            p.text(530, y, 200, 30, f"={{{S}.WeekEd.Hol{i}.M1}} == 0 ? 'not used' : ''", size=13, color=DIM)
        btn(p, 24, 724, 150, 36, "Apply", f"{S}.WeekSet", True, id="bWeekSet")
        p.text(190, 724, 546, 36, "Refused: a holiday has a day or month that cannot be", size=14, color=RED, bold=True, when=f"{{{S}.WeekBad}}", id="WeekBad")
        p.text(190, 724, 546, 36, "nothing changes before Apply", size=13, color=DIM, when=f"!{{{S}.WeekBad}}")
        p.text(24, 764, 712, 52, "Local time with daylight saving, from the clock of Windows. The unit runs while the building is in use, and for a room in use after hours. A holiday may go over the turn of the year.", size=13, color=DIM, word_wrap=True)


def switch(p, view, other):
    """dark or light: two views of the same drawing. The browser keeps the choice; the first view goes on to the other one when that was chosen"""
    dark = view == "Desktop"
    p.button(890, 12, 108, 30, "Light mode" if dark else "Dark mode", None, f"localStorage.setItem('{LOOK}', '{'light' if dark else 'dark'}'); TcHmi.View.load('{other}.view');",
             size=13, fill=TH["btn"], color=TH["btn_ink"], id="bLook")
    if dark:
        js = f"if (localStorage.getItem('{LOOK}') === 'light') {{ setTimeout(function () {{ TcHmi.View.load('{other}.view'); }}, 0); }}"
        p.rect(0, 0, 1, 1, TH["head"], id="Start", scripts={"trigger": [{"event": "Start.onAttached", "actions": [{"objectType": "JavaScript", "active": True, "sourceLines": [js]}]}]})


def floor(view, style, other=None):
    look(style)
    p = Sheet(view, W, H, TH["bg"])
    p.local("Sel", "")
    p.rect(0, 0, W, 54, TH["head"])
    p.text(20, 8, 500, 38, D["title"], size=22, bold=True, color=TH["head_ink"])
    p.text(560, 8, 300, 38, f"{len(D['rooms'])} rooms, one room type", size=13, color=TH["head_ink"])
    if other:
        switch(p, view, other)
    p.rect(1130, 12, 170, 30, RED, radius=6, when=f"{{{S}.Alm.nUnack}} > 0")
    p.text(1130, 12, 170, 30, f"={{{S}.Alm.nUnack}} + ({{{S}.Alm.nUnack}} == 1 ? ' new alarm' : ' new alarms')", size=14, bold=True, color="#141b23" if style == 3 else "#ffffff", align="Center", when=f"{{{S}.Alm.nUnack}} > 0")
    seen = f"{{{S}.Alm.nUnack}} == 0 && {{{S}.Alm.nAct}} > 0"        # acknowledged, but still on: a frame instead of the full colour
    p.rect(1130, 12, 170, 30, TH["head"], RED, 2, radius=6, when=seen)
    p.text(1130, 12, 170, 30, f"={{{S}.Alm.nAct}} + ({{{S}.Alm.nAct}} == 1 ? ' alarm on' : ' alarms on')", size=14, bold=True, color=TH["head_ink"], align="Center", when=seen, id="FlSeen")
    p.text(1310, 8, 274, 38, f"{{{S}.H.TimeText}}", size=17, bold=True, color=TH["head_ink"], align="Right", id="Clock")
    plan(p)
    card(p)
    p.rect(CX - 2, 60, CW + 4, H - 60, TH["bg"], when="{~Sel} != ''")
    week(p)
    for r in D["rooms"]:
        use(p, style, CX, 72, r, f"MAIN.Floor.{r['tag']}", when=f"{{~Sel}} == '{r['tag']}'", id=f"Fp{r['tag']}")
    Room(style).draw().save()
    p.save()                                                    # both views use the same values, so either list of symbols is the whole one


if __name__ == "__main__":
    if STYLE == 3:
        floor("Light", 4, "Desktop")
        floor("Desktop", 3, "Light")
    else:
        floor("Desktop", STYLE)
