// test_jog - lenh JOG (nhan giu de lai tay, ban 1.8.6-giu). Bien dich CODE THAT: commands + nav + follower + safety (.cpp); gia lap UART, banh xe
// (tre bac nhat), odometry, cong tac can, ToF, pin. Khong cham phan cung. Vong lap giong loop() cua t08_path: safetyTick -> tick 20 ms.
#define BOARD_NEW 1
#define RUN_MODE_MAP 1
#include <Arduino.h>   // stub
#include <unity.h>
#include <stdarg.h>
#include <string.h>
#include <string>
#include <vector>

static uint32_t g_ms = 1000;
static uint32_t millis() { return g_ms; }
static uint32_t micros() { return g_ms * 1000u; }

#include "../../src/commands.cpp"
#include "../../src/follower.cpp"
#include "../../src/safety.cpp"
#include "../../src/nav.cpp"
#include "tof_thr_core.h"

// ---------------------------------------------------------------- gia lap
static std::vector<std::string> g_tx;
static Pose2D g_pose;
static float g_setL = 0, g_setR = 0, g_vL = 0, g_vR = 0;     // rpm dat; mm/s banh that
static bool g_on = false, g_stall = false, g_bL = false, g_bR = false, g_gyroBad = false, g_vtest = false;
static uint32_t g_sat = 0;
static int g_tof = 2000;
static float g_v = 140, g_vmax = 200, g_acc = 300, g_dec = 300, g_vcmd = -1;
static BattLevel g_batt = BattLevel::OK;
static Bat3sLevel g_b3 = Bat3sLevel::OK;

bool linkSendBody(const char* b) { g_tx.push_back(b); return true; }
void roomSendEvt(uint32_t) {}
void linkLog(const char*, ...) {}
void linkAck(uint16_t s, const char* c, const char*) { g_tx.push_back("ACK," + std::to_string(s) + "," + c); }
void linkNak(uint16_t s, const char* c, const char* k) { g_tx.push_back("NAK," + std::to_string(s) + "," + c + "," + k); }
uint32_t linkFrameErrors() { return 0; }
void linkClearFrameErrors() {}
void speedCtrlOff() { g_setL = g_setR = 0; g_on = false; }
void speedCtrlSetRpm(float l, float r) { g_setL = l; g_setR = r; g_on = true; }
void speedCtrlGetGains(float& p, float& i, float& d) { p = i = d = 0; }
static float rpmOf(float v) { return v / wheelMmPerEncRev() * 60.0f; }
float speedCtrlRpmL() { return rpmOf(g_vL); }
float speedCtrlRpmR() { return rpmOf(g_vR); }
float speedCtrlPctL() { return g_setL == 0 ? 0.0f : 30.0f; }
float speedCtrlPctR() { return g_setR == 0 ? 0.0f : 30.0f; }
float speedCtrlCmdL() { return g_setL; }
float speedCtrlCmdR() { return g_setR; }
bool speedCtrlCmdForward() { return tofCmdForward(g_setL, g_setR); }
Pose2D odomPose() { return g_pose; }
float odomV() { return (g_vL + g_vR) / 2000.0f; }
float wheelBaseMm() { return 169.0f; }
float odomW() { return (g_vR - g_vL) / wheelBaseMm(); }
void odomSetPose(const Pose2D& p) { g_pose = p; }
void odomApplyFix(float x, float y, float th) { g_pose = Pose2D{x / 1000.0f, y / 1000.0f, th}; }
OdomDiag odomDiag() { OdomDiag d{}; d.gyroBad = g_gyroBad; d.nGyroSat = g_sat; return d; }
bool vtestActive() { return g_vtest; }
void buzzerBeep(uint32_t) {}
bool nofixHas(int, int) { return false; }
bool nofixWaiting() { return false; }
void nofixArrive() {}
ExpectRes nofixStep(uint32_t, bool) { return ExpectRes::WAITING; }
void nofixOnFix() {}
void nofixCancel() {}
bool nofixBlocked() { return false; }
float accMmS2() { return g_acc; }
float decMmS2() { return g_dec; }
float vXeMaxMmS() { return g_vmax; }
float vXeMaxClamp(float v, const char*) { return v > g_vmax ? g_vmax : v; }
bool bumperAvailable() { return true; }
bool bumperPressedL() { return g_bL; }
bool bumperPressedR() { return g_bR; }
bool battAvailable() { return true; }
int32_t battMilliVolt() { return 3900; }
BattLevel battLevel() { return g_batt; }
bool battForceActive() { return false; }
BattLevel battForceLevel() { return BattLevel::OK; }
bool mot3sAvailable() { return true; }
Bat3sLevel mot3sEffLevel() { return g_b3; }
bool powerAvailable() { return false; }
bool powerPresent() { return false; }
bool tofAvailable() { return true; }
bool tofEnabled() { return true; }
bool tofOk() { return true; }
int tofFiltMm() { return g_tof; }
void tofSetVCmd(float v) { g_vcmd = v; }
void tofClearVCmd() { g_vcmd = -1; }
int tofStopMm() { return tofStopMmAt(g_vcmd < 0 ? g_vmax : g_vcmd); }
int tofResumeMm() { return tofResumeMmAt(g_vcmd < 0 ? g_vmax : g_vcmd); }

