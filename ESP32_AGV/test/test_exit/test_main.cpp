// test_exit - lenh EXIT (ban 1.8.3-bien, thu nghiem): loi exit_core.h + duong lenh that. Bien dich CODE THAT: commands.cpp + nav.cpp + follower.cpp (+ protocol.cpp,
// path_plan.cpp cua env native); gia lap UART, odometry, vong toc do, safety, nofix. Khong cham phan cung.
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
static uint32_t micros() { return g_ms * 1000u; }   // nav.cpp: planbench

#include "../../src/commands.cpp"
#include "../../src/follower.cpp"
#include "../../src/nav.cpp"

// ---------------------------------------------------------------- gia lap
static std::vector<std::string> g_tx;       // than khung / ACK / NAK da gui
static Pose2D g_pose;
static float g_veer = 0;                    // rad/s xe tu lech (banh truot)
static float g_minRpm = 1e9f;               // rpm banh nho nhat tung ra lenh khi dang chay
static float g_rpmL = 0, g_rpmR = 0;
static bool g_frozen = false;               // banh quay ma huong khong doi
static float g_pct = 30;                    // % PWM gia (0 = khong bao ket banh)
static bool g_stallRpm = false;
static bool g_link = true, g_vtest = false, g_nofix = false;
static const char* g_block = nullptr;       // safetyHardStopWhy()

bool linkSendBody(const char* b) { g_tx.push_back(b); return true; }
void roomSendEvt(uint32_t) { linkSendBody("EVT,0,ROOM"); }
void linkLog(const char*, ...) {}
void linkAck(uint16_t seq, const char* cmd, const char* info) {
    g_tx.push_back("ACK," + std::to_string(seq) + "," + cmd + (info ? std::string(",") + info : ""));
}
void linkNak(uint16_t seq, const char* cmd, const char* code) {
    g_tx.push_back("NAK," + std::to_string(seq) + "," + cmd + "," + code);
}
uint32_t linkFrameErrors() { return 0; }
void linkClearFrameErrors() {}
void speedCtrlOff() { g_rpmL = g_rpmR = 0; }
void speedCtrlSetRpm(float l, float r) { g_rpmL = l; g_rpmR = r; }
void speedCtrlGetGains(float& p, float& i, float& d) { p = i = d = 0; }
float speedCtrlRpmL() { return g_stallRpm ? 0.0f : g_rpmL; }
float speedCtrlRpmR() { return g_stallRpm ? 0.0f : g_rpmR; }
float speedCtrlPctL() { return g_rpmL == 0 ? 0.0f : g_pct; }
float speedCtrlPctR() { return g_rpmR == 0 ? 0.0f : g_pct; }
Pose2D odomPose() { return g_pose; }
float odomV() { return 0; }
float odomW() { return 0; }
void odomSetPose(const Pose2D& p) { g_pose = p; }
void odomApplyFix(float x, float y, float th) { g_pose = Pose2D{x / 1000.0f, y / 1000.0f, th}; }
bool safetyLinkOk(uint32_t) { return g_link; }
uint16_t safetyErrors() { return 0; }
bool safetyClear() { return true; }
bool safetyMapBoundsOk(float x, float y, const char**) { return mapBoundsWhy(x, y) == nullptr; }
bool safetyMapTurnOk(float x, float y, const char**) { return mapTurnWhy(x, y) == nullptr; }
bool safetyMapTurnTayOk(float x, float y, const char**) { return mapTurnTayWhy(x, y) == nullptr; }
const char* safetyJogWhy(MoveDir, bool&) { return nullptr; }
void safetyBumpForget() {}
void tofSetVCmd(float) {}
void tofClearVCmd() {}
const char* safetyHardStopWhy() { return g_block; }
bool vtestActive() { return g_vtest; }
void buzzerBeep(uint32_t) {}
bool nofixHas(int, int) { return false; }
bool nofixWaiting() { return false; }
void nofixArrive() {}
ExpectRes nofixStep(uint32_t, bool) { return ExpectRes::WAITING; }
void nofixOnFix() {}
void nofixCancel() {}
bool nofixBlocked() { return g_nofix; }
float wheelBaseMm() { return 159.0f; }
float accMmS2() { return MOVE_ACC_MM_S2; }
float decMmS2() { return MOVE_ACC_MM_S2; }
float vXeMaxMmS() { return 200.0f; }
OdomDiag odomDiag() { return OdomDiag{}; }
float vXeMaxClamp(float v, const char*) { return v > 200.0f ? 200.0f : v; }

