// move_core.h - phan THUAN cua di thang / quay tai cho (hwtest t06_move): chieu tung banh, profile, can bang.
// Khong phu thuoc bo, khong Arduino -> test tren PC (test/test_lr). Quy uoc: chi so L = banh TRAI, R = banh PHAI
// (nhu encRead / speedCtrlSetRpm / driveHardware); duong = banh quay tien.
#pragma once
#include <math.h>
#include "config.h"

constexpr float MOVE_PI = 3.14159265f;

// Chieu quay tung banh (+1 tien, -1 lui). fwd: x > 0 tien. turn: x > 0 = nguoc chieu kim dong ho (ROS) ->
// banh TRAI lui, banh PHAI tien.
inline void moveWheelSigns(bool turn, float x, int& sgnL, int& sgnR) {
    if (!turn) { sgnL = sgnR = x > 0 ? 1 : -1; }
    else { sgnL = x > 0 ? -1 : 1; sgnR = -sgnL; }
}

// Quang duong moi banh (mm, >= 0) cho lenh fwd <mm> / turn <do>.
inline float moveWheelDistMm(bool turn, float x, float baseMm) {
    return turn ? fabsf(x) * MOVE_PI / 180.0f * baseMm / 2.0f : fabsf(x);
}

// Goc xe theo encoder (do, duong = nguoc chieu kim dong ho): banh PHAI di nhieu hon banh TRAI -> duong.
inline float moveHeadingDeg(float dL_mm, float dR_mm, float baseMm) {
    return (dR_mm - dL_mm) / baseMm * 180.0f / MOVE_PI;
}

// Profile hinh thang theo quang duong con lai: v = min(vMax, vTruoc + A*dt, sqrt(2*A*rem)), san MOVE_V_MIN_MM_S.
inline float moveProfileV(float vPrev, float dt, float vMax, float remMm) {
    float v = vPrev + MOVE_ACC_MM_S2 * dt;
    float vBrake = sqrtf(2.0f * MOVE_ACC_MM_S2 * (remMm > 0 ? remMm : 0));
    if (v > vMax) v = vMax;
    if (v > vBrake) v = vBrake;
    if (v < MOVE_V_MIN_MM_S) v = MOVE_V_MIN_MM_S;
    return v;
}

// Setpoint RPM 2 banh: toc do v (mm/s) + can bang quang duong (pL, pR = tien do theo chieu lenh, mm):
// banh di truoc cham lai, banh di sau nhanh len (<= MOVE_KC_MAX_FRAC * v). mmPerRev = chu vi banh; capRpm = tran.
inline void moveWheelRpm(float v, float pL, float pR, int sgnL, int sgnR, float mmPerRev, float capRpm,
                         float& rpmL, float& rpmR) {
    float lim = MOVE_KC_MAX_FRAC * v;
    float corr = MOVE_KC * (pL - pR);
    if (corr > lim) corr = lim;
    if (corr < -lim) corr = -lim;
    rpmL = sgnL * (v - corr) / mmPerRev * 60.0f;
    rpmR = sgnR * (v + corr) / mmPerRev * 60.0f;
    if (rpmL > capRpm) rpmL = capRpm;
    if (rpmL < -capRpm) rpmL = -capRpm;
    if (rpmR > capRpm) rpmR = capRpm;
    if (rpmR < -capRpm) rpmR = -capRpm;
}
