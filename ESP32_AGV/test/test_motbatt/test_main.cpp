// test_motbatt - LOI canh bao PIN 3S (motbatt_core.h; them 2026-11-24 ban 5.23, PHA B, nguoi dung duyet).
// Cac ca bam DUNG so do that cua PHA A (data/2026-11-24/README.md):
//   ap ho tai 11 776 .. 12 104 mV, day sau nhat 11 216 mV, sut lon nhat 600 mV,
//   pha sut >= 500 mV dai nhat 3,0 s, >= 300 mV dai nhat 10,2 s, ap hoi phuc sau khi dung banh 0,1-0,2 s.
// Kiem: (1) trung vi 5 mau loai duoc mau nhieu le; (2) CRIT phai giu > 5 s moi bao - pha sut 3 s
// KHONG bao gia; (3) tre tro 400 mV; (4) LOW chi xet khi DUNG YEN >= 2 s; (5) MAT INA219 -> khong
// LOW / khong CRIT, muc ve OK; (6) ep `mbt`; (7) tran millis().
#include <unity.h>
#include "motbatt_core.h"

void setUp() {}
void tearDown() {}

// Mo phong vong loop: moi 200 ms co 1 so do INA219; giua 2 so do van goi bat3sMoveTick moi 10 ms.
// Tra ve so lan vao tung muc.
struct Trace { int low = 0, crit = 0, rec = 0; Bat3sLevel last = Bat3sLevel::OK; };

static Trace feed(Bat3sMon& s, int32_t mv, float pctL, float pctR, uint32_t& t, int nSample) {
    Trace tr;
    for (int k = 0; k < nSample; k++) {
        for (int j = 0; j < 20; j++) {               // 20 x 10 ms = 200 ms
            bat3sMoveTick(s, pctL, pctR, t);
            t += 10;
        }
        Bat3sOut o = bat3sStep(s, true, mv, t);
        if (o.enterLow) tr.low++;
        if (o.enterCrit) tr.crit++;
        if (o.recovered) tr.rec++;
        tr.last = o.level;
    }
    return tr;
}

// ---------------------------------------------------------------- 1. hang so dung bang da duyet
static void test_hang_so() {
    TEST_ASSERT_EQUAL_INT(10500, BAT3S_LOW_MV);
    TEST_ASSERT_EQUAL_INT(9900, BAT3S_CRIT_MV);
    TEST_ASSERT_EQUAL_INT(400, BAT3S_HYST_MV);
    TEST_ASSERT_EQUAL_INT(5, BAT3S_MEDIAN_N);
    TEST_ASSERT_EQUAL_UINT32(5000u, BAT3S_CRIT_HOLD_MS);
    TEST_ASSERT_EQUAL_UINT32(2000u, BAT3S_IDLE_MS);
    TEST_ASSERT_TRUE(BAT3S_CRIT_MV + BAT3S_HYST_MV < BAT3S_LOW_MV);   // vung tre khong chong lan
    // Giu > 5 s phai dai hon pha sut >= 500 mV dai nhat do duoc (3,0 s) - day la ly do doi 2 s -> 5 s.
    TEST_ASSERT_TRUE(BAT3S_CRIT_HOLD_MS > 3000u);
}

// ---------------------------------------------------------------- 2. trung vi 5 mau
static void test_trung_vi() {
    int32_t v1[5] = {11800, 11200, 11900, 11850, 11820};
    TEST_ASSERT_EQUAL_INT32(11820, bat3sMedianOf(v1, 5));     // mau 11200 bi loai han
    int32_t v2[5] = {9000, 9000, 11900, 11850, 11820};
    TEST_ASSERT_EQUAL_INT32(11820, bat3sMedianOf(v2, 5));     // 2 mau nhieu van chua doi duoc trung vi
    int32_t v3[3] = {5, 1, 3};
    TEST_ASSERT_EQUAL_INT32(3, bat3sMedianOf(v3, 3));
    // Chua du BAT3S_MEDIAN_N mau -> KHONG ket luan muc nao (du so do rat thap)
    Bat3sMon s;
    uint32_t t = 1000;
    Trace tr = feed(s, 9000, 0, 0, t, BAT3S_MEDIAN_N - 1);
    TEST_ASSERT_FALSE(s.haveMed);
    TEST_ASSERT_EQUAL_INT(0, tr.crit + tr.low);
}

