// t06_move.cpp - Buoc 6: di thang / quay tai cho tren SAN (PLAN_AGV_NEW.md 4.6). Env old_t06_move_map (MAP).
// Dung PID toc do banh (speed_ctrl.cpp, he so board) + profile hinh thang theo quang duong con lai:
//   v = min(v_max, v_truoc + A*dt, sqrt(2*A*con_lai)), san MOVE_V_MIN_MM_S khi con quang duong.
// Giu thang / quay deu: vong P ngoai can bang quang duong 2 banh (e = pL - pR, hieu chinh MOVE_KC*e, <= 30 % v).
// Quang duong tu count: MM_PER_COUNT_L/R, goc: WHEEL_BASE_MM (so do san trong board; `real` / `realdeg` doi tai cho,
// khong ghi Flash). MPU: CHI in goc gyro Z tich phan (kiem chung turn), khong tham gia dieu khien.
// `calib`: in huong dan + cho phep 1 lenh ke tiep chay toi MAP_CALIB_RUN_MS (12 s) thay vi 5,8 s.
//
// Lenh go tay (khong '$'); fwd / turn chi CHUAN BI, chay khi go 'go':
//   fwd <mm>     di thang (am = lui)            turn <do>   quay tai cho (duong = nguoc chieu kim dong ho)
//   v <mm/s>     toc do toi da (<= tran MAP)     go | stop | info | help
//   jog L|R [%]  CHAN DOAN (ke banh): ho vong 1 banh JOG_MS, in count L/R -> biet motor / encoder nao khong chay
//   calib        huong dan hieu chuan; real <mm> (sau fwd) / realdeg <do> (sau turn) -> de xuat board_old.h
// Moi lan chay: $CSV,META,MOVE,... ; moi tick 20 ms $CSV,MOVE,t_ms,v_dat,pL,pR,dist,goc,rpmL,rpmR,pctL,pctR ;
// $CSV,END,MOVE,OK|ABORT. Ket thuc: $LOG count L/R, quang duong, goc theo encoder.
// An toan MAP: link > 500 ms -> dung; moi lenh <= MAP_NOODOM_RUN_MS (5,8 s, uoc luong truoc, tu choi neu dai hon);
// chua co odometry -> chi gioi han quang duong 1 lenh (safetyMapMoveOk: xe o goc (0, 0) huong +x; fwd <= 1,3 m, lui <= 0,1 m);
// turn: nguoi thu dat xe cach bien >= MAP_TURN_CLEAR_MM (firmware chua biet vi tri);
// ket banh / chay nguoc -> dung; 'stop' bat ky luc nao; rpm <= runMaxWheelRpm(V_XE_MAX dang dung).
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
#include "move_core.h"
#include "i2c_bus.h"
#include "imu.h"

static constexpr float PI_F = MOVE_PI;
static constexpr uint32_t JOG_MS = 1000;
static constexpr uint32_t STALL_MS = 1000;
static constexpr uint32_t RUN_LIMIT_MS = RUN_MODE_ID == 2 ? MAP_NOODOM_RUN_MS : HWTEST_MAX_RUN_MS - 200;

enum class St : uint8_t { IDLE, ARMED, RUN, SETTLE };
enum class Kind : uint8_t { FWD, TURN, JOG };

static St s_st = St::IDLE;
static Kind s_kind = Kind::FWD;
static float s_target = 0;          // mm (fwd) hoac do (turn), co dau
static float s_targetMm = 0;        // quang duong moi banh can di (>= 0)
static int s_sgnL = 1, s_sgnR = 1;  // chieu tien (+1) / lui (-1) tung banh
static float s_vMax = MOVE_V_DEFAULT_MM_S;
static float s_v = 0;
static uint32_t s_t0 = 0, s_tSettle = 0;
static int32_t s_c0L = 0, s_c0R = 0;
static uint32_t s_stallSince[2] = {0, 0};
// mm/count tung banh (doi bang `real`), khoang cach banh hieu dung (doi bang `realdeg`)
static float s_mmpcL = MM_PER_COUNT_L;
static float s_mmpcR = MM_PER_COUNT_R;
static float s_baseMm = WHEEL_BASE_MM;
static uint32_t s_limitMs = RUN_LIMIT_MS;   // han cua lenh dang chuan bi / dang chay
static bool s_calibNext = false;            // `calib` vua go -> lenh ke tiep duoc MAP_CALIB_RUN_MS

