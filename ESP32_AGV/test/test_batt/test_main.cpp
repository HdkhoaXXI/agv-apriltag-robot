// test_batt - theo doi ap pin 1S + may trang thai coi (batt_core.h, nguoi dung chot 2026-11-18).
// Kiem: quy doi ADC (he so 1,909), 3 che do hieu chuan (DANH DINH / 1 DIEM / 2 DIEM) + an toan chia 0,
// mau keu (so tieng + thoi luong), chuoi tieng CHI chay 1 lan, tre tro, bo loc BATT_CONFIRM_N lan
// lien tiep, chuyen 3,5 V -> 3,3 V -> hoi phuc, va EP muc bao pin (lenh `bt` cua new_t02_io, 2026-11-18).
// BATT_CRIT_MV doi 3400 -> 3300 mV ngay 2026-11-19 (nguoi dung duyet).
// BATT_WARN_MV doi 3500 -> 3400 mV ngay 2026-11-28 (ban 1.3.0, hang muc C) VA nguong khong con la hang
// so bien dich: battStep() nhan BattThr (lenh `vbat thr <low> <crit>`, luu NVS - vbatthr.h).
// Cac ca thu HANH VI tre tro giu nguyen con so cu bang cach truyen thang BattThr(3500, 3300) - nho the
// chung vua giu y nghia cu, vua la bai thu cho duong nguong go tay.
// MAU COI doi ngay 2026-11-24 (ban 5.23, BANG COI 5 MUC - nguoi dung duyet): BAT1S_LOW 3 -> 5 tieng
// voi nghi 500 -> 300 ms va nhip lap 30 -> 20 s; BAT1S_CRIT 500/500 -> 250/250 ms (phai NHANH hon
// BAT3S_CRIT 500/500 de phan biet duoc bang tai). Cac con so duoi day lay TU HANG SO, khong viet cung.
#include <unity.h>
#include "batt_core.h"

void setUp() {}
void tearDown() {}

// Mo phong vong loop(): chay tu t0 den t1 (buoc 1 ms), tra ve tong so ms coi o muc CAO
// va dem so suon len (= so tieng). Khong co delay o bat ky dau -> giong firmware.
struct BuzzTrace { uint32_t onMs = 0; int beeps = 0; uint32_t firstOn = 0; uint32_t lastOn = 0; };

static BuzzTrace runBuzz(BuzzSeq& b, uint32_t t0, uint32_t t1) {
    BuzzTrace tr;
    bool prev = false;
    for (uint32_t t = t0; t < t1; t++) {
        bool on = b.tick(t);
        if (on) {
            if (tr.onMs == 0) tr.firstOn = t;
            tr.onMs++;
            tr.lastOn = t;
        }
        if (on && !prev) tr.beeps++;
        prev = on;
    }
    return tr;
}

// ---------------------------------------------------------------- 1. quy doi ADC -> dien ap
static void test_gain_1909() {
    // Cau chia R30 = 20k (tren) / R31 = 22k (duoi) -> V_pin = V_chan x 42/22 = x 1,909.
    TEST_ASSERT_FLOAT_WITHIN(0.001f, 1.909f, 42.0f / 22.0f);
    TEST_ASSERT_EQUAL_INT32(3501, battPinMvToBattMv(1834, 42.0f / 22.0f));   // 1834 x 1,9091 = 3501,3
    TEST_ASSERT_EQUAL_INT32(3499, battPinMvToBattMv(1833, 42.0f / 22.0f));   // nguong 3,50 V ~ raw-mV 1833
    TEST_ASSERT_EQUAL_INT32(4200, battPinMvToBattMv(2200, 42.0f / 22.0f));   // pin day
    TEST_ASSERT_EQUAL_INT32(1781, battPinMvToBattMv(933, 1.909f));
    TEST_ASSERT_EQUAL_INT32(0, battPinMvToBattMv(0, 1.909f));
}

static void test_cal_2diem() {
    BattCal none;                                   // chua dien so -> khong duoc dung
    TEST_ASSERT_FALSE(none.valid());
    TEST_ASSERT_TRUE(none.mode() == BattCalMode::NOMINAL);
    BattCal bad{2000, 3400, 1000, 4200};            // raw2 <= raw1 -> bo CA BANG, ve danh dinh
    TEST_ASSERT_FALSE(bad.valid());
    TEST_ASSERT_TRUE(bad.mode() == BattCalMode::NOMINAL);
    TEST_ASSERT_EQUAL_INT32(0, bad.toMv(2000));     // che do danh dinh -> toMv khong dung
    BattCal bad2{2000, 3400, 2200, 3300};           // mv2 <= mv1 -> cung bo
    TEST_ASSERT_TRUE(bad2.mode() == BattCalMode::NOMINAL);
    BattCal c{1780, 3400, 2200, 4200};              // 2 diem do bang dong ho
    TEST_ASSERT_TRUE(c.valid());
    TEST_ASSERT_TRUE(c.mode() == BattCalMode::TWO_POINT);
    TEST_ASSERT_EQUAL_INT32(3400, c.toMv(1780));
    TEST_ASSERT_EQUAL_INT32(4200, c.toMv(2200));
    TEST_ASSERT_EQUAL_INT32(3800, c.toMv(1990));    // giua 2 diem (tuyen tinh)
    TEST_ASSERT_EQUAL_INT32(3019, c.toMv(1580));    // ngoai suy duoi
    TEST_ASSERT_EQUAL_STRING("2 DIEM", battCalModeName(c.mode()));
}

