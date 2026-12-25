# -*- coding: utf-8 -*-
"""Màu theo theme (`static/theme.js`): phân tích màu, độ chói WCAG, chọn chữ đen/trắng ≥ 4,5:1,
đọc token CSS, quy giá trị đã nhớ về theme dùng thật (sáng / tối).

Chạy JS THẬT nếu có `py_mini_racer`; không có thì chạy bản chép Python 1-1 của công thức.
Kèm HÀNG RÀO: `map.js` / `live.js` không được có MỘT mã màu viết cứng nào (mọi màu là token CSS),
và mỗi token dùng trong JS phải có thật trong `style.css` ở CẢ hai giao diện.
"""
import json
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PI_MAP = os.path.dirname(HERE)

try:
    from py_mini_racer import MiniRacer
except ImportError:
    MiniRacer = None


def _doc(*p):
    with open(os.path.join(PI_MAP, *p), encoding="utf-8") as fh:
        return fh.read()


THEME_JS = _doc("static", "theme.js")
CSS = _doc("static", "style.css")
MAP_JS = _doc("static", "map.js")
LIVE_JS = _doc("static", "live.js")
MAU_RE = re.compile(r'"#[0-9a-fA-F]{3,8}"|\brgba?\s*\(')
CSS_MAU_RE = re.compile(r'#[0-9a-fA-F]{3,8}\b|\brgba?\s*\(')


def _khoi(mo):
    """Lấy nội dung khối CSS bắt đầu bằng `mo` (tới dấu } đầu tiên)."""
    i = CSS.index(mo, CSS.index("*/"))          # bỏ qua chú thích đầu file
    return CSS[i:CSS.index("}", i)]


def khoi_sang():
    return _khoi(":root {")


def khoi_toi_media():
    return _khoi(':root:not([data-theme="light"])')


def khoi_toi_chon():
    return _khoi(':root[data-theme="dark"]')


def css_ngoai_token():
    """CSS sau khi BỎ 3 khối token màu – phần này không được có mã màu nào."""
    ra = CSS
    for mo in (":root {", ':root:not([data-theme="light"])', ':root[data-theme="dark"]'):
        k = _khoi(mo)
        ra = ra.replace(k, "")
    return ra


# ------------------------------------------------------------------ bản chép Python 1-1
class Mirror:
    def parse(self, s):
        if not s:
            return None
        s = s.strip()
        m = re.match(r"^#([0-9a-fA-F]{3,8})$", s)
        if m:
            h = m.group(1)
            if len(h) in (3, 4):
                h = "".join(c * 2 for c in h)
            if len(h) not in (6, 8):
                return None
            a = int(h[6:8], 16) / 255 if len(h) == 8 else 1
            return [int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a]
        m = re.match(r"^rgba?\(([^)]+)\)$", s, re.I)
        if m:
            p = [x for x in re.split(r"[,/\s]+", m.group(1)) if x]
            if len(p) < 3:
                return None
            v = [round(float(x[:-1]) * 2.55) if x.endswith("%") else float(x) for x in p[:3]]
            a = 1.0
            if len(p) > 3:
                a = float(p[3][:-1]) / 100 if p[3].endswith("%") else float(p[3])
            return [v[0], v[1], v[2], a]
        return None

    def blend(self, fg, bg):
        f, b = self.parse(fg), self.parse(bg) or [255, 255, 255, 1]
        if not f:
            return b
        a = f[3]
        return [f[i] * a + b[i] * (1 - a) for i in range(3)] + [1]

    def lum(self, rgb):
        c = []
        for v in rgb[:3]:
            v = min(255, max(0, v)) / 255
            c.append(v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4)
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]

    def contrast(self, a, b):
        la, lb = self.lum(a), self.lum(b)
        return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)

    def text_on(self, bg, under="#ffffff"):
        rgb = self.blend(bg, under)
        return "#000000" if self.contrast(rgb, [0, 0, 0]) >= self.contrast(rgb, [255, 255, 255]) else "#ffffff"

    def text_contrast(self, bg, under="#ffffff"):
        rgb = self.blend(bg, under)
        return max(self.contrast(rgb, [0, 0, 0]), self.contrast(rgb, [255, 255, 255]))

    def pick(self, nho, toi):
        return nho if nho in ("light", "dark") else ("dark" if toi else "light")


