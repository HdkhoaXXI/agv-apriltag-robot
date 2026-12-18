# -*- coding: utf-8 -*-
"""Khung nhìn bản đồ (`static/viewmath.js`): zoom quanh con trỏ, kéo, H (vừa cả phòng), ⌖ (canh giữa xe),
chặn kéo mất bản đồ, và trạng thái liên kết theo TUỔI KHUNG LIVE.

LỖI ĐÃ SỬA (2026-11-22) mà test này canh: map.js trộn pixel CSS với pixel thiết bị, nên mỗi lần lăn
chuột `panX` bị dịch thêm (w/2)·(1 − 1/dpr)/scale → zoom vài lần là bản đồ bay khỏi khung và toạ độ
chuột nhảy lên hàng trăm nghìn mm (người dùng báo x = −179897 mm). Test
`test_zoom_nhieu_lan_khong_troi` chạy ĐÚNG mã JS và khẳng định điểm dưới con trỏ đứng yên.

Hai cách chạy:
  - CÓ py_mini_racer (V8 nhúng, `pip install mini-racer`): chạy THẲNG viewmath.js;
  - KHÔNG có: chạy bản chép Python 1-1 (MIRROR) – vẫn bắt được lỗi công thức, nhưng không kiểm JS thật.
"""
import json
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PI_MAP = os.path.dirname(HERE)

try:
    from py_mini_racer import MiniRacer
except ImportError:                                  # máy không có V8
    MiniRacer = None

with open(os.path.join(PI_MAP, "static", "viewmath.js"), encoding="utf-8") as _fh:
    VIEWMATH_JS = _fh.read()

BOUNDS = {"x_min_mm": -1510, "x_max_mm": 1355, "y_min_mm": -1000, "y_max_mm": 1200}   # bản đồ chính thức
SCREENS = [(1280, 720), (360, 640)]                  # màn PC / điện thoại dọc (px CSS)


# ------------------------------------------------------------------------- bản chép Python 1-1
class Mirror:
    """Chép 1-1 công thức của viewmath.js (dùng khi không có V8)."""
    SMIN, SMAX, SLACK = 0.01, 4.0, 1500

    def clamp(self, s):
        return max(self.SMIN, min(self.SMAX, s))

    def to_px(self, v, x, y):
        return [(x - v["panX"]) * v["scale"] + v["w"] / 2, -(y - v["panY"]) * v["scale"] + v["h"] / 2]

    def to_mm(self, v, px, py):
        return [(px - v["w"] / 2) / v["scale"] + v["panX"], -(py - v["h"] / 2) / v["scale"] + v["panY"]]

    def zoom_at(self, v, px, py, f):
        x, y = self.to_mm(v, px, py)
        s = self.clamp(v["scale"] * f)
        return {"scale": s, "panX": x - (px - v["w"] / 2) / s, "panY": y + (py - v["h"] / 2) / s,
                "w": v["w"], "h": v["h"]}

    def pan_by(self, v0, dpx, dpy):
        return {"scale": v0["scale"], "w": v0["w"], "h": v0["h"],
                "panX": v0["panX"] - dpx / v0["scale"], "panY": v0["panY"] + dpy / v0["scale"]}

    def center_on(self, v, x, y):
        return {"scale": v["scale"], "w": v["w"], "h": v["h"], "panX": x, "panY": y}

    def fit(self, v, b, pad=200):
        x0, x1 = b["x_min_mm"] - pad, b["x_max_mm"] + pad
        y0, y1 = b["y_min_mm"] - pad, b["y_max_mm"] + pad
        return {"scale": self.clamp(min(max(1, v["w"]) / (x1 - x0), max(1, v["h"]) / (y1 - y0))),
                "panX": (x0 + x1) / 2, "panY": (y0 + y1) / 2, "w": v["w"], "h": v["h"]}

    def clamp_pan(self, v, b):
        return {"scale": v["scale"], "w": v["w"], "h": v["h"],
                "panX": max(b["x_min_mm"] - self.SLACK, min(b["x_max_mm"] + self.SLACK, v["panX"])),
                "panY": max(b["y_min_mm"] - self.SLACK, min(b["y_max_mm"] + self.SLACK, v["panY"]))}

    def link(self, age, sim, lim=1.0):
        nhan = "SIM" if sim else "ESP"
        if age is None:
            return {"ok": False, "mat": True, "cls": "cho",
                    "text": nhan + " – chưa có khung nào" + (" giả lập" if sim else "")}
        if age > lim:
            return {"ok": False, "mat": True, "cls": "mat",
                    "text": "%s – MẤT KHUNG %.1f s%s" % (nhan, age, "" if sim else " (thử nối lại mỗi 2 s)")}
        return {"ok": True, "mat": False, "cls": "ok", "text": "%s – khung %.1f s" % (nhan, age)}


