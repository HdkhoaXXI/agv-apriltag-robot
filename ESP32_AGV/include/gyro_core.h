// gyro_core.h - phan THUAN cua xu ly gyro Z cho odometry: ZUPT (giu huong khi dung yen), uoc luong bias, loai mau
// loi / bao hoa, trang thai GYRO_BAD. Khong Arduino, khong phu thuoc bo -> test tren PC (test_odom).
// Ly do (2026-11-13, buoc 7): bias cu cap nhat theo tung mau voi cong |gz - bias| < 3 do/s -> bias that doi > 3 do/s
// thi khong bao gio sua duoc va huong troi mai; dung yen van tich phan khi |gz| >= 1 do/s.
#pragma once
#include <stdint.h>
#include "config.h"

enum class GyroRes : uint8_t {
    OK,     // tich phan rateDps
    HOLD,   // ZUPT: giu nguyen huong (d_theta = 0)
    SKIP,   // mau hong / GYRO_BAD: tick nay goc lay tu encoder
};

struct GyroZ {
    float bias = 0;            // do/s (tho, truoc he so thang)
    int biasN = 0;             // so cua so da dung de uoc luong bias
    uint32_t stillMs = 0;      // thoi gian dung yen lien tuc
    bool zupt = false;
    float wSum = 0, wMin = 0, wMax = 0;
    int wN = 0;
    int failRun = 0, goodRun = 0;
    bool bad = false;          // co GYRO_BAD
    uint32_t nFail = 0;        // mau doc loi (sau khi da thu lai)
    uint32_t nSat = 0;         // mau bao hoa
    uint32_t nBiasSkip = 0;    // cua so ZUPT bi bo vi cam bien khong dung yen (xe bi xoay tay)
    uint32_t nBad = 0;         // so lan vao GYRO_BAD
};

// 1 tick. readOk = doc I2C thanh cong (sau khi thu lai); rawDps = gz tho; fullScaleDps = thang do (250 x 2^FS_SEL);
// motorOff = PWM 2 banh = 0; encStill = hieu count 2 banh = 0 trong tick nay. rateDps = (raw - bias), chua nhan he so.
inline GyroRes gyroZStep(GyroZ& g, bool readOk, float rawDps, float fullScaleDps, bool motorOff, bool encStill,
                         uint32_t dtMs, float& rateDps) {
    rateDps = 0;
    if (motorOff && encStill) {
        if (g.stillMs < 0x7FFFFFFFu) g.stillMs += dtMs;
    } else {
        g.stillMs = 0;
        g.wN = 0;
    }
    g.zupt = g.stillMs >= GYRO_ZUPT_HOLD_MS;

    bool sat = readOk && (rawDps >= GYRO_SAT_FRAC * fullScaleDps || rawDps <= -GYRO_SAT_FRAC * fullScaleDps);
    bool ok = readOk && !sat;
    if (!readOk) g.nFail++;
    if (sat) g.nSat++;
    if (!ok) {
        g.goodRun = 0;
        g.wN = 0;
        if (++g.failRun > GYRO_BAD_MAX && !g.bad) { g.bad = true; g.nBad++; }
    } else {
        g.failRun = 0;
        if (g.bad && ++g.goodRun >= GYRO_RECOVER_N) { g.bad = false; g.goodRun = 0; }
    }

    if (g.zupt) {
        if (ok) {
            if (g.wN == 0) { g.wSum = 0; g.wMin = g.wMax = rawDps; }
            g.wSum += rawDps;
            if (rawDps < g.wMin) g.wMin = rawDps;
            if (rawDps > g.wMax) g.wMax = rawDps;
            if (++g.wN >= GYRO_BIAS_WIN) {
                if (g.wMax - g.wMin < GYRO_STILL_PP_DPS) {
                    float mean = g.wSum / g.wN;
                    g.bias = g.biasN == 0 ? mean : g.bias + GYRO_BIAS_ALPHA * (mean - g.bias);
                    g.biasN++;
                } else {
                    g.nBiasSkip++;
                }
                g.wN = 0;
            }
        }
        return GyroRes::HOLD;
    }
    if (!ok || g.bad) return GyroRes::SKIP;
    rateDps = rawDps - g.bias;
    return GyroRes::OK;
}
