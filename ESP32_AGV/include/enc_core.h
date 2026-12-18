// enc_core.h - phan THUAN (khong Arduino) cua encoder / do toc do -> test tren PC (env native, test_enc).
// Dung boi encoder.cpp (cong don tran PCNT), speed_ctrl.cpp (MA, loai mau vo ly), hwtest/t05_speed.cpp (sweep).
#pragma once
#include <math.h>
#include <stdint.h>

// ---------- Cong don tran bo dem PCNT 16 bit ----------
// Bit THO cua thanh ghi PCNT_Un_STATUS_REG (ESP32 TRM; soc/pcnt_struct.h: l_lim_lat bit 4, h_lim_lat bit 5).
// LOI DA GAP (2026-11-12): IDF 4.4 pcnt_get_event_status() tra ve `status >> 2`, trong khi enum PCNT_EVT_H_LIM
// = 1 << 5 la vi tri bit THO -> so sanh khong bao gio dung -> ISR khong cong 30 000 khi tran -> sweep do -800 rpm.
// Vi vay encoder.cpp doc thanh ghi tho va dung ham nay. Tu 2026-11-13 ISR CHI dem su kien de chan doan
// (encDiag), tong tich luy lay tu encAccumPoll() ben duoi.
constexpr uint32_t PCNT_RAW_L_LIM = 1u << 4;
constexpr uint32_t PCNT_RAW_H_LIM = 1u << 5;

// Luong cong vao bo cong don khi co su kien gioi han (bo dem phan cung tu ve 0 khi cham +-lim).
inline int32_t encLimitStep(uint32_t rawStatus, int32_t lim) {
    if (rawStatus & PCNT_RAW_H_LIM) return lim;
    if (rawStatus & PCNT_RAW_L_LIM) return -lim;
    return 0;
}

// ---------- Cong don KHONG phu thuoc ngat (2026-11-13) ----------
// LOI DA GAP (2026-11-13, buoc 7, data/2026-11-13/odom_091255, 091520, 092329): cong don bang ISR gioi han van MAT
// 1 buoc 30 000 count (goc encoder nhay dung 1274,6 do) o mot so lan tran - ISR doc chot status khong con bit gioi han.
// Cach moi: KHONG tin su kien ngat. Moi lan doc (encRead + timer 5 ms) lay gia tri bo dem phan cung 16 bit va tinh
// hieu co dau so voi lan doc truoc; bo dem tu ve 0 khi cham +-lim nen hieu "that" luon nho, hieu do duoc ma
// |d| > lim / 2 thi chac chan da qua gioi han -> bu +-lim. Dung khi giua 2 lan doc banh di < lim / 2 count
// (15 000 count = 2,7 s o 160 rpm; doc moi 5 ms).
inline int32_t encWrapDelta(int16_t prev, int16_t cur, int32_t lim) {
    int32_t d = (int32_t)cur - (int32_t)prev;
    if (d > lim / 2) d -= lim;         // qua gioi han AM: prev ~ -lim, cur ~ 0
    else if (d < -lim / 2) d += lim;   // qua gioi han DUONG: prev ~ +lim, cur ~ 0
    return d;
}

struct EncAccum {
    int16_t prev = 0;      // gia tri bo dem phan cung lan doc truoc
    int32_t total = 0;     // tong tich luy 32 bit (0,1164 mm/count -> tran sau ~250 km)
    uint32_t wraps = 0;    // so lan da bu gioi han (chan doan)
};

// Goi trong vung gang (portMUX) voi gia tri bo dem vua doc. Tra ve tong moi.
inline int32_t encAccumPoll(EncAccum& a, int16_t hw, int32_t lim) {
    int32_t d = encWrapDelta(a.prev, hw, lim);
    if (d != (int32_t)hw - (int32_t)a.prev) a.wraps++;
    a.prev = hw;
    a.total += d;
    return a.total;
}

// ---------- Toc do ----------
inline float rpmFromCounts(int32_t deltaCounts, float cpr, float sec) {
    return sec > 0 ? ((float)deltaCounts / sec) * 60.0f / cpr : 0.0f;
}

// Mau vo ly: |rpm| > 2 x rpm toi da (vd do -800 rpm khi mat 30 000 count).
inline bool rpmMagnitudeOk(float rpm, float maxRpm) { return fabsf(rpm) <= 2.0f * maxRpm; }

// Nguoc dau lenh PWM: lenh > 0 ma rpm < -tol (hoac nguoc lai). Chi dung khi chieu lenh co dinh (sweep) -
// trong vong kin, dao chieu / troi co the ngan ngui nguoc dau that.
inline bool rpmSignOk(float rpm, float pctCmd, float tolRpm) {
    if (pctCmd > 0) return rpm >= -tolRpm;
    if (pctCmd < 0) return rpm <= tolRpm;
    return true;
}

// Trung binh truot N mau (bo loc RPM cua speedCtrlTick khi SPEED_MA_WIN >= 1).
template <int N>
struct MovAvg {
    float buf[N] = {};
    float sum = 0;
    int idx = 0;
    int cnt = 0;
    float push(float x) {
        if (cnt == N) sum -= buf[idx];
        else cnt++;
        buf[idx] = x;
        sum += x;
        idx = (idx + 1) % N;
        return sum / cnt;
    }
    float value() const { return cnt ? sum / cnt : 0.0f; }
};
