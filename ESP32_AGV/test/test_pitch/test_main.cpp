// test_pitch - ban 1.3.0 hang muc B1: goc ngoc tu gyro Y + accel X/Z (pitch_core.h).
//
// Bai test quan trong nhat o day la `test_tang_toc_...`: neu KHONG bu gia toc doc truc thi tang toc
// 2000 mm/s2 cho ra 11,5 do goc ngoc GIA, gap gan 4 lan nguong 3 do cua `vtest acc` - bai thu se bao
// "ngoc qua" ngay o muc dau va khong do duoc gi. Phep bu la cai lam ca hang muc nay hoat dong.
#define BOARD_NEW 1
#include <unity.h>
#include <math.h>

#include "pitch_core.h"

void setUp() {}
void tearDown() {}

// ---------------------------------------------------------------- goc tu gia toc ke
static void test_bang_phang_la_0_do(void) {
    TEST_ASSERT_FLOAT_WITHIN(0.01f, 0.0f, pitchFromAccelDeg(0.0f, 1.0f, 0.0f));
}

static void test_mui_len_90_do(void) {   // truc x chi LEN -> ax = +1, az = 0
    TEST_ASSERT_FLOAT_WITHIN(0.01f, 90.0f, pitchFromAccelDeg(1.0f, 0.0f, 0.0f));
}

static void test_mui_xuong_la_goc_AM(void) {
    TEST_ASSERT_TRUE(pitchFromAccelDeg(-0.1f, 1.0f, 0.0f) < 0.0f);
}

static void test_dau_duong_la_mui_LEN(void) {
    // Nghieng mui len 10 do: ax = sin10 = 0,1736; az = cos10 = 0,9848.
    TEST_ASSERT_FLOAT_WITHIN(0.1f, 10.0f, pitchFromAccelDeg(0.17365f, 0.98481f, 0.0f));
}

static void test_ca_hai_truc_0_tra_ve_0(void) {   // roi tu do / cam bien hong -> KHONG chia cho 0
    TEST_ASSERT_EQUAL_FLOAT(0.0f, pitchFromAccelDeg(0.0f, 0.0f, 0.0f));
}

// ---------------------------------------------------------------- phep BU gia toc doc truc
static void test_tang_toc_khong_bu_cho_goc_ngoc_GIA(void) {
    // 2000 mm/s2 toi truoc, xe PHANG tuyet doi: gia toc ke doc ax = +2000/9806,65 = 0,2039 g.
    const float ax = 2000.0f / G_MM_S2;
    const float khongBu = pitchFromAccelDeg(ax, 1.0f, 0.0f);
    TEST_ASSERT_FLOAT_WITHIN(0.3f, 11.5f, khongBu);          // 11,5 do GIA
    TEST_ASSERT_TRUE(pitchOverWarn(khongBu));                 // va no VUOT nguong 3 do
    TEST_ASSERT_TRUE(pitchOverHard(khongBu));                 // vuot ca nguong cung 8 do!
}

static void test_tang_toc_CO_bu_cho_dung_0_do(void) {
    const float ax = 2000.0f / G_MM_S2;
    TEST_ASSERT_FLOAT_WITHIN(0.01f, 0.0f, pitchFromAccelDeg(ax, 1.0f, 2000.0f));
}

static void test_bu_giu_lai_phan_ngoc_THAT(void) {
    // Xe vua tang toc 1000 mm/s2 VUA ngoc that 5 do. Gia toc ke doc tong hai thu;
    // bu dung 1000 thi con lai dung phan 5 do.
    const float th = 5.0f / PITCH_RAD2DEG;
    const float ax = sinf(th) + cosf(th) * 1000.0f / G_MM_S2;   // xap xi: phan ngoc + phan gia toc
    const float az = cosf(th);
    TEST_ASSERT_FLOAT_WITHIN(0.6f, 5.0f, pitchFromAccelDeg(ax, az, 1000.0f));
}

