// test_accel - ban 1.3.0 hang muc B2 + B3: `acc` / `dec`, quet gia toc, phanh ABS, do quang dung
// (accel_core.h).
#define BOARD_NEW 1
#include <unity.h>
#include <math.h>

#include "accel_core.h"
#include "move_core.h"

void setUp() {}
void tearDown() {}

// ---------------------------------------------------------------- hang rao gia tri
static void test_khoang_acc_dec(void) {
    TEST_ASSERT_TRUE(accOk(ACC_MIN_MM_S2));
    TEST_ASSERT_TRUE(accOk(ACC_MAX_MM_S2));
    TEST_ASSERT_TRUE(accOk(300));
    TEST_ASSERT_FALSE(accOk(ACC_MIN_MM_S2 - 1));
    TEST_ASSERT_FALSE(accOk(ACC_MAX_MM_S2 + 1));
    TEST_ASSERT_FALSE(accOk(0));
    TEST_ASSERT_FALSE(accOk(-300));
    TEST_ASSERT_TRUE(decOk(DEC_MIN_MM_S2));
    TEST_ASSERT_TRUE(decOk(DEC_MAX_MM_S2));
    TEST_ASSERT_FALSE(decOk(DEC_MAX_MM_S2 + 1));
}

static void test_mac_dinh_la_so_cu_MOVE_ACC(void) {
    // Quan trong: khong go lenh gi thi hanh vi KHONG DOI so voi ban 1.2.0.
    TEST_ASSERT_EQUAL_INT((long)MOVE_ACC_MM_S2, ACC_DEF_MM_S2);
    TEST_ASSERT_EQUAL_INT((long)MOVE_ACC_MM_S2, DEC_DEF_MM_S2);
    TEST_ASSERT_TRUE(accOk(ACC_DEF_MM_S2));
    TEST_ASSERT_TRUE(decOk(DEC_DEF_MM_S2));
}

// ---------------------------------------------------------------- profile hai he so
static void test_acc_dec_bang_nhau_thi_GIONG_HET_moveProfileV(void) {
    // Hang rao hoi quy: mac dinh phai cho ra DUNG so cu, tung tick mot.
    float vA = 0.0f, vB = 0.0f;
    for (int i = 0; i < 200; i++) {
        float rem = 800.0f - (float)i * 4.0f;
        vA = moveProfileV(vA, 0.020f, 200.0f, rem);
        vB = accProfileV(vB, 0.020f, 200.0f, rem, MOVE_ACC_MM_S2, MOVE_ACC_MM_S2);
        TEST_ASSERT_EQUAL_FLOAT(vA, vB);
    }
}

static void test_acc_lon_hon_thi_tang_toc_nhanh_hon(void) {
    const float v1 = accProfileV(0.0f, 0.020f, 400.0f, 10000.0f, 300.0f, 300.0f);
    const float v2 = accProfileV(0.0f, 0.020f, 400.0f, 10000.0f, 3000.0f, 300.0f);
    TEST_ASSERT_TRUE(v2 > v1);
    TEST_ASSERT_FLOAT_WITHIN(0.01f, 60.0f, v2);    // 3000 x 0,02 = 60 mm/s
}

static void test_dec_rieng_chi_doi_phan_PHANH(void) {
    // Con 100 mm: dec 300 -> sqrt(2*300*100) = 245; dec 1200 -> 490 (bi vMax 400 kep).
    TEST_ASSERT_FLOAT_WITHIN(1.0f, 245.0f, accProfileV(400.0f, 0.020f, 400.0f, 100.0f, 300.0f, 300.0f));
    TEST_ASSERT_FLOAT_WITHIN(1.0f, 400.0f, accProfileV(400.0f, 0.020f, 400.0f, 100.0f, 300.0f, 1200.0f));
}

static void test_profile_giu_san_duoi(void) {
    TEST_ASSERT_EQUAL_FLOAT(MOVE_V_MIN_MM_S, accProfileV(0.0f, 0.020f, 200.0f, 0.0f, 300.0f, 300.0f));
    TEST_ASSERT_EQUAL_FLOAT(MOVE_V_MIN_MM_S, accProfileV(0.0f, 0.020f, 200.0f, -50.0f, 300.0f, 300.0f));
}