// ---------------------------------------------------------------- tien ich
static uint16_t g_seq = 0;
static std::string gui(const std::string& ten, const std::string& than = "") {      // -> "ACK" / ma NAK
    std::string s = "$" + ten + "," + std::to_string(++g_seq) + (than.empty() ? "" : "," + than);
    proto::Frame f;
    TEST_ASSERT_TRUE(proto::parseLine(&s[0], s.size(), f, true) == proto::Status::OK);
    const size_t n = g_tx.size();
    safetyOnValidFrame(g_ms);
    cmdHandle(f);
    for (size_t k = g_tx.size(); k-- > n;) {
        if (g_tx[k].compare(0, 3, "ACK") == 0) return "ACK";
        if (g_tx[k].compare(0, 3, "NAK") == 0) return g_tx[k].substr(g_tx[k].rfind(',') + 1);
    }
    return "?";
}
static std::string jog(const char* d, int id) { return gui("JOG", std::string(d) + "," + std::to_string(id)); }
static bool g_ping = true;
// Mot vong 20 ms: safety truoc, roi nav, roi vat ly (tre bac nhat 60 ms; dong co ngat: xe troi cham lai 1500 mm/s2).
static void vong() {
    g_ms += 20;
    if (g_ping && g_ms % 200 == 0) safetyOnValidFrame(g_ms);
    if (safetyTick(g_ms)) {
        if (navMode() == NavMode::RUN) navPause(safetyStopWhy(), strcmp(safetyStopWhy(), "TOF") == 0 ? tofFiltMm() : -1);
        else speedCtrlOff();
    }
    navTick(g_ms, 0.02f);
    float* v[2] = {&g_vL, &g_vR};
    const float dat[2] = {g_setL, g_setR};
    for (int k = 0; k < 2; k++) {
        if (g_stall) { *v[k] = 0; continue; }
        if (g_on) *v[k] += (dat[k] * wheelMmPerEncRev() / 60.0f - *v[k]) * 0.33f;
        else *v[k] = fabsf(*v[k]) <= 30 ? 0 : *v[k] - (*v[k] > 0 ? 30 : -30);
    }
    const float ds = (g_vL + g_vR) / 2.0f * 0.02f / 1000.0f;
    g_pose.x_m += ds * cosf(g_pose.th_rad);
    g_pose.y_m += ds * sinf(g_pose.th_rad);
    g_pose.th_rad = odomWrap(g_pose.th_rad + (g_vR - g_vL) / wheelBaseMm() * 0.02f);
}
static void cho(int n) { while (n-- > 0) vong(); }
// Giu nut `d` trong `ms` voi nhip 100 ms; dung som khi xe khong con RUN. Tra ve so ms da giu.
static int giu(const char* d, int id, int ms) {
    int t = 0;
    for (; t < ms; t += 20) {
        if (t % 100 == 0 && jog(d, id) != "ACK") break;
        vong();
        if (navMode() != NavMode::RUN) break;
    }
    return t;
}
static std::string evt(const char* code) {
    const std::string key = std::string(",") + code + ",";
    for (size_t k = g_tx.size(); k-- > 0;)
        if (g_tx[k].compare(0, 4, "EVT,") == 0 && g_tx[k].find(key) != std::string::npos) return g_tx[k].substr(g_tx[k].find(key) + 1);
    return "";
}
static std::string ket() { const std::string e = evt("JOG"); return e.empty() ? "" : e.substr(4, e.find(',', 4) - 4); }
static float vx() { return (g_vL + g_vR) / 2; }
static bool ngat() { return !g_on && g_setL == 0 && g_setR == 0; }
static void dat(float x, float y, float d) { TEST_ASSERT_NULL(navSetPoseManual(x, y, d * 3.14159265f / 180)); }
static void doiDung() { for (int k = 0; k < 100 && (g_vL != 0 || g_vR != 0); k++) vong(); }