// ---------- Gyro Z (MPU): chi de KIEM CHUNG goc, khong dieu khien ----------
static bool s_gyroOk = false;
static float s_gyroBias = 0;    // do/s, uoc luong khi xe dung yen (IDLE / ARMED)
static int s_gyroBiasN = 0;
static float s_gyroDeg = 0;     // goc tich phan tu luc 'go' toi luc in ket qua
static int s_gyroFail = 0;

static void gyroTick(bool moving, float dt) {
    if (!s_gyroOk) return;
    ImuSample s;
    if (!imuRead(s)) {
        if (++s_gyroFail >= 3) { s_gyroOk = false; linkLog("MPU doc loi 3 lan lien tiep - tat gyro"); }
        return;
    }
    s_gyroFail = 0;
    float gz = s.gz_dps * GYRO_SCALE_CORR;
    if (moving) { s_gyroDeg += (gz - s_gyroBias) * dt; return; }
    if (s_gyroBiasN < 50) { s_gyroBias += (gz - s_gyroBias) / (s_gyroBiasN + 1); s_gyroBiasN++; }   // TB 1 s dau
    else s_gyroBias += 0.02f * (gz - s_gyroBias);                                                   // EMA ~1 s
}
// ket qua lenh cuoi
static bool s_haveLast = false;
static Kind s_lastKind = Kind::FWD;
static int32_t s_lastCL = 0, s_lastCR = 0;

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

static float mmToRpm(float mmS) { return mmS / wheelMmPerEncRev() * 60.0f; }

static void deltas(int32_t& dcL, int32_t& dcR) {
    int32_t l, r;
    encRead(l, r);
    dcL = l - s_c0L;
    dcR = r - s_c0R;
}

static void stopAll() { speedCtrlOff(); }   // setpoint 0, IN1 = IN2 = LOW (phanh)

static void endRun(bool ok, const char* why) {
    stopAll();
    if (!ok) linkLog("DUNG: %s", why);
    sendCsv("END,MOVE,%s", ok ? "OK" : "ABORT");
    s_tSettle = millis();
    s_st = St::SETTLE;   // van in ket qua sau khi dung han
}

static void prep(Kind k, const char* arg) {
    char* end = nullptr;
    float x = arg ? strtof(arg, &end) : 0.0f;
    if (!arg || end == arg || *end != '\0' || x == 0) {
        linkLog("dung: %s", k == Kind::FWD ? "fwd <mm> (am = lui)" : "turn <do> (duong = nguoc chieu kim dong ho)");
        return;
    }
    const char* why = nullptr;
    if (k == Kind::FWD && !safetyMapMoveOk(x, &why)) {
        linkLog("tu choi fwd %.0f: %s (toi da +%d / -%d mm moi lenh)", x, why,
                MAP_NOODOM_FWD_MAX_MM, MAP_BACK_MAX_MM);
        return;
    }
    float mm = moveWheelDistMm(k == Kind::TURN, x, s_baseMm);
    float tEst = mm / s_vMax + s_vMax / MOVE_ACC_MM_S2 + 0.3f;
    uint32_t lim = (s_calibNext && RUN_MODE_ID == 2) ? MAP_CALIB_RUN_MS : RUN_LIMIT_MS;
    if (tEst * 1000.0f > lim) {
        linkLog("qua dai: uoc %.1f s > %.1f s (giam quang duong / tang v%s)", tEst, lim / 1000.0f,
                s_calibNext ? "" : "; hieu chuan: go 'calib' truoc -> 12 s");
        return;
    }
    s_limitMs = lim;
    s_calibNext = false;   // chi 1 lenh
    s_kind = k;
    s_target = x;
    s_targetMm = mm;
    moveWheelSigns(k == Kind::TURN, x, s_sgnL, s_sgnR);   // CCW: trai lui, phai tien (quy uoc ROS)
    s_st = St::ARMED;
    linkLog("%s %.0f%s: moi banh %.0f mm; v %.0f mm/s; uoc %.1f s. 'go' de chay", k == Kind::FWD ? "fwd" : "turn",
            x, k == Kind::FWD ? " mm" : " do", mm, s_vMax, tEst);
    if (k == Kind::TURN && RUN_MODE_ID == 2)
        linkLog("turn: chua co odometry - dat tam xe cach tuong / vat can >= %d mm (vd goc 0, 0)", MAP_TURN_CLEAR_MM);
}

