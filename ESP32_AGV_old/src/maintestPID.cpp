#include <Arduino.h>
#include <WebServer.h>
#include <ArduinoJson.h>
#include <Preferences.h>

#include "cfg-HWdata.h"
#include "cfg-pinIO.h"
#include "cfg-motor.h"
#include "cfg-PID.h"
#include "cfg-wifi.h"
#include "cfg-readECD.h" 
#include "cfg-webUI.h"

// --- THÔNG SỐ ĐỘNG CƠ (Sẽ được ghi đè từ Web) ---
uint32_t pwmFreq = 2000; // Tần số mặc định phòng hờ là 2kHz
float pprL = 440.0, pprR = 430.0;
float maxRpmL = 160.0, maxRpmR = 160.0;

// --- BIẾN TRACKING REAL-TIME ---
int livePwmL = 0, livePwmR = 0;
float liveRpmL = 0, liveRpmR = 0; // Đổi sang đơn vị RPM
float targetPctL = 0, targetPctR = 0;
long lastPulseL = 0, lastPulseR = 0;
unsigned long lastPIDTime = 0;
PID_State pidStateL, pidStateR;

// Xóa hoàn toàn biến isCalibrating và các hàm liên quan đến tìm Min PWM.
// Chốt cứng giá trị Deadband dựa trên log thực tế:
int deadbandL = 15; 
int deadbandR = 10;
// --- PHỤC HỒI BIẾN CẤU HÌNH ---
PID_Params pidConfig; 
MotorLimits mLimits;
WebServer server(80);
Preferences preferences;

// Trạng thái hệ thống
bool isCalibrating = false;

// ==========================================
// THUẬT TOÁN DÒ VÙNG CHẾT (CÓ REAL-TIME MONITOR)
// ==========================================
int findMinPWM(int motorPin1, int motorPin2, volatile long &encoderPulse) {
    int pwmTest = 120; 
    int minValid = 120;
    
    Serial.printf("\n[CALIB] Dang do Motor Pin %d...\n", motorPin1);
    writeRawPWM(motorPin1, motorPin2, pwmTest);
    delay(500); 
    
    while (pwmTest > 0) {
        server.handleClient(); 
        
        long startPulse = encoderPulse;
        writeRawPWM(motorPin1, motorPin2, pwmTest);
        
        // Cập nhật PWM lên Web
        if (motorPin1 == MOTOR_A_IN1) livePwmL = pwmTest;
        else livePwmR = pwmTest;

        delay(200); 
        
        long delta = abs(encoderPulse - startPulse);
        
        // Tính tốc độ (Xung / 0.2 giây = Xung/giây) và cập nhật lên Web
        float currentSpeed = delta / 0.2;
        if (motorPin1 == MOTOR_A_IN1) liveRpmL = currentSpeed;
        else liveRpmR = currentSpeed;
        
        Serial.printf("  - Test PWM: %d | Xung: %ld | Spd: %.1f pls/s\n", pwmTest, delta, currentSpeed);
        
        if (delta > 2) {
            minValid = pwmTest;
            pwmTest -= 5; 
        } else {
            break; 
        }
    }
    
    writeRawPWM(motorPin1, motorPin2, 0); 
    
    // Reset thông số khi dừng
    if (motorPin1 == MOTOR_A_IN1) { livePwmL = 0; liveRpmL = 0; }
    else { livePwmR = 0; liveRpmR = 0; }
    
    delay(500);
    return minValid + 5; 
}

// ==========================================
// CÁC HÀM WEB ROUTING
// ==========================================
void handleRoot() { server.send(200, "text/html", html_page); }

void handleSetPID() {
    float p = server.arg("p").toFloat();
    float i = server.arg("i").toFloat();
    float d = server.arg("d").toFloat();

    // Lọc cứng: Nếu nhỏ hơn 0 thì ép về 0.0
    pidConfig.Kp = (p < 0.0f) ? 0.0f : p;
    pidConfig.Ki = (i < 0.0f) ? 0.0f : i;
    pidConfig.Kd = (d < 0.0f) ? 0.0f : d;

    // Lưu vào Flash bộ số an toàn đã được lọc
    preferences.putFloat("Kp", pidConfig.Kp);
    preferences.putFloat("Ki", pidConfig.Ki);
    preferences.putFloat("Kd", pidConfig.Kd);

    server.send(200, "text/plain", "OK");
}

