// speed_ctrl.cpp - vong toc do banh 20 ms (PLAN_AGV_NEW.md A8).
// Cau truc NGUYEN VAN maintestPID.cpp:223-288: `millis() - last >= 20`, dt = dms / 1000.0, doc encoder -> delta,
// rawRpm = (delta / dt) * 60 / cpr, loc, cau dao "ca hai setpoint = 0 -> reset integral, ra 0",
// computePID (Kp/Ki/Kd chung 2 banh), kep +-100.
// Sua da duyet: (1) encRead() thay noInterrupts(); (2) ppr -> ENC_CPR_L/R; (3) setpoint la RPM truc tiep;
// (4) loi 8.2: bo pwmOut = pct/100*255 -> driveHardware((int)finalPctL, (int)finalPctR);
// (5) loc: SPEED_MA_WIN >= 1 -> trung binh truot (nguoi dung yeu cau 2026-11-12), = 0 -> EMA 0.4 nhu ban cu;
// (6) sau kep +-100 kep them TEST_MAX_PCT (tran thu nghiem, quy tac du an); (7) che do OFF / OPEN cho env thu;
// (8) loai mau vo ly |rawRpm| > 2 x BENCH_MAX_RPM (rpm o tran 40 %) -> giu gia tri loc cu, dem speedCtrlRejects()
//     (nguoi dung yeu cau 2026-11-12 sau loi -800 rpm).
#include <Arduino.h>
#include "board.h"
#include "config.h"
#include "speed_ctrl.h"
#include "pid.h"
#include "motor.h"
#include "encoder.h"
#include "enc_core.h"
#include "tof_gate_core.h"

enum class Mode : uint8_t { OFF, RPM, OPEN };

static float s_kp = PID_W_KP, s_ki = PID_W_KI, s_kd = PID_W_KD;
static Mode s_mode = Mode::OFF;
static uint32_t lastPIDTime = 0;
static int32_t lastPulseL = 0, lastPulseR = 0;
static PID_State pidStateL, pidStateR;
static float targetRpmL = 0, targetRpmR = 0;
static float openPctL = 0, openPctR = 0;
static float liveRpmL = 0, liveRpmR = 0;
static float livePctL = 0, livePctR = 0;
static float s_dtMs = 0;

// Trung binh truot SPEED_MA_WIN mau (enc_core.h)
static constexpr int MA_N = SPEED_MA_WIN > 0 ? SPEED_MA_WIN : 1;
static MovAvg<MA_N> s_maL, s_maR;
static uint32_t s_rejects = 0;

static float clampPct(float p) {
    if (p > TEST_MAX_PCT) return TEST_MAX_PCT;
    if (p < -TEST_MAX_PCT) return -TEST_MAX_PCT;
    return p;
}

void speedCtrlInit() {
    encRead(lastPulseL, lastPulseR);
    lastPIDTime = millis();
    speedCtrlOff();
}

void speedCtrlOff() {
    s_mode = Mode::OFF;
    targetRpmL = targetRpmR = 0;
    pidStateL.integral = 0;
    pidStateR.integral = 0;
    livePctL = livePctR = 0;
    motorStopAll();
}

void speedCtrlSetRpm(float rpmL, float rpmR) {
    if (s_mode != Mode::RPM) {
        pidStateL = PID_State{};
        pidStateR = PID_State{};
        pidStateL.lastMeasured = liveRpmL;   // tranh khau D nhay khi vao che do
        pidStateR.lastMeasured = liveRpmR;
    }
    s_mode = Mode::RPM;
    targetRpmL = rpmL;
    targetRpmR = rpmR;
}

void speedCtrlSetOpenPct(float pctL, float pctR) {
    s_mode = Mode::OPEN;
    openPctL = clampPct(pctL);
    openPctR = clampPct(pctR);
}