// Chan doan L/R: ho vong 1 banh (mac dinh TEST_REV_PWM %), banh kia 0. Dung khi KE BANH.
static float s_jogPctL = 0, s_jogPctR = 0;
static void prepJog(const char* w, const char* arg) {
    bool l = w && (w[0] == 'L' || w[0] == 'l') && !w[1];
    bool r = w && (w[0] == 'R' || w[0] == 'r') && !w[1];
    float pct = arg ? strtof(arg, nullptr) : (float)TEST_REV_PWM;
    if ((!l && !r) || pct == 0 || fabsf(pct) > TEST_MAX_PCT) {
        linkLog("dung: jog L|R [%%] (|%%| <= %d, mac dinh %d) - KE BANH", TEST_MAX_PCT, TEST_REV_PWM);
        return;
    }
    s_kind = Kind::JOG;
    s_jogPctL = l ? pct : 0;
    s_jogPctR = r ? pct : 0;
    s_st = St::ARMED;
    linkLog("jog %s %.0f %% trong %lu ms (KE BANH). 'go' de chay", l ? "L (banh TRAI)" : "R (banh PHAI)", pct,
            (unsigned long)JOG_MS);
}

static void cmdGo() {
    if (s_st != St::ARMED) { linkLog("chua co lenh - fwd / turn truoc"); return; }
    if (!RUN_MOTOR_ALLOWED) { linkLog("env khong co che do chay (NONE)"); return; }
    if (!safetyLinkOk(millis())) { linkLog("chua co link agv-link (PROTO) - khong chay motor"); return; }
    encRead(s_c0L, s_c0R);
    s_v = 0;
    s_gyroDeg = 0;
    s_stallSince[0] = s_stallSince[1] = 0;
    if (s_kind == Kind::JOG) {
        speedCtrlSetOpenPct(s_jogPctL, s_jogPctR);
        s_t0 = millis();
        s_st = St::RUN;
        return;
    }
    float kp, ki, kd;
    speedCtrlGetGains(kp, ki, kd);
    sendCsv("META,MOVE,B,%.1f,%.1f,%.4f,%.4f,%.4f,%.1f,%lu,%d,%s,%.1f,%.1f", ENC_CPR_L, ENC_CPR_R, kp, ki, kd,
            mmToRpm(s_vMax), (unsigned long)s_limitMs, SPEED_MA_WIN, RUN_MODE_NAME, s_target, s_baseMm);
    s_t0 = millis();
    s_st = St::RUN;
}

