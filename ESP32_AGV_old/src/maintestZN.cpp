#include <Arduino.h>
#include <WebServer.h>
#include <ArduinoJson.h>
#include <Preferences.h>

#include "cfg-data.h"
#include "cfg-pinIO.h"
#include "cfg-motor.h"
#include "cfg-PID.h"
#include "cfg-wifi.h"
#include "cfg-readECD.h" 

// --- THÔNG SỐ ĐỘNG CƠ (Sẽ được ghi đè từ Web) ---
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
// GIAO DIỆN WEB (HTML/JS)
// ==========================================
const char html_page[] PROGMEM = R"rawliteral(
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1">
    <title>AGV AUTO-TUNE SCADA</title>
    <style>
        body { font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background: #0a0a0a; color: #e0e0e0; margin: 0; padding: 20px; box-sizing: border-box; }
        h2 { text-align: center; color: #fff; letter-spacing: 4px; margin-top: 0; text-shadow: 0 0 10px #00e676; }
        
        .dashboard { display: flex; flex-direction: column; gap: 30px; width: 100%; max-width: 1600px; margin: 0 auto; box-sizing: border-box; }
        
        /* --- SÂN KHẤU (Đồ thị trung tâm) --- */
        .stage-panel { 
            background: radial-gradient(circle at top, #1a1a24 0%, #121212 80%); 
            padding: 25px; border-radius: 12px; 
            box-shadow: 0 10px 30px rgba(0,0,0,0.8), 0 -2px 15px rgba(0, 230, 118, 0.1); 
            border: 1px solid #2a2a35; 
        }
        
        .plot-container { display: flex; gap: 20px; margin-top: 10px; width: 100%; box-sizing: border-box; }
        .plot-box { flex: 1; width: 50%; background: #000; padding: 10px; border-radius: 8px; border: 1px solid #333; }
        canvas { width: 100% !important; height: 350px !important; }
        .legend { font-size: 0.9em; text-align: center; padding: 8px; color: #aaa; }
        
        /* Khối thống kê */
        .grid-6 { display: grid; grid-template-columns: repeat(6, 1fr); gap: 15px; margin-top: 20px; }
        .grid-item { background: #0d0d0d; padding: 15px; border-radius: 8px; text-align: center; border: 1px solid #222; font-size: 1.1em; }
        .grid-item .val { font-size: 1.9em; display: block; margin-top: 8px; text-shadow: 0 0 8px currentColor; }
        
        /* --- KHÁN ĐÀI (Bảng phân tích Toán học) --- */
        .grandstand-panel { display: grid; grid-template-columns: 1.2fr 1fr 1fr; gap: 20px; }
        .control-box { background: #151515; padding: 20px; border-radius: 10px; border: 1px solid #222; border-top: 4px solid #444; }
        
        .val { color: #00e676; font-weight: bold; }
        input[type=number] { width: 80px; padding: 8px; font-size: 1.1em; font-weight: bold; background: #222; color: #ff9100; border: 1px solid #444; border-radius: 5px; text-align: center; }
        button { padding: 16px; font-size: 1.2em; font-weight: bold; cursor: pointer; border-radius: 6px; border: none; width: 100%; transition: 0.2s; margin-top: 15px; text-transform: uppercase; letter-spacing: 1px;}
        button:active { transform: scale(0.98); }
        .btn-tune { background: linear-gradient(45deg, #2979ff, #00e676); color: #000; box-shadow: 0 4px 15px rgba(0,230,118,0.3); }
        .btn-tune:disabled { background: #333; color: #666; cursor: not-allowed; box-shadow: none; }
        
        .result-panel { background: #0d0d0d; padding: 15px; border-radius: 8px; border: 1px solid #333; min-height: 200px; font-size: 1.1em; line-height: 1.6; }
        .result-panel h4 { margin-top: 0; color: #aaa; border-bottom: 1px dashed #444; padding-bottom: 10px; }
        .math-text { font-family: 'Courier New', Courier, monospace; color: #e0e0e0; }
        .highlight { color: #00e676; font-weight: bold; font-size: 1.2em; }
    </style>
</head>
<body>
    <h2>🚀 AGV SCADA & AUTO-TUNE STATION</h2>
    <div class="dashboard">
        
        <div class="stage-panel">
            <div style="display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #333; padding-bottom: 10px;">
                <h3 style="margin: 0; color: #fff; letter-spacing: 1px;">📡 REAL-TIME RESPONSE</h3>
                <div>
                    <label style="font-size: 1em; color: #aaa;">Tốc độ quét Web (ms): </label>
                    <input type="number" id="cycle" value="100" style="width: 70px; padding: 5px; background: #000; color: #00e676;" readonly>
                </div>
            </div>
            
            <div class="plot-container">
                <div class="plot-box"><h4 style="margin:5px; color:#aaa; text-align:center;">LEFT MOTOR</h4><canvas id="plotL"></canvas></div>
                <div class="plot-box"><h4 style="margin:5px; color:#aaa; text-align:center;">RIGHT MOTOR</h4><canvas id="plotR"></canvas></div>
            </div>
            <div class="legend"><span style="color:#ff3d00;">■ Lệnh PWM (%)</span> &nbsp;&nbsp;|&nbsp;&nbsp; <span style="color:#00e676;">■ Thực tế (RPM)</span></div>

            <div class="grid-6">
                <div class="grid-item">Tốc độ L<br><span class="val" id="spdL">0</span></div>
                <div class="grid-item">PWM L<br><span class="val" id="pwmL">0</span></div>
                <div class="grid-item">Xung L<br><span class="val" id="pulseL" style="color:#ff9100">0</span></div>
                <div class="grid-item">Tốc độ R<br><span class="val" id="spdR" style="color:#2979ff">0</span></div>
                <div class="grid-item">PWM R<br><span class="val" id="pwmR" style="color:#2979ff">0</span></div>
                <div class="grid-item">Xung R<br><span class="val" id="pulseR" style="color:#ff9100">0</span></div>
            </div>
        </div>

        <div class="grandstand-panel">
            
            <div class="control-box" style="border-top-color: #ff9100;">
                <h3 style="margin-top:0; color:#ff9100">⚡ STEP RESPONSE CONFIG</h3>
                <p style="color:#aaa; font-size:0.95em;">Hệ thống sẽ cấp một lực cố định, đo lường độ trễ và hằng số thời gian để tự nội suy PID bằng thuật toán Ziegler-Nichols (Open-Loop).</p>
                <div style="display: flex; justify-content: space-between; align-items: center; margin-top: 20px;">
                    <label style="font-size: 1.1em;">Bước nhảy Lực (%): </label>
                    <input type="number" id="stepU" value="80" max="100" min="20">
                </div>
                <div style="display: flex; justify-content: space-between; align-items: center; margin-top: 15px;">
                    <label style="font-size: 1.1em;">Thời gian Test (ms): </label>
                    <input type="number" id="stepTime" value="3000" step="500">
                </div>
                
                <button class="btn-tune" id="btnRun" onclick="runAutoTune()">▶ CHẠY AUTO-TUNE</button>
                <p id="tuneStatus" style="text-align:center; color:#aaa; font-weight:bold; margin-top:15px; font-size:1.1em;">Trạng thái: Sẵn sàng</p>
            </div>

            <div class="control-box" style="border-top-color: #00e676;">
                <h3 style="margin-top:0; color:#00e676">📊 THÔNG SỐ TOÁN HỌC (L)</h3>
                <div class="result-panel" id="resL">
                    <p style="text-align:center; color:#666; margin-top:50px;">Bấm nút chạy để lấy dữ liệu...</p>
                </div>
            </div>

            <div class="control-box" style="border-top-color: #2979ff;">
                <h3 style="margin-top:0; color:#2979ff">📊 THÔNG SỐ TOÁN HỌC (R)</h3>
                <div class="result-panel" id="resR">
                    <p style="text-align:center; color:#666; margin-top:50px;">Bấm nút chạy để lấy dữ liệu...</p>
                </div>
            </div>

        </div>
    </div>

    <script>
        let timerId; 
        const MAX_PTS = 80; // Hiển thị mượt hơn trên Web
        let histL = { spd: [], tgt: [] }, histR = { spd: [], tgt: [] };

        // --- BIẾN DÙNG CHO AUTOTUNE ---
        let isTuning = false;
        let tuneDataL = []; 
        let tuneDataR = [];
        let timeZero = 0;
        let appliedU = 0;

        function drawPlot(cvsId, dataHist, colorLine) {
            let cvs = document.getElementById(cvsId); let ctx = cvs.getContext("2d");
            cvs.width = cvs.clientWidth; cvs.height = cvs.clientHeight; 
            ctx.clearRect(0, 0, cvs.width, cvs.height);
            
            if (dataHist.spd.length === 0) return;
            let maxVal = Math.max(20, ...dataHist.spd.map(Math.abs), ...dataHist.tgt.map(Math.abs)) * 1.2;

            ctx.beginPath(); ctx.strokeStyle="#333"; ctx.lineWidth = 1; ctx.setLineDash([2, 4]); 
            ctx.moveTo(0, cvs.height/2); ctx.lineTo(cvs.width, cvs.height/2); 
            ctx.moveTo(0, cvs.height * 0.25); ctx.lineTo(cvs.width, cvs.height * 0.25);
            ctx.moveTo(0, cvs.height * 0.75); ctx.lineTo(cvs.width, cvs.height * 0.75);
            ctx.stroke(); ctx.setLineDash([]); 

            ctx.fillStyle = "#888"; ctx.font = "14px Arial";
            ctx.fillText("+" + maxVal.toFixed(0), 5, 15); ctx.fillText("-" + maxVal.toFixed(0), 5, cvs.height - 5); ctx.fillText("0", 5, cvs.height/2 - 3);
            
            function plotLine(arr, color, isTarget) {
                ctx.beginPath(); ctx.strokeStyle = color; ctx.lineWidth = isTarget ? 2.0 : 3.5;
                for(let i=0; i<arr.length; i++) {
                    let x = i * (cvs.width / (MAX_PTS - 1));
                    let y = cvs.height/2 - (arr[i] / maxVal) * (cvs.height/2);
                    if(i===0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
                }
                ctx.stroke();
            }
            plotLine(dataHist.tgt, "#ff3d00", true); plotLine(dataHist.spd, colorLine, false); 
        }

        // CHU TRÌNH ĐIỀU PHỐI AUTO-TUNE
        function runAutoTune() {
            appliedU = parseFloat(document.getElementById('stepU').value);
            let duration = parseInt(document.getElementById('stepTime').value);
            
            // 1. Dọn dẹp dữ liệu cũ, chuẩn bị bắt sóng
            tuneDataL = []; tuneDataR = [];
            isTuning = true;
            document.getElementById('btnRun').disabled = true;
            document.getElementById('tuneStatus').innerText = "ĐANG BƠM ĐIỆN VÀ GHI DỮ LIỆU...";
            document.getElementById('tuneStatus').style.color = "#ff3d00";
            
            // Ép trình duyệt quét tốc độ cao (40ms) để bắt được độ cong đồ thị
            clearInterval(timerId);
            document.getElementById('cycle').value = 40;
            timerId = setInterval(fetchData, 40);
            
            timeZero = Date.now();
            
            // 2. Ra lệnh bơm điện
            fetch(`/setMotor?L=${appliedU}&R=${appliedU}`);

            // 3. Đặt giờ cắt điện và phân tích
            setTimeout(() => {
                fetch(`/setMotor?L=0&R=0`); // Phanh lại
                isTuning = false;
                
                document.getElementById('tuneStatus').innerText = "ĐANG XỬ LÝ MA TRẬN...";
                document.getElementById('tuneStatus').style.color = "#ff9100";
                
                // Trả về tốc độ quét bình thường
                clearInterval(timerId);
                document.getElementById('cycle').value = 100;
                timerId = setInterval(fetchData, 100);

                // Kích hoạt bộ não phân tích
                setTimeout(processMath, 500); 
            }, duration);
        }

        // HÀM TOÁN HỌC ZIEGLER-NICHOLS
        function processMath() {
            let resL = calculateZN(tuneDataL, appliedU);
            let resR = calculateZN(tuneDataR, appliedU);

            renderOutput('resL', resL);
            renderOutput('resR', resR);

            document.getElementById('tuneStatus').innerText = "HOÀN THÀNH TÍNH TOÁN!";
            document.getElementById('tuneStatus').style.color = "#00e676";
            document.getElementById('btnRun').disabled = false;
        }

        function calculateZN(dataArray, deltaU) {
            if(dataArray.length < 10) return null;
            
            // Lọc nhiễu đoạn cuối để tìm Max RPM (Trung bình 10 mẫu cuối cùng trước khi phanh)
            let endSlice = dataArray.slice(-10);
            let sum = 0; endSlice.forEach(d => sum += d.rpm);
            let maxRpm = sum / endSlice.length;
            
            // 1. Độ lợi tĩnh (K)
            let K = maxRpm / deltaU;
            
            // 2. Tìm thời gian trễ (L) - Ngưỡng nhích bánh 5%
            let thresholdL = maxRpm * 0.05;
            let L = 0;
            for(let i=0; i<dataArray.length; i++) {
                if(dataArray[i].rpm >= thresholdL) { L = dataArray[i].t; break; }
            }
            if(L <= 0) L = 0.01; // Chống chia số 0

            // 3. Tìm hằng số thời gian (T) - Ngưỡng 63.2%
            let thresholdT = maxRpm * 0.632;
            let t_63 = 0;
            for(let i=0; i<dataArray.length; i++) {
                if(dataArray[i].rpm >= thresholdT) { t_63 = dataArray[i].t; break; }
            }
            let T = t_63 - L;
            if(T <= 0) T = 0.01;

            // 4. Lắp công thức PID Song Song (Independent PID)
            // Hệ PI (Chuyên trị tốc độ động cơ)
            let Kp_pi = (0.9 * T) / (K * L);
            let Ki_pi = Kp_pi / (3.3 * L);
            
            // Hệ PID (Full giảm xóc)
            let Kp_pid = (1.2 * T) / (K * L);
            let Ki_pid = Kp_pid / (2.0 * L);
            let Kd_pid = Kp_pid * 0.5 * L;

            return { maxRpm, K, L, T, PI: {p: Kp_pi, i: Ki_pi}, PID: {p: Kp_pid, i: Ki_pid, d: Kd_pid} };
        }

        function renderOutput(divId, math) {
            let el = document.getElementById(divId);
            if(!math) { el.innerHTML = "<p style='color:red'>Lỗi: Không đủ dữ liệu đồ thị!</p>"; return; }
            
            el.innerHTML = `
                <div class="math-text">
                    Vận tốc đỉnh (ΔPV): <span class="highlight">${math.maxRpm.toFixed(1)} RPM</span><br>
                    Độ lợi tĩnh (K)  : <span>${math.K.toFixed(3)}</span><br>
                    Thời gian trễ (L): <span style="color:#ff3d00">${math.L.toFixed(3)} s</span><br>
                    Hằng số t.gian(T): <span style="color:#2979ff">${math.T.toFixed(3)} s</span>
                </div>
                <h4>💡 THÔNG SỐ KHUYẾN NGHỊ:</h4>
                <div style="background:#1a1a1a; padding:10px; border-radius:6px; margin-bottom:10px; border-left:3px solid #ff9100;">
                    <span style="color:#aaa; font-size:0.9em;">Hệ PI (Phù hợp nhất cho Vận tốc)</span><br>
                    Kp = <span class="highlight">${math.PI.p.toFixed(3)}</span> | Ki = <span class="highlight">${math.PI.i.toFixed(3)}</span>
                </div>
                <div style="background:#1a1a1a; padding:10px; border-radius:6px; border-left:3px solid #2979ff;">
                    <span style="color:#aaa; font-size:0.9em;">Hệ PID (Kiểm soát gia tốc cứng)</span><br>
                    Kp = <span class="highlight">${math.PID.p.toFixed(3)}</span> | 
                    Ki = <span class="highlight">${math.PID.i.toFixed(3)}</span> | 
                    Kd = <span class="highlight">${math.PID.d.toFixed(3)}</span>
                </div>
            `;
        }

        function fetchData() {
            fetch('/data').then(res => res.json()).then(data => {
                document.getElementById('pwmL').innerText = data.pwmL; document.getElementById('pwmR').innerText = data.pwmR;
                document.getElementById('spdL').innerText = parseFloat(data.spdL).toFixed(1); 
                document.getElementById('spdR').innerText = parseFloat(data.spdR).toFixed(1);
                document.getElementById('pulseL').innerText = data.pulseL; document.getElementById('pulseR').innerText = data.pulseR;

                // Nếu đang trong chu kỳ Tune, mảng JS sẽ bí mật thu thập dữ liệu
                if(isTuning) {
                    let timeInSec = (Date.now() - timeZero) / 1000.0;
                    tuneDataL.push({t: timeInSec, rpm: parseFloat(data.spdL)});
                    tuneDataR.push({t: timeInSec, rpm: parseFloat(data.spdR)});
                }

                // Vẽ đồ thị UI
                histL.spd.push(data.spdL); histL.tgt.push(data.tgtL); // tgtL lúc này mang giá trị của thanh trượt PWM
                histR.spd.push(data.spdR); histR.tgt.push(data.tgtR);
                if(histL.spd.length > MAX_PTS) { histL.spd.shift(); histL.tgt.shift(); }
                if(histR.spd.length > MAX_PTS) { histR.spd.shift(); histR.tgt.shift(); }

                drawPlot('plotL', histL, "#00e676"); drawPlot('plotR', histR, "#2979ff");
            }).catch(err => console.log("Waiting..."));
        }
        
        window.onload = () => { fetchData(); timerId = setInterval(fetchData, 100); };
    </script>
</body>
</html>
)rawliteral";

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

void handleSetParams() {
    pprL = server.arg("pL").toFloat();
    pprR = server.arg("pR").toFloat();
    maxRpmL = server.arg("mL").toFloat();
    maxRpmR = server.arg("mR").toFloat();
    preferences.putFloat("pprL", pprL);
    preferences.putFloat("pprR", pprR);
    preferences.putFloat("maxL", maxRpmL);
    preferences.putFloat("maxR", maxRpmR);
    server.send(200, "text/plain", "OK");
}

void handleData() {
    String json = "{\"kp\":" + String(pidConfig.Kp, 3) + ",\"ki\":" + String(pidConfig.Ki, 3) + ",\"kd\":" + String(pidConfig.Kd, 3) + 
                  ",\"pwmL\":" + String(livePwmL) + ",\"pwmR\":" + String(livePwmR) + 
                  ",\"spdL\":" + String(liveRpmL, 1) + ",\"spdR\":" + String(liveRpmR, 1) +
                  ",\"pulseL\":" + String(pulseCountL) + ",\"pulseR\":" + String(pulseCountR) +
                  ",\"pprL\":" + String(pprL) + ",\"pprR\":" + String(pprR) +
                  ",\"maxL\":" + String(maxRpmL) + ",\"maxR\":" + String(maxRpmR) +
                  ",\"tgtL\":" + String(targetPctL) + ",\"tgtR\":" + String(targetPctR) + "}";
    server.send(200, "application/json", json);
}


void handleSetMotor() {
    targetPctL = server.arg("L").toFloat();
    targetPctR = server.arg("R").toFloat();
    server.send(200, "text/plain", "OK");
}

void handleSetPID() {
    pidConfig.Kp = server.arg("p").toFloat();
    pidConfig.Ki = server.arg("i").toFloat();
    pidConfig.Kd = server.arg("d").toFloat();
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
    pprL = preferences.getFloat("pprL", 440.0);
    pprR = preferences.getFloat("pprR", 430.0);
    maxRpmL = preferences.getFloat("maxL", 160.0);
    maxRpmR = preferences.getFloat("maxR", 160.0);
    mLimits.minPwmL = 15;
    mLimits.minPwmR = 10;
    pidConfig.Kp = preferences.getFloat("Kp", 0.0);
    pidConfig.Ki = preferences.getFloat("Ki", 0.0);
    pidConfig.Kd = preferences.getFloat("Kd", 0.0);
    
    setupWiFi();
    
    server.on("/", handleRoot);
    server.on("/data", handleData);
    server.on("/setPID", handleSetPID);
    server.on("/setMotor", handleSetMotor);
    server.on("/setParams", handleSetParams);
    server.begin();
    Serial.println("[SYSTEM] He thong Tuning san sang!");
}

void loop() {
    server.handleClient();
    
    unsigned long currentMillis = millis();
    if (currentMillis - lastPIDTime >= 20) {
        float dt = (currentMillis - lastPIDTime) / 1000.0;
        lastPIDTime = currentMillis;

        // 1. ĐỌC ENCODER VÀ TÍNH RPM (Giữ nguyên hoàn toàn)
        long currentPulseL, currentPulseR;
        noInterrupts();
        currentPulseL = pulseCountL;
        currentPulseR = pulseCountR;
        interrupts();

        long deltaL = currentPulseL - lastPulseL;
        long deltaR = currentPulseR - lastPulseR;
        lastPulseL = currentPulseL;
        lastPulseR = currentPulseR;
    
        float rawRpmL = ((float)deltaL / dt) * 60.0 / pprL;
        float rawRpmR = ((float)deltaR / dt) * 60.0 / pprR;

        // 2. LỌC NHIỄU EMA (Vẫn phải giữ để đồ thị mượt, dễ đọc thông số)
        static float filteredRpmL = 0;
        static float filteredRpmR = 0;
        float alpha = 0.4; 

        filteredRpmL = (alpha * rawRpmL) + ((1.0 - alpha) * filteredRpmL);
        filteredRpmR = (alpha * rawRpmR) + ((1.0 - alpha) * filteredRpmR);

        liveRpmL = filteredRpmL; 
        liveRpmR = filteredRpmR;

        // --- BƯỚC NGOẶT: XUẤT THẲNG PWM, KHÔNG DÙNG PID ---
        
        // Cầu dao an toàn: Nếu thanh trượt ở mức 0% thì tắt hoàn toàn
        if (targetPctL == 0 && targetPctR == 0) {
            driveHardware(0, 0);
            livePwmL = 0;
            livePwmR = 0;
            return; // Thoát vòng lặp sớm
        }

        // Quy đổi thẳng từ % thanh trượt sang PWM (-255 đến 255)
        int pwmOutL = (targetPctL / 100.0) * 255;
        int pwmOutR = (targetPctR / 100.0) * 255;

        // Ghi nhận Monitor và xuất phần cứng
        livePwmL = pwmOutL; 
        livePwmR = pwmOutR;
        driveHardware(pwmOutL, pwmOutR);
    }
}