// ---------------------------------------------------------------- 3. SO DO THAT cua PHA A -> khong bao gi
// Lap lai dang song thuc te cua luot 100 %: ap ho tai 11 776 mV, day sut 11 216 mV khi tang toc.
static void test_so_do_that_khong_bao_gia() {
    Bat3sMon s;
    uint32_t t = 0;
    for (int chang = 0; chang < 13; chang++) {
        feed(s, 11216, 60, 60, t, 15);     // 3 s chay, day sut sau nhat do duoc
        feed(s, 11450, 40, 40, t, 20);     // 4 s chay deu
        feed(s, 11776, 0, 0, t, 2);        // 0,4 s dung giua 2 chang
    }
    TEST_ASSERT_TRUE(s.level == Bat3sLevel::OK);   // ca luot do that KHONG duoc bao mot lan nao
}

// ---------------------------------------------------------------- 4. pha sut 3 s duoi nguong -> KHONG bao
// Day la ca quan trong nhat: pha sut >= 500 mV dai nhat do duoc la 3,0 s. Dim ap xuong DUOI 9 900 mV
// trong 3 s roi hoi -> voi moc giu 5 s thi KHONG duoc bao CRIT.
static void test_sut_3s_khong_bao_crit() {
    Bat3sMon s;
    uint32_t t = 0;
    feed(s, 11500, 50, 50, t, 10);                 // nap day cua so trung vi
    for (int k = 0; k < 10; k++) {
        Trace tr = feed(s, 9800, 60, 60, t, 15);   // 15 x 200 ms = 3,0 s duoi nguong
        TEST_ASSERT_EQUAL_INT(0, tr.crit);
        tr = feed(s, 11500, 60, 60, t, 15);        // hoi len -> xoa moc
        TEST_ASSERT_EQUAL_INT(0, tr.crit);
    }
    TEST_ASSERT_TRUE(s.level == Bat3sLevel::OK);
}

// ---------------------------------------------------------------- 5. duoi nguong lien tuc > 5 s -> CRIT
static void test_giu_hon_5s_thi_bao_crit() {
    Bat3sMon s;
    uint32_t t = 0;
    feed(s, 11500, 50, 50, t, 10);
    // 25 mau = 5,0 s nhung TRUNG VI con tre: 2 mau dau sau khi tut xuong van cho trung vi 11 500,
    // nen moc "duoi nguong" bat dau tre ~3 mau -> 25 mau CHUA du.
    Trace tr = feed(s, 9800, 60, 60, t, 25);
    TEST_ASSERT_EQUAL_INT(0, tr.crit);
    tr = feed(s, 9800, 60, 60, t, 10);             // them 2 s -> qua moc 5 s
    TEST_ASSERT_EQUAL_INT(1, tr.crit);
    TEST_ASSERT_TRUE(s.level == Bat3sLevel::CRIT);
    // Bao DUNG MOT LAN - giu them 30 s khong phat lai
    tr = feed(s, 9800, 60, 60, t, 150);
    TEST_ASSERT_EQUAL_INT(0, tr.crit);
    TEST_ASSERT_TRUE(s.level == Bat3sLevel::CRIT);
}

// Mocc chinh xac: dung 5 000 ms CHUA bao, qua 5 000 ms moi bao (dieu kien "giu > 5 s").
static void test_moc_5s_chinh_xac() {
    Bat3sMon s;
    uint32_t t = 0;
    for (int k = 0; k < BAT3S_MEDIAN_N; k++) { bat3sMoveTick(s, 0, 0, t); bat3sStep(s, true, 11500, t); t += 200; }
    // Moc dem bat dau o LAN DAU TIEN trung vi tut xuong duoi nguong (sau tre cua trung vi).
    Bat3sOut o;
    while (!s.belowCrit) {
        o = bat3sStep(s, true, 9800, t);
        TEST_ASSERT_FALSE(o.enterCrit);
        t += 200;
    }
    const uint32_t t0 = s.belowCritSinceMs;
    while ((uint32_t)(t - t0) <= BAT3S_CRIT_HOLD_MS) {   // den DUNG 5 000 ms van chua duoc bao
        o = bat3sStep(s, true, 9800, t);
        TEST_ASSERT_FALSE(o.enterCrit);
        t += 200;
    }
    o = bat3sStep(s, true, 9800, t);               // mau dau tien co (t - t0) > 5 000 ms
    TEST_ASSERT_TRUE(o.enterCrit);
    TEST_ASSERT_TRUE((uint32_t)(t - t0) > BAT3S_CRIT_HOLD_MS);
}

