#include <Arduino.h>
#include "cfg-pinIO.h"

// Biến đếm xung Encoder
volatile long countL = 0;
volatile long countR = 0;

// Biến tính toán tốc độ
long lastCountL = 0, lastCountR = 0;
unsigned long lastLogTime = 0;
long speedL = 0, speedR = 0; 

// Cấu hình hệ thống cố định
const int DPI = 385; 

// Trạng thái vận hành
bool isRunning = false;
int currentFreq = 1000; 
int pwmL = 0, pwmR = 0;

// --- ISR: ĐỌC THANH GHI BARE-METAL ---
void IRAM_ATTR ISR_L() {
    bool dir = (GPIO.in1.val >> 7) & 0x01;
    dir ? countL++ : countL--;
}

void IRAM_ATTR ISR_R() {
    bool dir = (GPIO.in1.val >> 3) & 0x01;
    dir ? countR++ : countR--;
}

// --- LOGIC KHÓA CẦU H AN TOÀN ---
void safeMotorWrite(int pin1, int pin2, int pwmVal) {
    if (pwmVal > 0) {
        if (pwmVal > 255) pwmVal = 255;
        analogWrite(pin2, 0); 
        analogWrite(pin1, pwmVal);
    } else if (pwmVal < 0) {
        pwmVal = -pwmVal; 
        if (pwmVal > 255) pwmVal = 255;
        analogWrite(pin1, 0); 
        analogWrite(pin2, pwmVal);
    } else {
        analogWrite(pin1, 0);
        analogWrite(pin2, 0);
    }
}

void emergencyStop() {
    safeMotorWrite(MOTOR_A_IN1, MOTOR_A_IN2, 0);
    safeMotorWrite(MOTOR_B_IN1, MOTOR_B_IN2, 0);
    isRunning = false;
    pwmL = 0; pwmR = 0;
}

// --- BỘ LỌC CÚ PHÁP KHẮT KHE ---
bool parsePWM(String s, int &pwmOut) {
    s.trim();
    if (s.length() < 2) return false;
    char dir = s.charAt(0);
    if (dir != 'a' && dir != 'b') return false;
    
    String numStr = s.substring(1);
    for (int i = 0; i < numStr.length(); i++) {
        if (!isDigit(numStr.charAt(i))) return false;
    }
    
    int val = numStr.toInt();
    if (val > 255) val = 255;
    pwmOut = (dir == 'b') ? -val : val;
    return true;
}

bool parseFreq(String s, int &freqOut) {
    s.trim();
    if (s.length() == 0) return false;
    for (int i = 0; i < s.length(); i++) {
        if (!isDigit(s.charAt(i))) return false;
    }
    freqOut = s.toInt();
    return (freqOut >= 50 && freqOut <= 80000);
}

String formatPWM(int p) {
    if (p == 0) return "0";
    return (p > 0) ? "a" + String(p) : "b" + String(-p);
}

void setup() {
    Serial.begin(115200);
    initPinIO();

    attachInterrupt(digitalPinToInterrupt(36), ISR_L, RISING);
    attachInterrupt(digitalPinToInterrupt(34), ISR_R, RISING);

    Serial.println("\r\n=========================================");
    Serial.println("       AGV DYNAMIC LOAD & FREQ TUNING    ");
    Serial.println("=========================================");
    Serial.println("Cu phap: sld <freq> <a/bpwmL> <a/bpwmR>");
    Serial.println("Vi du  : sld 20000 a150 b150");
    Serial.println("Ghi chu: a - tien | b - lui | freq - Tan so Hz");
    Serial.println("Meo    : De dong co het keu, set freq >= 20000");
    Serial.println("         DPI co dinh = 385");
    Serial.println("=========================================");
    Serial.print("AGV-LOAD> ");
}

void loop() {
    if (Serial.available()) {
        String input = Serial.readStringUntil('\n');
        input.trim();
        if (input.length() == 0) return;

        // Đã FIX: Mở rộng bộ đếm khoảng trắng lên 4 thành phần
        int space1 = input.indexOf(' ');
        int space2 = input.indexOf(' ', space1 + 1);
        int space3 = input.indexOf(' ', space2 + 1);
        int space4 = input.indexOf(' ', space3 + 1);

        String cmd = (space1 == -1) ? input : input.substring(0, space1);

        if (cmd == "stop") {
            emergencyStop();
            Serial.println("\r\n[STOP] Da cat PWM, xe dung an toan.");
        } 
        else if (cmd == "sld") {
            // Yêu cầu chính xác 3 khoảng trắng (space3 có, space4 không có)
            if (space1 == -1 || space2 == -1 || space3 == -1 || space4 != -1) {
                Serial.println("\r\n[LOI] Cu phap sai! Phai co dung 4 thanh phan cach nhau boi 1 khoang trang.");
            } else {
                int f = 0, pL = 0, pR = 0;
                
                String strFreq = input.substring(space1 + 1, space2);
                String strPwmL = input.substring(space2 + 1, space3);
                String strPwmR = input.substring(space3 + 1);

                if (!parseFreq(strFreq, f)) {
                    Serial.println("\r\n[LOI] Tan so khong hop le (nhap so tu 50 den 80000).");
                } else if (!parsePWM(strPwmL, pL) || !parsePWM(strPwmR, pR)) {
                    Serial.println("\r\n[LOI] Cu phap PWM sai! Dung a/b kem so (VD: a150).");
                } else {
                    currentFreq = f;
                    pwmL = pL;
                    pwmR = pR;
                    isRunning = true;

                    analogWriteFrequency(currentFreq);
                    
                    safeMotorWrite(MOTOR_A_IN1, MOTOR_A_IN2, pwmL);
                    safeMotorWrite(MOTOR_B_IN1, MOTOR_B_IN2, pwmR);
                    
                    Serial.println(); 
                }
            }
        } 
        else {
            Serial.println("\r\n[LOI] Lenh khong ton tai! Dung 'sld' hoac 'stop'.");
        }

        if (!isRunning) Serial.print("AGV-LOAD> ");
    }

    // --- XUẤT LOG CHU KỲ TÍNH TOÁN SPEED ---
    if (isRunning && (millis() - lastLogTime >= 250)) {
        unsigned long dt = millis() - lastLogTime;
        
        long currentCountL = countL;
        long currentCountR = countR;
        
        long rawSpeedL = (currentCountL - lastCountL) * 1000 / (long)dt;
        long rawSpeedR = (currentCountR - lastCountR) * 1000 / (long)dt;

        speedL = (rawSpeedL < 0) ? -rawSpeedL : rawSpeedL;
        speedR = (rawSpeedR < 0) ? -rawSpeedR : rawSpeedR;

        lastCountL = currentCountL;
        lastCountR = currentCountR;
        lastLogTime = millis();

        Serial.print("\033[2F\033[K");
        Serial.printf("ML | fre : %-5dhz | speed : %-5ld | pwm : %s\r\n", currentFreq, speedL, formatPWM(pwmL).c_str());
        Serial.print("\033[K");
        Serial.printf("MR | fre : %-5dhz | speed : %-5ld | pwm : %s\r\n", currentFreq, speedR, formatPWM(pwmR).c_str());
    }
}