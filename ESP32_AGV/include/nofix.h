// nofix.h - bo dem "diem ky vong thay the" (luat R.P.V) ghep voi NVS, UART va coi (FINALFIX muc 1, 2026-11-28).
// Loi thuat toan THUAN o expect_core.h (test native: test/test_expect). File .cpp chi lo:
//   - nap / luu cau hinh vao NVS (nvstore.h),
//   - lenh go tay `nf` (xem / doi T_cho / doi N / them / bot / xem diem) + $LOG xac nhan,
//   - $EVT,<t>,NOFIX,<V>,<N> khi ghi nhan mot lan thieu POSE.
// nav.cpp goi: nofixHas() khi ket thuc chang, nofixArrive(), nofixWaiting(), nofixStep(), nofixOnFix(),
// nofixBlocked(), nofixCancel(). Coi 1 tieng do nav.cpp phat (nhu safety.cpp voi BUMP / TOF) - battery.cpp
// van la trong tai duy nhat cua buzzerSet().
#pragma once
#include <stdint.h>
#include "expect_core.h"

void nofixInit();                       // setup(), SAU nvsInit(): nap cau hinh tu NVS (hong -> mac dinh)
const ExpectCfg& nofixCfg();
uint8_t nofixMiss();                    // bo dem V hien tai
bool nofixHas(int i, int j);            // o (i, j) nam trong danh sach diem ky vong
bool nofixWaiting();
void nofixArrive();                     // chang vua ket thuc tai mot diem ky vong -> vao trang thai cho
ExpectRes nofixStep(uint32_t nowMs, bool still);   // goi moi tick khi nofixWaiting(); MISSED -> tu gui $EVT
void nofixOnFix();                      // POSE duoc ap dung (SET / BLEND) o bat ky trang thai nav nao
void nofixCancel();                     // STOP: thoi cho, KHONG dem
bool nofixBlocked();                    // V >= N -> chan chang moi / navGo()

void nofixPrint();                      // lenh `nf` khong tham so + dong trong `info`
void nofixCmd(const char* a1, const char* a2, const char* a3);   // lenh go tay `nf ...`