// ---------------------------------------------------------------- 6. LOW chi khi DUNG YEN >= 2 s
static void test_low_chi_khi_dung_yen() {
    Bat3sMon s;
    uint32_t t = 0;
    // Dang chay, ap 10 200 mV (duoi nguong LOW) - KHONG duoc bao LOW (day la sut khi tang toc)
    Trace tr = feed(s, 10200, 35, 35, t, 60);      // 12 s chay lien tuc
    TEST_ASSERT_EQUAL_INT(0, tr.low);
    TEST_ASSERT_TRUE(s.level == Bat3sLevel::OK);
    // Vua dung banh: chua du BAT3S_IDLE_MS -> van chua bao
    tr = feed(s, 10200, 0, 0, t, 9);               // 9 x 200 ms = 1,8 s < 2 s
    TEST_ASSERT_EQUAL_INT(0, tr.low);
    // Dung yen du 2 s -> bao LOW dung mot lan
    tr = feed(s, 10200, 0, 0, t, 10);
    TEST_ASSERT_EQUAL_INT(1, tr.low);
    TEST_ASSERT_TRUE(s.level == Bat3sLevel::WARN);
    tr = feed(s, 10200, 0, 0, t, 50);              // giu them 10 s: khong phat lai (nhip lap o battery.cpp)
    TEST_ASSERT_EQUAL_INT(0, tr.low);
}

// Mot cu nhuc nhich ngan GIUA 2 so do INA219 cung phai xoa moc "dung yen".
static void test_nhuc_nhich_xoa_moc_dung_yen() {
    Bat3sMon s;
    uint32_t t = 0;
    feed(s, 10200, 0, 0, t, 20);                   // dang o muc LOW sau 4 s dung yen
    TEST_ASSERT_TRUE(s.level == Bat3sLevel::WARN);
    // Hoi len 10 900 mV (= LOW + tre tro) nhung xe nhuc nhich 1 nhip 10 ms giua 2 lan doc
    for (int k = 0; k < 20; k++) {
        bat3sMoveTick(s, 30, 30, t);               // 10 ms co PWM
        t += 10;
        for (int j = 0; j < 19; j++) { bat3sMoveTick(s, 0, 0, t); t += 10; }
        bat3sStep(s, true, 10900, t);
    }
    TEST_ASSERT_TRUE(s.level == Bat3sLevel::WARN);  // chua bao gio dung yen du 2 s -> chua hoi phuc
    TEST_ASSERT_FALSE(bat3sIdleOk(s, t));
    // Dung han 2 s -> hoi phuc
    Trace tr = feed(s, 10900, 0, 0, t, 12);
    TEST_ASSERT_EQUAL_INT(1, tr.rec);
    TEST_ASSERT_TRUE(s.level == Bat3sLevel::OK);
}

// ---------------------------------------------------------------- 7. tre tro 400 mV
static void test_tre_tro_400mv() {
    Bat3sMon s;
    uint32_t t = 0;
    feed(s, 10400, 0, 0, t, 20);
    TEST_ASSERT_TRUE(s.level == Bat3sLevel::WARN);
    // 10 800 mV = LOW + 300: CHUA du tre tro moi (400) -> van LOW. Day chinh la ly do doi 300 -> 400:
    // pha sut 300 mV do duoc keo dai toi 10,2 s nen tre tro 300 mV se nhap nhay.
    Trace tr = feed(s, 10800, 0, 0, t, 30);
    TEST_ASSERT_EQUAL_INT(0, tr.rec);
    TEST_ASSERT_TRUE(s.level == Bat3sLevel::WARN);
    // 10 900 mV = LOW + 400 -> hoi phuc
    tr = feed(s, 10900, 0, 0, t, 10);
    TEST_ASSERT_EQUAL_INT(1, tr.rec);
    TEST_ASSERT_TRUE(s.level == Bat3sLevel::OK);
}

