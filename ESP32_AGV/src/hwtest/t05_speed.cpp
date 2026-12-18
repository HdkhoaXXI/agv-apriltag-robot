// t05_speed.cpp - Buoc 5: PID toc do tung banh (PLAN_AGV_NEW.md 4.6). Env old_t05_speed_bench / new_t05_speed_bench.
// Dung module chinh thuc speed_ctrl.cpp (computePID NGUYEN VAN, vong 20 ms, % -> driveHardware).
//
// Lenh go tay (qua `agvlink term` / `analysis/agv_rec.py`, khong co '$'). Lenh chay chi CHUAN BI; chay khi go 'go':
//   sweep L|R|B          quet duty THO 0..TEST_MAX_PCT buoc SWEEP_STEP_PCT (khong qua deadband/mapMotorPWM),
//                        moi nac on dinh 1 s + do 1 s -> $CSV,SWEEP,banh,pwm,rpm. Moi lan 'go' <= 10 s
//                        (4 nac), het thi dung motor, cho 'go' de tiep.
//   spd L|R|B <rpm>      giu RPM bang PID toi 10 s hoac 'stop'; $LOG moi 500 ms.
//   step L|R|B <rpm> [s] bac thang 0 -> rpm (mac dinh 3 s, toi da 10 s); moi tick 20 ms:
//                        $CSV,STEP,t_ms,banh,rpm_dat,rpm_do,pwm,duty   (pwm = % vao driveHardware, duty = 0-255 sau deadband)
//   pid <kp> <ki> <kd>   doi he so (reset integral); 'pid' = in he so.
//   db L|R|B <n>         doi deadband tam trong RAM (0..200, mac dinh board_*.h). go | stop | info | help
// Moi lan chay: $CSV,META,<loai>,<banh>,cprL,cprR,kp,ki,kd,rpm,dur_ms,ma_win,che_do truoc, $CSV,END,<loai>,<OK|ABORT> sau
// (de analysis/agv_rec.py tach file; them truong che do cuoi META). Setpoint RPM kep theo che do chay
// (runMaxWheelRpm(): BENCH -> BENCH_MAX_RPM, MAP -> V_XE_MAX dang dung). Env: old_t05_speed_bench / _map.
// An toan: link agv-link > 500 ms -> dung; moi lan chay <= RUN_MAX_MS (BENCH 9,8 s; MAP 5,8 s); % <= TEST_MAX_PCT;
// sweep chi o BENCH; mau rpm vo ly bi loai (speed_ctrl) / do lai (sweep);
// ket (|pwm| >= 10 % ma |rpm| < 0,5 trong 1 s) hoac chay nguoc chieu setpoint -> dung; 'stop' bat ky luc nao.
#include <Arduino.h>
#include <math.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include "board.h"
#include "config.h"
#include "io.h"
#include "uart_link.h"
#include "vmax.h"
#include "encoder.h"
#include "motor.h"
#include "safety.h"
#include "speed_ctrl.h"
#include "kinematics.h"
#include "enc_core.h"

enum class Act : uint8_t { NONE, SWEEP, SPD, STEP };

static constexpr int SWEEP_N = TEST_MAX_PCT / SWEEP_STEP_PCT + 1;             // 0, 2, ..., 40 -> 21 nac
static constexpr uint32_t SWEEP_NAC_MS = SWEEP_SETTLE_MS + SWEEP_MEASURE_MS;
static constexpr int SWEEP_PER_GO = (int)((HWTEST_MAX_RUN_MS - 500) / SWEEP_NAC_MS);   // 4 nac / lan go
static constexpr uint32_t STALL_MS = 1000;
static constexpr uint32_t REVERSE_MS = 300;
// spd/step tu ket thuc truoc chan cung. MAP (chua co odometry): <= MAP_NOODOM_RUN_MS de khong ra khoi ban do.
static constexpr uint32_t RUN_MAX_MS = (RUN_MODE_ID == 2 && MAP_NOODOM_RUN_MS < HWTEST_MAX_RUN_MS - 200)
                                           ? MAP_NOODOM_RUN_MS : HWTEST_MAX_RUN_MS - 200;