// ---------------------------------------------------------------- tien ich
static uint16_t g_seq = 0;

static void send(const std::string& body) {        // di qua parseLine + cmdHandle nhu khung that
    char buf[64];
    snprintf(buf, sizeof(buf), "$%s", body.c_str());
    proto::Frame f;
    TEST_ASSERT_TRUE(proto::parseLine(buf, strlen(buf), f, true) == proto::Status::OK);
    cmdHandle(f);
}
static std::string lastAckNak() {
    for (size_t k = g_tx.size(); k-- > 0;)
        if (g_tx[k].compare(0, 3, "ACK") == 0 || g_tx[k].compare(0, 3, "NAK") == 0) return g_tx[k];
    return "";
}
static std::string cmd(const char* name, const char* arg = nullptr) {   // -> "ACK" / ma NAK
    const uint16_t seq = ++g_seq;
    send(std::string(name) + "," + std::to_string(seq) + (arg ? std::string(",") + arg : ""));
    const std::string r = lastAckNak();
    if (r.compare(0, 3, "ACK") == 0) return "ACK";
    return r.substr(r.rfind(',') + 1);
}

static void tick(int n = 1) {
    for (int k = 0; k < n; k++) {
        g_ms += 20;
        if (!g_frozen) {
            const float mm = wheelMmPerEncRev() / 60.0f;
            const float dth = (g_rpmR - g_rpmL) * mm / wheelBaseMm() * 0.02f;
            const float ds = (g_rpmR + g_rpmL) / 2.0f * mm * 0.02f / 1000.0f;
            g_pose.x_m += ds * cosf(g_pose.th_rad);
            g_pose.y_m += ds * sinf(g_pose.th_rad);
            g_pose.th_rad = odomWrap(g_pose.th_rad + dth + (g_rpmL != 0 ? g_veer * 0.02f : 0.0f));
        }
        navTick(g_ms, 0.02f);
        if (navMode() == NavMode::RUN) {
            if (g_rpmL < g_minRpm) g_minRpm = g_rpmL;
            if (g_rpmR < g_minRpm) g_minRpm = g_rpmR;
        }
    }
}
static void runUntilStopped(int maxTicks = 1000) {
    for (int k = 0; k < maxTicks && navMode() == NavMode::RUN; k++) tick();
}
static std::string evt(const char* code) {          // than $EVT cuoi cung co ma do ("" = khong co)
    const std::string key = std::string(",") + code;
    for (size_t k = g_tx.size(); k-- > 0;)
        if (g_tx[k].compare(0, 4, "EVT,") == 0 && g_tx[k].find(key) != std::string::npos)
            return g_tx[k].substr(g_tx[k].find(key) + 1);
    return "";
}

static constexpr float PI_F = 3.14159265f;
// Phong that e9f8a8bc (config_room.h 20/12/2026).
static const MapRect kR[] = {{-1510, -2250, -510, -1000}, {-510, -2250, -10, -1550}, {-10, -2250, 240, -1550},
                             {-10, 1250, 240, 1750}, {240, 1250, 1240, 1750}};
static const MapDef kThat{-1510, 1240, -2250, 1750, kR, 5};
static double rad(double d) { return d * 3.14159265358979323846 / 180.0; }

static void dat(float x, float y, float do_) {
    TEST_ASSERT_NULL(navSetPoseManual(x, y, do_ * PI_F / 180.0f));
}
// Phong mac dinh: x_max = 1355. Xe cach bien +x 179 mm, mui quay vao trong.
static void satBien() { dat(MAP_X_MAX_MM - 179.0f, 115, 180); }

void setUp() {
    g_ms += 100000;
    g_tx.clear();
    g_rpmL = g_rpmR = 0;
    g_veer = 0; g_minRpm = 1e9f; g_frozen = g_stallRpm = false; g_pct = 30;
    g_link = true; g_vtest = g_nofix = false; g_block = nullptr;
    navInit();
}
void tearDown() {}

