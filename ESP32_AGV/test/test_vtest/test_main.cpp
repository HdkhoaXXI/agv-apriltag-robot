// test_vtest - hang muc E ban 1.2.0: phep tinh cua bai thu van toc (vtest_core.h).
//
// Bai thu nay sinh ra con so se duoc go vao `vmax`, tuc la no quyet dinh xe chay nhanh bao nhieu. Sai
// o day thi hoac xe chay cham vo ich, hoac dat lenh cao hon kha nang (vong PI bao hoa). Nen tung phep
// tinh phai co test rieng, nhat la cac truong hop thieu so do.
#define BOARD_NEW 1
#include <unity.h>

#include "vmax_core.h"
#include "vtest_core.h"

void setUp() {}
void tearDown() {}

// ---------------------------------------------------------------- gom mau
static void test_acc_rong(void) {
    VtAcc a;
    vtAccReset(a);
    TEST_ASSERT_EQUAL_INT(0, a.n);
    TEST_ASSERT_EQUAL_FLOAT(0.0f, vtAccMean(a));   // khong co mau -> 0, KHONG chia cho 0
}

static void test_acc_trung_binh_va_bien(void) {
    VtAcc a;
    vtAccReset(a);
    vtAccAdd(a, 100.0f);
    vtAccAdd(a, 200.0f);
    vtAccAdd(a, 150.0f);
    TEST_ASSERT_EQUAL_INT(3, a.n);
    TEST_ASSERT_EQUAL_FLOAT(150.0f, vtAccMean(a));
    TEST_ASSERT_EQUAL_FLOAT(100.0f, a.mn);
    TEST_ASSERT_EQUAL_FLOAT(200.0f, a.mx);
}

// Mau DAU TIEN phai dat ca min va max (loi kinh dien: min = 0 vi khoi tao bang 0).
static void test_acc_mot_mau_dat_ca_min_max(void) {
    VtAcc a;
    vtAccReset(a);
    vtAccAdd(a, -42.0f);
    TEST_ASSERT_EQUAL_FLOAT(-42.0f, a.mn);
    TEST_ASSERT_EQUAL_FLOAT(-42.0f, a.mx);
}

// ---------------------------------------------------------------- chenh lech %
static void test_diff_pct(void) {
    TEST_ASSERT_EQUAL_FLOAT(0.0f, vtDiffPct(100.0f, 100.0f));
    TEST_ASSERT_EQUAL_FLOAT(10.0f, vtDiffPct(110.0f, 100.0f));
    TEST_ASSERT_EQUAL_FLOAT(-10.0f, vtDiffPct(90.0f, 100.0f));
    TEST_ASSERT_EQUAL_FLOAT(10.0f, vtDiffPct(-110.0f, 100.0f));   // lay DO LON (xoay cw la so am)
}

// Chia cho 0 phai tra 0, khong phai inf / nan.
static void test_diff_pct_moc_khong(void) {
    TEST_ASSERT_EQUAL_FLOAT(0.0f, vtDiffPct(100.0f, 0.0f));
    TEST_ASSERT_EQUAL_FLOAT(0.0f, vtDiffPct(0.0f, 0.0f));
}

// ---------------------------------------------------------------- de xuat V_XE_MAX
// Lay banh CHAM NHAT trong 4 so do roi tru le.
static void test_suggest_vmax_lay_banh_cham_nhat(void) {
    // cham nhat = 200 -> 200 x 95 % = 190
    TEST_ASSERT_EQUAL_INT(190, vtSuggestVmax(260.0f, 250.0f, 200.0f, 240.0f));
    TEST_ASSERT_EQUAL_INT(190, vtSuggestVmax(200.0f, 250.0f, 260.0f, 240.0f));
}

static void test_suggest_vmax_dau_khong_quan_trong(void) {
    // Luot LUI cho toc do am neu nguoi goi khong lay do lon -> ham phai tu lay |.|
    TEST_ASSERT_EQUAL_INT(vtSuggestVmax(260.0f, 250.0f, 200.0f, 240.0f),
                          vtSuggestVmax(260.0f, 250.0f, -200.0f, -240.0f));
}

