// follow_core.h - phan THUAN cua follower bam duong (PLAN_AGV_NEW.md 2.3, ban 5.13). Khong Arduino, khong board ->
// test tren PC (test/test_follower). Don vi: mm, rad, ms, mm/s, rad/s. Dich luon la TAM O cua path[idx].
//
// 1 chang = QUAY tai cho toi huong dich (neu lech > nguong) -> dung han -> DI THANG -> dung han -> node ke.
//   - Cac o lien tiep thang hang duoc gop: dich la o cuoi cua doan thang (khong dung o tung o).
//   - Quay: profile accProfileV theo cung con lai, ket thuc theo huong cua pose (da hop nhat gyro / encoder).
//     Truoc khi quay kiem tra mapTurnWhy() (cach tuong / vat can >= MAP_TURN_CLEAR_MM) -> khong duoc thi BLOCKED.
//   - Di thang: v theo profile quang con lai (hinh chieu len huong xe); w = K_HEAD x goc toi dich, |w| gioi han de
//     chenh toc do 2 banh <= MOVE_KC_MAX_FRAC x v; cach dich < FOLLOW_NEAR_MM thi w = 0.
//     Lech huong > ROTATE_THRESH_RAD (vd sau khi POSE sua pose) -> dung, quay lai.
//   - Dich cuoi: sai > REACH_TOL_M -> thu lai (<= FOLLOW_RETRY_MAX lan).
// Kiem tra bien ban do moi tick (safetyMapBoundsOk) do nav.cpp lam, khong nam o day.
#pragma once
#include <math.h>
#include <stdint.h>
#include "config.h"
#include "grid.h"
#include "map_bounds.h"
#include "accel_core.h"
#include "move_core.h"
#include "odom_core.h"
#include "pathfinder.h"

enum class FPhase : uint8_t { IDLE, AIM, ROTATE, SETTLE, DRIVE, DWELL, DONE, BLOCKED };
enum class FEvent : uint8_t { NONE, NODE, DONE, TURN_BLOCKED };

inline const char* followPhaseName(FPhase p) {
    switch (p) {
        case FPhase::IDLE:    return "IDLE";
        case FPhase::AIM:     return "AIM";
        case FPhase::ROTATE:  return "ROTATE";
        case FPhase::SETTLE:  return "SETTLE";
        case FPhase::DRIVE:   return "DRIVE";
        case FPhase::DWELL:   return "DWELL";
        case FPhase::DONE:    return "DONE";
        case FPhase::BLOCKED: return "BLOCKED";
    }
    return "?";
}

struct FollowCfg {
    float vMax = V_MAX_M_S * 1000.0f;     // mm/s tam xe khi di thang
    float vTurn = V_MAX_M_S * 1000.0f;    // mm/s BANH khi quay tai cho
    float wMax = W_MAX_RAD_S;
    float baseMm = 157.0f;                // mac dinh CHI cho test PC; follower.cpp luon ghi de = WHEEL_BASE_MM (board)
    uint32_t dwellMs = FOLLOW_TURN_DWELL_MS;
    // Ban 1.3.0 (hang muc B3): doc tang / giam toc RIENG, sua duoc luc chay bang lenh `acc` / `dec`.
    // Mac dinh = MOVE_ACC_MM_S2 cho ca hai -> KHONG doi hanh vi so voi ban 1.2.0 (test_follower giu nguyen).
    float accMmS2 = MOVE_ACC_MM_S2;
    float decMmS2 = MOVE_ACC_MM_S2;
};

struct FollowCore {
    FPhase ph = FPhase::IDLE;
    int idx = 0;                // node dich hien tai
    float vPrev = 0;            // toc do profile tick truoc
    uint32_t tPh = 0;           // moc thoi gian cua pha SETTLE / DWELL
    bool arriving = false;      // SETTLE sau khi toi dich (true) hay sau khi quay / dung giua chung (false)
    bool rotated = false;       // chang nay da quay 1 lan -> lan AIM ke dung nguong rong ROTATE_THRESH_RAD
    float thTgt = 0;            // huong dich khi ROTATE
    int rotDir = 0;
    int retry = 0;
    float lastErrMm = 0;        // sai so toi tam o cua node vua toi
    float driveMm = 0;          // do dai doan di thang dang chay (dat luc vao pha DRIVE) -> han pha
    const char* why = nullptr;  // ly do BLOCKED
};

