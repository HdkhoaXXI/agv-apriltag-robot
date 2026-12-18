#ifndef CFG_DATA_H
#define CFG_DATA_H

#include <Arduino.h>

// Tham số vật lý thực tế của xe
const float WHEEL_RADIUS = 0.033; // mét 
const float WHEEL_BASE = 0.15;    // mét 
const int MAX_PWM_RES = 255;      // Độ phân giải PWM (8-bit)

// Cấu trúc lưu trữ giới hạn động cơ (Vùng chết)
struct MotorLimits {
    int minPwmL = 0;
    int minPwmR = 0;
};
extern MotorLimits mLimits;

// Cấu trúc lưu trữ tham số PID
struct PID_Params {
    float Kp = 0.0;
    float Ki = 0.0;
    float Kd = 0.0;
};
extern PID_Params pidConfig;

#endif