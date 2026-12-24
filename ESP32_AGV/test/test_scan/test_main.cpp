// test_scan - may trang thai QUET TAG (scan_core.h, firmware 1.9.0). Thuan C++: khong Arduino, khong nav that.
// Kiem: thu tu diem / huong / vong, bo huong bi chan, bo diem GOTO hong, PAUSE / GO / STOP, khong chay khi chua
// du dieu kien (chua pose / mat link / nav khong dung), SCAN_DUNG chi sau khi dung yen, ABORT khi nav bi STOP ngoai.
#include <unity.h>
#include <string>
#include <vector>
#include "scan_core.h"

void setUp() {}
void tearDown() {}

static const ScanPointCfg PTS[] = {
    {-135, -625, 2, {90, -90, 0, 0}},     // diem 0: 2 huong
    {365, -625, 1, {180, 0, 0, 0}},       // diem 1: 1 huong
    {-135, -625, 0, {0, 0, 0, 0}},        // diem ve = diem dau
};
static ScanCfgView cfg(int rounds = 2) { return {PTS, 3, rounds, 3000, 800, 120, 35}; }

// Xe gia: di toi dich ngay (nav DONE sau `navMs`), quay toi dung huong; ghi lai chuoi su kien.
struct Sim {
    ScanCore c;
    ScanCfgView g = cfg();
    uint32_t now = 1000;
    int32_t x = -135, y = -625, th = 0;
    ScanNav nav = ScanNav::DONE;
    bool still = true, link = true;
    bool goTofail = false, turnFail = false;
    uint32_t navMs = 500, navDone = 0;
    int32_t goalX = 0, goalY = 0, goalTh = 0;
    bool moving = false;
    std::vector<std::string> ev;
    void begin() { scanBegin(c); }
    void tickOnce() {
        if (moving && now >= navDone) {
            moving = false;
            nav = ScanNav::DONE;
            x = goalX; y = goalY; th = goalTh;
        }
        ScanIn in{now, nav, still && !moving, link, x, y, th};
        ScanOut o = scanStep(c, g, in);
        switch (o.act) {
            case ScanAct::GOTO:
                if (goTofail) { ev.push_back("GOTO_FAIL"); ScanAct s = scanActResult(c, false); if (s == ScanAct::SKIP_PT) ev.push_back("SKIP_PT"); break; }
                scanActResult(c, true);
                ev.push_back("GOTO " + std::to_string(o.x) + "," + std::to_string(o.y));
                nav = ScanNav::RUN; moving = true; navDone = now + navMs; goalX = o.x; goalY = o.y; goalTh = th;
                break;
            case ScanAct::TURN:
                if (turnFail) { ScanAct s = scanActResult(c, false); if (s == ScanAct::SKIP_HD) ev.push_back("SKIP_HD " + std::to_string(o.huong)); break; }
                scanActResult(c, true);
                ev.push_back("TURN " + std::to_string(o.mrad));
                nav = ScanNav::RUN; moving = true; navDone = now + navMs; goalTh = th + o.mrad;
                break;
            case ScanAct::DUNG: ev.push_back("DUNG " + std::to_string(o.vong) + "," + std::to_string(o.diem) + "," + std::to_string(o.huong)); break;
            case ScanAct::DI: ev.push_back("DI"); break;
            case ScanAct::PAUSED: ev.push_back(o.closeDwell ? "PAUSED+DI" : "PAUSED"); break;
            case ScanAct::DONE: ev.push_back("DONE"); break;
            case ScanAct::ABORT: ev.push_back("ABORT"); break;
            default: break;
        }
        now += 20;
    }
    void run(uint32_t ms) { for (uint32_t t = 0; t < ms; t += 20) tickOnce(); }
    bool has(const std::string& s) const { for (auto& e : ev) if (e == s) return true; return false; }
    int count(const std::string& s) const { int n = 0; for (auto& e : ev) if (e == s) n++; return n; }
};

static void test_thu_tu_diem_huong_vong() {
    Sim s;
    s.g = cfg(2);
    s.begin();
    s.run(200000);
    // vong 1: diem 0 (da o do -> khong GOTO) huong 90 roi -90; diem 1 huong 180; diem 2 (ve) khong huong; roi vong 2
    std::vector<std::string> dung;
    for (auto& e : s.ev) if (e.rfind("DUNG", 0) == 0) dung.push_back(e);
    TEST_ASSERT_EQUAL(6, (int)dung.size());                     // (2 + 1) huong x 2 vong
    TEST_ASSERT_EQUAL_STRING("DUNG 1,0,90", dung[0].c_str());
    TEST_ASSERT_EQUAL_STRING("DUNG 1,0,-90", dung[1].c_str());
    TEST_ASSERT_EQUAL_STRING("DUNG 1,1,180", dung[2].c_str());
    TEST_ASSERT_EQUAL_STRING("DUNG 2,0,90", dung[3].c_str());
    TEST_ASSERT_EQUAL_STRING("DUNG 2,1,180", dung[5].c_str());
    TEST_ASSERT_EQUAL(6, s.count("DI"));
    TEST_ASSERT_TRUE(s.has("GOTO 365,-625"));
    TEST_ASSERT_TRUE(s.has("GOTO -135,-625"));                  // ve diem dau
    TEST_ASSERT_EQUAL(1, s.count("DONE"));
    TEST_ASSERT_TRUE(s.c.st == ScanSt::OFF);
    TEST_ASSERT_EQUAL_STRING("DONE", s.ev.back().c_str());
}

