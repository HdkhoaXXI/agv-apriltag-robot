// vbatthr.h - NGUONG BAO PIN 1S SUA DUOC LUC CHAY + luu NVS (ban 1.3.0, hang muc C, 2026-11-28).
// Cung mau voi vmax.h / accel.h / wbase.h / gyrocw.h / tofbu.h.
//
// Mac dinh = BATT_WARN_MV (3400 tu 2026-11-28, truoc la 3500) / BATT_CRIT_MV (3300) cua config.h
// -> khong go lenh gi thi hanh vi dung nhu hang so bien dich. Tre tro BATT_HYST_MV 100 mV KHONG
// sua duoc bang lenh (nguoi dung chot).
//
// CO Y giong vmax / acc: vbatThrInit() CHI duoc goi o env release (t08_path) - noi da co nvsInit().
// Cac env thu khac khong goi nen luon dung nguong bien dich; day la cho AN TOAN HON, khong phai thieu sot.
//
// BANG VBAT_CAL (hieu chuan raw <-> mV, khoa NVS "vcal") LA VIEC KHAC HAN va KHONG bi ham nao o day
// cham vao: `vbat thr` chi doi NGUONG so sanh, `vbat cal` doi PHEP DO.
#pragma once
#include "batt_core.h"

const BattThr& vbatThr();     // nguong dang dung (battery.cpp truyen vao battStep moi lan doc ADC)
int vbatThrLowMv();           // = vbatThr().warnMv
int vbatThrCritMv();          // = vbatThr().critMv
bool vbatThrOverridden();     // true = dang dung so go tay / NVS, khong phai so cua config.h

void vbatThrInit();           // goi trong setup() SAU nvsInit()
bool vbatThrSet(int lowMv, int critMv);   // false = pham hang rao battThrOk() (KHONG doi gi)
void vbatThrReset();          // ve so cua config.h (chi RAM; nguoi goi xoa NVS rieng)
