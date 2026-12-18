# -*- coding: utf-8 -*-
"""Họ tag36h11 có 587 ID (0..586). ID KHÔNG có trong bảng tag của apriltag.yaml:
  - vẫn được detector phát hiện (trang :8083 hiện "ID lạ"),
  - KHÔNG bao giờ vào tính pose và KHÔNG sinh lệnh POSE,
  - ID ngoài dải 0..586 bị TỪ CHỐI lúc nạp cấu hình.
"""
import contextlib
import copy
import io
import math
import os
import shutil
import sys
import tempfile
import unittest

import cv2
import numpy as np
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
PI_NAV = os.path.dirname(HERE)
sys.path.insert(0, PI_NAV)
sys.path.insert(0, os.path.join(PI_NAV, "tools"))
sys.path.insert(0, HERE)

import navconfig                                          # noqa: E402
from cauhinh import CO_DINH                               # noqa: E402
import nohw                                               # noqa: E402
from localize import Localizer, PoseSender                  # noqa: E402
from navconfig import ConfigError, Tag, load_config       # noqa: E402
from test_pipeline import HAVE_ARUCO, K, render           # noqa: E402

nohw.install()                  # hàng rào: test KHÔNG BAO GIỜ nối ~/agv_link/esp.sock thật

UNKNOWN_IDS = (42, 586)         # ID thật của tag36h11 nhưng KHÔNG có trong bảng tag


def cfg_with_only(cfg, tags):
    """Bản sao cấu hình chỉ chứa `tags` (dùng để VẼ ảnh tag ID lạ)."""
    c = copy.copy(cfg)
    c.tags = {t.id: t for t in tags}
    return c


def fake_tag(src, tag_id):
    """Tag ID khác nhưng cùng vị trí / hướng / cỡ với một tag thật -> ảnh chắc chắn thấy được."""
    return Tag(tag_id, src.size_m, src.x, src.y, src.z, src.yaw, src.R)


@unittest.skipUnless(HAVE_ARUCO, "can cv2.aruco de ve tag")
class TestUnknownIdNotUsed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config(CO_DINH)
        cls.ref = cls.cfg.tags[6]                         # tag trên tường +y: xe ở gốc quay +90° là thấy
        cls.robot = (0.0, 0.0, math.radians(90))

    def test_known_tag_seen_first(self):
        """Mốc so sánh: cùng ảnh đó với ID THẬT thì pipeline ra pose."""
        loc = Localizer(self.cfg, camera_matrix=K)
        res = loc.process_undistorted(render(cfg_with_only(self.cfg, [self.ref]), self.robot))
        self.assertIsNotNone(res["pose"])
        self.assertEqual([o["id"] for o in res["tags"] if "reject" not in o], [6])

    def test_unknown_ids_detected_but_unused(self):
        for tid in UNKNOWN_IDS:
            with self.subTest(id=tid):
                loc = Localizer(self.cfg, camera_matrix=K)
                img = render(cfg_with_only(self.cfg, [fake_tag(self.ref, tid)]), self.robot)
                # detector CÓ thấy ID lạ
                self.assertEqual(sorted(d.tag_id for d in loc.detector.detect(img)), [tid])
                res = loc.process_undistorted(img)
                # ... nhưng pipeline không dùng: không pose, không tag nào được chấp nhận
                self.assertIsNone(res["pose"])
                self.assertEqual(res["n_used"], 0)
                self.assertEqual(res["tags"], [])
                self.assertEqual(res["conf"], 0.0)
                self.assertIn(tid, loc.unknown_ids)

    def test_unknown_id_no_pose_frame(self):
        """Chỉ có ID lạ -> pose None -> main() không gọi send (từ 1.7.0 send không còn chặn theo tin cậy).

        KHÔNG chạm phần cứng: `sock` trỏ vào thư mục tạm và `reader=False` nên PoseSender không nối gì
        (trước 2026-11-22 test này dựng PoseSender thật -> luồng đọc nối vào esp.sock của agv-link)."""
        loc = Localizer(self.cfg, camera_matrix=K)
        res = loc.process_undistorted(
            render(cfg_with_only(self.cfg, [fake_tag(self.ref, UNKNOWN_IDS[0])]), self.robot))
        tmp = tempfile.mkdtemp()
        try:
            cfg_send = nohw.safe_send_cfg(self.cfg.send, tmp)
            sender = PoseSender(cfg_send, still_check=False, reader=False)
            self.assertIsNone(sender.thread)              # không có luồng đọc -> không nối socket nào
            self.assertTrue(sender.path.startswith(tmp))
            self.assertIsNone(res["pose"])                # main() chỉ gửi khi có pose
            self.assertIsNone(sender.sock)
            sender.close()
            self.assertEqual(os.listdir(tmp), [])         # không tạo / nối socket nào
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_mixed_known_and_unknown(self):
        """Ảnh có cả ID thật và ID lạ: chỉ ID thật vào tính pose."""
        other = self.cfg.tags[5]                          # tường +x
        loc = Localizer(self.cfg, camera_matrix=K)
        draw = cfg_with_only(self.cfg, [self.ref, fake_tag(other, UNKNOWN_IDS[0])])
        res = loc.process_undistorted(render(draw, self.robot))
        self.assertEqual(sorted(o["id"] for o in res["tags"]), [6])
        self.assertEqual([o["id"] for o in res["tags"] if "reject" not in o], [6])
        self.assertIsNotNone(res["pose"])


