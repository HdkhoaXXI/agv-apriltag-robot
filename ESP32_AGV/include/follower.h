// follower.h - bam duong finalPath (path_plan.h): boc follow_core.h, doi (v, w) -> RPM 2 banh (PLAN_AGV_NEW.md 2.3).
// Logic thuan + test: follow_core.h / test_follower. Chi goi tu task loop.
#pragma once
#include <stdint.h>
#include "follow_core.h"

void followerStart(int startIdx);   // bat dau bam finalPath tu node startIdx (pathIdx = startIdx)
void followerResume();              // sau PAUSE: nham lai tu pose hien tai, giu pathIdx
void followerStop();
// Goi moi tick 20 ms khi dang RUN: doc odomPose(), tra RPM dat cho 2 banh (da kep theo V_XE_MAX).
// rpmL = rpmR = 0 -> noi goi dung motor (speedCtrlOff). Cap nhat pathIdx.
FollowOut followerTick(uint32_t nowMs, float dt, float& rpmL, float& rpmR);
// Ban 1.5.0 (lenh TURN): cau hinh quay dang dung (v, B, acc / dec) va doi (v, w) -> RPM 2 banh (da kep).
const FollowCfg& followerCfg();
void followerWheelRpm(float v_mm_s, float w_rad_s, float& rpmL, float& rpmR);
FPhase followerPhase();
uint32_t followerPhaseLimitMs();     // han cua pha dang chay (1.7.0: pha di thang theo do dai doan)
const char* followerWhy();          // ly do BLOCKED
float followerLastErrMm();          // sai so toi tam o cua node vua toi
// vMax [mm/s]: san MOVE_V_MIN_MM_S, kep tran ve V_XE_MAX dang dung (vmax.h) + in $LOG khi kep;
// dwell [ms] tai node re (0 = tat).
void followerSetSpeed(float vMaxMmS);
float followerSpeed();
void followerSetDwell(uint32_t ms);
uint32_t followerDwell();