static constexpr uint32_t RUN_HARD_MS = RUN_MAX_MS + 200;          // chan cung moi lan chay

static Act s_pend = Act::NONE;    // lenh da chuan bi, cho 'go'
static Act s_run = Act::NONE;     // dang chay
static int s_mask = 0;            // bit0 = L, bit1 = R
static float s_rpm = 0;
static uint32_t s_durMs = STEP_DEFAULT_MS;
static uint32_t s_t0 = 0;
static uint32_t s_lastLog = 0;

// sweep
static int s_swIdx = 0;           // nac ke tiep (giu qua cac lan 'go')
static int s_swInGo = 0;
static int s_swPhase = 0;         // 0 on dinh, 1 mau bo (chi nac dau sau khi tiep tuc), 2 do
static bool s_swResume = false;   // nac dau cua lan 'go' tiep tuc
static int s_swRetry = 0;
static uint32_t s_swPhaseT = 0;
static int32_t s_swC0L = 0, s_swC0R = 0;
static int s_swFirstMove[2] = {-1, -1};
static float s_swLastRpm[2] = {0, 0};

// step / spd: giam sat
static uint32_t s_stallSince[2] = {0, 0};
static uint32_t s_revSince[2] = {0, 0};
static float s_stMax[2] = {0, 0};
static double s_stSsSum[2] = {0, 0};
static int s_stSsN[2] = {0, 0};

static const char* wName(int k) { return k == 0 ? "L" : "R"; }
static bool has(int k) { return (s_mask >> k) & 1; }
static const char* maskName(int m) { return m == 1 ? "L" : (m == 2 ? "R" : "B"); }
static const char* actName(Act a) {
    return a == Act::SWEEP ? "SWEEP" : (a == Act::SPD ? "SPD" : (a == Act::STEP ? "STEP" : "-"));
}

static int parseMask(const char* s) {
    if (!s) return 0;
    if (s[0] == 'L' || s[0] == 'l') return 1;
    if (s[0] == 'R' || s[0] == 'r') return 2;
    if (s[0] == 'B' || s[0] == 'b') return 3;
    return 0;
}

static void sendCsv(const char* fmt, ...) __attribute__((format(printf, 1, 2)));
static void sendCsv(const char* fmt, ...) {
    char body[PROTO_BODY_MAX + 1];
    int n = snprintf(body, sizeof(body), "CSV,");
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(body + n, sizeof(body) - n, fmt, ap);
    va_end(ap);
    linkSendBody(body);
}

static void sendMeta(Act a) {
    float kp, ki, kd;
    speedCtrlGetGains(kp, ki, kd);
    sendCsv("META,%s,%s,%.1f,%.1f,%.4f,%.4f,%.4f,%.1f,%lu,%d,%s", actName(a), maskName(s_mask), ENC_CPR_L, ENC_CPR_R,
            kp, ki, kd, s_rpm, (unsigned long)s_durMs, SPEED_MA_WIN, RUN_MODE_NAME);
}

static void endRun(bool ok, const char* why) {
    Act a = s_run;
    speedCtrlOff();          // dung motor (IN1 = IN2 = LOW), reset integral
    s_run = Act::NONE;
    if (!ok) linkLog("DUNG: %s", why);
    if (a == Act::SWEEP && ok && s_swIdx < SWEEP_N) {   // tam dung giua chung, chua END
        s_pend = Act::SWEEP;
        linkLog("sweep tam dung: xong %d/%d nac - 'go' de tiep", s_swIdx, SWEEP_N);
        return;
    }
    if (a != Act::NONE) sendCsv("END,%s,%s", actName(a), ok ? "OK" : "ABORT");
    if (a == Act::SWEEP && !ok) s_swIdx = 0;
}

// ---------- chuan bi lenh ----------
static bool clampRpm(float& r) {
    float cap = runMaxWheelRpm(vXeMaxMmS());
    if (fabsf(r) <= cap) return false;
    linkLog("rpm %.1f > tran che do %s %.1f -> kep", r, RUN_MODE_NAME, cap);
    r = r > 0 ? cap : -cap;
    return true;
}