struct FollowOut {
    float v = 0, w = 0;         // mm/s, rad/s (duong = nguoc chieu kim dong ho)
    FEvent ev = FEvent::NONE;
    int node = -1;              // chi so node vua toi (ev = NODE / DONE)
};

inline void followStart(FollowCore& c, int startIdx) {
    c = FollowCore{};
    c.idx = startIdx;
    c.ph = FPhase::AIM;
}

inline void followStop(FollowCore& c) { c.ph = FPhase::IDLE; c.vPrev = 0; }

// Tiep tuc sau PAUSE: nham lai tu pose hien tai (giu idx).
inline void followResume(FollowCore& c) {
    c.ph = FPhase::AIM;
    c.vPrev = 0;
    c.rotated = false;
    c.arriving = false;
    c.why = nullptr;
}

// Gop cac o thang hang: tra ve chi so o cuoi cua doan thang bat dau tai idx (can idx >= 1).
inline int followRunEnd(const Node* path, int len, int idx) {
    if (idx < 1) return idx;
    int dx = path[idx].x - path[idx - 1].x, dy = path[idx].y - path[idx - 1].y;
    if (dx == 0 && dy == 0) return idx;
    while (idx + 1 < len && path[idx + 1].x - path[idx].x == dx && path[idx + 1].y - path[idx].y == dy) idx++;
    return idx;
}

// Han 1 pha (nav.cpp -> PAUSE TIMEOUT). Chi pha DRIVE dai theo doan duong; pha khac giu NAV_PHASE_MAX_MS.
inline uint32_t followPhaseLimitMs(FPhase ph, float driveMm, float vMmS) {
    if (ph != FPhase::DRIVE || !(vMmS > 0.0f) || !(driveMm > 0.0f)) return NAV_PHASE_MAX_MS;
    const float ms = NAV_DRIVE_K * driveMm / vMmS * 1000.0f + (float)NAV_DRIVE_EXTRA_MS;
    if (ms <= (float)NAV_PHASE_MAX_MS) return NAV_PHASE_MAX_MS;
    return ms >= (float)NAV_DRIVE_MAX_MS ? NAV_DRIVE_MAX_MS : (uint32_t)ms;
}

// Mot tick quay tai cho (dung chung: pha ROTATE o duoi va lenh TURN - turn_core.h). er = goc CON LAI [rad].
inline bool followRotateReached(float er, int dir, const FollowCfg& cfg) {
    return fabsf(er) * cfg.baseMm / 2.0f <= MOVE_TOL_MM || er * dir <= 0;      // toi huong hoac da vuot
}

inline float followRotateW(float& vPrev, float er, int dir, float dt, const FollowCfg& cfg) {
    const float arc = fabsf(er) * cfg.baseMm / 2.0f;
    vPrev = accProfileV(vPrev, dt, cfg.vTurn, arc, cfg.accMmS2, cfg.decMmS2);
    float w = dir * vPrev * 2.0f / cfg.baseMm;
    if (w > cfg.wMax) w = cfg.wMax;
    if (w < -cfg.wMax) w = -cfg.wMax;
    return w;
}

