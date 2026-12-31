// nav.cpp - MOI (PLAN_AGV_NEW.md ban 5.13, buoc 8). Xem nav.h.
// Lenh khung: STOP, PAUSE, GO, POSE, GOTO, TURN, GET (STA / PATH). Lenh khac -> tra false (commands.cpp NAK STATE).
// TURN (ban 1.5.0): $TURN,seq,goc_mrad (+ = nguoc chieu kim dong ho, +-TURN_MAX_MRAD; 0 = chi ACK). Chi nhan khi
// IDLE / DONE; NAK RANGE / STATE / NOLOC / BUMP / BATT / WALL. Dang quay: mode RUN (moi luat an toan ap
// nhu bam duong), khong co duong (pathLen 0), khong phat $CSV. PAUSE -> GO quay not; STOP -> huy. Xong:
// $EVT,t,TURN_DONE,yeu_cau,thuc,sai (mrad, sai = thuc - yeu cau) roi DONE. Logic quay: turn_core.h.
// $TURN,seq,goc_mrad,TAY (ban 1.8.4-xoay, thu nghiem): nguoi bam nut "Xoay tai cho" -> WALL xet o MAP_TURN_TAY_MM thay cho
// MAP_TURN_CLEAR_MM, ca khi GO quay not. Moi dieu kien khac y nhu TURN thuong; tam xe xuong duoi 200 mm -> PAUSE(BOUNDS).
// Ban 1.8.5-quay: TAY nhan toi +-TURN_TAY_MAX_MRAD (100 vong). Han ca lan chay = turnTayHanMs() thay cho NAV_PHASE_MAX_MS /
// NAV_RUN_MAX_MS, tinh lai khi GO sau PAUSE; moi lan bao $EVT,t,TURN_HAN,<ms> de Pi cho lau hon.
// Toc do quay cua TAY: s_tayW (lenh `wtay`, chi RAM), kep theo vmax (turnTayCfg); $EVT,t,TAY_W,<dat do/s>,<that 0,1 do/s>,<tran do/s>.
// Dang quay TAY ma gyro bao hoa / GYRO_BAD -> PAUSE(GYRO_SAT / GYRO_BAD): goc da quay khong con tin duoc.
// EXIT (ban 1.8.3-bien, thu nghiem): $EXIT,seq - tien thang theo huong mui xe hien tai ra khoi vung sat bien (exit_core.h).
// Nhan khi IDLE / DONE / PAUSE. CHI lenh nay thay kiem BOUNDS bang luat cua exit_core.h; dang chay thi moi POSE bi NAK STATE.
// Xong / dung: $EVT,t,EXIT,<OK|ly do>,<quang_mm>,<lech_mrad>. Sau PAUSE khong GO duoc, phai gui $EXIT moi.
// JOG (ban 1.8.6-giu, thu nghiem): $JOG,seq,<F|B|L|R|0>,<ma_giu> - nhan giu nut de lai tay (jog_core.h). Nhan khi IDLE / DONE, KE CA
// chua dinh vi (cham). Dang chay: mode RUN; ket thuc vi bat ky ly do gi: ve IDLE, khong bao gio GO tiep duoc.
// $EVT,t,JOG,<ly do>,<huong>,<mm>,<mrad>: OK (tha nut) / TIME / DIST: da giam toc; HB / BOUNDS / WALL / USER / STOP / ...: ngat ngay.
// Ly do an toan (can, ToF, pin, ket banh, gyro, link, pose nhay) phat them $EVT,PAUSE,<ly do> nhu moi lan dung khac de Pi doi POSE moi.
// An toan khi RUN (moi tick): watchdog link 500 ms -> PAUSE(LINK); tam xe ra ngoai vung trong (safetyMapBoundsOk) ->
// PAUSE(BOUNDS); can quay o cho cam quay -> PAUSE(TURN); ket banh -> PAUSE(STALL); qua han -> PAUSE(TIMEOUT).
// Sau PAUSE phai co GO moi chay tiep (ke ca khi link tro lai).
// FINALFIX muc 1 (2026-11-28): BO DEM DIEM KY VONG THAY THE (luat R.P.V - nofix.h / expect_core.h).
// Chang ket thuc tai o nam trong danh sach -> GIU chang (motor tat) toi da T_cho tinh tu luc du dieu kien
// dung yen; co SET / BLEND -> bo dem = 0, di tiep ngay; het han -> bo dem + 1, van di tiep. Truoc chang moi
// bo dem >= N -> PAUSE(NOFIX) + coi 1 tieng NOFIX_BEEP_MS. navGo() tra "STATE" khi bo dem >= N.
// Thoi gian CHO khong tinh vao han 1 pha (NAV_PHASE_MAX_MS - dung yen co y khong phai pha bi treo) nhung
// VAN tinh vao han ca lenh (NAV_RUN_MAX_MS giu nguyen, khong noi).
#include <Arduino.h>
#include <math.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include "board.h"
#include "config.h"
#include "commands.h"
#include "exit_core.h"
#include "follower.h"
#include "grid.h"
#include "io.h"
#include "jog_core.h"
#include "nav.h"
#include "room.h"
#if SCAN_FW
#include "scan.h"
#endif
#include "nofix.h"
#include "odometry.h"
#include "pause_evt_core.h"
#include "path_plan.h"
#include "pose_fix_core.h"
#include "safety.h"
#include "speed_ctrl.h"
#include "turn_core.h"
#include "tof.h"
#include "uart_link.h"
#include "vmax.h"
#include "vtest.h"
#include "wbase.h"

static constexpr float RAD2DEG = 180.0f / 3.14159265f;

