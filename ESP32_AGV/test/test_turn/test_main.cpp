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
static double g_phys = 0;                   // tong goc xe quay THAT (khong quy vong)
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
static float g_wb = 159.0f;
float wheelBaseMm() { return g_wb; }
static OdomDiag g_diag = {};
OdomDiag odomDiag() { return g_diag; }
float accMmS2() { return MOVE_ACC_MM_S2; }
float decMmS2() { return MOVE_ACC_MM_S2; }
static float g_vmax = 200.0f;
float vXeMaxMmS() { return g_vmax; }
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
    g_vmax = 200.0f;
    g_wb = 159.0f;
    g_diag = OdomDiag{};
    followerSetSpeed(V_MAX_M_S * 1000.0f);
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
    char ok[] = "$TURN,5,-1571", thieu[] = "$TURN,5", tay[] = "$TURN,5,-1571,TAY", thua[] = "$TURN,5,1,TAY,2", chu[] = "$TURN,5,abc";
    proto::Frame f;
    proto::parseLine(ok, strlen(ok), f, true);
    TEST_ASSERT_TRUE(proto::checkCommand(f, seq, spec) == proto::Nak::NONE);
    proto::parseLine(tay, strlen(tay), f, true);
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

// ---------------------------------------------------------------- TAY (ban 1.8.4-xoay)
static std::string turnTay(long mrad) { return cmd("TURN", (std::to_string(mrad) + ",TAY").c_str()); }

// Dat xe cach MOT bien dung `mm` (bien con lai o xa). ben: 0 = +x, 1 = -x, 2 = +y, 3 = -y
static void datCach(int ben, int mm) {
    navStop();
    const float x[4] = {(float)MAP_X_MAX_MM - mm, (float)MAP_X_MIN_MM + mm, 0, 0};
    const float y[4] = {0, 0, (float)MAP_Y_MAX_MM - mm, (float)MAP_Y_MIN_MM + mm};
    navSetPoseManual(x[ben], y[ben], 0);
}

void test_tay_199_200_349_350() {
    const struct { int mm; const char *tay, *thuong; } ca[] = {
        {199, "WALL", "WALL"}, {200, "ACK", "WALL"}, {252, "ACK", "WALL"}, {349, "ACK", "WALL"}, {350, "ACK", "ACK"}};
    for (int ben = 0; ben < 4; ben++)
        for (const auto& c : ca) {
            datCach(ben, c.mm);
            TEST_ASSERT_EQUAL_STRING(c.thuong, turn(785).c_str());
            datCach(ben, c.mm);
            TEST_ASSERT_EQUAL_STRING(c.tay, turnTay(785).c_str());
            if (c.tay[0] != 'A') { TEST_ASSERT_TRUE(navMode() == NavMode::IDLE); continue; }
            runUntilStopped();
            TEST_ASSERT_TRUE(navMode() == NavMode::DONE);
            TEST_ASSERT_FLOAT_WITHIN(0.04f, 0.785f, g_pose.th_rad);
        }
}

// Hinh cam noi deu theo phep HOP, cung nguong.
void test_tay_hinh_cam() {
    const MapRect r[] = {{0, 0, 100, 100}};
    const MapDef m{-3000, 3000, -3000, 3000, r, 1};
    TEST_ASSERT_NOT_NULL(mapClearWhyIn(m, 299, 50, MAP_TURN_TAY_MM));
    TEST_ASSERT_NULL(mapClearWhyIn(m, 300, 50, MAP_TURN_TAY_MM));
}

