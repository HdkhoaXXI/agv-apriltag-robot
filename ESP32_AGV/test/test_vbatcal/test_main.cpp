// test_vbatcal - nhap diem hieu chuan VBAT_CAL go tay (vbatcal_core.h, FINALFIX muc 2, 2026-11-28).
// Kiem: hang rao dien ap / raw, diem 1 -> diem 2, diem thap hon thanh diem 1, khoang cach >= 200 mV,
// hai diem phai DON DIEU (raw va mV cung chieu), do lai diem gan nhat, bang KHONG doi khi tu choi,
// phep noi suy cua BattCal sau khi nhap, va goi / mo goi khoi NVS.
// Moi con so lay TU HANG SO trong config.h, khong viet cung.
#define BOARD_NEW 1   // can VBAT_CAL_* cua board_new.h cho bai "them diem 2 vao bang board"
#include <string.h>
#include <unity.h>

#include "board.h"
#include "vbatcal_core.h"

void setUp() {}
void tearDown() {}

static const int MV1 = 3600, RAW1 = 2100;        // diem 1 dung de thu (trong 3000..4250)

static void test_hang_rao_dien_ap_raw() {
    BattCal c;
    TEST_ASSERT_EQUAL(VcalRes::BAD_MV, vcalAdd(c, RAW1, VBAT_CAL_MV_MIN - 1));
    TEST_ASSERT_EQUAL(VcalRes::BAD_MV, vcalAdd(c, RAW1, VBAT_CAL_MV_MAX + 1));
    TEST_ASSERT_EQUAL(VcalRes::BAD_MV, vcalAdd(c, RAW1, 0));
    TEST_ASSERT_EQUAL(VcalRes::BAD_RAW, vcalAdd(c, 0, MV1));
    TEST_ASSERT_EQUAL(VcalRes::BAD_RAW, vcalAdd(c, VBAT_CAL_RAW_MAX + 1, MV1));
    TEST_ASSERT_EQUAL(VcalRes::BAD_RAW, vcalAdd(c, -5, MV1));
    TEST_ASSERT_EQUAL(BattCalMode::NOMINAL, c.mode());    // TU CHOI -> bang KHONG doi
}

static void test_diem_1_roi_diem_2() {
    BattCal c;
    TEST_ASSERT_EQUAL(VcalRes::OK_P1, vcalAdd(c, RAW1, MV1));
    TEST_ASSERT_EQUAL(BattCalMode::ONE_POINT, c.mode());
    TEST_ASSERT_EQUAL_INT(RAW1, c.raw1);
    TEST_ASSERT_EQUAL_INT(MV1, c.mv1);

    TEST_ASSERT_EQUAL(VcalRes::OK_P2, vcalAdd(c, RAW1 + 300, MV1 + 500));
    TEST_ASSERT_EQUAL(BattCalMode::TWO_POINT, c.mode());
    TEST_ASSERT_EQUAL_INT(RAW1 + 300, c.raw2);
    TEST_ASSERT_EQUAL_INT(MV1 + 500, c.mv2);
    // Noi suy: dung giua 2 diem
    TEST_ASSERT_INT_WITHIN(1, MV1 + 250, c.toMv(RAW1 + 150));
}

// Diem moi THAP hon diem 1 -> no tro thanh diem 1, diem cu thanh diem 2.
static void test_diem_thap_hon_thanh_diem_1() {
    BattCal c;
    TEST_ASSERT_EQUAL(VcalRes::OK_P1, vcalAdd(c, RAW1, MV1));
    TEST_ASSERT_EQUAL(VcalRes::OK_P2, vcalAdd(c, RAW1 - 250, MV1 - 400));
    TEST_ASSERT_EQUAL(BattCalMode::TWO_POINT, c.mode());
    TEST_ASSERT_EQUAL_INT(RAW1 - 250, c.raw1);
    TEST_ASSERT_EQUAL_INT(MV1 - 400, c.mv1);
    TEST_ASSERT_EQUAL_INT(RAW1, c.raw2);
    TEST_ASSERT_EQUAL_INT(MV1, c.mv2);
}

