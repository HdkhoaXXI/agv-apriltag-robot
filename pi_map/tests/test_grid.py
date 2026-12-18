"""Test quy đổi ô lưới – đối chiếu firmware (config.h, grid.h)."""
import sys, os, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from map_grid import xy_to_cell, cell_center, cell_usable, cell_turn_ok, cell_plan_ok, classify_grid

# Hằng số từ config.h (bản đồ 2026-11-14)
X_MIN = -1510; X_MAX = 1355; Y_MIN = -1000; Y_MAX = 1200
CELL = 250; MARGIN = 200; TURN = 350
CELLS_X = 11; CELLS_Y = 8
OBS = []  # không có vật cản


class TestXyToCell(unittest.TestCase):
    def test_origin(self):
        """Gốc (0,0) thuộc ô (6,4) – config.h."""
        self.assertEqual(xy_to_cell(0, 0, X_MIN, Y_MIN, CELL), (6, 4))

    def test_origin_center(self):
        """Tâm ô (6,4) = (115, 125) mm."""
        cx, cy = cell_center(6, 4, X_MIN, Y_MIN, CELL)
        self.assertAlmostEqual(cx, 115, places=0)
        self.assertAlmostEqual(cy, 125, places=0)

    def test_corner_min(self):
        i, j = xy_to_cell(X_MIN, Y_MIN, X_MIN, Y_MIN, CELL)
        self.assertEqual((i, j), (0, 0))

    def test_corner_max(self):
        """x 1240..1355 không đủ 1 ô → i = 11 (ngoài lưới 11 ô). y chia hết → j = 7."""
        i, j = xy_to_cell(X_MAX - 1, Y_MAX - 1, X_MIN, Y_MIN, CELL)
        self.assertEqual(i, 11)  # ngoài lưới (config.h: "x 1240..1355 khong du 1 o")
        self.assertEqual(j, 8)   # (1199+1000)/250 = 8.796 → ngoài lưới 8 ô


class TestCellClassification(unittest.TestCase):
    def test_usable_count(self):
        """70 ô dùng được (i 1..10, j 1..7) – config.h."""
        cnt = 0
        for i in range(CELLS_X):
            for j in range(CELLS_Y):
                if cell_usable(i, j, X_MIN, X_MAX, Y_MIN, Y_MAX, CELL, MARGIN, OBS):
                    cnt += 1
        self.assertEqual(cnt, 70)

    def test_plan_ok_count(self):
        """54 ô lập đường (i 1..9, j 1..6) – config.h."""
        cnt = 0
        for i in range(CELLS_X):
            for j in range(CELLS_Y):
                if cell_plan_ok(i, j, X_MIN, X_MAX, Y_MIN, Y_MAX, CELL, MARGIN, TURN, OBS):
                    cnt += 1
        self.assertEqual(cnt, 54)

    def test_no_turn_count(self):
        """16 ô cấm quay (cột i=10, hàng j=7 trừ giao) – config.h."""
        cnt = 0
        for i in range(CELLS_X):
            for j in range(CELLS_Y):
                u = cell_usable(i, j, X_MIN, X_MAX, Y_MIN, Y_MAX, CELL, MARGIN, OBS)
                t = cell_turn_ok(i, j, X_MIN, X_MAX, Y_MIN, Y_MAX, CELL, TURN, OBS)
                if u and not t:
                    cnt += 1
        self.assertEqual(cnt, 16)

    def test_classify_grid_shape(self):
        grid = classify_grid(CELLS_X, CELLS_Y, X_MIN, X_MAX, Y_MIN, Y_MAX, CELL, MARGIN, TURN, OBS)
        self.assertEqual(len(grid), CELLS_X)
        self.assertEqual(len(grid[0]), CELLS_Y)

    def test_blocked_edges(self):
        """Hàng 0 và cột 0 đều blocked."""
        grid = classify_grid(CELLS_X, CELLS_Y, X_MIN, X_MAX, Y_MIN, Y_MAX, CELL, MARGIN, TURN, OBS)
        for j in range(CELLS_Y):
            self.assertEqual(grid[0][j], "blocked")
        for i in range(CELLS_X):
            self.assertEqual(grid[i][0], "blocked")

    def test_plan_ok_range(self):
        """Ô (5,3) phải plan_ok (giữa vùng)."""
        grid = classify_grid(CELLS_X, CELLS_Y, X_MIN, X_MAX, Y_MIN, Y_MAX, CELL, MARGIN, TURN, OBS)
        self.assertEqual(grid[5][3], "plan_ok")

    def test_no_turn_i10(self):
        """Ô (10,4) = no_turn (cột i=10 cấm quay nhưng usable)."""
        grid = classify_grid(CELLS_X, CELLS_Y, X_MIN, X_MAX, Y_MIN, Y_MAX, CELL, MARGIN, TURN, OBS)
        self.assertEqual(grid[10][4], "no_turn")


if __name__ == "__main__":
    unittest.main()