void test_tay_cac_dieu_kien_khac_nhu_turn_thuong() {
    TEST_ASSERT_EQUAL_STRING("RANGE", turnTay(TURN_TAY_MAX_MRAD + 1).c_str());
    TEST_ASSERT_EQUAL_STRING("RANGE", cmd("TURN", "785,XYZ").c_str());
    for (const char* w : {"BUMP", "BATT"}) {
        g_block = w;
        TEST_ASSERT_EQUAL_STRING(w, turnTay(785).c_str());
    }
    g_block = nullptr;
    g_link = false;
    TEST_ASSERT_EQUAL_STRING("STATE", turnTay(785).c_str());
    g_link = true;
    navInit();
    TEST_ASSERT_EQUAL_STRING("NOLOC", turnTay(785).c_str());
    TEST_ASSERT_TRUE(navMode() == NavMode::IDLE);
}

void test_tay_dang_quay_xuong_duoi_200_thi_dung() {
    datCach(0, 210);
    TEST_ASSERT_EQUAL_STRING("ACK", turnTay(1571).c_str());
    tick(10);
    g_pose.x_m = (MAP_X_MAX_MM - 200) / 1000.0f;
    tick();
    TEST_ASSERT_TRUE(navMode() == NavMode::RUN);
    g_pose.x_m = (MAP_X_MAX_MM - 199) / 1000.0f;
    tick();
    TEST_ASSERT_EQUAL_STRING("PAUSE,BOUNDS,0", evt("PAUSE").c_str());
    TEST_ASSERT_EQUAL_FLOAT(0.0f, g_rpmL);
    TEST_ASSERT_EQUAL_FLOAT(0.0f, g_rpmR);
    TEST_ASSERT_TRUE(cmd("GO") != "ACK");
}

void test_tay_pause_go_stop_va_khong_dinh_sang_lenh_sau() {
    datCach(0, 252);
    turnTay(1571);
    tick(30);
    TEST_ASSERT_EQUAL_STRING("ACK", cmd("PAUSE").c_str());
    TEST_ASSERT_EQUAL_FLOAT(0.0f, g_rpmL);
    TEST_ASSERT_EQUAL_STRING("ACK", cmd("GO").c_str());      // quay not van xet o 200 mm
    tick(5);
    TEST_ASSERT_EQUAL_STRING("ACK", cmd("STOP").c_str());
    TEST_ASSERT_EQUAL_FLOAT(0.0f, g_rpmL);
    TEST_ASSERT_EQUAL_STRING("WALL", turn(785).c_str());     // TURN thuong ngay sau do: van 350 mm
    // TURN thuong bi PAUSE roi pose lui vao duoi 350 mm: GO van bi tu choi nhu cu, du truoc do co lenh TAY
    datCach(0, 400);
    turn(1571);
    tick(10);
    cmd("PAUSE");
    navSetPoseManual(MAP_X_MAX_MM - 252, 0, 0);
    TEST_ASSERT_EQUAL_STRING("WALL", cmd("GO").c_str());
}

static void tayW(const char* dung);
void test_get_room_kem_cap() {
    TEST_ASSERT_EQUAL_STRING("ACK", cmd("GET", "ROOM").c_str());
    TEST_ASSERT_EQUAL_STRING("CAP,TURN_TAY,200", evt("CAP,TURN_TAY").c_str());
    TEST_ASSERT_EQUAL_STRING("CAP,TURN_MAX,628319", evt("CAP,TURN_MAX").c_str());
    tayW("TAY_W,86,860,200");
    TEST_ASSERT_EQUAL_STRING("EVT,0,ROOM", g_tx.back().c_str());       // khung ROOM giu nguyen, gui sau
}

// ---------------------------------------------------------------- nhieu vong (ban 1.8.5-quay)
static long mradDo(double d) { return lround(d * 3.14159265358979 / 180.0 * 1000.0); }
static uint32_t hanBao() {                         // $EVT,TURN_HAN cuoi cung [ms]
    unsigned long ms = 0;
    TEST_ASSERT_EQUAL_INT(1, sscanf(evt("TURN_HAN").c_str(), "TURN_HAN,%lu", &ms));
    return (uint32_t)ms;
}

