"""hmi_page.py - write a TwinCAT HMI page (a .view file) from a few drawing calls; imported by a page script.

    from hmi_page import Page
    p = Page("Desktop", 1600, 900, "#eef1f4")
    p.text(20, 20, 300, 40, "Speed {MAIN.Pump.RPM} rpm", size=28)
    p.save()                                      # files go to the folder given as the page script's argument

{MAIN.x} in a text is a live PLC value. A value that starts with '=' is an expression: "={MAIN.x} ? 'on' : 'off'".
{~Tab} is a value of the page itself, in the browser (declare it: p.local("Tab", 1)); a button can write it: symbol "~Tab".
A user control is a drawing used several times, each time with another PLC block (Control below):
    c = Control("FpMotor", 420, 560, params={"Dev": "symbol", "Title": "text"})
    c.text(10, 10, 200, 30, "={@Dev.Running} ? 'runs' : 'stopped'")            # {@Dev.x}: element x of the block given as Dev
    c.save();  p.use("FpMotor", 900, 100, 420, 560, Dev="{MAIN.P01}", Title="P01")    # in the page
Besides the page, save() writes symbols.json: every PLC symbol the page uses, and those a trend needs a history of.
tc.sh hmi does the rest. Everything on the page is a standard control: it can be changed in the TwinCAT HMI designer.
Standard library only.
"""
import contextlib
import html
import json
import re
import sys
from pathlib import Path

SYM = re.compile(r"\{([@~]?[A-Za-z_][\w.\[\]:]*)\}")
B = "TcHmi.Controls.Beckhoff."