static void test_quang_phanh(void) {
    // v = 200, dec = 300 -> 200^2 / 600 = 66,7 mm
    TEST_ASSERT_FLOAT_WITHIN(0.1f, 66.7f, accBrakeDistMm(200.0f, 300.0f));
    // v = 400, dec = 300 -> 266,7 mm (gap 4 lan vi v binh phuong)
    TEST_ASSERT_FLOAT_WITHIN(0.1f, 266.7f, accBrakeDistMm(400.0f, 300.0f));
    TEST_ASSERT_EQUAL_FLOAT(0.0f, accBrakeDistMm(200.0f, 0.0f));    // KHONG chia cho 0
}

// ---------------------------------------------------------------- thang quet gia toc
static void test_thang_quet_tang_dan_va_cham_tran(void) {
    TEST_ASSERT_EQUAL_FLOAT(300.0f, accSweepMmS2(0));
    TEST_ASSERT_EQUAL_FLOAT(600.0f, accSweepMmS2(1));
    TEST_ASSERT_EQUAL_FLOAT(900.0f, accSweepMmS2(2));
    TEST_ASSERT_EQUAL_FLOAT((float)VTEST_ACC_MAX_MM_S2, accSweepMmS2(9));
    TEST_ASSERT_EQUAL_FLOAT((float)VTEST_ACC_MAX_MM_S2, accSweepMmS2(50));   // KEP, khong tang mai
}

static void test_so_muc_quet_co_han(void) {
    const int n = accSweepSteps();
    TEST_ASSERT_TRUE(n >= 1);
    TEST_ASSERT_TRUE(n <= VTEST_ACC_SWEEP_MAX);
    TEST_ASSERT_EQUAL_FLOAT((float)VTEST_ACC_MAX_MM_S2, accSweepMmS2(n - 1));
}

static void test_de_xuat_acc_tru_le(void) {
    // Muc 2 = 900 mm/s2, tru 20 % = 720
    TEST_ASSERT_EQUAL_INT(720, accSuggestAcc(2));
    TEST_ASSERT_EQUAL_INT(240, accSuggestAcc(0));
}

static void test_ngay_muc_dau_da_ngoc_thi_KHONG_de_xuat(void) {
    TEST_ASSERT_EQUAL_INT(0, accSuggestAcc(-1));
}

static void test_de_xuat_luon_trong_khoang_lenh(void) {
    for (int k = -1; k < VTEST_ACC_SWEEP_MAX + 3; k++) {
        const int a = accSuggestAcc(k);
        if (a == 0) continue;
        TEST_ASSERT_TRUE(accOk(a));
    }
}

// ---------------------------------------------------------------- phat hien truot
static void test_truot_khi_giam_toc_vo_ly(void) {
    TEST_ASSERT_FALSE(accSlipByDecel(300.0f, VTEST_SLIP_DEC_MM_S2));      // phanh binh thuong
    TEST_ASSERT_FALSE(accSlipByDecel(4999.0f, VTEST_SLIP_DEC_MM_S2));
    TEST_ASSERT_TRUE(accSlipByDecel(6000.0f, VTEST_SLIP_DEC_MM_S2));      // banh bi khoa
    TEST_ASSERT_FALSE(accSlipByDecel(-6000.0f, VTEST_SLIP_DEC_MM_S2));    // dang TANG toc, khong phai truot
}

// ---------------------------------------------------------------- phanh ABS
static void test_abs_ha_pwm_theo_doc(void) {
    AbsState s;
    absReset(s, 100.0f);
    TEST_ASSERT_EQUAL_FLOAT(100.0f, s.pct);
    const float p = absBrakeStep(s, false, false, 0.020f);
    TEST_ASSERT_FLOAT_WITHIN(0.01f, 100.0f - 150.0f * 0.020f, p);    // 150 %/s x 20 ms = 3 %
}

static void test_abs_khong_phanh_nguoc_qua_tran(void) {
    AbsState s;
    absReset(s, 100.0f);
    for (int i = 0; i < 500; i++) absBrakeStep(s, false, false, 0.020f);
    TEST_ASSERT_EQUAL_FLOAT(-(float)VTEST_BRAKE_MAX_PCT, s.pct);
}

static void test_abs_thay_truot_thi_NHA(void) {
    AbsState s;
    absReset(s, 0.0f);
    const float p = absBrakeStep(s, true, false, 0.020f);
    TEST_ASSERT_EQUAL_FLOAT((float)VTEST_BRAKE_RELEASE_PCT, p);   // TANG lai, khong ha tiep
    TEST_ASSERT_TRUE(s.releasing);
    TEST_ASSERT_EQUAL_UINT32(1, s.nRelease);
}

