// test_tofbuzz - coi theo khoang cach ToF (ban 1.5.0) + sua loi nguong ToF ket sau `vtest`.
#include <unity.h>
#include "tof_thr_core.h"
#include "tofbuzz_core.h"

void setUp() {}
void tearDown() {}

// Muc khi TIEN LAI GAN tu xa
static int muc(int mm) { return tofBuzzLevel(-1, mm); }

void test_bang_muc() {
    TEST_ASSERT_EQUAL_INT(3, TOF_BUZZ_LEVELS);
    TEST_ASSERT_EQUAL_UINT32(1000, TOF_BUZZ_PERIOD_MS[0]);
    TEST_ASSERT_EQUAL_UINT32(500, TOF_BUZZ_PERIOD_MS[1]);
    TEST_ASSERT_EQUAL_UINT32(100, TOF_BUZZ_PERIOD_MS[2]);
    TEST_ASSERT_EQUAL_UINT32(30000, TOF_BUZZ_PAUSE_MS);
    TEST_ASSERT_EQUAL_INT(-1, muc(2000));
    TEST_ASSERT_EQUAL_INT(-1, muc(301));
    TEST_ASSERT_EQUAL_INT(0, muc(300));
    TEST_ASSERT_EQUAL_INT(0, muc(201));
    TEST_ASSERT_EQUAL_INT(1, muc(200));
    TEST_ASSERT_EQUAL_INT(1, muc(101));
    TEST_ASSERT_EQUAL_INT(2, muc(100));
    TEST_ASSERT_EQUAL_INT(2, muc(0));
}

void test_vung_tre_3mm() {
    TEST_ASSERT_EQUAL_INT(0, tofBuzzLevel(0, 302));      // chua tat
    TEST_ASSERT_EQUAL_INT(-1, tofBuzzLevel(0, 303));
    TEST_ASSERT_EQUAL_INT(-1, tofBuzzLevel(-1, 301));    // chua keu thi 301 van im
    TEST_ASSERT_EQUAL_INT(1, tofBuzzLevel(1, 202));
    TEST_ASSERT_EQUAL_INT(0, tofBuzzLevel(1, 203));
    TEST_ASSERT_EQUAL_INT(2, tofBuzzLevel(2, 102));
    TEST_ASSERT_EQUAL_INT(1, tofBuzzLevel(2, 103));
    TEST_ASSERT_EQUAL_INT(0, tofBuzzLevel(2, 250));      // lui nhanh: nhay thang ve muc dung
    TEST_ASSERT_EQUAL_INT(-1, tofBuzzLevel(2, 400));
    TEST_ASSERT_EQUAL_INT(2, tofBuzzLevel(0, 90));       // lai gan: len ngay
}

// So ms keu trong [t0, t0 + dur), nav RUN hoac khong
static int onMs(TofBuzz& s, bool run, int mm, uint32_t t0, uint32_t dur, bool paused = false) {
    int n = 0;
    for (uint32_t t = t0; t < t0 + dur; t++) n += tofBuzzTick(s, run, paused, mm, t) ? 1 : 0;
    return n;
}

void test_chu_ky_keu_50_phan_tram() {
    const int mm[] = {250, 150, 50};
    for (int k = 0; k < TOF_BUZZ_LEVELS; k++) {
        TofBuzz s;
        const uint32_t p = TOF_BUZZ_PERIOD_MS[k];
        TEST_ASSERT_TRUE(tofBuzzTick(s, true, false, mm[k], 5000));             // vao muc la keu ngay
        TEST_ASSERT_TRUE(tofBuzzTick(s, true, false, mm[k], 5000 + p / 2 - 1));
        TEST_ASSERT_FALSE(tofBuzzTick(s, true, false, mm[k], 5000 + p / 2));
        TEST_ASSERT_FALSE(tofBuzzTick(s, true, false, mm[k], 5000 + p - 1));
        TEST_ASSERT_TRUE(tofBuzzTick(s, true, false, mm[k], 5000 + p));
        TEST_ASSERT_EQUAL_INT((int)p, onMs(s, true, mm[k], 5000 + p + 1, 2 * p));
    }
}

void test_doi_muc_giua_nhip_khong_cat_tieng() {
    TofBuzz s;
    TEST_ASSERT_TRUE(tofBuzzTick(s, true, false, 250, 0));              // nhip 1000 ms: keu 0..499
    for (uint32_t t = 1; t < 1000; t++)                                  // vat lai gan o ms 200
        TEST_ASSERT_EQUAL(t < 500, tofBuzzTick(s, true, false, t < 200 ? 250 : 50, t));
    for (uint32_t t = 1000; t < 1200; t++)                               // nhip ke: 100 ms
        TEST_ASSERT_EQUAL((t - 1000) % 100 < 50, tofBuzzTick(s, true, false, 50, t));
    for (uint32_t t = 1200; t < 1300; t++)                               // dung dau nhip doi ra xa
        TEST_ASSERT_EQUAL(t < 1250, tofBuzzTick(s, true, false, t == 1200 ? 50 : 250, t));
    TEST_ASSERT_TRUE(tofBuzzTick(s, true, false, 250, 1300));
    TEST_ASSERT_TRUE(tofBuzzTick(s, true, false, 250, 1799));
}