static void test_dung_chi_sau_khi_dung_yen() {
    Sim s;
    s.begin();
    s.still = false;                                            // xe rung (v, w qua nguong): khong bao gio DUNG
    s.run(5000);
    TEST_ASSERT_EQUAL(0, s.count("DI"));
    for (auto& e : s.ev) TEST_ASSERT_TRUE(e.rfind("DUNG", 0) != 0);
    s.still = true;
    s.run(500);                                                 // chua du settleMs 800 ms
    for (auto& e : s.ev) TEST_ASSERT_TRUE(e.rfind("DUNG", 0) != 0);
    s.run(2500);
    TEST_ASSERT_TRUE(s.has("DUNG 1,0,90"));
}

static void test_thoi_gian_dung() {
    Sim s;
    s.begin();
    uint32_t tDung = 0, tDi = 0;
    for (int k = 0; k < 2000 && !tDi; k++) {
        size_t n = s.ev.size();
        s.tickOnce();
        if (s.ev.size() > n) {
            if (s.ev.back().rfind("DUNG", 0) == 0 && !tDung) tDung = s.now;
            if (s.ev.back() == "DI" && !tDi) tDi = s.now;
        }
    }
    TEST_ASSERT_TRUE(tDung && tDi);
    TEST_ASSERT_UINT32_WITHIN(40, 3000, tDi - tDung);
}

static void test_bo_huong_bi_chan() {
    Sim s;
    s.turnFail = true;                                          // NAK WALL cho moi TURN
    s.begin();
    s.run(60000);
    TEST_ASSERT_TRUE(s.has("SKIP_HD 90"));
    TEST_ASSERT_TRUE(s.has("SKIP_HD -90"));
    TEST_ASSERT_TRUE(s.has("DONE"));                            // van chay het, khong ket
    for (auto& e : s.ev) TEST_ASSERT_TRUE(e.rfind("DUNG", 0) != 0);
}

static void test_bo_diem_goto_hong() {
    Sim s;
    s.goTofail = true;
    s.begin();
    s.x = 1000;                                                 // xe khong o diem nao -> moi diem can GOTO
    s.run(60000);
    TEST_ASSERT_EQUAL(6, s.count("SKIP_PT"));                   // 3 diem x 2 vong
    TEST_ASSERT_TRUE(s.has("DONE"));
}

static void test_khong_quay_neu_da_dung_huong() {
    Sim s;
    s.th = 1571;                                                // da quay 90 do (1570,8 mrad)
    s.begin();
    s.run(3000);
    s.run(2000);
    TEST_ASSERT_TRUE(s.has("DUNG 1,0,90"));                     // dung ngay, khong TURN truoc do
    TEST_ASSERT_EQUAL(0, s.count("TURN 0"));
    TEST_ASSERT_TRUE(s.ev.front().rfind("DUNG", 0) == 0);       // su kien dau tien la DUNG, khong co TURN nao truoc
}

static void test_goc_quay_ngan_nhat() {
    TEST_ASSERT_EQUAL_INT32(1571, scanRelMrad(90, 0));
    TEST_ASSERT_EQUAL_INT32(-1571, scanRelMrad(-90, 0));
    const int32_t r = scanRelMrad(-170, 3000);                  // dang o 171,9 do, can -170: quay NGAN +18,1 do, khong -341,9
    TEST_ASSERT_TRUE(r > -3142 && r <= 3142);
    TEST_ASSERT_INT32_WITHIN(5, 316, r);
    TEST_ASSERT_INT32_WITHIN(1, 3142, scanRelMrad(180, 0));
}