// Che do 1 DIEM: ti le qua goc mV = raw x MV1 / RAW1 (so do dong ho 2026-11-18: raw 2251 = 3720 mV).
static void test_cal_1diem() {
    BattCal c{2251, 3720, 0, 0};
    TEST_ASSERT_TRUE(c.mode() == BattCalMode::ONE_POINT);
    TEST_ASSERT_TRUE(c.valid());
    TEST_ASSERT_EQUAL_STRING("1 DIEM", battCalModeName(c.mode()));
    TEST_ASSERT_INT32_WITHIN(2, 3720, c.toMv(2251));           // dung diem do: 2251 -> 3720 +- 2 mV
    TEST_ASSERT_INT32_WITHIN(2, 3718, c.toMv(2250));           // 2250 x 3720 / 2251 = 3718,3
    TEST_ASSERT_INT32_WITHIN(2, 3723, c.toMv(2252));
    // Ti le qua goc: raw gap doi -> mV gap doi; muc 3500 mV ~ raw 2118
    TEST_ASSERT_INT32_WITHIN(3, 7440, c.toMv(4502));
    TEST_ASSERT_INT32_WITHIN(3, 3500, c.toMv(2118));
    // So do danh dinh (x1,909) doc CAO hon thuc ~121 mV o pin -> bang 1 diem phai thap hon
    TEST_ASSERT_TRUE(c.toMv(2251) < battPinMvToBattMv(2013, 42.0f / 22.0f));
}

// An toan: raw 0 / raw am / thieu so -> khong chia 0, khong tran.
static void test_cal_an_toan() {
    BattCal one{2251, 3720, 0, 0};
    TEST_ASSERT_EQUAL_INT32(0, one.toMv(0));                   // raw 0
    TEST_ASSERT_EQUAL_INT32(0, one.toMv(-5));                  // raw am
    BattCal zeroRaw{0, 3720, 0, 0};                            // RAW1 = 0 -> KHONG chia 0
    TEST_ASSERT_TRUE(zeroRaw.mode() == BattCalMode::NOMINAL);
    TEST_ASSERT_EQUAL_INT32(0, zeroRaw.toMv(2251));
    BattCal negRaw{-10, 3720, 0, 0};
    TEST_ASSERT_TRUE(negRaw.mode() == BattCalMode::NOMINAL);
    BattCal zeroMv{2251, 0, 0, 0};                             // thieu MV1 -> danh dinh
    TEST_ASSERT_TRUE(zeroMv.mode() == BattCalMode::NOMINAL);
    BattCal only2{0, 0, 2251, 3720};                           // chi co diem 2 -> danh dinh
    TEST_ASSERT_TRUE(only2.mode() == BattCalMode::NOMINAL);
    BattCal same{2251, 3720, 2251, 3720};                      // 2 diem trung nhau -> khong chia 0
    TEST_ASSERT_TRUE(same.mode() == BattCalMode::NOMINAL);
    TEST_ASSERT_EQUAL_STRING("DANH DINH", battCalModeName(BattCalMode::NOMINAL));
}

// ---------------------------------------------------------------- 2. mau keu
// Tong do dai chuoi tieng muc LOW: n x ON + (n-1) x OFF.
static constexpr uint32_t WARN_CHAIN_MS = BUZZ_WARN_BEEPS * BUZZ_WARN_ON_MS
                                          + (BUZZ_WARN_BEEPS - 1) * BUZZ_WARN_OFF_MS;
static constexpr int CRIT_CYCLES_10S = (int)(10000u / (BUZZ_CRIT_ON_MS + BUZZ_CRIT_OFF_MS));