// Thieu so do (xe khong chay) -> 0 = "khong de xuat gi", KHONG duoc tra so bua.
static void test_suggest_vmax_thieu_so_do(void) {
    TEST_ASSERT_EQUAL_INT(0, vtSuggestVmax(0.0f, 0.0f, 0.0f, 0.0f));
    TEST_ASSERT_EQUAL_INT(0, vtSuggestVmax(250.0f, 250.0f, 250.0f, 0.0f));
}

// Luon nam trong khoang cua lenh `vmax` (de so de xuat go vao duoc ngay).
static void test_suggest_vmax_luon_trong_khoang(void) {
    const int chamQua = vtSuggestVmax(10.0f, 10.0f, 10.0f, 10.0f);
    TEST_ASSERT_EQUAL_INT(VMAX_MIN_MM_S, chamQua);
    const int nhanhQua = vtSuggestVmax(9000.0f, 9000.0f, 9000.0f, 9000.0f);
    TEST_ASSERT_EQUAL_INT(VMAX_MAX_MM_S, nhanhQua);
    TEST_ASSERT_TRUE(vmaxOk(chamQua));
    TEST_ASSERT_TRUE(vmaxOk(nhanhQua));
}

// De xuat phai THAP HON so do duoc (le an toan), khong bao gio bang hay cao hon.
static void test_suggest_vmax_thap_hon_so_do_duoc(void) {
    const float v = 300.0f;
    TEST_ASSERT_TRUE((float)vtSuggestVmax(v, v, v, v) < v);
}

// ---------------------------------------------------------------- de xuat gkcw
// Gyro bao cw NHO hon ccw -> he so phai TANG len dung theo ty le.
static void test_suggest_gkcw_cw_doc_thieu(void) {
    const float k = vtSuggestGkcw(-98.0f, 100.0f, 1.0f);
    TEST_ASSERT_TRUE(k > 1.0f);
    TEST_ASSERT_FLOAT_WITHIN(0.001f, 100.0f / 98.0f, k);
}

// Khoang cua `gkcw` (0,95..1,05) chi bu duoc lech +-5 %: lech 10 % thi de xuat BI KEP, va luc do con
// so khong con dung ty le nua - nguoi doc phai biet dieu do (ghi trong README bai thu).
static void test_suggest_gkcw_lech_qua_5_phan_tram_thi_bi_kep(void) {
    TEST_ASSERT_EQUAL_FLOAT(GYRO_CW_CORR_MAX, vtSuggestGkcw(-90.0f, 100.0f, 1.0f));
}

static void test_suggest_gkcw_hai_chieu_bang_nhau(void) {
    TEST_ASSERT_EQUAL_FLOAT(1.0f, vtSuggestGkcw(-100.0f, 100.0f, 1.0f));
}

// Thieu so do -> GIU he so dang dung, khong duoc tra 0 hay nan.
static void test_suggest_gkcw_thieu_so_do(void) {
    TEST_ASSERT_EQUAL_FLOAT(1.02f, vtSuggestGkcw(0.0f, 100.0f, 1.02f));
    TEST_ASSERT_EQUAL_FLOAT(1.02f, vtSuggestGkcw(-100.0f, 0.0f, 1.02f));
}

// Luon nam trong khoang cua lenh `gkcw` (ke ca khi so do vo ly).
static void test_suggest_gkcw_luon_trong_khoang(void) {
    TEST_ASSERT_EQUAL_FLOAT(GYRO_CW_CORR_MAX, vtSuggestGkcw(-10.0f, 100.0f, 1.0f));
    TEST_ASSERT_EQUAL_FLOAT(GYRO_CW_CORR_MIN, vtSuggestGkcw(-100.0f, 10.0f, 1.0f));
}

// ---------------------------------------------------------------- buoc 5 / 7
static void test_vot_lo(void) {
    TEST_ASSERT_EQUAL_FLOAT(10.0f, vtOvershootPct(220.0f, 200.0f));
    TEST_ASSERT_EQUAL_FLOAT(0.0f, vtOvershootPct(200.0f, 200.0f));
}

// Truot: encoder dem NHIEU hon quang duong that -> so AM.
static void test_truot_banh_quay_truot(void) {
    // ToF: 600 -> 200 mm = xe di that 400 mm; encoder dem 450 mm -> truot -50 mm
    TEST_ASSERT_EQUAL_FLOAT(-50.0f, vtSlipMm(600.0f, 200.0f, 450.0f));
}