class JsEngine:
    def __init__(self):
        self.ctx = MiniRacer()
        self.ctx.eval(THEME_JS)

    def _c(self, fn, *a):
        return json.loads(self.ctx.eval("JSON.stringify(%s(%s))" % (fn, ",".join(json.dumps(x) for x in a))))

    parse = lambda self, s: self._c("themeParseColor", s)                      # noqa: E731
    blend = lambda self, f, b: self._c("themeBlendOver", f, b)                 # noqa: E731
    lum = lambda self, rgb: self._c("themeLuminance", rgb)                     # noqa: E731
    contrast = lambda self, a, b: self._c("themeContrast", a, b)               # noqa: E731
    text_on = lambda self, bg, under="#ffffff": self._c("themeTextOn", bg, under)          # noqa: E731
    text_contrast = lambda self, bg, u="#ffffff": self._c("themeTextContrast", bg, u)      # noqa: E731
    pick = lambda self, nho, toi: self._c("themePick", nho, toi)               # noqa: E731


ENGINES = [("mirror", Mirror())] + ([("js", JsEngine())] if MiniRacer else [])


class TestMauVaTuongPhan(unittest.TestCase):
    def mays(self):
        for ten, m in ENGINES:
            with self.subTest(may=ten):
                yield m

    def test_phan_tich_mau(self):
        for m in self.mays():
            self.assertEqual(m.parse("#fff"), [255, 255, 255, 1])
            self.assertEqual(m.parse("#1673c4"), [22, 115, 196, 1])
            self.assertEqual(m.parse("rgb(1,2,3)"), [1, 2, 3, 1])
            self.assertEqual(m.parse("rgba(1,2,3,0.5)"), [1, 2, 3, 0.5])
            self.assertEqual(m.parse("rgba(20,24,31,.18)"), [20, 24, 31, 0.18])
            self.assertIsNone(m.parse("khong-phai-mau"))
            self.assertIsNone(m.parse(""))

    def test_do_choi_theo_wcag(self):
        for m in self.mays():
            self.assertAlmostEqual(m.lum([0, 0, 0]), 0.0, places=6)
            self.assertAlmostEqual(m.lum([255, 255, 255]), 1.0, places=6)
            self.assertAlmostEqual(m.contrast([0, 0, 0], [255, 255, 255]), 21.0, places=4)

    def test_chon_chu_den_trang_tuong_phan_du(self):
        """Mọi màu token của canvas (đã đè lên nền) phải cho chữ tương phản ≥ 4,5:1."""
        nen = ["#ffffff", "#f2f4f8", "#12151a", "#1b2028"]
        mau = re.findall(r"--(?:map|live)-[a-z-]+:\s*([^;]+);", CSS)
        self.assertGreater(len(mau), 30, "thieu token mau canvas trong style.css")
        for m in self.mays():
            for c in mau:
                for u in nen:
                    r = m.text_contrast(c.strip(), u)
                    self.assertGreaterEqual(round(r, 2), 4.5, f"{c} tren {u}: {r:.2f}:1")

    def test_chu_trang_tren_nen_toi_chu_den_tren_nen_sang(self):
        for m in self.mays():
            self.assertEqual(m.text_on("#111111"), "#ffffff")
            self.assertEqual(m.text_on("#ffcc00"), "#000000")
            # màu TRONG SUỐT: tính theo nền bên dưới
            self.assertEqual(m.text_on("rgba(0,0,0,0.05)", "#ffffff"), "#000000")
            self.assertEqual(m.text_on("rgba(255,255,255,0.05)", "#12151a"), "#ffffff")

    def test_mau_nguoi_dung_chon_bat_ky(self):
        """Màu người dùng chọn bằng <input type=color> là hex bất kỳ – luôn phải có chữ đọc được."""
        for m in self.mays():
            for v in range(0, 0x1000000, 0x013579):
                hexs = "#%06x" % v
                self.assertGreaterEqual(round(m.text_contrast(hexs), 2), 4.5, hexs)

    def test_chon_theme(self):
        """Giá trị không phải light/dark (chưa chọn, hay "auto" của bản trước) -> theo theme máy."""
        for m in self.mays():
            self.assertEqual(m.pick("auto", True), "dark")
            self.assertEqual(m.pick("auto", False), "light")
            self.assertEqual(m.pick("", True), "dark")
            self.assertEqual(m.pick("", False), "light")
            self.assertEqual(m.pick("light", True), "light")
            self.assertEqual(m.pick("dark", False), "dark")


