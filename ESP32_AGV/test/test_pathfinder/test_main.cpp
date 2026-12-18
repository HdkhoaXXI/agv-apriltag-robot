// test_pathfinder - so golden: planWavefront + ghep chang ban MOI vs ban CU (PLAN_AGV_NEW.md 4.5).
#include <unity.h>
#include <random>
#include <vector>
#include "pathfinder.h"
#include "path_plan.h"
#include "old_wrap.h"

static_assert(MAX_GRID >= OLD_TEST_GRID, "luoi moi phai phu het luoi test");
static constexpr int G = OLD_TEST_GRID;

void setUp() {}
void tearDown() {}

static std::mt19937 rng(20261111);
static int rnd(int lo, int hi) { return std::uniform_int_distribution<int>(lo, hi)(rng); }

// Chan moi o ngoai G x G: luoi moi MAX_GRID x MAX_GRID phai cho ket qua giong ma cu tren G x G.
static void blockBeyond() {
    for (int i = 0; i < MAX_GRID; i++)
        for (int j = 0; j < MAX_GRID; j++)
            if (i >= G || j >= G) addObstacle(i, j);
}
static void loadNew(const unsigned char* obst) {
    clearObstacles();
    blockBeyond();
    if (!obst) return;
    for (int i = 0; i < G; i++)
        for (int j = 0; j < G; j++)
            if (obst[i * G + j]) addObstacle(i, j);
}

// So 1 ca: tra ve true neu ket qua ban moi giong het ban cu.
static int g_noPath = 0, g_cases = 0;
static void compareOne(int sx, int sy, int gx, int gy, const unsigned char* obst) {
    static int oxy[2 * (G * G + 1)];
    static Node npath[G * G + 1];
    int olen = -1, nlen = -1;
    bool ook = oldPlanWavefront(sx, sy, gx, gy, obst, oxy, olen);
    loadNew(obst);
    bool nok = planWavefront(sx, sy, gx, gy, npath, nlen, MAX_GRID, MAX_GRID);
    char msg[96];
    snprintf(msg, sizeof(msg), "ca %d: (%d,%d)->(%d,%d)", g_cases, sx, sy, gx, gy);
    TEST_ASSERT_EQUAL_MESSAGE(ook, nok, msg);
    TEST_ASSERT_EQUAL_INT_MESSAGE(olen, nlen, msg);
    for (int k = 0; k < nlen; k++) {
        TEST_ASSERT_EQUAL_INT_MESSAGE(oxy[2 * k], npath[k].x, msg);
        TEST_ASSERT_EQUAL_INT_MESSAGE(oxy[2 * k + 1], npath[k].y, msg);
    }
    if (!ook) g_noPath++;
    g_cases++;
}

static void test_wavefront_random_vs_old() {
    unsigned char obst[G * G];
    for (int c = 0; c < 3000; c++) {
        int density = rnd(0, 45);   // % o vat can
        for (int k = 0; k < G * G; k++) obst[k] = (rnd(0, 99) < density) ? 1 : 0;
        int sx = rnd(0, G - 1), sy = rnd(0, G - 1);
        int gx = rnd(0, G - 1), gy = rnd(0, G - 1);
        if (c % 10 == 0) { gx = sx; gy = sy; }   // start == goal
        if (c % 7 == 0) { obst[sx * G + sy] = 0; obst[gx * G + gy] = 0; }
        compareOne(sx, sy, gx, gy, (c % 5 == 0) ? nullptr : obst);
    }
    TEST_ASSERT_TRUE_MESSAGE(g_noPath > 100, "phai co du ca khong co duong");
    char m[64]; snprintf(m, sizeof(m), "%d ca, %d ca khong co duong", g_cases, g_noPath);
    TEST_MESSAGE(m);
}

static void test_wavefront_edge_cases() {
    unsigned char obst[G * G] = {0};
    compareOne(0, 0, G - 1, G - 1, nullptr);             // goc -> goc
    compareOne(G - 1, G - 1, 0, 0, nullptr);
    compareOne(6, 6, 6, 6, nullptr);               // start == goal
    compareOne(6, 6, 0, G - 1, nullptr);              // tu o xuat phat (0,0) = o (6,6)
    for (int j = 0; j < G; j++) obst[5 * G + j] = 1;   // tuong kin x = 5
    compareOne(0, 0, G - 1, G - 1, obst);                // khong co duong
    obst[5 * G + 7] = 0;                    // mo 1 khe
    compareOne(0, 0, G - 1, G - 1, obst);
    obst[0] = 1;                                   // start la vat can
    compareOne(0, 0, G - 1, G - 1, obst);
    obst[0] = 0; obst[(G - 1) * G + G - 1] = 1;     // goal la vat can
    compareOne(0, 0, G - 1, G - 1, obst);
}

