"""The operator page of the tuners: tc.sh hmi page.py <AMS NetId>
Desktop = a card for every loop of loops.json with an (i) button beside its controller, and the log.
FpTune = the one pop-up for all loops, a user control: the block ST_TuneHmi of a loop goes in as its parameter Dev, so it knows no loop.
Left the values and the tuner, right the trend of the test. The trend is two polylines whose points the PLC writes as texts."""
import json
from pathlib import Path

from hmi_page import Control, Page

D = json.loads((Path(__file__).parent / "loops.json").read_text())
LOOPS, DEF = D["loops"], D["defaults"]
W, H = 1600, 900
WHITE, CLEAR, INK, DIM, CARD, LINE, BG, BAR = "#ffffff", "rgba(0,0,0,0)", "#1e252b", "#66707a", "#ffffff", "#d3d9df", "#eef1f4", "#1f2a35"
BLUE, GREEN, AMBER, RED, TEAL, CHIP, BTN, EDGE, ORANGE = "#2f6fd0", "#2e9e5b", "#e09a1a", "#d2352b", "#0f8b8d", "#e9edf1", "#e3e8ed", "#3a434c", "#c2711a"


def path(x):
    return f"MAIN.Dh.T{x['dh']}.H" if x["bind"] == "FB_PI" else f"MAIN.Loop{x['id']}.Tune.H"


def unit(x):
    return "°C" if x["bind"] == "FB_PI" else "%"


def mode(sym):
    return f"={{{sym}.Running}} ? 'TUNE' : {{{sym}.Mode}} == 2 ? 'AUTO' : {{{sym}.Mode}} == 1 ? 'MAN' : {{{sym}.Mode}} == 3 ? 'CAS' : 'OFF'"


