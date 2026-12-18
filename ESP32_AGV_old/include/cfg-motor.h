#ifndef CFG_MOTOR_H
#define CFG_MOTOR_H

#include "motor_driver.h"
#include "cfg-HWdata.h"

// Ánh xạ % sang PWM, né "Vùng chết" (Deadband) của động cơ
inline int mapMotorPWM(int percent, int minDeadband) {
    if (percent == 0) return 0;
    int absPct = abs(percent);
    if (absPct > 100) absPct = 100;
    
    // Nếu pct = 1, PWM xuất ra = minDeadband. pct = 100, PWM = 255.
    int duty = map(absPct, 1, 100, minDeadband, MAX_PWM_RES);
    return (percent > 0) ? duty : -duty;
}

inline void driveHardware(int speedPercentL, int speedPercentR) {
    int dutyL = mapMotorPWM(speedPercentL, mLimits.minPwmL);
    int dutyR = mapMotorPWM(speedPercentR, mLimits.minPwmR);
    
    writeRawPWM(MOTOR_A_IN1, MOTOR_A_IN2, dutyL);
    writeRawPWM(MOTOR_B_IN1, MOTOR_B_IN2, dutyR);
}
#endif