void handleSetParams() {
    float pL = server.arg("pL").toFloat();
    float pR = server.arg("pR").toFloat();
    float mL = server.arg("mL").toFloat();
    float mR = server.arg("mR").toFloat();

    // Thông số cơ khí phải lớn hơn hoặc bằng 1.0
    pprL = (pL < 1.0f) ? 1.0f : pL;
    pprR = (pR < 1.0f) ? 1.0f : pR;
    maxRpmL = (mL < 1.0f) ? 1.0f : mL;
    maxRpmR = (mR < 1.0f) ? 1.0f : mR;

    preferences.putFloat("pprL", pprL);
    preferences.putFloat("pprR", pprR);
    preferences.putFloat("maxL", maxRpmL);
    preferences.putFloat("maxR", maxRpmR);
    preferences.putUInt("pwmFreq", pwmFreq);

    server.send(200, "text/plain", "OK");
}
void handleSetFreq() {
    uint32_t reqFreq = server.arg("f").toInt();
    
    // Tường lửa bảo vệ biên độ tần số
    if (reqFreq < 100) reqFreq = 100;   // Tránh tần số quá thấp gây giật cơ khí kêu cạch cạch
    if (reqFreq > 20000) reqFreq = 20000; // Tránh tần số quá cao vượt ngưỡng đáp ứng của Opto/MOSFET

    // === CHUỖI KHÓA AN TOÀN ĐỘNG CƠ ===
    // 1. Ép tất cả các biến mục tiêu về 0 ngay lập tức
    targetPctL = 0; targetPctR = 0;
    pidStateL.integral = 0; pidStateR.integral = 0;
    
    // 2. Cắt điện trực tiếp ra chân phần cứng GPIO
    driveHardware(0, 0); 
    livePwmL = 0; livePwmR = 0;

    // 3. Trễ 40ms (bằng đúng 2 chu kỳ vòng lặp) để đảm bảo GPIO đã thực sự tĩnh lặng hoàn toàn
    delay(40); 

    // 4. Áp dụng tần số mới vào Timer ngoại vi của ESP32
    // CHÚ Ý: Bạn kiểm tra xem Unit và Timer cấu hình động cơ trong file cfg-motor.h tên là gì nhé.
    // Ở đây mình lấy chuẩn chung là Unit 0, Timer 0.
    mcpwm_set_frequency(MCPWM_UNIT_0, MCPWM_TIMER_0, reqFreq); 

    // 5. Cập nhật trạng thái và lưu vĩnh viễn vào bộ nhớ Flash
    pwmFreq = reqFreq;
    preferences.putUInt("pwmFreq", pwmFreq);

    server.send(200, "text/plain", "OK");
}
void handleData() {
    String json = "{\"kp\":" + String(pidConfig.Kp, 3) + ",\"ki\":" + String(pidConfig.Ki, 3) + ",\"kd\":" + String(pidConfig.Kd, 3) + 
                  ",\"pwmL\":" + String(livePwmL) + ",\"pwmR\":" + String(livePwmR) + 
                  ",\"spdL\":" + String(liveRpmL, 1) + ",\"spdR\":" + String(liveRpmR, 1) +
                  ",\"pulseL\":" + String(pulseCountL) + ",\"pulseR\":" + String(pulseCountR) +
                  ",\"pprL\":" + String(pprL) + ",\"pprR\":" + String(pprR) +
                  ",\"maxL\":" + String(maxRpmL) + ",\"maxR\":" + String(maxRpmR) +
                  ",\"tgtL\":" + String(targetPctL) + ",\"tgtR\":" + String(targetPctR) +
                  ",\"hz\":" + String(pwmFreq) + "}"; // <--- THÊM DÒNG NÀY VÀO ĐÂY
    server.send(200, "application/json", json);
}


void handleSetMotor() {
    targetPctL = server.arg("L").toFloat();
    targetPctR = server.arg("R").toFloat();
    server.send(200, "text/plain", "OK");
}