// ---------------------------------------------------------------- loi
void test_ca_that() {
    ExitRay r;
    TEST_ASSERT_TRUE(exitPlan(kThat, 1061, 728, rad(-147.8), r) == ExitWhy::OK);
    TEST_ASSERT_EQUAL_INT(210, r.out);
    TEST_ASSERT_EQUAL_INT(230, r.stop);
    TEST_ASSERT_TRUE(exitPlan(kThat, 1061, 728, 0, r) == ExitWhy::WALL);            // quay vao tuong
    TEST_ASSERT_TRUE(exitPlan(kThat, 1061, 728, rad(90), r) == ExitWhy::WALL);      // doc theo tuong: khong bao gio ra
    TEST_ASSERT_EQUAL_INT(0, r.out);
    TEST_ASSERT_EQUAL_INT(EXIT_MAX_MM, r.free);
}
void test_khoang_cach_trung_mapclear() {      // exitMin < clear <=> mapClearWhyIn khac nullptr
    for (int x = -1500; x < 1240; x += 37)
        for (int y = -2240; y < 1750; y += 41) {
            double d[EXIT_N_MAX];
            const int n = exitDist(kThat, x, y, d);
            for (int c : {0, 200, 350})
                TEST_ASSERT_EQUAL(mapClearWhyIn(kThat, (float)x, (float)y, c) != nullptr, exitMin(d, n) < c);
        }
}
void test_canh_thang() {
    const MapDef m{0, 3000, 0, 3000, nullptr, 0};
    ExitRay r;
    TEST_ASSERT_TRUE(exitPlan(m, 100, 1500, 0, r) == ExitWhy::OK);
    TEST_ASSERT_EQUAL_INT(250, r.out);
    TEST_ASSERT_TRUE(exitPlan(m, 40, 1500, 0, r) == ExitWhy::WALL);                 // 310 mm > 300
    TEST_ASSERT_TRUE(exitPlan(m, 50, 1500, 0, r) == ExitWhy::OK);
    TEST_ASSERT_EQUAL_INT(300, r.out);
    TEST_ASSERT_EQUAL_INT(300, r.stop);                                             // khong con cho di them
    TEST_ASSERT_TRUE(exitPlan(m, 100, 1500, rad(180), r) == ExitWhy::WALL);
    TEST_ASSERT_EQUAL_INT(10, r.free);                                              // chi cho lai gan them 10 mm
    TEST_ASSERT_TRUE(exitPlan(m, 220, 1500, rad(180), r) == ExitWhy::WALL);
    TEST_ASSERT_EQUAL_INT(20, r.free);                                              // tu >= 200: khong duoc xuong duoi 200
    TEST_ASSERT_TRUE(exitPlan(m, 1500, 1500, 0, r) == ExitWhy::CLEAR);
}
void test_goc_lom() {                          // goc phong: phai ra xa CA HAI canh
    const MapDef m{0, 3000, 0, 3000, nullptr, 0};
    ExitRay r;
    TEST_ASSERT_TRUE(exitPlan(m, 200, 200, rad(45), r) == ExitWhy::OK);
    TEST_ASSERT_TRUE(exitPlan(m, 200, 200, 0, r) == ExitWhy::WALL);
    TEST_ASSERT_TRUE(exitPlan(m, 200, 200, rad(-10), r) == ExitWhy::WALL);
    TEST_ASSERT_TRUE(exitPlan(m, 100, 100, rad(45), r) == ExitWhy::WALL);           // 354 mm > 300
}
void test_goc_loi() {                          // mep ngoai cua hinh cam
    static const MapRect o[] = {{0, 0, 1000, 1000}};
    const MapDef m{0, 4000, 0, 4000, o, 1};
    ExitRay r;
    TEST_ASSERT_TRUE(exitPlan(m, 1150, 1100, 0, r) == ExitWhy::OK);
    TEST_ASSERT_TRUE(exitPlan(m, 1150, 1100, rad(90), r) == ExitWhy::OK);
    TEST_ASSERT_TRUE(exitPlan(m, 1150, 1100, rad(-135), r) == ExitWhy::WALL);       // vao hinh
}
void test_khe_hep_ngo_cut_ngoai_phong() {
    static const MapRect khe[] = {{0, 0, 1000, 2000}, {1600, 0, 3000, 2000}};
    static const MapRect cut[] = {{0, 0, 1000, 2000}, {1600, 0, 3000, 2000}, {1000, 0, 1600, 500}};
    const MapDef mk{0, 3000, 0, 4000, khe, 2}, mc{0, 3000, 0, 4000, cut, 3};
    ExitRay r;
    TEST_ASSERT_TRUE(exitPlan(mk, 1300, 1000, rad(90), r) == ExitWhy::NARROW);
    TEST_ASSERT_TRUE(exitPlan(mc, 1300, 700, rad(90), r) == ExitWhy::NARROW);
    TEST_ASSERT_TRUE(exitPlan(kThat, 1300, 0, rad(180), r) == ExitWhy::ROOM);       // ngoai bien
    TEST_ASSERT_TRUE(exitPlan(kThat, 700, 1400, rad(-90), r) == ExitWhy::ROOM);     // trong hinh cam
}

