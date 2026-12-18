// pose_fix_core.h - cong chan nhay + tron khi nhan POSE tu Pi (AprilTag). PLAN_AGV_NEW.md muc 2.3 (ban 5.13).
// THUAN C++ (khong Arduino, khong board) -> test tren PC (test/test_posefix). Don vi: mm, rad, ms.
// Pose chi duoc GHI trong odometry.cpp: noi goi (nav.cpp) lay ket qua SET / BLEND roi goi odomApplyFix().
//
// Thu tu kiem tra (thiet ke nguoi dung duyet 2026-11-13):
//   1. Pham vi: x, y trong tuong +- POSE_FIX_RANGE_MM, |th| <= pi (+ 2 mrad lam tron)      -> RANGE
//   2. Dung yen: max |v|, |w| trong POSE_FIX_STILL_MS gan nhat duoi nguong (StillWin)       -> MOVING
//      (Pi chi gui khi xe gan dung yen; pose luc chup = pose hien tai -> khong can bu tre)
//   3. Chua tung nhan POSE (loc < 2) va xe KHONG RUN                                        -> SET (dat thang)
//   4. Lech <= POSE_FIX_GATE_MM va <= POSE_FIX_GATE_RAD                                     -> BLEND
//        vi tri += K_POS x lech, huong += K_TH x lech
//   5. Lech lon, xe KHONG RUN: POSE nay khop POSE lech lon lien truoc (PEND_MM / PEND_RAD)  -> SET; chua thi HOLD
//   6. Lech lon, xe dang RUN                                                                -> JUMP (tu choi);
//        POSE_FIX_JUMP_PAUSE_N lan lien tiep -> pauseReq (nav chuyen PAUSE, cho GO)
#pragma once
#include <math.h>
#include <stdint.h>
#include "config.h"

enum class FixKind : uint8_t { RANGE, MOVING, SET, BLEND, HOLD, JUMP };

inline const char* fixKindName(FixKind k) {
    switch (k) {
        case FixKind::RANGE:  return "RANGE";
        case FixKind::MOVING: return "MOVING";
        case FixKind::SET:    return "SET";
        case FixKind::BLEND:  return "BLEND";
        case FixKind::HOLD:   return "HOLD";
        case FixKind::JUMP:   return "JUMP";
    }
    return "?";
}

inline float fixWrap(float a) {
    const float PI_ = 3.14159265f;
    while (a > PI_) a -= 2.0f * PI_;
    while (a <= -PI_) a += 2.0f * PI_;
    return a;
}

// Cua so "dung yen": nap moi tick 20 ms; still() = du POSE_FIX_STILL_MS mau va moi mau duoi nguong.
struct StillWin {
    static constexpr int N = (int)(POSE_FIX_STILL_MS / CTRL_PERIOD_MS);
    int quiet = 0;   // so tick lien tiep duoi nguong (bao hoa o N)
    void push(float v_mm_s, float w_rad_s) {
        if (fabsf(v_mm_s) < POSE_FIX_STILL_V_MM_S && fabsf(w_rad_s) < POSE_FIX_STILL_W_RAD_S) {
            if (quiet < N) quiet++;
        } else quiet = 0;
    }
    bool still() const { return quiet >= N; }
};

struct PoseFixState {
    bool havePose = false;    // da tung ap dung 1 POSE (SET / BLEND) tu Pi
    bool havePend = false;    // co 1 POSE lech lon dang cho POSE thu 2 xac nhan
    float pendX = 0, pendY = 0, pendTh = 0;
    int jumpN = 0;            // so POSE lech lon lien tiep khi dang RUN
};

struct PoseFixOut {
    FixKind kind = FixKind::RANGE;
    float x = 0, y = 0, th = 0;       // pose moi (chi dung khi SET / BLEND)
    float dx = 0, dy = 0, dth = 0;    // POSE - odometry (mm, rad) - de ghi log
    bool pauseReq = false;
    bool apply() const { return kind == FixKind::SET || kind == FixKind::BLEND; }
};

inline bool poseFixInRange(float x, float y, float th) {
    return x >= MAP_X_MIN_MM - POSE_FIX_RANGE_MM && x <= MAP_X_MAX_MM + POSE_FIX_RANGE_MM &&
           y >= MAP_Y_MIN_MM - POSE_FIX_RANGE_MM && y <= MAP_Y_MAX_MM + POSE_FIX_RANGE_MM && fabsf(th) <= 3.1436f;
}

// (ox, oy, oth) = odometry hien tai; (mx, my, mth) = POSE do duoc. still = StillWin::still(); running = nav dang RUN.
inline PoseFixOut poseFixStep(PoseFixState& s, float ox, float oy, float oth, float mx, float my, float mth, bool still,
                              bool running) {
    PoseFixOut o;
    o.dx = mx - ox;
    o.dy = my - oy;
    o.dth = fixWrap(mth - oth);
    if (!poseFixInRange(mx, my, mth)) { o.kind = FixKind::RANGE; return o; }
    if (!still) { o.kind = FixKind::MOVING; return o; }
    mth = fixWrap(mth);
    float dist = sqrtf(o.dx * o.dx + o.dy * o.dy);
    bool small = dist <= POSE_FIX_GATE_MM && fabsf(o.dth) <= POSE_FIX_GATE_RAD;
    if (!s.havePose && !running) {                       // lan dau: xe co the da bi nhac di bat ky dau
        o.kind = FixKind::SET;
        o.x = mx; o.y = my; o.th = mth;
    } else if (small) {
        o.kind = FixKind::BLEND;
        o.x = ox + POSE_FIX_K_POS * o.dx;
        o.y = oy + POSE_FIX_K_POS * o.dy;
        o.th = fixWrap(oth + POSE_FIX_K_TH * o.dth);
    } else {
        float ex = mx - s.pendX, ey = my - s.pendY;
        bool agree = s.havePend && sqrtf(ex * ex + ey * ey) <= POSE_FIX_PEND_MM &&
                     fabsf(fixWrap(mth - s.pendTh)) <= POSE_FIX_PEND_RAD;
        s.pendX = mx; s.pendY = my; s.pendTh = mth;
        s.havePend = true;
        if (running) {
            o.kind = FixKind::JUMP;
            if (++s.jumpN >= POSE_FIX_JUMP_PAUSE_N) { o.pauseReq = true; s.jumpN = 0; }
            return o;
        }
        if (!agree) { o.kind = FixKind::HOLD; return o; }
        o.kind = FixKind::SET;
        o.x = mx; o.y = my; o.th = mth;
    }
    s.havePose = true;
    s.havePend = false;
    s.jumpN = 0;
    return o;
}