static void tickRun(uint32_t now) {
    float dt = speedCtrlDtMs() / 1000.0f;
    int32_t dcL, dcR;
    deltas(dcL, dcR);
    float dL = dcL * s_mmpcL, dR = dcR * s_mmpcR;   // mm co dau (tien +)
    float pL = s_sgnL * dL, pR = s_sgnR * dR;       // tien do theo chieu lenh
    float p = 0.5f * (pL + pR);
    float rem = s_targetMm - p;
    float goc = moveHeadingDeg(dL, dR, s_baseMm);
    float rpmL = speedCtrlRpmL(), rpmR = speedCtrlRpmR();
    sendCsv("MOVE,%lu,%.0f,%.1f,%.1f,%.1f,%.2f,%.1f,%.1f,%.0f,%.0f", (unsigned long)(now - s_t0), s_v, pL, pR, p, goc,
            rpmL, rpmR, speedCtrlPctL(), speedCtrlPctR());
    if (rem <= MOVE_TOL_MM) { endRun(true, nullptr); return; }

    // profile hinh thang theo quang duong con lai + can bang quang duong 2 banh (move_core.h)
    s_v = moveProfileV(s_v, dt, s_vMax, rem);
    float rL, rR;
    moveWheelRpm(s_v, pL, pR, s_sgnL, s_sgnR, wheelMmPerEncRev(), runMaxWheelRpm(vXeMaxMmS()), rL, rR);
    speedCtrlSetRpm(rL, rR);

    // giam sat: ket (|pwm| >= 10 % ma |rpm| < 0,5 trong 1 s) / chay nguoc chieu lenh
    float rpm[2] = {rpmL, rpmR}, pct[2] = {speedCtrlPctL(), speedCtrlPctR()};
    int sg[2] = {s_sgnL, s_sgnR};
    for (int k = 0; k < 2; k++) {
        if (fabsf(pct[k]) >= 10.0f && fabsf(rpm[k]) < 0.5f) {
            if (!s_stallSince[k]) s_stallSince[k] = now;
            if (now - s_stallSince[k] > STALL_MS) {
                endRun(false, k ? "ket banh R: co pwm, count R = 0 (motor khong quay / mat encoder) - thu 'jog R'"
                                : "ket banh L: co pwm, count L = 0 (motor khong quay / mat encoder) - thu 'jog L'");
                return;
            }
        } else s_stallSince[k] = 0;
        if (sg[k] * rpm[k] < -10.0f && now - s_t0 > 300) { endRun(false, k ? "banh R chay nguoc" : "banh L chay nguoc"); return; }
    }
}

static void report() {
    int32_t dcL, dcR;
    deltas(dcL, dcR);
    if (s_kind == Kind::JOG) {
        bool isL = s_jogPctL != 0;
        long own = isL ? dcL : dcR, other = isL ? dcR : dcL;
        float pct = isL ? s_jogPctL : s_jogPctR;
        const char* w = isL ? "L" : "R";
        linkLog("jog %s %.0f %%: count L %ld R %ld", w, pct, (long)dcL, (long)dcR);
        if (labs(own) < 50 && labs(other) < 50) {
            linkLog("-> KHONG co count. Banh %s CO quay: encoder %s mat tin hieu (day / 3,3 V)", w, w);
            linkLog("   Banh %s KHONG quay: motor / L298N / day IN, OUT cua kenh %s", w, w);
        }
        else if (labs(other) > labs(own))
            linkLog("-> count nhay sang kenh kia: day encoder / motor bi DOI BEN so voi board");
        else if ((own > 0) != (pct > 0))
            linkLog("-> count nguoc dau lenh: sai MOTOR_%s_INVERT / ENC_%s_INVERT hoac dao day", w, w);
        else
            linkLog("-> kenh %s tot (nhin xe: dung banh %s quay %s?)", w, isL ? "TRAI" : "PHAI", pct > 0 ? "tien" : "lui");
        return;
    }
    float dL = dcL * s_mmpcL, dR = dcR * s_mmpcR;
    float goc = moveHeadingDeg(dL, dR, s_baseMm);
    linkLog("%s %.0f xong: count L %ld R %ld | dL %.1f dR %.1f mm | TB %.1f mm | goc %.2f do", s_kind == Kind::FWD ?
            "fwd" : "turn", s_target, (long)dcL, (long)dcR, dL, dR, 0.5f * (dL + dR), goc);
    if (s_kind == Kind::TURN)
        linkLog("turn: cung TB %.1f mm -> goc encoder %.2f do (B %.1f mm)", 0.5f * (fabsf(dL) + fabsf(dR)), goc, s_baseMm);
    if (s_gyroOk)
        linkLog("gyro Z: %.2f do (bias %.2f do/s%s) | encoder %.2f do", s_gyroDeg, s_gyroBias,
                s_gyroBiasN < 50 ? " - CHUA on dinh: dung yen >= 2 s truoc 'go'" : "", goc);
    else linkLog("gyro Z: khong co (MPU khong tra loi)");
    s_haveLast = true;
    s_lastKind = s_kind;
    s_lastCL = dcL;
    s_lastCR = dcR;
}