bool speedCtrlTick() {
    // --- VONG LAP DIEU KHIEN PID (20ms) --- (maintestPID.cpp:223-226)
    uint32_t currentMillis = millis();
    if (currentMillis - lastPIDTime < CTRL_PERIOD_MS) return false;
    float dt = (currentMillis - lastPIDTime) / 1000.0f;
    lastPIDTime = currentMillis;
    s_dtMs = dt * 1000.0f;

    // 1. DOC ENCODER & LOC NHIEU (maintestPID.cpp:231-249)
    int32_t currentPulseL, currentPulseR;
    encRead(currentPulseL, currentPulseR);
    int32_t deltaL = currentPulseL - lastPulseL;
    int32_t deltaR = currentPulseR - lastPulseR;
    lastPulseL = currentPulseL; lastPulseR = currentPulseR;

    float rawRpmL = ((float)deltaL / dt) * 60.0f / ENC_CPR_L;
    float rawRpmR = ((float)deltaR / dt) * 60.0f / ENC_CPR_R;
    if (!rpmMagnitudeOk(rawRpmL, BENCH_MAX_RPM)) { rawRpmL = liveRpmL; s_rejects++; }   // (8)
    if (!rpmMagnitudeOk(rawRpmR, BENCH_MAX_RPM)) { rawRpmR = liveRpmR; s_rejects++; }

    if (SPEED_MA_WIN > 0) {
        liveRpmL = s_maL.push(rawRpmL);
        liveRpmR = s_maR.push(rawRpmR);
    } else {
        static float filteredRpmL = 0, filteredRpmR = 0;
        float alpha = EMA_ALPHA;
        filteredRpmL = (alpha * rawRpmL) + ((1.0f - alpha) * filteredRpmL);
        filteredRpmR = (alpha * rawRpmR) + ((1.0f - alpha) * filteredRpmR);
        liveRpmL = filteredRpmL;
        liveRpmR = filteredRpmR;
    }

    if (s_mode == Mode::OFF) return true;   // chi do, khong dong toi motor
    float finalPctL = 0, finalPctR = 0;
    if (s_mode == Mode::OPEN) {
        finalPctL = openPctL;
        finalPctR = openPctR;
    } else {
        // 2. PID THUAN TUY (maintestPID.cpp:262-274). Cau dao: ca hai setpoint = 0 -> xa tich phan, ra 0.
        if (targetRpmL == 0 && targetRpmR == 0) {
            pidStateL.integral = 0;
            pidStateR.integral = 0;
            finalPctL = 0;
            finalPctR = 0;
        } else {
            finalPctL = computePID(pidStateL, targetRpmL, liveRpmL, dt, s_kp, s_ki, s_kd);
            finalPctR = computePID(pidStateR, targetRpmR, liveRpmR, dt, s_kp, s_ki, s_kd);
        }
        // 3. Gioi han bien do an toan (maintestPID.cpp:279-280)
        if (finalPctL > 100) finalPctL = 100;
        if (finalPctL < -100) finalPctL = -100;
        if (finalPctR > 100) finalPctR = 100;
        if (finalPctR < -100) finalPctR = -100;
        finalPctL = clampPct(finalPctL);    // tran thu nghiem TEST_MAX_PCT
        finalPctR = clampPct(finalPctR);
    }
    livePctL = finalPctL;
    livePctR = finalPctR;
    driveHardware((int)finalPctL, (int)finalPctR);   // sua loi 8.2: % truc tiep
    return true;
}

void speedCtrlSetGains(float kp, float ki, float kd) {
    s_kp = kp; s_ki = ki; s_kd = kd;
    pidStateL.integral = 0;   // R8: doi he so -> reset integral
    pidStateR.integral = 0;
}
void speedCtrlGetGains(float& kp, float& ki, float& kd) { kp = s_kp; ki = s_ki; kd = s_kd; }
bool speedCtrlCmdForward() {
    if (s_mode == Mode::RPM) return tofCmdForward(targetRpmL, targetRpmR);
    if (s_mode == Mode::OPEN) return tofCmdForward(openPctL, openPctR);
    return false;
}
float speedCtrlCmdL() {
    if (s_mode == Mode::RPM) return targetRpmL;
    if (s_mode == Mode::OPEN) return openPctL;
    return 0.0f;
}
float speedCtrlCmdR() {
    if (s_mode == Mode::RPM) return targetRpmR;
    if (s_mode == Mode::OPEN) return openPctR;
    return 0.0f;
}
float speedCtrlRpmL() { return liveRpmL; }
float speedCtrlRpmR() { return liveRpmR; }
float speedCtrlPctL() { return livePctL; }
float speedCtrlPctR() { return livePctR; }
float speedCtrlDtMs() { return s_dtMs; }
uint32_t speedCtrlRejects() { return s_rejects; }
