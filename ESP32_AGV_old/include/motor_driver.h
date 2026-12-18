#ifndef MOTOR_DRIVER_H
#define MOTOR_DRIVER_H

#include <Arduino.h>
#include "cfg-pinIO.h"
#include "driver/mcpwm.h" // Thư viện MCPWM chuẩn của ESP-IDF

// 1. Hàm khởi tạo phần cứng MCPWM
inline void initMotorMCPWM() {
    Serial.println("[SYSTEM] Khoi tao MCPWM cho Dong co (Tan so 20kHz)...");
    
    // Gán chân Motor A vào MCPWM Unit 0 - Timer 0
    mcpwm_gpio_init(MCPWM_UNIT_0, MCPWM0A, MOTOR_A_IN1);
    mcpwm_gpio_init(MCPWM_UNIT_0, MCPWM0B, MOTOR_A_IN2);
    
    // Gán chân Motor B vào MCPWM Unit 0 - Timer 1
    mcpwm_gpio_init(MCPWM_UNIT_0, MCPWM1A, MOTOR_B_IN1);
    mcpwm_gpio_init(MCPWM_UNIT_0, MCPWM1B, MOTOR_B_IN2);

    // Cấu hình thông số PWM (20kHz giúp động cơ chạy mượt và không bị rít)
    mcpwm_config_t pwm_config;
    pwm_config.frequency = 2000; // Tần số 2000 Hz
    pwm_config.cmpr_a = 0;        // Duty A mặc định 0%
    pwm_config.cmpr_b = 0;        // Duty B mặc định 0%
    pwm_config.counter_mode = MCPWM_UP_COUNTER;
    pwm_config.duty_mode = MCPWM_DUTY_MODE_0;

    // Áp dụng cấu hình cho 2 Timer
    mcpwm_init(MCPWM_UNIT_0, MCPWM_TIMER_0, &pwm_config); // Cho Motor A
    mcpwm_init(MCPWM_UNIT_0, MCPWM_TIMER_1, &pwm_config); // Cho Motor B
}

// 2. Hàm xuất tín hiệu mức thấp xử lý triệt để mức Bão hòa (Saturation)
inline void writeRawPWM(int pin1, int pin2, int pwmVal) {
    // Tự động nhận diện Timer dựa trên chân cắm
    mcpwm_timer_t timer = (pin1 == MOTOR_A_IN1) ? MCPWM_TIMER_0 : MCPWM_TIMER_1;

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
#endif