static NavMode s_mode = NavMode::IDLE;
static uint8_t s_loc = NAV_LOC_NONE;
static const char* s_pauseWhy = "";
static PoseFixState s_fix;
static StillWin s_still;
static bool s_fixOn = true;
static bool s_csvOn = true;      // env t09_power tat de $CSV,NAV khong chen vao file $CSV,PWR
static bool s_motorOn = false;
static uint32_t s_tRun0 = 0, s_tPhase0 = 0, s_tOdo = 0, s_tSta = 0, s_tCsv = 0;
static FPhase s_lastPhase = FPhase::IDLE;
static uint32_t s_stallSince[2] = {0, 0};
static bool s_staDirty = true;
static long s_goalX = 0, s_goalY = 0;
static TurnCore s_turn;
static bool s_turnTay = false;    // lenh quay dang do co tham so TAY
static uint32_t s_turnHan = NAV_RUN_MAX_MS;   // han ca lan RUN nay cua lenh TAY
static int s_tayW = TURN_TAY_W_DEF_DPS;       // toc do quay dat cho lenh TAY [do/s]
static uint32_t s_satN0 = 0;                  // so mau gyro bao hoa luc bat dau lan RUN nay
static bool s_turnLast = false;   // lan RUN gan nhat la TURN
static ExitCore s_exit;
static bool s_exitLast = false;   // lan RUN gan nhat la EXIT
static JogCore s_jog;
#if SCAN_FW
static bool s_noNofix = false;    // firmware quet: Pi bi bo qua nen KHONG cho POSE tai diem ky vong
#endif

static void sendf(const char* fmt, ...) __attribute__((format(printf, 1, 2)));
static void sendf(const char* fmt, ...) {
    char body[PROTO_BODY_MAX + 1];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(body, sizeof(body), fmt, ap);
    va_end(ap);
    linkSendBody(body);
}

static void motorsOff() {
    speedCtrlOff();
    s_motorOn = false;
}

static void setMode(NavMode m) {
    if (m != s_mode) s_staDirty = true;
    s_mode = m;
}

NavMode navMode() { return s_mode; }
uint8_t navLoc() { return s_loc; }
bool navLastWasTurn() { return s_turnLast; }
bool navLastWasExit() { return s_exitLast; }
const char* navPauseWhy() { return s_pauseWhy; }
bool navFixEnabled() { return s_fixOn; }
void navSetFixEnabled(bool on) { s_fixOn = on; }
bool navCsvEnabled() { return s_csvOn; }
void navSetCsvEnabled(bool on) { s_csvOn = on; }

const char* navModeName() {
    switch (s_mode) {
        case NavMode::IDLE:  return "IDLE";
        case NavMode::READY: return "READY";
        case NavMode::RUN:   return "RUN";
        case NavMode::PAUSE: return "PAUSE";
        case NavMode::DONE:  return "DONE";
        case NavMode::FAULT: return "FAULT";
    }
    return "?";
}

static void sendSta(uint32_t now) {
    // $STA,<t_ms>,mode,pathIdx,pathLen,err_hex,uart_err,loc   (loc: truong CUOI, them o ban 5.13)
    sendf("STA,%lu,%s,%d,%d,%X,%lu,%u", (unsigned long)now, navModeName(), pathIdx, finalPathLen, (unsigned)safetyErrors(),
          (unsigned long)linkFrameErrors(), (unsigned)s_loc);
    s_tSta = now;
    s_staDirty = false;
}

// Pose doi vi bi SUA chu khong phai xe quay: TURN dang do khong duoc tinh buoc nhay do.
template <typename Fn>
static void changePose(Fn fn) {
    if (s_turn.active) turnTrack(s_turn, odomPose().th_rad);
    const float th = odomPose().th_rad;
    if (s_jog.active) jogTrack(s_jog, th, 0, 0);
    fn();
    if (s_turn.active) turnRebase(s_turn, odomPose().th_rad);
    if (s_jog.active) jogRebase(s_jog, odomWrap(odomPose().th_rad - th), odomPose().th_rad);
}

// Ket thuc EXIT (ra duoc hoac bi dung): bao quang da di + lech huong. `pose` luc nay chua doi nen tinh lai cho dung.
static void exitEnd(const char* why) {
    const Pose2D p = odomPose();
    const float s = (float)hypot(p.x_m * 1000.0f - s_exit.x0, p.y_m * 1000.0f - s_exit.y0);
    s_exit.active = false;
    sendf("EVT,%lu,EXIT,%s,%d,%d", (unsigned long)millis(), why, (int)lroundf(s),
          (int)lroundf(odomWrap(p.th_rad - s_exit.th0) * 1000.0f));
}

// JOG da het: ngat dong co (da ve 0 neu la tha nut), bao Pi, ve IDLE.
static void jogEnd(const char* why, int tofMm = -1) {
    motorsOff();
    tofClearVCmd();
    if (s_jog.esc && strcmp(why, "BUMP") == 0) safetyBumpForget();
    const JogCore j = s_jog;
    jogKill(s_jog);
    s_pauseWhy = why;
    setMode(NavMode::IDLE);
    static const char* const IM[] = {"OK", "TIME", "DIST", "HB", "BOUNDS", "WALL", "USER", "STOP"};
    bool im = false;
    for (const char* k : IM) im = im || strcmp(why, k) == 0;
    if (!im) {
        char body[PROTO_BODY_MAX + 1];
        pauseEvtBody(body, sizeof(body), (unsigned long)millis(), why, pathIdx, tofMm);
        linkSendBody(body);
    }
    sendf("EVT,%lu,JOG,%s,%s,%d,%d", (unsigned long)millis(), why, jogDirCode(j.dir), (int)lroundf(j.dist), (int)lroundf(j.yaw * 1000.0f));
}

