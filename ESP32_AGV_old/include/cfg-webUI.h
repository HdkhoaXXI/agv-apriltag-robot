#pragma once

#include <Arduino.h>

const char html_page[] PROGMEM = R"rawliteral(
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1">
    <title>AGV PURE PID WORKSTATION</title>
    <style>
        body { font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background: #0a0a0a; color: #e0e0e0; margin: 0; padding: 10px; height: 100vh; overflow: hidden; box-sizing: border-box; }
        h2 { text-align: center; color: #fff; letter-spacing: 2px; margin: 5px 0 10px 0; font-size: 1.3em; text-shadow: 0 0 10px #2979ff; }
        
        .dashboard { display: flex; flex-direction: column; gap: 10px; width: 100%; max-width: 1600px; margin: 0 auto; height: calc(100vh - 40px); }
        
        /* --- SÂN KHẤU ĐỒ THỊ --- */
        .stage-panel { background: #121212; padding: 10px 15px; border-radius: 8px; border: 1px solid #2a2a35; flex: 1; display: flex; flex-direction: column; }
        .plot-container { display: flex; gap: 15px; width: 100%; flex: 1; min-height: 180px; }
        .plot-box { flex: 1; background: #000; border-radius: 6px; border: 1px solid #333; position: relative; overflow: hidden; }
        canvas { position: absolute; top: 0; left: 0; width: 100%; height: 100%; display: block; }
        
        /* --- THỐNG KÊ TỐI GIẢN --- */
        .mini-stats { display: flex; justify-content: space-around; background: #080808; padding: 8px; border-radius: 6px; margin-top: 10px; border: 1px solid #222; }
        .stat-box { text-align: center; font-size: 0.85em; color: #888; }
        .stat-box .val { display: block; font-size: 1.5em; font-weight: bold; margin-top: 3px; }
        .c-left { color: #00e676; text-shadow: 0 0 5px rgba(0,230,118,0.3); }
        .c-right { color: #2979ff; text-shadow: 0 0 5px rgba(41,121,255,0.3); }
        .c-pulse { color: #ff9100; }

        /* --- KHÁN ĐÀI ĐIỀU KHIỂN --- */
        .grandstand-panel { display: grid; grid-template-columns: 1.2fr 1.1fr 0.9fr; gap: 15px; height: 250px; }
        .control-box { background: #151515; padding: 12px; border-radius: 8px; border: 1px solid #222; border-top: 3px solid #444; position: relative; box-sizing: border-box; }
        .control-box h3 { margin: 0 0 8px 0; font-size: 1em; }
        
        /* --- SLIDER CHUYÊN DỤNG --- */
        .slider-row { display: flex; align-items: center; gap: 8px; margin-bottom: 12px; }
        .slider-row span.lbl { font-weight: bold; width: 45px; font-size: 0.85em; }
        .slider-row input[type=range] { flex: 1; accent-color: #00e676; height: 6px; cursor: pointer; }
        .slider-row span.val { width: 35px; text-align: right; font-weight: bold; font-size: 1.1em; }
        
        /* --- MŨI TÊN TINH CHỈNH ±1 --- */
        .arr-btn { background: #222; border: 1px solid #444; width: 32px; height: 32px; font-size: 1.1em; font-weight: bold; cursor: pointer; border-radius: 4px; display: flex; align-items: center; justify-content: center; user-select: none; transition: 0.1s; }
        .arr-btn:disabled { opacity: 0.15; cursor: not-allowed; }
        .arr-btn:active { background: #333; transform: scale(0.95); }

        /* --- INPUT NGƯỜI DÙNG --- */
        .input-row { display: flex; justify-content: space-between; gap: 10px; text-align: center; font-size: 0.85em; margin-bottom: 5px; }
        input[type=number] { width: 100%; padding: 5px; font-size: 1.1em; font-weight: bold; background: #222; color: #fff; border: 1px solid #444; border-radius: 4px; text-align: center; margin-top: 3px; box-sizing: border-box; }
        input[type=number]::-webkit-inner-spin-button, input[type=number]::-webkit-outer-spin-button {
            transform: scale(1.8); opacity: 1; cursor: pointer; margin-left: 3px;
        }

        /* --- CẶP NÚT ĐIỀU KHIỂN ĐỐI XỨNG --- */
        .action-group { display: flex; gap: 10px; margin-top: 15px; }
        .btn-action { flex: 1; padding: 12px; font-size: 1.1em; font-weight: bold; border: none; border-radius: 4px; cursor: pointer; transition: 0.1s; text-align: center; }
        .btn-action:active { transform: translateY(2px); }
        .btn-run { background: #00e676; color: #000; box-shadow: 0 3px #00a550; }
        .btn-run:active { box-shadow: 0 0 #00a550; }
        .btn-stop { background: #d50000; color: #fff; box-shadow: 0 3px #8e0000; }
        .btn-stop:active { box-shadow: 0 0 #8e0000; }
        
        .safety-box { display: flex; justify-content: space-between; margin-bottom: 12px; color: #ff3d00; font-weight: bold; font-size: 0.9em; }
        .step-group { font-size: 0.8em; color: #aaa; margin-bottom: 8px; text-align: left; }
        .step-group label { margin-right: 5px; cursor: pointer; white-space: nowrap; }
        .step-group input[type=radio] { accent-color: #2979ff; }
    </style>
</head>
<body>
    <h2>🚀 AGV PURE PID WORKSTATION</h2>
    <div class="dashboard">
        
        <div class="stage-panel">
            <div style="display: flex; justify-content: space-between; margin-bottom: 5px;">
                <span style="color:#aaa; font-size:0.9em;">📡 REAL-TIME RESPONSE</span>
                <span style="color:#aaa; font-size:0.9em;">Delay: <input type="number" id="cycle" value="100" style="width:50px; padding:2px; font-size:0.9em; margin:0;"> ms</span>
            </div>
            
            <div class="plot-container">
                <div class="plot-box"><canvas id="plotL"></canvas></div>
                <div class="plot-box"><canvas id="plotR"></canvas></div>
            </div>
            
            <div class="mini-stats">
                <div class="stat-box">Tốc độ L<span class="val c-left" id="spdL">0.0</span></div>
                <div class="stat-box">PWM L<span class="val c-left" id="pwmL">0</span></div>
                <div class="stat-box">Xung L<span class="val c-pulse" id="pulseL">0</span></div>
                
                <div class="stat-box" style="border-left: 1px solid #333; padding-left: 20px;">Tốc độ R<span class="val c-right" id="spdR">0.0</span></div>
                <div class="stat-box">PWM R<span class="val c-right" id="pwmR">0</span></div>
                <div class="stat-box">Xung R<span class="val c-pulse" id="pulseR">0</span></div>
            </div>
        </div>

        <div class="grandstand-panel">
            
            <div class="control-box" style="border-color: #00e676;">
                <div class="safety-box">
                    <label><input type="checkbox" id="safetyCheck" onchange="toggleSafety()" style="transform: scale(1.2);"> KÊ CAO BÁNH</label>
                    <span style="color:#aaa; font-weight:normal;">Target: ±255</span>
                </div>
                
                <div class="slider-row">
                    <span class="lbl c-left">LEFT</span>
                    <input type="range" id="sliderL" min="-255" max="255" value="0" oninput="updateDisplay()" disabled>
                    <span id="valL" class="val c-left">0</span>
                    <button class="arr-btn arr-btn-L" style="color: #00e676;" onclick="stepSlider('L', -1)" disabled>◀</button>
                    <button class="arr-btn arr-btn-L" style="color: #00e676;" onclick="stepSlider('L', 1)" disabled>▶</button>
                </div>
                
                <div class="slider-row" style="margin-top: 10px;">
                    <span class="lbl c-right">RIGHT</span>
                    <input type="range" id="sliderR" min="-255" max="255" value="0" oninput="updateDisplay()" disabled style="accent-color: #2979ff;">
                    <span id="valR" class="val c-right">0</span>
                    <button class="arr-btn arr-btn-R" style="color: #2979ff;" onclick="stepSlider('R', -1)" disabled>◀</button>
                    <button class="arr-btn arr-btn-R" style="color: #2979ff;" onclick="stepSlider('R', 1)" disabled>▶</button>
                </div>
                
                <div class="action-group">
                    <button class="btn-action btn-run" onclick="runMotor()">▶ CHẠY</button>
                    <button class="btn-action btn-stop" onclick="stopMotor()">🛑 DỪNG KHẨN</button>
                </div>
            </div>

            <div class="control-box" style="border-color: #2979ff; display: flex; flex-direction: column; justify-content: space-between;">
                <div>
                    <h3 style="display:inline-block; margin:0;">⚙️ TUNING BOX</h3>
                    <span id="toastPID" style="float:right; color:#2979ff; font-size:0.85em; font-weight:bold; opacity:0; transition:0.3s;">Tự động lưu ✓</span>
                    
                    <div class="step-group" style="margin-top: 5px;">
                        PID Step: 
                        <label><input type="radio" name="sPid" value="1" onchange="chgStep('pid',this.value)"> 1</label>
                        <label><input type="radio" name="sPid" value="0.1" onchange="chgStep('pid',this.value)"> .1</label>
                        <label><input type="radio" name="sPid" value="0.01" onchange="chgStep('pid',this.value)"> .01</label>
                        <label><input type="radio" name="sPid" value="0.001" onchange="chgStep('pid',this.value)" checked> .001</label>
                    </div>
                    <div class="input-row">
                        <div>Kp<input type="number" step="0.001" id="kp" min="0"></div>
                        <div>Ki<input type="number" step="0.001" id="ki" min="0"></div>
                        <div>Kd<input type="number" step="0.001" id="kd" min="0"></div>
                    </div>
                </div>

                <div style="border-top: 1px solid #333; padding-top: 6px;">
                    <div class="step-group">
                        Hz Step: 
                        <label><input type="radio" name="sHz" value="1" onchange="chgStep('hz',this.value)" checked> x1</label>
                        <label><input type="radio" name="sHz" value="10" onchange="chgStep('hz',this.value)"> x10</label>
                        <label><input type="radio" name="sHz" value="100" onchange="chgStep('hz',this.value)"> x100</label>
                        <label><input type="radio" name="sHz" value="1000" onchange="chgStep('hz',this.value)"> x1k</label>
                    </div>
                    <div class="input-row" style="align-items: flex-end; gap: 8px;">
                    <div style="flex: 1.2; text-align: left;">Tần số PWM (Hz)<input type="number" step="1" id="freq" min="100" max="20000"></div>                        <button onclick="updateFreq()" style="flex: 0.8; height: 32px; background: #2979ff; color: #000; border: none; border-radius: 4px; font-weight: bold; cursor: pointer; font-size: 0.85em; transition: 0.1s;">⚡ ĐỔI HZ</button>
                    </div>
                </div>
            </div>

            <div class="control-box" style="border-color: #ff9100;">
                <h3>🔧 CƠ KHÍ</h3>
                <span id="toastMech" style="position:absolute; top:12px; right:12px; color:#ff9100; font-size:0.8em; font-weight:bold; opacity:0; transition:0.3s;">Tự động lưu ✓</span>
                <div class="step-group">
                    Step: 
                    <label><input type="radio" name="sMech" value="10" onchange="chgStep('mech',this.value)"> 10</label>
                    <label><input type="radio" name="sMech" value="1" onchange="chgStep('mech',this.value)" checked> 1</label>
                    <label><input type="radio" name="sMech" value="0.1" onchange="chgStep('mech',this.value)"> 0.1</label>
                </div>
                <div class="input-row" style="margin-bottom:8px;">
                    <div>PPR (L)<input type="number" step="1" id="pprL" min="1"></div>
                    <div>PPR (R)<input type="number" step="1" id="pprR" min="1"></div>
                </div>
                <div class="input-row">
                    <div>Max RPM (L)<input type="number" step="1" id="maxL" min="1"></div>
                    <div>Max RPM (R)<input type="number" step="1" id="maxR" min="1"></div>
                </div>
            </div>

        </div>
    </div>

    <script>
        let timerId; let isFirstLoad = true;
        const MAX_PTS = 50; 
        let histL = { spd: [], tgt: [] }, histR = { spd: [], tgt: [] };
        
        let lastPID = { p: null, i: null, d: null };
        let lastParams = { pL: null, pR: null, mL: null, mR: null };

        function chgStep(group, val) {
            if(group === 'pid') {
                document.getElementById('kp').step = val; document.getElementById('ki').step = val; document.getElementById('kd').step = val;
            } else if (group === 'mech') {
                document.getElementById('pprL').step = val; document.getElementById('pprR').step = val;
                document.getElementById('maxL').step = val; document.getElementById('maxR').step = val;
            } else if (group === 'hz') {
                document.getElementById('freq').step = val;
            }
        }

        function toggleSafety() {
            let isSafe = document.getElementById("safetyCheck").checked;
            document.getElementById("sliderL").disabled = !isSafe;
            document.getElementById("sliderR").disabled = !isSafe;
            document.querySelectorAll('.arr-btn-L').forEach(b => b.disabled = !isSafe);
            document.querySelectorAll('.arr-btn-R').forEach(b => b.disabled = !isSafe);
            if(!isSafe) stopMotor();
        }

        function drawPlot(cvsId, dataHist, colorLine) {
            let cvs = document.getElementById(cvsId); let ctx = cvs.getContext("2d");
            cvs.width = cvs.clientWidth; cvs.height = cvs.clientHeight; 
            ctx.clearRect(0, 0, cvs.width, cvs.height);
            if (dataHist.spd.length === 0) return;
            let maxVal = Math.max(20, ...dataHist.spd.map(Math.abs), ...dataHist.tgt.map(Math.abs)) * 1.2;

            ctx.beginPath(); ctx.strokeStyle="#333"; ctx.lineWidth = 1; ctx.setLineDash([2, 4]); 
            ctx.moveTo(0, cvs.height/2); ctx.lineTo(cvs.width, cvs.height/2); 
            ctx.stroke(); ctx.setLineDash([]); 

            function plotLine(arr, color, isTarget) {
                ctx.beginPath(); ctx.strokeStyle = color; ctx.lineWidth = isTarget ? 1.5 : 2.5;
                for(let i=0; i<arr.length; i++) {
                    let x = i * (cvs.width / (MAX_PTS - 1));
                    let y = cvs.height/2 - (arr[i] / maxVal) * (cvs.height/2);
                    if(i===0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
                }
                ctx.stroke();
            }
            plotLine(dataHist.tgt, "#ff3d00", true); plotLine(dataHist.spd, colorLine, false); 
        }

        function updateDisplay() {
            let L = document.getElementById('sliderL').value;
            let R = document.getElementById('sliderR').value;
            document.getElementById('valL').innerText = L;
            document.getElementById('valR').innerText = R;
        }

        function stepSlider(motor, amount) {
            let slider = document.getElementById('slider' + motor);
            let newVal = parseInt(slider.value) + amount;
            if(newVal >= -255 && newVal <= 255) {
                slider.value = newVal;
                updateDisplay();
            }
        }

        function runMotor() {
            let L = document.getElementById('sliderL').value;
            let R = document.getElementById('sliderR').value;
            fetch(`/setMotor?L=${L}&R=${R}`);
        }

        function stopMotor() {
            document.getElementById('sliderL').value = 0;
            document.getElementById('sliderR').value = 0;
            updateDisplay();
            fetch(`/setMotor?L=0&R=0`);
            histL = { spd: [], tgt: [] }; histR = { spd: [], tgt: [] }; 
        }

        // THỰC THI CHUỖI DỪNG AN TOÀN VÀ ĐỔI TẦN SỐ HZ
        function updateFreq() {
            // 1. Hạ giao diện về 0 ngay lập tức
            document.getElementById('sliderL').value = 0;
            document.getElementById('sliderR').value = 0;
            updateDisplay();
            
            let f = parseInt(document.getElementById('freq').value) || 20000;
            if (f < 100) { f = 100; document.getElementById('freq').value = 100; }
            if (f > 20000) { f = 20000; document.getElementById('freq').value = 20000; }                
            // 2. Bắn lệnh xuống ESP32 kích hoạt quy trình ngắt cứng GPIO rồi mới đổi tần số
            let toast = document.getElementById('toastPID');
            toast.innerText = "Đang cấu hình..."; toast.style.opacity = 1;
            
            fetch(`/setFreq?f=${f}`).then(res => {
                toast.innerText = "Đã đổi Hz An toàn ✓";
                setTimeout(() => { toast.style.opacity = 0; setTimeout(() => toast.innerText = "Tự động lưu ✓", 300); }, 2000);
            });
        }

        function fetchData() {
            fetch('/data').then(res => res.json()).then(data => {
                if (isFirstLoad) {
                    document.getElementById('kp').value = data.kp; document.getElementById('ki').value = data.ki; document.getElementById('kd').value = data.kd;
                    document.getElementById('pprL').value = data.pprL; document.getElementById('pprR').value = data.pprR;
                    document.getElementById('maxL').value = data.maxL; document.getElementById('maxR').value = data.maxR;
                    document.getElementById('freq').value = data.hz; // Đồng bộ tần số hiện tại của chip lên Web
                    
                    lastPID = { p: data.kp, i: data.ki, d: data.kd };
                    lastParams = { pL: data.pprL, pR: data.pprR, mL: data.maxL, mR: data.maxR };
                    isFirstLoad = false;
                }
                
                document.getElementById('pwmL').innerText = data.pwmL; document.getElementById('pwmR').innerText = data.pwmR;
                document.getElementById('spdL').innerText = parseFloat(data.spdL).toFixed(1); 
                document.getElementById('spdR').innerText = parseFloat(data.spdR).toFixed(1);
                document.getElementById('pulseL').innerText = data.pulseL; document.getElementById('pulseR').innerText = data.pulseR;

                let tgtRpmL = (data.tgtL / 255.0) * data.maxL;
                let tgtRpmR = (data.tgtR / 255.0) * data.maxR;

                histL.spd.push(data.spdL); histL.tgt.push(tgtRpmL); histR.spd.push(data.spdR); histR.tgt.push(tgtRpmR);
                if(histL.spd.length > MAX_PTS) { histL.spd.shift(); histL.tgt.shift(); }
                if(histR.spd.length > MAX_PTS) { histR.spd.shift(); histR.tgt.shift(); }

                drawPlot('plotL', histL, "#00e676"); drawPlot('plotR', histR, "#2979ff");
            }).catch(err => console.error("Disconnect"));
        }
        
        window.onload = () => { 
            fetchData(); 
            timerId = setInterval(fetchData, document.getElementById('cycle').value); 
            
            // AUTO-SAVE DAEMON
            setInterval(() => {
                if(isFirstLoad) return;
                
                let p = parseFloat(document.getElementById('kp').value) || 0; 
                let i = parseFloat(document.getElementById('ki').value) || 0; 
                let d = parseFloat(document.getElementById('kd').value) || 0;
                
                if (p < 0) { p = 0; document.getElementById('kp').value = 0; }
                if (i < 0) { i = 0; document.getElementById('ki').value = 0; }
                if (d < 0) { d = 0; document.getElementById('kd').value = 0; }

                if (p !== lastPID.p || i !== lastPID.i || d !== lastPID.d) {
                    fetch(`/setPID?p=${p}&i=${i}&d=${d}`);
                    lastPID = { p, i, d };
                    let t = document.getElementById('toastPID'); t.style.opacity = 1; setTimeout(() => t.style.opacity = 0, 1500);
                }
                
                let pL = parseFloat(document.getElementById('pprL').value) || 1; 
                let pR = parseFloat(document.getElementById('pprR').value) || 1;
                let mL = parseFloat(document.getElementById('maxL').value) || 1; 
                let mR = parseFloat(document.getElementById('maxR').value) || 1;
                
                if (pL < 1) { pL = 1; document.getElementById('pprL').value = 1; }
                if (pR < 1) { pR = 1; document.getElementById('pprR').value = 1; }
                if (mL < 1) { mL = 1; document.getElementById('maxL').value = 1; }
                if (mR < 1) { mR = 1; document.getElementById('maxR').value = 1; }

                if (pL !== lastParams.pL || pR !== lastParams.pR || mL !== lastParams.mL || mR !== lastParams.mR) {
                    fetch(`/setParams?pL=${pL}&pR=${pR}&mL=${mL}&mR=${mR}`);
                    lastParams = { pL, pR, mL, mR };
                    let t = document.getElementById('toastMech'); t.style.opacity = 1; setTimeout(() => t.style.opacity = 0, 1500);
                }
            }, 1000);
        };
        
        document.getElementById('cycle').addEventListener('change', function() { clearInterval(timerId); timerId = setInterval(fetchData, this.value); });
    </script>
</body>
</html>
)rawliteral";