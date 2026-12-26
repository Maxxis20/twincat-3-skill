"""The operator page of DH-ex2, three controllers side by side: tc.sh hmi page.py <AMS NetId>"""
from hmi_page import Page

INK, GREY, LINE = "#1f2933", "#6b7785", "#d3dae1"
GREEN, RED, OFF, BLUE = "#2e9e4f", "#c0392b", "#c3cbd3", "#1f5fc0"
HOT, COLD, WARM, COOL = "#c8202f", "#2a66c8", "#e07b20", "#4f9ede"
p = Page("Desktop", 1600, 900, "#e9edf1")


def valve(x, y, name, var, id):
    """centre of the valve on its pipe; the opening is the number and the bar"""
    p.rect(x - 1, y - 24, 3, 24, INK)
    p.rect(x - 11, y - 36, 22, 13, "#ffffff", INK, 2, radius=3)
    p.polygon(x - 20, y - 13, 40, 26, [(1, 1), (39, 25), (39, 1), (1, 25)], "#ffffff", INK, 2)
    p.text(x - 58, y + 16, 40, 22, name, size=14, bold=True)
    p.text(x - 16, y + 16, 70, 22, f"={{{var}}}.toFixed(1) + ' %'", size=15, color=BLUE, bold=True, id=id)
    p.rect(x - 58, y + 42, 100, 8, "#ffffff", GREY, 1)
    for k in range(10):                                     # a bar of ten parts
        p.rect(x - 57 + k * 9.8, y + 43, 9.8, 6, GREEN, when=f"{{{var}}} > {k * 10 + 0.5}")


def pump(x, y, name, on, text_y):
    p.two(p.ellipse, x - 20, y - 20, 40, 40, when=f"{{{on}}}", on=GREEN, off=RED, stroke=INK, line=2)
    p.polygon(x - 15, y - 12, 26, 24, [(1, 12), (24, 1), (24, 23)], "#ffffff", INK, 1)
    p.text(x + 24, y + text_y, 40, 22, name, size=14, bold=True)


def exchanger(x, y, h):
    p.rect(x, y, 50, h, "#ffffff", INK, 2)
    p.polygon(x, y, 50, h, [(1, h - 1), (49, 1), (49, 2), (1, h)], INK, INK, 1)


def value(x, y, w, var, unit, size, id=None, color=BLUE):
    p.text(x, y, w, size + 10, f"={{{var}}}.toFixed(1) + ' {unit}'", size=size, color=color, bold=True, align="Right", id=id)