void test_chi_keu_khi_run_va_co_so_do() {
    TofBuzz s;
    TEST_ASSERT_EQUAL_INT(0, onMs(s, false, 210, 0, 3000));             // IDLE / DONE / READY
    TEST_ASSERT_EQUAL_INT(0, onMs(s, true, -1, 3000, 3000));
    TEST_ASSERT_EQUAL_INT(0, onMs(s, true, 310, 6000, 3000));
    TEST_ASSERT_TRUE(onMs(s, true, 210, 9000, 3000) > 0);
    TEST_ASSERT_EQUAL_INT(0, onMs(s, false, 210, 12000, 3000));
}

void test_pause_tof_keu_30_giay() {
    TofBuzz s;
    tofBuzzStopped(s, true, 1000);                                       // true: bo 3 tieng cho de dem
    TEST_ASSERT_EQUAL_INT(2500, onMs(s, false, 250, 1000, 5000, true));
    TEST_ASSERT_EQUAL_INT(0, onMs(s, false, 400, 6000, 2000, true));     // vat ra xa: im
    TEST_ASSERT_TRUE(onMs(s, false, 250, 8000, 2000, true) > 0);         // vao lai trong han: keu
    TEST_ASSERT_TRUE(onMs(s, false, 250, 30000, 1000, true) > 0);        // han 1000 + 30000
    TEST_ASSERT_EQUAL_INT(0, onMs(s, false, 250, 31000, 3000, true));    // qua 30 s: moc KHONG dem lai
    TEST_ASSERT_EQUAL_INT(0, onMs(s, false, 250, 1500, 2000, true));     // millis quay vong: khong song lai
    tofBuzzStopped(s, true, 40000);                                      // dung lan moi: han moi
    TEST_ASSERT_TRUE(onMs(s, false, 250, 40000, 2000, true) > 0);
}

void test_pause_ly_do_khac_im() {
    TofBuzz s;                                                           // PAUSE USER / BUMP / LINK: pausedTof = false
    TEST_ASSERT_EQUAL_INT(0, onMs(s, false, 90, 0, 3000, false));
    tofBuzzStopped(s, true, 3000);
    TEST_ASSERT_EQUAL_INT(0, onMs(s, false, 90, 3000, 3000, false));
    TEST_ASSERT_EQUAL_INT(0, onMs(s, false, -1, 6000, 3000, true));      // PAUSE TOF nhung mat so do
}

void test_ba_tieng_khi_dung_vi_tof() {
    TofBuzz s;
    tofBuzzStopped(s, false, 1000);
    int beeps = 0, on = 0;
    bool prev = false;
    for (uint32_t t = 1000; t < 3000; t++) {
        const bool v = tofBuzzTick(s, false, false, 190, t);    // da PAUSE: khong RUN van keu 3 tieng
        beeps += (v && !prev) ? 1 : 0;
        on += v ? 1 : 0;
        prev = v;
    }
    TEST_ASSERT_EQUAL_INT(3, beeps);
    TEST_ASSERT_EQUAL_INT(300, on);
}

void test_ba_tieng_bi_bo_khi_coi_cao_hon_dang_keu() {
    TofBuzz s;
    tofBuzzStopped(s, true, 1000);
    TEST_ASSERT_EQUAL_INT(0, onMs(s, false, 190, 1000, 2000));
}

// Uu tien: pin nguy kich / mat Pi (keu lien tuc) > pin yeu (chuoi, lap 20 s) > ToF.
void test_uu_tien_va_chen_vao_khoang_lang() {
    TofBuzz tof;
    BuzzSeq crit, low;
    crit.start(BuzzSeq::INFINITE, BUZZ_CRIT_ON_MS, BUZZ_CRIT_OFF_MS, 0);
    for (uint32_t t = 0; t < 3000; t++) {                       // ToF khong bao gio lot vao
        const bool p = crit.tick(t);
        TEST_ASSERT_EQUAL(p, buzzMix(crit.busy(), p, tofBuzzTick(tof, true, false, 190, t)));
    }
    low.start(BUZZ_WARN_BEEPS, BUZZ_WARN_ON_MS, BUZZ_WARN_OFF_MS, 10000);
    const uint32_t chain = BUZZ_WARN_BEEPS * (BUZZ_WARN_ON_MS + BUZZ_WARN_OFF_MS);
    TofBuzz t2;
    int khacTrongChuoi = 0, tofSau = 0;
    for (uint32_t t = 10000; t < 10000 + chain + 2000; t++) {
        const bool p = low.tick(t);
        const bool o = buzzMix(low.busy(), p, tofBuzzTick(t2, true, false, 190, t));
        if (t < 10000 + chain) khacTrongChuoi += o != p;
        else tofSau += o ? 1 : 0;
    }
    TEST_ASSERT_EQUAL_INT(0, khacTrongChuoi);                   // dang phat chuoi pin yeu: pin thang
    TEST_ASSERT_TRUE(tofSau > 500);                             // khoang lang: ToF keu
}