static void prepSweep(const char* a1) {
    if (RUN_MODE_ID != 1) { linkLog("sweep chi o che do BENCH (ke banh) - ho vong toi 40%% vuot tran MAP"); return; }
    int m = parseMask(a1);
    if (!m) { linkLog("dung: sweep L|R|B"); return; }
    s_mask = m;
    s_pend = Act::SWEEP;
    s_swIdx = 0;
    s_swFirstMove[0] = s_swFirstMove[1] = -1;
    s_rpm = 0;
    s_durMs = SWEEP_N * SWEEP_NAC_MS;
    linkLog("sweep %s: %d nac 0..%d%% (duty tho); %d nac / lan go. 'go' de chay", maskName(m), SWEEP_N, TEST_MAX_PCT,
            SWEEP_PER_GO);
}

static void prepSpdStep(Act a, const char* a1, const char* a2, const char* a3) {
    int m = parseMask(a1);
    char* end = nullptr;
    float r = a2 ? strtof(a2, &end) : 0.0f;
    if (!m || !a2 || end == a2) { linkLog("dung: %s L|R|B <rpm>%s", a == Act::STEP ? "step" : "spd",
                                          a == Act::STEP ? " [giay]" : ""); return; }
    clampRpm(r);
    uint32_t dur = RUN_MAX_MS;
    if (a == Act::STEP) {
        dur = STEP_DEFAULT_MS;
        if (a3) {
            float sec = strtof(a3, nullptr);
            if (sec <= 0 || sec * 1000 > RUN_MAX_MS) { linkLog("thoi gian 0..%.1f s", RUN_MAX_MS / 1000.0f); return; }
            dur = (uint32_t)(sec * 1000);
        }
    }
    s_mask = m;
    s_rpm = r;
    s_durMs = dur;
    s_pend = a;
    linkLog("%s %s %.1f rpm trong %lu ms. 'go' de chay", a == Act::STEP ? "step" : "spd", maskName(m), r,
            (unsigned long)dur);
}

static void sweepDriveCurrent();

static void cmdGo() {
    if (s_pend == Act::NONE) { linkLog("chua co lenh - sweep / spd / step truoc"); return; }
    if (!RUN_MOTOR_ALLOWED) { linkLog("env khong co che do chay (NONE) - khong chay motor"); return; }
    uint32_t now = millis();
    if (!safetyLinkOk(now)) { linkLog("chua co link agv-link (PROTO) - khong chay motor"); return; }
    Act a = s_pend;
    s_pend = Act::NONE;
    s_t0 = s_lastLog = now;
    for (int k = 0; k < 2; k++) {
        s_stallSince[k] = s_revSince[k] = 0;
        s_stMax[k] = 0;
        s_stSsSum[k] = 0;
        s_stSsN[k] = 0;
    }
    if (a == Act::SWEEP) {
        if (s_swIdx == 0) sendMeta(a);
        speedCtrlOff();
        s_swInGo = 0;
        s_swPhase = 0;
        s_swRetry = 0;
        s_swResume = s_swIdx > 0;   // tiep tuc sau tam dung: on dinh lau hon + bo mau dau
        s_swPhaseT = now;
        sweepDriveCurrent();
        s_run = a;
        return;
    }
    sendMeta(a);
    speedCtrlSetRpm(has(0) ? s_rpm : 0, has(1) ? s_rpm : 0);
    s_run = a;
}

// ---------- chay ----------
static void sweepDriveCurrent() {
    int duty = lroundf(s_swIdx * SWEEP_STEP_PCT * MAX_PWM_RES / 100.0f);
    driveRawDuty(has(0) ? duty : 0, has(1) ? duty : 0);
}

