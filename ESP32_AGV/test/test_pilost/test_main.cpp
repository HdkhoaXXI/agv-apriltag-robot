// test_pilost - LOI phat hien MAT Pi (pilost_core.h; them 2026-11-21, nguoi dung duyet sau khi Pi sap
// luc 21/11 22:33 ma tren xe khong co dau hieu nao).
// NGUONG DOI 300 000 -> 60 000 ms (1 phut) ngay 2026-11-24, ban 5.23 (nguoi dung duyet); TEN `PI_LOST`
// GIU NGUYEN (khong doi thanh UART_LOST, $EVT phia Pi khong doi). Nhip nghi cua coi 100 -> 200 ms.
// Kiem: nguong PI_LOST_MS 1 phut, vao trang thai DUNG MOT LAN, so GIAY mat bao cho $EVT,PI_BACK,
// truong hop CHUA tung nhan khung nao (ESP bat truoc Pi), nhip $PING 10 s cua phien NGHI KHONG bao gia,
// tran millis(), va EP bang `pl test` (ep CHI doi trang thai coi, khong sinh su kien gia).
#include <unity.h>
#include "pilost_core.h"

void setUp() {}
void tearDown() {}

// Mo phong vong loop(): chay tu t0 den t1 (buoc stepMs) voi moc khung hop le cuoi = lastFrameMs.
struct Trace {
    int enter = 0;
    int back = 0;
    uint32_t downSec = 0;   // downSec cua lan `back` gan nhat
};

static Trace run(PiLostMon& s, uint32_t t0, uint32_t t1, uint32_t stepMs, uint32_t lastFrameMs, bool haveFrame) {
    Trace tr;
    // So buoc tinh bang HIEU KHONG DAU -> chay dung ca khi khoang [t0, t1) vong qua tran millis().
    const uint32_t n = (uint32_t)(t1 - t0) / stepMs;
    for (uint32_t i = 0; i < n; i++) {
        const uint32_t t = t0 + i * stepMs;
        PiLostOut o = piLostStep(s, t, lastFrameMs, haveFrame);
        if (o.enterLost) tr.enter++;
        if (o.back) { tr.back++; tr.downSec = o.downSec; }
    }
    return tr;
}

// ---------------------------------------------------------------- 1. nguong, khac watchdog lenh
static void test_nguong() {
    TEST_ASSERT_EQUAL_UINT32(60000u, PI_LOST_MS);             // 1 phut (300 000 -> 60 000 ngay 2026-11-24)
    TEST_ASSERT_TRUE(PI_LOST_MS > CMD_WATCHDOG_MS);           // hai co che khac nhau, khong duoc lan
    // Van phai thua >= 6 lan khoang im lang xau nhat khi Pi SONG (PING 10 s cua phien NGHI)
    TEST_ASSERT_TRUE(PI_LOST_MS >= 6 * 10000u);
    TEST_ASSERT_EQUAL_UINT32(10u, BUZZ_PILOST_ON_MS);         // lv3 cua bang coi 5 muc: 10/200 ms
    TEST_ASSERT_EQUAL_UINT32(200u, BUZZ_PILOST_OFF_MS);
    TEST_ASSERT_EQUAL_UINT32(20000u, PI_LOST_TEST_MS);
}

// ---------------------------------------------------------------- 2. truoc nguong thi chua bao
static void test_truoc_nguong_khong_bao() {
    PiLostMon s;
    Trace tr = run(s, 1000, 1000 + PI_LOST_MS, 100, 1000, true);   // im lang < 1 phut
    TEST_ASSERT_EQUAL_INT(0, tr.enter);
    TEST_ASSERT_FALSE(piLostActive(s));
}

// ---------------------------------------------------------------- 3. dung nguong -> vao DUNG 1 LAN
static void test_vao_trang_thai_mot_lan() {
    PiLostMon s;
    const uint32_t last = 1000;
    // Chay qua nguong 10 phut (thua xa 1 phut): dung 1 lan vao trang thai, khong phat lai moi vong loop.
    Trace tr = run(s, last, last + 600000, 10, last, true);
    TEST_ASSERT_EQUAL_INT(1, tr.enter);
    TEST_ASSERT_EQUAL_INT(0, tr.back);
    TEST_ASSERT_TRUE(s.lost);
    TEST_ASSERT_TRUE(piLostActive(s));
    TEST_ASSERT_EQUAL_UINT32(last, s.silentSinceMs);
}

// ---------------------------------------------------------------- 4. Pi len lai -> PI_BACK + so giay
static void test_pi_back_so_giay() {
    PiLostMon s;
    const uint32_t last = 5000;
    run(s, last, last + 400000, 10, last, true);          // mat Pi
    TEST_ASSERT_TRUE(s.lost);
    // 22 phut sau khung hop le moi den: nowMs = moc khung moi -> im lang 1320 s
    const uint32_t back = last + 1320000;
    PiLostOut o = piLostStep(s, back, back, true);
    TEST_ASSERT_TRUE(o.back);
    TEST_ASSERT_FALSE(o.enterLost);
    TEST_ASSERT_EQUAL_UINT32(1320u, o.downSec);
    TEST_ASSERT_FALSE(s.lost);
    TEST_ASSERT_FALSE(piLostActive(s));
    // Khung ke tiep khong phat lai PI_BACK.
    PiLostOut o2 = piLostStep(s, back + 200, back + 200, true);
    TEST_ASSERT_FALSE(o2.back);
}

