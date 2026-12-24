// scan.cpp - FIRMWARE QUET TAG (ban 1.9.0): thuc hien scan_core.h bang nav san co. Xem scan.h.
// Chi bien dich khi -DSCAN_FW=1 (env new_scan). An toan GIU NGUYEN cua new_release: nav / safety / ToF / can / pin /
// han pha va han lenh khong doi; scan chi ra lenh GOTO / TURN qua nav nhu mot nguoi gui. Them DUY NHAT:
//   - POSE cua Pi bi bo qua suot luc quet (navSetFixEnabled(false), khoi phuc khi xong) - ghi $LOG;
//   - bo dem diem ky vong (nofix) khong chan luc quet (nav.cpp: navSetNofixSuppress);
//   - toc do bam duong <= SCAN_VMAX_MM_S (khong vuot vmax NVS), khoi phuc khi xong;
//   - KHONG ghi NVS.
#include "scan.h"
#if SCAN_FW
#include <Arduino.h>
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include "config.h"
#include "follower.h"
#include "nav.h"
#include "nofix.h"
#include "odometry.h"
#include "safety.h"
#include "scan_core.h"
#include "uart_link.h"
#include "vtest.h"

#ifndef __has_include
#error "scan.cpp can __has_include"
#endif
#if !__has_include("config_scan.h")
#error "Thieu include/config_scan.h: AGV Map > SCAN > Xac nhan ban do se sinh file nay (khong vao git)."
#endif
#if !__has_include("config_room.h")
#error "Thieu include/config_room.h: firmware quet can phong nap kem (AGV Map > Xuat cau hinh phong)."
#endif
#include "config_scan.h"

constexpr bool scanStrEq(const char* a, const char* b) { return *a == *b && (*a == '\0' || scanStrEq(a + 1, b + 1)); }
static_assert(scanStrEq(SCAN_ROOM_HASH, ROOM_HASH), "config_scan.h sinh cho phong KHAC config_room.h (ma khung lech)");
static_assert(!scanStrEq(ROOM_HASH, "00000000"), "firmware quet can phong nap kem that, khong phai phong mac dinh");

static const ScanPointCfg kPts[] = {SCAN_POINTS_LIST};
static_assert(sizeof(kPts) / sizeof(kPts[0]) == (size_t)SCAN_POINTS_N, "SCAN_POINTS_N khong khop SCAN_POINTS_LIST");
static_assert(SCAN_POINTS_N >= 2 && SCAN_POINTS_N <= SCAN_MAX_POINTS, "so diem quet ngoai 2..SCAN_MAX_POINTS");
static_assert(SCAN_ROUNDS >= 1 && SCAN_ROUNDS <= 20, "so vong 1..20");
static_assert(SCAN_DWELL_MS >= 500 && SCAN_DWELL_MS <= 30000, "thoi gian dung 500..30000 ms");
static const ScanCfgView kCfg = {kPts, SCAN_POINTS_N, SCAN_ROUNDS, (uint32_t)SCAN_DWELL_MS, SCAN_SETTLE_MS,
                                 SCAN_ARRIVE_MM, SCAN_TURN_MIN_MRAD};

static ScanCore s_c;
static bool s_fixPrev = true;
static float s_vPrev = 0;
static uint32_t s_seqExpect = 0;     // navCmdSeq() sau lenh nav CUA scan; khac di = co nguoi khac ra lenh nav
static uint32_t s_tCfg = 0;
static bool s_cfgSent = false;

static void sendf(const char* fmt, ...) __attribute__((format(printf, 1, 2)));
static void sendf(const char* fmt, ...) {
    char body[PROTO_BODY_MAX + 1];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(body, sizeof(body), fmt, ap);
    va_end(ap);
    linkSendBody(body);
}
static void evt(const char* code) { sendf("EVT,%lu,%s", (unsigned long)millis(), code); }
static void evtWhy(const char* code, const char* why) { sendf("EVT,%lu,%s,%s", (unsigned long)millis(), code, why); }

static ScanNav navState() {
    switch (navMode()) {
        case NavMode::RUN:   return ScanNav::RUN;
        case NavMode::DONE:  return ScanNav::DONE;
        case NavMode::PAUSE: return ScanNav::PAUSE;
        default:             return ScanNav::IDLE;
    }
}

void scanInit() {
    s_c = ScanCore{};
    s_cfgSent = false;
}

bool scanActive() { return s_c.st != ScanSt::OFF; }

