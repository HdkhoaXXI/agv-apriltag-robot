// scan_core.h - phan THUAN cua firmware QUET TAG (ban 1.9.0, env new_scan). Khong Arduino, khong board, khong nav.
// May trang thai duyet cac diem + huong dung do AGV Map sinh (config_scan.h). Moi tick scanStep() tra MOT hanh dong;
// scan.cpp thuc hien hanh dong bang nav (GOTO / TURN) roi bao ket qua bang scanActResult().
//   NEXT_POINT -> (da o diem? bo qua) GOTO -> GOTO_WAIT(nav DONE) -> NEXT_HEAD -> TURN -> TURN_WAIT(nav DONE)
//   -> SETTLE (dung yen >= settleMs) -> DUNG ($EVT SCAN_DUNG) -> DWELL (dwellMs) -> DI ($EVT SCAN_DI) -> NEXT_HEAD ...
//   Het huong -> diem ke; het diem -> vong ke; het vong -> DONE.
// PAUSE (nav PAUSE khi dang cho GOTO / TURN, hoac mat link luc dung): chi chay tiep bang scanGo(). STOP / lenh nav ngoai -> ABORT.
// Test: test/test_scan.
#pragma once
#include <math.h>
#include <stdint.h>

struct ScanPointCfg {
    int16_t x_mm, y_mm;      // TAM o (GOTO di toi tam o chua diem)
    uint8_t nh;              // so huong dung (0 = chi toi diem, vd diem ve)
    int16_t h_deg[4];        // huong tuyet doi tren ban do, do nguyen (-180, 180]; + = nguoc chieu kim dong ho
};

struct ScanCfgView {
    const ScanPointCfg* pts;
    int n;                   // so diem (ke ca diem ve)
    int rounds;
    uint32_t dwellMs;
    uint32_t settleMs;
    int arriveMm;            // cach tam diem < gia tri nay thi khong GOTO
    int turnMinMrad;         // lech huong < gia tri nay thi khong TURN
};

enum class ScanSt : uint8_t { OFF, NEXT_POINT, GOTO_WAIT, NEXT_HEAD, TURN_WAIT, SETTLE, DWELL, PAUSED };
enum class ScanNav : uint8_t { RUN, DONE, PAUSE, IDLE };      // trang thai nav thu gon (READY / FAULT / IDLE -> IDLE)
enum class ScanAct : uint8_t { NONE, GOTO, TURN, DUNG, DI, SKIP_PT, SKIP_HD, PAUSED, DONE, ABORT };

struct ScanCore {
    ScanSt st = ScanSt::OFF;
    ScanSt resume = ScanSt::OFF;
    int round = 1;           // 1-based
    int pt = 0;              // 0-based
    int hd = 0;
    uint32_t tMark = 0;
    bool navUsed = false;    // da ra lenh nav thanh cong: nav ve IDLE tu do = co nguoi STOP -> ABORT
    ScanAct pend = ScanAct::NONE;   // hanh dong vua phat, doi scanActResult()
};

struct ScanIn {
    uint32_t now;
    ScanNav nav;
    bool still;
    bool linkOk;
    int32_t x_mm, y_mm, th_mrad;
};

struct ScanOut {
    ScanAct act = ScanAct::NONE;
    int32_t x = 0, y = 0;    // GOTO
    int32_t mrad = 0;        // TURN (tuong doi)
    int vong = 0, diem = 0, huong = 0;
    bool closeDwell = false; // PAUSED giua luc DUNG..DI: phat them SCAN_DI
};

// 0 = duoc; 1 = STATE (dang quet / nav khong IDLE-DONE / mat link / cau hinh rong); 2 = NOLOC (chua co pose)
inline int scanCanStart(const ScanCore& c, ScanNav nav, bool locOk, bool linkOk, bool cfgOk) {
    if (c.st != ScanSt::OFF || !cfgOk || !linkOk || (nav != ScanNav::IDLE && nav != ScanNav::DONE)) return 1;
    return locOk ? 0 : 2;
}

inline void scanBegin(ScanCore& c) {
    c = ScanCore{};
    c.st = ScanSt::NEXT_POINT;
}

inline int32_t scanRelMrad(int hDeg, int32_t thMrad) {
    long rel = lround(hDeg * 17.453292519943295) - thMrad;
    while (rel > 3142) rel -= 6283;
    while (rel < -3141) rel += 6283;
    return (int32_t)rel;
}

inline bool scanWaiting(ScanSt s) { return s == ScanSt::GOTO_WAIT || s == ScanSt::TURN_WAIT; }

// Dua ve PAUSED; tra true neu dang o DWELL (can phat SCAN_DI).
inline bool scanEnterPause(ScanCore& c) {
    const bool dwell = c.st == ScanSt::DWELL;
    c.resume = (c.st == ScanSt::SETTLE || c.st == ScanSt::DWELL) ? ScanSt::SETTLE : c.st;
    c.st = ScanSt::PAUSED;
    return dwell;
}

