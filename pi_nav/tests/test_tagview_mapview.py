# -*- coding: utf-8 -*-
"""Sơ đồ phòng tagview (static/mapview.js + calib.js): zoom, bước lưới, số viền, trục gốc, nhãn không chồng.

Hai cách chạy:
  - CÓ py_mini_racer (V8 nhúng, `pip install mini-racer`): chạy THẲNG mapview.js (mọi test) và chạy calib.js trong
    một DOM giả tối thiểu (bấm nút / lăn chuột / kéo ở mọi mức zoom).
  - KHÔNG có: phần toán chạy trên bản chép Python 1-1 (MIRROR bên dưới); test bố cục (layout) và DOM giả bị skip.
"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TV = os.path.join(os.path.dirname(HERE), "tagview")
sys.path.insert(0, TV)
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from cauhinh import CO_DINH  # noqa: E402

try:
    from py_mini_racer import MiniRacer
except ImportError:                                          # máy không có V8 -> chỉ bản chép Python
    MiniRacer = None
NO_JS = "khong co py_mini_racer (pip install mini-racer) - bo qua test chay JS that"


def _read(*p):
    with open(os.path.join(TV, *p), encoding="utf-8") as fh:
        return fh.read()


MAPVIEW_JS = _read("static", "mapview.js")
ROOM = {"x_min": -1522, "x_max": 1355, "y_min": -1577, "y_max": 1208}     # phòng thật (apriltag.yaml, đo lại 2026-11-19)
TAGS = [dict(id=6, x_mm=85, y_mm=1208, normal_x=0, normal_y=-1), dict(id=1, x_mm=-1522, y_mm=970, normal_x=1, normal_y=0),
        dict(id=2, x_mm=-1522, y_mm=-10, normal_x=1, normal_y=0), dict(id=3, x_mm=-120, y_mm=-1577, normal_x=0, normal_y=1),
        dict(id=4, x_mm=1355, y_mm=-575, normal_x=-1, normal_y=0), dict(id=5, x_mm=1355, y_mm=513, normal_x=-1, normal_y=0)]
POINTS = [(-355, 970, 180), (-355, -10, 180), (-120, -422, -90), (200, -575, 0), (200, 513, 0), (85, 45, 90)]
SCREENS = [(900, 600), (360, 420)]                            # màn PC / điện thoại dọc (px vùng sơ đồ)


def overlap(a, b):
    """= MapView.overlap (diện tích giao 2 hộp nhãn)."""
    w = min(a["x1"], b["x1"]) - max(a["x0"], b["x0"])
    h = min(a["y1"], b["y1"]) - max(a["y0"], b["y0"])
    return w * h if w > 0 and h > 0 else 0


# ------------------------------------------------------------------------------------- bản chép Python 1-1
class Mirror:
    """Chép 1-1 các hàm toán của mapview.js (không có layout)."""
    SCALE, PAD = 0.18, 46
    LEVELS = [float(v) for v in re.search(r"const LEVELS = \[([^\]]+)\]", MAPVIEW_JS).group(1).split(",")]
    GRID = [{"name": n, "mm": float(m)} for n, m in re.findall(r'\{ name: "([^"]+)", mm: ([\d.]+) \}', MAPVIEW_JS)]
    GRID_MIN_PX = float(re.search(r"const GRID_MIN_PX = ([\d.]+)", MAPVIEW_JS).group(1))
    NICE = [int(v) for v in re.search(r"const NICE = \[([^\]]+)\]", MAPVIEW_JS).group(1).split(",")]
    HOME = LEVELS.index(1.0)

    def P(self, fr, x, y):
        r = fr["room"]
        return [self.PAD + (r["y_max"] - y) * self.SCALE, self.PAD + (r["x_max"] - x) * self.SCALE]

    def frame(self, room):
        fr = {"room": room, "totU": (room["y_max"] - room["y_min"]) * self.SCALE + 2 * self.PAD,
              "totV": (room["x_max"] - room["x_min"]) * self.SCALE + 2 * self.PAD}
        o = self.P(fr, 0, 0)
        hw, hh = max(o[0], fr["totU"] - o[0]), max(o[1], fr["totV"] - o[1])
        fr["base"] = {"cx": o[0], "cy": o[1], "w": 2 * hw, "h": 2 * hh, "minX": 0, "minY": 0, "maxX": fr["totU"], "maxY": fr["totV"]}
        return fr

    def home(self, base):
        return {"i": self.HOME, "cx": base["cx"], "cy": base["cy"]}

    def zoomOf(self, v):
        return self.LEVELS[v["i"]]

    KEEP_FRAC = float(re.search(r"const KEEP_FRAC = ([\d.]+)", MAPVIEW_JS).group(1))

    def panLimits(self, base, v):
        z = self.LEVELS[v["i"]]
        w, h = base["w"] / z, base["h"] / z
        kx = min(w, base["maxX"] - base["minX"]) * self.KEEP_FRAC
        ky = min(h, base["maxY"] - base["minY"]) * self.KEEP_FRAC
        return {"x0": base["minX"] - w / 2 + kx, "x1": base["maxX"] + w / 2 - kx,
                "y0": base["minY"] - h / 2 + ky, "y1": base["maxY"] + h / 2 - ky}

    def _clamp(self, base, v):
        L = self.panLimits(base, v)
        v["cx"] = min(max(L["x0"], L["x1"]), max(min(L["x0"], L["x1"]), v["cx"]))
        v["cy"] = min(max(L["y0"], L["y1"]), max(min(L["y0"], L["y1"]), v["cy"]))
        return v

    def clampCenter(self, base, v):
        return self._clamp(base, v)

    def step(self, base, v, d, ax=None, ay=None):
        i = min(len(self.LEVELS) - 1, max(0, v["i"] + (1 if d > 0 else -1 if d < 0 else 0)))
        if i == v["i"]:
            return v
        if ax is None or ay is None:
            ax, ay = v["cx"], v["cy"]
        k = self.LEVELS[v["i"]] / self.LEVELS[i]
        return self._clamp(base, {"i": i, "cx": ax + (v["cx"] - ax) * k, "cy": ay + (v["cy"] - ay) * k})

    def pan(self, base, v, dx, dy):
        return self._clamp(base, {"i": v["i"], "cx": v["cx"] - dx, "cy": v["cy"] - dy})

    def viewBox(self, base, v):
        z = self.LEVELS[v["i"]]
        w, h = base["w"] / z, base["h"] / z
        return [v["cx"] - w / 2, v["cy"] - h / 2, w, h]

    def pxPerUnit(self, base, v, cw, ch):
        return self.LEVELS[v["i"]] * min(cw / base["w"], ch / base["h"])

    def nextGrid(self, gi):
        return (gi + 1) % len(self.GRID)

    def effectiveGrid(self, gi, pxmm):
        for g in range(gi, -1, -1):
            if self.GRID[g]["mm"] * pxmm >= self.GRID_MIN_PX:
                return {"gi": g, "mm": self.GRID[g]["mm"], "fallback": g != gi}
        return {"gi": -1, "mm": None, "fallback": True}

    def levelFor(self, gi, p1):
        for i, z in enumerate(self.LEVELS):
            if self.GRID[gi]["mm"] * p1 * z >= self.GRID_MIN_PX:
                return i
        return -1

    def cycleGrid(self, base, v, gi, cw, ch):
        g = self.nextGrid(gi)
        p1 = self.pxPerUnit(base, {"i": self.HOME}, cw, ch) * self.SCALE
        if not p1 > 0 or self.GRID[g]["mm"] * p1 * self.LEVELS[v["i"]] >= self.GRID_MIN_PX:
            return {"gi": g, "view": v, "autoZoom": False, "enough": p1 > 0}
        need = self.levelFor(g, p1)
        i = len(self.LEVELS) - 1 if need < 0 else need
        return {"gi": g, "view": {"i": i, "cx": v["cx"], "cy": v["cy"]} if i > v["i"] else v,
                "autoZoom": i > v["i"], "enough": need >= 0}

    def ticks(self, lo, hi, cell):
        import math
        if not (hi >= lo) or not (cell > 0):
            return []
        return list(range(math.ceil(lo / cell - 1e-9), math.floor(hi / cell + 1e-9) + 1))

    def unitOf(self, mm):
        return "m" if mm >= 250 else "mm"

    def fmtTick(self, k, mm):
        v = k * mm
        s = f"{v / 1000:.2f}" if mm >= 250 else str(int(v)) if float(v).is_integer() else f"{v:.1f}"
        if re.fullmatch(r"-0(\.0+)?", s):
            s = s[1:]
        return s.replace("-", "−", 1)

    def clipSeg(self, x1, y1, x2, y2, r):
        t0, t1, dx, dy = 0.0, 1.0, x2 - x1, y2 - y1
        for p, q in ((-dx, x1 - r["x0"]), (dx, r["x1"] - x1), (-dy, y1 - r["y0"]), (dy, r["y1"] - y1)):
            if p == 0:
                if q < 0:
                    return None
                continue
            t = q / p
            if p < 0:
                if t > t1:
                    return None
                t0 = max(t0, t)
            else:
                if t < t0:
                    return None
                t1 = min(t1, t)
        return {"t0": t0, "t1": t1}

    def labelEvery(self, cell_px, need_px):
        for n in self.NICE:
            if n * cell_px >= need_px:
                return n
        return self.NICE[-1]

    def call(self, name, *args):
        return json.loads(json.dumps(getattr(self, name)(*args)))


class Js:
    """Chạy hàm của mapview.js trong V8."""
    def __init__(self):
        self.c = MiniRacer()
        self.c.eval(MAPVIEW_JS + "\n;var __MV = MapView;")
        for k in ("SCALE", "PAD", "LEVELS", "GRID", "GRID_MIN_PX", "HOME"):
            setattr(self, k, self.ev(f"MapView.{k}"))

    def ev(self, expr):
        return json.loads(self.c.eval(f"JSON.stringify({expr})"))

    def call(self, name, *args):
        return self.ev(f"MapView.{name}(" + ", ".join(json.dumps(a) for a in args) + ")")


def engines():
    out = [("python", Mirror())]
    if MiniRacer is not None:
        out.append(("v8", Js()))
    return out


ENGINES = engines()


# ------------------------------------------------------------------------------------- toán (cả 2 cách chạy)
class TestMapMath(unittest.TestCase):
    def each(self):
        return [e for _, e in ENGINES]

    def test_mirror_matches_js_constants(self):
        m = Mirror()
        self.assertEqual(m.LEVELS[0], 0.5)
        self.assertEqual(m.LEVELS[-1], 40.0)                  # trần zoom đã chọn
        self.assertEqual(m.LEVELS, sorted(m.LEVELS))
        self.assertEqual([g["mm"] for g in m.GRID], [250.0, 25.0, 2.5])
        self.assertEqual(m.GRID_MIN_PX, 8.0)
        for frag in ("Math.min(LEVELS.length - 1, Math.max(0, v.i + (dir > 0 ? 1 : dir < 0 ? -1 : 0)))",
                     "return { i: HOME, cx: base.cx, cy: base.cy };", "return (gi + 1) % GRID.length;",
                     "if (GRID[g].mm * pxPerMm >= GRID_MIN_PX) return", "Math.ceil(lo / cell - 1e-9)"):
            self.assertIn(frag, MAPVIEW_JS)

    def test_clip_seg(self):
        r = {"x0": 0, "x1": 10, "y0": 0, "y1": 10}
        for e in self.each():
            self.assertEqual(e.call("clipSeg", 2, 2, 8, 8, r), {"t0": 0, "t1": 1})          # nằm trong: không cắt
            c = e.call("clipSeg", 5, 5, 5, -15, r)                                             # ra mép trên
            self.assertEqual(c["t0"], 0)
            self.assertAlmostEqual(c["t1"], 0.25)
            c = e.call("clipSeg", -10, 5, 20, 5, r)                                            # xuyên qua: cắt 2 đầu
            self.assertAlmostEqual(c["t0"], 1 / 3)
            self.assertAlmostEqual(c["t1"], 2 / 3)
            self.assertIsNone(e.call("clipSeg", 12, 5, 30, 5, r))                              # ngoài hẳn
            self.assertIsNone(e.call("clipSeg", 5, 12, 5, 30, r))

    def test_grid_cycle_3_steps(self):
        for e in self.each():
            self.assertEqual([g["name"] for g in e.GRID], ["1x", "0.1x", "0.01x"])
            self.assertEqual([g["mm"] for g in e.GRID], [250, 25, 2.5])          # ô 250 / 25 / 2,5 mm
            seq, gi = [], 0
            for _ in range(7):
                gi = e.call("nextGrid", gi)
                seq.append(e.GRID[gi]["name"])
            self.assertEqual(seq, ["0.1x", "0.01x", "1x", "0.1x", "0.01x", "1x", "0.1x"])

    def test_zoom_ceiling_enough_for_2_5mm(self):
        """Trần 40×: ô 2,5 mm >= 8 px được trên màn PC lẫn điện thoại dọc 300–360 px."""
        for e in self.each():
            fr = e.call("frame", ROOM)
            for cw, ch in SCREENS + [(320, 400), (300, 400)]:
                p1 = e.call("pxPerUnit", fr["base"], e.call("home", fr["base"]), cw, ch) * e.SCALE
                i = e.call("levelFor", 2, p1)
                self.assertGreaterEqual(i, 0, (cw, ch))
                z = e.LEVELS[i]
                self.assertGreaterEqual(2.5 * p1 * z, 8)
                if i > 0:
                    self.assertLess(2.5 * p1 * e.LEVELS[i - 1], 8)                # nấc NHỎ NHẤT đủ
            # ví dụ của người dùng: ~4,3 mm/px ở 1× -> cần ~13,8× -> nấc 16×
            self.assertEqual(e.LEVELS[e.call("levelFor", 2, 1 / 4.3)], 16)
            self.assertEqual(e.LEVELS[e.call("levelFor", 1, 1 / 4.3)], 1.5)               # 25 mm: cần 1,38×

    def test_hide_grid_below_8px(self):
        for e in self.each():
            r = e.call("effectiveGrid", 2, 8 / 2.5)                 # đúng 8 px -> vẽ
            self.assertEqual((r["mm"], r["fallback"]), (2.5, False))
            r = e.call("effectiveGrid", 2, 7.99 / 2.5)              # 7,99 px -> lùi về 25 mm
            self.assertEqual((r["mm"], r["fallback"]), (25, True))
            r = e.call("effectiveGrid", 2, 7.99 / 25)               # 25 mm cũng < 8 px -> 250 mm
            self.assertEqual((r["gi"], r["mm"]), (0, 250))
            r = e.call("effectiveGrid", 1, 1 / 4.3)                 # 25 mm ở 1× (5,8 px) -> 250 mm
            self.assertEqual((r["mm"], r["fallback"]), (250, True))
            r = e.call("effectiveGrid", 0, 7.99 / 250)              # cả 250 mm < 8 px -> không vẽ
            self.assertEqual((r["gi"], r["mm"]), (-1, None))

    def test_cycle_auto_zoom(self):
        for e in self.each():
            fr = e.call("frame", ROOM)
            b = fr["base"]
            for cw, ch in SCREENS:
                v, gi = e.call("home", b), 0
                r = e.call("cycleGrid", b, v, gi, cw, ch)          # 1x -> 0.1x: tự phóng to vừa đủ
                self.assertEqual(r["gi"], 1)
                self.assertTrue(r["autoZoom"] and r["enough"])
                s = e.call("pxPerUnit", b, r["view"], cw, ch)
                self.assertGreaterEqual(25 * s * e.SCALE, 8)
                self.assertEqual((r["view"]["cx"], r["view"]["cy"]), (v["cx"], v["cy"]))   # giữ tâm khung
                r2 = e.call("cycleGrid", b, r["view"], 1, cw, ch)  # 0.1x -> 0.01x
                self.assertEqual(r2["gi"], 2)
                self.assertGreaterEqual(2.5 * e.call("pxPerUnit", b, r2["view"], cw, ch) * e.SCALE, 8)
                r3 = e.call("cycleGrid", b, r2["view"], 2, cw, ch)  # 0.01x -> 1x: giữ zoom
                self.assertEqual((r3["gi"], r3["autoZoom"]), (0, False))
                self.assertEqual(r3["view"], r2["view"])
            # đã đủ zoom -> không đổi zoom
            v = {"i": e.LEVELS.index(40.0), "cx": b["cx"], "cy": b["cy"]}
            r = e.call("cycleGrid", b, v, 0, 900, 600)
            self.assertFalse(r["autoZoom"])
            # màn quá hẹp: lên trần, báo không đủ
            r = e.call("cycleGrid", b, e.call("home", b), 1, 150, 150)
            self.assertEqual(e.LEVELS[r["view"]["i"]], 40.0)
            self.assertFalse(r["enough"])

    def test_ticks_every_multiple(self):
        for e in self.each():
            for mm in (250, 25, 2.5):
                lo, hi = ROOM["x_min"], ROOM["x_max"]
                k = e.call("ticks", lo, hi, mm)
                vals = [i * mm for i in k]
                self.assertEqual(k, list(range(k[0], k[-1] + 1)))                # không thiếu vạch nào
                self.assertGreater(vals[0] - mm, lo - 1e-9 - mm)
                self.assertTrue(vals[0] >= lo and vals[0] - mm < lo)
                self.assertTrue(vals[-1] <= hi and vals[-1] + mm > hi)
            self.assertEqual(e.call("ticks", 0, 10, 2.5), [0, 1, 2, 3, 4])
            self.assertEqual(e.call("ticks", -5, 5, 2.5), [-2, -1, 0, 1, 2])     # biên đúng bội số vẫn có vạch

    def test_tick_units(self):
        for e in self.each():
            f = lambda k, mm: e.call("fmtTick", k, mm)                          # noqa: E731
            self.assertEqual([f(1, 250), f(-6, 250), f(0, 250), f(4, 250)], ["0.25", "−1.50", "0.00", "1.00"])
            self.assertEqual([f(5, 25), f(-1, 25), f(0, 25)], ["125", "−25", "0"])
            self.assertEqual([f(5, 2.5), f(-1, 2.5), f(4, 2.5), f(0, 2.5)], ["12.5", "−2.5", "10", "0"])
            self.assertEqual([e.call("unitOf", mm) for mm in (250, 25, 2.5)], ["m", "mm", "mm"])

    def test_label_every_nice(self):
        for e in self.each():
            self.assertEqual(e.call("labelEvery", 40, 14), 1)
            self.assertEqual(e.call("labelEvery", 8, 14), 2)
            self.assertEqual(e.call("labelEvery", 8, 51), 10)
            self.assertEqual(e.call("labelEvery", 10, 40), 5)

    def test_zoom_limits_and_home(self):
        for e in self.each():
            b = e.call("frame", ROOM)["base"]
            v = e.call("home", b)
            seen = []
            for _ in range(40):
                v = e.call("step", b, v, 1)
                seen.append(e.LEVELS[v["i"]])
            self.assertEqual(max(seen), 40.0)
            self.assertEqual(seen[:4], [1.5, 2, 3, 4])                          # từng nấc
            for _ in range(40):
                v = e.call("step", b, v, -1, 10.0, 10.0)
            self.assertEqual(e.LEVELS[v["i"]], 0.5)
            v = e.call("pan", b, e.call("step", b, e.call("step", b, v, 1), 1), 123.0, -45.0)
            v = e.call("home", b)
            vb = e.call("viewBox", b, v)
            self.assertEqual(e.LEVELS[v["i"]], 1)
            self.assertAlmostEqual(vb[0] + vb[2] / 2, b["cx"])                  # gốc (0,0) ở giữa khung
            self.assertAlmostEqual(vb[1] + vb[3] / 2, b["cy"])
            # zoom quanh con trỏ: điểm dưới con trỏ đứng yên
            v0 = e.call("home", b)
            v1 = e.call("step", b, v0, 1, 300.0, 350.0)
            b0, b1 = e.call("viewBox", b, v0), e.call("viewBox", b, v1)
            self.assertAlmostEqual((300 - b0[0]) / b0[2], (300 - b1[0]) / b1[2])
            # kéo rất xa -> kẹp ở giới hạn, phòng vẫn còn một phần trong khung (luật nới 2026-11-22)
            v1 = e.call("step", b, e.call("home", b), 1)
            v = e.call("pan", b, v1, 1e6, -1e6)
            L = e.call("panLimits", b, v1)
            self.assertAlmostEqual(v["cx"], L["x0"])
            self.assertAlmostEqual(v["cy"], L["y1"])

    def test_pan_at_every_zoom(self):
        """KÉO ĐƯỢC Ở MỌI MỨC ZOOM (0.5× / 1× / 4×): tâm khung đổi thật, và vẫn còn phần phòng trong khung."""
        for e in self.each():
            b = e.call("frame", ROOM)["base"]
            for z in (0.5, 1.0, 4.0):
                v = {"i": e.LEVELS.index(z), "cx": b["cx"], "cy": b["cy"]}
                v2 = e.call("pan", b, dict(v), 60.0, -40.0)
                self.assertAlmostEqual(v2["cx"], v["cx"] - 60.0, msg=z)        # chưa tới giới hạn -> kéo đủ
                self.assertAlmostEqual(v2["cy"], v["cy"] + 40.0, msg=z)
                self.assertEqual(e.LEVELS[v2["i"]], z)
                far = e.call("pan", b, dict(v), -1e6, 1e6)                     # kéo hết cỡ phía kia
                vb = e.call("viewBox", b, far)
                self.assertGreater(min(vb[0] + vb[2], b["maxX"]) - max(vb[0], b["minX"]), 0, z)   # còn thấy phòng
                self.assertGreater(min(vb[1] + vb[3], b["maxY"]) - max(vb[1], b["minY"]), 0, z)
                self.assertNotAlmostEqual(far["cx"], v["cx"], msg=z)           # ở 0.5× / 1× cũng kéo được


# ------------------------------------------------------------------------------------- bố cục (cần V8)
@unittest.skipIf(MiniRacer is None, NO_JS)
class TestMapLayoutJs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = Js()
        cls.js.c.eval("var ROOM = %s, TAGS = %s;" % (json.dumps(ROOM), json.dumps(TAGS)))

    def lay(self, zoom, gi, cw=900, ch=600, centre=None, point=None, truth=True):
        car = truth_s = "null"
        if point is not None:
            x, y, yaw = POINTS[point]
            car = json.dumps({"x": x, "y": y, "labels": [f"Điểm {point + 1}: ({x}, {y}) mm, {yaw}°", f"Điểm {point + 1}"]})
            if truth:
                truth_s = json.dumps({"x": x + 10, "y": y - 10, "labels": [f"thực ({x + 10}, {y - 10})", "thực"]})
        ctr = "null" if centre is None else json.dumps(centre)
        return self.js.ev(f"""(function () {{
            const fr = MapView.frame(ROOM); const v = MapView.home(fr.base); v.i = MapView.LEVELS.indexOf({zoom});
            const c = {ctr}; if (c) {{ const q = MapView.P(fr, c[0], c[1]); v.cx = q[0]; v.cy = q[1]; }}
            const L = MapView.layout(fr, v, {cw}, {ch}, {gi}, {{tags: TAGS, run: {{y_min: -1000}}, car: {car},
              cam: null, truth: {truth_s}}});
            L.view = v; L.fr = fr; return L; }})()""")

    def need_zoom(self, gi, cw, ch):
        fr = self.js.call("frame", ROOM)
        p1 = self.js.call("pxPerUnit", fr["base"], self.js.call("home", fr["base"]), cw, ch) * self.js.SCALE
        return self.js.LEVELS[self.js.call("levelFor", gi, p1)]

    def test_hidden_grid_note(self):
        L = self.lay(1, 2)                                    # 0.01x ở 1× -> lưới 250 mm + chú thích
        self.assertEqual(L["eff"]["mm"], 250)
        self.assertIn("phóng to thêm", L["note"])
        self.assertIn("2.5 mm", L["note"])
        self.assertIn(f"≥ {self.need_zoom(2, 900, 600):g}×", L["note"])
        L = self.lay(1, 0)
        self.assertEqual(L["note"], "")
        for zoom in (0.5, 1, 2, 4, 8, 16, 32, 40):            # mọi ô ĐÃ VẼ >= 8 px
            for gi in (0, 1, 2):
                L = self.lay(zoom, gi)
                if L["eff"]["mm"]:
                    self.assertGreaterEqual(L["eff"]["mm"] * self.js.SCALE * L["s"], 8, (zoom, gi))

    def check_arm_dirs(self, arms):
        # hướng: +x LÊN (v giảm), −x XUỐNG, +y TRÁI (u giảm), −y PHẢI
        for lab, (du, dv) in {"+x": (0, -1), "−x": (0, 1), "+y": (-1, 0), "−y": (1, 0)}.items():
            if lab not in arms:
                continue
            a = arms[lab]
            self.assertEqual(a["mm"], 250)
            fu, fv = a["fx2"] - self.o[0], a["fy2"] - self.o[1]
            self.assertAlmostEqual(fu, du * 250 * self.js.SCALE, places=6)   # đầu nhánh ĐẦY ĐỦ = 250 mm thật
            self.assertAlmostEqual(fv, dv * 250 * self.js.SCALE, places=6)
            for qu, qv in ((a["x1"], a["y1"]), (a["x2"], a["y2"])):           # đoạn vẽ nằm TRÊN nhánh 250 mm
                t = ((qu - self.o[0]) * du + (qv - self.o[1]) * dv) / (250 * self.js.SCALE)
                self.assertGreaterEqual(t, -1e-9)
                self.assertLessEqual(t, 1 + 1e-9)
                self.assertAlmostEqual((qu - self.o[0]) * dv - (qv - self.o[1]) * du, 0, places=6)
            if not a["clipped"]:
                self.assertAlmostEqual(a["x2"], a["fx2"], places=6)
                self.assertAlmostEqual(a["y2"], a["fy2"], places=6)
                self.assertEqual(a["head"], [])

    def check_arm_labels(self, L, arms):
        t = {x["text"]: x for x in L["texts"] if x["cls"] == "arm"}
        self.assertEqual(sorted(t), sorted(arms))                             # mỗi nhánh đang thấy có đúng 1 nhãn
        for lab, a in arms.items():                                           # nhãn ở ngoài đầu ĐOẠN ĐANG THẤY, đúng phía
            b = t[lab]["box"]
            if lab == "+x":
                self.assertLess(b["y1"], a["y2"])
            elif lab == "−x":
                self.assertGreater(b["y0"], a["y2"])
            elif lab == "+y":
                self.assertLess(b["x1"], a["x2"])
            else:
                self.assertGreater(b["x0"], a["x2"])
        return t

    def test_axis_arms_250mm_all_steps_all_zooms(self):
        """Mỗi nhánh LUÔN dài 250 mm thật: không đổi theo bước lưới, phóng to theo zoom."""
        for cw, ch in SCREENS:
            for zoom in self.js.LEVELS:
                same = None
                for gi in (0, 1, 2):
                    L = self.lay(zoom, gi, cw, ch)
                    self.o = self.js.call("P", L["fr"], 0, 0)
                    self.assertEqual(L["armMm"], 250)
                    arms = {a["label"]: a for a in L["arms"]}
                    self.assertEqual(sorted(arms), ["+x", "+y", "−x", "−y"], (cw, zoom, gi))   # gốc ở giữa: đủ 4 nhánh
                    self.check_arm_dirs(arms)
                    self.check_arm_labels(L, arms)
                    # đầu nhánh 250 mm (và đầu đoạn vẽ khi không bị cắt) giống hệt nhau ở cả 3 bước lưới; mép cắt có thể
                    # lệch vài px vì dải số viền rộng / hẹp theo bước (số "−1.50" vs "−1505.0")
                    geo = json.dumps([(a["label"], round(a["fx2"], 6), round(a["fy2"], 6)) +
                                      ((round(a["x2"], 6), round(a["y2"], 6)) if not a["clipped"] else ()) for a in L["arms"]])
                    if same is None:
                        same = geo
                    self.assertEqual(geo, same, (cw, zoom, gi))                # bước lưới KHÔNG đổi dấu trục
                if zoom == 1:
                    self.assertFalse(L["armClipped"], cw)                      # 1×: thấy trọn 250 mm
        # độ dài TRÊN MÀN HÌNH của nhánh 250 mm tỉ lệ thuận với zoom (phóng to như mọi vật thể khác)
        for cw, ch in SCREENS:
            p1 = 250 * self.js.SCALE * self.lay(1, 0, cw, ch)["s"]
            for zoom in self.js.LEVELS:
                self.assertAlmostEqual(250 * self.js.SCALE * self.lay(zoom, 2, cw, ch)["s"], p1 * zoom, places=6)

    def test_axis_labels_visible_when_clipped(self):
        """Zoom cao: nhánh 250 mm dài quá khung -> cắt ở mép vùng trống, mũi '>' ở đầu cắt, nhãn vẫn đọc được."""
        for cw, ch in SCREENS:
            for zoom in (16, 24, 32, 40):
                for gi in (0, 1, 2):
                    L = self.lay(zoom, gi, cw, ch)
                    self.o = self.js.call("P", L["fr"], 0, 0)
                    arms = {a["label"]: a for a in L["arms"]}
                    self.assertEqual(sorted(arms), ["+x", "+y", "−x", "−y"], (cw, zoom, gi))
                    self.assertTrue(L["armClipped"])
                    self.check_arm_dirs(arms)
                    t = self.check_arm_labels(L, arms)
                    s, vis = L["s"], L["vis"]
                    ctl = vis["x1"] - 84 / s                                   # cột nút + / − / H
                    for a in arms.values():
                        self.assertTrue(a["clipped"])
                        self.assertEqual(len(a["head"]), 2)                    # mũi ">" báo nhánh còn tiếp
                    for lab, x in t.items():
                        b = x["box"]
                        e = 1e-6
                        self.assertTrue(vis["x0"] <= b["x0"] + e and b["x1"] <= ctl + e and vis["y0"] + 36 / s <= b["y0"] + e
                                        and b["y1"] <= vis["y1"] + e, (cw, zoom, gi, lab))
                        for band in L["bands"]:                               # không bị dải số viền che
                            r = {"x0": band["x"], "y0": band["y"], "x1": band["x"] + band["w"], "y1": band["y"] + band["h"]}
                            self.assertEqual(overlap(b, r), 0, (cw, zoom, gi, lab))
                        self.assertGreaterEqual(x["fs"] * s, 10 - 1e-9)        # chữ ≥ 10 px
        # kéo đi: gốc ngoài khung, chỉ nhánh +x xuyên qua khung -> cắt 2 đầu, nhãn +x vẫn hiện
        L = self.lay(40, 1, 900, 600, centre=(150, 0))
        self.o = self.js.call("P", L["fr"], 0, 0)
        arms = {a["label"]: a for a in L["arms"]}
        self.assertEqual(sorted(arms), ["+x"])
        self.check_arm_dirs(arms)
        self.check_arm_labels(L, arms)
        self.assertTrue(arms["+x"]["clipped"])
        # kéo thật xa: nhánh nằm hẳn ngoài khung -> không vẽ, không nhãn (không có gì để ghi)
        L = self.lay(40, 1, 900, 600, centre=(-1200, 900))
        self.assertEqual(L["arms"], [])
        self.assertEqual([x for x in L["texts"] if x["cls"] == "arm"], [])

    def test_border_ticks_complete_all_steps(self):
        for cw, ch in SCREENS:
            for gi in (0, 1, 2):
                for centre in (None, (300, -400)):
                    z = max(1, self.need_zoom(gi, cw, ch))
                    L = self.lay(z, gi, cw, ch, centre=centre)
                    cell, vis, fr = L["eff"]["mm"], L["vis"], L["fr"]
                    self.assertEqual(cell, [250, 25, 2.5][gi])
                    x_max, y_max, S, PAD = ROOM["x_max"], ROOM["y_max"], self.js.SCALE, self.js.PAD
                    xlo = max(ROOM["x_min"], x_max - (vis["y1"] - PAD) / S)
                    xhi = min(ROOM["x_max"], x_max - (vis["y0"] - PAD) / S)
                    ylo = max(ROOM["y_min"], y_max - (vis["x1"] - PAD) / S)
                    yhi = min(ROOM["y_max"], y_max - (vis["x0"] - PAD) / S)
                    want_x = Mirror().ticks(xlo, xhi, cell)
                    want_y = Mirror().ticks(ylo, yhi, cell)
                    got_x = [t["k"] for t in L["ticks"] if t["axis"] == "x"]
                    got_y = [t["k"] for t in L["ticks"] if t["axis"] == "y"]
                    self.assertEqual(got_x, want_x, (gi, centre))         # ĐỦ vạch, không bỏ vạch nào
                    self.assertEqual(got_y, want_y, (gi, centre))
                    self.assertEqual(sorted(g["k"] for g in L["grid"] if g["axis"] == "x"), want_x)
                    self.assertGreater(len(want_x), 3)
                    # số: mọi vạch chia hết cho n đều có số (trừ góc dưới-trái nhường chỗ cho số y), đúng đơn vị
                    nx, ny = L["labelEvery"]["x"], L["labelEvery"]["y"]
                    lab_x = {t["k"]: t["text"] for t in L["texts"] if t.get("axis") == "x"}
                    lab_y = {t["k"]: t["text"] for t in L["texts"] if t.get("axis") == "y"}
                    self.assertEqual(sorted(lab_y), [k for k in want_y if k % ny == 0])
                    miss = [k for k in want_x if k % nx == 0 and k not in lab_x]
                    self.assertLessEqual(len(miss), 1, miss)
                    for k, txt in list(lab_x.items()) + list(lab_y.items()):
                        self.assertEqual(txt, Mirror().fmtTick(k, cell))
                    self.assertEqual(L["unit"], "m" if gi == 0 else "mm")
                    ticks = [t for t in L["texts"] if t["cls"] == "tick"]
                    for i, a in enumerate(ticks):                     # số viền không đè nhau
                        for b in ticks[i + 1:]:
                            self.assertEqual(overlap(a["box"], b["box"]), 0, (a["text"], b["text"]))

    def test_no_label_overlap(self):
        """Mọi điểm, mọi bước lưới, mọi nấc zoom, tâm ở gốc / ở xe, PC + điện thoại: không 2 nhãn nào chồng nhau.
        Ngoại lệ có chủ ý: dải số viền (có nền, vẽ trên cùng) che nhãn trục gốc / ID tag trôi xuống dưới nó."""
        bad = self.js.ev("""(function () {
          const fr = MapView.frame(ROOM), bad = [], P = %s, SCR = %s;
          for (const [cw, ch] of SCR) for (let p = 0; p < 6; p++) for (let gi = 0; gi < 3; gi++)
            for (let zi = 0; zi < MapView.LEVELS.length; zi++) for (const atCar of [false, true]) {
              const [x, y, yaw] = P[p], v = MapView.home(fr.base); v.i = zi;
              if (atCar) { const q = MapView.P(fr, x, y); v.cx = q[0]; v.cy = q[1]; }
              const L = MapView.layout(fr, v, cw, ch, gi, { tags: TAGS, run: { y_min: -1000 }, cam: null,
                car: { x, y, labels: [`Điểm ${p + 1}: (${x}, ${y}) mm, ${yaw}°`, `Điểm ${p + 1}`] },
                truth: { x: x + 10, y: y - 10, labels: [`thực (${x + 10}, ${y - 10})`, "thực"] } });
              const T = L.texts;
              for (let a = 0; a < T.length; a++) for (let b = a + 1; b < T.length; b++) {
                const A = T[a], B = T[b], fx = (c) => c === "tag" || c === "arm";
                if ((fx(A.cls) && B.cls === "tick") || (A.cls === "tick" && fx(B.cls))) continue;
                if (MapView.overlap(A.box, B.box) > 0) bad.push([cw, p + 1, gi, MapView.LEVELS[zi], atCar, A.text, B.text]);
              }
            }
          return bad; })()""" % (json.dumps(POINTS), json.dumps(SCREENS)))
        self.assertEqual(bad[:5], [])

    def test_point6_label_clear_of_origin_and_id6(self):
        """Lỗi người dùng báo: 'Điểm 6: (85, 45) mm, 90°' đè '(0,0)' và 'ID6'."""
        for cw, ch in SCREENS:
            for zoom, centre in [(z, c) for z in self.js.LEVELS for c in (None, POINTS[5][:2])]:
                L = self.lay(zoom, 0, cw, ch, centre=centre, point=5)
                t = {x["cls"] if x["cls"] != "tag" else x["text"]: x for x in L["texts"]}
                if "car" not in t:                                   # xe ngoài khung nhìn -> không ghi nhãn (đúng)
                    d = [q for q in L["dots"] if q["cls"] == "car"][0]
                    v = L["vis"]
                    self.assertFalse(v["x0"] <= d["x"] <= v["x1"] and v["y0"] <= d["y"] <= v["y1"])
                    self.assertIsNone(centre)
                    continue
                car = t["car"]
                self.assertTrue(car["text"].startswith("Điểm 6"))
                for other in ("origin", "ID6", "truth"):
                    if other in t:
                        self.assertEqual(overlap(car["box"], t[other]["box"]), 0, (cw, zoom, other))
                for a in (x for x in L["texts"] if x["cls"] == "arm"):
                    self.assertEqual(overlap(car["box"], a["box"]), 0, (cw, zoom, a["text"]))
            L = self.lay(2, 0, 900, 600, point=5)
            self.assertEqual([x["text"] for x in L["texts"] if x["cls"] == "car"], ["Điểm 6: (85, 45) mm, 90°"])

    def test_offscreen_point_has_no_label(self):
        L = self.lay(40, 0, 900, 600, point=0)               # tâm ở gốc, điểm 1 ở xa ngoài khung
        self.assertEqual([x for x in L["texts"] if x["cls"] == "car"], [])


# ------------------------------------------------------------------------------------- calib.js trong DOM giả (cần V8)
FAKE_DOM = r"""
var __timers = [], __errors = [];
function El(tag, id) {
  this.tagName = tag; this.id = id || ""; this.attrs = {}; this.children = []; this.parentNode = null; this.style = {};
  this._text = ""; this._html = ""; this.listeners = {}; this.disabled = false; this.hidden = false; this.value = "";
  this.clientWidth = 0; this.clientHeight = 0; this.tBodies = [{ innerHTML: "" }];
  const set = new Set();
  this.classList = { toggle(c, on) { if (on === undefined) on = !set.has(c); if (on) set.add(c); else set.delete(c); },
    add(c) { set.add(c); }, remove(c) { set.delete(c); }, contains(c) { return set.has(c); } };
}
El.prototype.setAttribute = function (k, v) { this.attrs[k] = String(v); };
El.prototype.appendChild = function (c) { c.parentNode = this; this.children.push(c); return c; };
El.prototype.removeChild = function (c) { const i = this.children.indexOf(c); if (i >= 0) this.children.splice(i, 1); c.parentNode = null; return c; };
Object.defineProperty(El.prototype, "firstChild", { get() { return this.children[0] || null; } });
Object.defineProperty(El.prototype, "textContent", { get() { return this._text; }, set(v) { this._text = String(v); } });
Object.defineProperty(El.prototype, "innerHTML", { get() { return this._html; }, set(v) { this._html = String(v); if (v === "") this.children = []; } });
El.prototype.addEventListener = function (t, f) { (this.listeners[t] = this.listeners[t] || []).push(f); };
El.prototype.insertAdjacentHTML = function (p, h) { this._html += h; };
El.prototype.getBoundingClientRect = function () { return { left: 0, top: 0, width: 902, height: 602 }; };
El.prototype.setPointerCapture = function () {};
var __els = {};
var __wrap = new El("div", "map-wrap"); __wrap.clientWidth = 902; __wrap.clientHeight = 602;
var document = {
  getElementById(id) { if (!__els[id]) { __els[id] = new El(id === "cal-map" ? "svg" : "div", id); if (id === "cal-map") __wrap.appendChild(__els[id]); } return __els[id]; },
  createElement(t) { return new El(t); }, createElementNS(ns, t) { return new El(t); } };
