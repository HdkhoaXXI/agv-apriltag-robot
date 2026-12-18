// test_turnfix - hai viec mo cua buoc 6 / 7 xe moi (FINALFIX muc 3, 2026-11-28).
//
// D-7 `turn 360` THIEU ~20 do. Nguyen nhan (bang chung so, khong phai suy dien):
//   t06 ket thuc lenh `turn <do>` khi CUNG TRUNG BINH 2 banh (encoder) du moveWheelDistMm(true, do, B_dung)
//   -> goc THAT = do x B_dung / B_hieu_dung. Firmware nap tren xe luc do 2026-11-16 co WHEEL_BASE_MM = 150
//   (commit 3a92f3c doi 150 -> 169 cung ngay NHUNG "chua nap"), con tam HIEU DUNG do o buoc 7 ngay 2026-11-21
//   la 158,1 - 159,2 mm (3 cach doc lap, data/2026-11-21/README.md muc 7)
//   => 360 x 150 / 158,9 = 339,8 do, KHOP so da ghi 339,76 do (BRINGUP_NEW_PCB.md muc 7).
//   Bai test duoi day la phep tinh do: no khang dinh mo hinh giai thich duoc so da do trong 0,5 do.
//
// D-6 toc do thuc VUOT TRAN ~10 % - DA DONG o ban 1.2.0 bang cach KHAC. Do tren san 2026-11-16
//   (data/2026-11-16/move_*.csv): setpoint 200 -> dinh 221,5 / 206,3 / 214,3 mm/s (+10,8 / +3,2 / +7,2 %),
//   toc do on dinh 187-192 mm/s. Ban 1.0.0 chua bang cach SIET setpoint con 176 mm/s (le 12 %).
//   NGUOI DUNG DUYET 2026-11-28: bo ca tran 200 mm/s cung lan le 12 %, thay bang V_XE_MAX - la toc do xe
//   THAT SU chay duoc, do bang `vtest floor`. Khi setpoint = toc do that thi khong con cho de vot lo: vong
//   PI vot lo vi setpoint cao hon kha nang, dat dung kha nang thi PWM khong con du tru de vuot len.
//   Gio bai test khang dinh phan con lai: khoang `vmax`, va WATCHDOG thi KHONG duoc noi (xem test_vmax
//   cho phep kep va nguong ToF theo van toc).
#define BOARD_NEW 1
#include <math.h>
#include <unity.h>

#include "config.h"
#include "move_core.h"
#include "board.h"

void setUp() {}
void tearDown() {}

// --- so DA DO, khong duoc sua trong bai test nay ---
static const float B_NAP_16_11 = 150.0f;    // WHEEL_BASE_MM trong firmware nap tren xe hom 2026-11-16
static const float B_EFF_MIN = 158.1f;      // tam hieu dung do buoc 7 (21/11): 3 cach doc lap
static const float B_EFF_MAX = 159.2f;
static const float TURN360_GYRO_DEG = 339.76f;   // so ghi lai luc `turn 360` (BRINGUP muc 7)
static const float PEAK_RATIO_MAX = 1.108f;      // dinh / setpoint xau nhat da do (221,5 / 200)

// Goc THAT khi t06 chay `turn <deg>` voi B_dung, tren xe co tam hieu dung B_eff.
static float gocThatDeg(float deg, float bDung, float bEff) {
    float arc = moveWheelDistMm(true, deg, bDung);        // mm / banh ma firmware dem toi
    return arc * 2.0f / bEff * 180.0f / MOVE_PI;          // goc that tu cung do
}

// ---------------------------------------------------------------- D-7
static void test_d7_mo_hinh_giai_thich_339_76_do() {
    float lo = gocThatDeg(360.0f, B_NAP_16_11, B_EFF_MAX);   // B_eff lon -> goc nho
    float hi = gocThatDeg(360.0f, B_NAP_16_11, B_EFF_MIN);
    TEST_ASSERT_TRUE(lo < TURN360_GYRO_DEG + 0.5f);
    TEST_ASSERT_TRUE(hi > TURN360_GYRO_DEG - 0.5f);
    // Thieu ~20 do dung nhu da ghi
    TEST_ASSERT_FLOAT_WITHIN(1.5f, 20.0f, 360.0f - 0.5f * (lo + hi));
}