void navPause(const char* why, int tofMm) {
    if (s_mode != NavMode::RUN) return;
    if (s_jog.active) { jogEnd(why, tofMm); return; }
    motorsOff();
    followerStop();
    s_pauseWhy = why;
    setMode(NavMode::PAUSE);
    char body[PROTO_BODY_MAX + 1];
    pauseEvtBody(body, sizeof(body), (unsigned long)millis(), why, pathIdx, tofMm);
    linkSendBody(body);
    if (s_exit.active) { exitEnd(why); return; }
    if (s_csvOn && !s_turn.active) sendf("CSV,END,NAV,ABORT");
}

static uint32_t s_cmdSeq = 0;
uint32_t navCmdSeq() { return s_cmdSeq; }

void navStop() {
    s_cmdSeq++;
    if (s_jog.active) jogEnd("STOP");
    bool was = s_mode == NavMode::RUN;
    motorsOff();
    followerStop();
    nofixCancel();          // huy chang -> thoi cho, KHONG tinh la mot lan thieu POSE
    s_pauseWhy = "";
    setMode(NavMode::IDLE);
    if (s_exit.active) exitEnd("STOP");
    else if (was && s_csvOn && !s_turn.active) sendf("CSV,END,NAV,ABORT");
    s_turn.active = false;
}

static const char* gotoWhy(GotoResult r) {
    switch (r) {
        case GotoResult::OK:        return nullptr;
        case GotoResult::BAD_GOAL:  return "RANGE";
        case GotoResult::BAD_START: return "STATE";
        case GotoResult::NOPATH:    return "NOPATH";
        case GotoResult::FULL:      return "FULL";
    }
    return "STATE";
}

static int s_startIdx = 0, s_gi = -1, s_gj = -1;

// Lap duong tu pose hien tai. Tra ve ma NAK (chuoi) hoac nullptr. Thanh cong -> READY.
const char* navPlanGoto(long x_mm, long y_mm) {
    s_cmdSeq++;
    if (s_mode == NavMode::RUN || s_mode == NavMode::FAULT) return "STATE";
    if (s_loc == NAV_LOC_NONE) return "STATE";           // chua dinh vi: can POSE cua Pi hoac `pose` go tay
    if (!RUN_MOTOR_ALLOWED) return "STATE";
    Pose2D p = odomPose();
    int len = 0, sidx = 0, gi = -1, gj = -1;
    GotoResult r = planGoto(lroundf(p.x_m * 1000.0f), lroundf(p.y_m * 1000.0f), x_mm, y_mm, finalPath, FINAL_PATH_MAX, len,
                            sidx, gi, gj);
    if (r != GotoResult::OK) return gotoWhy(r);
    s_turn.active = false;   // duong moi thay lenh quay dang do
    s_turnLast = false;
    s_exitLast = false;
    finalPathLen = len;
    pathIdx = sidx;
    s_startIdx = sidx;
    s_gi = gi; s_gj = gj;
    s_goalX = x_mm; s_goalY = y_mm;
    s_pauseWhy = "";
    setMode(NavMode::READY);
    return nullptr;
}

static void enterRun(uint32_t now) {
    s_tRun0 = now;
    s_tPhase0 = now;
    s_lastPhase = FPhase::AIM;
    s_stallSince[0] = s_stallSince[1] = 0;
    s_pauseWhy = "";
    setMode(NavMode::RUN);
}

static bool turnPlaceOk(const Pose2D& p, bool tay) {
    const float x = p.x_m * 1000.0f, y = p.y_m * 1000.0f;
    return tay ? safetyMapTurnTayOk(x, y, nullptr) : safetyMapTurnOk(x, y, nullptr);
}

void navSendCap() {
    sendf("EVT,%lu,CAP,TURN_TAY,%d", (unsigned long)millis(), MAP_TURN_TAY_MM);
    sendf("EVT,%lu,CAP,TURN_MAX,%ld", (unsigned long)millis(), TURN_TAY_MAX_MRAD);
    sendf("EVT,%lu,CAP,JOG,%lu", (unsigned long)millis(), (unsigned long)JOG_HB_MS);
    navSendTayW();
}

static FollowCfg tayCfg() { return turnTayCfg(followerCfg(), s_tayW, vXeMaxMmS()); }
int navTayW() { return s_tayW; }
int navTayWThat10() { return turnTayDps10(tayCfg()); }
bool navSetTayW(int dps) {
    if (dps < TURN_TAY_W_MIN_DPS || dps > TURN_TAY_W_MAX_DPS) return false;
    s_tayW = dps;
    return true;
}
void navSendTayW() {
    sendf("EVT,%lu,TAY_W,%d,%d,%d", (unsigned long)millis(), s_tayW, navTayWThat10(), TURN_TAY_W_MAX_DPS);
}

// Lenh TAY sap RUN: tinh han theo goc con lai va bao Pi.
static void turnTayHan(uint32_t now) {
    s_turnHan = turnTayHanMs((float)(s_turn.req - s_turn.done), tayCfg());
    s_satN0 = odomDiag().nGyroSat;
    navSendTayW();
    sendf("EVT,%lu,TURN_HAN,%lu", (unsigned long)now, (unsigned long)s_turnHan);
}

// Ly do KHONG nhan TURN (ma NAK), nullptr = nhan duoc.
static const char* turnWhy(uint32_t now, bool tay) {
    if ((s_mode != NavMode::IDLE && s_mode != NavMode::DONE) || vtestActive() || !RUN_MOTOR_ALLOWED ||
        nofixBlocked() || !safetyLinkOk(now))
        return "STATE";
    if (s_loc == NAV_LOC_NONE) return "NOLOC";
    const char* why = safetyHardStopWhy();   // "BUMP" / "BATT" (chot ToF khong chan quay tai cho)
    if (why) return why;
    if (!turnPlaceOk(odomPose(), tay)) return "WALL";
    return nullptr;
}

