// test_i2chealth - phan loai "DOC DUOC GIA TRI" / "MAT KET NOI" theo tung thiet bi I2C
// (i2c_health_core.h, them 2026-11-24 ban 5.22 PHA A - nguoi dung duyet).
// Kiem: 1-2 loi le KHONG sinh su kien, du I2C_LOST_N lan LIEN TIEP moi MAT, doc duoc 1 lan la VE,
// lan dau doc duoc khong sinh I2C_BACK, dem lien tiep bi xoa khi co 1 lan ok,
// chi phat I2C_LOST DUNG MOT LAN moi lan mat (nhac lai la viec cua moc thoi gian),
// va nhip nhac lai I2C_LOST_REPEAT_MS.
#include <unity.h>
#include "i2c_health_core.h"

// Gia lap 2 hang so cua config.h (file config.h keo theo board.h -> khong dung duoc o test native).
static constexpr int LOST_N = 3;
static constexpr uint32_t REPEAT_MS = 60000;

void setUp() {}
void tearDown() {}

// ---------------------------------------------------------------- 1. loi le KHONG ket luan mat
static void test_loi_le_khong_mat() {
    I2cDevStat s;
    TEST_ASSERT_TRUE(i2cHealthStep(s, true, 0, LOST_N).back == false);   // lan ok dau: khong co I2C_BACK
    TEST_ASSERT_TRUE(s.everOk);
    for (int k = 1; k < LOST_N; k++) {                                   // LOST_N - 1 lan loi
        I2cHealthOut o = i2cHealthStep(s, false, 10 * k, LOST_N);
        TEST_ASSERT_FALSE(o.lost);
        TEST_ASSERT_FALSE(o.back);
        TEST_ASSERT_TRUE(s.present);
    }
    TEST_ASSERT_EQUAL_UINT16(LOST_N - 1, s.nConsecErr);
    // 1 lan doc duoc -> xoa dem lien tiep, van KHONG co su kien (chua tung mat)
    I2cHealthOut o = i2cHealthStep(s, true, 100, LOST_N);
    TEST_ASSERT_FALSE(o.lost);
    TEST_ASSERT_FALSE(o.back);
    TEST_ASSERT_EQUAL_UINT16(0, s.nConsecErr);
    TEST_ASSERT_EQUAL_UINT32(2, s.nOk);
    TEST_ASSERT_EQUAL_UINT32(LOST_N - 1, s.nErr);
}

// ---------------------------------------------------------------- 2. du nguong lien tiep -> MAT, roi VE
static void test_mat_roi_ve() {
    I2cDevStat s;
    i2cHealthStep(s, true, 0, LOST_N);
    I2cHealthOut o;
    for (int k = 1; k <= LOST_N; k++) o = i2cHealthStep(s, false, 10 * k, LOST_N);
    TEST_ASSERT_TRUE(o.lost);                 // dung lan thu LOST_N
    TEST_ASSERT_FALSE(s.present);
    TEST_ASSERT_EQUAL_UINT16(1, s.nLost);
    // loi tiep: KHONG phat lai (chong spam - nhac lai la viec cua i2cHealthRepeat)
    o = i2cHealthStep(s, false, 100, LOST_N);
    TEST_ASSERT_FALSE(o.lost);
    TEST_ASSERT_FALSE(s.present);
    // doc duoc 1 lan -> VE ngay
    o = i2cHealthStep(s, true, 200, LOST_N);
    TEST_ASSERT_TRUE(o.back);
    TEST_ASSERT_FALSE(o.lost);
    TEST_ASSERT_TRUE(s.present);
    TEST_ASSERT_EQUAL_UINT32(200, s.tLastOkMs);
    TEST_ASSERT_EQUAL_UINT32(100, s.tLastErrMs);
}