// Dung DUNG tam hieu dung thi `turn 360` khong con thieu.
static void test_d7_dung_tam_hieu_dung_thi_het_lech() {
    for (float b = B_EFF_MIN; b <= B_EFF_MAX + 0.01f; b += 0.1f)
        TEST_ASSERT_FLOAT_WITHIN(0.01f, 360.0f, gocThatDeg(360.0f, b, b));
}

// Neu dung B = 169 (board hien tai) tren xe co B_eff ~ 159 thi quay VUOT ~22 do - huong lech NGUOC lai.
// => phai do lai tren san roi go `wb`, KHONG duoc doan.
static void test_d7_b_169_lam_quay_vuot() {
    float g = gocThatDeg(360.0f, WHEEL_BASE_MM, 0.5f * (B_EFF_MIN + B_EFF_MAX));
    TEST_ASSERT_TRUE(g > 360.0f);
    TEST_ASSERT_FLOAT_WITHIN(2.0f, 22.6f, g - 360.0f);
}

// Khoang cho phep cua lenh `wb` phai chua CA tam hieu dung do duoc VA so thuoc cua board.
static void test_d7_khoang_wb_chua_cac_so_do() {
    TEST_ASSERT_TRUE(B_EFF_MIN >= WBASE_MIN_MM && B_EFF_MAX <= WBASE_MAX_MM);
    TEST_ASSERT_TRUE(WHEEL_BASE_MM >= WBASE_MIN_MM && WHEEL_BASE_MM <= WBASE_MAX_MM);
    TEST_ASSERT_TRUE(WBASE_MIN_MM < WBASE_MAX_MM);
}

// ---------------------------------------------------------------- D-6 (sau khi go gioi han, ban 1.2.0)
// V_XE_MAX phai con dung duoc cho ca hai dau: toc do bam duong mac dinh va san vuot deadband.
static void test_d6_vmax_dung_duoc_cho_ca_hai_dau() {
    TEST_ASSERT_TRUE(V_MAX_M_S * 1000.0f <= (float)V_XE_MAX_MM_S);
    TEST_ASSERT_TRUE(MOVE_V_MIN_MM_S < (float)V_XE_MAX_MM_S);
}

// Dinh DA DO (+10,8 %) la ly do PHAI do V_XE_MAX tren san thay vi doan: neu dat setpoint = 200 ma xe chi
// chay on dinh 187-192 thi 200 KHONG phai toc do that. Khoang `vmax` phai chua ca vung so do do.
static void test_d6_khoang_vmax_chua_vung_do_duoc() {
    TEST_ASSERT_TRUE((float)VMAX_MIN_MM_S <= 187.0f);          // toc do on dinh thap nhat da do
    TEST_ASSERT_TRUE((float)VMAX_MAX_MM_S >= 200.0f * PEAK_RATIO_MAX);
}

// WATCHDOG KHONG duoc noi - viec go tran toc do / tran PWM khong dong gi den hai so nay.
static void test_d6_watchdog_khong_doi() {
    TEST_ASSERT_EQUAL_UINT32(500, CMD_WATCHDOG_MS);
    TEST_ASSERT_EQUAL_UINT32(500, SETPOINT_TTL_MS);
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_d7_mo_hinh_giai_thich_339_76_do);
    RUN_TEST(test_d7_dung_tam_hieu_dung_thi_het_lech);
    RUN_TEST(test_d7_b_169_lam_quay_vuot);
    RUN_TEST(test_d7_khoang_wb_chua_cac_so_do);
    RUN_TEST(test_d6_vmax_dung_duoc_cho_ca_hai_dau);
    RUN_TEST(test_d6_khoang_vmax_chua_vung_do_duoc);
    RUN_TEST(test_d6_watchdog_khong_doi);
    return UNITY_END();
}