// Ra khoi CRIT nhung van yeu -> roi THANG ve muc LOW (khong di qua OK, khong tat coi roi bat lai).
static void test_ra_khoi_crit_ve_low() {
    Bat3sMon s;
    uint32_t t = 0;
    feed(s, 11500, 0, 0, t, 5);
    feed(s, 9800, 50, 50, t, 30);
    TEST_ASSERT_TRUE(s.level == Bat3sLevel::CRIT);
    // Dung xe -> ap hoi len 10 350 mV (>= CRIT + 400 = 10 300 nhung <= LOW 10 500)
    Trace tr = feed(s, 10350, 0, 0, t, 10);
    TEST_ASSERT_EQUAL_INT(1, tr.low);
    TEST_ASSERT_EQUAL_INT(0, tr.rec);
    TEST_ASSERT_TRUE(s.level == Bat3sLevel::WARN);
    // 10 200 mV = CRIT + 300: chua du tre tro -> neu dang CRIT thi phai giu CRIT
    Bat3sMon s2;
    uint32_t t2 = 0;
    feed(s2, 11500, 0, 0, t2, 5);
    feed(s2, 9800, 50, 50, t2, 30);
    Trace tr2 = feed(s2, 10200, 0, 0, t2, 30);
    TEST_ASSERT_EQUAL_INT(0, tr2.low + tr2.rec);
    TEST_ASSERT_TRUE(s2.level == Bat3sLevel::CRIT);
}

// ---------------------------------------------------------------- 8. MAT INA219
// Quy tac cung tu PHA A: khong co so do KHONG duoc coi la pin kiet.
static void test_mat_ina_khong_bao() {
    Bat3sMon s;
    uint32_t t = 0;
    // Chua bao gio co so do -> goi bat3sStep(false) bao nhieu lan cung khong bao gi
    for (int k = 0; k < 500; k++) {
        Bat3sOut o = bat3sStep(s, false, 0, t);
        TEST_ASSERT_FALSE(o.enterLow);
        TEST_ASSERT_FALSE(o.enterCrit);
        TEST_ASSERT_FALSE(o.recovered);
        TEST_ASSERT_TRUE(o.level == Bat3sLevel::OK);
        t += 200;
    }
    TEST_ASSERT_FALSE(s.haveMed);
}

// Dang o muc CRIT ma MAT INA219 -> ve OK (im coi, tha xe) DUNG MOT LAN, va cua so trung vi bi xoa
// nen khi co lai so do phai gom du BAT3S_MEDIAN_N mau moi ket luan tiep.
static void test_mat_ina_khi_dang_crit() {
    Bat3sMon s;
    uint32_t t = 0;
    feed(s, 11500, 0, 0, t, 5);
    feed(s, 9800, 50, 50, t, 30);
    TEST_ASSERT_TRUE(s.level == Bat3sLevel::CRIT);
    Bat3sOut o = bat3sStep(s, false, 0, t);
    TEST_ASSERT_TRUE(o.recovered);
    TEST_ASSERT_TRUE(s.level == Bat3sLevel::OK);
    TEST_ASSERT_FALSE(s.haveMed);
    o = bat3sStep(s, false, 0, t + 200);              // lan sau khong bao lai
    TEST_ASSERT_FALSE(o.recovered);
    // Co lai so do: 4 mau dau chua du -> chua ket luan
    t += 400;
    Trace tr = feed(s, 9800, 50, 50, t, BAT3S_MEDIAN_N - 1);
    TEST_ASSERT_EQUAL_INT(0, tr.crit);
    TEST_ASSERT_FALSE(s.haveMed);
}

