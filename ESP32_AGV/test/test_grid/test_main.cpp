// test_grid - doi toa do <-> o luoi (PLAN_AGV_NEW.md 2.4, 4.5).
#include <unity.h>
#include "grid.h"
#include "map_bounds.h"
#include "path_plan.h"

void setUp() {}
void tearDown() {}

static void expectCell(long xMm, long yMm, int ei, int ej) {
    int i = -9, j = -9;
    TEST_ASSERT_TRUE(gridFromMm(xMm, yMm, i, j));
    TEST_ASSERT_EQUAL_INT(ei, i);
    TEST_ASSERT_EQUAL_INT(ej, j);
}

static void test_boundaries() {
    expectCell(0, 0, 6, 4);              // goc = diem xuat phat -> o (6, 4) (ban do 2026-11-14)
    expectCell(-11, -1, 5, 3);           // bien o 5|6 theo x o -10 mm
    expectCell(-10, 0, 6, 4);
    expectCell(-1510, -1000, 0, 0);      // goc sau-phai cua vung
    expectCell(-1261, -751, 0, 0);
    expectCell(-1260, -750, 1, 1);       // bien o 0|1 -> o 1
    expectCell(600, 600, 8, 6);
    expectCell(600, -600, 8, 1);
    expectCell(1239, 999, 10, 7);        // o cuoi: 11 x 8
    int i, j;
    TEST_ASSERT_FALSE(gridFromMm(1240, 0, i, j));    // x 1240 .. 1355 (tuong +x) khong du 1 o -> tu choi
    TEST_ASSERT_FALSE(gridFromMm(1355, 0, i, j));
    TEST_ASSERT_FALSE(gridFromMm(0, 1000, i, j));    // y >= 1000: o j = 8 vuot bien tam 1200 -> tu choi
    TEST_ASSERT_FALSE(gridFromMm(0, 1200, i, j));
    TEST_ASSERT_FALSE(gridFromMm(-1511, 0, i, j));
    TEST_ASSERT_FALSE(gridFromMm(0, -1001, i, j));
    TEST_ASSERT_EQUAL_INT(11, MAP_CELLS_X);
    TEST_ASSERT_EQUAL_INT(8, MAP_CELLS_Y);
    TEST_ASSERT_EQUAL_INT(-1510, MAP_X_MIN_MM);
    TEST_ASSERT_EQUAL_INT(1355, MAP_X_MAX_MM);
    TEST_ASSERT_EQUAL_INT(-1000, MAP_Y_MIN_MM);
    TEST_ASSERT_EQUAL_INT(1200, MAP_Y_MAX_MM);
    TEST_ASSERT_FALSE(MAP_Y_BOUND_IS_WALL);          // bien y = gioi han tam
}

static void test_all_cells_roundtrip() {
    for (int i = 0; i < MAP_CELLS_X; i++) {
        for (int j = 0; j < MAP_CELLS_Y; j++) {
            long x, y;
            gridCenterMm(i, j, x, y);
            int ri, rj;
            TEST_ASSERT_TRUE(gridFromMm(x, y, ri, rj));
            TEST_ASSERT_EQUAL_INT(i, ri);
            TEST_ASSERT_EQUAL_INT(j, rj);
        }
    }
    long x, y;
    gridCenterMm(6, 4, x, y);            // tam o xuat phat lech (+115, +125) mm so voi goc
    TEST_ASSERT_EQUAL_INT(115, x);
    TEST_ASSERT_EQUAL_INT(125, y);
    gridCenterMm(0, 0, x, y);
    TEST_ASSERT_EQUAL_INT(-1385, x);
    TEST_ASSERT_EQUAL_INT(-875, y);
    gridCenterMm(10, 7, x, y);
    TEST_ASSERT_EQUAL_INT(1115, x);
    TEST_ASSERT_EQUAL_INT(875, y);
    TEST_ASSERT_TRUE(gridInRange(0, MAX_GRID - 1));
    TEST_ASSERT_FALSE(gridInRange(MAX_GRID, 0));
    TEST_ASSERT_FALSE(gridInRange(0, -1));
    TEST_ASSERT_TRUE(gridInWalls(10, 7));
    TEST_ASSERT_FALSE(gridInWalls(11, 0));   // cot i = 11 (x 1240 .. 1490) vuot tuong x = 1355
    TEST_ASSERT_FALSE(gridInWalls(12, 0));
    TEST_ASSERT_FALSE(gridInWalls(0, 8));    // hang j = 8 (y 1000 .. 1250) vuot bien tam y = 1200
    TEST_ASSERT_FALSE(gridInWalls(-1, 0));
}