var window = { confirm: () => true, requestAnimationFrame: (f) => f(), addEventListener() {} };
function setTimeout(f, ms) { __timers.push(f); return __timers.length; }
var __calls = [];
function fetch(url, opt) {
  __calls.push(url);
  let j = { ok: true };
  if (url === "/api/calib/plan") j = __PLAN;
  return Promise.resolve({ status: 200, json: () => Promise.resolve(j) });
}
function __sum() {
  const svg = document.getElementById("cal-map"), g = svg.children[1], ov = svg.children[svg.children.length - 1];
  const txt = (c) => ov.children.filter((e) => e.attrs.class === c).map((e) => e.textContent);
  return { grid: g.children.length, arms: ov.children.filter((e) => e.attrs.class === "arm").length, armTexts: txt("t-arm"),
    ticks: txt("t-tick").length, car: txt("t-car"), zoom: document.getElementById("map-zoom").textContent,
    gridBtn: document.getElementById("map-grid").innerHTML, note: document.getElementById("map-note").textContent,
    unit: document.getElementById("map-unit").textContent, viewBox: svg.attrs.viewBox,
    clippedArms: ov.children.filter((e) => e.attrs.class === "arm clipped").length,
    axis: document.getElementById("map-axis").textContent, info: document.getElementById("cal-info").innerHTML,
    pannable: svg.classList.contains("pannable"), dragging: svg.classList.contains("dragging"),
    sel: document.getElementById("calmap-sel").textContent };
}
"""


@unittest.skipIf(MiniRacer is None, NO_JS)
class TestCalibJsFakeDom(unittest.TestCase):
    def test_buttons_wheel_drag(self):
        from navconfig import load_config
        import calib_session as cs
        from test_pipeline import K
        plan = cs.build_plan(load_config(CO_DINH), K)
        c = MiniRacer()
        c.eval(FAKE_DOM + "\nvar __PLAN = %s;" % json.dumps(plan))
        c.eval(MAPVIEW_JS)
        c.eval(_read("static", "calib.js"))
        ev = lambda e: json.loads(c.eval(f"JSON.stringify({e})"))      # noqa: E731
        c.eval("var __R = []; var __done = false;")
        c.eval(r"""(async function () {
          try {
            const $ = (id) => document.getElementById(id), svg = $("cal-map");
            for (let i = 0; i < 50 && !$("cal-tags").children.length; i++) await Promise.resolve();
            await new Promise((r) => r()); for (let i = 0; i < 20; i++) await Promise.resolve();
            __R.push(["init", __sum()]);
            $("map-grid").onclick(); __R.push(["grid1", __sum()]);
            $("map-grid").onclick(); __R.push(["grid2", __sum()]);
            for (let i = 0; i < 20; i++) $("map-out").onclick();
            __R.push(["out", __sum()]);
            $("map-home").onclick(); __R.push(["home", __sum()]);
            $("map-grid").onclick(); __R.push(["grid0", __sum()]);
            $("map-in").onclick(); __R.push(["in", __sum()]);
            svg.listeners.wheel[0]({ preventDefault() {}, deltaY: -100, clientX: 451, clientY: 301 });
            __R.push(["wheel", __sum()]);
            const vb0 = svg.attrs.viewBox;
            svg.listeners.pointerdown[0]({ button: 0, pointerId: 1, clientX: 100, clientY: 100, preventDefault() {} });
            svg.listeners.pointermove[0]({ pointerId: 1, clientX: 160, clientY: 130 });
            svg.listeners.pointerup[0]({ pointerId: 1 });
            __R.push(["drag", __sum(), vb0]);
            // kéo bằng CHUỘT ở từng mức zoom 0.5× / 1× / 4× (phải đổi viewBox ở CẢ ba)
            const dragMouse = (type) => {
              const a = svg.attrs.viewBox, drg = [];
              svg.listeners.pointerdown[0]({ button: 0, pointerId: 7, pointerType: type, clientX: 400, clientY: 300, preventDefault() {} });
              drg.push(svg.classList.contains("dragging"));
              svg.listeners.pointermove[0]({ pointerId: 7, clientX: 430, clientY: 280 });
              const b = svg.attrs.viewBox;
              svg.listeners.pointerup[0]({ pointerId: 7 });
              return { moved: a !== b, dragging: drg[0], after: svg.classList.contains("dragging") };
            };
            for (const z of [0.5, 1, 4]) {
              $("map-home").onclick();
              const want = z, dir = want < 1 ? -1 : 1;
              while (parseFloat($("map-zoom").textContent.replace("zoom ", "")) !== want) {
                (dir < 0 ? $("map-out") : $("map-in")).onclick();
              }
              __R.push(["mouse" + z, __sum(), dragMouse("mouse")]);
              __R.push(["touch" + z, __sum(), dragMouse("touch")]);
            }
            $("map-home").onclick();
            $("cal-tags").children[5].onclick(); __R.push(["tag6", __sum()]);
          } catch (e) { __errors.push(String(e && e.stack || e)); }
          __done = true;
        })();""")
        for _ in range(200):
            if ev("__done"):
                break
        self.assertTrue(ev("__done"))
        self.assertEqual(ev("__errors"), [])
        R = {r[0]: r for r in ev("__R")}
        s = R["init"][1]
        self.assertEqual(s["zoom"], "zoom 1×")
        self.assertIn("1x", s["gridBtn"])
        self.assertIn("250 mm", s["gridBtn"])
        self.assertEqual(sorted(s["armTexts"]), ["+x", "+y", "−x", "−y"])
        self.assertEqual(s["arms"], 4)
        self.assertEqual(s["clippedArms"], 0)
        self.assertEqual(s["axis"], "")
        self.assertGreater(s["grid"], 15)
        self.assertGreater(s["ticks"], 10)
        self.assertEqual(s["unit"], "số viền: m")
        s = R["grid1"][1]
        self.assertIn("0.1x", s["gridBtn"])
        self.assertNotEqual(s["zoom"], "zoom 1×")                       # tự phóng to
        self.assertIn("tự phóng to", s["note"])
        self.assertEqual(s["unit"], "số viền: mm")
        s = R["grid2"][1]
        self.assertIn("0.01x", s["gridBtn"])
        self.assertIn("2.5 mm", s["gridBtn"])
        self.assertEqual(s["clippedArms"], 4)                           # tự phóng to -> nhánh 250 mm bị cắt ở mép
        self.assertEqual(s["arms"], 8)                                  # 2 nét mũi ">" mỗi nhánh
        self.assertIn("bị cắt", s["axis"])
        self.assertIn("250 mm", s["axis"])
        self.assertEqual(R["out"][1]["zoom"], "zoom 0.5×")
        self.assertIn("phóng to thêm", R["out"][1]["note"])
        s = R["home"][1]
        self.assertEqual(s["zoom"], "zoom 1×")
        self.assertIn("0.01x", s["gridBtn"])                            # H giữ bước lưới
        self.assertIn("để thấy lưới 2.5 mm", s["note"])
        self.assertIn("1x", R["grid0"][1]["gridBtn"])
        self.assertEqual(R["grid0"][1]["note"], "")
        self.assertEqual(R["in"][1]["zoom"], "zoom 1.5×")
        self.assertEqual(R["wheel"][1]["zoom"], "zoom 2×")
        self.assertNotEqual(R["drag"][1]["viewBox"], R["drag"][2])      # kéo được khi > 1×
        for z in (0.5, 1, 4):                                           # CHUỘT: kéo được ở MỌI mức zoom
            st, d = R["mouse%s" % z][1], R["mouse%s" % z][2]
            self.assertEqual(st["zoom"], "zoom %s×" % (z if z != 1 else 1))
            self.assertTrue(d["moved"], z)
            self.assertTrue(d["dragging"], z)                           # con trỏ grabbing lúc đang giữ
            self.assertFalse(d["after"], z)                             # nhả chuột -> hết grabbing
            self.assertEqual(st["pannable"], z > 1)                     # .pannable (chặn cuộn) chỉ khi > 1×
            t = R["touch%s" % z][2]                                     # CẢM ỨNG: chỉ kéo khi > 1×
            self.assertEqual(t["moved"], z > 1, z)
        self.assertEqual(R["tag6"][1]["sel"], "– Tag 6")
        self.assertEqual(R["tag6"][1]["car"], ["Tag 6"])                  # toạ độ chỉ ghi ở một chỗ: dòng hướng dẫn
        self.assertEqual(R["init"][1]["car"], [])                       # Gợi ý chưa có chỗ đặt xe: không vẽ xe
        self.assertIn("Tag 6", R["tag6"][1]["info"])
        self.assertEqual(ev("__calls"), ["/api/calib/plan", "/api/place/marks"])   # trang KHÔNG gọi endpoint phiên nào


class TestMapHtml(unittest.TestCase):
    def test_map_section_and_buttons(self):
        html = _read("templates", "index.html")
        i_main_end, i_map = html.index("</main>"), html.index('id="calmap"')
        self.assertLess(html.index('id="calib"'), i_main_end)
        i_vis, i_right = html.index('id="do-thay"'), html.index('id="right"')
        self.assertLess(i_vis, i_map)                                  # sơ đồ sau dòng "Thấy: …"
        self.assertLess(i_right, i_vis)                                # 1.8.2: mục gập trong cột phải
        self.assertLess(i_map, i_main_end)
        self.assertEqual(html.count('id="cal-map"'), 1)
        for b in ("map-in", "map-out", "map-home", "map-grid", "map-zoom", "map-note"):
            self.assertIn(f'id="{b}"', html)
        self.assertLess(html.index('id="map-home"'), html.index('id="map-grid"'))
        self.assertLess(html.index('id="map-grid"'), html.index('id="map-zoom"'))   # mức zoom ghi riêng dưới nút bước
        self.assertLess(html.index("mapview.js"), html.index("calib.js"))
        css = _read("static", "tagview.css")
        self.assertRegex(css, r"\.map-wrap \{[^}]*height: 6\dvh")
        self.assertRegex(css, r"\.map-ctl button \{[^}]*width: 44px; height: 44px")
        self.assertRegex(css, r"button\.grid-btn \{[^}]*min-height: 44px")
        # chuột: con trỏ grab ở MỌI mức zoom (CSS trên chính <svg>), grabbing khi đang giữ
        self.assertRegex(css, r"\.map-wrap svg \{[^}]*cursor: grab")
        self.assertRegex(css, r"\.map-wrap svg\.dragging \{[^}]*cursor: grabbing")
        self.assertRegex(css, r"\.map-wrap svg\.pannable \{[^}]*touch-action: none")


if __name__ == "__main__":
    unittest.main()
