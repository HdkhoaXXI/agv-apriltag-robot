#ifndef CFG_PID_H
#define CFG_PID_H

#include "cfg-HWdata.h"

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

#endif