// ---------------------------------------------------------------- 9. ep muc (lenh `mbt`)
static void test_ep_muc() {
    Bat3sForce f;
    TEST_ASSERT_FALSE(f.on);
    Bat3sOut o = bat3sForceSet(f, Bat3sLevel::WARN, 1000, BATT_FORCE_TTL_MS);
    TEST_ASSERT_TRUE(f.on);
    TEST_ASSERT_TRUE(o.enterLow);
    TEST_ASSERT_TRUE(o.level == Bat3sLevel::WARN);
    o = bat3sForceSet(f, Bat3sLevel::CRIT, 2000, BATT_FORCE_TTL_MS);
    TEST_ASSERT_TRUE(o.enterCrit);
    TEST_ASSERT_FALSE(bat3sForceExpired(f, 2000 + BATT_FORCE_TTL_MS - 1));
    TEST_ASSERT_TRUE(bat3sForceExpired(f, 2000 + BATT_FORCE_TTL_MS));      // dung 1 lan
    TEST_ASSERT_FALSE(bat3sForceExpired(f, 2000 + BATT_FORCE_TTL_MS + 1));
    TEST_ASSERT_FALSE(f.on);
    // Ep du dai de nghe >= 2 lan nhac lai chuoi tieng BAT3S_LOW (nhip lap o battery.cpp)
    TEST_ASSERT_TRUE(BATT_FORCE_TTL_MS > 2 * BUZZ_BAT3S_LOW_REPEAT_MS);
    // mbt none khi khong ep -> khong bao gi
    TEST_ASSERT_FALSE(bat3sForceSet(f, Bat3sLevel::OK, 0, 0).changed());
    // ttl = 0 -> khong tu het han
    bat3sForceSet(f, Bat3sLevel::CRIT, 0, 0);
    TEST_ASSERT_FALSE(bat3sForceExpired(f, 3600000));
    TEST_ASSERT_TRUE(f.on);
}

// Ep KHONG duoc sua so do / muc THAT.
static void test_ep_khong_doi_so_do_that() {
    Bat3sMon s;
    Bat3sForce f;
    uint32_t t = 0;
    feed(s, 11800, 0, 0, t, 10);
    bat3sForceSet(f, Bat3sLevel::CRIT, t, BATT_FORCE_TTL_MS);
    Trace tr = feed(s, 11800, 0, 0, t, 50);
    TEST_ASSERT_EQUAL_INT(0, tr.low + tr.crit + tr.rec);
    TEST_ASSERT_TRUE(s.level == Bat3sLevel::OK);
    TEST_ASSERT_EQUAL_INT32(11800, s.med);
    TEST_ASSERT_TRUE(f.level == Bat3sLevel::CRIT);
}

// ---------------------------------------------------------------- 10. tran millis()
static void test_tran_millis() {
    Bat3sMon s;
    uint32_t t = 0xFFFFF000u;        // sap tran
    feed(s, 11500, 0, 0, t, 5);
    Trace tr = feed(s, 9800, 50, 50, t, 40);   // cong vong qua 0
    TEST_ASSERT_EQUAL_INT(1, tr.crit);
    TEST_ASSERT_TRUE(s.level == Bat3sLevel::CRIT);
}

// Mau keu BAT3S phai KHAC mau keu 1S (de nguoi nghe phan biet duoc 2 vien pin).
static void test_mau_coi_khac_nhau() {
    TEST_ASSERT_TRUE(BUZZ_BAT3S_CRIT_ON_MS + BUZZ_BAT3S_CRIT_OFF_MS
                     != BUZZ_CRIT_ON_MS + BUZZ_CRIT_OFF_MS);
    TEST_ASSERT_EQUAL_INT(3, BUZZ_BAT3S_LOW_BEEPS);
    TEST_ASSERT_EQUAL_INT(5, BUZZ_WARN_BEEPS);
    TEST_ASSERT_EQUAL_UINT32(500u, BUZZ_BAT3S_CRIT_ON_MS);
    TEST_ASSERT_EQUAL_UINT32(250u, BUZZ_CRIT_ON_MS);
    TEST_ASSERT_EQUAL_UINT32(20000u, BUZZ_BAT3S_LOW_REPEAT_MS);
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_hang_so);
    RUN_TEST(test_trung_vi);
    RUN_TEST(test_so_do_that_khong_bao_gia);
    RUN_TEST(test_sut_3s_khong_bao_crit);
    RUN_TEST(test_giu_hon_5s_thi_bao_crit);
    RUN_TEST(test_moc_5s_chinh_xac);
    RUN_TEST(test_low_chi_khi_dung_yen);
    RUN_TEST(test_nhuc_nhich_xoa_moc_dung_yen);
    RUN_TEST(test_tre_tro_400mv);
    RUN_TEST(test_ra_khoi_crit_ve_low);
    RUN_TEST(test_mat_ina_khong_bao);
    RUN_TEST(test_mat_ina_khi_dang_crit);
    RUN_TEST(test_ep_muc);
    RUN_TEST(test_ep_khong_doi_so_do_that);
    RUN_TEST(test_tran_millis);
    RUN_TEST(test_mau_coi_khac_nhau);
    return UNITY_END();
}