// Hai diem gan nhau (< VBAT_CAL_MIN_GAP_MV) = DO LAI diem do, khong them diem 2.
static void test_gan_nhau_la_do_lai() {
    BattCal c;
    TEST_ASSERT_EQUAL(VcalRes::OK_P1, vcalAdd(c, RAW1, MV1));
    TEST_ASSERT_EQUAL(VcalRes::REPLACED_P1, vcalAdd(c, RAW1 + 20, MV1 + VBAT_CAL_MIN_GAP_MV - 1));
    TEST_ASSERT_EQUAL(BattCalMode::ONE_POINT, c.mode());
    TEST_ASSERT_EQUAL_INT(RAW1 + 20, c.raw1);
    TEST_ASSERT_EQUAL_INT(MV1 + VBAT_CAL_MIN_GAP_MV - 1, c.mv1);
    // Dung bang khoang cach toi thieu -> thanh diem 2 that
    BattCal d;
    TEST_ASSERT_EQUAL(VcalRes::OK_P1, vcalAdd(d, RAW1, MV1));
    TEST_ASSERT_EQUAL(VcalRes::OK_P2, vcalAdd(d, RAW1 + 150, MV1 + VBAT_CAL_MIN_GAP_MV));
    TEST_ASSERT_EQUAL(BattCalMode::TWO_POINT, d.mode());
}

// raw va mV nguoc chieu nhau (day do / cau chia sai) -> TU CHOI, bang khong doi.
static void test_khong_don_dieu_bi_tu_choi() {
    BattCal c;
    TEST_ASSERT_EQUAL(VcalRes::OK_P1, vcalAdd(c, RAW1, MV1));
    TEST_ASSERT_EQUAL(VcalRes::NOT_MONO, vcalAdd(c, RAW1 - 200, MV1 + 500));   // mV len ma raw xuong
    TEST_ASSERT_EQUAL(BattCalMode::ONE_POINT, c.mode());
    TEST_ASSERT_EQUAL_INT(RAW1, c.raw1);
    TEST_ASSERT_EQUAL_INT(MV1, c.mv1);
    TEST_ASSERT_EQUAL(VcalRes::NOT_MONO, vcalAdd(c, RAW1 + 200, MV1 - 500));   // mV xuong ma raw len
    TEST_ASSERT_EQUAL(BattCalMode::ONE_POINT, c.mode());
}

// Da co 2 diem: nhap them -> THAY diem gan nhat theo dien ap.
static void test_do_lai_diem_gan_nhat() {
    BattCal c;
    TEST_ASSERT_EQUAL(VcalRes::OK_P1, vcalAdd(c, 2000, 3500));
    TEST_ASSERT_EQUAL(VcalRes::OK_P2, vcalAdd(c, 2400, 4100));
    TEST_ASSERT_EQUAL(VcalRes::REPLACED_P1, vcalAdd(c, 2030, 3550));   // gan diem 1
    TEST_ASSERT_EQUAL_INT(2030, c.raw1);
    TEST_ASSERT_EQUAL_INT(3550, c.mv1);
    TEST_ASSERT_EQUAL_INT(2400, c.raw2);
    TEST_ASSERT_EQUAL(VcalRes::REPLACED_P2, vcalAdd(c, 2380, 4050));   // gan diem 2
    TEST_ASSERT_EQUAL_INT(2380, c.raw2);
    TEST_ASSERT_EQUAL_INT(4050, c.mv2);
    TEST_ASSERT_EQUAL(BattCalMode::TWO_POINT, c.mode());
    // Thay diem 1 bang mot so lam bang vi pham don dieu -> TU CHOI, bang khong doi
    TEST_ASSERT_EQUAL(VcalRes::NOT_MONO, vcalAdd(c, 2500, 3560));
    TEST_ASSERT_EQUAL_INT(2030, c.raw1);
    TEST_ASSERT_EQUAL_INT(3550, c.mv1);
}

static void test_vcal_ok_phan_loai() {
    TEST_ASSERT_TRUE(vcalOk(VcalRes::OK_P1));
    TEST_ASSERT_TRUE(vcalOk(VcalRes::OK_P2));
    TEST_ASSERT_TRUE(vcalOk(VcalRes::REPLACED_P1));
    TEST_ASSERT_TRUE(vcalOk(VcalRes::REPLACED_P2));
    TEST_ASSERT_FALSE(vcalOk(VcalRes::BAD_MV));
    TEST_ASSERT_FALSE(vcalOk(VcalRes::BAD_RAW));
    TEST_ASSERT_FALSE(vcalOk(VcalRes::NOT_MONO));
}

