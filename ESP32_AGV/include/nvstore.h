// nvstore.h - luu cau hinh hieu chuan vao NVS (Flash) de giu sau khi khoi dong lai (FINALFIX, 2026-11-28).
// MOT namespace duy nhat "agv". CHI 6 muc, deu la THAM SO HIEU CHUAN go tay:
//   "nofix"  ExpectBlob  - cau hinh bo dem diem ky vong (T_cho, N, danh sach diem)   - muc 1
//   "nforg"  2 x int32   - goc luoi (x_min, y_min mm) luc luu "nofix" (1.7.0); lech goc -> bo cau hinh
//   "vcal"   VcalBlob    - bang hieu chuan VBAT_CAL (raw <-> mV cuc pin)             - muc 2
//   "wbase"  float       - tam xe WHEEL_BASE_MM sua luc chay                          - muc 3
//   "gkcw"   float       - he so thang gyro rieng cho chieu kim dong ho                - muc 3
//   "tofbu"  int32       - bu khoang cach ToF (TOF_OFFSET_MM) sua luc chay   - ban 1.2.0, hang muc A
//   "vmax"   int32       - V_XE_MAX: toc do toi da that cua xe [mm/s]        - ban 1.2.0, hang muc C
//   "acc"    int32       - gia toc dat duoc [mm/s2]                          - ban 1.3.0, hang muc B3
//   "dec"    int32       - giam toc dat duoc [mm/s2]                         - ban 1.3.0, hang muc B3
// CHI 8 muc (6 cho den ban 1.2.0).
// KHONG luu: bo dem V (het khi khoi dong lai - co y), nguong an toan, tran toc do, mau coi.
// Ghi Flash CHI khi nguoi dung go lenh doi gia tri (khong ghi dinh ky, khong ghi trong vong dieu khien).
// Doc hong / chua co -> cac ham nvsLoad* tra false, nguoi goi dung mac dinh cua board / config.
#pragma once
#include <stdint.h>
#include "batt_core.h"
#include "expect_core.h"

void nvsInit();      // goi 1 lan trong setup() (sau linkInit de in duoc loi); khong chan
bool nvsOk();        // false = khong mo duoc namespace -> moi lenh doi gia tri chi co tac dung trong RAM

bool nvsLoadExpect(ExpectCfg& c);
bool nvsSaveExpect(const ExpectCfg& c);

bool nvsLoadVcal(BattCal& c);
bool nvsSaveVcal(const BattCal& c);
bool nvsClearVcal();              // xoa -> ve bang VBAT_CAL_* cua board_*.h

bool nvsLoadWheelBase(float& mm);
bool nvsSaveWheelBase(float mm);
bool nvsClearWheelBase();         // xoa -> ve WHEEL_BASE_MM cua board_*.h

bool nvsLoadGyroCw(float& k);
bool nvsSaveGyroCw(float k);
bool nvsClearGyroCw();            // xoa -> ve GYRO_CW_CORR_DEF (1,000 = trung tinh)

bool nvsLoadTofBu(int& mm);
bool nvsSaveTofBu(int mm);
bool nvsClearTofBu();             // xoa -> ve TOF_OFFSET_MM cua board_*.h

bool nvsLoadVmax(int& mmS);
bool nvsSaveVmax(int mmS);
bool nvsClearVmax();              // xoa -> ve V_XE_MAX_MM_S cua config.h

bool nvsLoadAcc(int& mmS2);
bool nvsSaveAcc(int mmS2);
bool nvsClearAcc();               // xoa -> ve ACC_DEF_MM_S2 (= MOVE_ACC_MM_S2) cua config.h

bool nvsLoadDec(int& mmS2);
bool nvsSaveDec(int mmS2);
bool nvsClearDec();               // xoa -> ve DEC_DEF_MM_S2 (= MOVE_ACC_MM_S2) cua config.h

// Ban 1.3.0 hang muc C: nguong bao pin 1S (lenh `vbat thr <low> <crit>`). Hai so di CUNG NHAU trong
// mot blob - luu rieng thi co the nap duoc nguong nay ma mat nguong kia, ra bo nguong khong hop le.
bool nvsLoadVbatThr(int& lowMv, int& critMv);   // false = chua co / hong / pham battThrOk()
bool nvsSaveVbatThr(int lowMv, int critMv);
bool nvsClearVbatThr();           // xoa -> ve BATT_WARN_MV / BATT_CRIT_MV cua config.h