void setUp() {
    g_ms += 100000 - g_ms % 1000;
    g_tx.clear();
    g_setL = g_setR = g_vL = g_vR = 0;
    g_on = g_stall = g_bL = g_bR = g_gyroBad = g_vtest = false;
    g_ping = true;
    g_tof = 2000; g_v = 140; g_vmax = 200; g_acc = g_dec = 300; g_vcmd = -1;
    g_batt = BattLevel::OK; g_b3 = Bat3sLevel::OK;
    safetyInit();
    navInit();
    followerSetSpeed(140);
    g_pose = Pose2D{0, 0, 0};
    dat(0, 0, 0);
    safetyOnValidFrame(g_ms);
}
void tearDown() {}

// ---------------------------------------------------------------- co ban
void test_bon_huong_va_toc_do() {
    int id = 1;
    for (const char* d : {"F", "B", "L", "R"}) {
        setUp();
        giu(d, id++, 1500);
        TEST_ASSERT_TRUE_MESSAGE(navMode() == NavMode::RUN, d);
        const float l = g_setL * wheelMmPerEncRev() / 60, r = g_setR * wheelMmPerEncRev() / 60;
        const float quay = 86 * 0.0174533f * 169 / 2;
        const float dl = *d == 'F' ? 140 : *d == 'B' ? -140 : *d == 'L' ? -quay : quay, dr = *d == 'F' ? 140 : *d == 'B' ? -140 : *d == 'L' ? quay : -quay;
        TEST_ASSERT_FLOAT_WITHIN_MESSAGE(2, dl, l, d);
        TEST_ASSERT_FLOAT_WITHIN_MESSAGE(2, dr, r, d);
    }
    setUp();
    followerSetSpeed(200); g_vmax = 100;                           // tran ha sau khi dat v: van bi kep
    giu("F", 9, 1500);
    TEST_ASSERT_FLOAT_WITHIN(1, 100, g_setL * wheelMmPerEncRev() / 60);
}
void test_tang_giam_theo_acc_dec() {
    g_acc = 100; g_dec = 200;
    jog("F", 1);
    float truoc = g_setL * wheelMmPerEncRev() / 60;
    for (int k = 0; k < 20; k++) {
        if (k % 5 == 0) jog("F", 1);
        vong();
        const float v = g_setL * wheelMmPerEncRev() / 60;
        TEST_ASSERT_TRUE(v - truoc <= 100 * 0.02f + 0.01f);
        truoc = v;
    }
    giu("F", 1, 2000);
    TEST_ASSERT_EQUAL_STRING("ACK", jog("0", 1).c_str());
    int n = 0;
    truoc = 140;
    while (navMode() == NavMode::RUN && n++ < 200) {
        vong();
        const float v = g_setL * wheelMmPerEncRev() / 60;
        if (navMode() == NavMode::RUN) TEST_ASSERT_FLOAT_WITHIN(0.1f, truoc - 4, v);
        truoc = v;
    }
    TEST_ASSERT_INT_WITHIN(2, 26, n);                               // 140 -> 40 mm/s o 200 mm/s2 = 0,5 s roi ngat
    TEST_ASSERT_TRUE(ngat() && navMode() == NavMode::IDLE);
    TEST_ASSERT_EQUAL_STRING("OK", ket().c_str());
    TEST_ASSERT_TRUE(evt("PAUSE").empty());
}
void test_mat_nhip_o_moi_thoi_diem() {
    for (int t = 20; t <= 1400; t += 20) {                          // nhip cuoi o moi pha: dang tang toc, da du toc
        setUp();
        for (int k = 0; k < t; k += 20) { if (k % 100 == 0) jog("F", 100 + t); vong(); }
        const uint32_t t0 = s_jog.tLast;
        while (navMode() == NavMode::RUN && g_ms - t0 < 2000) vong();
        TEST_ASSERT_TRUE_MESSAGE(g_ms - t0 > JOG_HB_MS && g_ms - t0 <= JOG_HB_MS + 20, "300 ms, do phan giai 1 tick");
        TEST_ASSERT_TRUE(ngat());
        TEST_ASSERT_EQUAL_STRING("HB", ket().c_str());
        TEST_ASSERT_EQUAL_STRING("END", jog("F", 100 + t).c_str());  // nhip toi muon
        TEST_ASSERT_TRUE(ngat() && navMode() == NavMode::IDLE);
        TEST_ASSERT_EQUAL_STRING("ACK", jog("F", 101 + t).c_str());  // nhan lai thi duoc
    }
}
void test_nhip_muon_va_dao_thu_tu() {
    giu("F", 5, 400);
    jog("0", 5);
    TEST_ASSERT_EQUAL_STRING("END", jog("F", 5).c_str());           // dang giam toc: khong tang lai
    const float v = g_setL;
    vong();
    TEST_ASSERT_TRUE(g_setL < v);
    doiDung();
    TEST_ASSERT_EQUAL_STRING("END", jog("F", 5).c_str());
    TEST_ASSERT_TRUE(navMode() == NavMode::IDLE && ngat());
    TEST_ASSERT_EQUAL_STRING("ACK", jog("0", 6).c_str());           // lenh tha toi truoc nhip dau
    TEST_ASSERT_EQUAL_STRING("END", jog("F", 6).c_str());
    TEST_ASSERT_TRUE(navMode() == NavMode::IDLE);
    giu("F", 7, 200);
    jog("0", 6);                                                    // lenh tha cu khong dung lan giu moi
    TEST_ASSERT_FALSE(s_jog.rel);
    TEST_ASSERT_EQUAL_STRING("RANGE", jog("B", 7).c_str());         // cung ma ma khac huong
}
void test_doi_huong_nhanh() {
    giu("F", 1, 1000);
    jog("0", 1);
    TEST_ASSERT_EQUAL_STRING("ACK", jog("B", 2).c_str());
    bool qua0 = false;
    float truoc = g_setL;
    for (int k = 0; k < 100; k++) {
        if (k % 5 == 0) TEST_ASSERT_EQUAL_STRING("ACK", jog("B", 2).c_str());
        vong();
        if (g_setL == 0) qua0 = true;
        if (truoc > 0) TEST_ASSERT_TRUE(g_setL >= 0);               // khong dao chieu khi chua ve 0
        truoc = g_setL;
    }
    TEST_ASSERT_TRUE(qua0 && g_setL < 0);
    TEST_ASSERT_EQUAL_STRING("ACK", jog("L", 3).c_str());           // chua tha: ma moi thay ma cu
    TEST_ASSERT_EQUAL_STRING("END", jog("B", 2).c_str());
    giu("L", 3, 1500);
    TEST_ASSERT_TRUE(g_setL < 0 && g_setR > 0);
}
void test_qua_15_giay() {
    jog("L", 1);                                                    // quay tai cho: khong ra bien
    int t = 0;
    for (; t < 20000 && navMode() == NavMode::RUN; t += 20) { if (t % 100 == 0) jog("L", 1); vong(); }
    TEST_ASSERT_INT_WITHIN(500, 15300, t);
    TEST_ASSERT_EQUAL_STRING("TIME", ket().c_str());
    TEST_ASSERT_EQUAL_STRING("END", jog("L", 1).c_str());
    TEST_ASSERT_TRUE(ngat());
}
void test_stop_pause_khi_dang_giu() {
    for (const char* l : {"STOP", "PAUSE"}) {
        setUp();
        giu("F", 1, 600);
        TEST_ASSERT_EQUAL_STRING("ACK", gui(l).c_str());
        TEST_ASSERT_TRUE_MESSAGE(ngat() && navMode() == NavMode::IDLE, l);
        TEST_ASSERT_EQUAL_STRING("END", jog("F", 1).c_str());
        TEST_ASSERT_TRUE(ngat());
        TEST_ASSERT_EQUAL_STRING("STATE", gui("GO").c_str());
    }
}
void test_mat_link_va_lenh_khac() {
    TEST_ASSERT_EQUAL_STRING("RANGE", jog("X", 1).c_str());
    TEST_ASSERT_EQUAL_STRING("RANGE", jog("F", 0).c_str());
    g_vtest = true; TEST_ASSERT_EQUAL_STRING("STATE", jog("F", 1).c_str()); g_vtest = false;
    TEST_ASSERT_EQUAL_STRING("END", jog("F", 1).c_str());           // bi tu choi: phai tha ra nhan lai
    TEST_ASSERT_EQUAL_STRING("ACK", gui("TURN", "1000").c_str());
    TEST_ASSERT_EQUAL_STRING("STATE", jog("F", 2).c_str());         // dang quay theo lenh khac
    gui("STOP");
    giu("F", 3, 400);
    TEST_ASSERT_EQUAL_STRING("STATE", gui("GOTO", "115,125").c_str());
    TEST_ASSERT_EQUAL_STRING("STATE", gui("TURN", "500").c_str());
    TEST_ASSERT_EQUAL_STRING("STATE", gui("EXIT").c_str());
    TEST_ASSERT_TRUE(s_jog.active);
}