static void test_abs_ngoc_qua_cung_lam_NHA(void) {
    AbsState s;
    absReset(s, 0.0f);
    absBrakeStep(s, false, true, 0.020f);
    TEST_ASSERT_EQUAL_UINT32(1, s.nRelease);
}

static void test_abs_giu_pha_nha_du_so_tick(void) {
    AbsState s;
    absReset(s, 0.0f);
    absBrakeStep(s, true, false, 0.020f);            // vao pha nha
    const float sauNha = s.pct;
    for (uint32_t i = 0; i < VTEST_BRAKE_HOLD_TICKS; i++) {
        TEST_ASSERT_EQUAL_FLOAT(sauNha, absBrakeStep(s, false, false, 0.020f));   // GIU nguyen
    }
    // Het pha nha -> ha tiep
    TEST_ASSERT_TRUE(absBrakeStep(s, false, false, 0.020f) < sauNha);
}

static void test_abs_dem_so_lan_nha(void) {
    AbsState s;
    absReset(s, 0.0f);
    for (int i = 0; i < 20; i++) absBrakeStep(s, true, false, 0.020f);
    TEST_ASSERT_TRUE(s.nRelease >= 2);      // truot lien tuc -> nha nhieu lan (co pha giu o giua)
}

// ---------------------------------------------------------------- do quang dung
static void test_quang_dung_lay_so_LON_hon(void) {
    StopDist d = stopDistPick(100.0f, 140.0f);
    TEST_ASSERT_EQUAL_FLOAT(140.0f, d.useMm);
    TEST_ASSERT_TRUE(d.fromTof);            // ToF lon hon = banh da truot, encoder dem THIEU
}

static void test_khong_co_ToF_thi_dung_encoder(void) {
    StopDist d = stopDistPick(100.0f, -1.0f);
    TEST_ASSERT_EQUAL_FLOAT(100.0f, d.useMm);
    TEST_ASSERT_FALSE(d.fromTof);
}

static void test_ToF_nho_hon_thi_van_dung_encoder(void) {
    StopDist d = stopDistPick(100.0f, 80.0f);
    TEST_ASSERT_EQUAL_FLOAT(100.0f, d.useMm);
    TEST_ASSERT_FALSE(d.fromTof);
}

static void test_giam_toc_trung_binh(void) {
    // 200 mm/s dung trong 66,7 mm -> 300 mm/s2
    TEST_ASSERT_FLOAT_WITHIN(1.0f, 300.0f, stopDecelMmS2(200.0f, 66.7f));
    TEST_ASSERT_EQUAL_FLOAT(0.0f, stopDecelMmS2(200.0f, 0.0f));    // KHONG chia cho 0
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_khoang_acc_dec);
    RUN_TEST(test_mac_dinh_la_so_cu_MOVE_ACC);
    RUN_TEST(test_acc_dec_bang_nhau_thi_GIONG_HET_moveProfileV);
    RUN_TEST(test_acc_lon_hon_thi_tang_toc_nhanh_hon);
    RUN_TEST(test_dec_rieng_chi_doi_phan_PHANH);
    RUN_TEST(test_profile_giu_san_duoi);
    RUN_TEST(test_quang_phanh);
    RUN_TEST(test_thang_quet_tang_dan_va_cham_tran);
    RUN_TEST(test_so_muc_quet_co_han);
    RUN_TEST(test_de_xuat_acc_tru_le);
    RUN_TEST(test_ngay_muc_dau_da_ngoc_thi_KHONG_de_xuat);
    RUN_TEST(test_de_xuat_luon_trong_khoang_lenh);
    RUN_TEST(test_truot_khi_giam_toc_vo_ly);
    RUN_TEST(test_abs_ha_pwm_theo_doc);
    RUN_TEST(test_abs_khong_phanh_nguoc_qua_tran);
    RUN_TEST(test_abs_thay_truot_thi_NHA);
    RUN_TEST(test_abs_ngoc_qua_cung_lam_NHA);
    RUN_TEST(test_abs_giu_pha_nha_du_so_tick);
    RUN_TEST(test_abs_dem_so_lan_nha);
    RUN_TEST(test_quang_dung_lay_so_LON_hon);
    RUN_TEST(test_khong_co_ToF_thi_dung_encoder);
    RUN_TEST(test_ToF_nho_hon_thi_van_dung_encoder);
    RUN_TEST(test_giam_toc_trung_binh);
    return UNITY_END();
}