// Moi nac: on dinh (SWEEP_SETTLE_MS; nac dau sau 'go' tiep tuc: SWEEP_RESUME_SETTLE_MS + bo 1 mau
// SWEEP_DISCARD_MS) -> do SWEEP_MEASURE_MS. Mau vo ly (|rpm| > 2 x BENCH_MAX_RPM hoac nguoc dau PWM) -> do lai
// toi da SWEEP_MAX_RETRY lan, van vo ly thi bo nac (khong ghi CSV). Khong du thoi gian cho 1 nac nua trong
// HWTEST_MAX_RUN_MS -> tam dung, cho 'go' (nac chua do se do lai).
static void tickSweep(uint32_t now) {
    if (s_swPhase == 0) {
        uint32_t settle = s_swResume ? SWEEP_RESUME_SETTLE_MS : SWEEP_SETTLE_MS;
        if (now - s_swPhaseT < settle) return;
        encRead(s_swC0L, s_swC0R);
        s_swPhaseT = now;
        s_swPhase = s_swResume ? 1 : 2;
        return;
    }
    if (s_swPhase == 1) {                       // mau bo
        if (now - s_swPhaseT < SWEEP_DISCARD_MS) return;
        encRead(s_swC0L, s_swC0R);
        s_swPhaseT = now;
        s_swPhase = 2;
        s_swResume = false;
        return;
    }
    if (now - s_swPhaseT < SWEEP_MEASURE_MS) return;
    int32_t cL, cR;
    encRead(cL, cR);
    float sec = (now - s_swPhaseT) / 1000.0f;
    int pct = s_swIdx * SWEEP_STEP_PCT;
    float rpm[2] = {rpmFromCounts(cL - s_swC0L, ENC_CPR_L, sec), rpmFromCounts(cR - s_swC0R, ENC_CPR_R, sec)};
    bool ok = true;
    for (int k = 0; k < 2; k++)
        if (has(k) && !(rpmMagnitudeOk(rpm[k], BENCH_MAX_RPM) && rpmSignOk(rpm[k], (float)pct, 1.0f))) ok = false;
    if (!ok) {
        linkLog("sweep %d%%: mau vo ly (L %.1f R %.1f rpm) - %s", pct, rpm[0], rpm[1],
                s_swRetry < SWEEP_MAX_RETRY ? "do lai" : "BO nac nay");
        if (s_swRetry < SWEEP_MAX_RETRY && now - s_t0 + SWEEP_MEASURE_MS + 300 < HWTEST_MAX_RUN_MS) {
            s_swRetry++;
            s_swC0L = cL; s_swC0R = cR;
            s_swPhaseT = now;
            return;
        }
    } else {
        for (int k = 0; k < 2; k++) {
            if (!has(k)) continue;
            sendCsv("SWEEP,%s,%d,%.2f", wName(k), pct, rpm[k]);
            if (s_swFirstMove[k] < 0 && fabsf(rpm[k]) >= 1.0f) s_swFirstMove[k] = pct;
            s_swLastRpm[k] = rpm[k];
        }
    }
    s_swIdx++;
    s_swInGo++;
    s_swRetry = 0;
    if (s_swIdx >= SWEEP_N) {
        for (int k = 0; k < 2; k++)
            if (has(k)) linkLog("sweep %s: bat dau quay (>= 1 rpm) o %d%% duty; %.1f rpm o %d%%", wName(k),
                                s_swFirstMove[k], s_swLastRpm[k], TEST_MAX_PCT);
        endRun(true, nullptr);
        return;
    }
    bool timeLeft = now - s_t0 + SWEEP_NAC_MS + 300 < HWTEST_MAX_RUN_MS;
    if (s_swInGo >= SWEEP_PER_GO || !timeLeft) { endRun(true, nullptr); return; }   // tam dung, cho 'go'
    sweepDriveCurrent();
    s_swPhase = 0;
    s_swPhaseT = now;
}

// Giam sat sau moi tick PID. false -> da dung.
static bool supervise(uint32_t now) {
    float rpm[2] = {speedCtrlRpmL(), speedCtrlRpmR()};
    float pct[2] = {speedCtrlPctL(), speedCtrlPctR()};
    for (int k = 0; k < 2; k++) {
        if (!has(k)) continue;
        if (fabsf(pct[k]) >= 10.0f && fabsf(rpm[k]) < 0.5f) {
            if (!s_stallSince[k]) s_stallSince[k] = now;
            if (now - s_stallSince[k] > STALL_MS) {
                char why[48];
                snprintf(why, sizeof(why), "ket banh %s (pwm %.0f%% ma rpm ~0 1 s)", wName(k), pct[k]);
                endRun(false, why);
                return false;
            }
        } else s_stallSince[k] = 0;
        if (s_rpm * rpm[k] < 0 && fabsf(rpm[k]) > 5.0f) {
            if (!s_revSince[k]) s_revSince[k] = now;
            if (now - s_revSince[k] > REVERSE_MS) {
                char why[56];
                snprintf(why, sizeof(why), "banh %s chay NGUOC setpoint - kiem tra INVERT", wName(k));
                endRun(false, why);
                return false;
            }
        } else s_revSince[k] = 0;
    }
    return true;
}