static void test_phanh_bu_dau_nguoc(void) {
    // Phanh 1500 mm/s2 (gia toc AM) tren san phang: gia toc ke doc ax am -> trong giong mui CHUI.
    const float ax = -1500.0f / G_MM_S2;
    TEST_ASSERT_TRUE(pitchFromAccelDeg(ax, 1.0f, 0.0f) < -8.0f);          // khong bu: chui gia
    TEST_ASSERT_FLOAT_WITHIN(0.01f, 0.0f, pitchFromAccelDeg(ax, 1.0f, -1500.0f));   // bu: dung 0
}

// ---------------------------------------------------------------- toc do ngoc tu gyro Y
static void test_gyro_y_duong_la_mui_CHUI(void) {
    // Quay quanh +y (sang trai) theo ban tay phai dua +x ve -z = mui chui xuong -> toc do ngoc AM.
    TEST_ASSERT_EQUAL_FLOAT(-10.0f, pitchRateFromGyroDps(10.0f));
    TEST_ASSERT_EQUAL_FLOAT(10.0f, pitchRateFromGyroDps(-10.0f));
}

// ---------------------------------------------------------------- do tin cua gia toc ke
static void test_do_lon_1g_thi_tin(void) {
    TEST_ASSERT_FLOAT_WITHIN(0.001f, 1.0f, pitchAccMagG(0.0f, 0.0f, 1.0f));
    TEST_ASSERT_TRUE(pitchAccTrusted(1.0f));
}

static void test_xoc_thi_KHONG_tin(void) {
    TEST_ASSERT_FALSE(pitchAccTrusted(1.5f));    // va cham
    TEST_ASSERT_FALSE(pitchAccTrusted(0.2f));    // roi tu do
    TEST_ASSERT_FALSE(pitchAccTrusted(0.0f));
}

// ---------------------------------------------------------------- loc bu
static void test_mau_dau_lay_nguyen_goc_gia_toc_ke(void) {
    PitchState s;
    pitchStateReset(s);
    TEST_ASSERT_FALSE(s.init);
    pitchStep(s, true, 0.17365f, 0.0f, 0.98481f, 0.0f, 0.0f, 0.020f, PITCH_ALPHA);
    TEST_ASSERT_TRUE(s.init);
    TEST_ASSERT_FLOAT_WITHIN(0.1f, 10.0f, s.deg);   // KHONG phai 0,2 do cua loc - mau dau khong loc
}

static void test_imu_loi_thi_GIU_goc_cu_chu_khong_ve_0(void) {
    PitchState s;
    pitchStateReset(s);
    pitchStep(s, true, 0.17365f, 0.0f, 0.98481f, 0.0f, 0.0f, 0.020f, PITCH_ALPHA);
    const float truoc = s.deg;
    pitchStep(s, false, 0, 0, 0, 0, 0, 0.020f, PITCH_ALPHA);
    TEST_ASSERT_EQUAL_FLOAT(truoc, s.deg);          // "khong doc duoc" KHAC "goc = 0"
    TEST_ASSERT_EQUAL_UINT32(1, s.nSkip);
    TEST_ASSERT_EQUAL_FLOAT(0.0f, s.rateDps);
}

static void test_dt_bang_0_cung_bo_qua(void) {
    PitchState s;
    pitchStateReset(s);
    pitchStep(s, true, 0.0f, 0.0f, 1.0f, 0.0f, 0.0f, 0.0f, PITCH_ALPHA);
    TEST_ASSERT_EQUAL_UINT32(1, s.nSkip);
    TEST_ASSERT_FALSE(s.init);
}