// ---------------------------------------------------------------- ToF, pin, ket banh, gyro
void test_tof() {
    giu("F", 1, 800);
    g_tof = tofStopMmAt(140) - 1;
    vong();
    TEST_ASSERT_TRUE(ngat());
    TEST_ASSERT_EQUAL_STRING("TOF", ket().c_str());
    TEST_ASSERT_FALSE(evt("PAUSE").empty());
    doiDung();
    TEST_ASSERT_EQUAL_STRING("TOF", jog("F", 2).c_str());
    for (const char* d : {"B", "L", "R"}) {                         // lui va quay khong bi ToF chan
        setUp();
        g_tof = 60;
        giu(d, 5, 400);
        TEST_ASSERT_TRUE_MESSAGE(navMode() == NavMode::RUN, d);
    }
}
void test_pin_ket_banh_gyro() {
    giu("B", 1, 400); g_batt = BattLevel::CRIT; vong();
    TEST_ASSERT_TRUE(ngat()); TEST_ASSERT_EQUAL_STRING("BATT", ket().c_str());
    TEST_ASSERT_EQUAL_STRING("BATT", jog("B", 2).c_str());
    setUp(); giu("B", 1, 400); g_b3 = Bat3sLevel::CRIT; vong();
    TEST_ASSERT_TRUE(ngat()); TEST_ASSERT_EQUAL_STRING("BAT3S", ket().c_str());
    setUp(); g_stall = true; giu("F", 1, 3000);
    TEST_ASSERT_TRUE(ngat()); TEST_ASSERT_EQUAL_STRING("STALL_L", ket().c_str());
    TEST_ASSERT_EQUAL_STRING("PAUSE,STALL_L", evt("PAUSE").substr(0, 13).c_str());
    setUp(); giu("L", 1, 400); g_gyroBad = true; vong();
    TEST_ASSERT_TRUE(ngat()); TEST_ASSERT_EQUAL_STRING("GYRO_BAD", ket().c_str());
    setUp(); giu("R", 1, 400); g_sat++; vong();
    TEST_ASSERT_TRUE(ngat()); TEST_ASSERT_EQUAL_STRING("GYRO_SAT", ket().c_str());
    setUp(); g_gyroBad = true; giu("F", 1, 400);                    // di thang: gyro loi khong dung, nhu bam duong
    TEST_ASSERT_TRUE(navMode() == NavMode::RUN);
    setUp(); giu("F", 1, 400); g_ping = false;                      // mat link: nhip cung mat, 300 ms toi truoc 500 ms
    cho(17);
    TEST_ASSERT_TRUE(ngat());
}

