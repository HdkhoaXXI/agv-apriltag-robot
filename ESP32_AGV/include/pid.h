// pid.h - PID toc do banh. KHOI NGUYEN VAN (PLAN_AGV_NEW.md A7).
// Nguon: ESP32_AGV_old/include/cfg-PID.h:6-40.
// Thay doi DUY NHAT: bo `#include "cfg-HWdata.h"` (cfg-PID.h:4) vi khong dung toi.
// Rui ro R8 (Ki = 0 -> integral tang vo han) KHONG sua trong ham; noi goi reset integral khi doi he so.
// KHONG sua neu chua hoi (quy tac du an). Test golden: test/test_pid.
#pragma once  // (guard cu CFG_PID_H doi ten de khong trung header cu trong test)

struct PID_State {
    float integral = 0;
    float lastMeasured = 0;
};

// Hàm tính toán hiệu chỉnh PID đại số (Song song & Độc lập)
inline float computePID(PID_State &state, float setpoint, float measured, float dt, float Kp, float Ki, float Kd) {
    float error = setpoint - measured;

    // 1. Khâu Tỷ lệ (P)
    float P_out = Kp * error;

    // 2. Khâu Tích phân (I) kèm Anti-windup
    state.integral += error * dt;
    float I_out = Ki * state.integral;

    if (I_out > 100) {
        I_out = 100;
        if (Ki != 0) state.integral = 100 / Ki;
    }
    else if (I_out < -100) {
        I_out = -100;
        if (Ki != 0) state.integral = -100 / Ki;
    }

    // 3. Khâu Đạo hàm (D) - TÍNH TRÊN THỰC TẾ (MEASURED) ĐỂ CHỐNG SỐC
    float derivative = - (measured - state.lastMeasured) / dt;
    float D_out = Kd * derivative;

    // Lưu lại giá trị thực tế cho vòng lặp sau
    state.lastMeasured = measured;

    // 4. Tổng hợp
    return P_out + I_out + D_out;
}
