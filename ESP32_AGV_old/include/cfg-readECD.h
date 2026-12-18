#ifndef CFG_READECD_H
#define CFG_READECD_H

#include <Arduino.h>
#include "cfg-pinIO.h"

// 1. Khai báo biến đếm xung toàn cục
volatile long pulseCountL = 0;
volatile long pulseCountR = 0;

// 2. Hàm ngắt cho Encoder Trái (Động cơ A)
void IRAM_ATTR isr_encoderL() {
    // Đọc kênh B để xác định chiều quay
    if (digitalRead(ENC_A_B) == HIGH) pulseCountL++;
    else pulseCountL--;
}

// 3. Hàm ngắt cho Encoder Phải (Động cơ B)
void IRAM_ATTR isr_encoderR() {
    if (digitalRead(ENC_B_B) == HIGH) pulseCountR++;
    else pulseCountR--;
}

// 4. Khởi tạo ngắt (Gọi trong setup)
inline void initEncoder() {
    // Kích hoạt ngắt sườn lên (RISING) trên kênh A của 2 Encoder
    attachInterrupt(digitalPinToInterrupt(ENC_A_A), isr_encoderL, RISING);
    attachInterrupt(digitalPinToInterrupt(ENC_B_A), isr_encoderR, RISING);
    Serial.println("[SYSTEM] Da khoi tao Interrupt cho Encoder!");
}

#endif