def panel(x, title, prog, key):
    v = lambda n: f"{prog}.{n}"
    p.rect(x, 10, 510, 880, "#ffffff", LINE, 1, radius=8)
    p.text(x + 18, 18, 300, 34, title, size=24, bold=True)
    p.text(x + 310, 22, 182, 28, prog, size=16, color=GREY, align="Right")
    # ---- TC1: hot water leaves at the top, the circulation with P1 comes in at mid-height, cold water at the bottom
    p.text(x + 18, 56, 260, 24, "TC1  Domestic hot water", size=17, bold=True)
    p.rect(x + 18, 136, 172, 8, HOT)
    p.rect(x + 18, 236, 172, 8, COLD)
    p.rect(x + 240, 136, 252, 8, WARM)
    p.rect(x + 240, 186, 252, 8, WARM)
    p.rect(x + 240, 236, 252, 8, COOL)
    exchanger(x + 190, 122, 136)
    valve(x + 104, 140, "TV1", v("TV1"), f"{key}_TV1")
    pump(x + 400, 190, "P1", v("P1_ON"), 4)
    p.text(x + 18, 112, 60, 22, "DH supply", size=13, color=GREY)
    p.text(x + 18, 246, 100, 22, "DH return", size=13, color=GREY)
    p.text(x + 254, 104, 40, 28, "TE1", size=16, bold=True)
    value(x + 296, 98, 110, v("TE1"), "°C", 24, f"{key}_TE1")
    p.text(x + 410, 104, 30, 28, "set", size=14, color=GREY)
    value(x + 430, 104, 62, v("DHW_SP"), "", 16, color=INK)
    p.text(x + 254, 162, 90, 22, "circulation", size=13, color=GREY)
    p.text(x + 254, 212, 90, 22, "cold water", size=13, color=GREY)
    # ---- TC2: P2 stands in the return
    p.text(x + 18, 286, 200, 24, "TC2  Heating", size=17, bold=True)
    p.text(x + 254, 286, 130, 24, "Outdoor, filtered", size=14, color=GREY)
    value(x + 380, 286, 112, v("TE2B_F"), "°C", 16, color=INK)
    p.rect(x + 18, 366, 172, 8, HOT)
    p.rect(x + 18, 456, 172, 8, COLD)
    p.rect(x + 240, 366, 252, 8, WARM)
    p.rect(x + 240, 456, 252, 8, COOL)
    exchanger(x + 190, 352, 126)
    valve(x + 104, 370, "TV2", v("TV2"), f"{key}_TV2")
    pump(x + 400, 460, "P2", v("P2_ON"), 4)
    p.text(x + 18, 342, 60, 22, "DH supply", size=13, color=GREY)
    p.text(x + 18, 466, 100, 22, "DH return", size=13, color=GREY)
    p.text(x + 254, 334, 50, 28, "TE2A", size=16, bold=True)
    value(x + 296, 328, 110, v("TE2A"), "°C", 24, f"{key}_TE2A")
    p.text(x + 410, 334, 30, 28, "set", size=14, color=GREY)
    value(x + 430, 334, 62, v("HEAT_SP"), "", 16, f"{key}_SP", INK)
    p.text(x + 254, 432, 100, 22, "heating return", size=13, color=GREY)
    p.text(x + 254, 386, 238, 24, f"={{{v('SUMMER')}}} ? 'Summer stop' : 'Heating season'", size=14, color=GREY)
    # ---- alarms
    al = f"{{{v('ALARM_SUM')}}}"
    p.text(x + 18, 498, 120, 24, "Alarms", size=17, bold=True)
    p.two(p.rect, x + 252, 498, 240, 26, when=al, on=RED, off="#dff1e4", radius=4)
    p.text(x + 252, 498, 240, 26, "No alarm", size=15, color=GREEN, bold=True, align="Center", when=f"!{al}")
    p.text(x + 252, 498, 240, 26, "COMMON ALARM", size=15, color="#ffffff", bold=True, align="Center", when=al, id=f"{key}_ALARM")
    for i, (n, t) in enumerate((("TE2B_FAULT", "Outdoor sensor TE2B"), ("TE1_FAULT", "Hot water sensor TE1"), ("TE2A_FAULT", "Heating sensor TE2A"),
                                ("P1_FAULT", "Pump P1 motor protection"), ("DHW_TEMP_ALM", "Hot water temperature"),
                                ("HEAT_TEMP_ALM", "Heating temperature"), ("P2_FAULT", "Pump P2 motor protection"))):
        cx, cy = x + (18 if i < 4 else 252), 534 + (i % 4) * 28
        p.two(p.ellipse, cx, cy + 4, 16, 16, when=f"{{{v(n)}}}", on=RED, off=OFF)
        p.text(cx + 26, cy, 206, 24, t, size=15)
    # ---- the plant model of this controller
    p.rect(x + 18, 656, 474, 1, LINE)
    p.text(x + 18, 666, 400, 24, "Plant model of this controller (test)", size=17, bold=True)
    for i, (t, n, u, step) in enumerate((("Outdoor temperature", "SIM_TOUT", "°C", 5), ("Hot water tapping", "SIM_TAP", "l/min", 5))):
        y, now = 700 + i * 46, f"{{{v(n)}}}"
        p.text(x + 18, y, 150, 38, t, size=15)
        value(x + 160, y + 4, 110, v(n), u, 18, f"{key}_{n}")
        low, high = (-60, 40) if n == "SIM_TOUT" else (0, 30)
        p.button(x + 288, y, 98, 38, f"-{step}", v(n), f"=Math.max({low}, {now} - {step})", id=f"{key}_{n}_DN")
        p.button(x + 394, y, 98, 38, f"+{step}", v(n), f"=Math.min({high}, {now} + {step})", id=f"{key}_{n}_UP")
    for i, n in enumerate(("P1", "P2")):
        y, trip = 792 + i * 46, v(f"SIM_{n}_TRIP")
        p.text(x + 18, y, 170, 38, f"{n} motor protection", size=15)
        p.text(x + 190, y, 80, 38, "TRIPPED", size=15, color=RED, bold=True, align="Right", when=f"{{{trip}}}")
        p.text(x + 190, y, 80, 38, "ok", size=15, color=GREEN, bold=True, align="Right", when=f"!{{{trip}}}")
        p.button(x + 288, y, 98, 38, "Trip", trip, True, id=f"{key}_{n}_TRIP")
        p.button(x + 394, y, 98, 38, "Reset", trip, False, id=f"{key}_{n}_RESET")


panel(20, "Structured Text", "PROG_ST", "S")
panel(545, "Function block diagram", "PROG_FBD", "F")
panel(1070, "Ladder", "PROG_LD", "L")
p.save()