static void test_truot_khong_truot(void) {
    TEST_ASSERT_EQUAL_FLOAT(0.0f, vtSlipMm(600.0f, 200.0f, 400.0f));
}

// ---------------------------------------------------------------- ban 1.3.0 hang muc B5
// Vi sao BO dong goi y gkcw o che do `air`: xe KE BANH thi than xe dung yen nen gyro doc 0 do/s o CA HAI
// buoc xoay (so do thuc 28/11: w gyro = -0,0 trong khi encoder bao +-700 - data/2026-11-28 muc 8.1).
// vtSuggestGkcw(0, 0, k) chi tra lai k, tuc dong log do KHONG MANG THONG TIN NAO ca.
static void test_b5_gkcw_voi_so_do_air_khong_cho_them_gi(void) {
    TEST_ASSERT_EQUAL_FLOAT(1.0f, vtSuggestGkcw(0.0f, 0.0f, 1.0f));
    TEST_ASSERT_EQUAL_FLOAT(1.027f, vtSuggestGkcw(-0.0f, 0.0f, 1.027f));
    TEST_ASSERT_EQUAL_FLOAT(1.0f, vtSuggestGkcw(-0.0001f, 0.0001f, 1.0f));
}

// Con tren SAN thi hai chieu deu nhau: luot `vmax 200` ngay 28/11 do duoc 123,5 vs 123,5 do/s -> he so
// de xuat dung 1,000, tuc KHONG co gi phai sua. Luot `vmax 400` lech 0,5 % (172,3 vs 171,4) -> de xuat
// 0,9948: dung la 0,5 %, VA DO CHINH LA LY DO KHONG AP: 0,5 % nho hon sai so cua chinh phep do
// (dat dien thoai lech truc, lay mau khac nhip - xem data/2026-11-28 muc 8.7).
static void test_b5_san_hai_chieu_deu_thi_gkcw_giu_nguyen(void) {
    TEST_ASSERT_FLOAT_WITHIN(0.0005f, 1.0f, vtSuggestGkcw(-123.5f, 123.5f, 1.0f));
    TEST_ASSERT_FLOAT_WITHIN(0.0005f, 0.9948f, vtSuggestGkcw(-172.3f, 171.4f, 1.0f));
    // 0,5 % = nam trong khoang GYRO_CW_CORR_MIN..MAX nen KHONG bi kep - no that su se duoc ap neu go tay.
    TEST_ASSERT_TRUE(vtSuggestGkcw(-172.3f, 171.4f, 1.0f) > GYRO_CW_CORR_MIN);
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_acc_rong);
    RUN_TEST(test_acc_trung_binh_va_bien);
    RUN_TEST(test_acc_mot_mau_dat_ca_min_max);
    RUN_TEST(test_diff_pct);
    RUN_TEST(test_diff_pct_moc_khong);
    RUN_TEST(test_suggest_vmax_lay_banh_cham_nhat);
    RUN_TEST(test_suggest_vmax_dau_khong_quan_trong);
    RUN_TEST(test_suggest_vmax_thieu_so_do);
    RUN_TEST(test_suggest_vmax_luon_trong_khoang);
    RUN_TEST(test_suggest_vmax_thap_hon_so_do_duoc);
    RUN_TEST(test_suggest_gkcw_cw_doc_thieu);
    RUN_TEST(test_suggest_gkcw_lech_qua_5_phan_tram_thi_bi_kep);
    RUN_TEST(test_suggest_gkcw_hai_chieu_bang_nhau);
    RUN_TEST(test_suggest_gkcw_thieu_so_do);
    RUN_TEST(test_suggest_gkcw_luon_trong_khoang);
    RUN_TEST(test_vot_lo);
    RUN_TEST(test_truot_banh_quay_truot);
    RUN_TEST(test_truot_khong_truot);
    RUN_TEST(test_b5_gkcw_voi_so_do_air_khong_cho_them_gi);
    RUN_TEST(test_b5_san_hai_chieu_deu_thi_gkcw_giu_nguyen);
    return UNITY_END();
}