// ---------------------------------------------------------------- 5. $PING dinh ky -> khong bao gia
static void test_ping_dinh_ky_khong_bao_gia() {
    PiLostMon s;
    // Phien NGHI: agv-link PING moi 10 s (nghi_ping_s) - truong hop im lang xau nhat khi Pi SONG.
    for (uint32_t t = 0; t < 3600000u; t += 10000u) {
        PiLostOut o = piLostStep(s, t, t, true);   // moi PING cap nhat moc
        TEST_ASSERT_FALSE(o.enterLost);
    }
    TEST_ASSERT_FALSE(s.lost);
}

// ---------------------------------------------------------------- 6. chua tung nhan khung nao
static void test_chua_tung_co_khung() {
    PiLostMon s;
    // ESP bat truoc Pi (hoac Pi khong bao gio len): moc im lang tinh tu luc khoi dong.
    Trace tr1 = run(s, 0, PI_LOST_MS, 100, 0, false);
    TEST_ASSERT_EQUAL_INT(0, tr1.enter);
    PiLostOut o = piLostStep(s, PI_LOST_MS, 0, false);
    TEST_ASSERT_TRUE(o.enterLost);
    TEST_ASSERT_TRUE(s.lost);
    // Pi len lan dau luc 7 phut -> PI_BACK, 420 s.
    PiLostOut o2 = piLostStep(s, 420000, 420000, true);
    TEST_ASSERT_TRUE(o2.back);
    TEST_ASSERT_EQUAL_UINT32(420u, o2.downSec);
}

// ---------------------------------------------------------------- 7. tran millis() (~49,7 ngay)
static void test_tran_millis() {
    PiLostMon s;
    const uint32_t last = 0xFFFFFF00u;                 // sap tran
    Trace tr = run(s, last, last + 600000u, 100, last, true);   // cong vong qua 0
    TEST_ASSERT_EQUAL_INT(1, tr.enter);
    const uint32_t back = last + 600000u;              // da vong qua 0
    PiLostOut o = piLostStep(s, back, back, true);
    TEST_ASSERT_TRUE(o.back);
    TEST_ASSERT_EQUAL_UINT32(600u, o.downSec);
}

// ---------------------------------------------------------------- 8. ep `pl test`
static void test_ep_pl_test() {
    PiLostMon s;
    piLostForce(s, 1000, PI_LOST_TEST_MS);
    TEST_ASSERT_TRUE(piLostActive(s));
    TEST_ASSERT_FALSE(s.lost);                         // ep KHONG lam trang thai THAT doi
    // Trong thoi han ep: khong co su kien nao duoc sinh ra (khong $EVT gia).
    Trace tr = run(s, 1000, 1000 + PI_LOST_TEST_MS, 10, 1000, true);
    TEST_ASSERT_EQUAL_INT(0, tr.enter);
    TEST_ASSERT_EQUAL_INT(0, tr.back);
    TEST_ASSERT_TRUE(piLostActive(s));
    // Het han -> tu thoi.
    piLostStep(s, 1000 + PI_LOST_TEST_MS, 1000 + PI_LOST_TEST_MS, true);
    TEST_ASSERT_FALSE(piLostActive(s));
}

// ---------------------------------------------------------------- 9. `pl none` thoi ep ngay
static void test_ep_thoi_ngay() {
    PiLostMon s;
    piLostForce(s, 500, PI_LOST_TEST_MS);
    TEST_ASSERT_TRUE(piLostActive(s));
    piLostForce(s, 600, 0);
    TEST_ASSERT_FALSE(piLostActive(s));
}

// ---------------------------------------------------------------- 10. so ms im lang (lenh `pl`)
static void test_so_ms_im_lang() {
    TEST_ASSERT_EQUAL_UINT32(2500u, piLostSilentMs(12500, 10000, true));
    TEST_ASSERT_EQUAL_UINT32(12500u, piLostSilentMs(12500, 10000, false));   // chua co khung -> tu 0
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_nguong);
    RUN_TEST(test_truoc_nguong_khong_bao);
    RUN_TEST(test_vao_trang_thai_mot_lan);
    RUN_TEST(test_pi_back_so_giay);
    RUN_TEST(test_ping_dinh_ky_khong_bao_gia);
    RUN_TEST(test_chua_tung_co_khung);
    RUN_TEST(test_tran_millis);
    RUN_TEST(test_ep_pl_test);
    RUN_TEST(test_ep_thoi_ngay);
    RUN_TEST(test_so_ms_im_lang);
    return UNITY_END();
}
