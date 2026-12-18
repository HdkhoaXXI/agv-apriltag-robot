// vmax_core.h - lo THUAN C++ (test `test_vmax`) cua V_XE_MAX: hang rao + phep KEP.
//
// toc do toi da xe chay la 200 mm/s, dat gia tri hon khong tang toc them
//
// Nguoi dung duyet 2026-11-28: bo tran 200 mm/s va tran 40 % PWM ho vong, thay bang MOT so duy nhat
// V_XE_MAX - la toc do xe THAT SU chay duoc. Dat lenh cao hon no khong lam xe nhanh them, chi lam vong
// toc do bao hoa (tich phan dang len, PWM dinh 100 %) nen phai KEP, va kep thi phai BAO.
#pragma once
#include "config.h"

inline bool vmaxOk(long mmS) { return mmS >= VMAX_MIN_MM_S && mmS <= VMAX_MAX_MM_S; }

// Kep `want` ve `vmax`. true = da bi kep (nguoi goi in $LOG).
inline bool vmaxClampf(float want, float vmax, float& out) {
    out = want;
    if (!(want > vmax)) return false;
    out = vmax;
    return true;
}
