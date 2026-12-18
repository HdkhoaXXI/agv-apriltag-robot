// test_goto - lenh GOTO: mm -> o, tu choi dich / diem dau khong hop le, duong chi qua o lap duong duoc (54 o, ban do 2026-11-14),
// so voi planWavefront NGUYEN VAN (PLAN_AGV_NEW.md ban 5.13).
#include <unity.h>
#include <cstdlib>
#include "grid.h"
#include "path_plan.h"
#include "protocol.h"

void setUp() {}
void tearDown() {}

static Node out[FINAL_PATH_MAX];

static void checkPath(int n, int si, int sj, int gi, int gj) {
    TEST_ASSERT_TRUE(n >= 1);
    TEST_ASSERT_EQUAL_INT(si, out[0].x);
    TEST_ASSERT_EQUAL_INT(sj, out[0].y);
    TEST_ASSERT_EQUAL_INT(gi, out[n - 1].x);
    TEST_ASSERT_EQUAL_INT(gj, out[n - 1].y);
    for (int k = 0; k < n; k++) {
        TEST_ASSERT_TRUE(gridPlanOk(out[k].x, out[k].y));
        TEST_ASSERT_TRUE(gridTurnOk(out[k].x, out[k].y));        // moi node deu quay tai cho duoc
        if (k) TEST_ASSERT_EQUAL_INT(1, abs(out[k].x - out[k - 1].x) + abs(out[k].y - out[k - 1].y));   // 4 huong
    }
    TEST_ASSERT_EQUAL_INT(abs(gi - si) + abs(gj - sj) <= n - 1 ? 1 : 0, 1);
}

static void test_goto_basic() {
    int n, idx, gi, gj;
    // tu goc (0, 0) = o (6, 4) toi (600, 600) = o (8, 6)
    TEST_ASSERT_TRUE(planGoto(0, 0, 600, 600, out, FINAL_PATH_MAX, n, idx, gi, gj) == GotoResult::OK);
    TEST_ASSERT_EQUAL_INT(8, gi);
    TEST_ASSERT_EQUAL_INT(6, gj);
    TEST_ASSERT_EQUAL_INT(5, n);                                  // 4 buoc Manhattan + o dau
    TEST_ASSERT_EQUAL_INT(1, idx);
    checkPath(n, 6, 4, 8, 6);
    // dich trong cung o: 1 node, di vao tam o (startIdx = 0)
    TEST_ASSERT_TRUE(planGoto(0, 0, 200, 240, out, FINAL_PATH_MAX, n, idx, gi, gj) == GotoResult::OK);
    TEST_ASSERT_EQUAL_INT(1, n);
    TEST_ASSERT_EQUAL_INT(0, idx);
    TEST_ASSERT_EQUAL_INT(6, out[0].x);
    TEST_ASSERT_EQUAL_INT(4, out[0].y);
    // toa do am: (-11, -1) thuoc o (5, 3) (bien o 5|6 o x = -10 mm)
    TEST_ASSERT_TRUE(planGoto(0, 0, -11, -1, out, FINAL_PATH_MAX, n, idx, gi, gj) == GotoResult::OK);
    TEST_ASSERT_EQUAL_INT(5, gi);
    TEST_ASSERT_EQUAL_INT(3, gj);
    checkPath(n, 6, 4, 5, 3);
}

static void test_goto_rejects() {
    int n, idx, gi, gj;
    // dich: ngoai bien, sat bien, o cam quay
    TEST_ASSERT_TRUE(planGoto(0, 0, 1400, 0, out, FINAL_PATH_MAX, n, idx, gi, gj) == GotoResult::BAD_GOAL);
    TEST_ASSERT_TRUE(planGoto(0, 0, 1300, 0, out, FINAL_PATH_MAX, n, idx, gi, gj) == GotoResult::BAD_GOAL);   // x 1240..1355: khong co o
    TEST_ASSERT_TRUE(planGoto(0, 0, 1115, 0, out, FINAL_PATH_MAX, n, idx, gi, gj) == GotoResult::BAD_GOAL);   // cot i = 10: cam quay
    TEST_ASSERT_TRUE(planGoto(0, 0, 865, 0, out, FINAL_PATH_MAX, n, idx, gi, gj) == GotoResult::OK);          // cot i = 9: xa nhat ve +x
    TEST_ASSERT_TRUE(planGoto(0, 0, 0, 875, out, FINAL_PATH_MAX, n, idx, gi, gj) == GotoResult::BAD_GOAL);    // hang j = 7: cam quay
    TEST_ASSERT_TRUE(planGoto(0, 0, 0, 625, out, FINAL_PATH_MAX, n, idx, gi, gj) == GotoResult::OK);          // hang j = 6: xa nhat ve +y
    TEST_ASSERT_TRUE(planGoto(0, 0, 0, -625, out, FINAL_PATH_MAX, n, idx, gi, gj) == GotoResult::OK);         // hang j = 1: xa nhat ve -y
    TEST_ASSERT_TRUE(planGoto(0, 0, 0, 1100, out, FINAL_PATH_MAX, n, idx, gi, gj) == GotoResult::BAD_GOAL);   // ngoai bien tam +y
    TEST_ASSERT_TRUE(planGoto(0, 0, 0, -900, out, FINAL_PATH_MAX, n, idx, gi, gj) == GotoResult::BAD_GOAL);   // j = 0 sat bien tam -y
    TEST_ASSERT_TRUE(planGoto(0, 0, -1400, 0, out, FINAL_PATH_MAX, n, idx, gi, gj) == GotoResult::BAD_GOAL);  // i = 0 sat tuong sau
    TEST_ASSERT_EQUAL_INT(0, n);
    // diem dau: xe dang o o khong lap duong duoc / ngoai luoi
    TEST_ASSERT_TRUE(planGoto(1115, 0, 0, 0, out, FINAL_PATH_MAX, n, idx, gi, gj) == GotoResult::BAD_START);
    TEST_ASSERT_TRUE(planGoto(1300, 0, 0, 0, out, FINAL_PATH_MAX, n, idx, gi, gj) == GotoResult::BAD_START);
    TEST_ASSERT_TRUE(planGoto(0, 875, 0, 0, out, FINAL_PATH_MAX, n, idx, gi, gj) == GotoResult::BAD_START);
    // bo dem nho
    TEST_ASSERT_TRUE(planGoto(0, 0, 600, 600, out, 3, n, idx, gi, gj) == GotoResult::FULL);
}

