// expect_core.h - LOI bo dem "diem ky vong thay the" (luat R.P.V; FINALFIX muc 1, nguoi dung chot 2026-11-28).
// THUAN C++ (khong Arduino, khong board) -> test tren PC (test/test_expect). Don vi: ms, chi so o luoi.
//
// Luat (V = bo dem < N):
//   - Xe KET THUC MOT CHANG tai o nam trong danh sach diem ky vong -> vao trang thai CHO.
//     T_cho duoc tinh TU LUC du dieu kien dung yen cua cong POSE (StillWin::still()) - khong tinh tu luc toi o,
//     vi xe con phanh / dao vai tram ms sau khi bao toi node.
//   - Trong luc cho, co POSE duoc AP DUNG (SET / BLEND) -> bo dem = 0, thoi cho, di tiep NGAY.
//   - Het T_cho ma khong co -> bo dem + 1, van di tiep (KHONG dung xe o day).
//   - Truoc khi bat dau CHANG MOI: bo dem >= N -> nguoi goi (nav.cpp) navPause("NOFIX") + coi 1 tieng.
//   - O KHONG nam trong danh sach: khong xet (expectHas() = false -> khong goi expectArrive()).
//   - POSE duoc ap dung o BAT KY trang thai nao (ke ca PAUSE / READY) -> bo dem = 0 (expectOnFix()).
// Bo dem KHONG luu NVS (het khi khoi dong lai); CAU HINH (T_cho, N, danh sach diem) thi luu - xem nofix.h.
// KHONG co duong tat han luat: expectDelPt() tu choi xoa diem CUOI CUNG (nPts luon >= 1).
#pragma once
#include <stdint.h>
#include "config.h"

struct ExpectPt {
    int8_t i = 0, j = 0;
};

// Cau hinh (luu NVS). Co ham tao tuong minh: core Arduino-ESP32 bien dich o gnu++11 nen kieu co so
// khoi tao mac dinh khong con la aggregate (cung ly do nhu BattCal trong batt_core.h).
struct ExpectCfg {
    uint32_t waitMs;
    uint8_t n;
    uint8_t nPts;
    ExpectPt pt[NOFIX_PTS_MAX];

    ExpectCfg() : waitMs(NOFIX_WAIT_MS_DEF), n((uint8_t)NOFIX_N_DEF), nPts(1) {
        pt[0].i = (int8_t)NOFIX_PT_I_DEF;
        pt[0].j = (int8_t)NOFIX_PT_J_DEF;
    }
};

inline bool expectWaitOk(long ms) { return ms >= (long)NOFIX_WAIT_MS_MIN && ms <= (long)NOFIX_WAIT_MS_MAX; }
inline bool expectNOk(long n) { return n >= NOFIX_N_MIN && n <= NOFIX_N_MAX; }
// Chi so o phai nam trong mang MAX_GRID x MAX_GRID (khong bat buoc la o dung duoc: nguoi dung co the
// khai bao truoc mot diem cho ban do mo rong ve sau; o khong bao gio toi thi chi la diem khong dung).
inline bool expectPtOk(long i, long j) { return i >= 0 && i < MAX_GRID && j >= 0 && j < MAX_GRID; }

inline bool expectCfgValid(const ExpectCfg& c) {
    if (!expectWaitOk((long)c.waitMs) || !expectNOk(c.n)) return false;
    if (c.nPts < 1 || c.nPts > NOFIX_PTS_MAX) return false;
    for (int k = 0; k < c.nPts; k++)
        if (!expectPtOk(c.pt[k].i, c.pt[k].j)) return false;
    return true;
}

inline int expectFind(const ExpectCfg& c, int i, int j) {
    for (int k = 0; k < c.nPts; k++)
        if (c.pt[k].i == i && c.pt[k].j == j) return k;
    return -1;
}

inline bool expectHas(const ExpectCfg& c, int i, int j) { return expectFind(c, i, j) >= 0; }

// false = chi so la / da co / danh sach day.
inline bool expectAddPt(ExpectCfg& c, int i, int j) {
    if (!expectPtOk(i, j) || expectFind(c, i, j) >= 0 || c.nPts >= NOFIX_PTS_MAX) return false;
    c.pt[c.nPts].i = (int8_t)i;
    c.pt[c.nPts].j = (int8_t)j;
    c.nPts++;
    return true;
}

// false = khong co diem do, HOAC do la diem cuoi cung (khong duoc xoa het - luat khong co duong tat).
inline bool expectDelPt(ExpectCfg& c, int i, int j) {
    int k = expectFind(c, i, j);
    if (k < 0 || c.nPts <= 1) return false;
    for (int m = k; m + 1 < c.nPts; m++) c.pt[m] = c.pt[m + 1];
    c.nPts--;
    return true;
}

