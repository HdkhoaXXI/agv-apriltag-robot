// accel_core.h - GIA TOC / GIAM TOC dat duoc va chinh duoc: lo thuan cua `acc` / `dec` va cua ba bai
// thu moi `vtest acc` / `vtest brake` / `vtest stop`. Ban 1.3.0, hang muc B2 + B3.
// Khong Arduino -> test/test_accel.
//
// VI SAO TACH acc VA dec: xe nay tang toc va giam toc KHONG giong nhau. Tang toc bi gioi han boi ma sat
// banh chu dong + dong motor; giam toc bi gioi han boi ma sat banh (truot) va boi viec xe CHUI MUI
// (don tai ra banh truoc / banh dan). Dung MOT so cho ca hai (MOVE_ACC_MM_S2 = 300 - so DOAN, co ghi
// "TODO do lai" tu dau) la lay so nho hon cua hai ben cho ca hai ben.
#pragma once
#include <math.h>
#include <stdint.h>

#include "config.h"

// ---------------------------------------------------------------- hang rao gia tri
inline bool accOk(long mmS2) { return mmS2 >= ACC_MIN_MM_S2 && mmS2 <= ACC_MAX_MM_S2; }
inline bool decOk(long mmS2) { return mmS2 >= DEC_MIN_MM_S2 && mmS2 <= DEC_MAX_MM_S2; }

// ---------------------------------------------------------------- profile hinh thang, HAI he so rieng
// Giong moveProfileV nhung tang toc theo `acc` va phanh theo `dec`. Giu nguyen y nghia cac hang:
// v = min(vMax, vTruoc + acc x dt, sqrt(2 x dec x rem)), san MOVE_V_MIN_MM_S.
inline float accProfileV(float vPrev, float dt, float vMax, float remMm, float acc, float dec) {
    float v = vPrev + acc * dt;
    const float vBrake = sqrtf(2.0f * dec * (remMm > 0 ? remMm : 0));
    if (v > vMax) v = vMax;
    if (v > vBrake) v = vBrake;
    if (v < MOVE_V_MIN_MM_S) v = MOVE_V_MIN_MM_S;
    return v;
}

// Quang duong can de phanh tu v ve 0 voi `dec` [mm] - de bao truoc cho nguoi dung.
inline float accBrakeDistMm(float v, float dec) {
    if (!(dec > 1e-3f)) return 0.0f;
    return v * v / (2.0f * dec);
}

// ---------------------------------------------------------------- `vtest acc`: thang quet gia toc
// Buoc k (k = 0, 1, 2...) dung gia toc VTEST_ACC_START + k x VTEST_ACC_STEP, cham tran VTEST_ACC_MAX.
inline float accSweepMmS2(int k) {
    float a = (float)VTEST_ACC_START_MM_S2 + (float)k * (float)VTEST_ACC_STEP_MM_S2;
    if (a > (float)VTEST_ACC_MAX_MM_S2) a = (float)VTEST_ACC_MAX_MM_S2;
    return a;
}

inline int accSweepSteps() {
    int n = 1;
    while (accSweepMmS2(n - 1) < (float)VTEST_ACC_MAX_MM_S2 && n < VTEST_ACC_SWEEP_MAX) n++;
    return n;
}

// De xuat gia toc dung duoc = muc CUOI CUNG con duoi nguong ngoc, tru VTEST_ACC_MARGIN_PCT.
// `kLastOk` < 0 (ngay muc dau da ngoc qua) -> 0 = khong de xuat gi.
inline int accSuggestAcc(int kLastOk) {
    if (kLastOk < 0) return 0;
    const float a = accSweepMmS2(kLastOk) * (float)(100 - VTEST_ACC_MARGIN_PCT) / 100.0f;
    long out = lroundf(a);
    if (out < ACC_MIN_MM_S2) out = ACC_MIN_MM_S2;
    if (out > ACC_MAX_MM_S2) out = ACC_MAX_MM_S2;
    return (int)out;
}