// ---------------------------------------------------------------- lenh `tof buzz`
void test_lenh_thu_bi_tu_choi_khi_run() {
    TofBuzzTest t;
    TEST_ASSERT_FALSE(tofTestStart(t, false, 250, 30, 0, 0));    // dang RUN
    TEST_ASSERT_FALSE(tofTestStart(t, true, -1, 30, 0, 0));      // mat ToF
    TEST_ASSERT_FALSE(tofTestStart(t, true, 250, 0, 0, 0));
    TEST_ASSERT_FALSE(tofTestStart(t, true, 250, 31, 0, 0));
    TEST_ASSERT_FALSE(t.on);
    TEST_ASSERT_TRUE(tofTestStart(t, true, 250, 30, 0, 0));
}

void test_lenh_thu_het_gio_tu_tat() {
    TofBuzzTest t;
    TEST_ASSERT_TRUE(tofTestStart(t, true, 250, 5, 7, 1000));
    TEST_ASSERT_TRUE(tofTestCheck(t, true, 7, 250, 5999) == TofTestEnd::NONE);
    TEST_ASSERT_TRUE(tofTestCheck(t, true, 7, 250, 6000) == TofTestEnd::TIMEOUT);
    TEST_ASSERT_FALSE(t.on);
    TEST_ASSERT_TRUE(tofTestCheck(t, true, 7, 250, 6001) == TofTestEnd::NONE);
}

void test_lenh_nav_va_mat_tof_huy_lenh_thu() {
    TofBuzzTest t;
    tofTestStart(t, true, 250, 30, 7, 0);
    TEST_ASSERT_TRUE(tofTestCheck(t, true, 8, 250, 10) == TofTestEnd::NAV_CMD);    // GOTO / GO / TURN / STOP
    TEST_ASSERT_FALSE(t.on);
    tofTestStart(t, true, 250, 30, 8, 0);
    TEST_ASSERT_TRUE(tofTestCheck(t, false, 8, 250, 10) == TofTestEnd::NAV_CMD);   // vao RUN bang duong khac
    tofTestStart(t, true, 250, 30, 8, 0);
    TEST_ASSERT_TRUE(tofTestCheck(t, true, 8, -1, 10) == TofTestEnd::TOF_LOST);
}

// ---------------------------------------------------------------- loi cu: nguong ket sau vtest
void test_nguong_tof_tra_ve_sau_vtest() {
    TofVCmd v;
    TEST_ASSERT_EQUAL_INT(200, tofStopMmAt(v.get(200)));
    v.set(0);                                                    // `vtest air`
    TEST_ASSERT_EQUAL_INT(170, tofStopMmAt(v.get(200)));
    v.clear();                                                   // finish()
    TEST_ASSERT_EQUAL_INT(200, tofStopMmAt(v.get(200)));
    TEST_ASSERT_EQUAL_INT(208, tofStopMmAt(v.get(250)));         // va theo `vmax` hien hanh
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_bang_muc);
    RUN_TEST(test_vung_tre_3mm);
    RUN_TEST(test_chu_ky_keu_50_phan_tram);
    RUN_TEST(test_doi_muc_giua_nhip_khong_cat_tieng);
    RUN_TEST(test_chi_keu_khi_run_va_co_so_do);
    RUN_TEST(test_pause_tof_keu_30_giay);
    RUN_TEST(test_pause_ly_do_khac_im);
    RUN_TEST(test_lenh_thu_bi_tu_choi_khi_run);
    RUN_TEST(test_lenh_thu_het_gio_tu_tat);
    RUN_TEST(test_lenh_nav_va_mat_tof_huy_lenh_thu);
    RUN_TEST(test_ba_tieng_khi_dung_vi_tof);
    RUN_TEST(test_ba_tieng_bi_bo_khi_coi_cao_hon_dang_keu);
    RUN_TEST(test_uu_tien_va_chen_vao_khoang_lang);
    RUN_TEST(test_nguong_tof_tra_ve_sau_vtest);
    return UNITY_END();
}