static void cmdReal(const char* arg) {
    float real = arg ? strtof(arg, nullptr) : 0;
    if (!s_haveLast || s_lastKind != Kind::FWD || s_lastCL == 0 || s_lastCR == 0 || real == 0) {
        linkLog("dung: sau 1 lenh fwd, go 'real <mm do bang thuoc>'");
        return;
    }
    float mL = real / s_lastCL, mR = real / s_lastCR;   // cung dau voi count (fwd tien: duong)
    s_mmpcL = fabsf(mL);
    s_mmpcR = fabsf(mR);
    linkLog("real %.1f mm: mm/count L %.5f R %.5f (ap dung tai cho)", real, s_mmpcL, s_mmpcR);
    linkLog("de xuat board: MM_PER_COUNT_L = %.4ff; MM_PER_COUNT_R = %.4ff (hien %.4f / %.4f)", s_mmpcL, s_mmpcR,
            MM_PER_COUNT_L, MM_PER_COUNT_R);
}

static void cmdRealDeg(const char* arg) {
    float deg = arg ? strtof(arg, nullptr) : 0;
    if (!s_haveLast || s_lastKind != Kind::TURN || deg == 0) {
        linkLog("dung: sau 1 lenh turn, go 'realdeg <do do thuc te>'");
        return;
    }
    float arc = 0.5f * (fabsf(s_lastCL * s_mmpcL) + fabsf(s_lastCR * s_mmpcR));
    float b = 2.0f * arc / (fabsf(deg) * PI_F / 180.0f);
    s_baseMm = b;
    linkLog("realdeg %.1f: cung TB %.1f mm -> B hieu dung %.1f mm (ap dung tai cho)", deg, arc, b);
    linkLog("de xuat board: WHEEL_BASE_MM = %.1ff (hien %.1f)", b, WHEEL_BASE_MM);
}

static void calibHelp() {
    linkLog("calib 1: danh dau mui xe; 'fwd 500' + 'go'; do quang duong that bang thuoc -> 'real <mm>'");
    linkLog("calib 2: (sau buoc 1) danh dau huong xe; 'turn 360' + 'go'; do goc that -> 'realdeg <do>'");
    linkLog("lap 2-3 lan, lay trung binh; ket qua chi trong RAM - nguoi dung duyet roi moi sua board_old.h");
    if (RUN_MODE_ID == 2) {
        s_calibNext = true;
        linkLog("calib: 1 lenh fwd / turn KE TIEP duoc chay toi %.0f s (binh thuong %.0f s)", MAP_CALIB_RUN_MS / 1000.0f,
                RUN_LIMIT_MS / 1000.0f);
    }
}

static void info() {
    float kp, ki, kd;
    speedCtrlGetGains(kp, ki, kd);
    linkLog("t06 [%s]: v %.0f mm/s (tran %d); A %.0f; Kc %.1f; lenh <= %.1f s; PID %.2f/%.2f/%.2f", RUN_MODE_NAME,
            s_vMax, (int)vXeMaxMmS(), MOVE_ACC_MM_S2, MOVE_KC, RUN_LIMIT_MS / 1000.0f, kp, ki, kd);
    linkLog("mm/count L %.5f R %.5f; B %.1f mm; gyro %s", s_mmpcL, s_mmpcR, s_baseMm, s_gyroOk ? "co" : "KHONG");
}