static void test_mau_canh_bao_3_tieng() {
    BuzzSeq b;
    b.start(BUZZ_WARN_BEEPS, BUZZ_WARN_ON_MS, BUZZ_WARN_OFF_MS, 1000);
    TEST_ASSERT_TRUE(b.busy());
    BuzzTrace tr = runBuzz(b, 1000, 1000 + 5000);
    TEST_ASSERT_EQUAL_INT(5, tr.beeps);                                  // dung 5 tieng (3 -> 5 ngay 2026-11-24)
    TEST_ASSERT_EQUAL_INT(BUZZ_WARN_BEEPS, tr.beeps);
    TEST_ASSERT_EQUAL_UINT32(BUZZ_WARN_BEEPS * BUZZ_WARN_ON_MS, tr.onMs);
    TEST_ASSERT_EQUAL_UINT32(1000, tr.firstOn);
    // 5 tieng 200 ms, nghi 300 ms -> chuoi dai 5 x 200 + 4 x 300 = 2200 ms
    TEST_ASSERT_EQUAL_UINT32(2200u, WARN_CHAIN_MS);
    TEST_ASSERT_EQUAL_UINT32(1000 + WARN_CHAIN_MS - 1, tr.lastOn);
    TEST_ASSERT_FALSE(b.busy());                                         // da tu dung, KHONG lap lai
    BuzzTrace tr2 = runBuzz(b, 6000, 20000);
    TEST_ASSERT_EQUAL_INT(0, tr2.beeps);                                 // chuoi tieng chi chay 1 lan
    TEST_ASSERT_EQUAL_UINT32(0, tr2.onMs);
}

static void test_mau_nguy_kich_lien_tuc() {
    BuzzSeq b;
    b.start(BuzzSeq::INFINITE, BUZZ_CRIT_ON_MS, BUZZ_CRIT_OFF_MS, 0);
    BuzzTrace tr = runBuzz(b, 0, 10000);                                 // 10 s = 20 chu ky 0,5 s
    TEST_ASSERT_EQUAL_INT(20, CRIT_CYCLES_10S);
    TEST_ASSERT_EQUAL_INT(CRIT_CYCLES_10S, tr.beeps);
    TEST_ASSERT_EQUAL_UINT32(CRIT_CYCLES_10S * BUZZ_CRIT_ON_MS, tr.onMs);   // duty 50 %
    TEST_ASSERT_TRUE(b.busy());                                          // keu den khi stop()
    b.stop();
    TEST_ASSERT_FALSE(b.tick(10001));
    TEST_ASSERT_EQUAL_INT(0, runBuzz(b, 10001, 20000).beeps);
}

static void test_tick_khong_chan_khi_goi_tre() {
    BuzzSeq b;
    b.start(BUZZ_WARN_BEEPS, BUZZ_WARN_ON_MS, BUZZ_WARN_OFF_MS, 0);
    TEST_ASSERT_FALSE(b.tick(3000));          // nhay thang qua ca chuoi: tra ve ngay, khong treo
    TEST_ASSERT_FALSE(b.busy());
    BuzzSeq c;
    c.start(BuzzSeq::INFINITE, BUZZ_CRIT_ON_MS, BUZZ_CRIT_OFF_MS, 0);
    c.tick(3600000);                          // 1 gio sau: vong `for` co chan hau, van con keu
    TEST_ASSERT_TRUE(c.busy());
}

// ---------------------------------------------------------------- 3. loc + muc + tre tro
// Nap cung mot muc ap n lan (mo phong n lan doc ADC cach nhau BATT_READ_PERIOD_MS).
static BattOut feed(BattMon& s, int32_t mv, int n, const BattThr& t = BattThr()) {
    BattOut o;
    for (int k = 0; k < n; k++) o = battStep(s, mv, t);
    return o;
}

// Nguong CU (truoc 2026-11-28), dung lai de cac ca tre tro giu nguyen con so.
static const BattThr THR_CU(3500, 3300);

static void test_nguong_va_so_lan_lien_tiep() {
    BattMon s;
    TEST_ASSERT_EQUAL_INT(5, BATT_CONFIRM_N);
    TEST_ASSERT_EQUAL_INT(3400, BATT_WARN_MV);          // 3500 -> 3400 ngay 2026-11-28
    TEST_ASSERT_EQUAL_INT(3300, BATT_CRIT_MV);
    TEST_ASSERT_TRUE(BATT_CRIT_MV < BATT_WARN_MV);
    // Vung tre VUA KHIT (3300 + 100 = 3400): roi CRIT o dung nguong WARN -> ve WARN, khong nhay ve OK.
    TEST_ASSERT_TRUE(BATT_CRIT_MV + BATT_HYST_MV <= BATT_WARN_MV);
    TEST_ASSERT_EQUAL_INT(100, BATT_HYST_MV);
    TEST_ASSERT_EQUAL_INT(3500, BATT_CLEAR_MV);         // = WARN + tre tro (truoc day 3600)
    // 4 lan duoi nguong = CHUA bao (chong bao gia)
    BattOut o = feed(s, 3390, BATT_CONFIRM_N - 1);
    TEST_ASSERT_FALSE(o.changed());
    TEST_ASSERT_TRUE(o.level == BattLevel::OK);
    o = battStep(s, 3390);                              // lan thu 5 -> bao
    TEST_ASSERT_TRUE(o.enterWarn);
    TEST_ASSERT_TRUE(o.level == BattLevel::WARN);
    TEST_ASSERT_EQUAL_INT32(3390, s.mv);
}