// Khong co vat can (2026-11-14). Le 0,2 m theo TAM o: tam x phai trong -1310..1155 (i 1..10),
// tam y trong -800..1000 (j 1..7) -> 10 x 7 = 70 o.
static void test_obstacle_cells() {
    TEST_ASSERT_EQUAL_INT(0, MAP_OBST_N);
    int usable = 0;
    for (int i = 0; i < MAX_GRID; i++)
        for (int j = 0; j < MAX_GRID; j++) {
            if (gridInWalls(i, j)) TEST_ASSERT_FALSE(gridHitsObstacle(i, j));
            bool exp = i >= 1 && i <= 10 && j >= 1 && j <= 7;
            TEST_ASSERT_EQUAL_INT(exp ? 1 : 0, gridUsable(i, j) ? 1 : 0);
            usable += exp ? 1 : 0;
            if (gridUsable(i, j)) {              // tam moi o dung duoc phai qua duoc kiem tra bien cua safety
                long x, y;
                gridCenterMm(i, j, x, y);
                TEST_ASSERT_NULL(mapBoundsWhy((float)x, (float)y));
            }
        }
    TEST_ASSERT_EQUAL_INT(70, usable);
    TEST_ASSERT_TRUE(gridUsable(6, 4));      // o xuat phat
    TEST_ASSERT_FALSE(gridUsable(0, 4));     // tam x -1385: cach tuong sau 125 < 200
    TEST_ASSERT_TRUE(gridUsable(1, 4));      // tam x -1135: cach 375
    TEST_ASSERT_FALSE(gridUsable(6, 0));     // tam y -875: cach bien tam -1000 125 < 200
    TEST_ASSERT_TRUE(gridUsable(6, 1));
    TEST_ASSERT_TRUE(gridUsable(10, 4));     // tam x 1115: cach tuong truoc (1355) 240 >= 200
    TEST_ASSERT_FALSE(gridUsable(11, 4));    // ngoai tuong x = 1355
    TEST_ASSERT_TRUE(gridUsable(4, 7));      // tam y 875: cach bien tam 1200 325 >= 200
    TEST_ASSERT_FALSE(gridUsable(4, 8));     // ngoai bien tam
}

// O duoc quay tai cho (tam cach bien >= 0,35 m): tam x -1160..1005 (i 1..9), tam y -650..850 (j 1..6) -> 9 x 6 = 54.
// 16 o cam quay: cot i = 10 (j 1..7) va hang j = 7 (i 1..9).
static void test_turn_cells() {
    int turn = 0;
    for (int i = 0; i < MAX_GRID; i++)
        for (int j = 0; j < MAX_GRID; j++) {
            bool exp = gridUsable(i, j) && i <= 9 && j <= 6;
            TEST_ASSERT_EQUAL_INT(exp ? 1 : 0, gridTurnOk(i, j) ? 1 : 0);
            turn += exp ? 1 : 0;
        }
    TEST_ASSERT_EQUAL_INT(54, turn);
    TEST_ASSERT_TRUE(gridTurnOk(6, 4));      // o xuat phat
    TEST_ASSERT_TRUE(gridTurnOk(1, 4));      // tam x -1135: cach tuong sau 375
    TEST_ASSERT_TRUE(gridTurnOk(9, 4));      // tam x 865: cach tuong truoc 490
    TEST_ASSERT_FALSE(gridTurnOk(10, 4));    // di qua duoc, khong quay (cach tuong truoc 240)
    TEST_ASSERT_TRUE(gridTurnOk(4, 1));      // tam y -625: cach bien tam 375
    TEST_ASSERT_TRUE(gridTurnOk(4, 6));      // tam y 625: cach bien tam 575
    TEST_ASSERT_FALSE(gridTurnOk(4, 7));     // tam y 875: cach bien tam 325 < 350
}