class TestKhongVietCungMau(unittest.TestCase):
    """Yêu cầu người dùng: TOÀN BỘ màu là token CSS."""

    def test_map_js_live_js_khong_co_ma_mau(self):
        for ten, src in (("map.js", MAP_JS), ("live.js", LIVE_JS)):
            for i, dong in enumerate(src.splitlines(), 1):
                ma = dong.split("//")[0]
                self.assertIsNone(MAU_RE.search(ma), f"{ten}:{i}: {dong.strip()}")

    def test_moi_token_dung_trong_js_co_trong_css_ca_hai_giao_dien(self):
        tokens = sorted(set(re.findall(r'\["(--[a-z0-9-]+)"', THEME_JS)))
        self.assertGreater(len(tokens), 30)
        for t in tokens:
            self.assertIn(t + ":", khoi_sang(), f"{t} thieu o giao dien SANG")
            self.assertIn(t + ":", khoi_toi_media(), f"{t} thieu o giao dien TOI (he thong)")
            self.assertIn(t + ":", khoi_toi_chon(), f"{t} thieu o giao dien TOI (nguoi dung chon)")


class TestTokenHinhThuc(unittest.TestCase):
    """Đồng bộ UI/UX (lượt 5B): mọi khoảng cách / bo góc / cỡ chữ / chiều cao / cỡ biểu tượng /
    viền / bóng là token; ngoài 3 khối token không còn mã màu nào."""

    def test_du_token_khoang_cach_bo_goc_co_chu(self):
        k = khoi_sang()
        self.assertEqual(re.findall(r"--sp-\d: (\d+)px", k), ["4", "8", "12", "16", "24"])
        for t in ("--r-sm", "--r-md", "--r-lg", "--r-pill"):
            self.assertIn(t + ":", k, t)
        cu = re.findall(r"--fs-(\d): ([\d.]+)px", k)
        self.assertEqual([x[0] for x in cu], ["1", "2", "3", "4"], "phải có đúng 4 cấp cỡ chữ")
        self.assertEqual([float(x[1]) for x in cu], sorted(float(x[1]) for x in cu))

    def test_chieu_cao_dieu_khien_va_co_bieu_tuong(self):
        k = khoi_sang()
        self.assertIn("--h-ctl: 32px", k)
        self.assertIn("--h-map-btn: 36px", k)
        self.assertIn("--ic: 20px", k)
        self.assertIn("--ic-sm: 16px", k)
        self.assertIn("--bw:", k)
        for t in ("--sh-1", "--sh-2"):
            for ten, kh in (("SANG", khoi_sang()), ("TOI", khoi_toi_media()), ("TOI2", khoi_toi_chon())):
                self.assertIn(t + ":", kh, f"{t} thieu o {ten}")

    def test_ngoai_khoi_token_khong_con_ma_mau(self):
        xau = []
        for i, dong in enumerate(css_ngoai_token().splitlines(), 1):
            ma = dong.split("/*")[0]
            if CSS_MAU_RE.search(ma):
                xau.append(f"{i}: {dong.strip()[:90]}")
        self.assertEqual(xau, [], "CSS con ma mau viet cung ngoai khoi token:\n" + "\n".join(xau))

    def test_du_trang_thai_cho_moi_dieu_khien(self):
        for kh in ("button:hover:not(:disabled)", "button:active:not(:disabled)",
                   'button[aria-pressed="true"]', "button:disabled", "button:focus-visible",
                   "input:focus-visible", "select:focus-visible"):
            self.assertIn(kh, CSS, kh)

    def test_vong_focus_ro_o_ca_hai_giao_dien(self):
        """Vòng focus dùng --acc: phải tương phản đủ với nền thẻ ở cả Sáng và Tối."""
        self.assertIn("outline: var(--ring) solid var(--acc)", CSS)
        m = Mirror()
        for kh in (khoi_sang(), khoi_toi_media()):
            acc = re.search(r"--acc: (#[0-9a-f]{6})", kh).group(1)
            card = re.search(r"--card: (#[0-9a-f]{6})", kh).group(1)
            bg = re.search(r"--bg: (#[0-9a-f]{6})", kh).group(1)
            for nen in (card, bg):
                r = m.contrast(m.parse(acc)[:3], m.parse(nen)[:3])
                self.assertGreaterEqual(round(r, 2), 3.0, f"{acc} tren {nen}: {r:.2f}")

    def test_chu_tren_nen_trong_giao_dien_du_tuong_phan(self):
        """--fg / --mut / --acc / --ok / --bad / --warn trên --bg và --card, và các màu `--on-*`."""
        m = Mirror()
        for ten, kh in (("SANG", khoi_sang()), ("TOI", khoi_toi_media())):
            t = dict(re.findall(r"--([a-z0-9-]+): (#[0-9a-f]{6})", kh))
            for chu in ("fg", "mut", "acc", "ok", "bad", "warn"):
                for nen in ("bg", "card"):
                    r = m.contrast(m.parse(t[chu])[:3], m.parse(t[nen])[:3])
                    self.assertGreaterEqual(round(r, 2), 4.5, f"{ten}: --{chu} tren --{nen} = {r:.2f}")
            for k in ("acc", "ok", "bad", "warn"):
                r = m.contrast(m.parse(t["on-" + k])[:3], m.parse(t[k])[:3])
                self.assertGreaterEqual(round(r, 2), 4.5, f"{ten}: --on-{k} tren --{k} = {r:.2f}")