static void test_sut_ap_tuc_thoi_khong_bao() {
    BattMon s;
    feed(s, 3800, 10);                                  // pin tot
    for (int k = 0; k < 20; k++) {
        // motor keo dong: 2 lan doc tut xuong 3,20 V roi hoi ngay -> KHONG duoc bao
        TEST_ASSERT_FALSE(battStep(s, 3200).changed());
        TEST_ASSERT_FALSE(battStep(s, 3200).changed());
        TEST_ASSERT_FALSE(battStep(s, 3800).changed());
        TEST_ASSERT_FALSE(battStep(s, 3800).changed());
    }
    TEST_ASSERT_TRUE(s.level == BattLevel::OK);
    // 4 lan lien tiep van chua du, lan thu 5 moi bao (va bao thang CRIT vi 3200 < 3300)
    feed(s, 3200, BATT_CONFIRM_N - 1);
    TEST_ASSERT_TRUE(s.level == BattLevel::OK);
    TEST_ASSERT_TRUE(battStep(s, 3200).enterCrit);
}

static void test_tre_tro_khong_keu_lien_hoi() {
    BattMon s;
    BuzzSeq b;
    feed(s, 3800, BATT_CONFIRM_N, THR_CU);
    battApplyBuzz(b, feed(s, 3480, BATT_CONFIRM_N, THR_CU), 0);  // vao WARN -> 3 tieng
    TEST_ASSERT_TRUE(s.level == BattLevel::WARN);
    TEST_ASSERT_EQUAL_INT(BUZZ_WARN_BEEPS, runBuzz(b, 0, 5000).beeps);
    // Ap dao quanh nguong 3500 (3480 <-> 3550): 3550 CHUA du 3600 -> khong hoi phuc, khong keu lai
    int beeps = 0;
    for (int k = 0; k < 50; k++) {
        battApplyBuzz(b, battStep(s, 3550, THR_CU), 10000 + k * 400);
        beeps += runBuzz(b, 10000 + k * 400, 10000 + k * 400 + 200).beeps;
        battApplyBuzz(b, battStep(s, 3480, THR_CU), 10000 + k * 400 + 200);
        beeps += runBuzz(b, 10000 + k * 400 + 200, 10000 + k * 400 + 400).beeps;
    }
    TEST_ASSERT_EQUAL_INT(0, beeps);                     // khong keu lien hoi
    TEST_ASSERT_TRUE(s.level == BattLevel::WARN);
    // Chi khi len >= 3500 + 100 = 3600 du BATT_CONFIRM_N lan moi hoi phuc
    feed(s, 3600, BATT_CONFIRM_N - 1, THR_CU);
    TEST_ASSERT_TRUE(s.level == BattLevel::WARN);
    BattOut o = battStep(s, 3600, THR_CU);
    TEST_ASSERT_TRUE(o.recovered);
    TEST_ASSERT_TRUE(o.level == BattLevel::OK);
    battApplyBuzz(b, o, 30000);
    TEST_ASSERT_FALSE(b.busy());                         // hoi phuc -> im coi
    // Tut lai duoi nguong -> duoc bao lai (lan nua) sau khi da hoi tren nguong + tre tro
    battApplyBuzz(b, feed(s, 3480, BATT_CONFIRM_N, THR_CU), 31000);
    TEST_ASSERT_TRUE(s.level == BattLevel::WARN);
    TEST_ASSERT_EQUAL_INT(BUZZ_WARN_BEEPS, runBuzz(b, 31000, 36000).beeps);
}

