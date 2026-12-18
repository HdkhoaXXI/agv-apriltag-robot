// test_vmax - hang muc C + D ban 1.2.0: V_XE_MAX (vmax_core.h) va NGUONG ToF theo van toc
// (tof_thr_core.h).
//
// Hai gioi han cu DA BO (nguoi dung duyet 2026-11-28): tran toc do 200 mm/s + le dinh 12 % va tran
// 40 % PWM ho vong. Test nay khang dinh cai THAY THE chung lam dung viec:
//   - khoang cho phep cua lenh `vmax`;
//   - phep KEP: vuot thi ve dung V_XE_MAX, khong vuot thi KHONG doi gi (quan trong: khong duoc "siet"
//     am tham mot lan nua);
//   - nguong ToF theo van toc: o 200 mm/s phai ra DUNG 200 / 250 / 250 mm (yeu cau cua nguoi dung).
#include <unity.h>

#include "tof_thr_core.h"
#include "vmax_core.h"

// ---------------------------------------------------------------- khoang cua lenh `vmax`
static void test_khoang_vmax(void) {
    TEST_ASSERT_TRUE(vmaxOk(VMAX_MIN_MM_S));
    TEST_ASSERT_TRUE(vmaxOk(VMAX_MAX_MM_S));
    TEST_ASSERT_TRUE(vmaxOk(V_XE_MAX_MM_S));          // so mac dinh phai nam trong khoang
    TEST_ASSERT_FALSE(vmaxOk(VMAX_MIN_MM_S - 1));
    TEST_ASSERT_FALSE(vmaxOk(VMAX_MAX_MM_S + 1));
    TEST_ASSERT_FALSE(vmaxOk(0));
    TEST_ASSERT_FALSE(vmaxOk(-200));
}

// Gioi han CU khong duoc quay lai: 40 % PWM va tran dat 176 mm/s.
static void test_gioi_han_cu_da_bo(void) {
    TEST_ASSERT_EQUAL_INT(100, TEST_MAX_PCT);         // PWM ho vong + dau ra PID duoc toi 100 %
    TEST_ASSERT_EQUAL_INT(200, V_XE_MAX_MM_S);        // mac dinh tam, toi khi do bang `vtest floor`
    TEST_ASSERT_TRUE(V_XE_MAX_MM_S <= VMAX_MAX_MM_S);
}

// ---------------------------------------------------------------- phep KEP
static void test_kep_khi_vuot(void) {
    float out = -1;
    TEST_ASSERT_TRUE(vmaxClampf(300.0f, 200.0f, out));
    TEST_ASSERT_EQUAL_FLOAT(200.0f, out);
}

static void test_khong_kep_khi_duoi_hoac_bang(void) {
    float out = -1;
    TEST_ASSERT_FALSE(vmaxClampf(150.0f, 200.0f, out));
    TEST_ASSERT_EQUAL_FLOAT(150.0f, out);             // duoi tran -> GIU NGUYEN
    TEST_ASSERT_FALSE(vmaxClampf(200.0f, 200.0f, out));
    TEST_ASSERT_EQUAL_FLOAT(200.0f, out);             // bang tran -> khong bao la bi kep
}

// Kep roi kep lai khong doi gi nua (luy dang).
static void test_kep_hai_lan_nhu_mot(void) {
    float a = 0, b = 0;
    TEST_ASSERT_TRUE(vmaxClampf(400.0f, 200.0f, a));
    TEST_ASSERT_FALSE(vmaxClampf(a, 200.0f, b));
    TEST_ASSERT_EQUAL_FLOAT(a, b);
}

// ---------------------------------------------------------------- nguong ToF theo van toc
// Yeu cau nguoi dung: o 200 mm/s ra DUNG 200 / 250 / 250 mm.
static void test_nguong_tof_tai_200(void) {
    TEST_ASSERT_EQUAL_INT(200, tofStopMmAt(200.0f));
    TEST_ASSERT_EQUAL_INT(250, tofWarnMmAt(200.0f));
    TEST_ASSERT_EQUAL_INT(250, tofResumeMmAt(200.0f));
}

// Dung yen -> chi con phan nen 170 mm (khong co quang tre nao de bu).
static void test_nguong_tof_khi_dung_yen(void) {
    TEST_ASSERT_EQUAL_INT(TOF_STOP_BASE_MM, tofStopMmAt(0.0f));
    TEST_ASSERT_EQUAL_INT(TOF_STOP_BASE_MM + TOF_HYST_MM, tofWarnMmAt(0.0f));
}

// Tre phat hien = TOF_MEDIAN_N mau x TOF_PERIOD_MS: nhanh hon thi nguong xa hon, dung tuyen tinh.
static void test_nguong_tof_tang_tuyen_tinh(void) {
    TEST_ASSERT_EQUAL_FLOAT(0.15f, tofLatS());        // 3 mau x 50 ms
    TEST_ASSERT_EQUAL_INT(170 + 15, tofStopMmAt(100.0f));
    TEST_ASSERT_EQUAL_INT(170 + 60, tofStopMmAt(400.0f));
    // v gap doi -> phan BU gap doi (phan nen khong doi)
    const int a = tofStopMmAt(100.0f) - TOF_STOP_BASE_MM;
    const int b = tofStopMmAt(200.0f) - TOF_STOP_BASE_MM;
    TEST_ASSERT_EQUAL_INT(2 * a, b);
}

// Tre tro luon la TOF_HYST_MM o MOI toc do: nha phai xa hon dung, neu khong se rung chot.
static void test_tre_tro_moi_toc_do(void) {
    for (float v = 0; v <= (float)VMAX_MAX_MM_S; v += 25.0f) {
        TEST_ASSERT_EQUAL_INT(tofStopMmAt(v) + TOF_HYST_MM, tofResumeMmAt(v));
        TEST_ASSERT_TRUE(tofResumeMmAt(v) > tofStopMmAt(v));
        TEST_ASSERT_TRUE(tofWarnMmAt(v) >= tofStopMmAt(v));
    }
}

// Van toc am (dang lui) khong duoc lam nguong NHO hon phan nen: ToF chi nhin phia truoc.
static void test_van_toc_am_khong_ha_nguong(void) {
    TEST_ASSERT_EQUAL_INT(TOF_STOP_BASE_MM, tofStopMmAt(-200.0f));
}

// Nguong phai nam trong tam doc duoc cua cam bien, ke ca o toc do cao nhat cho phep.
static void test_nguong_trong_tam_cam_bien(void) {
    TEST_ASSERT_TRUE(tofResumeMmAt((float)VMAX_MAX_MM_S) < TOF_MAX_VALID_MM);
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_khoang_vmax);
    RUN_TEST(test_gioi_han_cu_da_bo);
    RUN_TEST(test_kep_khi_vuot);
    RUN_TEST(test_khong_kep_khi_duoi_hoac_bang);
    RUN_TEST(test_kep_hai_lan_nhu_mot);
    RUN_TEST(test_nguong_tof_tai_200);
    RUN_TEST(test_nguong_tof_khi_dung_yen);
    RUN_TEST(test_nguong_tof_tang_tuyen_tinh);
    RUN_TEST(test_tre_tro_moi_toc_do);
    RUN_TEST(test_van_toc_am_khong_ha_nguong);
    RUN_TEST(test_nguong_trong_tam_cam_bien);
    return UNITY_END();
}
