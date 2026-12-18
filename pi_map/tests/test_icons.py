# -*- coding: utf-8 -*-
"""BIỂU TƯỢNG SVG (`static/icons.svg`) – hàng rào cho yêu cầu 2026-11-22 (lượt 5A).

Khẳng định:
  1. **không còn emoji / ký tự dùng làm biểu tượng** trong HTML / JS (có danh sách cho phép cho các
     ký hiệu là CHỮ thật: mm, °, ±, ≤, ≥, ×, ·, –, —, →…);
  2. mọi `<use href="#i-…">` trỏ tới một `<symbol>` **có thật** trong sprite;
  3. mọi nút **chỉ có biểu tượng** đều có `title` **và** `aria-label` tiếng Việt;
  4. sprite đúng một phong cách: lưới 24×24, `stroke-width` 1.75, `stroke="currentColor"`,
     `fill="none"`, đầu nét bo tròn, **chỉ dùng `<path>`** (để canvas dùng chung path qua `Path2D`);
  5. **không tải biểu tượng từ Internet** (không CDN, không `http(s)://` trong HTML/CSS/JS);
  6. biểu tượng vẽ trên canvas lấy path **từ sprite** (`drawIcon`), có đường dự phòng khi không có
     `Path2D`.
"""
import os
import re
import unittest
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
PI_MAP = os.path.dirname(HERE)
SVG_NS = "{http://www.w3.org/2000/svg}"


def _doc(*p):
    with open(os.path.join(PI_MAP, *p), encoding="utf-8") as fh:
        return fh.read()


SPRITE = _doc("static", "icons.svg")
HTML = _doc("templates", "index.html")
JS = {n: _doc("static", n) for n in sorted(os.listdir(os.path.join(PI_MAP, "static")))
      if n.endswith(".js")}
CSS = _doc("static", "style.css")

# Ký tự ĐƯỢC PHÉP còn lại: chúng là CHỮ / đơn vị trong câu, không phải biểu tượng nút.
KY_TU_CHO_PHEP = set("°±·–—×≤≥→…‘’“”″′ ")
# Dải ký tự bị coi là "biểu tượng": emoji, mũi tên, hình học, braille, ký hiệu kỹ thuật…
KHOANG_BIEU_TUONG = (
    (0x2000, 0x206F),    # dấu câu chung (kiểm riêng qua danh sách cho phép)
    (0x2190, 0x21FF),    # mũi tên
    (0x2300, 0x23FF),    # ký hiệu kỹ thuật (⌖ ⌂ …)
    (0x2460, 0x24FF),    # số trong vòng
    (0x25A0, 0x27BF),    # hình học + dingbat (□ ◇ ◐ ☀ ✕ ✓ …)
    (0x2800, 0x28FF),    # braille (⠿)
    (0x2B00, 0x2BFF),    # mũi tên / hình khác
    (0x1F000, 0x1FAFF),  # emoji
)


def la_bieu_tuong(ch):
    o = ord(ch)
    if ch in KY_TU_CHO_PHEP:
        return False
    return any(a <= o <= b for a, b in KHOANG_BIEU_TUONG)


class TestKhongConEmoji(unittest.TestCase):
    def _quet(self, ten, src):
        xau = []
        for i, dong in enumerate(src.splitlines(), 1):
            for ch in dong:
                if la_bieu_tuong(ch):
                    xau.append(f"{ten}:{i}: U+{ord(ch):04X} {ch!r} | {dong.strip()[:90]}")
        return xau

    def test_html_khong_con_ky_tu_bieu_tuong(self):
        xau = self._quet("index.html", HTML)
        self.assertEqual(xau, [], "\n".join(xau))

    def test_js_khong_con_ky_tu_bieu_tuong(self):
        xau = []
        for ten, src in JS.items():
            xau += self._quet(ten, src)
        self.assertEqual(xau, [], "\n".join(xau))

    def test_css_khong_con_ky_tu_bieu_tuong(self):
        self.assertEqual(self._quet("style.css", CSS), [])