const char* navGo() {
    s_cmdSeq++;
    if (s_mode != NavMode::READY && s_mode != NavMode::PAUSE) return "STATE";
    if (s_exitLast) return "STATE";       // EXIT bi dung giua chung: khong chay not, phai gui $EXIT moi
    if (nofixBlocked()) return "STATE";   // bo dem diem ky vong >= N: phai co 1 POSE duoc ap truoc da
    uint32_t now = millis();
    if (!safetyLinkOk(now)) return "STATE";
    Pose2D p = odomPose();
    const char* why = nullptr;
    if (!safetyMapBoundsOk(p.x_m * 1000.0f, p.y_m * 1000.0f, &why)) return "RANGE";
    if (s_turn.active) {   // GO sau PAUSE giua luc quay: quay not
        if (!turnPlaceOk(p, s_turnTay)) return "WALL";
        turnResume(s_turn);
        if (s_turnTay) turnTayHan(now);
    } else if (s_mode == NavMode::READY) followerStart(s_startIdx);
    else followerResume();
    float kp, ki, kd;
    speedCtrlGetGains(kp, ki, kd);
    // META: loai, banh, cprL, cprR, kp, ki, kd, rpm, dur_ms, ma_win, che_do, muc_tieu, B_mm (moi lan RUN = 1 file CSV)
    if (s_csvOn && !s_turn.active)
        sendf("CSV,META,NAV,B,%.1f,%.1f,%.4f,%.4f,%.4f,%.1f,%lu,%d,%s,%ld/%ld,%.1f", ENC_CPR_L, ENC_CPR_R, kp, ki, kd,
              followerSpeed(), (unsigned long)NAV_RUN_MAX_MS, SPEED_MA_WIN, RUN_MODE_NAME, s_goalX, s_goalY, wheelBaseMm());
    enterRun(now);
    return nullptr;
}

const char* navSetPoseManual(float x_mm, float y_mm, float th_rad) {
    if (s_mode == NavMode::RUN) return "STATE";
    changePose([&] { odomSetPose(Pose2D{x_mm / 1000.0f, y_mm / 1000.0f, th_rad}); });
    if (s_loc < NAV_LOC_ODO) { s_loc = NAV_LOC_ODO; s_staDirty = true; }
    s_fix.havePend = false;
    return nullptr;
}

void navPlanBench() {
    if (s_mode == NavMode::RUN) { linkLog("planbench: dang RUN - khong do (ghi de luoi lap duong, chan vong dieu khien)"); return; }
    const PlanBench b = planBench([]() -> uint32_t { return micros(); });
    const uint32_t tong = b.blockUs + b.waveUs;
    linkLog("planbench: %dx%d o, %d hinh: chan %lu us + song %lu us = %lu us (nguong %lu) %s; duong %d node",
            MAX_GRID, MAX_GRID, b.obstN, (unsigned long)b.blockUs, (unsigned long)b.waveUs, (unsigned long)tong,
            (unsigned long)PLAN_BENCH_MAX_US, tong <= PLAN_BENCH_MAX_US ? "DAT" : "KHONG DAT", b.pathLen);
}

void navPrintPath() {
    uint32_t now = millis();
    for (int k = 0; k < finalPathLen; k++) sendf("PATH,%lu,%d,%d,%d", (unsigned long)now, k, finalPath[k].x, finalPath[k].y);
}

// ---------- Lenh khung ----------
static bool cmdPose(const proto::Frame& f, uint16_t seq) {
    long x, y, th;
    if (!proto::toLong(f.field[1], -100000, 100000, x) || !proto::toLong(f.field[2], -100000, 100000, y) ||
        !proto::toLong(f.field[3], -100000, 100000, th)) {
        linkNak(seq, "POSE", "RANGE");
        return true;
    }
    if (!s_fixOn) { linkAck(seq, "POSE", "OFF"); return true; }
    Pose2D p = odomPose();
    PoseFixOut o = poseFixStep(s_fix, p.x_m * 1000.0f, p.y_m * 1000.0f, p.th_rad, (float)x, (float)y, th / 1000.0f,
                               s_still.still() && !s_exit.active, s_mode == NavMode::RUN);
    uint32_t now = millis();
    int dx = (int)lroundf(o.dx), dy = (int)lroundf(o.dy), dth = (int)lroundf(o.dth * 1000.0f);
    switch (o.kind) {
        case FixKind::RANGE:  linkNak(seq, "POSE", "RANGE"); return true;
        case FixKind::MOVING: linkNak(seq, "POSE", "STATE"); return true;
        case FixKind::JUMP:
            linkNak(seq, "POSE", "RANGE");
            sendf("EVT,%lu,POSE_JUMP,%d,%d,%d,%d", (unsigned long)now, dx, dy, dth, s_fix.jumpN);
            if (o.pauseReq) navPause("POSE_JUMP");
            return true;
        case FixKind::HOLD:
            linkAck(seq, "POSE", "HOLD");
            sendf("EVT,%lu,POSE_FIX,%d,%d,%d,HOLD", (unsigned long)now, dx, dy, dth);
            return true;
        case FixKind::SET:
        case FixKind::BLEND:
            changePose([&] { odomApplyFix(o.x, o.y, o.th); });
            nofixOnFix();                 // bo dem = 0 o MOI trang thai (RUN / PAUSE / READY / DONE)
            if (s_loc != NAV_LOC_FIX) { s_loc = NAV_LOC_FIX; s_staDirty = true; }
            linkAck(seq, "POSE", fixKindName(o.kind));
            sendf("EVT,%lu,POSE_FIX,%d,%d,%d,%s", (unsigned long)now, dx, dy, dth, fixKindName(o.kind));
            return true;
    }
    return true;
}