// ---------------------------------------------------------------- trang thai chay (khong luu NVS)
enum class ExpectRes : uint8_t {
    NONE,      // khong trong trang thai cho
    WAITING,   // dang cho (nguoi goi phai GIU chang: motor tat)
    CLEARED,   // vua co POSE duoc ap -> bo dem = 0, di tiep
    MISSED,    // het T_cho -> bo dem + 1, di tiep (nguoi goi kiem expectBlocked() truoc chang moi)
};

inline const char* expectResName(ExpectRes r) {
    switch (r) {
        case ExpectRes::NONE:    return "NONE";
        case ExpectRes::WAITING: return "WAITING";
        case ExpectRes::CLEARED: return "CLEARED";
        case ExpectRes::MISSED:  return "MISSED";
    }
    return "?";
}

struct ExpectState {
    uint8_t miss = 0;        // bo dem V
    bool waiting = false;    // dang cho tai diem ky vong
    bool armed = false;      // da du dieu kien dung yen -> da dat moc t0
    uint32_t t0 = 0;         // moc bat dau dem T_cho
    bool cleared = false;    // POSE duoc ap trong luc cho (de expectStep tra CLEARED dung 1 lan)
};

// Vao trang thai cho (goi khi chang ket thuc tai mot diem ky vong).
inline void expectArrive(ExpectState& s) {
    s.waiting = true;
    s.armed = false;
    s.cleared = false;
    s.t0 = 0;
}

// POSE duoc AP DUNG (SET / BLEND) - goi o MOI trang thai nav (RUN / PAUSE / READY / DONE).
inline void expectOnFix(ExpectState& s) {
    s.miss = 0;
    if (s.waiting) s.cleared = true;   // expectStep() se tra CLEARED o tick ke tiep
}

// Goi moi tick khi s.waiting. still = StillWin::still() cua cong POSE.
inline ExpectRes expectStep(ExpectState& s, const ExpectCfg& c, uint32_t now, bool still) {
    if (!s.waiting) return ExpectRes::NONE;
    if (s.cleared) {
        s.waiting = false;
        s.armed = false;
        s.cleared = false;
        return ExpectRes::CLEARED;
    }
    if (!s.armed) {
        if (!still) return ExpectRes::WAITING;   // chua dung yen -> CHUA bat dau dem T_cho
        s.armed = true;
        s.t0 = now;
    }
    if ((uint32_t)(now - s.t0) < c.waitMs) return ExpectRes::WAITING;
    s.waiting = false;
    s.armed = false;
    if (s.miss < 255) s.miss++;
    return ExpectRes::MISSED;
}

// Chan chang moi (nav.cpp -> navPause("NOFIX") + coi; navGo() -> NAK STATE).
inline bool expectBlocked(const ExpectState& s, const ExpectCfg& c) { return s.miss >= c.n; }

// Thoi cho ma KHONG dem (lenh STOP: xe ve IDLE, chang bi huy -> khong tinh la mot lan thieu POSE).
inline void expectCancel(ExpectState& s) {
    s.waiting = false;
    s.armed = false;
    s.cleared = false;
}

// ---------------------------------------------------------------- goi / mo goi de luu NVS
// Khoi byte co phien ban: doc lai khoi la / phien ban khac -> tra false, nguoi goi dung mac dinh.
constexpr uint8_t EXPECT_BLOB_VER = 1;

struct ExpectBlob {
    uint8_t ver;
    uint8_t n;
    uint8_t nPts;
    uint8_t pad;
    uint32_t waitMs;
    int8_t ij[2 * NOFIX_PTS_MAX];
};

inline void expectPack(const ExpectCfg& c, ExpectBlob& b) {
    b.ver = EXPECT_BLOB_VER;
    b.n = c.n;
    b.nPts = c.nPts;
    b.pad = 0;
    b.waitMs = c.waitMs;
    for (int k = 0; k < NOFIX_PTS_MAX; k++) {
        b.ij[2 * k] = k < c.nPts ? c.pt[k].i : 0;
        b.ij[2 * k + 1] = k < c.nPts ? c.pt[k].j : 0;
    }
}

inline bool expectUnpack(const ExpectBlob& b, ExpectCfg& c) {
    if (b.ver != EXPECT_BLOB_VER) return false;
    ExpectCfg t;
    t.waitMs = b.waitMs;
    t.n = b.n;
    t.nPts = b.nPts;
    if (t.nPts < 1 || t.nPts > NOFIX_PTS_MAX) return false;
    for (int k = 0; k < t.nPts; k++) {
        t.pt[k].i = b.ij[2 * k];
        t.pt[k].j = b.ij[2 * k + 1];
    }
    if (!expectCfgValid(t)) return false;
    c = t;
    return true;
}
