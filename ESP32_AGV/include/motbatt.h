// motbatt.h - canh bao PIN 3S (nhanh motor, do bang INA219). Them 2026-11-24 ban 5.23 (PHA B).
// Ghep lo thuan motbatt_core.h voi power.cpp (so do INA219), speed_ctrl.cpp (% PWM de biet xe co
// dang dung yen khong) va uart_link.cpp ($EVT). KHONG cham coi: coi van do battery.cpp lam trong tai.
// KHONG CHAN: mot3sInit / mot3sPoll khong co delay(), khong vong lap cho - goi mot3sPoll() moi vong loop().
//
// Duong DUNG XE nam o safety.cpp (mot3sEffLevel() == CRIT -> safetyStopNow(), why = "BAT3S").
// MAT INA219 -> muc ve OK: khong coi, khong dung xe, chi co ERR_INA cua safety.cpp.
#pragma once
#include <stdint.h>
#include "motbatt_core.h"

void mot3sInit();
// Goi MOI vong loop(). Tu quan sat % PWM (moi vong) va chi chay may trang thai khi INA219 co so do moi.
void mot3sPoll(uint32_t nowMs);

bool mot3sAvailable();          // bo co INA219 (= powerAvailable())
Bat3sLevel mot3sLevel();        // muc theo SO DO THAT
Bat3sLevel mot3sEffLevel();     // muc CO HIEU LUC cho coi + duong dung xe (tinh ca ep `mbt`)
bool mot3sHaveReading();        // dang co so do 3S dung duoc (INA219 khong mat ket noi)
int32_t mot3sMilliVolt();       // trung vi gan nhat [mV]; -1 = chua du mau / mat so do
bool mot3sForceActive();
Bat3sLevel mot3sForceLevel();

// Lenh go tay `mbt <none|low|crit>` (giong `bt` cua pin 1S): ep muc pin 3S de nghe mau coi that
// VA thu duong dung xe. KHONG sua mV do duoc, KHONG sinh $EVT gia, tu ve none sau BATT_FORCE_TTL_MS.
void mot3sCmdMbt(const char* arg, uint32_t nowMs);
// Lenh `mbt` khong tham so / `info`: in muc, trung vi, trang thai dung yen, nguong, bo loc.
void mot3sPrintInfo(uint32_t nowMs);