static void finish() {
    navSetFixEnabled(s_fixPrev);
    navSetNofixSuppress(false);
    followerSetSpeed(s_vPrev);
    s_c = ScanCore{};
    linkLog("SCAN xong: POSE cua Pi %s, toc do %.0f mm/s", navFixEnabled() ? "bat lai" : "van tat", (double)followerSpeed());
}

static void sendCfg(uint32_t now) {
    sendf("EVT,%lu,SCAN_CFG,%s,%d,%d", (unsigned long)now, SCAN_CODE, SCAN_POINTS_N, SCAN_ROUNDS);
    s_tCfg = now;
    s_cfgSent = true;
}

static const char* startScan() {
    const uint32_t now = millis();
    const int r = scanCanStart(s_c, navState(), navLoc() >= NAV_LOC_ODO, safetyLinkOk(now), SCAN_POINTS_N > 0);
    if (r == 2) return "NOLOC";
    if (r == 1 || vtestActive() || nofixBlocked()) return "STATE";
    const char* why = safetyHardStopWhy();          // BUMP / BATT
    if (why) return why;
    s_fixPrev = navFixEnabled();
    s_vPrev = followerSpeed();
    navSetFixEnabled(false);                        // bo POSE cua Pi suot luc quet (nhu `fix off`)
    navSetNofixSuppress(true);
    followerSetSpeed(s_vPrev < (float)SCAN_VMAX_MM_S ? s_vPrev : (float)SCAN_VMAX_MM_S);
    scanBegin(s_c);
    s_seqExpect = navCmdSeq();
    linkLog("SCAN bat dau: ma %s, %d diem x %d vong, dung %lu ms; bo POSE cua Pi, toc do <= %d mm/s", SCAN_CODE,
            SCAN_POINTS_N, SCAN_ROUNDS, (unsigned long)SCAN_DWELL_MS, SCAN_VMAX_MM_S);
    evt("SCAN_START");
    return nullptr;
}

const char* scanCmdPause() {
    bool dwell = false;
    if (!scanPause(s_c, dwell)) return "STATE";
    if (navMode() == NavMode::RUN) navPause("USER");
    if (dwell) evt("SCAN_DI");
    evtWhy("SCAN_PAUSE", "USER");
    return nullptr;
}

const char* scanCmdGo() {
    if (s_c.st != ScanSt::PAUSED) return "STATE";
    const uint32_t now = millis();
    if (!safetyLinkOk(now)) return "STATE";
    if (scanGoNeedsNav(s_c)) {
        const char* why = navGo();
        if (why) return why;
        s_seqExpect = navCmdSeq();
    }
    scanGo(s_c, now);
    evt("SCAN_GO");
    return nullptr;
}

static const char* stopScan(const char* why) {
    const bool was = scanActive();
    navStop();
    if (was) {
        finish();
        evtWhy("SCAN_STOP", why);
    }
    return nullptr;
}

bool scanFrame(const proto::Frame& f, uint16_t seq) {
    const char* w = f.field[1];
    const char* why = "FMT";
    if (strcmp(w, "START") == 0) why = startScan();
    else if (strcmp(w, "PAUSE") == 0) why = scanCmdPause();
    else if (strcmp(w, "GO") == 0) why = scanCmdGo();
    else if (strcmp(w, "STOP") == 0) why = stopScan("STOP");
    if (why) linkNak(seq, "SCAN", why);
    else linkAck(seq, "SCAN", w);
    return true;
}

static void info() {
    static const char* const TEN[] = {"OFF", "NEXT_POINT", "GOTO", "NEXT_HEAD", "TURN", "SETTLE", "DWELL", "PAUSED"};
    linkLog("scan: ma %s phong %s; %d diem x %d vong, dung %lu ms, toc do <= %d mm/s", SCAN_CODE, SCAN_ROOM_HASH,
            SCAN_POINTS_N, SCAN_ROUNDS, (unsigned long)SCAN_DWELL_MS, SCAN_VMAX_MM_S);
    linkLog("scan: %s vong %d diem %d huong %d | loc %u | POSE cua Pi %s", TEN[(int)s_c.st], s_c.round, s_c.pt, s_c.hd,
            (unsigned)navLoc(), navFixEnabled() ? "bat" : "TAT");
    for (int k = 0; k < SCAN_POINTS_N; k++)
        linkLog("scan: diem %d tam (%d, %d) mm, %u huong: %d %d %d %d", k, kPts[k].x_mm, kPts[k].y_mm, (unsigned)kPts[k].nh,
                kPts[k].h_deg[0], kPts[k].h_deg[1], kPts[k].h_deg[2], kPts[k].h_deg[3]);
}

