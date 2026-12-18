#include <Arduino.h>
#include "cfg-pinIO.h"

// Biến đếm xung Encoder bare-metal
volatile long countL = 0;
volatile long countR = 0;

// Cấu hình hệ thống
int dpiL = 0, dpiR = 0;
bool isEcdConfigured = false;

// Trạng thái điều khiển động cơ
enum MotorMode { IDLE, CONTINUOUS, ONE_TURN };
MotorMode currentMode = IDLE;

int pwmL = 0, pwmR = 0;
long startCountL = 0, startCountR = 0;
bool motorL_Done = false;
bool motorR_Done = false;

// --- ISR: ĐỌC THANH GHI SIÊU TỐC ---
void IRAM_ATTR ISR_L() {
    bool dir = (GPIO.in1.val >> 7) & 0x01; // Chân 39
    dir ? countL++ : countL--;
}

void IRAM_ATTR ISR_R() {
    bool dir = (GPIO.in1.val >> 3) & 0x01; // Chân 35
    dir ? countR++ : countR--;
}

// --- LOGIC KHÓA CẦU H AN TOÀN ---
void safeMotorWrite(int pin1, int pin2, int pwmVal) {
    if (pwmVal > 0) {
        if (pwmVal > 255) pwmVal = 255;
        analogWrite(pin2, 0); 
        analogWrite(pin1, pwmVal);
    } else if (pwmVal < 0) {
        pwmVal = abs(pwmVal);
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
    currentMode = IDLE;
    pwmL = 0; pwmR = 0;
}

// --- BỘ KIỂM TRA & BÓC TÁCH CÚ PHÁP KHẮT KHE (STRICT PARSER) ---
bool parsePWM(String s, int &pwmOut) {
    s.trim();
    if (s.length() < 2) return false; // Phải có ít nhất 1 ký tự chiều và 1 con số
    
    char dir = s.charAt(0);
    if (dir != 'a' && dir != 'b') return false; // Chỉ chấp nhận 'a' hoặc 'b'
    
    String numStr = s.substring(1);
    for (int i = 0; i < numStr.length(); i++) {
        if (!isDigit(numStr.charAt(i))) return false; // Quét xem có ký tự lạ không
    }
    
    int val = numStr.toInt();
    if (val > 255) val = 255; // Giới hạn an toàn

    pwmOut = (dir == 'b') ? -val : val; // 'a' là tiến (+), 'b' là lùi (-)
    return true;
}

bool parseDPI(String s, int &dpiOut) {
    s.trim();
    if (s.length() == 0) return false;
    for (int i = 0; i < s.length(); i++) {
        if (!isDigit(s.charAt(i))) return false;
    }
    dpiOut = s.toInt();
    return (dpiOut > 0);
}

void setup() {
    Serial.begin(115200);
    initPinIO();
    analogWriteFrequency(1000); 

    attachInterrupt(digitalPinToInterrupt(36), ISR_L, RISING);
    attachInterrupt(digitalPinToInterrupt(34), ISR_R, RISING);

    Serial.println("\r\n=========================================");
    Serial.println("         AGV MOTOR TUNING TERMINAL       ");
    Serial.println("=========================================");
    Serial.println("se dpiecdL dpiecdR (vd: se 300 300)");
    Serial.println("s1c a/bpwmML a/bpwmMR  (vd: s1c a34 b55)");
    Serial.println("sct a/bpwmML a/bpwmMR  (vd: sct b44 b67)");
    Serial.println("note : apwm - tien | bpwm - lui");
    Serial.println("=========================================");
    Serial.print("AGV-TUNING> ");
}

void loop() {
    if (Serial.available()) {
        String input = Serial.readStringUntil('\n');
        input.trim();
        if (input.length() == 0) return;

        // Đếm số lượng dấu cách để bắt buộc form chuẩn (3 thành phần)
        int space1 = input.indexOf(' ');
        int space2 = input.indexOf(' ', space1 + 1);
        int space3 = input.indexOf(' ', space2 + 1);

        String cmd = (space1 == -1) ? input : input.substring(0, space1);

        if (cmd == "stop") {
            emergencyStop();
            Serial.println("\r\n[STOP] Da dung dong co an toan.");
        } 
        // Nếu không phải lệnh stop, bắt buộc cú pháp phải có đúng 2 dấu cách
        else if (space1 == -1 || space2 == -1 || space3 != -1) {
            Serial.println("\r\n[LOI] Cu phap sai! Phai co dung 3 thanh phan cach nhau 1 dau cach.");
        } 
        else if (cmd == "se") {
            int dL = 0, dR = 0;
            if (parseDPI(input.substring(space1 + 1, space2), dL) && 
                parseDPI(input.substring(space2 + 1), dR)) {
                dpiL = dL;
                dpiR = dR;
                isEcdConfigured = true;
                Serial.printf("\r\n[OK] DPI Da luu -> Trai: %d | Phai: %d\r\n", dpiL, dpiR);
            } else {
                Serial.println("\r\n[LOI] Thong so DPI khong hop le (chi nhan so nguyen duong)!");
            }
        } 
        else if (cmd == "s1c" || cmd == "sct") {
            if (!isEcdConfigured) {
                Serial.println("\r\n[LOI] Bat buoc phai cai dat DPI (lenh 'se') truoc khi chay motor!");
            } else {
                int pL = 0, pR = 0;
                if (parsePWM(input.substring(space1 + 1, space2), pL) && 
                    parsePWM(input.substring(space2 + 1), pR)) {
                    
                    pwmL = pL; pwmR = pR;
                    startCountL = countL;
                    startCountR = countR;
                    motorL_Done = false;
                    motorR_Done = false;

                    currentMode = (cmd == "s1c") ? ONE_TURN : CONTINUOUS;
                    
                    safeMotorWrite(MOTOR_A_IN1, MOTOR_A_IN2, pwmL);
                    safeMotorWrite(MOTOR_B_IN1, MOTOR_B_IN2, pwmR);
                    
                    Serial.println(); // Dọn chỗ xuất log động
                } else {
                    Serial.println("\r\n[LOI] Thong so PWM sai cu phap! Phai bat dau bang 'a' hoac 'b' kem theo so (VD: a150).");
                }
            }
        } 
        else {
            Serial.println("\r\n[LOI] Lenh khong ton tai! Chi dung 'se', 's1c', 'sct' hoac 'stop'.");
        }

        if (currentMode == IDLE) Serial.print("AGV-TUNING> ");
    }

    // --- LOGIC XUẤT LOG CHẬM LẠI (250ms) ---
    static unsigned long lastLog = 0;
    if (currentMode != IDLE && (millis() - lastLog >= 250)) {
        lastLog = millis();

        if (currentMode == ONE_TURN) {
            if (abs(countL - startCountL) >= dpiL) { safeMotorWrite(MOTOR_A_IN1, MOTOR_A_IN2, 0); motorL_Done = true; }
            if (abs(countR - startCountR) >= dpiR) { safeMotorWrite(MOTOR_B_IN1, MOTOR_B_IN2, 0); motorR_Done = true; }
            if (motorL_Done && motorR_Done) currentMode = IDLE;
        }

        // Định dạng log giữ nguyên dấu +/- để đồng nhất tính chất vật lý của vector
        Serial.print("\033[2F\033[K");
        Serial.printf("ML | dpi : %-4d | xung : %-6ld | pwm : %s%d\r\n", dpiL, countL, (pwmL >= 0 && currentMode != IDLE && !motorL_Done) ? "+" : "", motorL_Done ? 0 : pwmL);
        Serial.print("\033[K");
        Serial.printf("MR | dpi : %-4d | xung : %-6ld | pwm : %s%d\r\n", dpiR, countR, (pwmR >= 0 && currentMode != IDLE && !motorR_Done) ? "+" : "", motorR_Done ? 0 : pwmR);

        if (currentMode == IDLE) Serial.print("AGV-TUNING> ");
    }
}