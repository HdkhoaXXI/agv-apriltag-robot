// test_bigroom - luoi lon (ban 1.7.0): planBlockMap() chan DUNG cac o ma gridPlanOkIn() tu choi, lap duong o canh
// toi da khong tran, planBench() chay duoc.
#include <unity.h>
#include <random>
#include "grid.h"
#include "path_plan.h"
#include "expect_core.h"

void setUp() {}
void tearDown() {}

static std::mt19937 rng(20261214);
static int rnd(int lo, int hi) { return std::uniform_int_distribution<int>(lo, hi)(rng); }

static void test_chan_o_giong_tung_o() {
    static MapRect r[MAP_OBST_MAX];
    int tongLap = 0;
    for (int c = 0; c < 600; c++) {
        MapDef m{-rnd(350, 3000), 0, -rnd(350, 3000), 0, r, rnd(0, 6)};
        m.x1 = m.x0 + GRID_CELL_MM * rnd(3, MAX_GRID) + rnd(0, GRID_CELL_MM - 1);
        if (m.x1 > m.x0 + GRID_CELL_MM * MAX_GRID) m.x1 = m.x0 + GRID_CELL_MM * MAX_GRID;
        m.y1 = m.y0 + GRID_CELL_MM * rnd(3, MAX_GRID);
        for (int k = 0; k < m.n; k++) {
            int x = m.x0 + rnd(-800, m.x1 - m.x0 + 400), y = m.y0 + rnd(-800, m.y1 - m.y0 + 400);
            if (c % 2) { x = m.x0 + GRID_CELL_MM * rnd(-2, 10) + rnd(-1, 1) * 25; y = m.y0 + GRID_CELL_MM * rnd(-2, 10); }
            r[k] = MapRect{x, y, x + rnd(1, 1500), y + rnd(1, 1500)};
        }
        clearObstacles();
        planBlockMap(m);
        for (int i = 0; i < MAX_GRID; i++)
            for (int j = 0; j < MAX_GRID; j++) {
                const bool lap = gridPlanOkIn(m, i, j);
                tongLap += lap;
                if (obstacleMap[i][j] != (lap ? 0 : 1)) {
                    char msg[96];
                    snprintf(msg, sizeof(msg), "ca %d o (%d;%d): gridPlanOk %d, obstacleMap %d", c, i, j, (int)lap,
                             obstacleMap[i][j]);
                    TEST_FAIL_MESSAGE(msg);
                }
            }
    }
    TEST_ASSERT_TRUE_MESSAGE(tongLap > 10000, "cac ca phai co du o lap duong duoc");
    clearObstacles();
}

static void test_phong_canh_toi_da() {
    const int canh = MAX_GRID * GRID_CELL_MM;
    const MapDef m{-375, -375 + canh, -375, -375 + canh, nullptr, 0};
    clearObstacles();
    planBlockMap(m);
    static Node out[FINAL_PATH_MAX];
    Node pts[2] = {{1, 1}, {MAX_GRID - 2, MAX_GRID - 2}};
    int len = 0, idx = 0, fail = 0;
    TEST_ASSERT_TRUE(planBuild(pts, 2, out, FINAL_PATH_MAX, len, idx, fail) == PlanResult::OK);
    TEST_ASSERT_EQUAL_INT(2 * (MAX_GRID - 3) + 1, len);
    TEST_ASSERT_EQUAL_INT(MAX_GRID - 2, out[len - 1].x);
    long x, y;
    gridCenterMmIn(m, MAX_GRID - 1, MAX_GRID - 1, x, y);
    TEST_ASSERT_EQUAL_INT(-375 + canh - GRID_CELL_MM / 2, (int)x);
    static_assert(MAX_GRID - 1 <= 127, "diem nofix luu chi so o bang int8_t");
    TEST_ASSERT_TRUE(expectPtOk(MAX_GRID - 1, MAX_GRID - 1));
    TEST_ASSERT_FALSE(expectPtOk(MAX_GRID, 0));
    clearObstacles();
}

// Duong dai hon FINAL_PATH_MAX (me cung zic-zac) -> FULL, khong ghi tran.
static void test_me_cung_dai() {
    clearObstacles();
    for (int i = 1; i < MAX_GRID; i += 2)
        for (int j = 0; j < MAX_GRID; j++)
            if (j != ((i / 2) % 2 ? 0 : MAX_GRID - 1)) addObstacle(i, j);
    static Node out[FINAL_PATH_MAX];
    Node pts[2] = {{0, 0}, {MAX_GRID - 2, 0}};
    int len = 0, idx = 0, fail = 0;
    TEST_ASSERT_TRUE(planBuild(pts, 2, out, FINAL_PATH_MAX, len, idx, fail) == PlanResult::FULL);
    TEST_ASSERT_EQUAL_INT(0, len);
    clearObstacles();
}

static uint32_t s_us = 0;
static uint32_t dongHo() { return s_us += 7; }

static void test_plan_bench() {
    const PlanBench b = planBench(dongHo);
    TEST_ASSERT_EQUAL_INT(MAP_OBST_MAX, b.obstN);
    TEST_ASSERT_EQUAL_INT(2 * (MAX_GRID - 3) + 1, b.pathLen);
    TEST_ASSERT_EQUAL_UINT32(7, b.blockUs);
    TEST_ASSERT_EQUAL_UINT32(7, b.waveUs);
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_chan_o_giong_tung_o);
    RUN_TEST(test_phong_canh_toi_da);
    RUN_TEST(test_me_cung_dai);
    RUN_TEST(test_plan_bench);
    return UNITY_END();
}
