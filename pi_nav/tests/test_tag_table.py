# -*- coding: utf-8 -*-
"""Bảng tag sửa từ web (1.8.0, `tag_table.py`): kiểm dữ liệu, lưu giữ nguyên phần khác, hoàn tác, nạp lại theo mtime."""
import os
import shutil
import sys
import tempfile
import unittest

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import navconfig                       # noqa: E402
import tag_table                       # noqa: E402
from cauhinh import CO_DINH            # noqa: E402

MOI = {"id": 20, "tuong": "+x", "doc_mm": 0, "z_mm": 465, "size_mm": 168.5}


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="tags_t_")
        self.addCleanup(shutil.rmtree, self.dir)
        self.path = os.path.join(self.dir, "apriltag.yaml")
        shutil.copy(CO_DINH, self.path)
        self.log = os.path.join(self.dir, "tag_changes.log")

    def doc(self):
        return self.read().decode("utf-8")

    def read(self):
        with open(self.path, "rb") as fh:
            return fh.read()

    def ver(self):
        return tag_table.table(self.path)["ver"]

    def change(self, op, data):
        return tag_table.change(self.path, op, data, self.ver(), self.log)


class TestKiemTra(Base):
    def test_du_lieu_sai_khong_luu(self):
        truoc = self.read()
        for doi in ({"id": -1}, {"id": 587}, {"id": 5}, {"id": 2.5}, {"id": True}, {"id": None}, {"tuong": "z"},
                    {"doc_mm": 5000}, {"doc_mm": None}, {"doc_mm": float("nan")}, {"z_mm": 10}, {"z_mm": 9000},
                    {"size_mm": 0}, {"size_mm": -1}, {"size_mm": "168"}):
            with self.subTest(doi=doi):
                with self.assertRaises(tag_table.TagError):
                    self.change("them", dict(MOI, **doi))
        self.assertEqual(self.read(), truoc)
        self.assertEqual(os.listdir(self.dir), ["apriltag.yaml"])        # không sao lưu, không nhật ký

    def test_phien_ban_cu_bi_tu_choi(self):
        with self.assertRaises(tag_table.TagError) as cm:
            tag_table.change(self.path, "them", MOI, "cu", self.log)
        self.assertEqual(cm.exception.ma, "CU")

    def test_bang_khong_con_tag_nao_bi_tu_choi(self):
        ids = [t["id"] for t in tag_table.table(self.path)["tags"]]
        for i in ids[:-1]:
            self.change("xoa", {"id": i})
        with self.assertRaises(tag_table.TagError):
            self.change("xoa", {"id": ids[-1]})

    def test_huong_dung_logic_add_tag(self):
        for wall in tag_table.WALLS:
            row = tag_table.make_row(dict(MOI, tuong=wall), tag_table.load_yaml(self.path))
            self.assertEqual((row["xt"], row["yt"], row["zt"]), tag_table.tag_axes(wall))


class TestGhiChu(Base):
    """`table()` trả thêm `ghi_chu` = chú thích cuối dòng yaml (thẻ "Thông tin tag" của pi_map)."""

    def test_doc_chu_thich_cuoi_dong(self):
        chu = {t["id"]: t["ghi_chu"] for t in tag_table.table(self.path)["tags"]}
        self.assertTrue(any(c for c in chu.values()), chu)
        for tid, c in chu.items():
            dong = [ln for ln in self.doc().splitlines() if ln.lstrip().startswith("- {id: %d," % tid)][0]
            self.assertEqual(c, dong.split("#", 1)[1].strip() if "#" in dong else "")

    def test_sua_tu_web_thi_chu_thich_doi_theo(self):
        self.change("sua", {"id_cu": 4, "id": 4, "tuong": "+x", "doc_mm": -500, "z_mm": 470, "size_mm": 168.5})
        chu = {t["id"]: t["ghi_chu"] for t in tag_table.table(self.path)["tags"]}
        self.assertIn("sửa trên web", chu[4])

    def test_dong_khong_co_chu_thich_thi_rong(self):
        text = "\n".join(ln.split("   #")[0] for ln in self.doc().splitlines())
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write(text)
        self.assertEqual({t["ghi_chu"] for t in tag_table.table(self.path)["tags"]}, {""})


