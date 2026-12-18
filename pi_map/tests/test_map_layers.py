# -*- coding: utf-8 -*-
"""LỚP BẢN ĐỒ – định dạng file phiên bản 2 (`map_layers.py`) + phần JS thuần (`static/layers.js`).

Khẳng định quan trọng nhất: **file bản đồ cũ vẫn mở được** và **mọi khoá cũ giữ nguyên**, nên
Agvmapgen (`gen_default.py`) và bất kỳ công cụ nào đang đọc file bản đồ đều không bị ảnh hưởng.
"""
import copy
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PI_MAP = os.path.dirname(HERE)
REPO = os.path.dirname(PI_MAP)
sys.path.insert(0, PI_MAP)

import tests  # noqa: F401, E402  (cô lập trạng thái máy thật)
import map_layers
import map_store

try:
    from py_mini_racer import MiniRacer
except ImportError:
    MiniRacer = None

# bản đồ "cũ" (định dạng 1) – đúng các khoá mà bản trước 2026-11-22 ghi ra
MAP_CU = {
    "version": 3, "name": "Bản đồ cũ", "created": "2026-11-20T10:00:00",
    "modified": "2026-11-21T11:00:00", "readonly": False,
    "bounds": {"x_min_mm": -1510, "x_max_mm": 1355, "y_min_mm": -1000, "y_max_mm": 1200,
               "x_is_wall": True, "y_is_wall": False},
    "room": {"x_min_mm": -1522, "x_max_mm": 1355, "y_min_mm": -1577, "y_max_mm": 1208},
    "obstacles": [[100, 100, 200, 200]],
    "grid": {"cell_mm": 250, "cells_x": 11, "cells_y": 8, "classification": [["plan_ok"] * 8] * 11},
    "tags": [{"id": 6, "x_mm": 85, "y_mm": 1208, "size_mm": 169}],
    "shapes": [{"type": "line", "points": [[0, 0], [100, 0]], "width_mm": 50}],
    "camera_extrinsic": {"x_m": 0.137, "y_m": 0.0, "z_m": 0.285},
    "origin": {"x_mm": 0, "y_mm": 0, "th_deg": 0},
}


class TestChuyenDoiFileCu(unittest.TestCase):
    def test_file_cu_duoc_them_layers_trong_ram(self):
        m = map_layers.ensure_layers(copy.deepcopy(MAP_CU))
        self.assertEqual(m["map_format"], 2)
        self.assertEqual([l["id"] for l in m["layers"]],
                         ["hinh_ve", "bien_gioi_han", "dien_tich_chay", "dien_tich_that"])

    def test_moi_khoa_cu_GIU_NGUYEN(self):
        """Hàng rào tương thích: không khoá cũ nào bị đổi / xoá."""
        m = map_layers.ensure_layers(copy.deepcopy(MAP_CU))
        for k, v in MAP_CU.items():
            self.assertIn(k, m, k)
            self.assertEqual(m[k], v, k)

    def test_lop_lay_dung_bounds_cua_file(self):
        m = map_layers.ensure_layers(copy.deepcopy(MAP_CU))
        chay = map_layers.get_layer(m, map_layers.LAYER_CHAY)
        that = map_layers.get_layer(m, map_layers.LAYER_THAT)
        self.assertEqual(chay["bounds"], {"x_min_mm": -1510, "x_max_mm": 1355,
                                          "y_min_mm": -1000, "y_max_mm": 1200})
        self.assertEqual(that["bounds"], {"x_min_mm": -1522, "x_max_mm": 1355,
                                          "y_min_mm": -1577, "y_max_mm": 1208})
        self.assertTrue(chay["luoi"])
        self.assertFalse(that["luoi"])

    def test_phong_mac_dinh_khi_file_khong_co_room(self):
        """Phòng mặc định người dùng (tường +y 1805 từ 02/12/2026) + giới hạn firmware."""
        m = map_layers.ensure_layers({"name": "trong"})
        self.assertEqual(map_layers.get_layer(m, map_layers.LAYER_THAT)["bounds"],
                         {"x_min_mm": -1522, "x_max_mm": 1355, "y_min_mm": -1577, "y_max_mm": 1805})
        self.assertEqual(map_layers.get_layer(m, map_layers.LAYER_CHAY)["bounds"],
                         {"x_min_mm": -1510, "x_max_mm": 1355, "y_min_mm": -1000, "y_max_mm": 1200})

    def test_khong_lam_hong_khi_layers_bi_hong(self):
        for xau in (None, [], "abc", [{"id": "la"}], [{}, {"id": "hinh_ve"}, {"id": "hinh_ve"}]):
            m = map_layers.ensure_layers({"name": "x", "layers": xau})
            self.assertEqual(sorted(l["id"] for l in m["layers"]),
                             sorted(map_layers.LAYER_IDS), xau)

    def test_giu_thu_tu_va_kieu_nguoi_dung_da_doi(self):
        m = copy.deepcopy(MAP_CU)
        m["layers"] = [
            {"id": "dien_tich_that", "hien": False},
            {"id": "hinh_ve"},
            {"id": "dien_tich_chay", "kieu": {"nen": "#102030", "khung": "#a0b0c0",
                                              "net": "cham", "day": 7, "alpha": 0.5}},
        ]
        m = map_layers.ensure_layers(m)
        self.assertEqual([l["id"] for l in m["layers"]],
                         ["dien_tich_that", "hinh_ve", "bien_gioi_han", "dien_tich_chay"])
        self.assertFalse(m["layers"][0]["hien"])
        k = map_layers.get_layer(m, map_layers.LAYER_CHAY)["kieu"]
        self.assertEqual((k["nen"], k["khung"], k["net"], k["day"], k["alpha"]),
                         ("#102030", "#a0b0c0", "cham", 7, 0.5))

    def test_kieu_sai_bi_ep_ve_hop_le(self):
        m = map_layers.ensure_layers({"layers": [{"id": "dien_tich_chay",
                                                  "kieu": {"net": "zigzag", "day": 999, "alpha": 5}}]})
        k = map_layers.get_layer(m, map_layers.LAYER_CHAY)["kieu"]
        self.assertEqual(k["net"], "lien")
        self.assertEqual(k["day"], 20)
        self.assertEqual(k["alpha"], 1.0)