void test_goc_180_181_720_36000_36001_hai_chieu() {
    TEST_ASSERT_EQUAL_INT(TURN_TAY_MAX_MRAD, mradDo(36000));
    for (int dau : {1, -1}) {
        for (double d : {180.0, 181.0, 720.0, 36000.0}) {
            g_tx.clear();
            g_phys = 0;
            const long m = dau * mradDo(d);
            const uint32_t t0 = g_ms;
            TEST_ASSERT_EQUAL_STRING("ACK", turnTay(m).c_str());
            const uint32_t han = hanBao();
            tick();
            TEST_ASSERT_TRUE(dau > 0 ? (g_rpmR > 0 && g_rpmL < 0) : (g_rpmR < 0 && g_rpmL > 0));
            runUntilStopped(200000);
            TEST_ASSERT_TRUE(navMode() == NavMode::DONE);
            TEST_ASSERT_TRUE(g_ms - t0 < han);
            long req, act, err;
            done(req, act, err);
            TEST_ASSERT_EQUAL_INT(m, req);
            TEST_ASSERT_INT_WITHIN(40, m, act);
            TEST_ASSERT_TRUE(fabs(g_phys - m / 1000.0) < 0.04);      // cong don 100 vong khong troi
        }
        TEST_ASSERT_EQUAL_STRING("RANGE", turnTay(dau * mradDo(36001)).c_str());
        TEST_ASSERT_EQUAL_STRING("ACK", turn(dau * 3142).c_str());
        navStop();
        TEST_ASSERT_EQUAL_STRING("RANGE", turn(dau * mradDo(181)).c_str());   // khong TAY: van +-180 do
        TEST_ASSERT_EQUAL_STRING("RANGE", cmd("TURN", (std::to_string(dau * mradDo(181)) + ",XYZ").c_str()).c_str());
        TEST_ASSERT_TRUE(navMode() == NavMode::IDLE);
    }
    TEST_ASSERT_EQUAL_STRING("FMT", cmd("TURN", "99999999999,TAY").c_str());
}

void test_khung_dai_nhat_van_vua() {
    char body[64], out[PROTO_MAX_LINE + 6], line[PROTO_MAX_LINE + 6];
    snprintf(body, sizeof(body), "TURN,65535,-%ld,TAY", TURN_TAY_MAX_MRAD);
    const size_t n = proto::buildFrame(out, sizeof(out), body);
    TEST_ASSERT_TRUE(n > 0);
    memcpy(line, out, n);
    proto::Frame f;
    TEST_ASSERT_TRUE(proto::parseLine(line, n - 1, f, false) == proto::Status::OK);
    TEST_ASSERT_EQUAL_STRING("-628319", f.field[1]);
    snprintf(body, sizeof(body), "EVT,4294967295,TURN_DONE,-%ld,-%ld,-%ld", TURN_TAY_MAX_MRAD, TURN_TAY_MAX_MRAD, TURN_TAY_MAX_MRAD);
    TEST_ASSERT_TRUE(proto::buildFrame(out, sizeof(out), body) > 0);
}

static void tayW(const char* dung) { TEST_ASSERT_EQUAL_STRING(dung, evt("TAY_W").c_str()); }

void test_han_theo_goc_va_toc_do_that() {
    FollowCfg c;
    c.baseMm = 169.0f;
    const float r100 = TURN_TAY_MAX_MRAD / 1000.0f;
    TEST_ASSERT_UINT32_WITHIN(50, 637907, turnTayHanMs(r100, turnTayCfg(c, 86, 200.0f)));
    TEST_ASSERT_UINT32_WITHIN(50, 280000, turnTayHanMs(-r100, turnTayCfg(c, 200, 300.0f)));
    TEST_ASSERT_UINT32_WITHIN(50, 408200, turnTayHanMs(r100, turnTayCfg(c, 200, 200.0f)));       // vmax kep con 135,6 do/s: han dai ra
    TEST_ASSERT_UINT32_WITHIN(200, 1810000, turnTayHanMs(r100, turnTayCfg(c, 30, 200.0f)));
    TEST_ASSERT_EQUAL_UINT32(NAV_PHASE_MAX_MS, turnTayHanMs(3.142f, turnTayCfg(c, 30, 200.0f)));   // <= 180 do: van 30 s
    TEST_ASSERT_EQUAL_UINT32(TURN_TAY_HAN_MAX_MS, turnTayHanMs(NAN, turnTayCfg(c, 86, 200.0f)));   // khong bao gio vo han
    TEST_ASSERT_EQUAL_UINT32(TURN_TAY_HAN_MAX_MS, turnTayHanMs(1e30f, turnTayCfg(c, 86, 200.0f)));
}