// Ca nay chay voi NGUONG CU 3500 / 3300 (THR_CU) - vua giu nguyen y nghia tu 2026-11-19, vua la bai
// thu cho duong nguong go tay cua `vbat thr`.
static void test_chuyen_35_33_hoi_phuc() {
    BattMon s;
    BuzzSeq b;
    feed(s, 3800, BATT_CONFIRM_N, THR_CU);

    // 3,50 V -> WARN: 5 tieng 200/300, xong thi im
    BattOut o = feed(s, 3500, BATT_CONFIRM_N, THR_CU);
    TEST_ASSERT_TRUE(o.enterWarn);
    battApplyBuzz(b, o, 0);
    TEST_ASSERT_EQUAL_INT(BUZZ_WARN_BEEPS, runBuzz(b, 0, 4000).beeps);
    TEST_ASSERT_FALSE(b.busy());

    // 3,30 V -> CRIT (bien TREN nguong moi: 3300 <= BATT_CRIT_MV): keu lien tuc 0,5 s / chu ky
    o = feed(s, 3300, BATT_CONFIRM_N, THR_CU);
    TEST_ASSERT_TRUE(o.enterCrit);
    TEST_ASSERT_TRUE(o.level == BattLevel::CRIT);
    battApplyBuzz(b, o, 4000);
    BuzzTrace tr = runBuzz(b, 4000, 14000);
    TEST_ASSERT_EQUAL_INT(CRIT_CYCLES_10S, tr.beeps);
    TEST_ASSERT_TRUE(b.busy());

    // Hoi len 3,40 V (= CRIT 3300 + tre tro 100) -> roi CRIT nhung van yeu -> ve WARN, keu lai 5 tieng roi im
    o = feed(s, 3400, BATT_CONFIRM_N, THR_CU);
    TEST_ASSERT_TRUE(o.enterWarn);
    TEST_ASSERT_TRUE(o.level == BattLevel::WARN);
    battApplyBuzz(b, o, 14000);
    TEST_ASSERT_EQUAL_INT(BUZZ_WARN_BEEPS, runBuzz(b, 14000, 18000).beeps);
    TEST_ASSERT_FALSE(b.busy());

    // Hoi len 3,60 V -> OK, im hoan toan
    o = feed(s, 3600, BATT_CONFIRM_N, THR_CU);
    TEST_ASSERT_TRUE(o.recovered);
    battApplyBuzz(b, o, 18000);
    TEST_ASSERT_EQUAL_INT(0, runBuzz(b, 18000, 30000).beeps);
}

static void test_tut_sau_khi_warn_thanh_crit() {
    BattMon s;
    BuzzSeq b;
    battApplyBuzz(b, feed(s, 3350, BATT_CONFIRM_N), 0);   // WARN (3350 <= 3400 moi, > 3300)
    TEST_ASSERT_TRUE(s.level == BattLevel::WARN);
    runBuzz(b, 0, 3000);
    TEST_ASSERT_FALSE(b.busy());
    battApplyBuzz(b, feed(s, 3290, BATT_CONFIRM_N), 3000); // -> CRIT, keu mai
    TEST_ASSERT_TRUE(s.level == BattLevel::CRIT);
    TEST_ASSERT_EQUAL_INT(6 * CRIT_CYCLES_10S, runBuzz(b, 3000, 63000).beeps);   // 60 s
    TEST_ASSERT_TRUE(b.busy());
}

// 3350 mV = GIUA 2 nguong (3300 < 3350 <= 3400) -> phai la WARN, KHONG duoc CRIT.
// Voi nguong CRIT cu 3400 thi muc nay la CRIT - ca nay chot viec doi 3400 -> 3300 (2026-11-19);
// no van dung sau khi nguong canh bao doi 3500 -> 3400 (2026-11-28).
static void test_3350_la_warn_khong_crit() {
    BattMon s;
    BuzzSeq b;
    feed(s, 3800, BATT_CONFIRM_N);
    BattOut o = feed(s, 3350, BATT_CONFIRM_N - 1);        // chua du so lan lien tiep
    TEST_ASSERT_FALSE(o.changed());
    o = battStep(s, 3350);                                // lan thu 5 -> bao WARN
    TEST_ASSERT_TRUE(o.enterWarn);
    TEST_ASSERT_FALSE(o.enterCrit);
    TEST_ASSERT_TRUE(o.level == BattLevel::WARN);
    TEST_ASSERT_TRUE(s.level == BattLevel::WARN);
    // Mau coi phai la chuoi tieng DUNG MOT LAN (khong phai keu lien tuc cua CRIT)
    battApplyBuzz(b, o, 0);
    BuzzTrace tr = runBuzz(b, 0, 10000);
    TEST_ASSERT_EQUAL_INT(BUZZ_WARN_BEEPS, tr.beeps);
    TEST_ASSERT_EQUAL_UINT32(BUZZ_WARN_BEEPS * BUZZ_WARN_ON_MS, tr.onMs);
    TEST_ASSERT_FALSE(b.busy());
    // Giu 3350 mV mai mai van la WARN
    for (int k = 0; k < 50; k++) TEST_ASSERT_FALSE(battStep(s, 3350).changed());
    TEST_ASSERT_TRUE(s.level == BattLevel::WARN);
    // Chi tut xuong <= 3300 moi thanh CRIT
    TEST_ASSERT_TRUE(feed(s, 3300, BATT_CONFIRM_N).enterCrit);
    TEST_ASSERT_TRUE(s.level == BattLevel::CRIT);
}