static void tickPid(uint32_t now) {
    uint32_t t = now - s_t0;
    float rpm[2] = {speedCtrlRpmL(), speedCtrlRpmR()};
    float pct[2] = {speedCtrlPctL(), speedCtrlPctR()};
    if (s_run == Act::STEP) {
        int duty[2] = {motorLastDutyL(), motorLastDutyR()};
        for (int k = 0; k < 2; k++) {
            if (!has(k)) continue;
            sendCsv("STEP,%lu,%s,%.1f,%.2f,%.1f,%d", (unsigned long)t, wName(k), s_rpm, rpm[k], pct[k], duty[k]);
            if (fabsf(rpm[k]) > fabsf(s_stMax[k])) s_stMax[k] = rpm[k];
            if (t + 500 >= s_durMs) { s_stSsSum[k] += rpm[k]; s_stSsN[k]++; }
        }
    } else if (now - s_lastLog >= 500) {
        s_lastLog = now;
        linkLog("spd t %lu: L dat %.1f do %.1f pwm %.0f | R dat %.1f do %.1f pwm %.0f", (unsigned long)t,
                has(0) ? s_rpm : 0.0f, rpm[0], pct[0], has(1) ? s_rpm : 0.0f, rpm[1], pct[1]);
    }
    if (t < s_durMs) return;
    if (s_run == Act::STEP) {
        for (int k = 0; k < 2; k++) {
            if (!has(k) || s_stSsN[k] == 0 || s_rpm == 0) continue;
            float ss = (float)(s_stSsSum[k] / s_stSsN[k]);
            if (fabsf(ss) < 0.1f) { linkLog("step %s: rpm xac lap ~0", wName(k)); continue; }
            linkLog("step %s: rpm xac lap %.2f (sai so %+.1f%%); dinh %.2f (vot lo %.1f%%)", wName(k), ss,
                    (ss - s_rpm) / s_rpm * 100.0f, s_stMax[k], (s_stMax[k] - ss) / ss * 100.0f);
        }
    }
    endRun(true, nullptr);
}

static void tick() {
    bool ticked = speedCtrlTick();    // luon do RPM; chi dong toi motor o che do RPM / OPEN
    if (s_run == Act::NONE) return;
    uint32_t now = millis();
    if (!safetyLinkOk(now)) { endRun(false, "mat ket noi agv-link > 500 ms"); return; }
    if (now - s_t0 > RUN_HARD_MS) { endRun(false, "qua thoi gian toi da 1 lan chay"); return; }
    if (s_run == Act::SWEEP) { tickSweep(now); return; }
    if (!ticked) return;
    if (!supervise(now)) return;
    tickPid(now);
}

// ---------- lenh ----------
static void info() {
    float kp, ki, kd;
    speedCtrlGetGains(kp, ki, kd);
    linkLog("t05: CPR L %.1f R %.1f; PID kp %.4f ki %.4f kd %.4f; loc MA %d x 20 ms", ENC_CPR_L, ENC_CPR_R, kp, ki,
            kd, SPEED_MA_WIN);
    linkLog("che do %s: tran pwm %d%%; rpm %.1f; spd/step <= %lu ms; deadband L %d R %d /255", RUN_MODE_NAME,
            TEST_MAX_PCT, runMaxWheelRpm(vXeMaxMmS()), (unsigned long)RUN_MAX_MS, MOTOR_DEADBAND_L, MOTOR_DEADBAND_R);
    linkLog("mau rpm vo ly da loai: %lu", (unsigned long)speedCtrlRejects());
    linkLog("BENCH = ke banh (BENCH_MAX_RPM %.1f); MAP = san (%d mm/s = %.1f rpm; R banh %.4f m)", BENCH_MAX_RPM,
            (int)vXeMaxMmS(), testMaxWheelRpm(vXeMaxMmS()), WHEEL_RADIUS_M);
}