void test_toc_do_quay_khoang_va_mac_dinh() {
    TEST_ASSERT_EQUAL_INT(86, navTayW());
    TEST_ASSERT_INT_WITHIN(1, 859, (int)lroundf(W_MAX_RAD_S * 572.9578f));      // 86 = lam tron cua W_MAX_RAD_S
    for (int w : {30, 86, 200}) { TEST_ASSERT_TRUE(navSetTayW(w)); TEST_ASSERT_EQUAL_INT(w, navTayW()); }
    for (int w : {29, 201, 0, -86, 100000}) { TEST_ASSERT_FALSE(navSetTayW(w)); TEST_ASSERT_EQUAL_INT(200, navTayW()); }
    navInit();                                               // khoi dong lai
    TEST_ASSERT_EQUAL_INT(86, navTayW());
}

// Banh = w x tam xe / 2, kep theo vmax, khong theo `v`; tam xe khac thi banh khac ma toc do quay giu nguyen.
void test_toc_do_quay_vmax_va_tam_xe() {
    const struct { int w; float vmax, wb; int that10; } ca[] = {
        {86, 200, 169, 860}, {200, 200, 169, 1356}, {200, 300, 169, 2000}, {200, 300, 159, 2000}, {200, 200, 159, 1441},
        {200, 300, 250, 1375}, {30, 200, 169, 300}, {30, 200, 100, 458}};     // 100 mm: san banh 40 mm/s
    for (const auto& c : ca)
        for (float v : {40.0f, 200.0f}) {
            setUp();
            g_vmax = c.vmax;
            g_wb = c.wb;
            followerSetSpeed(v);
            navSetTayW(c.w);
            TEST_ASSERT_EQUAL_STRING("ACK", turnTay(mradDo(720)).c_str());
            tayW((std::string("TAY_W,") + std::to_string(c.w) + "," + std::to_string(c.that10) + ",200").c_str());
            tick(100);
            const float banh = g_rpmR * wheelMmPerEncRev() / 60.0f;
            TEST_ASSERT_FLOAT_WITHIN(0.2f, c.that10 / 10.0f * PI_F / 180.0f * c.wb / 2.0f, banh);
            TEST_ASSERT_TRUE(banh <= c.vmax + 0.01f);
            TEST_ASSERT_FLOAT_WITHIN(0.01f, -g_rpmR, g_rpmL);
        }
}

void test_turn_thuong_khong_theo_toc_do_quay_tay() {
    float rpm[2];
    for (int k = 0; k < 2; k++) {
        setUp();
        navSetTayW(k ? 200 : 86);
        g_vmax = 300;
        turnTay(785);
        cmd("STOP");
        followerSetSpeed(200);
        TEST_ASSERT_EQUAL_STRING("ACK", turn(3142).c_str());
        tick(60);
        rpm[k] = g_rpmR;
        TEST_ASSERT_FLOAT_WITHIN(0.5f, W_MAX_RAD_S * g_wb / 2.0f, g_rpmR * wheelMmPerEncRev() / 60.0f);
    }
    TEST_ASSERT_EQUAL_FLOAT(rpm[0], rpm[1]);
}