// ---------------------------------------------------------------- 3b. ban 1.3.0 hang muc C: nguong
// (1) Mac dinh moi 3400 / 3300 mV (nguoi dung duyet 2026-11-28).
// Ca QUYET DINH: 3450 mV truoc day la WARN (<= 3500), nay phai la OK - day chinh la cho coi thoi keu
// gan nhu suot luot chay.
static void test_mac_dinh_moi_3400() {
    BattMon s;
    feed(s, 3800, BATT_CONFIRM_N);
    for (int k = 0; k < 20; k++) TEST_ASSERT_FALSE(battStep(s, 3450).changed());
    TEST_ASSERT_TRUE(s.level == BattLevel::OK);          // 3450 > 3400 -> IM
    // Dung nguong CU thi cung so do do lai la WARN - chenh lech la CO Y, khong phai lech test.
    BattMon s2;
    feed(s2, 3800, BATT_CONFIRM_N, THR_CU);
    TEST_ASSERT_TRUE(feed(s2, 3450, BATT_CONFIRM_N, THR_CU).enterWarn);
    // Bien tren cua nguong moi: dung 3400 mV la WARN
    BattMon s3;
    feed(s3, 3800, BATT_CONFIRM_N);
    BattOut o = feed(s3, 3400, BATT_CONFIRM_N);
    TEST_ASSERT_TRUE(o.enterWarn);
    TEST_ASSERT_FALSE(o.enterCrit);
    // Hoi phuc nay can >= 3400 + 100 = 3500 (BATT_CLEAR_MV), 3450 KHONG du
    feed(s3, 3450, 20);
    TEST_ASSERT_TRUE(s3.level == BattLevel::WARN);
    TEST_ASSERT_TRUE(feed(s3, 3500, BATT_CONFIRM_N).recovered);
}

// (2) Hang rao cua lenh `vbat thr <low> <crit>`: 3100 <= crit < low <= 3700, low - crit >= 50.
static void test_hang_rao_vbat_thr() {
    TEST_ASSERT_EQUAL_INT(3100, VBAT_THR_MIN_MV);
    TEST_ASSERT_EQUAL_INT(3700, VBAT_THR_MAX_MV);
    TEST_ASSERT_EQUAL_INT(50, VBAT_THR_MIN_GAP_MV);
    TEST_ASSERT_TRUE(battThrOk(BATT_WARN_MV, BATT_CRIT_MV));   // mac dinh phai qua duoc hang rao
    TEST_ASSERT_TRUE(battThrOk(3500, 3300));                   // bo cu
    TEST_ASSERT_TRUE(battThrOk(3700, 3100));                   // dung 2 bien
    TEST_ASSERT_TRUE(battThrOk(3350, 3300));                   // cach dung 50 mV
    TEST_ASSERT_FALSE(battThrOk(3340, 3300));                  // cach 40 mV - qua gan
    TEST_ASSERT_FALSE(battThrOk(3300, 3300));                  // bang nhau
    TEST_ASSERT_FALSE(battThrOk(3300, 3400));                  // nguoc thu tu
    TEST_ASSERT_FALSE(battThrOk(3701, 3300));                  // low vuot tran
    TEST_ASSERT_FALSE(battThrOk(3400, 3099));                  // crit duoi san (Pi sap nguon o vung nay)
    TEST_ASSERT_FALSE(battThrOk(999999L, 3300));               // go nham so rat lon - khong tran int
    TEST_ASSERT_FALSE(battThrOk(0, 0));
    TEST_ASSERT_FALSE(battThrOk(-3400, -3300));
}

// (3) Nguong go tay doi THAT su hanh vi loc (khong phai chi doi dong in).
static void test_nguong_go_tay_doi_hanh_vi() {
    const BattThr t(3700, 3600);
    BattMon s;
    feed(s, 3800, BATT_CONFIRM_N, t);
    TEST_ASSERT_TRUE(s.level == BattLevel::OK);
    TEST_ASSERT_TRUE(feed(s, 3650, BATT_CONFIRM_N, t).enterWarn);    // 3650 <= 3700
    TEST_ASSERT_TRUE(feed(s, 3600, BATT_CONFIRM_N, t).enterCrit);    // 3600 <= 3600
    // Tre tro 100 mV GIU NGUYEN: roi CRIT can >= 3700, nhung do dung bang nguong WARN -> ve WARN
    BattOut o = feed(s, 3700, BATT_CONFIRM_N, t);
    TEST_ASSERT_TRUE(o.enterWarn);
    TEST_ASSERT_TRUE(o.level == BattLevel::WARN);
    TEST_ASSERT_TRUE(feed(s, 3800, BATT_CONFIRM_N, t).recovered);    // >= 3700 + 100
    // Cung so do 3650 mV: voi nguong MAC DINH thi la OK hoan toan (bang chung nguong co tac dung).
    BattMon s2;
    feed(s2, 3800, BATT_CONFIRM_N);
    for (int k = 0; k < 20; k++) TEST_ASSERT_FALSE(battStep(s2, 3650).changed());
    TEST_ASSERT_TRUE(s2.level == BattLevel::OK);
}

