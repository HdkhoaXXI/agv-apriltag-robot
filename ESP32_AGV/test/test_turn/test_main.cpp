// test_turn - lenh TURN (ban 1.5.0). Bien dich CODE THAT: commands.cpp + nav.cpp + follower.cpp (+ protocol.cpp,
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
static float g_phys = 0;                    // tong goc xe quay THAT (khong quy vong)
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
static std::string turn(long mrad) { return cmd("TURN", std::to_string(mrad).c_str()); }

static void tick(int n = 1) {
    for (int k = 0; k < n; k++) {
        g_ms += 20;
        if (!g_frozen) {
            const float mm = wheelMmPerEncRev() / 60.0f;
            const float dth = (g_rpmR - g_rpmL) * mm / wheelBaseMm() * 0.02f;
            g_phys += dth;
            g_pose.th_rad = odomWrap(g_pose.th_rad + dth);
        }
        navTick(g_ms, 0.02f);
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
static void done(long& req, long& act, long& err) {
    const std::string e = evt("TURN_DONE");
    TEST_ASSERT_TRUE_MESSAGE(!e.empty(), "khong co TURN_DONE");
    TEST_ASSERT_EQUAL_INT(3, sscanf(e.c_str(), "TURN_DONE,%ld,%ld,%ld", &req, &act, &err));
}
static constexpr float PI_F = 3.14159265f;

void setUp() {
    g_ms += 100000;
    g_tx.clear();
    g_pose = Pose2D{0, 0, 0};
    g_phys = 0;
    g_rpmL = g_rpmR = 0;
    g_frozen = g_stallRpm = g_vtest = g_nofix = false;
    g_link = true;
    g_pct = 30;
    g_block = nullptr;
    planBlockOutsideMap();
    navInit();
    navSetPoseManual(0, 0, 0);
}
void tearDown() {}

// ---------------------------------------------------------------- nhan / tu choi
void test_khung_turn_hop_le_va_sai_dang() {
    uint16_t seq;
    const proto::CmdSpec* spec;
    char ok[] = "$TURN,5,-1571", thieu[] = "$TURN,5", thua[] = "$TURN,5,1,2", chu[] = "$TURN,5,abc";
    proto::Frame f;
    proto::parseLine(ok, strlen(ok), f, true);
    TEST_ASSERT_TRUE(proto::checkCommand(f, seq, spec) == proto::Nak::NONE);
    for (char* s : {thieu, thua, chu}) {
        proto::parseLine(s, strlen(s), f, true);
        TEST_ASSERT_TRUE(proto::checkCommand(f, seq, spec) == proto::Nak::FMT);
    }
}

void test_nhan_khi_idle_va_done() {
    TEST_ASSERT_EQUAL_STRING("ACK", turn(785).c_str());
    TEST_ASSERT_TRUE(navMode() == NavMode::RUN);
    runUntilStopped();
    TEST_ASSERT_TRUE(navMode() == NavMode::DONE);
    TEST_ASSERT_EQUAL_STRING("ACK", turn(-785).c_str());     // tu DONE
    runUntilStopped();
    TEST_ASSERT_TRUE(navMode() == NavMode::DONE);
}

static void refused(const char* why, long mrad = 1571) {
    const NavMode before = navMode();
    TEST_ASSERT_EQUAL_STRING(why, turn(mrad).c_str());
    TEST_ASSERT_TRUE(navMode() == before);
}

void test_tu_choi_theo_trang_thai() {
    TEST_ASSERT_EQUAL_STRING("ACK", turn(1571).c_str());
    refused("STATE");                                        // dang RUN
    tick(10);
    TEST_ASSERT_EQUAL_STRING("ACK", cmd("PAUSE").c_str());
    refused("STATE");                                        // PAUSE: nguoi dung chot KHONG nhan
    TEST_ASSERT_EQUAL_STRING("ACK", cmd("STOP").c_str());
    TEST_ASSERT_NULL(navPlanGoto(615, 125));
    TEST_ASSERT_TRUE(navMode() == NavMode::READY);
    refused("STATE");
    navStop();
    g_vtest = true;
    refused("STATE");
    g_vtest = false;
    g_nofix = true;
    refused("STATE");
    g_nofix = false;
    g_link = false;
    refused("STATE");
}

void test_tu_choi_chua_dinh_vi_an_toan_va_sat_tuong() {
    navInit();                                               // loc = 0
    refused("NOLOC");
    navSetPoseManual(0, 0, 0);
    for (const char* w : {"BUMP", "BATT"}) {   // chot ToF khong chan TURN (1.5.2)
        g_block = w;
        refused(w);
    }
    g_block = nullptr;
    navSetPoseManual(MAP_X_MAX_MM - MAP_TURN_CLEAR_MM + 1, 0, 0);   // cach tuong 349 mm
    refused("WALL");
    navSetPoseManual(MAP_X_MAX_MM - MAP_TURN_CLEAR_MM, 0, 0);       // dung 350 mm: duoc
    TEST_ASSERT_EQUAL_STRING("ACK", turn(1571).c_str());
}

void test_gioi_han_goc() {
    refused("RANGE", 3143);
    refused("RANGE", -3143);
    TEST_ASSERT_EQUAL_FLOAT(0.0f, g_rpmL);
}

void test_goc_0_chi_ack_o_moi_trang_thai() {
    navInit();                                               // chua dinh vi van ACK
    TEST_ASSERT_EQUAL_STRING("ACK", turn(0).c_str());
    TEST_ASSERT_TRUE(navMode() == NavMode::IDLE);
    navSetPoseManual(0, 0, 0);
    TEST_ASSERT_EQUAL_STRING("ACK", turn(1571).c_str());
    TEST_ASSERT_EQUAL_STRING("ACK", turn(0).c_str());        // dang RUN: khong dung lenh dang quay
    TEST_ASSERT_TRUE(navMode() == NavMode::RUN);
    cmd("PAUSE");
    TEST_ASSERT_EQUAL_STRING("ACK", turn(0).c_str());
    TEST_ASSERT_TRUE(navMode() == NavMode::PAUSE);
    TEST_ASSERT_EQUAL_STRING("", evt("TURN_DONE").c_str());
}

// ---------------------------------------------------------------- dau goc, +-180
static void quay(long mrad) {
    g_phys = 0;
    TEST_ASSERT_EQUAL_STRING("ACK", turn(mrad).c_str());
    tick();
    // cw (am): banh trai tien, banh phai lui; ccw nguoc lai
    TEST_ASSERT_TRUE(mrad > 0 ? (g_rpmR > 0 && g_rpmL < 0) : (g_rpmR < 0 && g_rpmL > 0));
    runUntilStopped();
    TEST_ASSERT_TRUE(navMode() == NavMode::DONE);
    TEST_ASSERT_EQUAL_FLOAT(0.0f, g_rpmL);
    long req, act, err;
    done(req, act, err);
    TEST_ASSERT_EQUAL_INT(mrad, req);
    TEST_ASSERT_INT_WITHIN(40, mrad, act);
    TEST_ASSERT_INT_WITHIN(1, act - req, err);
    TEST_ASSERT_FLOAT_WITHIN(0.04f, mrad / 1000.0f, g_phys);
}

void test_dau_goc() { quay(1571); quay(-1571); }
void test_180_do_hai_chieu() { quay(3142); quay(-3142); quay(3142); }
void test_180_do_tu_huong_sat_pi() {
    navSetPoseManual(0, 0, PI_F - 0.01f);
    quay(3142);
}

void test_khong_phat_csv_va_pathlen_0() {
    turn(1571);
    runUntilStopped();
    for (const std::string& s : g_tx) {
        TEST_ASSERT_TRUE(s.compare(0, 3, "CSV") != 0);
        if (s.compare(0, 4, "STA,") == 0) TEST_ASSERT_TRUE(s.find(",0,0,") != std::string::npos);
    }
}

// ---------------------------------------------------------------- PAUSE / STOP / an toan
void test_pause_giua_chung_roi_go_quay_not() {
    turn(1571);
    tick(30);
    TEST_ASSERT_EQUAL_STRING("ACK", cmd("PAUSE").c_str());
    TEST_ASSERT_EQUAL_FLOAT(0.0f, g_rpmL);                   // dung ngay
    TEST_ASSERT_TRUE(g_phys > 0.1f && g_phys < 1.4f);
    TEST_ASSERT_EQUAL_STRING("PAUSE,USER,0", evt("PAUSE").c_str());
    tick(100);
    TEST_ASSERT_EQUAL_STRING("", evt("TURN_DONE").c_str());
    TEST_ASSERT_EQUAL_STRING("ACK", cmd("GO").c_str());
    runUntilStopped();
    long req, act, err;
    done(req, act, err);
    TEST_ASSERT_FLOAT_WITHIN(0.04f, 1.571f, g_phys);
}

void test_stop_giua_chung_huy_han() {
    turn(-1571);
    tick(30);
    TEST_ASSERT_EQUAL_STRING("ACK", cmd("STOP").c_str());
    TEST_ASSERT_TRUE(navMode() == NavMode::IDLE);
    TEST_ASSERT_EQUAL_FLOAT(0.0f, g_rpmL);
    TEST_ASSERT_EQUAL_STRING("STATE", cmd("GO").c_str());
    tick(100);
    TEST_ASSERT_EQUAL_STRING("", evt("TURN_DONE").c_str());
}

void test_sua_pose_giua_chung_khong_tinh_la_da_quay() {
    turn(1571);
    tick(30);
    cmd("PAUSE");
    navSetPoseManual(0, 0, -2.0f);                           // pose nhay, xe khong quay
    tick(5);
    cmd("GO");
    runUntilStopped();
    TEST_ASSERT_FLOAT_WITHIN(0.04f, 1.571f, g_phys);
}

void test_goto_thay_lenh_quay_dang_do() {
    turn(1571);
    tick(30);
    cmd("PAUSE");
    send("GOTO," + std::to_string(++g_seq) + ",615,125");
    TEST_ASSERT_TRUE(navMode() == NavMode::RUN);
    TEST_ASSERT_FALSE(navLastWasTurn());
    TEST_ASSERT_TRUE(finalPathLen > 0);
}

void test_timeout() {
    g_frozen = true;                                         // huong khong doi
    g_pct = 0;                                               // va khong bao ket banh
    turn(1571);
    tick((int)(NAV_PHASE_MAX_MS / 20) - 5);
    TEST_ASSERT_TRUE(navMode() == NavMode::RUN);
    tick(10);
    TEST_ASSERT_TRUE(navMode() == NavMode::PAUSE);
    TEST_ASSERT_EQUAL_STRING("PAUSE,TIMEOUT,0", evt("PAUSE").c_str());
}

void test_watchdog_ket_banh_va_bien() {
    turn(1571);
    tick(10);
    g_link = false;
    tick();
    TEST_ASSERT_EQUAL_STRING("PAUSE,LINK,0", evt("PAUSE").c_str());
    TEST_ASSERT_EQUAL_FLOAT(0.0f, g_rpmL);
    g_link = true;
    navStop();
    g_frozen = g_stallRpm = true;
    turn(1571);
    tick((int)(NAV_STALL_MS / 20) + 5);
    TEST_ASSERT_EQUAL_STRING("PAUSE,STALL_L,0", evt("PAUSE").c_str());
    navStop();
    g_frozen = g_stallRpm = false;
    turn(1571);
    tick(5);
    g_pose.x_m = MAP_X_MAX_MM / 1000.0f;                     // ra ngoai vung trong
    tick();
    TEST_ASSERT_EQUAL_STRING("PAUSE,BOUNDS,0", evt("PAUSE").c_str());
}

void test_seq_lap_khong_quay_lan_hai() {
    send("TURN,900,1571");
    runUntilStopped();
    g_phys = 0;
    send("TURN,900,1571");
    TEST_ASSERT_EQUAL_STRING("ACK,900,TURN", lastAckNak().c_str());
    TEST_ASSERT_TRUE(navMode() == NavMode::DONE);
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_khung_turn_hop_le_va_sai_dang);
    RUN_TEST(test_nhan_khi_idle_va_done);
    RUN_TEST(test_tu_choi_theo_trang_thai);
    RUN_TEST(test_tu_choi_chua_dinh_vi_an_toan_va_sat_tuong);
    RUN_TEST(test_gioi_han_goc);
    RUN_TEST(test_goc_0_chi_ack_o_moi_trang_thai);
    RUN_TEST(test_dau_goc);
    RUN_TEST(test_180_do_hai_chieu);
    RUN_TEST(test_180_do_tu_huong_sat_pi);
    RUN_TEST(test_khong_phat_csv_va_pathlen_0);
    RUN_TEST(test_pause_giua_chung_roi_go_quay_not);
    RUN_TEST(test_stop_giua_chung_huy_han);
    RUN_TEST(test_sua_pose_giua_chung_khong_tinh_la_da_quay);
    RUN_TEST(test_goto_thay_lenh_quay_dang_do);
    RUN_TEST(test_timeout);
    RUN_TEST(test_watchdog_ket_banh_va_bien);
    RUN_TEST(test_seq_lap_khong_quay_lan_hai);
    return UNITY_END();
}
