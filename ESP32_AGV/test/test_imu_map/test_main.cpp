// test_imu_map - kiem tra hang so cua 2 file bo (PLAN_AGV_NEW.md 1.3, 1.4, 4.5):
//  - ma tran truc MPU: moi hang dung 1 phan tu +-1, la hoan vi, dinh thuc = +1 (he tay phai);
//  - BOARD_SAFE_LOW_PINS chua du 4 chan motor (+ coi o xe moi; ESP-GPIO23 KHONG o day - INPUT, 2026-11-14);
//  - timer MCPWM 2 banh khac nhau;
//  - chieu encoder da chot cua tung bo (ENC_x_INVERT).
#include <unity.h>
#include "board_view.h"

void setUp() {}
void tearDown() {}

static int det(const BoardView& v) {
    int m[3][3] = {{0}};
    for (int r = 0; r < 3; r++) m[r][v.src[r]] = v.sign[r];
    return m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
         - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
         + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]);
}

static void checkAxes(const BoardView& v) {
    int used[3] = {0, 0, 0};
    for (int r = 0; r < 3; r++) {
        TEST_ASSERT_TRUE(v.src[r] >= 0 && v.src[r] <= 2);
        TEST_ASSERT_TRUE(v.sign[r] == 1 || v.sign[r] == -1);
        used[v.src[r]]++;
    }
    for (int k = 0; k < 3; k++) TEST_ASSERT_EQUAL_INT(1, used[k]);
    TEST_ASSERT_EQUAL_INT(1, det(v));
    TEST_ASSERT_EQUAL_INT(2, v.src[2]);    // z xe = z MPU (chip ngua len) -> yaw = +gz
    TEST_ASSERT_EQUAL_INT(1, v.sign[2]);
}

static bool inSafe(const BoardView& v, int pin) {
    for (int k = 0; k < v.nSafe; k++) if (v.safe[k] == pin) return true;
    return false;
}

static void checkSafePins(const BoardView& v) {
    for (int k = 0; k < 4; k++) TEST_ASSERT_TRUE(inSafe(v, v.motor[k]));
    TEST_ASSERT_TRUE(v.timerL != v.timerR);
}

static void test_board_old() {
    BoardView v = boardOldView();
    checkAxes(v);
    checkSafePins(v);
    TEST_ASSERT_EQUAL_INT(1, v.src[0]);    // x xe = +Y MPU (xe cu lap xoay 90 do)
    TEST_ASSERT_EQUAL_INT(0, v.src[1]);    // y xe = -X MPU
    TEST_ASSERT_EQUAL_INT(-1, v.sign[1]);
    TEST_ASSERT_EQUAL_INT(4, v.nSafe);
    // old_t03_encoder_bench 2026-11-12: ca 2 banh count tang khi tien -> khong dao
    TEST_ASSERT_EQUAL_INT(0, v.encInv[0]);
    TEST_ASSERT_EQUAL_INT(0, v.encInv[1]);
}

static void test_board_new() {
    BoardView v = boardNewView();
    checkAxes(v);
    checkSafePins(v);
    for (int r = 0; r < 3; r++) { TEST_ASSERT_EQUAL_INT(r, v.src[r]); TEST_ASSERT_EQUAL_INT(1, v.sign[r]); }
    TEST_ASSERT_TRUE(inSafe(v, v.buzzer));
    TEST_ASSERT_FALSE(inSafe(v, v.piCut));   // PI_PWR_CUT giu INPUT, khong lai LOW (2026-11-14)
    TEST_ASSERT_EQUAL_INT(23, v.piCut);
    TEST_ASSERT_EQUAL_INT(0, v.hasPiCut);  // da chot: tat
    TEST_ASSERT_EQUAL_INT(5, v.nSafe);
    // Khung moi 2026-12-20 (quay tay ve phia camera + t03): L count giam -> dao; R count tang -> khong dao
    TEST_ASSERT_EQUAL_INT(1, v.encInv[0]);
    TEST_ASSERT_EQUAL_INT(0, v.encInv[1]);
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_board_old);
    RUN_TEST(test_board_new);
    return UNITY_END();
}
