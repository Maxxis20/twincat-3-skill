"""The room pop-up as a user control, in three styles, the third dark (3) or light (4); imported by the page scripts. One control serves every room: its parameters are the room's
blocks Dev (FB_ROOM.H), Op (its set values), Hv and Cv (its valve controllers), and texts. It knows no room."""
import json
from pathlib import Path

from hmi_page import Control

D = json.loads((Path(__file__).parent / "rooms.json").read_text())
SET = {n: (lo, hi, dig) for n, d, lo, hi, dig, t in D["set"]}
W, H = 760, 810
CLEAR = "rgba(0,0,0,0)"
MODES = ("Auto", "Occupied", "Standby", "Unoccupied")
WHY = ("minimum of the mode", "asked for by CO2", "asked for by the cooling", "asked for by humidity", "fixed: a sensor is faulted")
ALARMS = (("AlmCO2", "CO2 high"), ("AlmTemp", "Temperature"), ("AlmSens", "Sensor fault"), ("AlmVav", "Airflow"),
          ("AlmCond", "Condensation"), ("AlmLink", "Input without source"), ("AlmHv", "Heating valve"), ("AlmCv", "Cooling valve"))

THEMES = {
    # 1: grey, colour only where something is wrong
    1: dict(name="High performance", bg="#d5d8da", card="#d5d8da", line="#aab0b5", head="#d5d8da", head_ink="#23292e", ink="#23292e", dim="#4b545b", value="#14304f", heat="#59636b", cool="#59636b",
            band="#9fa8ae", track="#c3c8cb", ok="#59636b", occ="#59636b", idle="#aab0b5", btn="#e4e6e7", btn_ink="#23292e", on="#59636b", on_ink="#ffffff", box="#eceeef", lamp="#bcc2c6",
            air="#59636b", tline="#14304f", hline="#8b949a", cline="#8b949a", alarm="#c62828", warn="#8a5200", radius=0, plot="#cdd1d3",
            tint={-1: "#b9c6d2", 0: "#e4e6e7", 1: "#d8c8bc"}, wall="#59636b", duct="#b4babe", floor="#cbcfd2", core="#bcc2c6", lounge="#c8ccce", faulty="#aab0b5"),
    # 2: white cards, colour tells what a thing is
    2: dict(name="Cards", bg="#e9edf1", card="#ffffff", line="#d5dbe1", head="#1f2a35", head_ink="#ffffff", ink="#1e252b", dim="#5a646e", value="#1e252b", heat="#d9682a", cool="#2f7fd0",
            band="#cdebd8", track="#e6eaee", ok="#2e9e5b", occ="#2e9e5b", idle="#b9c1c8", btn="#e3e8ed", btn_ink="#1e252b", on="#0f8b8d", on_ink="#ffffff", box="#ffffff", lamp="#d5dbe1",
            air="#0f8b8d", tline="#1e252b", hline="#d9682a", cline="#2f7fd0", alarm="#d2352b", warn="#b8720a", radius=8, plot="#f7f9fb",
            tint={-1: "#d3e4f6", 0: "#dcefe1", 1: "#fbdcc4"}, wall="#2b3640", duct="#c3d2df", floor="#f4f6f8", core="#d9dee3", lounge="#f1ece0", faulty="#e3e6e9"),
    # 3: dark, dials
    3: dict(name="Dark with dials", bg="#141b23", card="#1e2832", line="#33414e", head="#141b23", head_ink="#f1f5f8", ink="#e6edf2", dim="#a3b1bd", value="#ffffff", heat="#ff9a56", cool="#5db4ff",
            band="#235c47", track="#2c3945", ok="#48d597", occ="#48d597", idle="#5a6875", btn="#2f3d4a", btn_ink="#e6edf2", on="#1fa2a4", on_ink="#ffffff", box="#111820", lamp="#3a4855",
            air="#36c6c8", tline="#ffffff", hline="#ff9a56", cline="#5db4ff", alarm="#ff5a4f", warn="#ffc04d", radius=10, plot="#17202a",
            tint={-1: "#1d3b58", 0: "#1f3b34", 1: "#57341f"}, wall="#6b7c8a", duct="#33485a", floor="#19222b", core="#27323d", lounge="#2b2f33", faulty="#343c44"),
}