bool scanRawHook(const char* cmd, const char* a1, const char* a2) {
    (void)a2;
    if (strcmp(cmd, "scan") == 0) {
        const char* why = nullptr;
        if (!a1 || strcmp(a1, "info") == 0) { info(); return true; }
        if (strcmp(a1, "start") == 0) why = startScan();
        else if (strcmp(a1, "pause") == 0) why = scanCmdPause();
        else if (strcmp(a1, "go") == 0) why = scanCmdGo();
        else if (strcmp(a1, "stop") == 0) why = stopScan("STOP");
        else { linkLog("dung: scan start|pause|go|stop|info"); return true; }
        if (why) linkLog("scan %s: tu choi (%s)", a1, why);
        else linkLog("scan %s: ok", a1);
        return true;
    }
    if (!scanActive()) return false;
    // Dang quet: pause / go / stop di qua scan (nav co the dang DONE, khong RUN); lenh doi duong / pose / toc do bi chan.
    if (strcmp(cmd, "pause") == 0) { const char* w = scanCmdPause(); linkLog("scan pause: %s", w ? w : "ok"); return true; }
    if (strcmp(cmd, "go") == 0) { const char* w = scanCmdGo(); linkLog("scan go: %s", w ? w : "ok"); return true; }
    if (strcmp(cmd, "stop") == 0) { stopScan("STOP"); linkLog("scan stop: ok"); return true; }
    if (strcmp(cmd, "goto") == 0 || strcmp(cmd, "fix") == 0 || strcmp(cmd, "fake") == 0 || strcmp(cmd, "v") == 0 ||
        strcmp(cmd, "dwell") == 0 || strcmp(cmd, "vtest") == 0 || (strcmp(cmd, "pose") == 0 && a1)) {
        linkLog("dang SCAN - lenh `%s` bi chan (scan pause | go | stop)", cmd);
        return true;
    }
    return false;
}

void scanTick(uint32_t now) {
    if (!s_cfgSent || (uint32_t)(now - s_tCfg) >= SCAN_CFG_PERIOD_MS) sendCfg(now);
    if (!scanActive()) return;
    if (navCmdSeq() != s_seqExpect) {                // STOP / GOTO / TURN tu noi khac
        evtWhy("SCAN_ABORT", "LENH_NGOAI");
        finish();
        return;
    }
    const Pose2D p = odomPose();
    const float v = odomV() * 1000.0f, w = odomW() * 1000.0f;
    const bool still = fabsf(v) <= SCAN_STILL_V_MM_S && fabsf(w) <= SCAN_STILL_W_MRAD_S;
    const ScanIn in = {now, navState(), still, safetyLinkOk(now), (int32_t)lroundf(p.x_m * 1000.0f),
                       (int32_t)lroundf(p.y_m * 1000.0f), (int32_t)lroundf(p.th_rad * 1000.0f)};
    const ScanOut o = scanStep(s_c, kCfg, in);
    switch (o.act) {
        case ScanAct::GOTO: {
            const char* why = navPlanGoto(o.x, o.y);
            if (!why) why = navGo();
            if (why && navMode() == NavMode::READY) { navStop(); s_c.navUsed = false; }
            s_seqExpect = navCmdSeq();
            if (scanActResult(s_c, why == nullptr) == ScanAct::SKIP_PT)
                sendf("EVT,%lu,SCAN_SKIP,%d,%d,0,%s", (unsigned long)now, o.vong, o.diem, why);
            break;
        }
        case ScanAct::TURN: {
            const char* why = navTurnRel(o.mrad);
            s_seqExpect = navCmdSeq();
            if (scanActResult(s_c, why == nullptr) == ScanAct::SKIP_HD)
                sendf("EVT,%lu,SCAN_SKIP,%d,%d,%d,%s", (unsigned long)now, o.vong, o.diem, o.huong, why);
            break;
        }
        case ScanAct::DUNG:
            sendf("EVT,%lu,SCAN_DUNG,%d,%d,%d", (unsigned long)now, o.vong, o.diem, o.huong);
            break;
        case ScanAct::DI:
            evt("SCAN_DI");
            break;
        case ScanAct::PAUSED:
            if (o.closeDwell) evt("SCAN_DI");
            evtWhy("SCAN_PAUSE", navMode() == NavMode::PAUSE ? navPauseWhy() : "LINK");
            break;
        case ScanAct::DONE:
            evt("SCAN_DONE");
            finish();
            break;
        case ScanAct::ABORT:
            evtWhy("SCAN_ABORT", "NAV_IDLE");
            finish();
            break;
        default:
            break;
    }
}
#endif