// Moi cap (o dau, o dich) trong 54 o: co duong, dung do dai planWavefront nguyen van, khong qua o bi chan.
static void test_goto_all_pairs_match_wavefront() {
    static Node ref[MAX_GRID * MAX_GRID];
    int cells = 0, pairs = 0;
    for (int si = 0; si < MAX_GRID; si++)
        for (int sj = 0; sj < MAX_GRID; sj++) {
            if (!gridPlanOk(si, sj)) continue;
            cells++;
            for (int gi0 = 0; gi0 < MAX_GRID; gi0++)
                for (int gj0 = 0; gj0 < MAX_GRID; gj0++) {
                    if (!gridPlanOk(gi0, gj0)) continue;
                    long sx, sy, gx, gy;
                    gridCenterMm(si, sj, sx, sy);
                    gridCenterMm(gi0, gj0, gx, gy);
                    int n, idx, gi, gj;
                    // xe lech tam o 100 mm, dich lech tam o -100 mm: van dung o
                    TEST_ASSERT_TRUE(planGoto(sx + 100, sy - 100, gx - 100, gy + 100, out, FINAL_PATH_MAX, n, idx, gi, gj) == GotoResult::OK);
                    TEST_ASSERT_EQUAL_INT(gi0, gi);
                    TEST_ASSERT_EQUAL_INT(gj0, gj);
                    checkPath(n, si, sj, gi0, gj0);
                    TEST_ASSERT_EQUAL_INT(n > 1 ? 1 : 0, idx);
                    int rn = 0;                                       // golden: planWavefront nguyen van, cung ban do
                    TEST_ASSERT_TRUE(planWavefront(si, sj, gi0, gj0, ref, rn, MAX_GRID, MAX_GRID));
                    TEST_ASSERT_EQUAL_INT(rn, n);
                    for (int k = 0; k < n; k++) {
                        TEST_ASSERT_EQUAL_INT(ref[k].x, out[k].x);
                        TEST_ASSERT_EQUAL_INT(ref[k].y, out[k].y);
                    }
                    pairs++;
                }
        }
    TEST_ASSERT_EQUAL_INT(54, cells);
    TEST_ASSERT_EQUAL_INT(54 * 54, pairs);
    clearObstacles();
}

// Cheo ca vung (khong vat can): tu (1, 6) toi (9, 1) = 8 + 5 buoc, khong bao gio vao cot i = 10 / hang j = 7 (cam quay).
static void test_goto_corners() {
    long sx, sy, gx, gy;
    gridCenterMm(1, 6, sx, sy);
    gridCenterMm(9, 1, gx, gy);
    int n, idx, gi, gj;
    TEST_ASSERT_TRUE(planGoto(sx, sy, gx, gy, out, FINAL_PATH_MAX, n, idx, gi, gj) == GotoResult::OK);
    checkPath(n, 1, 6, 9, 1);
    TEST_ASSERT_EQUAL_INT(14, n);                                 // 8 + 5 buoc + o dau
    for (int k = 0; k < n; k++) TEST_ASSERT_FALSE(out[k].x >= 10 || out[k].y >= 7 || out[k].x < 1 || out[k].y < 1);
}

static void test_goto_frame() {
    using namespace proto;
    char a[] = "$GOTO,12,600,-250";
    Frame f;
    TEST_ASSERT_TRUE(parseLine(a, sizeof(a) - 1, f, true) == Status::OK);
    uint16_t seq = 0;
    const CmdSpec* spec = nullptr;
    TEST_ASSERT_TRUE(checkCommand(f, seq, spec) == Nak::NONE);
    TEST_ASSERT_EQUAL_UINT16(12, seq);
    TEST_ASSERT_EQUAL_STRING("GOTO", spec->name);
    char b[] = "$GOTO,12,600";
    TEST_ASSERT_TRUE(parseLine(b, sizeof(b) - 1, f, true) == Status::OK);
    TEST_ASSERT_TRUE(checkCommand(f, seq, spec) == Nak::FMT);
    char c[] = "$GOTO,12,6.5,0";
    TEST_ASSERT_TRUE(parseLine(c, sizeof(c) - 1, f, true) == Status::OK);
    TEST_ASSERT_TRUE(checkCommand(f, seq, spec) == Nak::FMT);
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_goto_basic);
    RUN_TEST(test_goto_rejects);
    RUN_TEST(test_goto_all_pairs_match_wavefront);
    RUN_TEST(test_goto_corners);
    RUN_TEST(test_goto_frame);
    return UNITY_END();
}
