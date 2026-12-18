// odom_core.h - phan THUAN cua odometry vi sai (PLAN_AGV_NEW.md 2.3). Khong phu thuoc bo -> test tren PC (test_odom).
// Quy uoc ROS: x toi truoc, y sang trai, theta duong nguoc chieu kim dong ho, (-pi, pi]. Don vi mm, rad.
#pragma once
#include <math.h>

struct OdomState {
    float x_mm = 0, y_mm = 0, th_rad = 0;
};

inline float odomWrap(float a) {
    const float PI_ = 3.14159265f;
    while (a > PI_) a -= 2.0f * PI_;
    while (a <= -PI_) a += 2.0f * PI_;
    return a;
}

// 1 buoc: dL / dR = quang duong banh TRAI / PHAI (mm, tien +). Goc: encoder dth = (dR - dL) / B; neu gyro hop le
// thi tron dth = w * dth_gyro + (1 - w) * dth_enc (w = 1: chi gyro, 0: chi encoder). Tich phan diem giua.
inline void odomStep(OdomState& s, float dL_mm, float dR_mm, float baseMm, bool gyroValid, float dthGyro_rad,
                     float wGyro) {
    float dthEnc = (dR_mm - dL_mm) / baseMm;
    float dth = gyroValid ? wGyro * dthGyro_rad + (1.0f - wGyro) * dthEnc : dthEnc;
    float d = 0.5f * (dL_mm + dR_mm);
    float mid = s.th_rad + 0.5f * dth;
    s.x_mm += d * cosf(mid);
    s.y_mm += d * sinf(mid);
    s.th_rad = odomWrap(s.th_rad + dth);
}

// ---------- Kiem tra hop le so lieu vao (2026-11-13) ----------
// So count toi da hop ly trong 1 tick: factor x toc do toi da cua motor. Vd 160 rpm, CPR 2036, 20 ms, x3 -> 326.
inline int32_t odomMaxCounts(float maxRpm, float cpr, float dt, float factor) {
    return (int32_t)(factor * maxRpm / 60.0f * cpr * dt) + 1;
}
inline bool odomCountsOk(int32_t dCnt, int32_t maxCounts) { return dCnt <= maxCounts && dCnt >= -maxCounts; }
// dt hop le: 0 < dt <= factor x chu ky danh dinh.
inline bool odomDtOk(float dt, float nominal, float factor) { return dt > 0.0f && dt <= factor * nominal; }