static bool cmdGoto(const proto::Frame& f, uint16_t seq) {
    long x, y;
    if (!proto::toLong(f.field[1], -100000, 100000, x) || !proto::toLong(f.field[2], -100000, 100000, y)) {
        linkNak(seq, "GOTO", "RANGE");
        return true;
    }
    const char* why = navPlanGoto(x, y);
    if (!why) why = navGo();                 // GOTO khung: lap duong xong chay ngay
    if (why) {
        if (s_mode == NavMode::READY) setMode(NavMode::IDLE);   // lap duong duoc nhung khong chay duoc
        linkNak(seq, "GOTO", why);
        return true;
    }
    char info[32];
    snprintf(info, sizeof(info), "%d,%d,%d", s_gi, s_gj, finalPathLen);
    linkAck(seq, "GOTO", info);
    return true;
}

static bool cmdTurn(const proto::Frame& f, uint16_t seq) {
    long mrad;
    const bool tay = f.nfield > 2;           // seq, goc, TAY
    const long maxMrad = tay ? TURN_TAY_MAX_MRAD : TURN_MAX_MRAD;
    if ((tay && strcmp(f.field[2], "TAY") != 0) || !proto::toLong(f.field[1], -maxMrad, maxMrad, mrad)) {
        linkNak(seq, "TURN", "RANGE");
        return true;
    }
    s_cmdSeq++;
    if (mrad == 0) { linkAck(seq, "TURN", nullptr); return true; }   // khong lam gi, khong xet dieu kien
    uint32_t now = millis();
    const char* why = turnWhy(now, tay);
    if (why) { linkNak(seq, "TURN", why); return true; }
    s_turnTay = tay;
    followerStop();
    finalPathLen = 0;
    pathIdx = 0;
    turnStart(s_turn, mrad / 1000.0f, odomPose().th_rad);
    s_turnLast = true;
    s_exitLast = false;
    s_staDirty = true;
    linkAck(seq, "TURN", nullptr);
    if (tay) turnTayHan(now);
    enterRun(now);
    return true;
}

// Tu kiem duong thang theo huong mui xe HIEN TAI bang pose cua ESP; khong nhan so nao tu Pi.
static bool cmdExit(uint16_t seq) {
    s_cmdSeq++;
    const uint32_t now = millis();
    const char* why = nullptr;
    ExitRay r;
    const Pose2D p = odomPose();
    const float x = p.x_m * 1000.0f, y = p.y_m * 1000.0f;
    if ((s_mode != NavMode::IDLE && s_mode != NavMode::DONE && s_mode != NavMode::PAUSE) || vtestActive() ||
        !RUN_MOTOR_ALLOWED || RUN_MODE_ID != 2 || nofixBlocked() || !safetyLinkOk(now))
        why = "STATE";
    else if (s_loc == NAV_LOC_NONE) why = "NOLOC";
    else why = safetyHardStopWhy();
    if (!why) {
        const ExitWhy e = exitPlan(kMap, x, y, p.th_rad, r);
        if (e != ExitWhy::OK) why = exitWhyName(e);
    }
    if (why) { linkNak(seq, "EXIT", why); return true; }
    followerStop();
    nofixCancel();                    // bo duong / lenh quay dang do, thoi cho POSE
    s_turn.active = false;
    s_turnLast = false;
    s_exitLast = true;
    finalPathLen = 0;
    pathIdx = 0;
    exitStart(s_exit, kMap, x, y, p.th_rad);
    s_staDirty = true;
    char info[12];
    snprintf(info, sizeof(info), "%d", r.stop);
    linkAck(seq, "EXIT", info);
    enterRun(now);
    return true;
}

// ---------- JOG ----------
static void checkStall(uint32_t now);
static MoveDir jogMove(JogDir d) {
    switch (d) {
        case JogDir::F: return MoveDir::FWD;
        case JogDir::B: return MoveDir::BACK;
        case JogDir::L: return MoveDir::CCW;
        case JogDir::R: return MoveDir::CW;
        default:        return MoveDir::NONE;
    }
}

// Quang con di duoc theo huong `d`; chua dinh vi (hoac khong o che do MAP) thi khong biet bien o dau -> khong gioi han, chi kep cham.
static float jogRoom(const Pose2D& p, JogDir d, float u, float dec) {
    if (s_loc == NAV_LOC_NONE || RUN_MODE_ID != 2 || jogTurn(d)) return 1.0e6f;
    return jogFree(kMap, p.x_m * 1000.0f, p.y_m * 1000.0f, d == JogDir::F ? p.th_rad : p.th_rad + 3.14159265f, jogLook(u, dec)) - JOG_PAD_MM;
}

static JogCfg jogCfg() {
    const FollowCfg& f = followerCfg();
    const float v = f.vMax < vXeMaxMmS() ? f.vMax : vXeMaxMmS();
    return JogCfg{v, tayCfg().vTurn, f.accMmS2, f.decMmS2, f.baseMm};
}

static const char* jogWhy(JogDir d, uint32_t now, bool& esc) {
    if ((s_mode != NavMode::IDLE && s_mode != NavMode::DONE && !s_jog.active) || vtestActive() || !RUN_MOTOR_ALLOWED || !safetyLinkOk(now))
        return "STATE";
    const JogCfg g = jogCfg();
    if (d == JogDir::F) tofSetVCmd(s_loc == NAV_LOC_NONE && g.vLin > JOG_SLOW_MM_S ? JOG_SLOW_MM_S : g.vLin);
    const char* why = safetyJogWhy(jogMove(d), esc);
    if (why) return why;
    const Pose2D p = odomPose();
    if (s_loc != NAV_LOC_NONE && jogTurn(d) && !turnPlaceOk(p, true)) return "WALL";
    return jogRoom(p, d, 0, g.dec) <= 0 ? "WALL" : nullptr;
}

