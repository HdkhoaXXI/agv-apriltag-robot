// tof_thr_core.h - NGUONG ToF THEO VAN TOC (ban 1.2.0, hang muc D - nguoi dung duyet 2026-11-28).
// Lo THUAN C++, khong Arduino -> test tren PC (test_vmax).
//
// Truoc ban 1.2.0 ba nguong la hang so cung: dung 200 / nhac 250 / nha 250 mm. Chung duoc chon khi tran
// toc do la 200 mm/s. Go tran do (hang muc B + C) thi nguong cung tro nen SAI: duong dung xe ToF khong
// phat hien ngay, no phai cho TOF_MEDIAN_N mau lien tiep (de 1 mau nhieu khong dung xe), moi mau cach
// nhau TOF_PERIOD_MS -> tre toi TOF_MEDIAN_N x TOF_PERIOD_MS = 0,15 s. Trong 0,15 s do xe van di:
// o 200 mm/s la 30 mm, o 400 mm/s la 60 mm. Nguong phai CONG them quang duong di trong luc cho:
//
//      d_d = TOF_STOP_BASE_MM + v_dat x TOF_MEDIAN_N x T_ToF        (nguong DUNG)
//      d_c = d_r = d_d + TOF_HYST_MM                                 (nguong NHAC coi = nguong NHA chot)
//
// Kiem lai o 200 mm/s: 170 + 200 x 3 x 0,05 = 170 + 30 = 200 mm; nhac / nha = 250 mm -> DUNG BANG ba
// nguong cu. Nghia la ba so cu van dung, nhung chi dung o 200 mm/s; cong thuc nay la cach viet chung.
//
// v_dat (KHONG phai v do duoc): nguong phai san sang TRUOC khi xe kip nhanh len. v < 0 (dang lui) coi
// nhu 0 vi cam bien chi nhin phia truoc - lui khong duoc ha nguong xuong duoi phan nen.
#pragma once
#include <math.h>

#include "config.h"

// Tre phat hien [s] cua duong dung xe ToF = so mau trung vi x chu ky do.
inline float tofLatS() { return (float)TOF_MEDIAN_N * (float)TOF_PERIOD_MS / 1000.0f; }

// Quang duong xe di trong luc cho du mau [mm], >= 0.
inline int tofLatMm(float vCmdMmS) {
    if (!(vCmdMmS > 0)) return 0;
    return (int)lroundf(vCmdMmS * tofLatS());
}

// Van toc DAT do nguoi ra lenh chay khai bao. Chua khai bao / da tra lai -> dung V_XE_MAX (nguong xa nhat).
// Ban 1.5.0 sua loi: `vtest` khai bao roi KHONG tra lai nen sau `vtest air` nguong ket o v = 0 (dung 170 mm).
struct TofVCmd {
    bool have = false;
    float v = 0;
    void set(float mmS) { have = true; v = mmS; }
    void clear() { have = false; v = 0; }
    float get(float vXeMax) const { return have ? v : vXeMax; }
};

inline int tofStopMmAt(float vCmdMmS) { return TOF_STOP_BASE_MM + tofLatMm(vCmdMmS); }
inline int tofWarnMmAt(float vCmdMmS) { return tofStopMmAt(vCmdMmS) + TOF_HYST_MM; }
inline int tofResumeMmAt(float vCmdMmS) { return tofStopMmAt(vCmdMmS) + TOF_HYST_MM; }