static void test_gia_toc_ke_khong_tin_thi_chi_tich_phan_gyro(void) {
    PitchState s;
    pitchStateReset(s);
    pitchStep(s, true, 0.0f, 0.0f, 1.0f, 0.0f, 0.0f, 0.020f, PITCH_ALPHA);   // khoi dau 0 do
    // Va cham: |a| = 2 g, gyro bao mui len 50 do/s trong 20 ms = 1 do.
    pitchStep(s, true, 0.0f, 0.0f, 2.0f, -50.0f, 0.0f, 0.020f, PITCH_ALPHA);
    TEST_ASSERT_EQUAL_UINT32(1, s.nNoAcc);
    TEST_ASSERT_FLOAT_WITHIN(0.01f, 1.0f, s.deg);    // dung phan gyro, khong bi goc acc keo ve
}

static void test_loc_bu_hoi_ve_goc_gia_toc_ke(void) {
    PitchState s;
    pitchStateReset(s);
    s.init = true;
    s.deg = 0.0f;
    // Gia toc ke lien tuc bao 10 do, gyro bao 0: sau nhieu tick goc phai HOI VE ~10 do.
    for (int i = 0; i < 500; i++) pitchStep(s, true, 0.17365f, 0.0f, 0.98481f, 0.0f, 0.0f, 0.020f, PITCH_ALPHA);
    TEST_ASSERT_FLOAT_WITHIN(0.2f, 10.0f, s.deg);
}

static void test_alpha_bi_kep_vao_0_1(void) {
    PitchState a, b;
    pitchStateReset(a);
    pitchStateReset(b);
    a.init = b.init = true;
    pitchStep(a, true, 0.0f, 0.0f, 1.0f, 0.0f, 0.0f, 0.020f, 5.0f);     // alpha > 1 -> kep ve 1
    pitchStep(b, true, 0.0f, 0.0f, 1.0f, 0.0f, 0.0f, 0.020f, 1.0f);
    TEST_ASSERT_EQUAL_FLOAT(b.deg, a.deg);
}

// ---------------------------------------------------------------- nguong
static void test_hai_nguong_doi_xung_hai_dau(void) {
    TEST_ASSERT_TRUE(pitchOverWarn(3.0f));
    TEST_ASSERT_TRUE(pitchOverWarn(-3.0f));     // chui mui cung la ngoc qua
    TEST_ASSERT_FALSE(pitchOverWarn(2.9f));
    TEST_ASSERT_TRUE(pitchOverHard(8.0f));
    TEST_ASSERT_TRUE(pitchOverHard(-8.0f));
    TEST_ASSERT_FALSE(pitchOverHard(7.9f));
    TEST_ASSERT_FALSE(pitchOverHard(3.0f));     // qua nhac nhung chua qua cung
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_bang_phang_la_0_do);
    RUN_TEST(test_mui_len_90_do);
    RUN_TEST(test_mui_xuong_la_goc_AM);
    RUN_TEST(test_dau_duong_la_mui_LEN);
    RUN_TEST(test_ca_hai_truc_0_tra_ve_0);
    RUN_TEST(test_tang_toc_khong_bu_cho_goc_ngoc_GIA);
    RUN_TEST(test_tang_toc_CO_bu_cho_dung_0_do);
    RUN_TEST(test_bu_giu_lai_phan_ngoc_THAT);
    RUN_TEST(test_phanh_bu_dau_nguoc);
    RUN_TEST(test_gyro_y_duong_la_mui_CHUI);
    RUN_TEST(test_do_lon_1g_thi_tin);
    RUN_TEST(test_xoc_thi_KHONG_tin);
    RUN_TEST(test_mau_dau_lay_nguyen_goc_gia_toc_ke);
    RUN_TEST(test_imu_loi_thi_GIU_goc_cu_chu_khong_ve_0);
    RUN_TEST(test_dt_bang_0_cung_bo_qua);
    RUN_TEST(test_gia_toc_ke_khong_tin_thi_chi_tich_phan_gyro);
    RUN_TEST(test_loc_bu_hoi_ve_goc_gia_toc_ke);
    RUN_TEST(test_alpha_bi_kep_vao_0_1);
    RUN_TEST(test_hai_nguong_doi_xung_hai_dau);
    return UNITY_END();
}