class Page:
    def __init__(self, name, width, height, color="#ffffff", plc="PLC1"):
        self.name, self.w, self.h, self.color, self.plc = name, width, height, color, plc
        self.items, self.symbols, self.history, self.n, self.locals, self.fields = [], set(), {}, 0, {}, {}

    # ---- values
    def sym(self, name):
        """the expression of one PLC symbol; notes it for the mapping. ~x: a value of the page; @P.x: of a user control's parameter"""
        if name[0] == "~":
            return f"%i%{name[1:]}%/i%"
        if name[0] == "@":
            head, _, tail = name[1:].partition(".")
            self.fields.setdefault(head, set()).add(tail)
            return "%pp%" + name[1:].replace(".", "::") + "%/pp%"
        self.symbols.add(name)
        return f"%s%{self.plc}.{name}%/s%"

    def val(self, v):
        """a fixed value, a text with {symbols}, or '=expression'"""
        if not isinstance(v, str):
            return v
        out = SYM.sub(lambda m: self.sym(m.group(1)), v)
        if v.startswith("="):
            return f"%f%{out[1:]}%/f%"
        # one symbol alone keeps its type; text around it needs a function expression
        if SYM.search(v) and not SYM.fullmatch(v):
            if "'" in v or "\\" in v:
                raise ValueError(f"no ' or \\ in a text with a live value: {v}")
            parts = [f"'{t}'" if i % 2 == 0 else self.sym(t) for i, t in enumerate(SYM.split(v)) if t]
            return "%f%" + " + ".join(parts) + "%/f%"
        return out

    # ---- one control
    def add(self, kind, x, y, w, h, scripts=None, id=None, **attr):
        self.n += 1
        id = id or f"C{self.n:03d}"
        a = {"id": id, "data-tchmi-type": kind if "." in kind else B + kind, "data-tchmi-left": self.val(x), "data-tchmi-top": self.val(y),
             "data-tchmi-width": self.val(w), "data-tchmi-height": self.val(h)}
        for k, v in attr.items():
            if v is not None:
                v = self.val(v)
                a["data-tchmi-" + k.replace("_", "-")] = json.dumps(v) if isinstance(v, (dict, list, bool)) else v
        t = "\n".join(f'    {k}="{html.escape(str(v))}"' for k, v in a.items())
        s = "".join(f'\n    <script data-tchmi-target-attribute="data-tchmi-{k}" type="application/json">\n'
                    + json.dumps(v, indent=2).replace("</", "<\\/") + "\n    </script>" for k, v in (scripts or {}).items())
        self.items.append(f"  <div\n{t}\n  >{s}\n  </div>")
        return id

    @staticmethod
    def _color(c):
        return {"color": c}

    def _show(self, when):
        """visible while the expression is true, else Collapsed. Never Hidden: such a control still takes the clicks, a button nobody sees too,
        and a hidden parent does not hide a visible child"""
        return None if when is None else f"=({when}) ? 'Visible' : 'Collapsed'"

    # ---- parts
    def local(self, name, value):
        """a value of the page, kept in the browser and not in the PLC"""
        self.locals[name] = {"value": value, "type": "tchmi:general#/definitions/" + {bool: "Boolean", str: "String"}.get(type(value), "Number")}

    @contextlib.contextmanager
    def group(self, x, y, w, h, when=None, id=None):
        """with p.group(...): what is drawn inside lies in one box, relative to it, and is shown or hidden as a whole"""
        outer, self.items = self.items, []
        yield
        inner, self.items = self.items, outer
        self.add("TcHmi.Controls.System.TcHmiContainer", x, y, w, h, id=id, visibility=self._show(when))
        self.items[-1] = self.items[-1][:-len("  </div>")] + "\n".join(inner) + "\n  </div>"

    def use(self, control, x, y, w, h, when=None, id=None, **params):
        """a user control; a symbol parameter gets the block: Dev="{MAIN.P01}" """
        return self.add("TcHmi.Controls.System.TcHmiUserControlHost", x, y, w, h, id=id, visibility=self._show(when),
                        target_user_control=f"{control}.usercontrol", **{k.lower(): v for k, v in params.items()})

    # ---- drawing. when = an expression with {symbols}: the thing is shown only while it is true
    def text(self, x, y, w, h, text, size=16, color="#1f2933", align="Left", bold=False, when=None, **k):
        return self.add("TcHmiTextblock", x, y, w, h, text=text, text_font_size=size, text_color=self._color(color),
                        text_horizontal_alignment=align, text_vertical_alignment="Center",
                        text_font_weight="Bold" if bold else "Normal", visibility=self._show(when), **k)

    def rect(self, x, y, w, h, fill, stroke=None, line=0, radius=0, when=None, **k):
        return self.add("TcHmiRectangle", x, y, w, h, fill_color=self._color(fill), stroke_thickness=line,
                        stroke_color=self._color(stroke or fill), radius_x=radius, radius_y=radius, visibility=self._show(when), **k)

    def ellipse(self, x, y, w, h, fill, stroke=None, line=0, when=None, **k):
        return self.add("TcHmiEllipse", x, y, w, h, fill_color=self._color(fill), stroke_thickness=line,
                        stroke_color=self._color(stroke or fill), visibility=self._show(when), **k)

    def polygon(self, x, y, w, h, points, fill, stroke=None, line=0, when=None, **k):
        """points: [(x, y), ...] inside the w x h box"""
        return self.add("TcHmiPolygon", x, y, w, h, points=" ".join(f"{a},{b}" for a, b in points), fill_color=self._color(fill),
                        stroke_thickness=line, stroke_color=self._color(stroke or fill), visibility=self._show(when), **k)

    def polyline(self, x, y, w, h, points, color, line=2, when=None, **k):
        """an open line; points: [(x, y), ...], or a text with a live value: a STRING of the PLC like "000,150 003,148 " is a trend that needs no history"""
        pts = points if isinstance(points, str) else " ".join(f"{a},{b}" for a, b in points)
        return self.add("TcHmiPolyline", x, y, w, h, points=pts, fill_color=self._color("rgba(0,0,0,0)"), stroke_color=self._color(color),
                        stroke_thickness=line, visibility=self._show(when), **k)

    def html(self, x, y, w, h, markup, when=None, **k):
        """plain HTML or SVG, for what no control does: something that moves by itself in the browser. No live values inside; show or hide it with when"""
        self.add("TcHmi.Controls.System.TcHmiHtmlHost", x, y, w, h, visibility=self._show(when), **k)
        self.items[-1] = self.items[-1][:-len("  </div>")] + markup + "\n  </div>"

    def flow(self, x, y, w, h, color="#2f7fd0", back=False, when=None, seconds=2.0, line=4):
        """marks that run along a pipe or duct: to the right or down, back=True to the left or up"""
        across = w >= h
        a, b = ((0, h / 2), (w, h / 2)) if across else ((w / 2, 0), (w / 2, h))
        self.html(x, y, w, h, f'    <svg width="{w}" height="{h}" style="display:block;pointer-events:none"><line x1="{a[0]}" y1="{a[1]}" x2="{b[0]}" y2="{b[1]}" stroke="{color}" stroke-width="{line}" '
                  f'stroke-dasharray="10 14"><animate attributeName="stroke-dashoffset" from="{0 if back else 24}" to="{24 if back else 0}" dur="{seconds}s" repeatCount="indefinite"/></line></svg>', when)

    def two(self, draw, *a, when, on, off, **k):
        """the same shape twice, one colour while the expression is true, the other while it is not"""
        draw(*a, fill=off, when=f"!({when})", **k)
        return draw(*a, fill=on, when=when, **k)

    def button(self, x, y, w, h, text, symbol, value, size=16, fill="#e4e8ec", color="#1f2933", when=None, enabled=None, also=(), **k):
        """a click writes value to symbol; value '=expression' is worked out at the click, e.g. "=!{MAIN.x}". also: more writes, [(symbol, value)].
        symbol None: value is a script, e.g. "TcHmi.View.load('Other.view');" for another page"""
        self.n += 1
        id = k.pop("id", None) or f"B{self.n:03d}"

        def write(to, v):
            v = self.val(v)
            v = {"objectType": "Symbol", "symbolExpression": v} if isinstance(v, str) and v.startswith("%") else {"objectType": "StaticValue", "value": v}
            return {"objectType": "WriteToSymbol", "active": True, "symbolExpression": self.sym(to), "value": v}
        act = {"objectType": "JavaScript", "active": True, "sourceLines": [value]} if symbol is None else write(symbol, value)
        do = [{"event": f"{id}.onPressed", "actions": [act] + [write(*x) for x in also]}]
        return self.add("TcHmiButton", x, y, w, h, id=id, scripts={"trigger": do}, text=text, text_font_size=size,
                        text_color=self._color(color), background_color=self._color(fill), visibility=self._show(when),
                        is_enabled=enabled, **k)

    def number(self, x, y, w, h, symbol, low, high, digits=0, size=18, unit=None, **k):
        """an input box; writes when the operator is done. Rounded: the control's own way is to cut digits off, and a typed 0.95 comes back
        from a REAL as 0.9499999 and would show as 0.94"""
        k.setdefault("decimal_precision_mode", "Round")
        head, tail = self.sym(symbol).rsplit("%/", 1)
        return self.add("TcHmiNumericInput", x, y, w, h, value=f"{head}|BindingMode=TwoWay|BindingEvent=onUserInteractionFinished%/{tail}",
                        min_value=low, max_value=high, decimal_digits=digits, value_font_size=size, unit=unit, **k)

    def gauge(self, x, y, w, h, value, low, high, unit="", digits=0, **k):
        return self.add("TcHmiRadialGauge", x, y, w, h, value=value, min_value=low, max_value=high, unit=unit,
                        decimal_digits=digits, show_value_text=True, **k)

    def trend(self, x, y, w, h, lines, axes, span="PT5M", interval="PT1S", entries=10000, ink=None, ground=None, **k):
        """lines: [(symbol, name, colour, axis id)], axes: [(id, name, low, high, "Left" or "Right")]; needs the history package.
        ink, ground: colour of the axes and texts, and of the chart; without them the chart keeps the light ground of its theme"""
        for s, *_ in lines:
            self.sym(s)
            self.history[s] = {"interval": interval, "maxEntries": entries, "recordingEnabled": True, "rowLimit": 100000}
        ln = [{"symbol": f"{self.plc}.{s}", "yAxisId": ax, "lineWidth": 2, "lineColor": {"color": c}, "legendName": n, "pointDot": False}
              for s, n, c, ax in lines]
        ay = [{"id": i, "position": side, "axisName": n, "showAxisName": True, "showLabels": True, "mainTickMinValue": lo, "mainTickMaxValue": hi,
               "autoScaling": False, "decimalPlaces": 0 if hi - lo > 10 else 1} for i, n, lo, hi, side in axes]
        if ink:
            for a in ay:
                a.update(labelFontColor={"color": ink}, axisColor={"color": ink}, axisNameFontColor={"color": ink})
            k = {"x_label_font_color": {"color": ink}, "x_axis_color": {"color": ink}, **k}
        if ground:
            k = {"background_color": {"color": ground}, "sections_background_color": {"color": ground}, "grid_background_color": {"color": ground}, **k}
        return self.add("TcHmiTrendLineChart", x, y, w, h, scripts={"line-graph-descriptions": ln, "y-axis": ay}, start=span, end="Latest",
                        server_domain="TcHmiSqliteHistorize", interval=1000, show_legend=True, show_menu_bar=False, **k)

    @staticmethod
    def open_view(name):
        """the script of a button that shows another view: button(..., None, p.open_view("Style2")). A trend in a view that is loaded later
        never asks for its data until its start is set again while it is visible (seen in 14.9.48: no request to the server at all)"""
        return (f"TcHmi.View.load('{name}.view', function () {{ setTimeout(function () {{ TcHmi.Controls.getMap().forEach(function (c) {{ "
                "if (!/TrendLineChart/.test(c.getType())) { return; } var t = setInterval(function () { var e = c.getElement(); "
                "if (!e || !e[0] || !e[0].isConnected) { clearInterval(t); return; } if (!e[0].offsetParent) { return; } "
                "clearInterval(t); var s = c.getStart(); c.setStart('PT1M'); c.setStart(s); }, 300); }); }, 1000); });")

    # ---- files
    def save(self, folder=None):
        out = Path(folder or sys.argv[1])
        out.mkdir(parents=True, exist_ok=True)
        self._write(out)
        (out / "symbols.json").write_text(json.dumps({"plc": self.plc, "symbols": sorted(self.symbols), "history": self.history, "locals": self.locals}, indent=1) + "\n")

    def _write(self, out, kind="View", ext="view"):
        ids = [self.name] + re.findall(r'^    id="([^"]+)"', "\n".join(self.items), re.M)
        if len(set(ids)) < len(ids):                         # the page would stay empty: "Duplicate control names found"
            raise ValueError(f"{self.name}: used twice as an id: {sorted({i for i in ids if ids.count(i) > 1})}")
        bg = html.escape(json.dumps({"color": self.color}))
        head = (f'<div\n  id="{self.name}"\n  data-tchmi-type="TcHmi.Controls.System.TcHmi{kind}"\n  data-tchmi-top="0"\n  data-tchmi-left="0"\n'
                f'  data-tchmi-width="{self.w}"\n  data-tchmi-height="{self.h}"\n  data-tchmi-background-color="{bg}"\n>\n')
        (out / f"{self.name}.{ext}").write_text(head + "\n".join(self.items) + "\n</div>\n", encoding="utf-8")
        print(f"{self.name}.{ext}: {self.n} controls, {len(self.symbols)} symbols, {len(self.history)} with history")