static void test_build_random_vs_old() {
    static int pts[2 * 12], oxy[2 * 50 * 400];
    static Node np[12], out[FINAL_PATH_MAX];
    clearObstacles();   // ban cu luon clearObstacles() truoc khi ghep
    blockBeyond();
    int checked = 0;
    for (int c = 0; c < 1500; c++) {
        int n = rnd(1, 6);
        for (int k = 0; k < n; k++) {
            pts[2 * k] = rnd(0, G - 1); pts[2 * k + 1] = rnd(0, G - 1);
            np[k] = {pts[2 * k], pts[2 * k + 1]};
            if (k > 0 && rnd(0, 9) == 0) { np[k] = np[k - 1]; pts[2 * k] = np[k].x; pts[2 * k + 1] = np[k].y; }
        }
        int olen = 0, oidx = 0, nlen = -1, nidx = -1, fail = 0;
        oldBuildFinalPath(pts, n, oxy, olen, oidx);
        clearObstacles();
        blockBeyond();
        PlanResult r = planBuild(np, n, out, FINAL_PATH_MAX, nlen, nidx, fail);
        if (olen > FINAL_PATH_MAX) {   // ban moi phai bao FULL thay vi tran
            TEST_ASSERT_TRUE(r == PlanResult::FULL);
            continue;
        }
        TEST_ASSERT_TRUE(r == PlanResult::OK);
        TEST_ASSERT_EQUAL_INT(olen, nlen);
        TEST_ASSERT_EQUAL_INT(oidx, nidx);
        TEST_ASSERT_EQUAL_INT(1, nidx);
        for (int k = 0; k < nlen; k++) {
            TEST_ASSERT_EQUAL_INT(oxy[2 * k], out[k].x);
            TEST_ASSERT_EQUAL_INT(oxy[2 * k + 1], out[k].y);
        }
        checked++;
    }
    TEST_ASSERT_TRUE(checked > 1000);
}

static void test_build_errors() {
    static Node out[FINAL_PATH_MAX];
    int len = -1, idx = -1, fail = -1;
    clearObstacles();
    Node bad[2] = {{0, 0}, {MAX_GRID, 3}};
    TEST_ASSERT_TRUE(planBuild(bad, 2, out, FINAL_PATH_MAX, len, idx, fail) == PlanResult::BADARG);
    TEST_ASSERT_EQUAL_INT(1, fail);
    TEST_ASSERT_EQUAL_INT(0, len);
    Node neg[2] = {{-1, 0}, {3, 3}};
    TEST_ASSERT_TRUE(planBuild(neg, 2, out, FINAL_PATH_MAX, len, idx, fail) == PlanResult::BADARG);
    TEST_ASSERT_EQUAL_INT(0, fail);

    // chang 2 bi chan: tuong kin quanh (11, 11)
    constexpr int C = MAX_GRID - 1;                  // goc xa
    addObstacle(C - 1, C); addObstacle(C, C - 1);
    Node pts[3] = {{0, 0}, {5, 5}, {C, C}};
    TEST_ASSERT_TRUE(planBuild(pts, 3, out, FINAL_PATH_MAX, len, idx, fail) == PlanResult::NOPATH);
    TEST_ASSERT_EQUAL_INT(1, fail);
    TEST_ASSERT_EQUAL_INT(0, len);
    clearObstacles();

    // khong du cho -> FULL, khong ghi tran
    Node far[2] = {{0, 0}, {C, C}};   // 2 x MAX_GRID - 1 node
    TEST_ASSERT_TRUE(planBuild(far, 2, out, 10, len, idx, fail) == PlanResult::FULL);
    TEST_ASSERT_EQUAL_INT(0, len);
    TEST_ASSERT_TRUE(planBuild(far, 2, out, 2 * MAX_GRID - 1, len, idx, fail) == PlanResult::OK);
    TEST_ASSERT_EQUAL_INT(2 * MAX_GRID - 1, len);
}

static void test_build_keeps_obstacles() {
    // Ban moi KHONG clearObstacles() trong planBuild (chuyen sang MAPCLR): ket qua = noi cac chang moi.
    static Node out[FINAL_PATH_MAX], seg[MAX_GRID * MAX_GRID];
    clearObstacles();
    for (int j = 0; j < 10; j++) addObstacle(6, j);
    Node pts[3] = {{0, 0}, {11, 0}, {11, 11}};
    int len = 0, idx = 0, fail = 0;
    TEST_ASSERT_TRUE(planBuild(pts, 3, out, FINAL_PATH_MAX, len, idx, fail) == PlanResult::OK);
    int exp = 0;
    for (int s = 0; s < 2; s++) {
        int sl = 0;
        TEST_ASSERT_TRUE(planWavefront(pts[s].x, pts[s].y, pts[s + 1].x, pts[s + 1].y, seg, sl, MAX_GRID, MAX_GRID));
        for (int k = 0; k < sl; k++, exp++) {
            TEST_ASSERT_EQUAL_INT(seg[k].x, out[exp].x);
            TEST_ASSERT_EQUAL_INT(seg[k].y, out[exp].y);
            TEST_ASSERT_TRUE(!(out[exp].x == 6 && out[exp].y < 10));   // khong di qua vat can
        }
    }
    TEST_ASSERT_EQUAL_INT(exp, len);
    clearObstacles();
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_wavefront_random_vs_old);
    RUN_TEST(test_wavefront_edge_cases);
    RUN_TEST(test_build_random_vs_old);
    RUN_TEST(test_build_errors);
    RUN_TEST(test_build_keeps_obstacles);
    return UNITY_END();
}
