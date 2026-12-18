// motor_core.h - phan thuan cua module motor, tach rieng de test tren PC (env native, stub MCPWM).
// Gom 2 khoi NGUYEN VAN (PLAN_AGV_NEW.md A9, A11). KHONG sua neu chua hoi (quy tac du an).
// Test golden: test/test_motor.
#pragma once
#include <Arduino.h>        // abs(), map() cua core Arduino-ESP32 2.0.17
#include "driver/mcpwm.h"   // MCPWM legacy (ESP-IDF 4.4)
#include "config.h"         // MAX_PWM_RES (cfg-HWdata.h:9)

// ---------------------------------------------------------------------------
// NGUYEN VAN: ESP32_AGV_old/include/cfg-motor.h:7-16
// ---------------------------------------------------------------------------
// Ánh xạ % sang PWM, né "Vùng chết" (Deadband) của động cơ
inline int mapMotorPWM(int percent, int minDeadband) {
    if (percent == 0) return 0;
    int absPct = abs(percent);
    if (absPct > 100) absPct = 100;

    // Nếu pct = 1, PWM xuất ra = minDeadband. pct = 100, PWM = 255.
    int duty = map(absPct, 1, 100, minDeadband, MAX_PWM_RES);
    return (percent > 0) ? duty : -duty;
}

// ---------------------------------------------------------------------------
// NGUYEN VAN logic 5 nhanh: ESP32_AGV_old/include/motor_driver.h:33-70
// Thay doi DUY NHAT (PLAN A11): chu ky ham `writeRawPWM(int pin1, int pin2, int pwmVal)` + dong chon
// timer `(pin1 == MOTOR_A_IN1) ? MCPWM_TIMER_0 : MCPWM_TIMER_1` (motor_driver.h:34-36) -> timer truyen
// thang vao tham so (MOTOR_TIMER_L/R tu board.h). Than 5 nhanh giu nguyen tung ky tu.
// ---------------------------------------------------------------------------
// 2. Hàm xuất tín hiệu mức thấp xử lý triệt để mức Bão hòa (Saturation)
inline void writeRawPWM(mcpwm_timer_t timer, int pwmVal) {

    if (pwmVal >= 255) {
        // Tối đa công suất tiến -> Xuất thẳng mức Digital 1
        mcpwm_set_signal_high(MCPWM_UNIT_0, timer, MCPWM_OPR_A);
        mcpwm_set_signal_low(MCPWM_UNIT_0, timer, MCPWM_OPR_B);
    }
    else if (pwmVal <= -255) {
        // Tối đa công suất lùi
        mcpwm_set_signal_low(MCPWM_UNIT_0, timer, MCPWM_OPR_A);
        mcpwm_set_signal_high(MCPWM_UNIT_0, timer, MCPWM_OPR_B);
    }
    else if (pwmVal > 0) {
        // Chạy tiến: MCPWM nhận % (0-100), nên phải quy đổi từ 0-255
        float duty = (pwmVal * 100.0) / 255.0;

        // Khôi phục lại chế độ phát PWM cho chân A
        mcpwm_set_duty(MCPWM_UNIT_0, timer, MCPWM_OPR_A, duty);
        mcpwm_set_duty_type(MCPWM_UNIT_0, timer, MCPWM_OPR_A, MCPWM_DUTY_MODE_0);
        mcpwm_set_signal_low(MCPWM_UNIT_0, timer, MCPWM_OPR_B); // Đảm bảo chân B ngắt
    }
    else if (pwmVal < 0) {
        // Chạy lùi
        float duty = (abs(pwmVal) * 100.0) / 255.0;

        mcpwm_set_signal_low(MCPWM_UNIT_0, timer, MCPWM_OPR_A); // Đảm bảo chân A ngắt
        mcpwm_set_duty(MCPWM_UNIT_0, timer, MCPWM_OPR_B, duty);
        mcpwm_set_duty_type(MCPWM_UNIT_0, timer, MCPWM_OPR_B, MCPWM_DUTY_MODE_0);
    }
    else {
        // Stop an toàn
        mcpwm_set_signal_low(MCPWM_UNIT_0, timer, MCPWM_OPR_A);
        mcpwm_set_signal_low(MCPWM_UNIT_0, timer, MCPWM_OPR_B);
    }
}