class TestLuu(Base):
    def phan_ngoai_dong(self, text, tid):
        return [ln for ln in text.splitlines() if not ln.lstrip().startswith("- {id: %d," % tid)]

    def test_them_chi_them_mot_dong(self):
        truoc = self.doc()
        self.change("them", MOI)
        sau = self.doc()
        self.assertEqual(self.phan_ngoai_dong(sau, 20), truoc.splitlines())
        t = navconfig.load_config(self.path).tags[20]
        self.assertEqual((t.x, t.y, t.z), (1.355, 0.0, 0.465))
        self.assertAlmostEqual(abs(t.yaw), 3.14159265, places=6)
        with open(self.log, encoding="utf-8") as fh:
            self.assertIn("thêm ID20", fh.read())

    def test_sua_va_xoa_giu_nguyen_phan_khac(self):
        truoc = self.doc()
        self.change("sua", {"id_cu": 4, "id": 4, "tuong": "+x", "doc_mm": -500, "z_mm": 470, "size_mm": 168.5})
        self.assertEqual(self.phan_ngoai_dong(self.doc(), 4), self.phan_ngoai_dong(truoc, 4))
        self.assertEqual(yaml.safe_load(self.doc())["tags"][4]["y_mm"], -500)
        self.change("xoa", {"id": 4})
        self.assertEqual(self.doc().splitlines(), self.phan_ngoai_dong(truoc, 4))

    def test_hoan_tac_tung_buoc(self):
        goc = self.read()
        self.change("them", MOI)
        mot = self.read()
        self.change("xoa", {"id": 20})
        tag_table.undo(self.path, self.log)
        self.assertEqual(self.read(), mot)
        tag_table.undo(self.path, self.log)
        self.assertEqual(self.read(), goc)
        self.assertEqual(tag_table.undo_available(self.path), "")
        with self.assertRaises(tag_table.TagError):
            tag_table.undo(self.path, self.log)

    def test_khong_hoan_tac_de_len_sua_tay(self):
        self.change("them", MOI)
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write("# sua tay\n")
        truoc = self.read()
        with self.assertRaises(tag_table.TagError):
            tag_table.undo(self.path, self.log)
        self.assertEqual(self.read(), truoc)


class TestNapLai(Base):
    def test_nap_lai_theo_mtime(self):
        cfg = navconfig.load_config(self.path)
        w = navconfig.TagWatch(cfg)
        self.assertIsNone(w.poll())
        self.change("them", MOI)
        os.utime(self.path, ns=(1, 1))
        self.assertIn("nạp lại", w.poll())
        self.assertIn(20, cfg.tags)
        self.assertIsNone(w.poll())
        tag_table.undo(self.path)
        self.assertIn("nạp lại", w.poll())
        self.assertNotIn(20, cfg.tags)

    def test_file_hong_giu_bang_cu(self):
        cfg = navconfig.load_config(self.path)
        w = navconfig.TagWatch(cfg)
        ids = sorted(cfg.tags)
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write("tags: [")
        self.assertIn("KHONG NAP DUOC", w.poll())
        self.assertIsNone(w.poll())                                       # báo một lần
        self.assertEqual(sorted(cfg.tags), ids)

    def test_localize_va_tagview_dung_tagwatch(self):
        for f in (("localize.py",), ("tagview", "app.py")):
            with open(os.path.join(os.path.dirname(HERE), *f), encoding="utf-8") as fh:
                src = fh.read()
            self.assertIn("TagWatch(cfg, ack=", src, f)
            self.assertIn(".poll()", src, f)


if __name__ == "__main__":
    unittest.main()
