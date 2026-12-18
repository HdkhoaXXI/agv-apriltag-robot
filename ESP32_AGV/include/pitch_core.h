// pitch_core.h - GOC NGOC (pitch) tu gyro Y + accel X/Z cua MPU6050, loc bu.
// Ban 1.3.0, hang muc B1 (nguoi dung duyet 2026-11-28). Thuan C++, khong Arduino -> test/test_pitch.
//
// HE TRUC: xe (ROS) x TOI TRUOC, y SANG TRAI, z LEN. imuRead() da ap ma tran truc cua bo roi, nen o day
// chi con quy uoc dau cua ROS. GOC NGOC DUONG = MUI XE CHECH LEN.
//
// 1) Tu GIA TOC KE. Cam bien do "proper acceleration" = a_quan_tinh - g, nen khi dung yen no doc +1 g
//    tren truc dang CHI LEN. Nghieng mui len theta thi truc x chech len: theta = 90 do -> ax = +1, az = 0;
//    theta = 0 -> ax = 0, az = +1. Vay:  theta_acc = atan2(ax, az).
//
// 2) CAI BAY LON NHAT CUA CA HANG MUC NAY - va vi sao phai bu:
//    khi xe TANG TOC toi truoc voi gia toc A, so doc ax CONG them A/g (a_quan_tinh = (A,0,0) ->
//    doc (A, 0, +g)). Tuc la TANG TOC TOI TRUOC GIONG HET MUI CHECH LEN, cung dau, khong phan biet
//    duoc bang gia toc ke. O A = 2 m/s2 (2000 mm/s2) thi atan(2 / 9,81) = 11,5 do GOC NGOC GIA - gap
//    gan 4 lan nguong 3 do cua bai thu `vtest acc`! Neu khong bu, bai thu se bao "ngoc 3 do" ngay o
//    muc gia toc thap nhat va khong do duoc gi ca.
//    Cach bu: TRU phan gia toc doc theo truc xe TRUOC khi tinh atan2, lay tu ENCODER (doc lap voi IMU):
//       ax_bu = ax - aDoc / G_MM_S2
//    `aDoc` [mm/s2] = dv/dt cua van toc do bang encoder. Chi bu duoc phan BIET; phan khong biet (xe bi
//    day, sa ban nghieng) van vao goc - do la chuyen dung.
//
// 3) Tu GYRO Y. Quay quanh truc +y (sang trai) theo quy tac ban tay phai dua +x ve -z = MUI CHUI XUONG.
//    Vay toc do ngoc (mui len duong) = -gy_dps.
//
// 4) LOC BU (complementary): goc = alpha x (goc + rate x dt) + (1 - alpha) x goc_acc.
//    Gyro tot trong NGAN han (khong bi gia toc lam nhieu) nhung TROI; gia toc ke khong troi nhung on va
//    bi muc 2. alpha cao => tin gyro trong con tang toc, van keo ve gia toc ke khi xe chay deu.
#pragma once
#include <math.h>
#include <stdint.h>

#include "config.h"

// Gia toc trong truong [mm/s2] - de doi ax tu don vi g sang mm/s2 va nguoc lai.
constexpr float G_MM_S2 = 9806.65f;
constexpr float PITCH_RAD2DEG = 57.2957795f;

// ---------------------------------------------------------------- goc tu gia toc ke
// `aDocMmS2` = gia toc doc truc xe do bang ENCODER (duong = dang tang toc toi truoc). Truyen 0 = khong bu.
// Tra ve [do], duong = mui len. az va ax deu ~0 (roi tu do / cam bien hong) -> tra ve 0.
inline float pitchFromAccelDeg(float ax_g, float az_g, float aDocMmS2) {
    const float ax = ax_g - aDocMmS2 / G_MM_S2;
    if (fabsf(ax) < 1e-4f && fabsf(az_g) < 1e-4f) return 0.0f;
    return atan2f(ax, az_g) * PITCH_RAD2DEG;
}

// ---------------------------------------------------------------- toc do ngoc tu gyro Y
inline float pitchRateFromGyroDps(float gy_dps) { return -gy_dps; }

// ---------------------------------------------------------------- do lon cua vector gia toc [g]
// Dung de BIET KHI NAO KHONG TIN gia toc ke: xe xoc / va cham thi |a| khac xa 1 g.
inline float pitchAccMagG(float ax_g, float ay_g, float az_g) {
    return sqrtf(ax_g * ax_g + ay_g * ay_g + az_g * az_g);
}

inline bool pitchAccTrusted(float magG) {
    return magG > PITCH_ACC_MIN_G && magG < PITCH_ACC_MAX_G;
}

// ---------------------------------------------------------------- loc bu
struct PitchState {
    float deg;        // goc ngoc dang dung [do], duong = mui len
    float rateDps;    // toc do ngoc [do/s] cua tick vua roi
    float accDeg;     // goc tu gia toc ke (da bu) - giu lai de chan doan
    bool init;        // false = chua co mau nao -> mau dau tien lay NGUYEN goc cua gia toc ke
    uint32_t nSkip;   // so tick bo qua (imu loi hoac |a| khong tin duoc)
    uint32_t nNoAcc;  // so tick chi tich phan gyro (gia toc ke khong tin duoc)
};

inline void pitchStateReset(PitchState& s) { s = PitchState{0, 0, 0, false, 0, 0}; }

// Mot tick. `imuOk` = doc duoc MPU; `dt` [s]; `alpha` = trong so gyro (0..1).
// imuOk = false -> KHONG doi goc (giu so cu), chi dem nSkip: "khong doc duoc" khac "goc = 0".
inline void pitchStep(PitchState& s, bool imuOk, float ax_g, float ay_g, float az_g, float gy_dps,
                      float aDocMmS2, float dt, float alpha) {
    if (!imuOk || !(dt > 1e-5f)) { s.nSkip++; s.rateDps = 0.0f; return; }
    s.rateDps = pitchRateFromGyroDps(gy_dps);
    const float aDeg = pitchFromAccelDeg(ax_g, az_g, aDocMmS2);
    s.accDeg = aDeg;
    const bool tin = pitchAccTrusted(pitchAccMagG(ax_g, ay_g, az_g));
    if (!s.init) {   // mau dau: lay goc cua gia toc ke lam diem khoi dau (neu tin duoc)
        s.deg = tin ? aDeg : 0.0f;
        s.init = true;
        return;
    }
    const float duDoan = s.deg + s.rateDps * dt;
    if (!tin) { s.deg = duDoan; s.nNoAcc++; return; }   // xoc / va cham: chi tich phan gyro
    float a = alpha;
    if (a < 0.0f) a = 0.0f;
    if (a > 1.0f) a = 1.0f;
    s.deg = a * duDoan + (1.0f - a) * aDeg;
}

// ---------------------------------------------------------------- nguong
// Qua nguong "nhac" (PITCH_WARN_DEG) = du de DUNG quet gia toc trong `vtest acc`.
inline bool pitchOverWarn(float deg) { return fabsf(deg) >= PITCH_WARN_DEG; }
// Qua nguong CUNG (PITCH_HARD_DEG) = cat PWM NGAY, khong cho ram tiep.
inline bool pitchOverHard(float deg) { return fabsf(deg) >= PITCH_HARD_DEG; }