# 4: the light mode of style 3: the same layout with the light colours of style 2
THEMES[4] = dict(THEMES[2], name="Light with dials", lamp="#e6eaee", occ="#2e9e5b", warn="#9a5f00")


class Room:
    def __init__(self, style, name=None):
        self.th = THEMES[style]
        self.style = style
        self.p = Control(name or f"FpRoom{style}", W, H, {"Dev": "symbol", "Op": "symbol", "Hv": "symbol", "Cv": "symbol", "Tag": "text", "Label": "text", "Size": "text"}, self.th["bg"])

    def __getattr__(self, k):
        return self.th[k]

    # ---- parts
    def t(self, x, y, w, h, text, size=13, color=None, **k):
        return self.p.text(x, y, w, h, text, size=size, color=color or self.ink, **k)

    def card(self, x, y, w, h, title):
        if self.style == 1:
            self.p.rect(x, y, w, 1, self.line)
        else:
            self.p.rect(x, y, w, h, self.card_, self.line, 1, radius=self.radius)
        self.t(x + 12, y + 5, w - 24, 22, title, 13, self.dim, bold=True)

    @property
    def card_(self):
        return self.th["card"]

    def btn(self, x, y, w, h, text, sym, val, on=None, size=13, **k):
        """on: the choice in force is filled"""
        rim = {"border_color": {"color": self.line}}
        if on:
            self.p.button(x, y, w, h, text, sym, val, size=size, fill=self.th["on"], color=self.on_ink, when=on, **rim)
            self.p.button(x, y, w, h, text, sym, val, size=size, fill=self.th["btn"], color=self.btn_ink, when=f"!({on})", **rim, **k)
        else:
            self.p.button(x, y, w, h, text, sym, val, size=size, fill=self.th["btn"], color=self.btn_ink, **rim, **k)

    def num(self, x, y, w, pin, **k):
        lo, hi, dig = SET[pin]
        self.p.number(x, y, w, 28, f"@Op.{pin}", lo, hi, dig, size=15, value_color={"color": self.ink}, background_color={"color": self.box}, id=f"In{pin}", **k)

    def bar(self, x, y, w, h, value, full, color, when=None):
        """value, full: expressions"""
        self.p.rect(x, y, w, h, self.track, radius=min(self.radius, h // 2))
        self.p.rect(x, y, f"=Math.max(0, Math.min({w}, {value} / Math.max({full}, 0.001) * {w}))", h, color, radius=min(self.radius, h // 2), when=when)

    def scale(self, x, y, w, value, lo, hi, a, b, bad, marks=()):
        """a level on a scale with its good band a..b (expressions) and a pointer"""
        def px(e):
            return f"Math.max(0, Math.min({w}, ({e} - {lo}) / {hi - lo} * {w}))"
        self.p.rect(x, y, w, 12, self.track)
        self.p.rect(f"={x} + {px(a)}", y, f"=Math.max(0, {px(b)} - {px(a)})", 12, self.band)
        for m, col in marks:
            self.p.rect(f"={x} + {px(m)} - 1", y - 3, 2, 18, col)
        self.p.polygon(f"={x} + {px(value)} - 7", y - 11, 14, 12, [(0, 0), (14, 0), (7, 12)], self.ink, when=f"!({bad})")
        self.t(x - 10, y + 13, 40, 16, str(lo), 11, self.dim); self.t(x + w - 30, y + 13, 40, 16, str(hi), 11, self.dim, align="Right")

    def value(self, x, y, w, h, expr, unit, bad, size, id, align="Left"):
        self.t(x, y, w, h, f"={expr} + ' {unit}'", size, self.th["value"], bold=True, when=f"!({bad})", id=id, align=align)
        self.t(x, y, w, h, "fault", size, self.alarm, bold=True, when=bad, id=id + "Bad", align=align)

    def dial(self, x, y, d, value, lo, hi, a, b, col, bad):
        """a half ring with a good band and a needle, from plain shapes"""
        import math
        n, r1, r0 = 40, d / 2, d / 2 - 14
        for i in range(n):
            v = lo + (hi - lo) * (i + 0.5) / n
            p = [(d / 2 - r * math.cos(math.pi * q / n), d / 2 - r * math.sin(math.pi * q / n)) for r, q in ((r1, i + .12), (r1, i + .88), (r0, i + .88), (r0, i + .12))]
            pts = [(round(u, 1), round(w, 1)) for u, w in p]
            self.p.polygon(x, y, d, d / 2, pts, self.track, when=f"{v} < {a} || {v} > {b}")
            self.p.polygon(x, y, d, d / 2, pts, self.band, when=f"{v} >= {a} && {v} <= {b}")
            self.p.polygon(x, y, d, d / 2, pts, col, when=f"!({bad}) && Math.abs({value} - {v}) <= {(hi - lo) / n * 0.75}")

    # ---- the pop-up
    def draw(self, close=True):
        p, t = self.p, self.t
        L, R, CW = 14, 386, 360
        p.rect(0, 0, W, H, self.bg, self.line, 1)
        p.rect(0, 0, W, 54, self.head)
        t(18, 8, 110, 38, "={@Tag}", 24, self.head_ink, bold=True, id="FpTag"); t(124, 8, 100, 38, "={@Label}", 18, self.head_ink, id="FpLabel")
        t(226, 8, 170, 38, "={@Size}", 13, "#b9c4cd" if self.style != 1 else self.dim)
        p.rect(404, 13, 212, 28, self.alarm, radius=self.radius, when="{@Dev.nAlm} > 0")
        t(404, 13, 212, 28, "={@Dev.nAlm} + ({@Dev.nAlm} == 1 ? ' alarm' : ' alarms') + ({@Dev.Unack} ? ', new' : '')", 14, "#ffffff" if self.style != 3 else "#141b23", bold=True, align="Center", when="{@Dev.nAlm} > 0", id="FpAlm")
        t(404, 13, 212, 28, "no alarm", 13, "#b9c4cd" if self.style != 1 else self.dim, align="Center", when="{@Dev.nAlm} == 0")
        if close:
            self.p.button(658, 10, 88, 34, "Close  X", "~Sel", "", size=13, fill=self.th["btn"], color=self.btn_ink, id="bClose")
        # ---- occupancy
        y = 62
        self.card(L, y, CW, 148, "Occupancy")
        for when, col in (("{@Dev.Pir}", self.occ), ("!{@Dev.Pir}", self.idle)):
            p.ellipse(L + 26, y + 32, 18, 18, col, when=when); p.rect(L + 19, y + 53, 32, 22, col, radius=9, when=when)
        t(L + 66, y + 28, 280, 28, "={@Dev.Mode} == 1 ? 'Occupied' : {@Dev.Mode} == 2 ? 'Standby' : 'Unoccupied'", 20, self.th["value"], bold=True, id="FpMode")
        t(L + 66, y + 54, 290, 22, "=!{@Dev.PirOk} ? 'movement sensor: no signal' : {@Dev.Pir} ? 'movement' : {@Dev.Hold} > 0 ? 'no movement, counts as occupied for ' + Math.ceil({@Dev.Hold} / 60) + ' min' : 'no movement'", 13, self.dim, id="FpPir")
        for i, m in enumerate(MODES):
            self.btn(L + 12 + i * 85, y + 84, 81, 32, m, "@Op.ModeOvr", i, on=f"{{@Op.ModeOvr}} == {i}", size=12, id=f"bMode{i}", also=(("@Op.OvrNew", True),))
        t(L + 12, y + 119, 340, 22, "={@Dev.Forced} ? 'Forced by the operator' + ({@Dev.OvrLeft} > 0 ? ', ends in ' + {@Dev.OvrLeft}.toFixed(1) + ' h' : ', no end set') : 'Auto: by movement and building schedule'", 12, self.dim)
        # ---- air quality
        y = 218
        self.card(L, y, CW, 214, "Air quality")
        co2, sp, lim = "{@Dev.CO2}", "{@Op.CO2Sp}", "{@Op.CO2Lim}"
        if self.style in (3, 4):
            self.dial(L + 18, y + 32, 150, co2, 400, 1400, 400, sp, self.air, "{@Dev.CO2Bad}")
            self.value(L + 38, y + 78, 110, 30, co2 + ".toFixed(0)", "ppm", "{@Dev.CO2Bad}", 18, "FpCO2", "Center")
            t(L + 200, y + 34, 60, 30, "RH", 13, self.dim); self.value(L + 230, y + 34, 116, 30, "{@Dev.RH}.toFixed(0)", "%", "{@Dev.RHBad}", 22, "FpRH", "Right")
            t(L + 200, y + 70, 100, 26, "Dew point", 13, self.dim); t(L + 262, y + 70, 84, 26, "={@Dev.TBad} || {@Dev.RHBad} ? '--' : {@Dev.Dew}.toFixed(1) + ' °C'", 14, align="Right")
        else:
            t(L + 12, y + 32, 40, 34, "CO2", 13, self.dim); self.value(L + 50, y + 30, 150, 36, co2 + ".toFixed(0)", "ppm", "{@Dev.CO2Bad}", 26, "FpCO2")
            t(L + 206, y + 32, 30, 34, "RH", 13, self.dim); self.value(L + 230, y + 30, 116, 36, "{@Dev.RH}.toFixed(0)", "%", "{@Dev.RHBad}", 22, "FpRH", "Right")
            self.scale(L + 16, y + 82, 326, co2, 400, 1400, "400", sp, "{@Dev.CO2Bad}", ((lim, self.warn if self.style in (2, 4) else self.dim),))
            t(L + 50, y + 94, 260, 18, "='dew point ' + ({@Dev.TBad} || {@Dev.RHBad} ? '--' : {@Dev.Dew}.toFixed(1) + ' °C')", 12, self.dim, align="Center")
        for i, (label, pin, unit) in enumerate((("CO2: more air from", "CO2Sp", "ppm"), ("CO2: full airflow at", "CO2Lim", "ppm"), ("Humidity: more air from", "RhLim", "%RH"))):
            yy = y + 118 + i * 31
            t(L + 12, yy, 180, 28, label, 13); self.num(L + 216, yy, 88, pin); t(L + 310, yy, 44, 28, unit, 12, self.dim)
        # ---- ventilation
        y = 440
        self.card(L, y, CW, 142, "Ventilation")
        t(L + 12, y + 28, 220, 32, "={@Dev.QOk} ? {@Dev.Q}.toFixed(0) + ' l/s' : 'no signal'", 22, self.th["value"], bold=True, id="FpQ")
        t(L + 160, y + 28, 188, 32, "='set value ' + {@Dev.QSp}.toFixed(0) + ' l/s'", 14, align="Right", id="FpQSp")
        self.bar(L + 12, y + 66, 336, 12, "{@Dev.Q}", "{@Dev.QMax}", self.air, when="{@Dev.QOk}")
        p.rect(f"={L + 11} + Math.min(336, {{@Dev.QSp}} / Math.max({{@Dev.QMax}}, 1) * 336)", y + 62, 3, 20, self.ink)
        t(L + 12, y + 82, 20, 16, "0", 11, self.dim); t(L + 268, y + 82, 80, 16, "={@Dev.QMax}.toFixed(0)", 11, self.dim, align="Right")
        t(L + 40, y + 82, 260, 18, "=" + "".join(f"{{@Dev.QWhy}} == {i} ? '{s}' : " for i, s in enumerate(WHY[:-1])) + f"'{WHY[-1]}'", 12, self.dim, align="Center", id="FpWhy")
        t(L + 12, y + 108, 170, 26, "='Damper ' + ({@Dev.DamperOk} ? {@Dev.Damper}.toFixed(0) + ' % open' : 'no signal')", 13)
        t(L + 178, y + 108, 170, 26, "='Supply air ' + ({@Dev.TSupOk} ? {@Dev.TSup}.toFixed(1) + ' °C' : 'no signal')", 13, align="Right")
        # ---- alarms
        y = 590
        self.card(L, y, CW, 208, "Alarms")
        for i, (pin, label) in enumerate(ALARMS):
            xx, yy = L + 14 + i % 2 * 172, y + 32 + i // 2 * 31
            on = f"{{@Dev.{pin}}}"
            p.rect(xx, yy + 6, 14, 14, self.lamp, when=f"!{on}", radius=self.radius); p.rect(xx, yy + 6, 14, 14, self.alarm, when=on, radius=self.radius)
            t(xx + 22, yy, 146, 26, label, 13, when=f"!{on}"); t(xx + 22, yy, 146, 26, label, 13, self.alarm, bold=True, when=on)
        p.rect(L + 14, y + 170, 14, 14, self.warn, when="{@Dev.WrnFlat}", radius=self.radius); t(L + 36, y + 164, 200, 26, "Check a sensor: it stands still", 12, self.warn, when="{@Dev.WrnFlat}")
        t(L + 14, y + 164, 220, 26, "={@Dev.Rogue} ? 'left out of the duct pressure reset' : ''", 12, self.warn, when="!{@Dev.WrnFlat}")
        self.btn(L + 246, y + 162, 100, 32, "Acknowledge", "@Op.Ack", True, id="bAck", size=12)
        # ---- temperature
        y = 62
        self.card(R, y, CW, 192, "Temperature")
        T, h, c, tb = "{@Dev.T}", "{@Dev.SpH}", "{@Dev.SpC}", "{@Dev.TBad}"
        word = f"={tb} ? 'heating valve in its safe position' : {{@Dev.Comfort}} < 0 ? 'too cold' : {{@Dev.Comfort}} > 0 ? 'too warm' : 'comfortable'"
        if self.style in (3, 4):
            self.dial(R + 18, y + 32, 190, T, 14, 32, h, c, "#ffffff", tb)
            self.value(R + 43, y + 84, 140, 42, T + ".toFixed(1)", "°C", tb, 26, "FpT", "Center")
            t(R + 12, y + 128, 204, 22, word, 13, self.dim, align="Center", id="FpWord")
            for i, (label, e, col) in enumerate((("Heating below", h, self.heat), ("Cooling above", c, self.cool))):
                t(R + 224, y + 32 + i * 46, 126, 18, label, 12, self.dim, align="Right"); t(R + 224, y + 50 + i * 46, 126, 26, f"={e}.toFixed(1) + ' °C'", 18, col, bold=True, align="Right", id=f"FpSp{i}")
        else:
            self.value(R + 12, y + 28, 170, 48, T + ".toFixed(1)", "°C", tb, 36, "FpT")
            t(R + 12, y + 76, 180, 20, word, 13, self.dim, id="FpWord")
            for i, (label, e, col) in enumerate((("Heating below", h, self.heat), ("Cooling above", c, self.cool))):
                t(R + 184, y + 32 + i * 28, 100, 26, label, 13, self.dim); t(R + 270, y + 32 + i * 28, 78, 26, f"={e}.toFixed(1) + ' °C'", 16, col if self.style == 2 else self.ink, bold=True, align="Right", id=f"FpSp{i}")
            self.scale(R + 16, y + 112, 326, T, 14, 32, h, c, tb)
        t(R + 12, y + 152, 130, 32, "Offset of the room", 13)
        self.btn(R + 146, y + 152, 50, 32, "-0.5", "@Op.Offset", "={@Op.Offset} - 0.5", id="bOffDn")
        t(R + 200, y + 152, 78, 32, "=({@Op.Offset} > 0 ? '+' : '') + {@Op.Offset}.toFixed(1) + ' K'", 16, bold=True, align="Center", id="FpOff")
        self.btn(R + 282, y + 152, 50, 32, "+0.5", "@Op.Offset", "={@Op.Offset} + 0.5", id="bOffUp")
        # ---- valves
        y = 262
        self.card(R, y, CW, 142, "Valves")
        for i, (label, q, val, man, col) in enumerate((("Heating", "Hv", "{@Dev.Hv}", "{@Dev.HvMan}", self.heat), ("Cooling", "Cv", "{@Dev.Cv}", "{@Dev.CvMan}", self.cool))):
            yy = y + 30 + i * 42
            t(R + 12, yy, 62, 30, label, 14); t(R + 70, yy, 56, 30, f"={val}.toFixed(0) + ' %'", 17, self.th["value"], bold=True, align="Right", id=f"Fp{q}")
            self.bar(R + 134, yy + 10, 70, 10, val, "100", col)
            self.btn(R + 212, yy, 44, 30, "Auto", f"@{q}.OpMode", 2, on=f"!{man}", size=12, id=f"b{q}Auto")
            self.btn(R + 258, yy, 44, 30, "Hand", f"@{q}.OpMode", 1, on=man, size=12, id=f"b{q}Man")
            self.p.number(R + 305, yy + 1, 48, 28, f"@{q}.OpOut", 0, 100, 0, size=14, value_color={"color": self.ink}, background_color={"color": self.box}, id=f"In{q}", visibility=f"={man} ? 'Visible' : 'Collapsed'")
        t(R + 12, y + 114, 340, 22, "={@Dev.TWait} ? 'NO SENSOR VALUE YET: valves shut' : {@Dev.TBad} ? 'SENSOR FAULT: safe position' : {@Dev.Ilk} ? 'INTERLOCK: the other valve is open' : {@Dev.Guard} ? 'GUARD: cooling shut, risk of condensation' : ''", 13, self.warn, bold=True, id="FpValve")
        # ---- comfort set values
        y = 412
        self.card(R, y, CW, 126, "Set values, °C")
        t(R + 112, y + 5, 240, 20, "={@Dev.ParCut} ? 'a setting was out of range: put back' : {@Dev.ParLim} ? 'too close: a safe distance is kept' : ''", 12, self.warn, align="Right", id="FpPar")
        for i, m in enumerate(MODES[1:]):
            t(R + 96 + i * 88, y + 24, 80, 22, m, 12, self.dim, align="Center")
        for j, (label, k) in enumerate((("Heating", "H"), ("Cooling", "C"))):
            t(R + 12, y + 50 + j * 36, 80, 28, label, 13)
            for i, m in enumerate(("Occ", "Stby", "Unocc")):
                self.num(R + 98 + i * 88, y + 50 + j * 36, 76, k + m)
        # ---- trend: polylines of 320 x 200, points from the PLC
        y = 546
        self.card(R, y, CW, 252, "Last 8 hours")
        x0, y0, w0, h0 = R + 36, y + 32, 320, 200
        p.rect(x0, y0, w0, h0, self.plot, self.line, 1)
        for k in range(1, 4):
            p.rect(x0 + k * 80, y0, 1, h0, self.line); p.rect(x0, y0 + k * 50, w0, 1, self.line)
        for k in range(0, 5, 2):
            t(R - 2, y0 - 9 + k * 50, 34, 18, f"=({{@Dev.TrHi}} - ({{@Dev.TrHi}} - {{@Dev.TrLo}}) * {k / 4}).toFixed(1)", 11, self.dim, align="Right")
        for pts, col, line in (("PtsH", self.hline, 1.5), ("PtsC", self.cline, 1.5), ("PtsT", self.tline, 2.5)):
            p.polyline(x0, y0, w0, h0, f"={{@Dev.{pts}}} ? {{@Dev.{pts}}} : '0,0'", col, line, id="Ln" + pts)
        for k, s in enumerate(("-8 h", "-6 h", "-4 h", "-2 h", "now")):
            t(x0 - 20 + k * 80 - (14 if k == 4 else 0), y0 + h0 + 1, 40, 17, s, 11, self.dim, align="Center")
        t(R + 120, y + 5, 228, 22, "temperature between its set values", 12, self.dim, align="Right")
        return p


def use(page, style, x, y, room, base, **k):
    s = room
    page.use(f"FpRoom{style}", x, y, W, H, Dev=f"{{{base}.H}}", Op=f"{{{base}.Op}}", Hv=f"{{{base}.HvPid}}", Cv=f"{{{base}.CvPid}}",
             Tag=s["tag"], Label=s["label"], Size=f"{s['seats']} seats, {s['area']} m²", **k)