// ---------------------------------------------------------------- 3. chua bao gio doc duoc
// Thiet bi khong co tren bo / tut day tu luc khoi dong: mat SAU LOST_N lan loi, va khi doc duoc
// lan dau thi KHONG phat I2C_BACK (khong co gi "tro lai").
static void test_chua_bao_gio_ok() {
    I2cDevStat s;
    I2cHealthOut o;
    for (int k = 1; k <= LOST_N; k++) o = i2cHealthStep(s, false, k, LOST_N);
    TEST_ASSERT_TRUE(o.lost);
    TEST_ASSERT_FALSE(s.everOk);
    o = i2cHealthStep(s, true, 500, LOST_N);
    TEST_ASSERT_FALSE(o.back);                // lan dau doc duoc: khong phai "tro lai"
    TEST_ASSERT_TRUE(s.present);
    TEST_ASSERT_TRUE(s.everOk);
}

// ---------------------------------------------------------------- 4. mat 2 lan -> dem nLost
static void test_mat_hai_lan() {
    I2cDevStat s;
    i2cHealthStep(s, true, 0, LOST_N);
    for (int k = 0; k < LOST_N; k++) i2cHealthStep(s, false, 10 + k, LOST_N);
    i2cHealthStep(s, true, 100, LOST_N);
    for (int k = 0; k < LOST_N; k++) i2cHealthStep(s, false, 200 + k, LOST_N);
    TEST_ASSERT_EQUAL_UINT16(2, s.nLost);
    TEST_ASSERT_FALSE(s.present);
}

// ---------------------------------------------------------------- 5. nhip nhac lai (khong spam)
static void test_nhac_lai() {
    uint32_t next = 1000;
    TEST_ASSERT_FALSE(i2cHealthRepeat(next, 999, REPEAT_MS));          // chua den han
    TEST_ASSERT_TRUE(i2cHealthRepeat(next, 1000, REPEAT_MS));          // dung han
    TEST_ASSERT_EQUAL_UINT32(1000 + REPEAT_MS, next);
    TEST_ASSERT_FALSE(i2cHealthRepeat(next, 1000 + REPEAT_MS - 1, REPEAT_MS));
    TEST_ASSERT_TRUE(i2cHealthRepeat(next, 1000 + REPEAT_MS, REPEAT_MS));
    uint32_t n2 = 0;
    TEST_ASSERT_FALSE(i2cHealthRepeat(n2, 123, 0));                    // repeatMs = 0 -> tat han
}

// ---------------------------------------------------------------- 6. lostN khong hop le -> toi thieu 1
static void test_lostn_toi_thieu() {
    I2cDevStat s;
    I2cHealthOut o = i2cHealthStep(s, false, 0, 0);
    TEST_ASSERT_TRUE(o.lost);
    TEST_ASSERT_FALSE(s.present);
}

// ---------------------------------------------------------------- 7. 3 thiet bi doc lap
static void test_doc_lap() {
    I2cDevStat d[(int)I2cDev::COUNT];
    for (int k = 0; k < LOST_N; k++) i2cHealthStep(d[(int)I2cDev::INA], false, k, LOST_N);
    i2cHealthStep(d[(int)I2cDev::MPU], true, 10, LOST_N);
    TEST_ASSERT_FALSE(d[(int)I2cDev::INA].present);
    TEST_ASSERT_TRUE(d[(int)I2cDev::MPU].present);
    TEST_ASSERT_TRUE(d[(int)I2cDev::TOF].present);     // chua co giao dich nao -> coi la CO
    TEST_ASSERT_EQUAL_UINT32(0, d[(int)I2cDev::TOF].nErr);
    TEST_ASSERT_EQUAL_INT(3, (int)I2cDev::COUNT);
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_loi_le_khong_mat);
    RUN_TEST(test_mat_roi_ve);
    RUN_TEST(test_chua_bao_gio_ok);
    RUN_TEST(test_mat_hai_lan);
    RUN_TEST(test_nhac_lai);
    RUN_TEST(test_lostn_toi_thieu);
    RUN_TEST(test_doc_lap);
    return UNITY_END();
}