// (4) Hai nguong cach nhau dung 50 mV (nho hon tre tro 100 mV) van KHONG lam may trang thai tac:
// roi CRIT o 3400 thi nguong WARN la 3350 nen xe nam o WARN, chi im khi >= 3450.
static void test_nguong_sat_nhau_van_chay_dung() {
    const BattThr t(3350, 3300);
    BattMon s;
    feed(s, 3800, BATT_CONFIRM_N, t);
    TEST_ASSERT_TRUE(feed(s, 3300, BATT_CONFIRM_N, t).enterCrit);
    BattOut o = feed(s, 3400, BATT_CONFIRM_N, t);
    TEST_ASSERT_TRUE(o.enterWarn);                      // >= 3300 + 100 nhung chua >= 3350 + 100
    TEST_ASSERT_TRUE(o.level == BattLevel::WARN);
    feed(s, 3440, 20, t);
    TEST_ASSERT_TRUE(s.level == BattLevel::WARN);
    TEST_ASSERT_TRUE(feed(s, 3450, BATT_CONFIRM_N, t).recovered);
}

// ---------------------------------------------------------------- 4. ep muc bao pin (lenh `bt` t02_io)
static void test_ep_muc_mau_coi() {
    BattForce f;
    BuzzSeq b;
    TEST_ASSERT_FALSE(f.on);
    // bt low -> dung mau canh bao: 5 tieng 200/300 ms roi im
    BattOut o = battForceSet(f, BattLevel::WARN, 1000, BATT_FORCE_TTL_MS);
    TEST_ASSERT_TRUE(f.on);
    TEST_ASSERT_TRUE(o.enterWarn);
    TEST_ASSERT_TRUE(o.level == BattLevel::WARN);
    battApplyBuzz(b, o, 1000);
    BuzzTrace tr = runBuzz(b, 1000, 6000);
    TEST_ASSERT_EQUAL_INT(BUZZ_WARN_BEEPS, tr.beeps);
    TEST_ASSERT_EQUAL_UINT32(BUZZ_WARN_BEEPS * BUZZ_WARN_ON_MS, tr.onMs);
    // bt crit -> keu lien tuc chu ky 0,5 s
    o = battForceSet(f, BattLevel::CRIT, 6000, BATT_FORCE_TTL_MS);
    TEST_ASSERT_TRUE(o.enterCrit);
    battApplyBuzz(b, o, 6000);
    TEST_ASSERT_EQUAL_INT(CRIT_CYCLES_10S, runBuzz(b, 6000, 16000).beeps);
    TEST_ASSERT_TRUE(b.busy());
    // bt none -> thoi ep, im coi
    o = battForceSet(f, BattLevel::OK, 16000, BATT_FORCE_TTL_MS);
    TEST_ASSERT_FALSE(f.on);
    TEST_ASSERT_TRUE(o.recovered);
    battApplyBuzz(b, o, 16000);
    TEST_ASSERT_FALSE(b.busy());
    TEST_ASSERT_EQUAL_INT(0, runBuzz(b, 16000, 30000).beeps);
    // bt none khi dang khong ep -> khong bao gi
    TEST_ASSERT_FALSE(battForceSet(f, BattLevel::OK, 30000, BATT_FORCE_TTL_MS).changed());
}

static void test_ep_muc_tu_het_han() {
    BattForce f;
    battForceSet(f, BattLevel::CRIT, 1000, BATT_FORCE_TTL_MS);
    TEST_ASSERT_EQUAL_UINT32(70000, BATT_FORCE_TTL_MS);   // 30 -> 70 s ngay 2026-11-21 (nguoi dung duyet)
    // Ep phai du dai de nghe >= 2 lan nhac lai 3 tieng WARN (nhip lap o battery.cpp).
    TEST_ASSERT_TRUE(BATT_FORCE_TTL_MS > 2 * BUZZ_WARN_REPEAT_MS);
    TEST_ASSERT_EQUAL_UINT32(20000u, BUZZ_WARN_REPEAT_MS);   // 30 -> 20 s ngay 2026-11-24 (ban 5.23)
    TEST_ASSERT_FALSE(battForceExpired(f, 1000));
    TEST_ASSERT_FALSE(battForceExpired(f, 1000 + BATT_FORCE_TTL_MS - 1));
    TEST_ASSERT_TRUE(f.on);
    TEST_ASSERT_TRUE(battForceExpired(f, 1000 + BATT_FORCE_TTL_MS));   // dung 1 lan
    TEST_ASSERT_FALSE(f.on);
    TEST_ASSERT_FALSE(battForceExpired(f, 1000 + BATT_FORCE_TTL_MS + 5000));
    // ttl = 0 -> khong tu het han (giu ep den khi `bt none`)
    battForceSet(f, BattLevel::WARN, 0, 0);
    TEST_ASSERT_FALSE(battForceExpired(f, 3600000));
    TEST_ASSERT_TRUE(f.on);
}