// ---------------------------------------------------------------- duong lenh that
void test_chay_toi_khi_da_ra() {
    satBien();
    TEST_ASSERT_EQUAL_STRING("ACK", cmd("EXIT").c_str());
    TEST_ASSERT_EQUAL_STRING("ACK,1,EXIT,210", ("ACK,1" + lastAckNak().substr(lastAckNak().find(",EXIT"))).c_str());
    TEST_ASSERT_TRUE(navMode() == NavMode::RUN);
    runUntilStopped();
    TEST_ASSERT_TRUE(navMode() == NavMode::DONE);
    int s = 0, e = 0;
    TEST_ASSERT_EQUAL_INT(2, sscanf(evt("EXIT").c_str(), "EXIT,OK,%d,%d", &s, &e));
    TEST_ASSERT_INT_WITHIN(3, 207, s);                                              // x = 990 (o gridPlanOk) o 186 mm, them 20
    TEST_ASSERT_TRUE(g_minRpm > 0);                                                 // khong lui, khong quay tai cho
    TEST_ASSERT_TRUE(safetyMapTurnOk(g_pose.x_m * 1000, g_pose.y_m * 1000, nullptr));
    TEST_ASSERT_EQUAL_STRING("STATE", cmd("GO").c_str());
    TEST_ASSERT_EQUAL_STRING("CLEAR", cmd("EXIT").c_str());
    TEST_ASSERT_EQUAL_STRING("ACK", cmd("TURN", "500").c_str());                    // da quay duoc
}
void test_toc_do_60_giu_huong() {
    satBien();
    g_veer = 0.05f;                                                                 // xe tu lech: phai chinh nhe
    cmd("EXIT");
    float vMax = 0;
    while (navMode() == NavMode::RUN) {
        tick();
        const float v = (g_rpmL + g_rpmR) / 2 * wheelMmPerEncRev() / 60;
        if (v > vMax) vMax = v;
    }
    TEST_ASSERT_FLOAT_WITHIN(0.5f, 60, vMax);
    TEST_ASSERT_TRUE(navMode() == NavMode::DONE);
    TEST_ASSERT_TRUE(g_minRpm > 0);
}
void test_tu_choi() {
    TEST_ASSERT_EQUAL_STRING("NOLOC", cmd("EXIT").c_str());
    satBien();
    g_link = false; TEST_ASSERT_EQUAL_STRING("STATE", cmd("EXIT").c_str()); g_link = true;
    g_vtest = true; TEST_ASSERT_EQUAL_STRING("STATE", cmd("EXIT").c_str()); g_vtest = false;
    g_nofix = true; TEST_ASSERT_EQUAL_STRING("STATE", cmd("EXIT").c_str()); g_nofix = false;
    g_block = "BUMP"; TEST_ASSERT_EQUAL_STRING("BUMP", cmd("EXIT").c_str());
    g_block = "BATT"; TEST_ASSERT_EQUAL_STRING("BATT", cmd("EXIT").c_str());        // 1S hoac 3S
    g_block = nullptr;
    dat(MAP_X_MAX_MM + 10.0f, 115, 180); TEST_ASSERT_EQUAL_STRING("ROOM", cmd("EXIT").c_str());
    dat(115, 125, 0); TEST_ASSERT_EQUAL_STRING("CLEAR", cmd("EXIT").c_str());
    dat(MAP_X_MAX_MM - 179.0f, 115, 0); TEST_ASSERT_EQUAL_STRING("WALL", cmd("EXIT").c_str());
    TEST_ASSERT_TRUE(navMode() == NavMode::IDLE);
    satBien();
    TEST_ASSERT_EQUAL_STRING("ACK", cmd("EXIT").c_str());
    TEST_ASSERT_EQUAL_STRING("STATE", cmd("EXIT").c_str());                         // dang RUN
}
// Moi ly do dung: PAUSE + EVT EXIT cung ly do, GO bi tu choi, $EXIT moi kiem lai tu dau.
static void dungVi(const char* why) {
    char e[40];
    snprintf(e, sizeof(e), "PAUSE,%s", why);
    TEST_ASSERT_TRUE_MESSAGE(navMode() == NavMode::PAUSE, why);
    TEST_ASSERT_EQUAL_STRING(why, navPauseWhy());
    TEST_ASSERT_FALSE_MESSAGE(evt(e).empty(), why);
    snprintf(e, sizeof(e), "EXIT,%s,", why);
    TEST_ASSERT_FALSE_MESSAGE(evt(e).empty(), why);
    TEST_ASSERT_EQUAL_FLOAT(0, g_rpmL);
    TEST_ASSERT_EQUAL_STRING_MESSAGE("STATE", cmd("GO").c_str(), why);
    TEST_ASSERT_TRUE(navMode() == NavMode::PAUSE);
}
static void chay(int n = 20) { satBien(); TEST_ASSERT_EQUAL_STRING("ACK", cmd("EXIT").c_str()); tick(n); }
void test_dung_user_link_an_toan() {
    chay(); TEST_ASSERT_EQUAL_STRING("ACK", cmd("PAUSE").c_str()); dungVi("USER");
    TEST_ASSERT_EQUAL_STRING("ACK", cmd("EXIT").c_str());                           // gui lai tu dau thi duoc
    navPause("USER");
    chay(); g_link = false; tick(); g_link = true; dungVi("LINK");
    for (const char* w : {"TOF", "BUMP", "BATT", "BAT3S"}) {                        // safetyGuard cua t08_path goi navPause
        chay(); navPause(w, strcmp(w, "TOF") == 0 ? 150 : -1); dungVi(w);
    }
}
void test_dung_stall_timeout() {
    chay(2); g_stallRpm = true; g_frozen = true; tick(60); dungVi("STALL_L");
    g_stallRpm = false;
    chay(2); g_pct = 5; g_frozen = true; tick(1600); dungVi("TIMEOUT");
}
void test_dung_yaw() {
    chay(); g_pose.th_rad = odomWrap(g_pose.th_rad + 11 * PI_F / 180); tick(); dungVi("EXIT_YAW");
}
void test_dung_law_dist() {
    chay(2); g_pose.x_m = (MAP_X_MAX_MM - 165.0f) / 1000; tick(); dungVi("EXIT_LAW");       // 179 -> 165: giam qua 10
    chay(2); g_pose.y_m = (MAP_Y_MAX_MM - 199.0f) / 1000; tick(); dungVi("EXIT_LAW");       // canh khac tu >= 200 xuong 199
    chay(2); g_pose.y_m -= 0.305f; tick(); dungVi("EXIT_DIST");                             // 305 mm, van sat bien
}
void test_stop_giua_chung() {
    chay();
    TEST_ASSERT_EQUAL_STRING("ACK", cmd("STOP").c_str());
    TEST_ASSERT_TRUE(navMode() == NavMode::IDLE);
    TEST_ASSERT_FALSE(evt("EXIT,STOP,").empty());
    TEST_ASSERT_EQUAL_STRING("STATE", cmd("GO").c_str());
}
void test_pose_bi_tu_choi_suot_luc_chay() {
    satBien();
    tick(60);                                                                       // cua so dung yen da day
    char a[48];
    snprintf(a, sizeof(a), "%d,115,3141", MAP_X_MAX_MM - 170);
    TEST_ASSERT_EQUAL_STRING("ACK", cmd("EXIT").c_str());
    for (int k = 0; k < 20; k++) {                                                  // tu tick dau, odomV gia = 0 nen "dung yen"
        const float x = g_pose.x_m;
        TEST_ASSERT_EQUAL_STRING("STATE", cmd("POSE", a).c_str());
        TEST_ASSERT_EQUAL_FLOAT(x, g_pose.x_m);
        TEST_ASSERT_NOT_NULL(navSetPoseManual(0, 0, 0));
        tick();
    }
    runUntilStopped();
    TEST_ASSERT_EQUAL_STRING("ACK", cmd("POSE", a).c_str());                        // dung roi thi nhan lai
}
void test_seq_lap_khong_chay_lan_hai() {
    satBien();
    send("EXIT,900");
    runUntilStopped();
    satBien();
    send("EXIT,900");
    TEST_ASSERT_EQUAL_STRING("ACK,900,EXIT", lastAckNak().c_str());
    TEST_ASSERT_TRUE(navMode() == NavMode::DONE);
}
void test_het_cho_thi_dung_ngay_van_thanh_cong() {
    dat(MAP_X_MIN_MM + 51.0f, 115, 0);                                              // ra o 299 mm: khong con 20 mm
    TEST_ASSERT_EQUAL_STRING("ACK", cmd("EXIT").c_str());
    runUntilStopped();
    TEST_ASSERT_TRUE(navMode() == NavMode::DONE);
    int s = 0;
    TEST_ASSERT_EQUAL_INT(1, sscanf(evt("EXIT").c_str(), "EXIT,OK,%d", &s));
    TEST_ASSERT_TRUE(s >= 299 && s <= 300);
}
void test_lenh_khac_giu_nguyen() {
    satBien();                                                                      // < 200 mm
    TEST_ASSERT_EQUAL_STRING("WALL", cmd("TURN", "500").c_str());
    TEST_ASSERT_EQUAL_STRING("STATE", cmd("GOTO", "115,125").c_str());
    dat(115, 125, 0);
    TEST_ASSERT_EQUAL_STRING("ACK", cmd("GOTO", "615,125").c_str());
    tick(10);
    g_pose.x_m = (MAP_X_MAX_MM - 179.0f) / 1000;                                    // GOTO van dung vi BOUNDS o 200 mm
    tick();
    TEST_ASSERT_EQUAL_STRING("BOUNDS", navPauseWhy());
    g_pose.th_rad = PI_F;
    TEST_ASSERT_EQUAL_STRING("ACK", cmd("EXIT").c_str());                           // PAUSE vi BOUNDS -> EXIT; duong cu bi bo
    runUntilStopped();
    TEST_ASSERT_TRUE(navMode() == NavMode::DONE);
    TEST_ASSERT_EQUAL_STRING("STATE", cmd("GO").c_str());
}
void test_exit_bi_tu_choi_khong_mat_duong_cu() {
    dat(115, 125, 0);
    cmd("GOTO", "615,125");
    tick(10);
    cmd("PAUSE");
    TEST_ASSERT_EQUAL_STRING("CLEAR", cmd("EXIT").c_str());
    TEST_ASSERT_EQUAL_STRING("ACK", cmd("GO").c_str());
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_ca_that);
    RUN_TEST(test_khoang_cach_trung_mapclear);
    RUN_TEST(test_canh_thang);
    RUN_TEST(test_goc_lom);
    RUN_TEST(test_goc_loi);
    RUN_TEST(test_khe_hep_ngo_cut_ngoai_phong);
    RUN_TEST(test_chay_toi_khi_da_ra);
    RUN_TEST(test_toc_do_60_giu_huong);
    RUN_TEST(test_tu_choi);
    RUN_TEST(test_dung_user_link_an_toan);
    RUN_TEST(test_dung_stall_timeout);
    RUN_TEST(test_dung_yaw);
    RUN_TEST(test_dung_law_dist);
    RUN_TEST(test_stop_giua_chung);
    RUN_TEST(test_pose_bi_tu_choi_suot_luc_chay);
    RUN_TEST(test_seq_lap_khong_chay_lan_hai);
    RUN_TEST(test_het_cho_thi_dung_ngay_van_thanh_cong);
    RUN_TEST(test_lenh_khac_giu_nguyen);
    RUN_TEST(test_exit_bi_tu_choi_khong_mat_duong_cu);
    return UNITY_END();
}