void test_dung_dung_goc_o_200_do_s() {
    navSetTayW(200);
    g_vmax = 300;
    for (double d : {90.0, 720.0, 3600.0})
        for (int dau : {1, -1}) {
            g_tx.clear();
            g_phys = 0;
            const long m = dau * mradDo(d);
            TEST_ASSERT_EQUAL_STRING("ACK", turnTay(m).c_str());
            const uint32_t han = hanBao(), t0 = g_ms;
            runUntilStopped(20000);
            TEST_ASSERT_TRUE(navMode() == NavMode::DONE && g_ms - t0 < han);
            long req, act, err;
            done(req, act, err);
            TEST_ASSERT_INT_WITHIN(30, 0, err);              // MOVE_TOL_MM 2 mm tren cung = 25 mrad o tam xe 159
            TEST_ASSERT_TRUE(fabs(g_phys - m / 1000.0) < 0.03);
        }
}

void test_gyro_bao_hoa_hoac_hong_giua_luc_quay() {
    for (int k = 0; k < 2; k++) {
        const char* why = k ? "PAUSE,GYRO_BAD,0" : "PAUSE,GYRO_SAT,0";
        setUp();
        g_diag.nGyroSat = 7;                                 // bao hoa tu truoc: khong tinh
        TEST_ASSERT_EQUAL_STRING("ACK", turnTay(mradDo(7200)).c_str());
        tick(200);
        TEST_ASSERT_TRUE(navMode() == NavMode::RUN);
        if (k) g_diag.gyroBad = true; else g_diag.nGyroSat++;
        tick();
        TEST_ASSERT_EQUAL_STRING(why, evt("PAUSE").c_str());
        TEST_ASSERT_EQUAL_FLOAT(0.0f, g_rpmL);
        TEST_ASSERT_EQUAL_FLOAT(0.0f, g_rpmR);
        cmd("STOP");                                         // TURN thuong: nhu cu, khong dung vi gyro
        TEST_ASSERT_EQUAL_STRING("ACK", turn(1571).c_str());
        g_diag.nGyroSat++;
        runUntilStopped();
        TEST_ASSERT_TRUE(navMode() == NavMode::DONE);
    }
}

void test_nhieu_vong_het_han_thi_dung() {
    g_frozen = true;
    g_pct = 0;
    TEST_ASSERT_EQUAL_STRING("ACK", turnTay(mradDo(36000)).c_str());
    const uint32_t han = hanBao();
    TEST_ASSERT_TRUE(han > NAV_RUN_MAX_MS);
    tick((int)(han / 20) - 2);
    TEST_ASSERT_TRUE(navMode() == NavMode::RUN);
    tick(5);
    TEST_ASSERT_EQUAL_STRING("PAUSE,TIMEOUT,0", evt("PAUSE").c_str());
    TEST_ASSERT_EQUAL_FLOAT(0.0f, g_rpmL);
    navStop();                                               // TURN thuong ngay sau do: han 30 s cu
    TEST_ASSERT_EQUAL_STRING("ACK", turn(1571).c_str());
    tick((int)(NAV_PHASE_MAX_MS / 20) - 5);
    TEST_ASSERT_TRUE(navMode() == NavMode::RUN);
    tick(10);
    TEST_ASSERT_TRUE(navMode() == NavMode::PAUSE);
}

void test_nhieu_vong_pause_go_quay_not_va_han_moi() {
    const long m = mradDo(3600);
    turnTay(m);
    const uint32_t han = hanBao();
    tick(1500);                                              // ~30 s, hon 6 vong
    TEST_ASSERT_TRUE(g_phys > 6 * 6.28 && g_phys < 8 * 6.28);
    TEST_ASSERT_EQUAL_STRING("ACK", cmd("PAUSE").c_str());
    TEST_ASSERT_EQUAL_FLOAT(0.0f, g_rpmL);
    tick(20000);                                             // dung lau khong tinh vao han
    navSetTayW(TURN_TAY_W_MIN_DPS);                          // doi toc do luc PAUSE: han phai theo toc do moi
    g_tx.clear();
    TEST_ASSERT_EQUAL_STRING("ACK", cmd("GO").c_str());
    TEST_ASSERT_TRUE(hanBao() != han);
    runUntilStopped(20000);
    TEST_ASSERT_TRUE(navMode() == NavMode::DONE);
    TEST_ASSERT_TRUE(fabs(g_phys - m / 1000.0) < 0.04);
}