class Control(Page):
    """a user control; params: name -> "symbol" (a PLC block), "text", "bool" or "number" """
    TYPES = {"symbol": "tchmi:general#/definitions/Object", "text": "tchmi:general#/definitions/String", "bool": "tchmi:general#/definitions/Boolean", "number": "tchmi:general#/definitions/Number"}

    def __init__(self, name, width, height, params, color="#ffffff", plc="PLC1"):
        super().__init__(name, width, height, color, plc)
        self.params = params

    def _start(self, name):
        """the elements used of a block, each 0: F.Spd and F.Cur give {"F": {"Spd": 0, "Cur": 0}}"""
        out = {}
        for path in sorted(self.fields.get(name, ())):
            *head, last = path.split(".")
            d = out
            for k in head:
                d = d.setdefault(k, {})
            if last:
                d[last] = 0
        return out

    def save(self, folder=None):
        out = Path(folder or sys.argv[1])
        if self.symbols or self.history:
            raise ValueError(f"{self.name}: a user control takes its PLC values as parameters: {self.symbols}")
        # the framework puts the name of the host in front of every "id" of the control in its text, also where a label reads the same
        text = "\n".join(self.items)
        same = [i for i in re.findall(r'^    id="([^"]+)"', text, re.M) if re.search(rf'^    data-[\w-]+="{re.escape(i)}"', text, re.M)]
        if same:
            raise ValueError(f"{self.name}: an id must not read like a label: {same}")
        out.mkdir(parents=True, exist_ok=True)
        self._write(out, "UserControl", "usercontrol")
        par = [{"name": f"data-tchmi-{n.lower()}", "propertyName": n, "propertySetterName": f"set{n}", "propertyGetterName": f"get{n}", "displayName": n,
                "visible": True, "type": self.TYPES[t], "category": "Parameters", "description": "", "readOnly": False, "bindable": True, "heritable": True,
                "defaultValue": None,
                # until the first value arrives: a block with the elements that are used here, or the page reports errors
                "defaultValueInternal": self._start(n) or 0 if t == "symbol" else None} for n, t in self.params.items()]
        (out / f"{self.name}.usercontrol.json").write_text(json.dumps({"parameters": par}, indent=2) + "\n")