inline ScanOut scanStep(ScanCore& c, const ScanCfgView& g, const ScanIn& in) {
    ScanOut o;
    if (c.st == ScanSt::OFF || c.st == ScanSt::PAUSED) return o;
    if (c.navUsed && in.nav == ScanNav::IDLE) { c.st = ScanSt::OFF; o.act = ScanAct::ABORT; return o; }
    if (scanWaiting(c.st) && in.nav == ScanNav::PAUSE) {
        scanEnterPause(c);
        o.act = ScanAct::PAUSED;
        return o;
    }
    if (!scanWaiting(c.st) && !in.linkOk) {
        o.closeDwell = scanEnterPause(c);
        o.act = ScanAct::PAUSED;
        return o;
    }
    switch (c.st) {
        case ScanSt::NEXT_POINT: {
            if (c.pt >= g.n) {
                c.round++;
                c.pt = 0;
                if (c.round > g.rounds) { c.st = ScanSt::OFF; o.act = ScanAct::DONE; return o; }
            }
            const ScanPointCfg& p = g.pts[c.pt];
            const long dx = in.x_mm - p.x_mm, dy = in.y_mm - p.y_mm;
            if (dx * dx + dy * dy <= (long)g.arriveMm * g.arriveMm) { c.hd = 0; c.st = ScanSt::NEXT_HEAD; return o; }
            o.act = ScanAct::GOTO;
            o.x = p.x_mm;
            o.y = p.y_mm;
            o.vong = c.round;
            o.diem = c.pt;
            c.pend = ScanAct::GOTO;
            return o;
        }
        case ScanSt::GOTO_WAIT:
            if (in.nav == ScanNav::DONE) { c.hd = 0; c.st = ScanSt::NEXT_HEAD; }
            return o;
        case ScanSt::NEXT_HEAD: {
            const ScanPointCfg& p = g.pts[c.pt];
            if (c.hd >= p.nh) { c.pt++; c.st = ScanSt::NEXT_POINT; return o; }
            const int32_t rel = scanRelMrad(p.h_deg[c.hd], in.th_mrad);
            if (rel > -g.turnMinMrad && rel < g.turnMinMrad) { c.st = ScanSt::SETTLE; c.tMark = in.now; return o; }
            o.act = ScanAct::TURN;
            o.mrad = rel;
            o.vong = c.round;
            o.diem = c.pt;
            o.huong = p.h_deg[c.hd];
            c.pend = ScanAct::TURN;
            return o;
        }
        case ScanSt::TURN_WAIT:
            if (in.nav == ScanNav::DONE) { c.st = ScanSt::SETTLE; c.tMark = in.now; }
            return o;
        case ScanSt::SETTLE:
            if (!in.still) { c.tMark = in.now; return o; }
            if ((uint32_t)(in.now - c.tMark) >= g.settleMs) {
                o.act = ScanAct::DUNG;
                o.vong = c.round;
                o.diem = c.pt;
                o.huong = g.pts[c.pt].h_deg[c.hd];
                c.st = ScanSt::DWELL;
                c.tMark = in.now;
            }
            return o;
        case ScanSt::DWELL:
            if ((uint32_t)(in.now - c.tMark) >= g.dwellMs) {
                o.act = ScanAct::DI;
                o.vong = c.round;
                o.diem = c.pt;
                o.huong = g.pts[c.pt].h_deg[c.hd];
                c.hd++;
                c.st = ScanSt::NEXT_HEAD;
            }
            return o;
        default:
            return o;
    }
}

// scan.cpp bao ket qua cua hanh dong GOTO / TURN vua thuc hien (ok = nav nhan lenh).
// Hong: GOTO -> bo ca diem (SKIP_PT), TURN -> bo huong do (SKIP_HD); tra ve hanh dong de phat $EVT.
inline ScanAct scanActResult(ScanCore& c, bool ok) {
    const ScanAct a = c.pend;
    c.pend = ScanAct::NONE;
    if (a == ScanAct::GOTO) {
        if (ok) { c.st = ScanSt::GOTO_WAIT; c.navUsed = true; return ScanAct::NONE; }
        c.pt++;
        c.st = ScanSt::NEXT_POINT;
        return ScanAct::SKIP_PT;
    }
    if (a == ScanAct::TURN) {
        if (ok) { c.st = ScanSt::TURN_WAIT; c.navUsed = true; return ScanAct::NONE; }
        c.hd++;
        c.st = ScanSt::NEXT_HEAD;
        return ScanAct::SKIP_HD;
    }
    return ScanAct::NONE;
}

// SCAN PAUSE / lenh nguoi dung: true neu da vao PAUSED (can navPause neu nav dang RUN; closeDwell -> phat SCAN_DI).
inline bool scanPause(ScanCore& c, bool& closeDwell) {
    closeDwell = false;
    if (c.st == ScanSt::OFF || c.st == ScanSt::PAUSED) return false;
    closeDwell = scanEnterPause(c);
    return true;
}

// SCAN GO: chi tu PAUSED. Tra true neu cho chay tiep; `needNavGo` = phai navGo() de nav tiep tuc (GOTO / TURN dang do).
inline bool scanGoNeedsNav(const ScanCore& c) { return c.st == ScanSt::PAUSED && scanWaiting(c.resume); }
inline bool scanGo(ScanCore& c, uint32_t now) {
    if (c.st != ScanSt::PAUSED) return false;
    c.st = c.resume;
    if (c.st == ScanSt::SETTLE) c.tMark = now;
    return true;
}

inline void scanStop(ScanCore& c) { c = ScanCore{}; }