// Lap duong chi tren o gridPlanOk() (= 54 o duoc quay, nguoi dung chot 2026-11-13): chuong ngai = MAX_GRID^2 - 54 o.
static void test_outside_cells_blocked() {
    clearObstacles();
    planBlockOutsideMap();
    int blocked = 0;
    for (int i = 0; i < MAX_GRID; i++)
        for (int j = 0; j < MAX_GRID; j++) {
            TEST_ASSERT_EQUAL_INT(gridPlanOk(i, j) ? 0 : 1, obstacleMap[i][j]);
            TEST_ASSERT_EQUAL_INT(gridTurnOk(i, j) ? 1 : 0, gridPlanOk(i, j) ? 1 : 0);
            blocked += obstacleMap[i][j];
        }
    TEST_ASSERT_EQUAL_INT(MAX_GRID * MAX_GRID - 54, blocked);
    Node pts[3] = {{6, 4}, {1, 1}, {9, 6}};    // xuat phat -> goc sau-phai -> goc truoc-trai
    static Node out[FINAL_PATH_MAX];
    int n = 0, idx = 0, fail = 0;
    TEST_ASSERT_TRUE(planBuild(pts, 3, out, FINAL_PATH_MAX, n, idx, fail) == PlanResult::OK);
    for (int k = 0; k < n; k++) TEST_ASSERT_TRUE(gridPlanOk(out[k].x, out[k].y));
    Node edge[2] = {{1, 6}, {9, 1}};           // cheo ca vung (moi node phai la o lap duong duoc)
    TEST_ASSERT_TRUE(planBuild(edge, 2, out, FINAL_PATH_MAX, n, idx, fail) == PlanResult::OK);
    for (int k = 0; k < n; k++) TEST_ASSERT_TRUE(gridPlanOk(out[k].x, out[k].y));
    // planWavefront (nguyen van) KHONG tu choi dich la vat can -> noi nhan diem phai kiem tra gridPlanOk truoc.
    clearObstacles();
}

static void test_map_bounds() {
    TEST_ASSERT_NULL(mapBoundsWhy(0, 0));            // diem xuat phat
    // bien: le 0,2 m ca 4 phia (bien y tam xu ly nhu tuong)
    TEST_ASSERT_NULL(mapBoundsWhy(1155, 0));         // tuong +x 1355
    TEST_ASSERT_NOT_NULL(mapBoundsWhy(1156, 0));
    TEST_ASSERT_NULL(mapBoundsWhy(-1310, 0));        // tuong -x -1510
    TEST_ASSERT_NOT_NULL(mapBoundsWhy(-1311, 0));
    TEST_ASSERT_NULL(mapBoundsWhy(-300, 1000));      // bien tam +y 1200
    TEST_ASSERT_NOT_NULL(mapBoundsWhy(-300, 1001));
    TEST_ASSERT_NULL(mapBoundsWhy(0, -800));         // bien tam -y -1000
    TEST_ASSERT_NOT_NULL(mapBoundsWhy(0, -801));
    // khong con vat can: diem trong vung cu cua VC1 / VC2 deu tu do
    TEST_ASSERT_NULL(mapBoundsWhy(-1000, -700));
    TEST_ASSERT_NULL(mapBoundsWhy(500, 950));
    // turn: cach bien >= 0,35 m
    TEST_ASSERT_NULL(mapTurnWhy(0, 0));              // quay duoc ngay tai diem xuat phat
    TEST_ASSERT_NULL(mapTurnWhy(1005, 0));
    TEST_ASSERT_NOT_NULL(mapTurnWhy(1006, 0));
    TEST_ASSERT_NULL(mapTurnWhy(-1160, 0));
    TEST_ASSERT_NOT_NULL(mapTurnWhy(-1161, 0));
    TEST_ASSERT_NULL(mapTurnWhy(-300, 850));
    TEST_ASSERT_NOT_NULL(mapTurnWhy(-300, 851));
    TEST_ASSERT_NULL(mapTurnWhy(0, -650));
    TEST_ASSERT_NOT_NULL(mapTurnWhy(0, -651));
    // 4 goc sq 600 (ccw va cw) deu trong vung trong va quay duoc
    const float sq[6][2] = {{600, 0}, {600, 600}, {0, 600}, {600, -600}, {0, -600}, {0, 0}};
    for (auto& c : sq) {
        TEST_ASSERT_NULL(mapBoundsWhy(c[0], c[1]));
        TEST_ASSERT_NULL(mapTurnWhy(c[0], c[1]));
    }
    // chua co odometry: quang duong 1 lenh (xe o goc huong +x)
    TEST_ASSERT_NULL(mapMoveWhy(500));
    TEST_ASSERT_NULL(mapMoveWhy(1155));
    TEST_ASSERT_NOT_NULL(mapMoveWhy(1156));
    TEST_ASSERT_NULL(mapMoveWhy(-100));
    TEST_ASSERT_NOT_NULL(mapMoveWhy(-101));
    TEST_ASSERT_EQUAL_INT(1155, MAP_NOODOM_FWD_MAX_MM);
    TEST_ASSERT_EQUAL_INT(5700, (int)MAP_NOODOM_RUN_MS);
    TEST_ASSERT_EQUAL_INT(200, MAP_MARGIN_MM);
    TEST_ASSERT_EQUAL_FLOAT(0.2f, MAP_MARGIN_M);
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_boundaries);
    RUN_TEST(test_all_cells_roundtrip);
    RUN_TEST(test_obstacle_cells);
    RUN_TEST(test_turn_cells);
    RUN_TEST(test_outside_cells_blocked);
    RUN_TEST(test_map_bounds);
    return UNITY_END();
}