// Diem 1 cua board (raw 2199 = 3780 mV, do 2026-11-22) + diem 2 go tay o ~3,5 V.
static void test_them_diem_2_vao_bang_board() {
    BattCal c(VBAT_CAL_RAW1, VBAT_CAL_MV1, VBAT_CAL_RAW2, VBAT_CAL_MV2);
    TEST_ASSERT_EQUAL(BattCalMode::ONE_POINT, c.mode());
    TEST_ASSERT_EQUAL(VcalRes::OK_P2, vcalAdd(c, 2035, 3500));
    TEST_ASSERT_EQUAL(BattCalMode::TWO_POINT, c.mode());
    TEST_ASSERT_EQUAL_INT(2035, c.raw1);
    TEST_ASSERT_EQUAL_INT(3500, c.mv1);
    TEST_ASSERT_EQUAL_INT(VBAT_CAL_RAW1, c.raw2);
    TEST_ASSERT_EQUAL_INT(VBAT_CAL_MV1, c.mv2);
    TEST_ASSERT_EQUAL_INT(VBAT_CAL_MV1, c.toMv(VBAT_CAL_RAW1));
    TEST_ASSERT_EQUAL_INT(3500, c.toMv(2035));
}

// ---------------------------------------------------------------- goi / mo goi NVS
static void test_goi_mo_goi() {
    BattCal c(2035, 3500, 2199, 3780);
    VcalBlob b;
    memset(&b, 0, sizeof(b));
    vcalPack(c, b);
    BattCal out;
    TEST_ASSERT_TRUE(vcalUnpack(b, out));
    TEST_ASSERT_EQUAL_INT(c.raw1, out.raw1);
    TEST_ASSERT_EQUAL_INT(c.mv1, out.mv1);
    TEST_ASSERT_EQUAL_INT(c.raw2, out.raw2);
    TEST_ASSERT_EQUAL_INT(c.mv2, out.mv2);
}

static void test_mo_goi_khoi_la_bi_loai() {
    VcalBlob b;
    memset(&b, 0, sizeof(b));                      // ver 0, bang trong
    BattCal c(1, 2, 3, 4);
    TEST_ASSERT_FALSE(vcalUnpack(b, c));

    vcalPack(BattCal(2035, 3500, 2199, 3780), b);
    b.ver = (uint8_t)(VCAL_BLOB_VER + 1);
    TEST_ASSERT_FALSE(vcalUnpack(b, c));

    vcalPack(BattCal(2035, 3500, 2199, 3780), b);
    b.mv1 = VBAT_CAL_MV_MIN - 1;                   // ngoai khoang
    TEST_ASSERT_FALSE(vcalUnpack(b, c));

    vcalPack(BattCal(2199, 3780, 2035, 3500), b);  // sai thu tu (BattCal se coi la NOMINAL)
    TEST_ASSERT_FALSE(vcalUnpack(b, c));

    vcalPack(BattCal(2035, 3500, 2199, 3780), b);  // khoi dung
    BattCal out;
    TEST_ASSERT_TRUE(vcalUnpack(b, out));
    TEST_ASSERT_EQUAL(BattCalMode::TWO_POINT, out.mode());
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_hang_rao_dien_ap_raw);
    RUN_TEST(test_diem_1_roi_diem_2);
    RUN_TEST(test_diem_thap_hon_thanh_diem_1);
    RUN_TEST(test_gan_nhau_la_do_lai);
    RUN_TEST(test_khong_don_dieu_bi_tu_choi);
    RUN_TEST(test_do_lai_diem_gan_nhat);
    RUN_TEST(test_vcal_ok_phan_loai);
    RUN_TEST(test_them_diem_2_vao_bang_board);
    RUN_TEST(test_goi_mo_goi);
    RUN_TEST(test_mo_goi_khoi_la_bi_loai);
    return UNITY_END();
}