static void help() {
    linkLog("t06: fwd <mm> | turn <do> | go | stop | v <mm/s> | calib | real <mm> | realdeg <do> | info");
    linkLog("chan doan (KE BANH): jog L|R [%%] -> quay 1 banh, in count L/R");
    info();
}

static void onRaw(char* line) {
    char* cmd = strtok(line, " \t");
    if (!cmd) return;
    char* a1 = strtok(nullptr, " \t");
    char* a2 = strtok(nullptr, " \t");
    if (strcmp(cmd, "stop") == 0) {
        bool was = s_st == St::RUN;
        if (was) endRun(false, "stop");
        else { stopAll(); s_st = St::IDLE; }
        linkLog("STOP");
        return;
    }
    if (s_st == St::RUN || s_st == St::SETTLE) { linkLog("dang chay - chi nhan 'stop'"); return; }
    if (strcmp(cmd, "fwd") == 0) prep(Kind::FWD, a1);
    else if (strcmp(cmd, "turn") == 0) prep(Kind::TURN, a1);
    else if (strcmp(cmd, "jog") == 0) prepJog(a1, a2);
    else if (strcmp(cmd, "go") == 0) cmdGo();
    else if (strcmp(cmd, "v") == 0) {
        float v = a1 ? strtof(a1, nullptr) : 0;
        if (v < MOVE_V_MIN_MM_S) {
            linkLog("dung: v <mm/s> (>= %.0f; tren %.0f thi bi kep)", MOVE_V_MIN_MM_S, (double)vXeMaxMmS());
            return;
        }
        s_vMax = vXeMaxClamp(v, "v");   // ban 1.2.0 (hang muc C): KEP, khong tu choi
        linkLog("v toi da %.0f mm/s (%.1f rpm)", s_vMax, mmToRpm(s_vMax));
    } else if (strcmp(cmd, "calib") == 0) calibHelp();
    else if (strcmp(cmd, "real") == 0) cmdReal(a1);
    else if (strcmp(cmd, "realdeg") == 0) cmdRealDeg(a1);
    else if (strcmp(cmd, "info") == 0) info();
    else if (strcmp(cmd, "help") == 0) help();
    else linkLog("lenh la: %s (go 'help')", cmd);
}

static void tick() {
    bool ticked = speedCtrlTick();
    uint32_t now = millis();
    if (ticked) gyroTick(s_st == St::RUN || s_st == St::SETTLE, speedCtrlDtMs() / 1000.0f);
    if (s_st == St::RUN) {
        if (!safetyLinkOk(now)) { endRun(false, "mat ket noi agv-link > 500 ms"); return; }
        if (s_kind == Kind::JOG) {
            if (now - s_t0 >= JOG_MS) { stopAll(); s_tSettle = now; s_st = St::SETTLE; }
            return;
        }
        if (now - s_t0 > s_limitMs) { endRun(false, "qua thoi gian toi da 1 lenh"); return; }
        if (ticked) tickRun(now);
    } else if (s_st == St::SETTLE && now - s_tSettle >= MOVE_SETTLE_MS) {
        report();
        s_st = St::IDLE;
    }
}

void setup() {
    ioSafePinsInit();   // DONG DAU TIEN
    linkInit();
    linkSendBoot();
    initMotorMCPWM();   // ket thuc bang motorStopAll()
    encInit();
    speedCtrlInit();
    i2cInit();
    s_gyroOk = imuInit();   // khong co MPU -> chi mat dong "gyro Z" trong ket qua
    help();
}

void loop() {
    linkPoll(onRaw);
    tick();
}