class JsEngine:
    """Gọi các hàm của viewmath.js thật trong V8 (cùng API với Mirror)."""

    def __init__(self):
        self.ctx = MiniRacer()
        self.ctx.eval(VIEWMATH_JS)

    def _call(self, fn, *args):
        """Gọi hàm JS rồi đưa kết quả qua JSON (mini-racer trả proxy, không phải dict/list Python)."""
        js = "JSON.stringify(%s(%s))" % (fn, ",".join(json.dumps(a) for a in args))
        return json.loads(self.ctx.eval(js))

    clamp = lambda self, s: self._call("viewClampScale", s)                       # noqa: E731
    to_px = lambda self, v, x, y: self._call("viewMmToPx", v, x, y)               # noqa: E731
    to_mm = lambda self, v, px, py: self._call("viewPxToMm", v, px, py)           # noqa: E731
    zoom_at = lambda self, v, px, py, f: self._call("viewZoomAt", v, px, py, f)   # noqa: E731
    pan_by = lambda self, v0, a, b: self._call("viewPanBy", v0, a, b)             # noqa: E731
    center_on = lambda self, v, x, y: self._call("viewCenterOn", v, x, y)         # noqa: E731
    fit = lambda self, v, b, pad=200: self._call("viewFitBounds", v, b, pad)      # noqa: E731
    clamp_pan = lambda self, v, b: self._call("viewClampPan", v, b)               # noqa: E731
    link = lambda self, age, sim, lim=1.0: self._call("viewLinkState", age, sim, lim)  # noqa: E731


ENGINES = [("mirror", Mirror())] + ([("js", JsEngine())] if MiniRacer else [])


class TestKhungNhin(unittest.TestCase):
    def mays(self):
        for ten, m in ENGINES:
            with self.subTest(may=ten):
                yield m

    def test_doi_qua_lai_mm_px(self):
        for m in self.mays():
            v = {"scale": 0.25, "panX": -80, "panY": 100, "w": 1280, "h": 720}
            for x, y in ((0, 0), (1355, 1200), (-1510, -1000)):
                px, py = m.to_px(v, x, y)
                bx, by = m.to_mm(v, px, py)
                self.assertAlmostEqual(bx, x, places=6)
                self.assertAlmostEqual(by, y, places=6)

    def test_zoom_quanh_con_tro_diem_duoi_tro_dung_yen(self):
        for m in self.mays():
            for w, h in SCREENS:
                v = m.fit({"scale": 1, "panX": 0, "panY": 0, "w": w, "h": h}, BOUNDS)
                for px, py in ((10, 10), (w / 2, h / 2), (w - 3, h - 3)):
                    truoc = m.to_mm(v, px, py)
                    v2 = m.zoom_at(v, px, py, 1.15)
                    sau = m.to_mm(v2, px, py)
                    self.assertAlmostEqual(sau[0], truoc[0], places=5)
                    self.assertAlmostEqual(sau[1], truoc[1], places=5)
                    self.assertGreater(v2["scale"], v["scale"])

    def test_zoom_nhieu_lan_khong_troi(self):
        """LỖI CŨ: panX trôi mỗi lần lăn chuột → bản đồ bay khỏi khung, toạ độ chuột ~ −180 000 mm."""
        for m in self.mays():
            v = m.fit({"scale": 1, "panX": 0, "panY": 0, "w": 1280, "h": 720}, BOUNDS)
            px, py = 300.0, 200.0
            moc = m.to_mm(v, px, py)
            for _ in range(20):                      # 10 lần phóng rồi 10 lần thu về đúng chỗ cũ
                v = m.zoom_at(v, px, py, 1.15)
            for _ in range(20):
                v = m.zoom_at(v, px, py, 1 / 1.15)
            sau = m.to_mm(v, px, py)
            self.assertAlmostEqual(sau[0], moc[0], places=4)
            self.assertAlmostEqual(sau[1], moc[1], places=4)
            self.assertLess(abs(v["panX"]), 5000)    # không trôi ra hàng trăm nghìn mm
            self.assertLess(abs(v["panY"]), 5000)

    def test_gioi_han_zoom(self):
        for m in self.mays():
            v = {"scale": 1, "panX": 0, "panY": 0, "w": 1280, "h": 720}
            for _ in range(200):
                v = m.zoom_at(v, 100, 100, 1.5)
            self.assertAlmostEqual(v["scale"], 4.0, places=9)
            for _ in range(400):
                v = m.zoom_at(v, 100, 100, 1 / 1.5)
            self.assertAlmostEqual(v["scale"], 0.01, places=9)
            self.assertEqual(m.clamp(0), 0.01)
            self.assertEqual(m.clamp(1e9), 4.0)

    def test_H_vua_ca_phong(self):
        """H: cả 4 góc bản đồ phải nằm TRONG khung nhìn, và sát khung (dùng hết chỗ)."""
        for m in self.mays():
            for w, h in SCREENS:
                v = m.fit({"scale": 1, "panX": 0, "panY": 0, "w": w, "h": h}, BOUNDS)
                xs, ys = [], []
                for x in (BOUNDS["x_min_mm"], BOUNDS["x_max_mm"]):
                    for y in (BOUNDS["y_min_mm"], BOUNDS["y_max_mm"]):
                        px, py = m.to_px(v, x, y)
                        self.assertGreaterEqual(px, -0.5)
                        self.assertLessEqual(px, w + 0.5)
                        self.assertGreaterEqual(py, -0.5)
                        self.assertLessEqual(py, h + 0.5)
                        xs.append(px); ys.append(py)
                # một trong hai chiều phải dùng gần hết khung (lề 200 mm mỗi phía)
                dung = max(max(xs) - min(xs) > 0.75 * w, max(ys) - min(ys) > 0.75 * h)
                self.assertTrue(dung, (w, h, xs, ys))

    def test_canh_giua_vao_xe(self):
        for m in self.mays():
            v = m.center_on({"scale": 0.5, "panX": 0, "panY": 0, "w": 1280, "h": 720}, 900, -450)
            px, py = m.to_px(v, 900, -450)
            self.assertAlmostEqual(px, 640, places=6)
            self.assertAlmostEqual(py, 360, places=6)

    def test_keo_chuot_dich_dung_so_px(self):
        for m in self.mays():
            v0 = {"scale": 0.3, "panX": 0, "panY": 0, "w": 1280, "h": 720}
            v = m.pan_by(v0, 60, -30)
            p0 = m.to_px(v0, 100, 200)
            p1 = m.to_px(v, 100, 200)
            self.assertAlmostEqual(p1[0] - p0[0], 60, places=6)
            self.assertAlmostEqual(p1[1] - p0[1], -30, places=6)

    def test_chan_keo_lam_mat_ban_do(self):
        for m in self.mays():
            v = m.pan_by({"scale": 0.3, "panX": 0, "panY": 0, "w": 1280, "h": 720}, 999999, -999999)
            v = m.clamp_pan(v, BOUNDS)
            self.assertLessEqual(v["panX"], BOUNDS["x_max_mm"] + 1500)
            self.assertGreaterEqual(v["panX"], BOUNDS["x_min_mm"] - 1500)
            self.assertLessEqual(v["panY"], BOUNDS["y_max_mm"] + 1500)
            self.assertGreaterEqual(v["panY"], BOUNDS["y_min_mm"] - 1500)