static void jogTick(uint32_t now, float dt, const Pose2D& p) {
    jogTrack(s_jog, p.th_rad, odomV() * 1000.0f, dt);
    jogSwitch(s_jog, p.th_rad);
    if (jogTurn(s_jog.run)) {
        const OdomDiag d = odomDiag();
        if (d.nGyroSat != s_satN0) { jogEnd("GYRO_SAT"); return; }
        if (d.gyroBad) { jogEnd("GYRO_BAD"); return; }
        if (s_loc != NAV_LOC_NONE && !turnPlaceOk(p, true)) { jogEnd("WALL"); return; }
    }
    const JogCfg g = jogCfg();
    const JogOut o = jogStep(s_jog, now, dt, g, s_loc == NAV_LOC_NONE, jogRoom(p, s_jog.run, s_jog.u, g.dec), p.th_rad);
    if (o.end) { jogEnd(o.end); return; }
    if (o.v == 0.0f && o.w == 0.0f) {
        if (s_motorOn) motorsOff();
        s_stallSince[0] = s_stallSince[1] = 0;
        return;
    }
    float rL = 0, rR = 0;
    followerWheelRpm(o.v, o.w, rL, rR);
    speedCtrlSetRpm(rL, rR);
    s_motorOn = true;
    checkStall(now);
}

static bool cmdJog(const proto::Frame& f, uint16_t seq) {
    long id;
    const bool tha = strcmp(f.field[1], "0") == 0;
    const JogDir d = jogDirOf(f.field[1]);
    if (!proto::toLong(f.field[2], 1, 65535, id) || (!tha && d == JogDir::NONE)) { linkNak(seq, "JOG", "RANGE"); return true; }
    const uint32_t now = millis();
    if (tha) {
        jogRelId(s_jog, (uint16_t)id);
        linkAck(seq, "JOG", nullptr);
        return true;
    }
    switch (jogRx(s_jog, (uint16_t)id, d, now)) {
        case JogRx::END:     linkNak(seq, "JOG", "END"); return true;
        case JogRx::DIR:     linkNak(seq, "JOG", "RANGE"); return true;
        case JogRx::REFRESH: linkAck(seq, "JOG", nullptr); return true;
        case JogRx::START:   break;
    }
    s_cmdSeq++;
    bool esc = false;
    const char* why = jogWhy(d, now, esc);
    if (why) {
        if (!s_jog.active) tofClearVCmd();
        jogRefuse(s_jog, (uint16_t)id);
        linkNak(seq, "JOG", why);
        return true;
    }
    const bool dang = s_jog.active;            // doi huong khi lan giu truoc con dang giam toc
    jogStart(s_jog, (uint16_t)id, d, esc, odomPose().th_rad, now);
    s_satN0 = odomDiag().nGyroSat;
    linkAck(seq, "JOG", nullptr);
    if (!dang) {
        followerStop();
        nofixCancel();                         // thoi cho POSE, khong tinh la mot lan thieu
        s_turn.active = false;
        s_turnLast = s_exitLast = false;
        finalPathLen = 0;
        pathIdx = 0;
        s_staDirty = true;
        enterRun(now);
        jogTick(now, 0.02f, odomPose());       // ra lenh ngay: can dang bi ep thi safetyTick() chi cho qua khi LENH dung huong thoat
    }
    return true;
}

#if SCAN_FW
// Giong cmdTurn nhung goi tu scan.cpp (khong qua khung). Cac ham trong khoi nay chi co o env new_scan.
const char* navTurnRel(long mrad) {
    if (mrad < -TURN_MAX_MRAD || mrad > TURN_MAX_MRAD) return "RANGE";
    s_cmdSeq++;
    if (mrad == 0) return nullptr;
    const uint32_t now = millis();
    const char* why = turnWhy(now, false);
    if (why) return why;
    s_turnTay = false;
    followerStop();
    finalPathLen = 0;
    pathIdx = 0;
    turnStart(s_turn, mrad / 1000.0f, odomPose().th_rad);
    s_turnLast = true;
    s_exitLast = false;
    s_staDirty = true;
    enterRun(now);
    return nullptr;
}
void navSetNofixSuppress(bool on) { s_noNofix = on; }
#endif

static bool navCmd(const proto::Frame& f, uint16_t seq) {
#if SCAN_FW
    if (strcmp(f.cmd, "SCAN") == 0) return scanFrame(f, seq);
    if (scanActive()) {   // dang quet: PAUSE / GO / STOP di qua scan; doi duong / quay tay bi chan
        if (strcmp(f.cmd, "PAUSE") == 0) {
            const char* why = scanCmdPause();
            if (why) linkNak(seq, "PAUSE", why);
            else linkAck(seq, "PAUSE", "0");
            return true;
        }
        if (strcmp(f.cmd, "GO") == 0) {
            const char* why = scanCmdGo();
            if (why) linkNak(seq, "GO", why);
            else linkAck(seq, "GO", nullptr);
            return true;
        }
        if (strcmp(f.cmd, "GOTO") == 0 || strcmp(f.cmd, "TURN") == 0 || strcmp(f.cmd, "EXIT") == 0 || strcmp(f.cmd, "JOG") == 0) { linkNak(seq, f.cmd, "STATE"); return true; }
    }
#endif
    if (strcmp(f.cmd, "STOP") == 0) {
        navStop();
        linkAck(seq, "STOP", nullptr);
        return true;
    }
    if (strcmp(f.cmd, "PAUSE") == 0) {
        if (s_mode != NavMode::RUN) { linkNak(seq, "PAUSE", "STATE"); return true; }
        navPause("USER");
        char info[12];
        snprintf(info, sizeof(info), "%d", pathIdx);
        linkAck(seq, "PAUSE", info);
        return true;
    }
    if (strcmp(f.cmd, "GO") == 0) {
        const char* why = navGo();
        if (why) linkNak(seq, "GO", why);
        else linkAck(seq, "GO", nullptr);
        return true;
    }
    if (strcmp(f.cmd, "POSE") == 0) return cmdPose(f, seq);
    if (strcmp(f.cmd, "GOTO") == 0) return cmdGoto(f, seq);
    if (strcmp(f.cmd, "TURN") == 0) return cmdTurn(f, seq);
    if (strcmp(f.cmd, "EXIT") == 0) return cmdExit(seq);
    if (strcmp(f.cmd, "JOG") == 0) return cmdJog(f, seq);
    if (strcmp(f.cmd, "GET") == 0) {
        if (strcmp(f.field[1], "STA") == 0) { linkAck(seq, "GET", nullptr); sendSta(millis()); return true; }
        if (strcmp(f.field[1], "ROOM") == 0) { linkAck(seq, "GET", nullptr); navSendCap(); roomSendEvt(millis()); return true; }
        if (strcmp(f.field[1], "PATH") == 0) { linkAck(seq, "GET", nullptr); navPrintPath(); return true; }
        if (strcmp(f.field[1], "PLANBENCH") == 0) {
            if (s_mode == NavMode::RUN) { linkNak(seq, "GET", "STATE"); return true; }
            linkAck(seq, "GET", nullptr);
            navPlanBench();
            return true;
        }
        return false;
    }
    return false;
}