static void test_pause_khi_dang_di_roi_go() {
    Sim s;
    s.x = 1000;                                                 // can GOTO
    s.begin();
    s.run(100);
    TEST_ASSERT_TRUE(s.c.st == ScanSt::GOTO_WAIT);
    s.nav = ScanNav::PAUSE; s.moving = false;                   // nav bi PAUSE (BOUNDS, ToF, LINK ...)
    s.run(100);
    TEST_ASSERT_TRUE(s.c.st == ScanSt::PAUSED);
    s.run(10000);                                               // PAUSE roi thi KHONG tu chay tiep
    TEST_ASSERT_TRUE(s.c.st == ScanSt::PAUSED);
    TEST_ASSERT_TRUE(scanGoNeedsNav(s.c));
    TEST_ASSERT_TRUE(scanGo(s.c, s.now));
    s.nav = ScanNav::RUN; s.moving = true; s.navDone = s.now + 100; s.goalX = -135; s.goalY = -625; s.goalTh = s.th;
    s.run(8000);
    TEST_ASSERT_TRUE(s.has("DUNG 1,0,90"));
}

static void test_pause_luc_dung_dwell_phat_di() {
    Sim s;
    s.begin();
    s.run(6000);
    TEST_ASSERT_TRUE(s.c.st == ScanSt::DWELL || s.has("DUNG 1,0,90"));
    bool dong = false;
    TEST_ASSERT_TRUE(scanPause(s.c, dong));
    TEST_ASSERT_TRUE(dong || s.c.st == ScanSt::PAUSED);
    TEST_ASSERT_FALSE(scanGoNeedsNav(s.c));                     // dung o diem: khong can navGo
    TEST_ASSERT_TRUE(scanGo(s.c, s.now));
    TEST_ASSERT_TRUE(s.c.st == ScanSt::SETTLE);                 // dung lai tu dau (DUNG moi)
}

static void test_mat_link_luc_dung_thi_pause() {
    Sim s;
    s.begin();
    s.run(2500);                                                // dang SETTLE / DWELL
    s.link = false;
    s.run(60);
    TEST_ASSERT_TRUE(s.c.st == ScanSt::PAUSED);
    s.link = true;
    s.run(5000);
    TEST_ASSERT_TRUE(s.c.st == ScanSt::PAUSED);                 // link ve van phai SCAN GO
}

static void test_stop_ngoai_thi_abort() {
    Sim s;
    s.x = 1000;
    s.begin();
    s.run(100);
    s.nav = ScanNav::IDLE; s.moving = false;                    // ai do goi navStop()
    s.run(60);
    TEST_ASSERT_TRUE(s.has("ABORT"));
    TEST_ASSERT_TRUE(s.c.st == ScanSt::OFF);
}

static void test_dieu_kien_bat_dau() {
    ScanCore c;
    TEST_ASSERT_EQUAL(0, scanCanStart(c, ScanNav::IDLE, true, true, true));
    TEST_ASSERT_EQUAL(0, scanCanStart(c, ScanNav::DONE, true, true, true));
    TEST_ASSERT_EQUAL(2, scanCanStart(c, ScanNav::IDLE, false, true, true));     // chua pose -> NOLOC
    TEST_ASSERT_EQUAL(1, scanCanStart(c, ScanNav::IDLE, true, false, true));     // mat link
    TEST_ASSERT_EQUAL(1, scanCanStart(c, ScanNav::RUN, true, true, true));
    TEST_ASSERT_EQUAL(1, scanCanStart(c, ScanNav::PAUSE, true, true, true));
    TEST_ASSERT_EQUAL(1, scanCanStart(c, ScanNav::IDLE, true, true, false));     // cau hinh rong
    scanBegin(c);
    TEST_ASSERT_EQUAL(1, scanCanStart(c, ScanNav::IDLE, true, true, true));      // dang quet
}

static void test_khong_chay_khi_chua_begin() {
    Sim s;                                                      // st = OFF
    s.run(5000);
    TEST_ASSERT_EQUAL(0, (int)s.ev.size());
}

static void test_scan_stop() {
    Sim s;
    s.begin();
    s.run(2000);
    scanStop(s.c);
    s.ev.clear();
    s.run(5000);
    TEST_ASSERT_EQUAL(0, (int)s.ev.size());
    TEST_ASSERT_TRUE(s.c.st == ScanSt::OFF);
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_thu_tu_diem_huong_vong);
    RUN_TEST(test_dung_chi_sau_khi_dung_yen);
    RUN_TEST(test_thoi_gian_dung);
    RUN_TEST(test_bo_huong_bi_chan);
    RUN_TEST(test_bo_diem_goto_hong);
    RUN_TEST(test_khong_quay_neu_da_dung_huong);
    RUN_TEST(test_goc_quay_ngan_nhat);
    RUN_TEST(test_pause_khi_dang_di_roi_go);
    RUN_TEST(test_pause_luc_dung_dwell_phat_di);
    RUN_TEST(test_mat_link_luc_dung_thi_pause);
    RUN_TEST(test_stop_ngoai_thi_abort);
    RUN_TEST(test_dieu_kien_bat_dau);
    RUN_TEST(test_khong_chay_khi_chua_begin);
    RUN_TEST(test_scan_stop);
    return UNITY_END();
}
