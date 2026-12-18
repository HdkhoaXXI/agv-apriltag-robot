// test_gyrocw - he so thang gyro RIENG cho chieu kim dong ho (FINALFIX muc 3, nguoi dung duyet 2026-11-28).
//
// Viec mo (buoc 7, 2026-11-21 - data/2026-11-21/README.md muc 7.3, docs/BRINGUP_NEW_PCB.md muc 7):
//   quay NGUOC chieu kim dong ho (ccw) khop, quay CHIEU KIM DONG HO (cw) VUOT +7,7 do.
//   GYRO_SCALE_CORR cua board la MOT he so cho ca hai chieu -> khong bieu dien duoc lech BAT DOI XUNG.
// Vi vay them he so NHAN THEM chi cho rate < 0.
//
// DIEU QUAN TRONG NHAT ma bai test nay khang dinh: MAC DINH GYRO_CW_CORR_DEF = 1,000 nen phep tinh la
// PHEP DONG NHAT -> firmware 1.0.0 giao hang KHONG doi hanh vi huong so voi truoc. Hai luot cw trong so
// lieu doi k khac nhau (1,0267 vs 1,0062) nen KHONG duoc chot san mot so khac 1,000; phai do lai >= 2 luot.
#define BOARD_NEW 1
#include <math.h>
#include <unity.h>

#include "config.h"
#include "gyrocw_core.h"
#include "board.h"

void setUp() {}
void tearDown() {}

// --- so DA DO o buoc 7, khong duoc sua trong bai test nay ---
static const float CW_ERR_DEG = 7.7f;      // cw vuot +7,7 do tren 360 do
static const float K_CAN_LUOT1 = 1.0267f;  // he so can thiet suy tu luot cw thu nhat
static const float K_CAN_LUOT2 = 1.0062f;  // ... va luot thu hai: HAI SO KHAC NHAU -> chua ket luan duoc

// ---------------------------------------------------------------- mac dinh = khong doi gi
static void test_mac_dinh_la_trung_tinh() {
    TEST_ASSERT_EQUAL_FLOAT(1.0f, GYRO_CW_CORR_DEF);
    for (float r = -300.0f; r <= 300.0f; r += 7.5f)
        TEST_ASSERT_EQUAL_FLOAT(r, gyroCwApply(r, GYRO_CW_CORR_DEF));
}

// Tich phan ca mot vong quay voi k = 1,000 phai ra dung so cu (khong lech mot bit nao dang ke).
static void test_mac_dinh_tich_phan_khong_doi() {
    const float dt = 0.02f;
    float cu = 0, moi = 0;
    for (int i = 0; i < 500; i++) {
        float r = (i % 2 == 0) ? -90.0f : 90.0f;   // dao chieu lien tuc: cham ca hai nhanh
        cu += r * dt;
        moi += gyroCwApply(r, GYRO_CW_CORR_DEF) * dt;
    }
    TEST_ASSERT_EQUAL_FLOAT(cu, moi);
}

// ---------------------------------------------------------------- chi tac dong mot chieu
static void test_chi_doi_chieu_kim_dong_ho() {
    const float k = 1.03f;
    TEST_ASSERT_EQUAL_FLOAT(-90.0f * k, gyroCwApply(-90.0f, k));   // cw: co nhan
    TEST_ASSERT_EQUAL_FLOAT(90.0f, gyroCwApply(90.0f, k));         // ccw: KHONG doi
    TEST_ASSERT_EQUAL_FLOAT(0.0f, gyroCwApply(0.0f, k));           // dung yen: khong doi
}

// Dau khong bao gio bi doi (k > 0) - neu doi dau thi pose se quay nguoc.
static void test_khong_doi_dau() {
    for (float k = GYRO_CW_CORR_MIN; k <= GYRO_CW_CORR_MAX + 1e-6f; k += 0.005f) {
        TEST_ASSERT_TRUE(gyroCwApply(-10.0f, k) < 0.0f);
        TEST_ASSERT_TRUE(gyroCwApply(10.0f, k) > 0.0f);
    }
}

// ---------------------------------------------------------------- hang rao cua lenh `gkcw`
static void test_hang_rao_khoang() {
    TEST_ASSERT_TRUE(gyroCwOk(GYRO_CW_CORR_DEF));
    TEST_ASSERT_TRUE(gyroCwOk(GYRO_CW_CORR_MIN));
    TEST_ASSERT_TRUE(gyroCwOk(GYRO_CW_CORR_MAX));
    TEST_ASSERT_FALSE(gyroCwOk(GYRO_CW_CORR_MIN - 0.001f));
    TEST_ASSERT_FALSE(gyroCwOk(GYRO_CW_CORR_MAX + 0.001f));
    TEST_ASSERT_FALSE(gyroCwOk(0.0f));
    TEST_ASSERT_FALSE(gyroCwOk(-1.0f));
    TEST_ASSERT_FALSE(gyroCwOk(NAN));          // NaN bi loai -> NVS hong khong lam lech huong
    TEST_ASSERT_FALSE(gyroCwOk(INFINITY));
}

// ---------------------------------------------------------------- khoang phai du cho so da do
// He so can thiet de chua lech +7,7 do / 360 do nam trong khoang cho phep (khong phai noi khoang moi go duoc).
static void test_khoang_du_cho_lech_da_do() {
    float kCan = 360.0f / (360.0f + CW_ERR_DEG);   // ~0,979: gyro cw dem NHIEU hon thuc -> phai nhan < 1
    TEST_ASSERT_TRUE(gyroCwOk(kCan));
    TEST_ASSERT_TRUE(gyroCwOk(1.0f / kCan));       // ca huong nguoc lai (neu do lai ra dau khac)
    TEST_ASSERT_TRUE(gyroCwOk(K_CAN_LUOT1));
    TEST_ASSERT_TRUE(gyroCwOk(K_CAN_LUOT2));
}

// Hai luot cw doi k LECH NHAU > 2 % -> khong du co so de chot mot so khac 1,000 (ly do giu mac dinh trung tinh).
static void test_hai_luot_cw_con_mau_thuan() {
    TEST_ASSERT_TRUE(fabsf(K_CAN_LUOT1 - K_CAN_LUOT2) > 0.02f * (GYRO_CW_CORR_MAX - GYRO_CW_CORR_MIN));
    TEST_ASSERT_EQUAL_FLOAT(1.0f, GYRO_CW_CORR_DEF);   // => mac dinh PHAI con la 1,000
}

// He so ccw (board) khong bi bai nay sua: van la so da chot o buoc 7.
static void test_khong_dung_den_he_so_ccw() {
    TEST_ASSERT_EQUAL_FLOAT(1.027f, GYRO_SCALE_CORR);
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_mac_dinh_la_trung_tinh);
    RUN_TEST(test_mac_dinh_tich_phan_khong_doi);
    RUN_TEST(test_chi_doi_chieu_kim_dong_ho);
    RUN_TEST(test_khong_doi_dau);
    RUN_TEST(test_hang_rao_khoang);
    RUN_TEST(test_khoang_du_cho_lech_da_do);
    RUN_TEST(test_hai_luot_cw_con_mau_thuan);
    RUN_TEST(test_khong_dung_den_he_so_ccw);
    return UNITY_END();
}