class TestIdRangeOnLoad(unittest.TestCase):
    """Nạp cấu hình: ID ngoài 0..586 bị từ chối, ID trong dải được nhận."""

    @classmethod
    def setUpClass(cls):
        with open(CO_DINH, encoding="utf-8") as fh:
            cls.doc = yaml.safe_load(fh)

    def load_with_id(self, tag_id):
        doc = copy.deepcopy(self.doc)
        row = dict(doc["tags"][0])
        row["id"] = tag_id
        doc["tags"] = [row]
        fd, path = tempfile.mkstemp(prefix="t_ids_", suffix=".yaml")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                yaml.safe_dump(doc, fh, allow_unicode=True)
            return load_config(path)
        finally:
            os.unlink(path)

    def test_reject_outside_range(self):
        for bad in (-1, 587, 1000):
            with self.subTest(id=bad):
                with self.assertRaises(ConfigError) as cm:
                    self.load_with_id(bad)
                self.assertTrue(any("0..586" in p for p in cm.exception.problems), cm.exception.problems)

    def test_accept_inside_range(self):
        for ok in (0, 42, 586):
            with self.subTest(id=ok):
                self.assertEqual(sorted(self.load_with_id(ok).tags), [ok])


class TestAddTagTool(unittest.TestCase):
    """pi_nav/tools/add_tag.py: CHỈ IN, kiểm dải ID / trùng ID / tường thật / hướng mặt tag."""

    @classmethod
    def setUpClass(cls):
        import add_tag
        cls.m = add_tag
        with open(CO_DINH, encoding="utf-8") as fh:
            cls.doc = yaml.safe_load(fh)

    def test_axes_match_real_table(self):
        """xt / yt / zt sinh ra phải trùng bảng tag thật cho cả 4 tường."""
        for tid, wall in ((5, "+x"), (1, "-x"), (6, "+y"), (3, "-y")):
            row = next(t for t in self.doc["tags"] if t["id"] == tid)
            with self.subTest(wall=wall):
                self.assertEqual(self.m.tag_axes(wall), (row["xt"], row["yt"], row["zt"]))

    def test_ok_tag(self):
        row, wall_mm, loi, _ = self.m.build_tag(7, "+y", -600.0, 470.0, 168.5, self.doc)
        self.assertEqual(loi, [])
        self.assertEqual((row["x_mm"], row["y_mm"]), (-600.0, 1208.0))
        self.assertEqual(wall_mm, 1208.0)
        self.assertEqual(self.m.check_with_loader(row, self.doc, CO_DINH), [])

    def test_reject_bad_id(self):
        for bad in (-1, 587, 600):
            with self.subTest(id=bad):
                _, _, loi, _ = self.m.build_tag(bad, "+y", 0.0, 470.0, 168.5, self.doc)
                self.assertTrue(any("0..586" in e for e in loi), loi)

    def test_reject_duplicate_id(self):
        _, _, loi, _ = self.m.build_tag(3, "-y", 300.0, 464.0, 168.5, self.doc)
        self.assertTrue(any("DA CO" in e for e in loi), loi)

    def test_reject_outside_room(self):
        _, _, loi, _ = self.m.build_tag(7, "+x", 2000.0, 465.0, 168.5, self.doc)
        self.assertTrue(any("ngoai phong" in e for e in loi), loi)

    def test_does_not_write_yaml(self):
        before = open(CO_DINH, "rb").read()
        with contextlib.redirect_stdout(io.StringIO()):
            rc = self.m.main(["--id", "7", "--tuong=+y", "--doc-tuong", "-600", "--z", "470", "--config", CO_DINH])
        self.assertEqual(rc, 0)
        self.assertEqual(open(CO_DINH, "rb").read(), before)

    def test_yaw_mode_prints_yaw_deg_and_loads(self):
        """Khai bang goc tuy y: --yaw 179.5 -> dong yaml dung yaw_deg (khong vector) va NAP duoc qua loader."""
        row, loi, _ = self.m.build_tag_yaw(8, 1355.0, -575.0, 179.5, 465.0, 168.5, self.doc)
        self.assertEqual(loi, [])
        self.assertEqual(row["yaw_deg"], 179.5)
        self.assertNotIn("xt", row)
        self.assertEqual(self.m.check_with_loader(row, self.doc, CO_DINH), [])
        dong = self.m.yaml_line(row, None, "test")
        self.assertIn("yaw_deg: 179.5", dong)
        self.assertNotIn("xt:", dong)
        d = yaml.safe_load(dong.split("#")[0].strip()[2:])        # bo "- " -> dict thuan
        self.assertAlmostEqual(d["yaw_deg"], 179.5)

    def test_yaw_mode_rejects_outside_room(self):
        _, loi, _ = self.m.build_tag_yaw(8, 2000.0, -575.0, 179.5, 465.0, 168.5, self.doc)
        self.assertTrue(any("ngoai phong" in e for e in loi), loi)

    def test_reject_yaw_with_wall(self):
        """--yaw dung chung --tuong (hoac thieu ca hai) -> argparse bao loi, khong in khoi yaml."""
        for argv in (["--id", "8", "--yaw", "179.5", "--tuong=+x", "--doc-tuong", "0", "--z", "465"],
                     ["--id", "8", "--yaw", "179.5", "--z", "465"],
                     ["--id", "8", "--z", "465"]):
            with self.subTest(argv=argv):
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as cm:
                        self.m.main(argv)
                self.assertEqual(cm.exception.code, 2)

    def test_yaw_mode_does_not_write_yaml(self):
        before = open(CO_DINH, "rb").read()
        with contextlib.redirect_stdout(io.StringIO()):
            rc = self.m.main(["--id", "8", "--yaw", "179.5", "--x", "1355", "--y", "-575", "--z", "465",
                              "--config", CO_DINH])
        self.assertEqual(rc, 0)
        self.assertEqual(open(CO_DINH, "rb").read(), before)

    def test_fix_argv_negative_wall(self):
        self.assertEqual(self.m.fix_argv(["--tuong", "-y", "--z", "1"]), ["--tuong=-y", "--z", "1"])


class TestNoHardcodedTagIds(unittest.TestCase):
    """Câu hướng dẫn hướng xe lấy ID tag từ bảng tag, không viết cứng."""

    def test_direction_text_from_tag_table(self):
        import plan_calib_poses as pcp
        tags, _ = pcp.load_tags_and_extrinsic(CO_DINH)
        self.assertIn("tag 6", pcp.direction_text(90, tags))          # tường +y
        self.assertIn("tag 3", pcp.direction_text(-90, tags))         # tường −y
        self.assertIn("tag 4/5", pcp.direction_text(0, tags))         # tường +x
        self.assertIn("tag 1/2", pcp.direction_text(180, tags))       # tường −x
        # bảng tag khác -> câu chữ đổi theo, không còn ID cũ
        hai = [t for t in tags if t["id"] in (1, 6)]
        self.assertNotIn("tag 4/5", pcp.direction_text(0, hai))
        self.assertIn("tag 1", pcp.direction_text(180, hai))
        self.assertNotIn("tag", pcp.direction_text(0, []))            # không có tag -> không nêu ID


if __name__ == "__main__":
    unittest.main()