class TestCssBoCuc(unittest.TestCase):
    """Ba sửa UI nhanh của lượt 2a mà chỉ CSS/HTML quyết định."""

    def kh(self, selector):
        m = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", CSS)
        self.assertIsNotNone(m, "khong thay rule " + selector)
        return m.group(1)

    def test_option_cua_select_co_mau_rieng(self):
        """Chrome/Windows vẽ danh sách thả xuống theo màu của <option> – phải đặt rõ."""
        kh = self.kh("select option, select optgroup")
        self.assertIn("background: var(--card)", kh)
        self.assertIn("color: var(--fg)", kh)

    def test_nut_khung_nhin_o_goc_tren_trai(self):
        kh = self.kh("#map-ctl")
        self.assertIn("left:", kh)
        self.assertIn("top:", kh)
        self.assertNotIn("right:", kh)
        self.assertNotIn("bottom:", kh)

    def test_chu_thich_nho_mo_nghieng(self):
        kh = self.kh(".hint")
        self.assertIn("font-style: italic", kh)
        self.assertIn("color: var(--mut)", kh)
        self.assertIn("font-size: var(--fs-1)", kh)

    def test_mo_ta_the_hien_thi_nam_trong_tooltip(self):
        """1.8.1: không còn dòng chữ nghiêng dài; mỗi tuỳ chọn có title."""
        html = _doc("templates", "index.html")
        panel = html.split('data-panel="show" hidden')[1].split("<!-- Sự kiện -->")[0]
        self.assertNotIn('class="hint"', panel)
        self.assertNotIn("<p", panel)
        nhan = re.findall(r'<label class="(?:row|lay-ten)"([^>]*)>', panel)
        # 2.0.0: thêm lớp Mốc; thêm Phạm vi quét tag. 2.6.0: thêm "Vùng định vị được".
        self.assertEqual(len(nhan), 16, nhan)
        for thuoc_tinh in nhan:
            self.assertIn('title="', thuoc_tinh)


if __name__ == "__main__":
    unittest.main()
