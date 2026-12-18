// kinematics.h - xe vi sai: (v, w) <-> (rpmL, rpmR), kep theo V_XE_MAX (PLAN_AGV_NEW.md 2.2).
#pragma once
#include "board.h"
#include "config.h"

// Quang duong (mm) ung voi 1 "vong" cua vong toc do (= ENC_CPR count), theo so do san MM_PER_COUNT_*.
// Dung de doi mm/s <-> rpm cua speed_ctrl (rpm do bang ENC_CPR) -> toc do that dung bang toc do dat.
inline float wheelMmPerEncRev() {
    return 0.5f * (MM_PER_COUNT_L * ENC_CPR_L + MM_PER_COUNT_R * ENC_CPR_R);
}

// Tran RPM banh ung voi V_XE_MAX dang dung [mm/s]. Ban 1.2.0 (hang muc B + C, nguoi dung duyet
// 2026-11-28): le dinh toc do 12 % (setpoint 176 mm/s) DA BO - gio setpoint duoc dat thang bang
// V_XE_MAX, vi V_XE_MAX la toc do xe THAT SU chay duoc nen vong PI khong con cho de vot lo.
//
// toc do toi da xe chay la 200 mm/s, dat gia tri hon khong tang toc them
//
// Tham so vMaxMmS de header nay khong phu thuoc vmax.cpp (test tren PC dung duoc). Noi goi tren bo
// truyen vXeMaxMmS(); de trong thi lay so mac dinh V_XE_MAX_MM_S cua config.h.
inline float testMaxWheelRpm(float vMaxMmS = (float)V_XE_MAX_MM_S) {
    return vMaxMmS / wheelMmPerEncRev() * 60.0f;
}

// Tran RPM theo che do chay: BENCH -> BENCH_MAX_RPM; MAP -> testMaxWheelRpm(vMax); NONE -> 0 (khong chay motor).
inline float runMaxWheelRpm(float vMaxMmS = (float)V_XE_MAX_MM_S) {
    return RUN_MODE_ID == 1 ? BENCH_MAX_RPM : (RUN_MODE_ID == 2 ? testMaxWheelRpm(vMaxMmS) : 0.0f);
}

// (v, w) -> RPM 2 banh hien nam trong follower.cpp (followerTick). Khai bao bodyToWheelRpm / wheelRpmToBody khong co
// dinh nghia da bo (ra soat 2026-11-13, L2); lenh VEL sau nay (AUDIT TODO T2b) dung chung cong thuc cua follower.
