// speed_ctrl.h - vong toc do banh 20 ms (PLAN_AGV_NEW.md A8).
#pragma once
#include <stdint.h>

void speedCtrlInit();
// Tat dieu khien: dung motor 1 lan; tick van do RPM nhung KHONG dong toi motor (env thu tu lai duty tho).
void speedCtrlOff();
// Setpoint RPM tung banh (vong kin). Ca hai = 0 -> cau dao reset integral (A8).
void speedCtrlSetRpm(float rpmL, float rpmR);
// Ho vong % (-100..100, kep TEST_MAX_PCT) qua driveHardware; bo qua PID.
void speedCtrlSetOpenPct(float pctL, float pctR);
// Goi moi vong loop(); tu kiem tra chu ky 20 ms nhu maintestPID.cpp:225. true = vua chay 1 tick.
bool speedCtrlTick();
void speedCtrlSetGains(float kp, float ki, float kd);   // reset integral (R8)
void speedCtrlGetGains(float& kp, float& ki, float& kd);
// Lenh DAT hien tai la TIEN (ca hai banh > 0): setpoint RPM o vong kin, % o ho vong; OFF -> false (1.5.2).
bool speedCtrlCmdForward();
// Lenh DAT tung banh CO DAU (them 2026-12-20 cho bump_dir_core.h): rpm o vong kin, % o ho vong,
// 0 khi OFF. CHI DUNG DAU (hai che do khac don vi) - dung lam tri so dieu khien.
float speedCtrlCmdL();
float speedCtrlCmdR();
float speedCtrlRpmL();      // RPM da loc
float speedCtrlRpmR();
float speedCtrlPctL();      // % lenh ra driveHardware (sau kep)
float speedCtrlPctR();
float speedCtrlDtMs();      // dt tick vua roi [ms]
uint32_t speedCtrlRejects();   // so mau RPM vo ly da loai (|rpm| > 2 x BENCH_MAX_RPM)
