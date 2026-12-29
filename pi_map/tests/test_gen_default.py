"""Test sinh default.json – đối chiếu nguồn config.h + apriltag.yaml.

`TestGenDefault` chạy trên bản cấu hình CỐ ĐỊNH (`pi_nav/tests/apriltag_co_dinh.yaml`) nên không hỏng khi
đổi sa bàn; `TestSaBanThat` kiểm cấu hình THẬT (chỉ đọc, không ghi default.json)."""
import sys, os, json, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import tests  # noqa: F401, E402  (cô lập trạng thái máy thật)
import gen_default
from gen_default import generate, CONFIG_H, _parse_config_h

import yaml

APRILTAG_THAT = gen_default.APRILTAG_YAML
APRILTAG_YAML = gen_default.REPO / "pi_nav" / "tests" / "apriltag_co_dinh.yaml"
DEFAULT_JSON = os.path.join(os.path.dirname(__file__), "..", "maps", "default.json")


def _generate_tu(path):
    cu = gen_default.APRILTAG_YAML
    gen_default.APRILTAG_YAML = path
    try:
        return generate()
    finally:
        gen_default.APRILTAG_YAML = cu


class TestGenDefault(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = _generate_tu(APRILTAG_YAML)

    def test_readonly(self):
        self.assertTrue(self.data["readonly"])

    def test_bounds_match_config_h(self):
        cfg = _parse_config_h(CONFIG_H)
        b = self.data["bounds"]
        self.assertEqual(b["x_min_mm"], int(cfg["MAP_X_MIN_MM"]))
        self.assertEqual(b["x_max_mm"], int(cfg["MAP_X_MAX_MM"]))
        self.assertEqual(b["y_min_mm"], int(cfg["MAP_Y_MIN_MM"]))
        self.assertEqual(b["y_max_mm"], int(cfg["MAP_Y_MAX_MM"]))

    def test_grid_cells_match(self):
        cfg = _parse_config_h(CONFIG_H)
        g = self.data["grid"]
        self.assertEqual(g["cells_x"], int(cfg["MAP_CELLS_X"]))
        self.assertEqual(g["cells_y"], int(cfg["MAP_CELLS_Y"]))
        self.assertEqual(g["cell_mm"], int(cfg["GRID_CELL_MM"]))

    def test_tags_match_yaml(self):
        with open(APRILTAG_YAML) as f:
            at = yaml.safe_load(f)
        yaml_ids = sorted(t["id"] for t in at["tags"])
        json_ids = sorted(t["id"] for t in self.data["tags"])
        self.assertEqual(yaml_ids, json_ids)

    def test_tag_id6_position(self):
        """ID6 tại x=85, y=1208 (thay ID0, 2026-11-17; y 1200 → 1208 theo số đo tường 2026-11-19)."""
        t6 = [t for t in self.data["tags"] if t["id"] == 6]
        self.assertEqual(len(t6), 1)
        self.assertEqual(t6[0]["x_mm"], 85)
        self.assertEqual(t6[0]["y_mm"], 1208)

    def test_no_tag_id0(self):
        """Không còn ID0."""
        ids = [t["id"] for t in self.data["tags"]]
        self.assertNotIn(0, ids)

    def test_camera_extrinsic_match(self):
        with open(APRILTAG_YAML) as f:
            at = yaml.safe_load(f)
        cam_yaml = at["camera_extrinsic"]
        cam_json = self.data["camera_extrinsic"]
        self.assertAlmostEqual(cam_json["x_m"], cam_yaml["x_m"])
        self.assertAlmostEqual(cam_json["z_m"], cam_yaml["z_m"])

    def test_no_obstacles(self):
        self.assertEqual(len(self.data["obstacles"]), 0)

    def test_grid_classification_counts(self):
        g = self.data["grid"]
        plan_ok = sum(1 for col in g["classification"] for c in col if c == "plan_ok")
        self.assertEqual(plan_ok, 54)

    def test_y_not_wall(self):
        self.assertFalse(self.data["bounds"]["y_is_wall"])


class TestSaBanThat(unittest.TestCase):
    """Cấu hình THẬT: bảng tag theo SỐ THƯỚC 20/12 và 28/12/2026 (11 tag), tường +y 1805; vùng chạy +y vẫn 1200.

    `self.sinh` sinh từ apriltag.yaml **ở HEAD** (hàng rào của `tests/__init__.py`), nên sau mỗi lần sửa bảng
    tag thì test này chỉ xanh lại khi đã commit – đó là ý đồ: default.json trên đĩa và yaml phải đi cùng nhau.
    """

    @classmethod
    def setUpClass(cls):
        cls.sinh = _generate_tu(APRILTAG_THAT)
        with open(DEFAULT_JSON, encoding="utf-8") as f:
            cls.tren_dia = json.load(f)

    def test_bang_tag_va_tuong(self):
        for ten, d in (("sinh moi", self.sinh), ("default.json", self.tren_dia)):
            with self.subTest(nguon=ten):
                self.assertEqual(sorted(t["id"] for t in d["tags"]), [1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 12])
                self.assertEqual(d["room"]["y_max_mm"], 1805)
                self.assertEqual(d["bounds"]["y_max_mm"], 1200)

    def test_tag_id7_position(self):
        t7 = [t for t in self.sinh["tags"] if t["id"] == 7]
        self.assertEqual(len(t7), 1)
        # Số thước 28/12/2026: (−390; 1800; 450); 20/12: x −370 – thay bản cũ (−210; 1805; 760), lệch 349 mm.
        self.assertEqual((t7[0]["x_mm"], t7[0]["y_mm"], t7[0]["z_mm"]), (-390, 1800, 450))

    def test_default_json_khop_nguon(self):
        """default.json trên đĩa phải được sinh lại sau mỗi lần đổi config.h / apriltag.yaml."""
        for k in ("bounds", "room", "grid", "tags", "camera_extrinsic", "obstacles"):
            self.assertEqual(self.tren_dia[k], self.sinh[k], k)


if __name__ == "__main__":
    unittest.main()