def pill(p, x, y, w, h, sym, id=None):
    for when, col in ((f"{{{sym}.Running}}", AMBER), (f"!{{{sym}.Running}} && {{{sym}.Mode}} >= 2", GREEN), (f"!{{{sym}.Running}} && {{{sym}.Mode}} < 2", "#8a939b")):
        p.rect(x, y, w, h, col, radius=h // 2, when=when)
    p.text(x, y, w, h, mode(sym), size=14, bold=True, color=WHITE, align="Center", id=id)


# --------------------------------------------------------------------------------------------------------------- the pop-up
FX, FY, FW, FH = 50, 74, 1500, 806


def faceplate():
    p = Control("FpTune", FW, FH, {"Dev": "symbol", "Tag": "text", "Text": "text", "Unit": "text"}, WHITE)
    d = "@Dev"

    def t(x, y, w, h, text, size=13, color=INK, **k):
        p.text(x, y, w, h, text, size=size, color=color, **k)
    p.rect(0, 0, FW, FH, WHITE, BAR, 2)
    p.rect(0, 0, FW, 54, BAR)
    t(22, 8, 130, 38, "={@Tag}", 24, WHITE, bold=True, id="FpTag"); t(156, 8, 620, 38, "={@Text}", 16, "#c9d2da")
    pill(p, 1218, 12, 96, 30, d, id="FpMode")
    p.button(1386, 9, 96, 36, "Close  X", "~Sel", "", size=14, id="bClose", also=[("~Ask", "")])
    # ---- values
    for i, (label, e, col) in enumerate((("PV", "Pv", BLUE), ("Set value", "Sp", GREEN), ("Output to the valve", "Out", ORANGE))):
        x = 22 + i * 228
        p.rect(x, 68, 216, 76, "#f7f9fb", LINE, 1, radius=6)
        t(x + 12, 72, 190, 20, label, 12, DIM)
        t(x + 12, 92, 192, 46, f"={{@Dev.{e}}}.toFixed(1) + ' ' + " + ("'%'" if e == "Out" else "{@Unit}"), 30, col, bold=True, align="Right", id=f"Fp{e}")
    # ---- mode
    y = 156
    t(22, y, 50, 34, "Mode", 13, DIM)
    for i, (label, m) in enumerate((("Man", 1), ("Auto", 2))):
        p.rect(72 + i * 86, y - 3, 84, 40, TEAL, radius=4, when=f"{{@Dev.HasMan}} && {{@Dev.Mode}} == {m}")
        p.button(75 + i * 86, y, 78, 34, label, f"{d}.Mode", m, size=14, when="{@Dev.HasMan}", id=f"Mode{m}")
    t(75, y, 260, 34, "={@Dev.Mode} == 2 ? 'Auto (no manual mode here)' : 'Off'", 13, when="!{@Dev.HasMan}")
    t(262, y, 100, 34, "Man output, %", 12, DIM, when="{@Dev.HasMan} && {@Dev.Mode} == 1")
    p.number(356, y + 2, 72, 30, f"{d}.OpOut", 0, 100, 1, size=14, id="InOut", visibility="={@Dev.HasMan} && {@Dev.Mode} == 1 ? 'Visible' : 'Collapsed'")
    t(440, y, 252, 34, "=({@Dev.Dir} ? 'Direct (cooling)' : 'Reverse (heating)') + ', output ' + {@Dev.OutLo}.toFixed(0) + ' to ' + {@Dev.OutHi}.toFixed(0) + ' %'", 12, DIM, align="Right")
    # ---- the tuning in force
    y = 204
    p.rect(22, y - 4, 672, 1, LINE)
    for i, (label, pin, lo, hi, dig, when) in enumerate((("Gain Kp, % per %", "Kp", DEF["kp"][0], DEF["kp"][1], 2, None), ("Integral time Ti, s", "Ti", 0, DEF["ti"][1], 1, None), ("Derivative time Td, s", "Td", 0, DEF["ti"][1], 1, "{@Dev.HasTd}"))):
        x = 22 + i * 150
        t(x, y, 146, 20, label, 12, DIM, when=when)
        p.number(x, y + 22, 110, 34, f"{d}.{pin}", lo, hi, dig, size=17, is_enabled="=!{@Dev.Running}", id=f"In{pin}", **({"visibility": f"={when} ? 'Visible' : 'Collapsed'"} if when else {}))
    t(322, y + 22, 140, 34, "={@Dev.PBand} > 0 ? 'band ' + {@Dev.PBand}.toFixed(1) + ' K' : ''", 14, id="FpBand")
    t(480, y, 214, 20, "={@Dev.Undone} ? 'Last tuning undone' : 'Last tuning applied'", 12, DIM, align="Right")
    t(480, y + 22, 214, 34, "={@Dev.TimeApp} ? {@Dev.TimeApp} : 'never'", 14, align="Right", id="FpApp")
    # ---- the test
    y = 278
    p.rect(22, y - 6, 672, 1, LINE)
    can = "!{@Dev.Running} && {@Dev.Step} != 4"
    p.button(22, y, 112, 38, "Start test", "~Ask", "{@Tag}", size=14, fill="#d5eeee", when=can, id="bStart")
    p.button(22, y, 112, 38, "Abort", f"{d}.OpAbort", True, size=14, fill="#f6d5d2", when="{@Dev.Running}", id="bAbort")
    p.button(22, y, 112, 38, "Discard result", f"{d}.OpAbort", True, size=13, when="{@Dev.Step} == 4", id="bDiscard")
    for i, (n, label) in enumerate(((1, "Check"), (2, "Settle"), (3, "Relay"), (4, "Result"))):
        x = 146 + i * 138
        on = f"{{@Dev.Step}} == {n}"
        p.rect(x, y + 3, 130, 32, CHIP, LINE, 1, radius=16)
        p.rect(x, y + 3, 130, 32, TEAL, radius=16, when=on)
        t(x, y + 3, 130, 32, label, 13, DIM, align="Center", when=f"!({on})")
        t(x, y + 3, 130, 32, label, 13, WHITE, bold=True, align="Center", when=on)
    y = 326
    p.rect(22, y, 672, 58, "#f7f9fb", LINE, 1, radius=6)
    t(34, y + 4, 420, 26, "={@Dev.Step} == 0 ? 'No test' : {@Dev.Step} == 1 ? '1  Check' : {@Dev.Step} == 2 ? '2  Settle' : {@Dev.Step} == 3 ? '3  Relay, cycle ' + ({@Dev.Cycle} + 1) + ', ' + {@Dev.Good} + ' of 3 alike' : {@Dev.Step} == 4 ? '4  Result' : 'Aborted'", 15, bold=True, id="FpStep")
    t(560, y + 4, 122, 26, "={@Dev.Step} == 0 ? '' : {@Dev.StepT}.toFixed(0) + ' s'", 15, align="Right", id="FpTime")
    t(34, y + 29, 650, 24, "={@Dev.Step} == 2 ? 'next: PV steady near the set value for " + str(DEF["settle"]) + " s' : {@Dev.Step} == 3 ? 'next: three cycles alike within 10 %, the first one is dropped' : "
      "{@Dev.Step} == 4 ? 'next: Apply the proposal, or discard it' : 'next: Start. It measures the loop and proposes a tuning; nothing is changed until Apply'", 12, DIM, when="!{@Dev.Fault}")
    t(34, y + 29, 650, 24, "={@Dev.Info}", 14, RED, bold=True, when="{@Dev.Fault}", id="FpInfo")
    p.rect(22, y + 66, 672, 8, CHIP); p.rect(22, y + 66, "={@Dev.Progress} * 6.72", 8, TEAL)
    # ---- the result
    y = 412
    t(22, y, 672, 22, "=!{@Dev.Valid} ? 'No result yet' : {@Dev.Fresh} ? 'Result of this test' : 'Result of an earlier test, ' + {@Dev.TimeRes}", 14, bold=True, id="FpRes")
    for i, (label, e) in enumerate((("Ku, ultimate gain", "{@Dev.Ku}.toFixed(2)"), ("Tu, period", "{@Dev.Tu}.toFixed(1) + ' s'"), ("a, swing", "{@Dev.Amp}.toFixed(2) + ' %'"), ("d, relay", "{@Dev.Dz}.toFixed(1) + ' %'"), ("h, hysteresis", "{@Dev.Hz}.toFixed(2) + ' %'"))):
        x = 22 + i * 136
        t(x, y + 24, 132, 18, label, 12, DIM)
        for fresh, col in (("{@Dev.Fresh}", INK), ("{@Dev.Valid} && !{@Dev.Fresh}", "#9aa3ab")):
            t(x, y + 42, 132, 30, "=" + e, 20, col, bold=True, when=fresh, id=f"Fp{label[:2]}" if col == INK and i < 2 else None)
    # ---- rule
    y = 498
    p.rect(22, y - 6, 672, 1, LINE)
    t(22, y + 4, 50, 34, "Rule", 13, DIM)
    for i, (label, n) in enumerate((("Calm PI", 1), ("Fast PI", 2), ("PID", 3))):
        when = "{@Dev.HasTd}" if n == 3 else None
        p.rect(72 + i * 126, y + 1, 124, 40, TEAL, radius=4, when=f"{{@Dev.Rule}} == {n}")
        p.button(75 + i * 126, y + 4, 118, 34, label, f"{d}.Rule", n, size=14, when=when, id=f"Rule{n}")
    t(458, y + 4, 236, 34, "={@Dev.Rule} == 1 ? 'slower, little or no overshoot' : {@Dev.Rule} == 2 ? 'faster, about 15 to 20 % overshoot' : {@Dev.NoD} ? 'no D part: dead time too long for it' : 'only where the PV is quiet'", 12, DIM, align="Right")
    # ---- present, proposed, old
    y = 550
    p.rect(22, y, 672, 26, CHIP)
    for x, w, label in ((130, 90, "present"), (240, 90, "proposed"), (350, 90, "change"), (460, 110, "before Apply")):
        t(x, y, w, 26, label, 12, DIM, align="Right")
    for i, (label, pin, dig, ch) in enumerate((("Kp, % per %", "Kp", 2, "DKp"), ("Ti, s", "Ti", 1, "DTi"), ("Td, s", "Td", 1, None))):
        yy = y + 28 + i * 32
        has = "{@Dev.HasTd}" if pin == "Td" else "true"
        p.rect(22, yy + 31, 548, 1, LINE, when=has)
        t(30, yy, 110, 30, label, 14, when=has)
        t(130, yy, 90, 30, f"={{@Dev.{pin}}}.toFixed({dig})", 16, align="Right", when=has, id=f"Now{pin}")
        t(240, yy, 90, 30, f"={{@Dev.P{pin}}}.toFixed({dig})", 16, TEAL, bold=True, align="Right", when="{@Dev.Fresh} && " + has, id=f"New{pin}")
        if ch:
            t(350, yy, 90, 30, f"=({{@Dev.{ch}}} > 0 ? '+' : '') + {{@Dev.{ch}}}.toFixed(0) + ' %'", 14, align="Right", when="{@Dev.Fresh}")
        t(460, yy, 110, 30, f"={{@Dev.Old{pin}}}.toFixed({dig})", 14, DIM, align="Right", when="{@Dev.CanUndo} && " + has)
    p.button(584, y + 34, 110, 40, "Apply", f"{d}.OpApply", True, size=16, fill="#bfe6d0", when="{@Dev.Fresh} && {@Dev.Step} == 4", id="bApply")
    p.button(584, y + 82, 110, 40, "Undo", f"{d}.OpUndo", True, size=15, when="{@Dev.CanUndo}", id="bUndo")
    t(30, 680, 664, 22, "A value was cut to its limits: look at the loop before you apply it", 13, RED, bold=True, when="{@Dev.Fresh} && {@Dev.Clamp}")
    t(30, 680, 664, 22, "={@Dev.PBand} > 0 ? 'proposed proportional band ' + {@Dev.PPBand}.toFixed(1) + ' K' : ''", 13, DIM, when="{@Dev.Fresh} && !{@Dev.Clamp}")
    t(22, 756, 672, 36, "Tuning on a real plant needs a person present: the test moves the valve, and the PV swings.", 12, DIM)
    # ---- trend: 720 x 300 and 720 x 180, the scale the PLC writes the points for
    x, y = 762, 100
    p.rect(712, 66, 772, 726, WHITE, LINE, 1, radius=6)
    t(726, 70, 400, 24, "Trend of the test", 14, bold=True); t(1100, 70, 382 - 12, 24, "='window ' + {@Dev.Win}.toFixed(0) + ' s'", 12, DIM, align="Right")
    for yy, hh in ((y, 300), (y + 344, 180)):
        p.rect(x, yy, 720, hh, "#f7f9fb", LINE, 1)
        for k in range(1, 6):
            p.rect(x + k * 120, yy, 1, hh, "#e4e8ec")
        for k in (1, 3):
            p.rect(x, yy + hh * k // 4, 720, 1, "#e4e8ec")
    p.rect(x, y + 150, 720, 1.5, GREEN); p.rect(x, y + 344 + 90, 720, 1, "#9aa3ab")
    for yy, s in ((y, "'+' + {@Dev.Guard}.toFixed(0)"), (y + 150, "'0'"), (y + 300, "'-' + {@Dev.Guard}.toFixed(0)")):
        t(716, yy - 10, 40, 20, "=" + s, 11, DIM, align="Right")
    for yy, s in ((y + 344, "+25"), (y + 344 + 90, "0"), (y + 344 + 180, "-25")):
        t(716, yy - 10, 40, 20, s, 11, DIM, align="Right")
    p.polyline(x, y, 720, 300, "={@Dev.PtsE} ? {@Dev.PtsE} : '0,0'", BLUE, 2.5, id="LineE")
    p.polyline(x, y + 344, 720, 180, "={@Dev.PtsU} ? {@Dev.PtsU} : '0,0'", ORANGE, 2.5, id="LineU")
    t(x, y + 304, 720, 20, "PV minus set value, % of span. At top and bottom the test aborts", 12, BLUE)
    t(x, y + 344 + 184, 720, 20, "Output, %, against its mean value before the test", 12, ORANGE)
    # ---- the one question before the start
    with p.group(22, 270, 672, 130, when=f"{{~Ask}} == {{@Tag}} && {can}", id="AskBox"):
        p.rect(0, 0, 672, 130, "#fff7e6", AMBER, 2, radius=6)
        t(16, 8, 640, 26, "Start the test?", 17, bold=True)
        t(16, 36, 640, 40, "='The output will step by ±' + {@Dev.D0}.toFixed(0) + ' % for several minutes and the PV will swing. The test ends by itself if the PV leaves ±' + {@Dev.Guard}.toFixed(0) + ' % of its span.'", 13, word_wrap=True)
        p.button(16, 82, 150, 38, "Yes, start", f"{d}.OpStart", True, size=14, fill="#bfe6d0", id="bYes", also=[("~Ask", "")])
        p.button(180, 82, 110, 38, "No", "~Ask", "", size=14, id="bNo")
    p.save()


# ------------------------------------------------------------------------------------------------------------------ the page
def card(p, x, y, w, h, lp):
    s, key = path(lp), lp["id"]

    def t(a, b, c, d, text, size=13, color=INK, **k):
        p.text(x + a, y + b, c, d, text, size=size, color=color, **k)
    p.rect(x, y, w, h, CARD, LINE, 1, radius=8)
    t(16, 8, 110, 30, lp["tag"], 20, bold=True); t(120, 8, w - 130, 30, lp["text"], 13, DIM)
    # pipe, valve, plant, sensor
    py = y + 190
    p.rect(x + 20, py - 5, w - 40, 10, "#9aa6b2")
    vx = x + 90
    p.rect(vx - 1, py - 40, 2, 40, EDGE); p.rect(vx - 13, py - 54, 26, 16, CARD, EDGE, 2, radius=2)
    for when, col in ((f"{{{s}.Out}} > 0.5", GREEN), (f"!({{{s}.Out}} > 0.5)", "#b0b6bc")):
        p.polygon(vx - 24, py - 15, 24, 30, [(0, 0), (24, 15), (0, 30)], col, EDGE, 1.5, when=when)
        p.polygon(vx, py - 15, 24, 30, [(24, 0), (0, 15), (24, 30)], col, EDGE, 1.5, when=when)
    bx = x + w * 0.5
    p.rect(bx - 30, py - 30, 60, 60, CARD, EDGE, 2); p.polygon(bx - 30, py - 30, 60, 60, [(0, 60), (60, 0), (60, 1.5), (1.5, 60)], EDGE)
    tx = x + w - 90
    p.rect(tx - 1, py - 40, 2, 36, EDGE); p.ellipse(tx - 20, py - 78, 40, 40, CARD, EDGE, 2)
    p.text(tx - 20, py - 78, 40, 40, "TT", size=13, bold=True, align="Center")
    # controller with its signal lines, the button, the marker
    cy = y + 72
    p.rect(tx - 1, cy, 2, py - 78 - cy, "#8a939b"); p.rect(bx + 24, cy - 1, tx - bx - 24, 2, "#8a939b")
    p.rect(vx - 1, cy, 2, py - 54 - cy, "#8a939b"); p.rect(vx, cy - 1, bx - 24 - vx, 2, "#8a939b")
    p.ellipse(bx - 25, cy - 25, 50, 50, CARD, EDGE, 2); p.text(bx - 25, cy - 25, 50, 50, "TIC", size=14, bold=True, align="Center")
    p.button(bx + 34, cy - 34, 28, 28, "i", "~Sel", key, size=16, fill=TEAL, color=WHITE, id=f"Info{key}", border_radius={"topLeft": 14, "topRight": 14, "bottomLeft": 14, "bottomRight": 14, "topLeftUnit": "px", "topRightUnit": "px", "bottomLeftUnit": "px", "bottomRightUnit": "px"})
    p.rect(bx - 98, cy - 34, 64, 26, AMBER, radius=13, when=f"{{{s}.Running}}")
    p.text(bx - 98, cy - 34, 64, 26, "TUNE", size=13, bold=True, color=WHITE, align="Center", when=f"{{{s}.Running}}", id=f"Tune{key}")
    # values
    cw = (w - 32) / 3
    for i, (label, e, col, u) in enumerate((("PV", "Pv", BLUE, unit(lp)), ("Set value", "Sp", GREEN, unit(lp)), ("Output", "Out", ORANGE, "%"))):
        t(16 + i * cw, 238, cw, 18, label, 12, DIM); t(16 + i * cw, 256, cw, 40, f"={{{s}.{e}}}.toFixed(1) + ' {u}'", 25, col, bold=True, id=f"{e}{key}")
    p.rect(x + 16, y + 304, w - 32, 1, LINE)
    pill(p, x + 16, y + 316, 76, 28, s)
    t(108, 312, w - 120, 36, f"='Kp ' + {{{s}.Kp}}.toFixed(2) + '    Ti ' + {{{s}.Ti}}.toFixed(0) + ' s' + ({{{s}.Td}} > 0 ? '    Td ' + {{{s}.Td}}.toFixed(1) + ' s' : '')", 15)


def desktop():
    p = Page("Desktop", W, H, BG)
    p.local("Sel", ""); p.local("Ask", "")
    p.rect(0, 0, W, 60, BAR)
    p.text(20, 12, 420, 36, "PID auto-tuner, one for each loop", size=21, bold=True, color=WHITE)
    p.text(450, 12, 380, 36, "the i beside a controller opens its settings", size=13, color="#c9d2da")
    p.text(1010, 12, 210, 36, "Speed of the plant model", size=13, color="#c9d2da", align="Right")
    for i, k in enumerate((1, 10, 60)):
        p.rect(1231 + i * 62, 11, 58, 38, TEAL, radius=4, when=f"{{MAIN.Clock.Warp}} == {k}")
        p.button(1234 + i * 62, 14, 52, 32, f"x{k}", "MAIN.Clock.Warp", k, size=14, id=f"Warp{k}")
    p.text(1420, 12, 166, 36, "{MAIN.Evt.Now}", size=13, color=WHITE, align="Right")
    own, heat = [x for x in LOOPS if x["bind"] == "LibPid"], [x for x in LOOPS if x["bind"] == "FB_PI"]
    for i, lp in enumerate(own):
        card(p, 16 + i * 528, 72, 512, 360, lp)
    for i, lp in enumerate(heat):
        card(p, 16 + i * 400, 444, 384, 360, lp)
    p.rect(816, 444, 768, 360, CARD, LINE, 1, radius=8)
    p.text(832, 452, 500, 28, "Log of the tuners, the newest first", size=14, bold=True)
    for k in range(1, 9):
        y, s = 484 + (k - 1) * 39, f"MAIN.Evt.Line{k}"
        p.rect(832, y, 736, 1, LINE)
        p.text(832, y + 2, 160, 34, f"{{{s}.Time_}}", size=13, color=DIM)
        p.text(1000, y + 2, 60, 34, f"{{{s}.Tag}}", size=14, bold=True)
        for when, col in ((f"{{{s}.What}} == 'aborted' || {{{s}.What}} == 'refused'", RED), (f"{{{s}.What}} != 'aborted' && {{{s}.What}} != 'refused'", TEAL)):
            p.text(1066, y + 2, 76, 34, f"{{{s}.What}}", size=14, bold=True, color=col, when=when)
        p.text(1144, y + 2, 432, 34, f"{{{s}.Text}}", size=13, id=f"Log{k}")
    p.text(20, 816, 1560, 60, "Tuning on a real plant needs a person present: the test steps the valve for several minutes and makes the measured value swing. "
           "The tuner only proposes: nothing changes in the controller until Apply, and Undo puts the old values back. All plants on this page are models.", size=13, color=DIM, word_wrap=True)
    with p.group(0, 60, W, H - 60, when="{~Sel} != ''", id="Shade"):     # takes the clicks beside the pop-up
        p.rect(0, 0, W, H - 60, "rgba(25,33,41,0.6)")
    for lp in LOOPS:
        p.use("FpTune", FX, FY, FW, FH, when=f"{{~Sel}} == '{lp['id']}'", id=f"Fp{lp['id']}", Dev=f"{{{path(lp)}}}", Tag=lp["tag"], Text=lp["text"], Unit=unit(lp))
    p.save()


if __name__ == "__main__":
    faceplate()
    desktop()