// ---------------------------------------------------------------- phat hien TRUOT banh
// CHI dua tren ENCODER, nen chi thay duoc MOT kieu truot: BANH BI KHOA (hoac cham dot ngot) lam toc do
// do duoc sut nhanh hon muc vat ly cho phep. Ma sat cao su / san nha cho muc giam toc toi da co ~0,5-0,8 g
// = 5000-8000 mm/s2; sut nhanh hon the thi khong phai xe dang cham lai ma la BANH DUNG MA XE CON DI.
//
// KHONG phat hien duoc kieu truot nguoc lai (ca xe truot ma banh van quay dung toc do) - muon thay kieu
// do phai co moc ngoai (ToF / AprilTag). Da ghi ro de khong ai doc so nay qua to.
inline bool accSlipByDecel(float decelMmS2, float limitMmS2) { return decelMmS2 > limitMmS2; }

// ---------------------------------------------------------------- `vtest brake`: phanh kieu ABS
// Y tuong: thay vi cat PWM mot phat (de truot), ha PWM theo DOC. Thay dau hieu truot hoac chui mui thi
// NHA bot (tang PWM lai mot it) va giu vai tick, roi ha tiep - dung co che cua ABS tren xe hoi.
struct AbsState {
    float pct;          // PWM dang dat [%], do lon theo chieu dang di (duong = con keo, am = phanh nguoc)
    bool releasing;     // dang trong pha NHA
    uint32_t holdN;     // so tick con lai cua pha NHA
    uint32_t nRelease;  // dem so lan phai nha - chinh la so do cua bai thu
};

inline void absReset(AbsState& s, float pct0) { s = AbsState{pct0, false, 0, 0}; }

// Mot tick phanh. `slip` / `pitchBad` = hai dau hieu phai NHA. Tra ve PWM moi (da kep).
inline float absBrakeStep(AbsState& s, bool slip, bool pitchBad, float dt) {
    const float doc = (float)VTEST_BRAKE_SLOPE_PCT_S * dt;   // moi tick ha bao nhieu %
    if (s.releasing) {
        if (s.holdN > 0) { s.holdN--; return s.pct; }        // giu nguyen trong pha nha
        s.releasing = false;
    }
    if (slip || pitchBad) {
        s.pct += (float)VTEST_BRAKE_RELEASE_PCT;             // NHA: bot luc phanh
        s.releasing = true;
        s.holdN = VTEST_BRAKE_HOLD_TICKS;
        s.nRelease++;
    } else {
        s.pct -= doc;
    }
    if (s.pct > 100.0f) s.pct = 100.0f;
    if (s.pct < -(float)VTEST_BRAKE_MAX_PCT) s.pct = -(float)VTEST_BRAKE_MAX_PCT;
    return s.pct;
}

// ---------------------------------------------------------------- do quang dung
// Quang duong tu luc cat PWM den khi dung yen. `encMm` do bang encoder, `tofDeltaMm` do bang ToF (neu co).
// ENCODER LA CHAN DUOI: banh khoa ma xe con truot thi encoder dem THIEU. Khi co ca hai, lay so LON hon va
// noi ro lay tu dau.
struct StopDist {
    float encMm;
    float tofMm;     // < 0 = khong co so ToF
    float useMm;     // so dung de bao cao
    bool fromTof;
};

inline StopDist stopDistPick(float encMm, float tofDeltaMm) {
    StopDist d{encMm, tofDeltaMm, encMm, false};
    if (tofDeltaMm > 0.0f && tofDeltaMm > encMm) { d.useMm = tofDeltaMm; d.fromTof = true; }
    return d;
}

// Giam toc trung binh thuc te [mm/s2] tu v ve 0 trong quang duong s.
inline float stopDecelMmS2(float v0, float sMm) {
    if (!(sMm > 1e-3f)) return 0.0f;
    return v0 * v0 / (2.0f * sMm);
}
