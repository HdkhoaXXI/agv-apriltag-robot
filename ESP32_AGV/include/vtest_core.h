// vtest_core.h - phan THUAN cua bai thu van toc `vtest` (ban 1.2.0, hang muc E).
// Khong Arduino, khong phu thuoc bo -> test tren PC (test/test_vtest).
//
// Muc dich cua ca bai thu: tra loi DUY NHAT mot cau hoi - "xe nay chay nhanh nhat bao nhieu?" - de go
// vao `vmax`. Hai gioi han cu (200 mm/s, 40 % PWM) la so DOAN; V_XE_MAX phai la so DO.
//
// Quy uoc dau: moi do dai / toc do o day la DO LON (>= 0) theo chieu cua buoc thu, tru goc va omega thi
// giu dau ROS (duong = nguoc chieu kim dong ho).
#pragma once
#include <math.h>

#include "config.h"

// ---------------------------------------------------------------- gom mau trong mot buoc
// Chi gom mau SAU khi da bo VTEST_SKIP_MS dau (giai doan tang toc) - nguoi goi lo viec bo.
struct VtAcc {
    int n;
    float sum;
    float mn;
    float mx;
};

inline void vtAccReset(VtAcc& a) {
    a.n = 0;
    a.sum = 0;
    a.mn = 0;
    a.mx = 0;
}

inline void vtAccAdd(VtAcc& a, float v) {
    if (a.n == 0) { a.mn = a.mx = v; }
    else if (v < a.mn) a.mn = v;
    else if (v > a.mx) a.mx = v;
    a.sum += v;
    a.n++;
}

inline float vtAccMean(const VtAcc& a) { return a.n > 0 ? a.sum / (float)a.n : 0.0f; }

// ---------------------------------------------------------------- so sanh hai chieu
// Chenh lech [%] cua a so voi b, lay |b| lam goc. b = 0 -> 0 (khong ket luan duoc gi).
inline float vtDiffPct(float a, float b) {
    const float base = fabsf(b);
    if (!(base > 1e-6f)) return 0.0f;
    return (fabsf(a) - base) / base * 100.0f;
}

// ---------------------------------------------------------------- de xuat V_XE_MAX
// Lay banh CHAM NHAT trong 4 so do (tien L/R, lui L/R) roi tru VTEST_VMAX_MARGIN_PCT:
// xe chi di thang duoc khi CA HAI banh theo kip, nen banh cham nhat moi la tran that. Le 5 % de con
// cho cho vong PI giu toc do khi tai doi (pin tut, san kho hon, xe mang hang).
// Tra ve so da kep vao khoang cua lenh `vmax`; 0 = thieu so do (khong de xuat gi).
// Banh CHAM NHAT trong 4 so do (do lon). Tach rieng de dong $LOG in duoc cung con so ma de xuat dung.
inline float vtSlowest4(float a, float b, float c, float d) {
    const float v[4] = {fabsf(a), fabsf(b), fabsf(c), fabsf(d)};
    float slow = v[0];
    for (int i = 1; i < 4; i++)
        if (v[i] < slow) slow = v[i];
    return slow;
}

inline int vtSuggestVmax(float vFwdL, float vFwdR, float vBackL, float vBackR) {
    const float slow = vtSlowest4(vFwdL, vFwdR, vBackL, vBackR);
    if (!(slow > 1e-3f)) return 0;
    long out = lroundf(slow * (float)(100 - VTEST_VMAX_MARGIN_PCT) / 100.0f);
    if (out < VMAX_MIN_MM_S) out = VMAX_MIN_MM_S;
    if (out > VMAX_MAX_MM_S) out = VMAX_MAX_MM_S;
    return (int)out;
}

// ---------------------------------------------------------------- de xuat gkcw
// GYRO_CW_CORR nhan vao so doc cua gyro khi quay THEO chieu kim dong ho. Neu xe quay deu nhu nhau hai
// chieu (gia thiet: cung PWM, cung tai) ma gyro bao cw NHO hon ccw thi so doc cw dang thieu, phai nhan
// them |w_ccw| / |w_cw|. Tra ve he so moi, da kep vao GYRO_CW_CORR_MIN..MAX; thieu so do -> giu kNow.
//
// GIA THIET nay phai duoc kiem bang GOC CUOI cua tung vong (sai lech cw va ccw lech cung chieu nhau thi
// la loi gyro, lech nguoc chieu nhau thi la xe quay khong deu - luc do CHO SUA gkcw).
inline float vtSuggestGkcw(float wCw, float wCcw, float kNow) {
    const float a = fabsf(wCw), b = fabsf(wCcw);
    if (!(a > 1e-3f) || !(b > 1e-3f)) return kNow;
    float k = kNow * b / a;
    if (k < GYRO_CW_CORR_MIN) k = GYRO_CW_CORR_MIN;
    if (k > GYRO_CW_CORR_MAX) k = GYRO_CW_CORR_MAX;
    return k;
}

// ---------------------------------------------------------------- buoc 5 / 6 / 7 cua floor
// Vot lo [%] cua dinh so voi toc do dat.
inline float vtOvershootPct(float vPeak, float vTarget) { return vtDiffPct(vPeak, vTarget); }

// Do TRUOT khi dung khan [mm] = quang duong THAT (ToF do duoc, hai moc) tru quang duong ENCODER dem.
// Encoder dem nhieu hon quang duong that = banh quay ma xe khong di = TRUOT -> tra ve so AM.
inline float vtSlipMm(float tofAtTrigMm, float tofAtStopMm, float encMm) {
    return (tofAtTrigMm - tofAtStopMm) - encMm;
}