void navInit() {
    s_mode = NavMode::IDLE;
    s_loc = NAV_LOC_NONE;
    s_fix = PoseFixState{};
    s_still = StillWin{};
    s_turn = TurnCore{};
    s_turnTay = false;
    s_tayW = TURN_TAY_W_DEF_DPS;
    s_turnLast = false;
    s_exit = ExitCore{};
    s_exitLast = false;
    s_jog = JogCore{};
    finalPathLen = 0;
    pathIdx = 0;
    cmdSetNavHandler(navCmd);
}

// ---------- Tick ----------
static void checkStall(uint32_t now) {
    float rpm[2] = {speedCtrlRpmL(), speedCtrlRpmR()}, pct[2] = {speedCtrlPctL(), speedCtrlPctR()};
    for (int k = 0; k < 2; k++) {
        if (fabsf(pct[k]) >= 10.0f && fabsf(rpm[k]) < 0.5f) {
            if (!s_stallSince[k]) s_stallSince[k] = now ? now : 1;
            if (now - s_stallSince[k] > NAV_STALL_MS) { navPause(k ? "STALL_R" : "STALL_L"); return; }
        } else s_stallSince[k] = 0;
    }
}

static void turnTick(uint32_t now, float dt) {
    const TurnPhase before = s_turn.ph;
    if (s_turnTay) {
        const OdomDiag d = odomDiag();
        if (d.nGyroSat != s_satN0) { navPause("GYRO_SAT"); return; }
        if (d.gyroBad) { navPause("GYRO_BAD"); return; }
    }
    const float w = turnStep(s_turn, now, dt, s_turnTay ? tayCfg() : followerCfg());
    if (s_turn.ph != before) s_tPhase0 = now;
    if (!s_turnTay && now - s_tPhase0 > NAV_PHASE_MAX_MS) { navPause("TIMEOUT"); return; }   // TAY: runTick xet s_turnHan
    if (s_turn.ph == TurnPhase::DONE) {
        motorsOff();
        s_turn.active = false;
        setMode(NavMode::DONE);
        const long req = lroundf(s_turn.req * 1000.0f), act = lround(s_turn.done * 1000.0);
        sendf("EVT,%lu,TURN_DONE,%ld,%ld,%ld", (unsigned long)now, req, act, act - req);
        return;
    }
    if (w == 0.0f) {
        if (s_motorOn) motorsOff();
        s_stallSince[0] = s_stallSince[1] = 0;
        return;
    }
    float rL = 0, rR = 0;
    followerWheelRpm(0.0f, w, rL, rR);
    speedCtrlSetRpm(rL, rR);
    s_motorOn = true;
    checkStall(now);
}

static void exitTick(uint32_t now, float dt, const Pose2D& p) {
    if (now - s_tPhase0 > NAV_PHASE_MAX_MS) { navPause("TIMEOUT"); return; }
    switch (exitCheck(s_exit, kMap, p.x_m * 1000.0f, p.y_m * 1000.0f, p.th_rad)) {
        case ExitStep::LAW:  navPause("EXIT_LAW"); return;
        case ExitStep::DIST: navPause("EXIT_DIST"); return;
        case ExitStep::YAW:  navPause("EXIT_YAW"); return;
        case ExitStep::DONE:
            motorsOff();
            setMode(NavMode::DONE);
            exitEnd("OK");
            return;
        case ExitStep::RUN: break;
    }
    float v, w, rL = 0, rR = 0;
    const FollowCfg& cfg = followerCfg();
    exitSpeed(s_exit, dt, cfg.baseMm, cfg.accMmS2, cfg.decMmS2, v, w);
    followerWheelRpm(v, w, rL, rR);
    speedCtrlSetRpm(rL, rR);
    s_motorOn = true;
    checkStall(now);
}