class TestTrangThaiLienKet(unittest.TestCase):
    """Băng "MẤT LIÊN KẾT" chỉ theo tuổi khung live – ở sim ghi rõ "SIM"."""

    def mays(self):
        for ten, m in ENGINES:
            with self.subTest(may=ten):
                yield m

    def test_chua_co_khung(self):
        for m in self.mays():
            d = m.link(None, False)
            self.assertTrue(d["mat"])
            self.assertEqual(d["cls"], "cho")

    def test_khung_moi_la_ok(self):
        for m in self.mays():
            for age in (0.0, 0.2, 1.0):
                d = m.link(age, False)
                self.assertTrue(d["ok"], age)
                self.assertFalse(d["mat"], age)

    def test_khung_cu_hon_1s_la_mat(self):
        for m in self.mays():
            d = m.link(1.4, False)
            self.assertTrue(d["mat"])
            self.assertEqual(d["cls"], "mat")
            self.assertIn("ESP", d["text"])

    def test_sim_ghi_ro_SIM(self):
        for m in self.mays():
            self.assertIn("SIM", m.link(0.2, True)["text"])
            self.assertIn("SIM", m.link(None, True)["text"])
            self.assertIn("SIM", m.link(9.9, True)["text"])
            self.assertNotIn("ESP", m.link(0.2, True)["text"])

    def test_sim_khung_con_toi_thi_KHONG_bao_mat(self):
        """Lỗi cũ: băng đỏ "Mất kết nối ESP!" hiện cả khi khung giả lập vẫn tới (status.json = NGHI)."""
        for m in self.mays():
            self.assertFalse(m.link(0.2, True)["mat"])


class TestKhongDungPixelThietBi(unittest.TestCase):
    """Hàng rào mã: chỉ viewmath.js được đổi mm <-> px, và map.js/live.js không dùng `canvas.width`."""

    def test_map_js_khong_tu_tinh_canvas_width(self):
        for ten in ("map.js", "live.js"):
            with open(os.path.join(PI_MAP, "static", ten), encoding="utf-8") as fh:
                src = fh.read()
            for dong in src.splitlines():
                ma = dong.split("//")[0]
                if ten == "map.js" and "canvas.width =" in ma:
                    continue                          # resize() được phép đặt pixel thiết bị
                self.assertNotIn("canvas.width", ma, f"{ten}: {dong}")
                self.assertNotIn("canvas.height", ma, f"{ten}: {dong}")

    def test_map_js_dung_ham_cua_viewmath(self):
        with open(os.path.join(PI_MAP, "static", "map.js"), encoding="utf-8") as fh:
            src = fh.read()
        for ten in ("viewMmToPx", "viewPxToMm", "viewZoomAt", "viewFitBounds", "viewClampPan", "viewPanBy"):
            self.assertIn(ten, src, ten)


if __name__ == "__main__":
    unittest.main()
