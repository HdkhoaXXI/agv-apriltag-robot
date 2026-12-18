#include <Arduino.h>
#include "cfg-pinIO.h"

// Biến đếm xung toàn cục (phải dùng volatile vì bị thay đổi trong ngắt)
volatile long countL = 0;
volatile long countR = 0;

// Biến hệ thống
int dpiL = 0;
int dpiR = 0;
bool isRunning = false;

// Biến tính toán PPS (Pulses Per Second)
unsigned long lastTime = 0;
long lastCountL = 0, lastCountR = 0;
int ppsL = 0, ppsR = 0;

// ====================================================================
// --- ISR: TỐI ƯU SIÊU TỐC BẰNG THANH GHI ĐẦU VÀO (GPIO_IN1_REG) ---
// ====================================================================
// GPIO từ 32 đến 39 nằm chung trong thanh ghi in1 của ESP32.
// Bit 0 tương ứng GPIO 32 ... Bit 7 tương ứng GPIO 39.

void IRAM_ATTR ISR_L() {
    // Đọc trạng thái chân ENC_A_B (chân 39 -> Bit 7) trực tiếp từ thanh ghi
    bool dir = (GPIO.in1.val >> 7) & 0x01;
    dir ? countL++ : countL--;
}

void IRAM_ATTR ISR_R() {
    // Đọc trạng thái chân ENC_B_B (chân 35 -> Bit 3) trực tiếp từ thanh ghi
    bool dir = (GPIO.in1.val >> 3) & 0x01;
    dir ? countR++ : countR--;
}

void setup() {
    Serial.begin(115200);
    initPinIO(); 

    // Cấu hình ngắt phần cứng sườn lên (RISING) vào 2 chân A
    // Chân 36 (ENC_A_A) và chân 34 (ENC_B_A)
    attachInterrupt(digitalPinToInterrupt(36), ISR_L, RISING);
    attachInterrupt(digitalPinToInterrupt(34), ISR_R, RISING);

    Serial.println("\r\n=========================================");
    Serial.println("     AGV ENCODER DASHBOARD (ANSI)        ");
    Serial.println("=========================================");
    Serial.println(" [!] Dang dung thanh ghi GPIO_IN1_REG");
    Serial.println("\nDe bat dau lay mau, vui long nhap DPI.");
    Serial.println("Cu phap: <DPI_Trai> <DPI_Phai> (VD: 330 330)");
    Serial.print("AGV-DPI> ");
}

void loop() {
    // --- STATE 1: CHỜ NGƯỜI DÙNG NHẬP DPI ---
    if (!isRunning) {
        if (Serial.available()) {
            String input = Serial.readStringUntil('\n');
            input.trim();
            if (input.length() > 0) {
                int spaceIdx = input.indexOf(' ');
                if (spaceIdx != -1) {
                    dpiL = input.substring(0, spaceIdx).toInt();
                    dpiR = input.substring(spaceIdx + 1).toInt();
                    if (dpiL > 0 && dpiR > 0) {
                        isRunning = true;
                        Serial.printf("\n[OK] He thong nhan DPI Trai: %d | Phai: %d\r\n", dpiL, dpiR);
                        Serial.println("=========================================\r\n\r\n");
                        lastTime = millis();
                    } else {
                        Serial.println("\n[LOI] DPI phai lon hon 0. Nhap lai!");
                        Serial.print("AGV-DPI> ");
                    }
                } else {
                    Serial.println("\n[LOI] Nhap 2 so DPI cach nhau boi khoang trang!");
                    Serial.print("AGV-DPI> ");
                }
            }
        }
        return;
    }

    // --- STATE 2: CẬP NHẬT DASHBOARD (Chu kỳ 100ms) ---
    if (millis() - lastTime >= 100) {
        unsigned long dt = millis() - lastTime;

        // Tính tần số xung (Pulses Per Second)
        ppsL = (countL - lastCountL) * 1000 / dt;
        ppsR = (countR - lastCountR) * 1000 / dt;

        lastCountL = countL;
        lastCountR = countR;
        lastTime = millis();

        // Lấy nguyên trạng thái của cả mảng chân Input từ thanh ghi
        uint32_t in1_reg = GPIO.in1.val;
        bool stateL_A = (in1_reg >> 4) & 1; // GPIO 36
        bool stateL_B = (in1_reg >> 7) & 1; // GPIO 39
        bool stateR_A = (in1_reg >> 2) & 1; // GPIO 34
        bool stateR_B = (in1_reg >> 3) & 1; // GPIO 35

        // Sử dụng ANSI Escape Code để ghi đè log
        // \033[2F: Đưa con trỏ lên 2 dòng
        // \033[K : Xóa sạch dòng hiện tại để ghi mới
        Serial.print("\033[2F"); 
        
        Serial.print("\033[K");
        Serial.printf(" [WHEEL_L] Pha_A: %d - Pha_B: %d | XUNG: %-6ld | PPS: %-4d\r\n", stateL_A, stateL_B, countL, ppsL);
        
        Serial.print("\033[K");
        Serial.printf(" [WHEEL_R] Pha_A: %d - Pha_B: %d | XUNG: %-6ld | PPS: %-4d\r\n", stateR_A, stateR_B, countR, ppsR);
    }
}