// ---------------------------------------------------------------- can
// Cham can khi dang di `d` -> goc nao, roi thu ca 4 huong.
static void cham(const char* d, bool trai, bool phai) {
    setUp();
    giu(d, 1, 500);
    g_bL = trai; g_bR = phai;
    vong();
    TEST_ASSERT_TRUE_MESSAGE(ngat(), d);
    TEST_ASSERT_EQUAL_STRING("BUMP", ket().c_str());
    TEST_ASSERT_EQUAL_STRING("PAUSE,BUMP", evt("PAUSE").substr(0, 10).c_str());
    doiDung();
}
void test_tung_goc_can() {
    struct { const char* di; bool l, r; const char* thoat; } ca[] = {
        {"F", true, false, "B"}, {"F", false, true, "B"}, {"F", true, true, "B"},      // TT, TP
        {"B", true, false, "F"}, {"B", false, true, "F"}, {"B", true, true, "F"},      // ST, SP
        {"L", true, false, "F"}, {"L", false, true, "B"}, {"L", true, true, ""},       // CCW: L = ST, R = TP
        {"R", true, false, "B"}, {"R", false, true, "F"}, {"R", true, true, ""}};      // CW:  L = TT, R = SP
    for (auto& c : ca) {
        int id = 10;
        for (const char* d : {"F", "B", "L", "R"}) {
            cham(c.di, c.l, c.r);
            const bool duoc = strcmp(d, c.thoat) == 0;
            TEST_ASSERT_EQUAL_STRING_MESSAGE(duoc ? "ACK" : "BUMP", jog(d, ++id).c_str(), (std::string(c.di) + (c.l ? "L" : "") + (c.r ? "R" : "") + " thu " + d).c_str());
            if (!duoc) { vong(); TEST_ASSERT_TRUE(ngat()); continue; }
            const float x0 = g_pose.x_m, y0 = g_pose.y_m, c = cosf(g_pose.th_rad), sn = sinf(g_pose.th_rad);
            float vm = 0;
            int t = 0;
            for (; t < 6000 && navMode() == NavMode::RUN; t += 20) {
                if (t % 100 == 0) jog(d, id);
                vong();
                if (fabsf(vx()) > vm) vm = fabsf(vx());
            }
            doiDung();
            const float di = ((g_pose.x_m - x0) * c + (g_pose.y_m - y0) * sn) * 1000 * (*d == 'F' ? 1 : -1);
            TEST_ASSERT_TRUE_MESSAGE(vm <= 61, "kep 60 mm/s");
            TEST_ASSERT_TRUE_MESSAGE(di > 75 && di <= 100, "toi da 100 mm");
            TEST_ASSERT_EQUAL_STRING("DIST", ket().c_str());
        }
    }
}
void test_can_khong_ro_goc() {
    g_bL = true;                                                    // bi ep luc xe dung yen
    vong();
    int id = 1;
    for (const char* d : {"F", "B", "L", "R"}) TEST_ASSERT_EQUAL_STRING_MESSAGE("BUMP", jog(d, id++).c_str(), d);
    g_bL = false;
    vong();
    TEST_ASSERT_EQUAL_STRING("ACK", jog("F", 20).c_str());
}
void test_thoat_can_cham_lai() {
    cham("F", true, false);
    giu("B", 2, 300);
    TEST_ASSERT_TRUE(navMode() == NavMode::RUN);
    g_bL = false; cho(3); jog("B", 2);
    g_bL = true; vong();                                            // cong tac nhay khi dang lui: khong duoc doc thanh "can sau -> cho tien"
    TEST_ASSERT_TRUE(ngat());
    doiDung();
    int id = 30;
    for (const char* d : {"F", "B", "L", "R"}) TEST_ASSERT_EQUAL_STRING_MESSAGE("BUMP", jog(d, id++).c_str(), d);
    cham("F", true, false);
    giu("B", 2, 300);
    g_bR = true; vong();                                            // can SAU ben kia: thay duoc, dung
    TEST_ASSERT_TRUE(ngat());
}

