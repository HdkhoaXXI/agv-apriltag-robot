"""Quy đổi toạ độ ↔ ô lưới và phân loại ô. Thuần Python, không phụ thuộc Flask."""
from __future__ import annotations
import math
from typing import List, Tuple, Optional

Rect = Tuple[int, int, int, int]  # x0, y0, x1, y1 (mm)


def xy_to_cell(x_mm: float, y_mm: float, x_min_mm: int, y_min_mm: int, cell_mm: int) -> Tuple[int, int]:
    i = int(math.floor((x_mm - x_min_mm) / cell_mm))
    j = int(math.floor((y_mm - y_min_mm) / cell_mm))
    return i, j


def cell_center(i: int, j: int, x_min_mm: int, y_min_mm: int, cell_mm: int) -> Tuple[float, float]:
    x = x_min_mm + i * cell_mm + cell_mm / 2.0
    y = y_min_mm + j * cell_mm + cell_mm / 2.0
    return x, y


def _point_in_rect_grown(x: float, y: float, r: Rect, grow: int) -> bool:
    return x > r[0] - grow and x < r[2] + grow and y > r[1] - grow and y < r[3] + grow


def _clear_ok(x: float, y: float, clear: int,
              x_min: int, x_max: int, y_min: int, y_max: int,
              obstacles: List[Rect]) -> bool:
    if x > x_max - clear or x < x_min + clear:
        return False
    if y > y_max - clear or y < y_min + clear:
        return False
    for obs in obstacles:
        if _point_in_rect_grown(x, y, obs, clear):
            return False
    return True


def cell_usable(i: int, j: int,
                x_min: int, x_max: int, y_min: int, y_max: int,
                cell_mm: int, margin_mm: int,
                obstacles: List[Rect]) -> bool:
    cx, cy = cell_center(i, j, x_min, y_min, cell_mm)
    return _clear_ok(cx, cy, margin_mm, x_min, x_max, y_min, y_max, obstacles)


def cell_turn_ok(i: int, j: int,
                 x_min: int, x_max: int, y_min: int, y_max: int,
                 cell_mm: int, turn_clear_mm: int,
                 obstacles: List[Rect]) -> bool:
    cx, cy = cell_center(i, j, x_min, y_min, cell_mm)
    return _clear_ok(cx, cy, turn_clear_mm, x_min, x_max, y_min, y_max, obstacles)


def cell_plan_ok(i: int, j: int,
                 x_min: int, x_max: int, y_min: int, y_max: int,
                 cell_mm: int, margin_mm: int, turn_clear_mm: int,
                 obstacles: List[Rect]) -> bool:
    return (cell_usable(i, j, x_min, x_max, y_min, y_max, cell_mm, margin_mm, obstacles) and
            cell_turn_ok(i, j, x_min, x_max, y_min, y_max, cell_mm, turn_clear_mm, obstacles))


def classify_grid(cells_x: int, cells_y: int,
                  x_min: int, x_max: int, y_min: int, y_max: int,
                  cell_mm: int, margin_mm: int, turn_clear_mm: int,
                  obstacles: List[Rect]) -> List[List[str]]:
    """Trả về grid[i][j] với giá trị: 'blocked', 'usable', 'no_turn', 'plan_ok'."""
    grid = []
    for i in range(cells_x):
        col = []
        for j in range(cells_y):
            if not cell_usable(i, j, x_min, x_max, y_min, y_max, cell_mm, margin_mm, obstacles):
                col.append("blocked")
            elif not cell_turn_ok(i, j, x_min, x_max, y_min, y_max, cell_mm, turn_clear_mm, obstacles):
                col.append("no_turn")
            else:
                col.append("plan_ok")
        grid.append(col)
    return grid
