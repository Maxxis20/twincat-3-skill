"""One room in the three styles side by side, live: tc.sh hmi page_styles.py <AMS NetId>. For the choice of a style only."""
from hmi_page import Page

from page_room import D, H, THEMES, W, Room, use

ROOM = next(r for r in D["rooms"] if r["tag"] == "CR103")
p = Page("Desktop", 3 * W + 80, H + 80, "#ffffff")
p.local("Sel", "")
for k in (1, 2, 3):
    Room(k).draw(close=False).save()
    x = 20 + (k - 1) * (W + 20)
    p.text(x, 8, W, 44, f"{k}  {THEMES[k]['name']}", size=26, bold=True)
    use(p, k, x, 56, ROOM, "MAIN.Floor.CR103", id=f"Style{k}")
p.save()