// Ep KHONG duoc sua so do / muc that: battStep van chay nguyen nhu cu.
static void test_ep_khong_doi_so_do_that() {
    BattMon s;
    BattForce f;
    feed(s, 3800, BATT_CONFIRM_N);
    battForceSet(f, BattLevel::CRIT, 0, BATT_FORCE_TTL_MS);
    for (int k = 0; k < 10; k++) TEST_ASSERT_FALSE(battStep(s, 3800).changed());
    TEST_ASSERT_TRUE(s.level == BattLevel::OK);          // muc THAT van OK du dang ep CRIT
    TEST_ASSERT_EQUAL_INT32(3800, s.mv);
    TEST_ASSERT_TRUE(f.level == BattLevel::CRIT);
    battForceSet(f, BattLevel::OK, 0, BATT_FORCE_TTL_MS);
    TEST_ASSERT_TRUE(s.level == BattLevel::OK);
    TEST_ASSERT_EQUAL_INT32(3800, s.mv);
}

// Bang coi 5 muc (ban 5.23) - phan thuoc pin 1S. Hai muc CRIT phai PHAN BIET DUOC bang tai.
static void test_bang_coi_5_muc_phia_1s() {
    TEST_ASSERT_EQUAL_INT(5, BUZZ_WARN_BEEPS);              // lv4 BAT1S_LOW: 5 tieng
    TEST_ASSERT_EQUAL_UINT32(200u, BUZZ_WARN_ON_MS);
    TEST_ASSERT_EQUAL_UINT32(300u, BUZZ_WARN_OFF_MS);
    TEST_ASSERT_EQUAL_UINT32(20000u, BUZZ_WARN_REPEAT_MS);  // lap moi 20 s
    TEST_ASSERT_EQUAL_UINT32(250u, BUZZ_CRIT_ON_MS);        // lv1 BAT1S_CRIT: 250/250 ms
    TEST_ASSERT_EQUAL_UINT32(250u, BUZZ_CRIT_OFF_MS);
    // lv1 phai NHANH hon lv2 (BAT3S_CRIT 500/500) de nguoi nghe phan biet duoc 2 vien pin
    TEST_ASSERT_TRUE(BUZZ_CRIT_ON_MS + BUZZ_CRIT_OFF_MS
                     < BUZZ_BAT3S_CRIT_ON_MS + BUZZ_BAT3S_CRIT_OFF_MS);
    TEST_ASSERT_TRUE(BUZZ_WARN_BEEPS != BUZZ_BAT3S_LOW_BEEPS);
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_gain_1909);
    RUN_TEST(test_cal_2diem);
    RUN_TEST(test_cal_1diem);
    RUN_TEST(test_cal_an_toan);
    RUN_TEST(test_mau_canh_bao_3_tieng);
    RUN_TEST(test_mau_nguy_kich_lien_tuc);
    RUN_TEST(test_tick_khong_chan_khi_goi_tre);
    RUN_TEST(test_nguong_va_so_lan_lien_tiep);
    RUN_TEST(test_sut_ap_tuc_thoi_khong_bao);
    RUN_TEST(test_tre_tro_khong_keu_lien_hoi);
    RUN_TEST(test_chuyen_35_33_hoi_phuc);
    RUN_TEST(test_tut_sau_khi_warn_thanh_crit);
    RUN_TEST(test_3350_la_warn_khong_crit);
    RUN_TEST(test_mac_dinh_moi_3400);
    RUN_TEST(test_hang_rao_vbat_thr);
    RUN_TEST(test_nguong_go_tay_doi_hanh_vi);
    RUN_TEST(test_nguong_sat_nhau_van_chay_dung);
    RUN_TEST(test_ep_muc_mau_coi);
    RUN_TEST(test_ep_muc_tu_het_han);
    RUN_TEST(test_ep_khong_doi_so_do_that);
    RUN_TEST(test_bang_coi_5_muc_phia_1s);
    return UNITY_END();
}