void test_nhieu_vong_cac_bao_ve_con_nguyen() {
    const struct { const char* why; void (*gay)(); } ca[] = {
        {"LINK", [] { g_link = false; }},
        {"STALL_L", [] { g_frozen = g_stallRpm = true; }},
        {"BOUNDS", [] { g_pose.x_m = (MAP_X_MAX_MM - 199) / 1000.0f; }}};
    for (const auto& c : ca) {
        setUp();
        turnTay(-mradDo(7200));
        tick(500);                                           // da qua mot vong
        TEST_ASSERT_TRUE(navMode() == NavMode::RUN && g_phys < -6.3);
        c.gay();
        tick((int)(NAV_STALL_MS / 20) + 5);
        TEST_ASSERT_EQUAL_STRING((std::string("PAUSE,") + c.why + ",0").c_str(), evt("PAUSE").c_str());
        TEST_ASSERT_EQUAL_FLOAT(0.0f, g_rpmL);
        TEST_ASSERT_EQUAL_FLOAT(0.0f, g_rpmR);
    }
    for (const char* w : {"BUMP", "BATT", "BAT3S"}) {        // safety.cpp goi navPause(ly do)
        setUp();
        turnTay(mradDo(7200));
        tick(500);
        navPause(w);
        TEST_ASSERT_EQUAL_STRING((std::string("PAUSE,") + w + ",0").c_str(), evt("PAUSE").c_str());
        TEST_ASSERT_EQUAL_FLOAT(0.0f, g_rpmL);
    }
    setUp();
    turnTay(mradDo(7200));
    tick(500);
    TEST_ASSERT_EQUAL_STRING("ACK", cmd("STOP").c_str());
    TEST_ASSERT_EQUAL_FLOAT(0.0f, g_rpmL);
    TEST_ASSERT_TRUE(navMode() == NavMode::IDLE);
    TEST_ASSERT_EQUAL_STRING("STATE", cmd("GO").c_str());
}

void test_turn_thuong_khong_bao_han() {
    turn(1571);
    TEST_ASSERT_EQUAL_STRING("", evt("TURN_HAN").c_str());
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_goc_180_181_720_36000_36001_hai_chieu);
    RUN_TEST(test_khung_dai_nhat_van_vua);
    RUN_TEST(test_han_theo_goc_va_toc_do_that);
    RUN_TEST(test_nhieu_vong_het_han_thi_dung);
    RUN_TEST(test_nhieu_vong_pause_go_quay_not_va_han_moi);
    RUN_TEST(test_nhieu_vong_cac_bao_ve_con_nguyen);
    RUN_TEST(test_turn_thuong_khong_bao_han);
    RUN_TEST(test_toc_do_quay_khoang_va_mac_dinh);
    RUN_TEST(test_toc_do_quay_vmax_va_tam_xe);
    RUN_TEST(test_turn_thuong_khong_theo_toc_do_quay_tay);
    RUN_TEST(test_dung_dung_goc_o_200_do_s);
    RUN_TEST(test_gyro_bao_hoa_hoac_hong_giua_luc_quay);
    RUN_TEST(test_tay_199_200_349_350);
    RUN_TEST(test_tay_hinh_cam);
    RUN_TEST(test_tay_cac_dieu_kien_khac_nhu_turn_thuong);
    RUN_TEST(test_tay_dang_quay_xuong_duoi_200_thi_dung);
    RUN_TEST(test_tay_pause_go_stop_va_khong_dinh_sang_lenh_sau);
    RUN_TEST(test_get_room_kem_cap);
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
