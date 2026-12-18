// grid.h - doi toa do ban do <-> chi so o (PLAN_AGV_NEW.md muc 2.4). Thuan C++, test: test/test_grid.
// Goc (0, 0) = diem xuat phat. i = floor((x - MAP_X_MIN) / 0,25) = floor((x + 1510) / 250),
// j = floor((y - MAP_Y_MIN) / 0,25) = floor((y + 1000) / 250) -> goc thuoc o (6, 4), tam o (115, 125) mm.
// O nam tron trong bien: 0 <= i < MAP_CELLS_X (11), 0 <= j < MAP_CELLS_Y (8).
// Tinh bang so nguyen mm de khong loi lam tron float o bien o.
#pragma once
#include "config.h"
#include "map_bounds.h"

// Cac ham *In(m, ...) nhan ban do tham so (`planbench`); ban thuong dung kMap.
// O nam tron trong tuong (chua xet vat can).
inline bool gridInWallsIn(const MapDef& m, int i, int j) {
    return i >= 0 && i < (m.x1 - m.x0) / GRID_CELL_MM && j >= 0 && j < (m.y1 - m.y0) / GRID_CELL_MM;
}
inline bool gridInWalls(int i, int j) { return gridInWallsIn(kMap, i, j); }

// O (i, j) giao (phan trong) voi mot vat can da noi le MAP_MARGIN_MM.
inline bool gridHitsObstacleIn(const MapDef& m, int i, int j) {
    long cx0 = m.x0 + (long)i * GRID_CELL_MM, cy0 = m.y0 + (long)j * GRID_CELL_MM;
    long cx1 = cx0 + GRID_CELL_MM, cy1 = cy0 + GRID_CELL_MM;
    for (int k = 0; k < m.n; k++) {
        const MapRect& r = m.obst[k];
        if (cx0 < r.x1 + MAP_MARGIN_MM && cx1 > r.x0 - MAP_MARGIN_MM && cy0 < r.y1 + MAP_MARGIN_MM &&
            cy1 > r.y0 - MAP_MARGIN_MM)
            return true;
    }
    return false;
}
inline bool gridHitsObstacle(int i, int j) { return gridHitsObstacleIn(kMap, i, j); }

// Tam o (mm): xc = x_min + (i + 0,5) * 250
inline void gridCenterMmIn(const MapDef& m, int i, int j, long& xMm, long& yMm) {
    xMm = m.x0 + (long)i * GRID_CELL_MM + GRID_CELL_MM / 2;
    yMm = m.y0 + (long)j * GRID_CELL_MM + GRID_CELL_MM / 2;
}
inline void gridCenterMm(int i, int j, long& xMm, long& yMm) { gridCenterMmIn(kMap, i, j, xMm, yMm); }

// O dung duoc (follower duoc di toi TAM o): trong tuong, khong giao vat can da noi le MAP_MARGIN_MM, va tam o cach
// CA 4 tuong >= MAP_MARGIN_MM (mapBoundsWhy - cung dieu kien safetyMapBoundsOk() dung de dung xe).
// O khac trong mang MAX_GRID x MAX_GRID la chuong ngai (planBlockOutsideMap()).
inline bool gridUsableIn(const MapDef& m, int i, int j) {
    if (!gridInWallsIn(m, i, j) || gridHitsObstacleIn(m, i, j)) return false;
    long x, y;
    gridCenterMmIn(m, i, j, x, y);
    return mapClearWhyIn(m, (float)x, (float)y, MAP_MARGIN_MM) == nullptr;
}
inline bool gridUsable(int i, int j) { return gridUsableIn(kMap, i, j); }

// O duoc QUAY TAI CHO o tam: dung duoc va tam cach tuong / vat can >= MAP_TURN_CLEAR_MM (mapTurnWhy).
// O gridUsable() ma !gridTurnOk(): chi duoc di thang qua (khong la diem dau, diem re, diem dich can doi huong).
inline bool gridTurnOkIn(const MapDef& m, int i, int j) {
    if (!gridUsableIn(m, i, j)) return false;
    long x, y;
    gridCenterMmIn(m, i, j, x, y);
    return mapClearWhyIn(m, (float)x, (float)y, MAP_TURN_CLEAR_MM) == nullptr;
}
inline bool gridTurnOk(int i, int j) { return gridTurnOkIn(kMap, i, j); }

// O duoc dung khi LAP DUONG (planBlockOutsideMap, GOTO). Nguoi dung chot 2026-11-13: chan luon o cam quay.
// Ban do 2026-11-14: 70 o dung duoc, 16 o cam quay (cot i = 10, hang j = 7) -> 54 o (= gridTurnOk), moi node deu
// quay tai cho duoc; dich xa nhat ve +x la tam x = 865 mm (i = 9), ve +y tam y = 625 mm (j = 6).
// TODO (phuong an giu 70 o): lap duong tren gridUsable(), sau planWavefront tu choi duong co diem dau / diem re /
// diem dich roi vao o !gridTurnOk() (di duoc toi cot i = 10 nhung them buoc kiem tra sau wavefront).
inline bool gridPlanOkIn(const MapDef& m, int i, int j) { return gridTurnOkIn(m, i, j); }
inline bool gridPlanOk(int i, int j) { return gridPlanOkIn(kMap, i, j); }

// Toa do mm -> chi so o. Tra ve false neu ngoai vung co o (vd x = 1240..1355 khong du 1 o -> tu choi).
// Khong xet vat can - xem gridUsable().
inline bool gridFromMm(long xMm, long yMm, int& i, int& j) {
    if (xMm < MAP_X_MIN_MM || xMm >= MAP_X_MIN_MM + (long)MAP_CELLS_X * GRID_CELL_MM) return false;
    if (yMm < MAP_Y_MIN_MM || yMm >= MAP_Y_MIN_MM + (long)MAP_CELLS_Y * GRID_CELL_MM) return false;
    i = (int)((xMm - MAP_X_MIN_MM) / GRID_CELL_MM);   // tu so >= 0 -> chia nguyen = floor
    j = (int)((yMm - MAP_Y_MIN_MM) / GRID_CELL_MM);
    return true;
}

// Chi so hop le cua mang MAX_GRID x MAX_GRID (khong co nghia la o dung duoc - xem gridUsable).
inline bool gridInRange(int i, int j) {
    return i >= 0 && i < MAX_GRID && j >= 0 && j < MAX_GRID;
}