static void runTick(uint32_t now, float dt, const Pose2D& p) {
    float x = p.x_m * 1000.0f, y = p.y_m * 1000.0f;
    if (!safetyLinkOk(now)) { navPause("LINK"); return; }
    if (s_jog.active) { jogTick(now, dt, p); return; }
    if (!s_exit.active && !safetyMapBoundsOk(x, y, nullptr)) { navPause("BOUNDS"); return; }
    const uint32_t han = s_turn.active && s_turnTay ? s_turnHan : NAV_RUN_MAX_MS;
    if (now - s_tRun0 > han) { navPause("TIMEOUT"); return; }
    if (s_exit.active) { exitTick(now, dt, p); return; }

    // FINALFIX muc 1: dang CHO POSE tai diem ky vong -> GIU chang (motor tat), khong goi followerTick.
    if (nofixWaiting()) {
        if (s_motorOn) motorsOff();
        s_tPhase0 = now;                   // dung yen CO Y -> khong tinh vao NAV_PHASE_MAX_MS (han ca lenh giu nguyen)
        ExpectRes r = nofixStep(now, s_still.still());
        if (r == ExpectRes::WAITING) return;
        if (r == ExpectRes::MISSED && nofixBlocked()) {
            buzzerBeep(NOFIX_BEEP_MS);     // 1 tieng 500 ms (safety.cpp cung bao BUMP / TOF bang buzzerBeep)
            navPause("NOFIX");
            return;
        }
        // CLEARED, hoac MISSED ma bo dem con < N -> chang moi chay tiep ngay trong tick nay
    }

    if (s_turn.active) { turnTick(now, dt); return; }

    float rL = 0, rR = 0;
    FollowOut o = followerTick(now, dt, rL, rR);
    FPhase ph = followerPhase();
    if (ph != s_lastPhase) { s_lastPhase = ph; s_tPhase0 = now; }
    if (now - s_tPhase0 > followerPhaseLimitMs()) { navPause("TIMEOUT"); return; }

    if (o.ev == FEvent::TURN_BLOCKED) {
        linkLog("khong duoc quay tai x %.0f y %.0f mm: %s", x, y, followerWhy());
        navPause("TURN");
        return;
    }
    if (o.ev == FEvent::NODE || o.ev == FEvent::DONE) {
        int k = o.node >= 0 && o.node < finalPathLen ? o.node : 0;
        sendf("EVT,%lu,NODE,%d,%d,%d,%d", (unsigned long)now, k, finalPath[k].x, finalPath[k].y,
              (int)lroundf(followerLastErrMm()));
        s_staDirty = true;
        // Chang vua ket thuc tai o (i, j) nay: o nam trong danh sach diem ky vong thay the -> vao trang thai cho.
#if SCAN_FW
        if (!s_noNofix && nofixHas(finalPath[k].x, finalPath[k].y)) nofixArrive();
#else
        if (nofixHas(finalPath[k].x, finalPath[k].y)) nofixArrive();
#endif
    }
    if (o.ev == FEvent::DONE) {
        motorsOff();
        setMode(NavMode::DONE);
        sendf("EVT,%lu,PATH_DONE,%d,%d,%d,%d", (unsigned long)now, (int)lroundf(x), (int)lroundf(y),
              (int)lroundf(p.th_rad * 1000.0f), (int)lroundf(followerLastErrMm()));
        if (s_csvOn) sendf("CSV,END,NAV,OK");
        return;
    }
    if (rL == 0.0f && rR == 0.0f) {
        if (s_motorOn) motorsOff();
        s_stallSince[0] = s_stallSince[1] = 0;
    } else {
        speedCtrlSetRpm(rL, rR);
        s_motorOn = true;
        checkStall(now);
    }
}

void navTick(uint32_t now, float dt) {
    Pose2D p = odomPose();
    float v = odomV() * 1000.0f, w = odomW();
    s_still.push(v, w);
    if (s_turn.active) turnTrack(s_turn, p.th_rad);   // ca khi PAUSE: GO quay not toi dung huong

    if (s_mode == NavMode::RUN) runTick(now, dt, p);
    else if (nofixWaiting()) {
        // Chang CUOI ket thuc tai diem ky vong (nav da sang DONE), hoac PAUSE ngay trong luc cho:
        // khong co chang moi de giu, chi dem. Chan chang moi se xay ra o navGo() (-> NAK STATE).
        if (nofixStep(now, s_still.still()) == ExpectRes::MISSED && nofixBlocked()) buzzerBeep(NOFIX_BEEP_MS);
    }

    // $ODO,<t_ms>,x_mm,y_mm,th_mrad,v_mm_s,w_mrad_s (pi_nav dung v, w de biet xe dung yen)
    if (TLM_ODO_MS && now - s_tOdo >= TLM_ODO_MS) {
        s_tOdo = now;
        sendf("ODO,%lu,%d,%d,%d,%d,%d", (unsigned long)now, (int)lroundf(p.x_m * 1000.0f), (int)lroundf(p.y_m * 1000.0f),
              (int)lroundf(p.th_rad * 1000.0f), (int)lroundf(v), (int)lroundf(w * 1000.0f));
    }
    if (s_staDirty || (TLM_STA_MS && now - s_tSta >= TLM_STA_MS)) sendSta(now);
    // $CSV,NAV,t_ms,x,y,th_do,pha,idx,dich_x,dich_y,pwmL,pwmR - chi khi RUN (analysis/agv_rec.py)
    if (s_csvOn && s_mode == NavMode::RUN && !s_turn.active && !s_exit.active && !s_jog.active && now - s_tCsv >= NAV_CSV_MS) {
        s_tCsv = now;
        long tx = 0, ty = 0;
        if (pathIdx >= 0 && pathIdx < finalPathLen) gridCenterMm(finalPath[pathIdx].x, finalPath[pathIdx].y, tx, ty);
        sendf("CSV,NAV,%lu,%.0f,%.0f,%.1f,%s,%d,%ld,%ld,%.0f,%.0f", (unsigned long)(now - s_tRun0), p.x_m * 1000.0f,
              p.y_m * 1000.0f, p.th_rad * RAD2DEG, followPhaseName(followerPhase()), pathIdx, tx, ty, speedCtrlPctL(),
              speedCtrlPctR());
    }
}
