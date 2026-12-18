#include <Arduino.h>
#include "cfg-pinIO.h"
#include "motor_driver.h"
#include "cfg-readECD.h"
#include "cfg-pathfinder.h"
#include "cfg-control.h"
#include "cfg-wifi.h"
#include "cfg-web.h"

WebServer server(80);

// --- CẤP PHÁT BỘ NHỚ BIẾN TOÀN CỤC ---
volatile long countA = 0;
volatile long countB = 0;

// ĐƯA NỘI DUNG 2 HÀM NGẮT VỀ ĐÂY ĐỂ TRÁNH LỖI DANGEROUS RELOCATION
void IRAM_ATTR ISR_A() { (digitalRead(ENC_A_B)) ? countA++ : countA--; }
void IRAM_ATTR ISR_B() { (digitalRead(ENC_B_B)) ? countB++ : countB--; }

// ========================================================
// CẤP PHÁT BỘ NHỚ THỰC TẾ CHO CÁC BIẾN EXTERN TOÀN CỤC
// ========================================================

int obstacleMap[MAX_GRID][MAX_GRID] = {0};
int waveMap[MAX_GRID][MAX_GRID];

int totalWaypoints = 0;
int currentTargetIndex = 0;
bool isPathRunning = false;
Node pathList[50];
Node finalPath[200];
int finalPathLen = 0;
int pathIdx = 0;

float robot_X = 0, robot_Y = 0, robot_Theta = 0;

// Hệ thống Điều khiển Vòng kín
hw_timer_t *timer = NULL;
PID_State pidL = {2.0, 0.05, 0.1, 0, 0}; // Động cơ Trái (0)
PID_State pidR = {2.0, 0.05, 0.1, 0, 0}; // Động cơ Phải (1)

// ========================================================
// NGẮT THỜI GIAN THỰC ĐIỀU KHIỂN AGV (50Hz - 20ms)
// ========================================================
void IRAM_ATTR onTimer() {
    if (isPathRunning && pathIdx < finalPathLen) {
        // 1. Tính PID dựa trên khoảng cách tới finalPath[pathIdx]
        // 2. setMotor(0, toc_do_trai); setMotor(1, toc_do_phai);
    } else {
        setMotor(0, 0); setMotor(1, 0); // Dừng xe
    }
}

void setup() {
    Serial.begin(115200);
    
    initPinIO();
    initEncoders();
    initMotorDriver();
    
    // Cấu hình Ngắt phần cứng Timer (Chu kỳ 20ms = 20000us)
    timer = timerBegin(0, 80, true);
    timerAttachInterrupt(timer, &onTimer, true);
    timerAlarmWrite(timer, 20000, true);
    timerAlarmEnable(timer);
    
    setupWiFi();
    setupWeb();
    
    Serial.println("[SYSTEM] AGV Core System is Online!");
}

void loop() {
    // Để vòng lặp cho luồng mạng, tuyệt đối không cho delay() vào đây
    server.handleClient();
}