class TestSprite(unittest.TestCase):
    def setUp(self):
        self.root = ET.fromstring(SPRITE)
        self.syms = {s.get("id"): s for s in self.root.iter(SVG_NS + "symbol")}

    def test_sprite_la_svg_hop_le_va_du_bieu_tuong(self):
        self.assertGreaterEqual(len(self.syms), 20)
        for k in self.syms:
            self.assertRegex(k, r"^i-[a-z-]+$", k)

    def test_mot_phong_cach_duy_nhat(self):
        self.assertEqual(self.root.get("stroke"), "currentColor")
        self.assertEqual(self.root.get("fill"), "none")
        self.assertEqual(self.root.get("stroke-width"), "1.75")
        self.assertEqual(self.root.get("stroke-linecap"), "round")
        self.assertEqual(self.root.get("stroke-linejoin"), "round")
        for k, sym in self.syms.items():
            self.assertEqual(sym.get("viewBox"), "0 0 24 24", k)

    def test_chi_dung_path(self):
        """Canvas đọc `d` của <path>; dùng circle/rect/line sẽ làm biểu tượng trên canvas thiếu nét."""
        for k, sym in self.syms.items():
            con = [c.tag.replace(SVG_NS, "") for c in sym.iter() if c is not sym]
            self.assertEqual(set(con), {"path"}, f"{k}: {con}")
            for pth in sym.iter(SVG_NS + "path"):
                self.assertTrue((pth.get("d") or "").strip(), k)

    def test_khong_tai_tu_internet(self):
        for ten, src in list(JS.items()) + [("index.html", HTML), ("style.css", CSS),
                                            ("icons.svg", SPRITE)]:
            for tu in ("http://", "https://", "cdn.", "unpkg", "jsdelivr"):
                if tu in ("http://", "https://") and ten in ("index.html", "icons.svg"):
                    continue          # chỉ có namespace XML www.w3.org, kiểm riêng ở dưới
                self.assertNotIn(tu, src, f"{ten} tải biểu tượng từ ngoài: {tu}")

    def test_html_chi_co_duong_mang_cua_namespace_xml(self):
        for m in re.findall(r"https?://[^\s\"'<>]+", HTML + SPRITE):
            self.assertIn("www.w3.org", m, m)


class TestUseVaAriaLabel(unittest.TestCase):
    def setUp(self):
        self.syms = {s.get("id") for s in ET.fromstring(SPRITE).iter(SVG_NS + "symbol")}

    def test_moi_use_tro_toi_symbol_co_that(self):
        dung = re.findall(r'<use\s+href="#([^"]+)"', HTML)
        self.assertGreaterEqual(len(dung), 15)
        for i in dung:
            self.assertIn(i, self.syms, f"<use href=#{i}> không có symbol")

    def test_use_trong_js_cung_tro_toi_symbol_co_that(self):
        for ten, src in JS.items():
            for i in re.findall(r'href="#([a-z0-9-]+)"', src):
                self.assertIn(i, self.syms, f"{ten}: #{i}")
            for i in re.findall(r'iconSet\([^,]+,\s*"([^"]+)"', src):
                self.assertIn(i, self.syms, f"{ten}: iconSet {i}")
            for i in re.findall(r'drawIcon\(ctx,\s*"([^"]+)"', src):
                self.assertIn(i, self.syms, f"{ten}: drawIcon {i}")

    def test_nut_chi_co_bieu_tuong_phai_co_title_va_aria_label(self):
        """Nút không có chữ (chỉ <svg>) buộc phải có title + aria-label."""
        thieu = []
        for m in re.finditer(r"<button\b(.*?)</button>", HTML, re.S):
            the = m.group(0)
            mo = the[:the.index(">") + 1]
            noi_dung = re.sub(r"<svg\b.*?</svg>", "", the[the.index(">") + 1:], flags=re.S)
            noi_dung = re.sub(r"<[^>]+>", "", noi_dung).strip()
            if noi_dung:
                continue                      # có chữ -> không bắt buộc aria-label
            if "<svg" not in the:
                continue
            if 'title="' not in mo or 'aria-label="' not in mo:
                thieu.append(mo.strip()[:110])
        self.assertEqual(thieu, [], "\n".join(thieu))

    def test_svg_trang_tri_co_aria_hidden(self):
        for m in re.finditer(r'<svg class="ic[^"]*"([^>]*)>', HTML):
            self.assertIn("aria-hidden", m.group(1), m.group(0))


class TestBieuTuongTrenCanvas(unittest.TestCase):
    def test_canvas_lay_path_tu_sprite(self):
        self.assertIn("getAttribute(\"d\")", JS["icons.js"])
        self.assertIn("Path2D", JS["icons.js"])

    def test_co_duong_du_phong_khi_khong_co_Path2D(self):
        """`drawIcon` trả false -> nơi gọi phải có nhánh vẽ tay (trang không bao giờ trống)."""
        for ten in ("live.js",):                       # 2.0.0: gốc (0,0) vẽ bằng nét, không dùng biểu tượng
            self.assertIn("if (!drawIcon(", JS[ten], ten)

    def test_dung_bieu_tuong_cho_3_cho_tren_canvas(self):
        goi = []
        for ten in ("map.js", "live.js"):
            goi += re.findall(r'drawIcon\(ctx,\s*"([^"]+)"', JS[ten])
        for i in ("i-lock", "i-flag", "i-arrow-head"):
            self.assertIn(i, goi, i)


if __name__ == "__main__":
    unittest.main()