inline FollowOut followStep(FollowCore& c, float x, float y, float th, const Node* path, int len, uint32_t now, float dt,
                            const FollowCfg& cfg) {
    FollowOut o;
    if (c.ph == FPhase::IDLE || c.ph == FPhase::DONE || c.ph == FPhase::BLOCKED) return o;
    if (c.idx >= len || len <= 0) { c.ph = FPhase::DONE; o.ev = FEvent::DONE; o.node = len - 1; return o; }

    long txl, tyl;
    gridCenterMm(path[c.idx].x, path[c.idx].y, txl, tyl);
    float dx = (float)txl - x, dy = (float)tyl - y;
    float dist = sqrtf(dx * dx + dy * dy);
    float bearing = atan2f(dy, dx);
    float e = dist > 1.0f ? odomWrap(bearing - th) : 0.0f;

    switch (c.ph) {
        case FPhase::AIM: {
            if (!c.rotated && !c.arriving) c.idx = followRunEnd(path, len, c.idx);
            gridCenterMm(path[c.idx].x, path[c.idx].y, txl, tyl);
            dx = (float)txl - x; dy = (float)tyl - y;
            dist = sqrtf(dx * dx + dy * dy);
            bearing = atan2f(dy, dx);
            e = dist > 1.0f ? odomWrap(bearing - th) : 0.0f;
            if (dist <= REACH_TOL_M * 1000.0f) {          // da o dich
                c.arriving = true;
                c.tPh = now - MOVE_SETTLE_MS;             // khong can cho dung han
                c.ph = FPhase::SETTLE;
                break;
            }
            float tol = c.rotated ? ROTATE_THRESH_RAD : FOLLOW_AIM_TOL_RAD;
            if (fabsf(e) > tol) {
                const char* why = mapTurnWhy(x, y);
                if (why) { c.why = why; c.ph = FPhase::BLOCKED; o.ev = FEvent::TURN_BLOCKED; break; }
                c.thTgt = bearing;
                c.rotDir = e > 0 ? 1 : -1;
                c.vPrev = 0;
                c.ph = FPhase::ROTATE;
            } else {
                c.vPrev = 0;
                c.driveMm = dist;
                c.ph = FPhase::DRIVE;
            }
            break;
        }
        case FPhase::ROTATE: {
            float er = odomWrap(c.thTgt - th);
            if (followRotateReached(er, c.rotDir, cfg)) {
                c.rotated = true;
                c.arriving = false;
                c.tPh = now;
                c.ph = FPhase::SETTLE;
                break;
            }
            o.w = followRotateW(c.vPrev, er, c.rotDir, dt, cfg);
            break;
        }
        case FPhase::DRIVE: {
            float rem = dist * cosf(e);                        // quang con lai theo huong xe
            if (rem <= MOVE_TOL_MM) {                          // toi (hoac da qua) dich
                c.arriving = true;
                c.tPh = now;
                c.ph = FPhase::SETTLE;
                break;
            }
            if (fabsf(e) > ROTATE_THRESH_RAD && dist > FOLLOW_NEAR_MM) {   // lech huong nhieu -> dung, quay lai
                c.rotated = false;
                c.arriving = false;
                c.tPh = now;
                c.ph = FPhase::SETTLE;
                break;
            }
            c.vPrev = accProfileV(c.vPrev, dt, cfg.vMax, rem, cfg.accMmS2, cfg.decMmS2);
            o.v = c.vPrev;
            if (dist > FOLLOW_NEAR_MM) {
                o.w = K_HEAD * e;
                float wLim = MOVE_KC_MAX_FRAC * o.v * 2.0f / cfg.baseMm;
                if (wLim > cfg.wMax) wLim = cfg.wMax;
                if (o.w > wLim) o.w = wLim;
                if (o.w < -wLim) o.w = -wLim;
            }
            break;
        }
        case FPhase::SETTLE: {
            if (now - c.tPh < MOVE_SETTLE_MS) break;
            if (!c.arriving) { c.ph = FPhase::AIM; break; }   // sau khi quay / dung giua chung: nham lai
            c.arriving = false;
            c.lastErrMm = dist;
            bool last = c.idx >= len - 1;
            if (last && dist > REACH_TOL_M * 1000.0f && c.retry < FOLLOW_RETRY_MAX) {
                c.retry++;
                c.rotated = false;
                c.ph = FPhase::AIM;
                break;
            }
            o.node = c.idx;
            if (last) { c.ph = FPhase::DONE; o.ev = FEvent::DONE; break; }
            o.ev = FEvent::NODE;
            c.idx++;
            c.retry = 0;
            c.rotated = false;
            // Node giua duong luon la node re (o thang hang da gop): dung them dwellMs neu bat.
            if (cfg.dwellMs > 0) { c.tPh = now; c.ph = FPhase::DWELL; }
            else c.ph = FPhase::AIM;
            break;
        }
        case FPhase::DWELL:
            if (now - c.tPh >= cfg.dwellMs) c.ph = FPhase::AIM;
            break;
        default:
            break;
    }
    return o;
}