class TestCanhBaoLechFirmware(unittest.TestCase):
    def test_khop_firmware_thi_khong_canh_bao(self):
        m = map_layers.ensure_layers(copy.deepcopy(MAP_CU))
        self.assertEqual(map_layers.khac_firmware(m, MAP_CU["bounds"]), [])

    def test_lech_thi_bao_ro_tung_canh(self):
        m = map_layers.ensure_layers(copy.deepcopy(MAP_CU))
        map_layers.get_layer(m, map_layers.LAYER_CHAY)["bounds"]["x_min_mm"] = -2000
        sai = map_layers.khac_firmware(m, MAP_CU["bounds"])
        self.assertEqual(len(sai), 1)
        self.assertIn("-2000", sai[0])
        self.assertIn("-1510", sai[0])


class TestDocGhiKhongHongFileCu(unittest.TestCase):
    """`load_map` chuyển đổi TRONG RAM; file trên đĩa chỉ đổi khi người dùng bấm lưu."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="agv_maps_test_")
        self.cu = map_store.USER_DIR
        map_store.USER_DIR = pathlib.Path(self.tmp)
        self.path = os.path.join(self.tmp, "cu.json")
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(MAP_CU, fh, ensure_ascii=False)

    def tearDown(self):
        map_store.USER_DIR = self.cu
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_doc_khong_ghi_dia(self):
        with open(self.path, encoding="utf-8") as fh:
            truoc = fh.read()
        d = map_store.load_map("cu.json")
        self.assertEqual(d["map_format"], 2)
        self.assertIn("layers", d)
        with open(self.path, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), truoc, "load_map DA GHI DIA")
        self.assertNotIn("layers", json.loads(truoc))

    def test_luu_moi_ghi_layers_vao_file(self):
        d = map_store.load_map("cu.json")
        map_store.save_map(d, "cu.json")
        with open(self.path, encoding="utf-8") as fh:
            tren_dia = json.load(fh)
        self.assertEqual(tren_dia["map_format"], 2)
        self.assertEqual([l["id"] for l in tren_dia["layers"]],
                         ["hinh_ve", "bien_gioi_han", "dien_tich_chay", "dien_tich_that"])
        for k in ("bounds", "room", "obstacles", "grid", "tags", "camera_extrinsic", "origin"):
            self.assertEqual(tren_dia[k], MAP_CU[k], k)

    def test_ban_do_moi_co_layers(self):
        map_store.new_empty_map("thu", {"x_min_mm": -500, "x_max_mm": 500,
                                        "y_min_mm": -500, "y_max_mm": 500})
        d = map_store.load_map("thu.json")
        self.assertEqual(map_layers.get_layer(d, map_layers.LAYER_CHAY)["bounds"]["x_min_mm"], -500)


class TestKhongCongCuNaoKhacDocFileBanDo(unittest.TestCase):
    """grep: ngoài pi_map không có công cụ nào đọc file bản đồ (nên đổi định dạng không hỏng gì)."""

    def test_grep_toan_repo(self):
        bo = ("pi_map", ".git", "__pycache__", ".pio", "docs", "data")
        xau = []
        for goc, dirs, files in os.walk(REPO):
            dirs[:] = [d for d in dirs if d not in bo and not d.startswith(".")]
            if os.path.relpath(goc, REPO).split(os.sep)[0] in bo:
                continue
            for f in files:
                if not f.endswith((".py", ".sh", ".js")):
                    continue
                duong = os.path.join(goc, f)
                try:
                    with open(duong, encoding="utf-8", errors="ignore") as fh:
                        src = fh.read()
                except OSError:
                    continue
                for tu in ("agv_maps", "default.json", "map_store"):
                    if tu in src:
                        xau.append(f"{os.path.relpath(duong, REPO)}: {tu}")
        # được nhắc tên: lệnh tắt Agvmapgen; tuong_phong.py (1.8.5, chỉ đọc trường `tuong` mà pi_map ghi)
        self.assertEqual([x for x in xau if "bashrc.d" not in x
                          and not x.startswith("pi_nav/tuong_phong.py")
                          and not x.startswith("pi_nav/tests/test_plan_calib.py")], [], xau)

    def test_gen_default_van_sinh_du_khoa_cu(self):
        import gen_default
        d = gen_default.generate()
        for k in ("version", "name", "bounds", "room", "obstacles", "grid", "tags",
                  "camera_extrinsic", "origin", "source"):
            self.assertIn(k, d, k)
        self.assertEqual(d["map_format"], 2)
        self.assertEqual([l["id"] for l in d["layers"]],
                         ["hinh_ve", "bien_gioi_han", "dien_tich_chay", "dien_tich_that"])
        self.assertEqual(map_layers.khac_firmware(d, d["bounds"]), [])


# ------------------------------------------------------------------ phần JS thuần (static/layers.js)
with open(os.path.join(PI_MAP, "static", "layers.js"), encoding="utf-8") as _fh:
    LAYERS_JS = _fh.read()


class MirrorJs:
    def dash(self, net, day):
        d = max(1, day or 2)
        return {"dut": [d * 4, d * 3], "cham": [d, d * 2]}.get(net, [])

    def move(self, arr, tu, den):
        a = list(arr)
        if tu < 0 or tu >= len(a):
            return a
        den = max(0, min(len(a) - 1, den))
        a.insert(den, a.pop(tu))
        return a


class JsEngineL:
    def __init__(self):
        self.ctx = MiniRacer()
        self.ctx.eval(LAYERS_JS)

    def _c(self, fn, *a):
        return json.loads(self.ctx.eval("JSON.stringify(%s(%s))" % (fn, ",".join(json.dumps(x) for x in a))))

    dash = lambda self, net, day: self._c("layerDash", net, day)          # noqa: E731
    move = lambda self, arr, tu, den: self._c("layerMove", arr, tu, den)  # noqa: E731


ENGINES_L = [("mirror", MirrorJs())] + ([("js", JsEngineL())] if MiniRacer else [])


class TestLayersJs(unittest.TestCase):
    def mays(self):
        for ten, m in ENGINES_L:
            with self.subTest(may=ten):
                yield m

    def test_kieu_net(self):
        for m in self.mays():
            self.assertEqual(m.dash("lien", 2), [])
            self.assertEqual(m.dash("dut", 2), [8, 6])
            self.assertEqual(m.dash("cham", 3), [3, 6])

    def test_doi_thu_tu_keo_tha(self):
        for m in self.mays():
            a = ["hinh_ve", "dien_tich_chay", "dien_tich_that"]
            self.assertEqual(m.move(a, 2, 0), ["dien_tich_that", "hinh_ve", "dien_tich_chay"])
            self.assertEqual(m.move(a, 0, 2), ["dien_tich_chay", "dien_tich_that", "hinh_ve"])
            self.assertEqual(m.move(a, 1, 1), a)
            self.assertEqual(m.move(a, 9, 0), a)          # chỉ số sai -> không đổi

    @unittest.skipIf(MiniRacer is None, "khong co py_mini_racer – JS CHUA KIEM")
    def test_canh_bao_lech_firmware_trong_js(self):
        c = MiniRacer()
        c.eval(LAYERS_JS)
        m = map_layers.ensure_layers(copy.deepcopy(MAP_CU))
        c.eval("var M = %s; var FW = %s;" % (json.dumps(m), json.dumps(MAP_CU["bounds"])))
        self.assertEqual(json.loads(c.eval("JSON.stringify(layerKhacFirmware(M, FW))")), [])
        c.eval("layerFind(M, LAYER_CHAY).bounds.y_max_mm = 1500;")
        sai = json.loads(c.eval("JSON.stringify(layerKhacFirmware(M, FW))"))
        self.assertEqual(len(sai), 1)
        self.assertIn("1500", sai[0])
        self.assertIn("1200", sai[0])

    def test_ten_lop_khop_giua_python_va_js(self):
        cap = re.findall(r'(LAYER_\w+) = "([a-z_]+)"', LAYERS_JS)
        self.assertGreaterEqual(len(cap), 3)
        for ten, hang in cap:
            self.assertEqual(getattr(map_layers, ten), hang, ten)


if __name__ == "__main__":
    unittest.main()
