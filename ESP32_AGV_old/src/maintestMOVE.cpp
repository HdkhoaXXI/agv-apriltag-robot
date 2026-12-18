#include <Arduino.h>
#include <Wire.h>
#include <WebServer.h>
#include <ArduinoJson.h> // Thư viện xử lý chuỗi Json, hãy chắc chắn đã có trong lib_deps

#include "cfg-pinio.h"
#include "cfg-wifi.h"

// --- Cấu hình MPU6050 ---
#define SDA_PIN 21
#define SCL_PIN 22
#define MPU_ADDR 0x68
unsigned long lastReadTime = 0;
int scanInterval = 250; // Chu kỳ mặc định 250ms
float AcX, AcY, AcZ, GyX, GyY, GyZ;

// --- WebServer ---
WebServer server(80);

// --- Giao diện Web HTML/JS (Nhúng trực tiếp) ---
const char html_page[] PROGMEM = R"rawliteral(
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8"> 
    <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no">
    <title>AGV Web Control</title>
    <style>
        body { font-family: Arial; text-align: center; background: #222; color: #fff; margin-top: 20px; }
        .box { background: #333; margin: 10px auto; padding: 15px; border-radius: 8px; width: 90%; max-width: 500px; }
        .val { font-size: 1.2em; font-weight: bold; color: #00ffcc; }
        input[type=range] { width: 80%; margin: 15px 0; }
        button { padding: 10px 20px; font-weight: bold; cursor: pointer; }
    </style>
</head>
<body>
    <h2>AGV 3 BÁNH - CONTROL PANEL</h2>
    
    <div class="box">
        <h3>MPU6050 DATA</h3>
        <p>Accel (g): X: <span class="val" id="ax">0</span> | Y: <span class="val" id="ay">0</span> | Z: <span class="val" id="az">0</span></p>
        <p>Gyro (deg/s): X: <span class="val" id="gx">0</span> | Y: <span class="val" id="gy">0</span> | Z: <span class="val" id="gz">0</span></p>
        <hr>
        <label>Chu kỳ đọc (ms): </label>
        <input type="number" id="cycle" value="250" style="width: 70px;">
        <button onclick="updateCycle()">Cập nhật</button>
    </div>

    <div class="box">
        <h3>MOTOR CONTROL</h3>
        <label>Động cơ TRÁI (L): <span id="valL">0</span>%</label><br>
        <input type="range" id="slL" min="-100" max="100" value="0" oninput="updateUI(); sendMotor()"><br>
        
        <label>Động cơ PHẢI (R): <span id="valR">0</span>%</label><br>
        <input type="range" id="slR" min="-100" max="100" value="0" oninput="updateUI(); sendMotor()"><br>
        
        <button onclick="stopAll()" style="background: red; color: white;">DỪNG KHẨN CẤP</button>
    </div>

    <script>
        let timerId;
        let currentCycle = 250;

        function updateUI() {
            document.getElementById('valL').innerText = document.getElementById('slL').value;
            document.getElementById('valR').innerText = document.getElementById('slR').value;
        }

        function stopAll() {
            document.getElementById('slL').value = 0;
            document.getElementById('slR').value = 0;
            updateUI();
            sendMotor();
        }

        function sendMotor() {
            let l = document.getElementById('slL').value;
            let r = document.getElementById('slR').value;
            fetch(`/motor?l=${l}&r=${r}`);
        }

        function updateCycle() {
            currentCycle = document.getElementById('cycle').value;
            fetch(`/cycle?val=${currentCycle}`);
            clearInterval(timerId);
            timerId = setInterval(fetchData, currentCycle);
        }

        function fetchData() {
            fetch('/data').then(res => res.json()).then(data => {
                document.getElementById('ax').innerText = data.ax;
                document.getElementById('ay').innerText = data.ay;
                document.getElementById('az').innerText = data.az;
                document.getElementById('gx').innerText = data.gx;
                document.getElementById('gy').innerText = data.gy;
                document.getElementById('gz').innerText = data.gz;
            });
        }
        
        timerId = setInterval(fetchData, currentCycle);
    </script>
</body>
</html>
)rawliteral";

// --- Hàm ánh xạ PWM (Đưa trực tiếp vào để chạy độc lập) ---
int mapInputToDuty(int percent) {
    if (percent <= 0) return 0;
    if (percent > 100) percent = 100;
    return map(percent, 1, 100, 25, 125); 
}

// --- Hàm điều khiển Động cơ độc lập ---
void driveWheels(int speedL, int speedR) {
    // Ánh xạ % sang PWM (25-125)
    int pwmL = mapInputToDuty(abs(speedL));
    int pwmR = mapInputToDuty(abs(speedR));
    
    // Động cơ A (Trái)
    if (speedL > 0) {
        analogWrite(MOTOR_A_IN1, pwmL);
        analogWrite(MOTOR_A_IN2, 0);
    } else if (speedL < 0) {
        analogWrite(MOTOR_A_IN1, 0);
        analogWrite(MOTOR_A_IN2, pwmL);
    } else {
        analogWrite(MOTOR_A_IN1, 0);
        analogWrite(MOTOR_A_IN2, 0);
    }

    // Động cơ B (Phải)
    if (speedR > 0) {
        analogWrite(MOTOR_B_IN1, pwmR);
        analogWrite(MOTOR_B_IN2, 0);
    } else if (speedR < 0) {
        analogWrite(MOTOR_B_IN1, 0);
        analogWrite(MOTOR_B_IN2, pwmR);
    } else {
        analogWrite(MOTOR_B_IN1, 0);
        analogWrite(MOTOR_B_IN2, 0);
    }
}

// --- Các hàm định tuyến WebServer ---
void handleRoot() {
    server.send(200, "text/html", html_page);
}

void handleData() {
    String json = "{\"ax\":\"" + String(AcX, 2) + "\",\"ay\":\"" + String(AcY, 2) + "\",\"az\":\"" + String(AcZ, 2) + 
                  "\",\"gx\":\"" + String(GyX, 2) + "\",\"gy\":\"" + String(GyY, 2) + "\",\"gz\":\"" + String(GyZ, 2) + "\"}";
    server.send(200, "application/json", json);
}

void handleMotor() {
    if (server.hasArg("l") && server.hasArg("r")) {
        int l = server.arg("l").toInt();
        int r = server.arg("r").toInt();
        driveWheels(l, r);
        Serial.printf("[MOTOR] L: %d%% | R: %d%%\n", l, r);
    }
    server.send(200, "text/plain", "OK");
}

void handleCycle() {
    if (server.hasArg("val")) {
        scanInterval = server.arg("val").toInt();
        Serial.printf("[SYSTEM] Doi chu ky MPU: %d ms\n", scanInterval);
    }
    server.send(200, "text/plain", "OK");
}

void setupMPU() {
    Wire.beginTransmission(MPU_ADDR);
    Wire.write(0x6B); Wire.write(0x00); 
    Wire.endTransmission(true);
}

void setup() {
    Serial.begin(115200);
    
    // 1. Khởi tạo chân Motor & Encoder
    initPinIO();

    // 2. Khởi tạo MPU6050
    Wire.begin(SDA_PIN, SCL_PIN);
    Wire.setClock(400000);
    setupMPU();
    
    // 3. Thiết lập mạng WiFi (SSID: <WIFI_SSID_CU>)
    setupWiFi();
    
    // 4. Khởi động WebServer
    server.on("/", handleRoot);
    server.on("/data", handleData);
    server.on("/motor", handleMotor);
    server.on("/cycle", handleCycle);
    server.begin();
    
    Serial.println("[SYSTEM] He thong da san sang!");
}

void loop() {
    // Duy trì máy chủ Web
    server.handleClient();

    // Đọc MPU6050 định kỳ không rẽ nhánh
    if (millis() - lastReadTime >= scanInterval) {
        lastReadTime = millis();
        
        Wire.beginTransmission(MPU_ADDR);
        Wire.write(0x3B);  
        Wire.endTransmission(false);
        Wire.requestFrom((uint16_t)MPU_ADDR, (uint8_t)14, true);  

        if (Wire.available() == 14) {
            int16_t rawAcX = Wire.read() << 8 | Wire.read();
            int16_t rawAcY = Wire.read() << 8 | Wire.read();
            int16_t rawAcZ = Wire.read() << 8 | Wire.read();
            Wire.read(); Wire.read(); // Bỏ qua nhiệt độ
            int16_t rawGyX = Wire.read() << 8 | Wire.read();
            int16_t rawGyY = Wire.read() << 8 | Wire.read();
            int16_t rawGyZ = Wire.read() << 8 | Wire.read();

            AcX = rawAcX / 16384.0; AcY = rawAcY / 16384.0; AcZ = rawAcZ / 16384.0;
            GyX = rawGyX / 131.0; GyY = rawGyY / 131.0; GyZ = rawGyZ / 131.0;
        }
    }
}