// ---------------------------------------------------------------- bien
void test_khong_ra_khoi_bien() {
    int id = 100;
    for (float v : {60.0f, 140.0f, 200.0f})
        for (float dec : {100.0f, 300.0f, 600.0f})
            for (int g = 0; g < 360; g += 15)
                for (const char* d : {"F", "B"}) {
                    setUp();
                    followerSetSpeed(v); g_dec = dec;
                    dat(0, 100, (float)g);
                    bool ok = true;
                    float gan = 1e9f;
                    ++id;
                    for (int t = 0; t < 60000; t += 20) {
                        if (t % 10000 == 9980) ++id;                             // qua 15 s mot lan giu: doi ma
                        if (t % 100 == 0 && jog(d, id) != "ACK") break;
                        vong();
                        const float x = g_pose.x_m * 1000, y = g_pose.y_m * 1000;
                        ok = ok && mapBoundsWhy(x, y) == nullptr;
                        if (navMode() != NavMode::RUN) break;
                    }
                    for (int k = 0; k < 50; k++) { vong(); ok = ok && mapBoundsWhy(g_pose.x_m * 1000, g_pose.y_m * 1000) == nullptr; }
                    for (int k = 0; k < 4; k++) gan = fminf(gan, jogGap(kMap, k, g_pose.x_m * 1000, g_pose.y_m * 1000));
                    TEST_ASSERT_TRUE(ok);
                    TEST_ASSERT_EQUAL_STRING("BOUNDS", ket().c_str());
                    TEST_ASSERT_TRUE(gan >= MAP_MARGIN_MM && gan <= MAP_MARGIN_MM + 40);      // dung sat, khong dung qua som
                    TEST_ASSERT_EQUAL_STRING("WALL", jog(d, ++id).c_str());                  // van huong ra bien: khong nhan
                }
}
void test_dang_o_ngoai_bien() {
    const float X = MAP_X_MAX_MM - 120.0f;                          // cach bien +x 120 mm
    dat(X, 100, 0);
    TEST_ASSERT_EQUAL_STRING("WALL", jog("F", 1).c_str());
    TEST_ASSERT_EQUAL_STRING("WALL", jog("L", 2).c_str());
    TEST_ASSERT_EQUAL_STRING("WALL", jog("R", 3).c_str());
    giu("B", 4, 1500);
    TEST_ASSERT_TRUE(navMode() == NavMode::RUN && g_pose.x_m * 1000 < X - 60);
    setUp(); dat(X, 100, 90);                                       // song song bien: khoang cach khong tang
    TEST_ASSERT_EQUAL_STRING("WALL", jog("F", 1).c_str());
    TEST_ASSERT_EQUAL_STRING("WALL", jog("B", 2).c_str());
    setUp(); dat(MAP_X_MAX_MM + 50.0f, 100, 180);                   // han ngoai khung
    giu("F", 1, 1000);
    TEST_ASSERT_TRUE(navMode() == NavMode::RUN);
    setUp(); dat(MAP_X_MAX_MM - 199.0f, 100, 0);
    TEST_ASSERT_EQUAL_STRING("WALL", jog("L", 1).c_str());
    setUp(); dat(MAP_X_MAX_MM - 200.0f, 100, 0);
    TEST_ASSERT_EQUAL_STRING("ACK", jog("L", 1).c_str());
    vong();
    g_pose.x_m += 0.002f;                                           // dang quay ma xe xuong duoi 200 mm
    vong();
    TEST_ASSERT_TRUE(ngat());
    TEST_ASSERT_EQUAL_STRING("WALL", ket().c_str());
}
void test_hinh_cam() {
    static const MapRect o[] = {{500, -200, 900, 200}};
    const MapDef m{-3000, 3000, -3000, 3000, o, 1};
    TEST_ASSERT_FLOAT_WITHIN(0.1f, 300, jogFree(m, 0, 0, 0, 1000));
    TEST_ASSERT_FLOAT_WITHIN(1, 1.0e6f, jogFree(m, 0, 0, 3.14159265f, 1000));
    TEST_ASSERT_FLOAT_WITHIN(1, 0, jogFree(m, 350, 0, 0, 100));
    TEST_ASSERT_FLOAT_WITHIN(1, 1.0e6f, jogFree(m, 350, 0, 3.14159265f, 500));
    for (float x = -300; x < 1200; x += 31)
        for (float y = -500; y < 500; y += 37) {
            float d = 1e9f;
            for (int k = 0; k < 5; k++) d = fminf(d, jogGap(m, k, x, y));
            TEST_ASSERT_EQUAL(mapClearWhyIn(m, x, y, 200) != nullptr, d < 200);      // cung phep do voi firmware
        }
}
void test_chua_pose() {
    navInit();                                                      // loc = 0
    followerSetSpeed(200);
    g_pose = Pose2D{5, 5, 0};                                       // so vo nghia: khong duoc dung de xet bien
    giu("F", 1, 1500);
    TEST_ASSERT_TRUE(navMode() == NavMode::RUN);
    TEST_ASSERT_FLOAT_WITHIN(0.5f, 60, g_setL * wheelMmPerEncRev() / 60);
    jog("0", 1); doiDung(); cho(5);
    giu("L", 2, 1500);
    TEST_ASSERT_FLOAT_WITHIN(0.5f, 30, odomW() * 57.29578f);
    navSetTayW(200);
    giu("L", 2, 500);
    TEST_ASSERT_FLOAT_WITHIN(0.5f, 30, odomW() * 57.29578f);
    navSetTayW(TURN_TAY_W_DEF_DPS);
    TEST_ASSERT_EQUAL_STRING("NOLOC", (gui("STOP"), gui("TURN", "500")).c_str());    // lenh khac van doi POSE
}
void test_khung_bao() {
    navSendCap();
    TEST_ASSERT_EQUAL_STRING("CAP,JOG,300", evt("CAP,JOG").c_str());
    giu("L", 1, 1000); jog("0", 1); doiDung(); cho(3);
    int mm = 0, mrad = 0;
    TEST_ASSERT_EQUAL_INT(2, sscanf(evt("JOG").c_str(), "JOG,OK,L,%d,%d", &mm, &mrad));
    TEST_ASSERT_TRUE(mrad > 1000 && mm < 5);
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_bon_huong_va_toc_do);
    RUN_TEST(test_tang_giam_theo_acc_dec);
    RUN_TEST(test_mat_nhip_o_moi_thoi_diem);
    RUN_TEST(test_nhip_muon_va_dao_thu_tu);
    RUN_TEST(test_doi_huong_nhanh);
    RUN_TEST(test_qua_15_giay);
    RUN_TEST(test_stop_pause_khi_dang_giu);
    RUN_TEST(test_mat_link_va_lenh_khac);
    RUN_TEST(test_tof);
    RUN_TEST(test_pin_ket_banh_gyro);
    RUN_TEST(test_tung_goc_can);
    RUN_TEST(test_can_khong_ro_goc);
    RUN_TEST(test_thoat_can_cham_lai);
    RUN_TEST(test_khong_ra_khoi_bien);
    RUN_TEST(test_dang_o_ngoai_bien);
    RUN_TEST(test_hinh_cam);
    RUN_TEST(test_chua_pose);
    RUN_TEST(test_khung_bao);
    return UNITY_END();
}