// ==========================================
// SETUP & LOOP
// ==========================================
void setup() {
    Serial.begin(115200);
    initPinIO();
    initEncoder(); 
    initMotorMCPWM();
    
    // Khôi phục dữ liệu từ Flash Memory
    // Đọc thông số cơ khí đã lưu
    preferences.begin("agv_data", false); // Tên không gian lưu trữ của bạn
    //preferences.clear();  //Quét sạch bộ nhớ cũ
    pwmFreq = preferences.getUInt("pwmFreq", 2000);
    pprL = preferences.getFloat("pprL", 440.0);
    pprR = preferences.getFloat("pprR", 430.0);
    maxRpmL = preferences.getFloat("maxL", 160.0);
    maxRpmR = preferences.getFloat("maxR", 160.0);
    mLimits.minPwmL = 15;
    mLimits.minPwmR = 10;
    pidConfig.Kp = preferences.getFloat("Kp", 1.0);
    pidConfig.Ki = preferences.getFloat("Ki", 2.5);
    pidConfig.Kd = preferences.getFloat("Kd", 0.0);
    
    setupWiFi();
    
    server.on("/", handleRoot);
    server.on("/data", handleData);
    server.on("/setPID", handleSetPID);
    server.on("/setMotor", handleSetMotor);
    server.on("/setParams", handleSetParams);
    server.on("/setFreq", handleSetFreq);
    server.begin();
    pulseCountL = 0; 
    pulseCountR = 0;
    Serial.println("[SYSTEM] He thong Tuning san sang!");
}

void loop() {
    server.handleClient(); // Xử lý request từ Web (Non-blocking)
    
    // --- VÒNG LẶP ĐIỀU KHIỂN PID (20ms) ---
    unsigned long currentMillis = millis();
    if (currentMillis - lastPIDTime >= 20) {
        float dt = (currentMillis - lastPIDTime) / 1000.0;
        lastPIDTime = currentMillis;

        // ==========================================
        // 1. ĐỌC ENCODER & LỌC NHIỄU (Bắt buộc giữ)
        // ==========================================
        long currentPulseL, currentPulseR;
        noInterrupts();
        currentPulseL = pulseCountL; currentPulseR = pulseCountR;
        interrupts(); 

        long deltaL = currentPulseL - lastPulseL;
        long deltaR = currentPulseR - lastPulseR;
        lastPulseL = currentPulseL; lastPulseR = currentPulseR;
    
        float rawRpmL = ((float)deltaL / dt) * 60.0 / pprL; 
        float rawRpmR = ((float)deltaR / dt) * 60.0 / pprR;

        static float filteredRpmL = 0, filteredRpmR = 0;
        float alpha = 0.4; 
        filteredRpmL = (alpha * rawRpmL) + ((1.0 - alpha) * filteredRpmL);
        filteredRpmR = (alpha * rawRpmR) + ((1.0 - alpha) * filteredRpmR);

        liveRpmL = filteredRpmL; 
        liveRpmR = filteredRpmR;

        // ==========================================
        // 2. PID THUẦN TÚY (PURE PID CORE)
        // ==========================================
        // Đổi / 100.0 thành / 255.0 để tương thích với UI mới
        float targetRpmL = (targetPctL / 255.0) * maxRpmL; 
        float targetRpmR = (targetPctR / 255.0) * maxRpmR;
        
        float finalPctL = 0, finalPctR = 0;

        // Cầu dao: Nếu thanh trượt = 0 thì tắt máy, xả màng lọc tích phân (Anti-Windup)
        if (targetPctL == 0 && targetPctR == 0) {
            pidStateL.integral = 0; 
            pidStateR.integral = 0;
            finalPctL = 0; 
            finalPctR = 0;
        } else {
            // KHÔNG Feed-forward, KHÔNG Ramping. PID gánh 100% khối lượng công việc!
            finalPctL = computePID(pidStateL, targetRpmL, liveRpmL, dt, pidConfig.Kp, pidConfig.Ki, pidConfig.Kd);
            finalPctR = computePID(pidStateR, targetRpmR, liveRpmR, dt, pidConfig.Kp, pidConfig.Ki, pidConfig.Kd);
        }

        // ==========================================
        // 3. XUẤT TÍN HIỆU ĐIỀU KHIỂN
        // ==========================================
        // Giới hạn biên độ an toàn
        if (finalPctL > 100) finalPctL = 100; if (finalPctL < -100) finalPctL = -100;
        if (finalPctR > 100) finalPctR = 100; if (finalPctR < -100) finalPctR = -100;

        // Quy đổi % sang PWM (-255 đến 255)
        int pwmOutL = (finalPctL / 100.0) * 255;
        int pwmOutR = (finalPctR / 100.0) * 255;

        // Ghi nhận Monitor và xuất chân tín hiệu
        livePwmL = pwmOutL; 
        livePwmR = pwmOutR;
        driveHardware(pwmOutL, pwmOutR);
    }
}