static void help() {
    linkLog("t05 lenh: sweep L|R|B | spd L|R|B <rpm> | step L|R|B <rpm> [s] | go | stop");
    linkLog("pid <kp> <ki> <kd> | db L|R|B <n> (deadband tam, 0..200) | info | help");
    info();
}

static void onRaw(char* line) {
    char* cmd = strtok(line, " \t");
    if (!cmd) return;
    char* a1 = strtok(nullptr, " \t");
    char* a2 = strtok(nullptr, " \t");
    char* a3 = strtok(nullptr, " \t");

    if (strcmp(cmd, "stop") == 0) {
        bool was = s_run != Act::NONE;
        if (!was && s_pend == Act::SWEEP && s_swIdx > 0) sendCsv("END,SWEEP,ABORT");   // sweep dang tam dung
        s_pend = Act::NONE;
        if (was) endRun(false, "stop");
        else speedCtrlOff();
        s_swIdx = 0;
        linkLog("STOP%s", was ? "" : " (khong co gi dang chay)");
        return;
    }
    if (s_run != Act::NONE) { linkLog("dang chay %s - chi nhan 'stop'", actName(s_run)); return; }

    if (strcmp(cmd, "go") == 0) cmdGo();
    else if (strcmp(cmd, "sweep") == 0) prepSweep(a1);
    else if (strcmp(cmd, "spd") == 0) prepSpdStep(Act::SPD, a1, a2, nullptr);
    else if (strcmp(cmd, "step") == 0) prepSpdStep(Act::STEP, a1, a2, a3);
    else if (strcmp(cmd, "pid") == 0) {
        if (!a1) { info(); return; }
        char *e1, *e2, *e3;
        float kp = strtof(a1, &e1), ki = a2 ? strtof(a2, &e2) : NAN, kd = a3 ? strtof(a3, &e3) : NAN;
        if (e1 == a1 || !a2 || !a3 || e2 == a2 || e3 == a3 || kp < 0 || ki < 0 || kd < 0 || kp > 100 || ki > 100 ||
            kd > 100) {
            linkLog("dung: pid <kp> <ki> <kd> (0..100)");
            return;
        }
        speedCtrlSetGains(kp, ki, kd);
        linkLog("PID kp %.4f ki %.4f kd %.4f (integral = 0)", kp, ki, kd);
    } else if (strcmp(cmd, "db") == 0) {
        int m = parseMask(a1);
        if (!m || !a2) {
            linkLog("deadband hien tai: L %d R %d /255 (board L %d R %d)", motorDeadbandL(), motorDeadbandR(),
                    MOTOR_DEADBAND_L, MOTOR_DEADBAND_R);
            linkLog("dung: db L|R|B <n> (0..200, doi tam trong RAM)");
            return;
        }
        long v = strtol(a2, nullptr, 10);
        if (v < 0 || v > 200) { linkLog("dung: db L|R|B <n> (0..200)"); return; }
        int dL = motorDeadbandL(), dR = motorDeadbandR();
        if (m & 1) dL = (int)v;
        if (m & 2) dR = (int)v;
        motorSetDeadband(dL, dR);
        linkLog("deadband L %d R %d /255 (board L %d R %d)", dL, dR, MOTOR_DEADBAND_L, MOTOR_DEADBAND_R);
    } else if (strcmp(cmd, "info") == 0) info();
    else if (strcmp(cmd, "help") == 0) help();
    else linkLog("lenh la: %s (go 'help')", cmd);
}

void setup() {
    ioSafePinsInit();   // DONG DAU TIEN
    linkInit();
    linkSendBoot();
    initMotorMCPWM();   // ket thuc bang motorStopAll()
    encInit();
    speedCtrlInit();
    linkLog("t05_speed [%s]: PID toc do; L = %d/%d; R = %d/%d", RUN_MODE_NAME, PIN_ENC_L_A, PIN_ENC_L_B, PIN_ENC_R_A,
            PIN_ENC_R_B);
    help();
}

void loop() {
    linkPoll(onRaw);
    tick();
}
