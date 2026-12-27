#!/usr/bin/env python3
"""plot.py: the set value steps before and after tuning, from results/T6.json and results/T13.json -> img/*.png. Needs Pillow only.
The step comes at 0 s; 20 s before it are drawn from the first sample, so that it can be seen. All panels of a picture have the same scales."""
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
W, H, L, R, T, GAP, B, PRE = 640, 470, 58, 16, 62, 34, 44, 20.0
PV, SP, OUT, INK, DIM, GRID = "#2f6fd0", "#2e9e5b", "#c2711a", "#1e252b", "#66707a", "#e4e8ec"


def font(size):
    for f in ("/System/Library/Fonts/Supplemental/Arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            pass
    return ImageFont.load_default()


def panel(d, x0, y0, title, rows, sp0, pv, out, unit):
    """rows [t, PV, set value, output]; pv = (low, high, step) and out = the same for the lower plot"""
    d.text((x0 + L, y0 + 8), title, INK, font(15))
    tend = rows[-1][0]
    x = lambda t: x0 + L + (t + PRE) / (tend + PRE) * (W - L - R)
    ha = (H - T - B - GAP) * 0.62
    hb = (H - T - B - GAP) * 0.38
    pts = [[-PRE, rows[0][1], sp0, None], [0, rows[0][1], sp0, None]] + rows
    for (lo, hi, step), top, h, name, curves in ((pv, y0 + T, ha, unit, ((SP, 2), (PV, 1))), (out, y0 + T + ha + GAP, hb, "Output, %", ((OUT, 3),))):
        y = lambda v: top + h - (v - lo) / (hi - lo) * h
        v = lo
        while v <= hi + 1e-9:
            d.line([(x(-PRE), y(v)), (x(tend), y(v))], GRID)
            d.text((x0 + L - 8, y(v)), f"{v:g}", DIM, font(12), anchor="rm")
            v += step
        for t in range(0, int(tend) + 2, 100):
            d.line([(x(t), top), (x(t), top + h)], GRID)
            if top > y0 + T:
                d.text((x(t), top + h + 6), f"{t} s", DIM, font(12), anchor="ma")
        d.text((x0 + L, top - 17), name, DIM, font(12))
        for color, k in curves:
            line = [(x(r[0]), y(min(max(r[k], lo), hi))) for r in pts if r[k] is not None]
            d.line(line, color, 3, joint="curve")


def picture(name, panels, cols):
    rows = (len(panels) + cols - 1) // cols
    im = Image.new("RGB", (W * cols, H * rows + 30), "white")
    d = ImageDraw.Draw(im)
    for i, p in enumerate(panels):
        panel(d, i % cols * W, i // cols * H, *p)
    x = L
    for color, text in ((PV, "PV"), (SP, "set value"), (OUT, "output")):
        d.line([(x, H * rows + 14), (x + 26, H * rows + 14)], color, 3)
        d.text((x + 32, H * rows + 14), text, INK, font(13), anchor="lm")
        x += 130
    im.save(HERE / "img" / name)
    print(name)


if __name__ == "__main__":
    r = json.loads((HERE / "results/T6.json").read_text())
    n, c = r["notes"], {x["check"]: x["got"] for x in r["checks"]}
    a, b = (c[f"overshoot {k}, % of the step"] for k in ("before", "after"))
    pv, out = (45, 65, 5), (0, 60, 20)
    picture("T6-before-after.png", [
        (f"Model B before: Kp 2.00, Ti 120 s. Overshoot {a:.0f} %, settled after {n['inside before, s']:.0f} s", r["data"]["before"], 50, pv, out, "PV, %"),
        (f"After calm PI: Kp {n['Kp']:.2f}, Ti {n['Ti']:.1f} s. Overshoot {b:.0f} %, settled after {n['inside after, s']:.0f} s", r["data"]["after"], 50, pv, out, "PV, %")], 2)
    r = json.loads((HERE / "results/T13.json").read_text())
    n, panels, last = r["notes"], [], {}
    for k, name in (("TC1", "hot water"), ("TC2", "heating")):
        for when, band, ti in (("before", "PBand", "Ti"), ("after", "PPBand", "PTi")):
            rows = r["data"][f"{k} {when}"]
            last[f"{k} {when}"] = max([t for t, y, sp, u in rows if abs(y - sp) > 0.6] or [0])
            lo = 55 if k == "TC1" else 43
            panels.append((f"{k} {name}, {when}: band {n[k][band]:.1f} K, Ti {n[k][ti]:.1f} s", rows, rows[0][2] - 5, (lo, lo + 10, 2), (0, 80, 20), "PV, °C"))
    picture("T13-before-after.png", panels, 2)
    print("README, for good within 0.6 K after, s:", last)
