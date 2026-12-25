// t09_power.cpp - Buoc 9 (THEM 2026-11-24, ban 5.22 PHA A): DO TAI dong / ap pin 3S khi xe chay.
// Env new_t09_power (MAP, tren SAN). KHONG doi hanh vi an toan: watchdog lenh 500 ms, SETPOINT_TTL_MS
// giu nguyen. Tu ban 1.2.0 toc do cao nhat la V_XE_MAX dang dung (lenh `vmax`), khong con tran 200 mm/s
// cung va khong con tran 40 % PWM (nguoi dung duyet 2026-11-28).
//
// Muc dich: lay so lieu de CHOT nguong canh bao pin 3S o PHA B (hien chua co nguong nao, khong coi,
// khong dung xe vi pin 3S). Chay HINH SO 8 qua 6 tam o (config.h: T09_WP_I / T09_WP_J - deu thuoc
// 54 o lap duong duoc), T09_LOOPS = 2 vong moi luot, 4 luot toc do T09_LAP_PCT = 25 / 50 / 75 / 100 %
// cua V_XE_MAX DANG DUNG (lenh `vmax`). So tuyet doi doi theo `vmax`: ban 1.0.0 do voi tran dat 176
// -> 44 / 88 / 132 / 176 mm/s; ban 1.2.0 voi vmax 200 -> 50 / 100 / 150 / 200. Cac luot do o `vmax`
// khac nhau KHONG so truc tiep voi nhau duoc (truong rpm cua $CSV,META cho biet do o toc do nao).
//
// TAI DUNG module san co, KHONG sao chep ma: nav.cpp (GOTO / GO / may trang thai), follower.cpp,
// speed_ctrl.cpp, odometry.cpp, power.cpp (INA219), battery.cpp (pin 1S + coi), telemetry.cpp ($PWR),
// safety.cpp (can / ToF / pin 1S kiet / bien ban do), io.cpp.
//
// FIRMWARE KHONG TU CHAY KHI VUA BAT NGUON - phai go lenh:
//   pose [x y do]     xem / dat pose (dat xe o goc (0,0) huong +x roi go `pose 0 0 0`)
//   pin <V>           NHAP ap do bang DONG HO VAN NANG tai cuc pin 3S - BAT BUOC truoc luot dau;
//                     ghi vao $CSV,META,PWR kem ap INA219 cung thoi diem va do lech
//   lap <25|50|75|100>  bat dau 1 luot (2 vong so 8) o % do cua tran toc do
//   stop | pause | go   dung han luot / tam dung / chay tiep
//   pwr | i2c | vbat  in INA219 / bo dem loi I2C tung thiet bi / ap pin 1S
//   tof on|off|info | bt <none|low|crit> | mbt [none|low|crit] | pl [test|none] | path | info | help
//
// Dang chay: $CSV,PWR 10 Hz (T09_CSV_MS) + $PWR 1 Hz (telemetryPwrTick) + $ODO 20 Hz / $STA 5 Hz
// (nav.cpp). $CSV,NAV cua nav.cpp bi TAT (navSetCsvEnabled(false)) de agv_rec.py chi mo 1 file PWR.
// DUNG NGAY nhu t08 khi: can va cham, pin 1S kiet (CRIT), vat can ToF, mat link 500 ms, ra bien ban do,
// kep banh, qua han -> PAUSE + $CSV,END,PWR,ABORT (luot bi huy, phai go `lap` lai).
#include <Arduino.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "battery.h"
#include "board.h"
#include "config.h"
#include "io.h"
#include "uart_link.h"
#include "vmax.h"
#include "commands.h"
#include "encoder.h"
#include "motor.h"
#include "safety.h"
#include "speed_ctrl.h"
#include "odometry.h"
#include "i2c_bus.h"
#include "i2c_health.h"
#include "imu.h"
#include "follower.h"
#include "grid.h"
#include "nav.h"
#include "path_plan.h"
#include "power.h"
#include "motbatt.h"
#include "protocol.h"
#include "tof.h"
#include "telemetry.h"
#include "wbase.h"

static constexpr float RAD2DEG = 180.0f / 3.14159265f;
static bool s_gyroOk = false;
static int32_t s_pinMv = -1;        // ap dong ho tai cuc pin 3S (nhap bang lenh `pin`), -1 = chua nhap
static int32_t s_pinInaMv = -1;     // ap INA219 cung thoi diem nhap
static int s_lapPct = 0;            // % toc do cua luot dang chay (0 = khong chay)
static int s_leg = 0;               // chang da hoan thanh trong luot
static int s_legTotal = 0;          // tong so chang cua luot = T09_WP_N * T09_LOOPS + 1 (ve lai o giua)
static uint32_t s_tNextLeg = 0;     // moc lap duong chang ke tiep (0 = khong cho)
static uint32_t s_tCsv = 0, s_tRun0 = 0;

static void poseMm(float& x, float& y, float& thDeg) {
    Pose2D p = odomPose();
    x = p.x_m * 1000.0f;
    y = p.y_m * 1000.0f;
    thDeg = p.th_rad * RAD2DEG;
}

static void logPose() {
    float x, y, th;
    poseMm(x, y, th);
    int i = -1, j = -1;
    bool in = gridFromMm(lroundf(x), lroundf(y), i, j);
    linkLog("pose x %.0f y %.0f mm th %.1f do; o (%d;%d)%s; %s loc %u", x, y, th, i, j,
            !in ? " NGOAI LUOI" : (gridPlanOk(i, j) ? "" : " KHONG lap duong duoc"), navModeName(), (unsigned)navLoc());
}

static bool running() { return s_lapPct != 0; }

static void info() {
    linkLog("t09 [%s] DO TAI pin 3S: luot %s | chang %d/%d | v %.0f mm/s | 2 vong so 8", RUN_MODE_NAME,
            running() ? "DANG CHAY" : "dung", s_leg, s_legTotal, followerSpeed());
    // Ban 1.2.0: 4 muc tinh theo V_XE_MAX DANG DUNG (lenh `vmax`), khong con le dinh toc do 12 %.
    linkLog("luot co san: 25 / 50 / 75 / 100 %% cua V_XE_MAX %.0f mm/s (%s)", (double)vXeMaxMmS(),
            vXeMaxOverridden() ? "go tay / NVS" : "mac dinh");
    if (s_pinMv < 0) linkLog("CHUA nhap ap dong ho: go `pin <V>` (do tai CUC PIN 3S) truoc khi `lap`");
    else linkLog("pin dong ho %ld mV | INA219 luc nhap %ld mV | lech %ld mV", (long)s_pinMv, (long)s_pinInaMv,
                 (long)(s_pinInaMv - s_pinMv));
    powerPrintInfo();
    i2cHealthPrint();
    linkLog("can %s (L %d R %d) | pin 1S %s %ld mV | ToF %d mm | err %X", bumperAvailable() ? "co" : "KHONG",
            (int)bumperPressedL(), (int)bumperPressedR(), battLevelName(battLevel()), (long)battMilliVolt(),
            tofFiltMm(), (unsigned)safetyErrors());
    logPose();
    if (navMode() == NavMode::PAUSE) linkLog("PAUSE vi: %s (node %d/%d)", navPauseWhy(), pathIdx, finalPathLen);
}

static void help() {
    linkLog("t09: pose [x y do] | pin <V> (ap dong ho cuc pin 3S) | lap <25|50|75|100>");   // <= 95 ky tu
    linkLog("t09: stop | pause | go | path | pwr | i2c | vbat | info | help");
    linkLog("t09: tof on|off|info | bt <none|low|crit> | mbt [none|low|crit] | pl [test|none]");
    info();
}

// ---------------------------------------------------------------- mot luot (2 vong hinh so 8)
static void lapEnd(const char* status) {
    char body[32];
    snprintf(body, sizeof(body), "CSV,END,PWR,%s", status);
    linkSendBody(body);
    s_lapPct = 0;
    s_tNextLeg = 0;
    linkLog("luot KET THUC (%s): %d/%d chang", status, s_leg, s_legTotal);
}

// Lap duong + chay chang ke tiep. false = khong lap duoc (bao loi va huy luot).
static bool legStart() {
    int k = s_leg % T09_WP_N;
    long x = 0, y = 0;
    gridCenterMm(T09_WP_I[k], T09_WP_J[k], x, y);
    const char* why = navPlanGoto(x, y);
    if (!why) why = navGo();
    if (why) {
        linkLog("chang %d (o %d;%d, x %ld y %ld mm) KHONG chay duoc: %s", s_leg + 1, T09_WP_I[k], T09_WP_J[k], x, y,
                why);
        lapEnd("ABORT");
        return false;
    }
    linkLog("chang %d/%d -> o (%d;%d) x %ld y %ld mm, v %.0f mm/s", s_leg + 1, s_legTotal, T09_WP_I[k],
            T09_WP_J[k], x, y, followerSpeed());
    return true;
}

static void cmdLap(const char* arg) {
    if (running()) { linkLog("dang chay luot %d %% - go `stop` truoc", s_lapPct); return; }
    long pct = arg ? strtol(arg, nullptr, 10) : 0;
    int found = -1;
    for (int k = 0; k < T09_LAP_N; k++) if (T09_LAP_PCT[k] == (int)pct) found = k;
    if (found < 0) {
        linkLog("dung: lap <25|50|75|100> (%% cua V_XE_MAX %.0f mm/s) - dung dung 4 muc nay",
                (double)vXeMaxMmS());
        return;
    }
    if (s_pinMv < 0) { linkLog("CHUA nhap ap dong ho: go `pin <V>` (cuc pin 3S) truoc luot dau"); return; }
    if (navLoc() == NAV_LOC_NONE) { linkLog("chua dinh vi: dat xe o goc (0,0) huong +x roi go `pose 0 0 0`"); return; }
    if (safetyStopNow()) {
        linkLog("khong chay: %s (can L %d R %d; pin 1S %ld mV; ToF %d mm)", safetyStopWhy()[0] ? safetyStopWhy() : "an toan",
                (int)bumperPressedL(), (int)bumperPressedR(), (long)battMilliVolt(), tofFiltMm());
        return;
    }
    float v = vXeMaxMmS() * (float)T09_LAP_PCT[found] / 100.0f;
    if (v < MOVE_V_MIN_MM_S) v = MOVE_V_MIN_MM_S;       // san duoi de vuot deadband
    followerSetSpeed(v);                                 // tu kep ve V_XE_MAX
    s_lapPct = T09_LAP_PCT[found];
    s_leg = 0;
    s_legTotal = T09_WP_N * T09_LOOPS + 1;               // +1: chang cuoi ve lai o giua -> dong hinh so 8
    s_tRun0 = millis();
    s_tCsv = 0;
    // $CSV,META,PWR: 13 truong dau theo META_KEYS cua agv_rec.py, 4 truong cuoi rieng cua t09
    // (pin dong ho [V], ap INA219 luc nhap [mV], do lech [mV], % luot).
    float kp, ki, kd;
    speedCtrlGetGains(kp, ki, kd);
    char body[PROTO_BODY_MAX + 1];
    snprintf(body, sizeof(body),
             "CSV,META,PWR,B,%.1f,%.1f,%.4f,%.4f,%.4f,%.1f,%lu,%d,%s,%d%%,%.1f,%.3f,%ld,%ld",
             ENC_CPR_L, ENC_CPR_R, (double)kp, (double)ki, (double)kd, (double)followerSpeed(),
             (unsigned long)NAV_RUN_MAX_MS, SPEED_MA_WIN, RUN_MODE_NAME, s_lapPct, (double)wheelBaseMm(),
             (double)s_pinMv / 1000.0, (long)s_pinInaMv, (long)(s_pinInaMv - s_pinMv));
    linkSendBody(body);
    linkLog("LUOT %d %%: v %.0f mm/s, %d chang (%d vong so 8) - `stop` de huy", s_lapPct, followerSpeed(),
            s_legTotal, T09_LOOPS);
    legStart();
}

static void cmdPin(const char* arg) {
    if (!arg) {
        if (s_pinMv < 0) linkLog("pin: CHUA nhap - go `pin <V>` (do dong ho tai cuc pin 3S, vd `pin 12.1`)");
        else linkLog("pin dong ho %ld mV | INA219 luc nhap %ld mV | lech %ld mV", (long)s_pinMv, (long)s_pinInaMv,
                     (long)(s_pinInaMv - s_pinMv));
        return;
    }
    float v = strtof(arg, nullptr);
    if (v < 5.0f || v > 14.0f) {
        linkLog("pin: nhap VOLT tai cuc pin 3S trong 5..14 V (vd `pin 12.1`) - nhan %.2f", (double)v);
        return;
    }
    const PowerSample* p = powerLastSample();
    s_pinMv = (int32_t)lroundf(v * 1000.0f);
    s_pinInaMv = (p && powerPresent()) ? p->busMv : -1;
    if (s_pinInaMv < 0)
        linkLog("pin %ld mV da ghi nhan - INA219 CHUA co so do (hoac MAT KET NOI) nen chua so sanh duoc",
                (long)s_pinMv);
    else
        linkLog("pin %ld mV (dong ho) | INA219 %ld mV | lech %ld mV (%.1f %%)", (long)s_pinMv, (long)s_pinInaMv,
                (long)(s_pinInaMv - s_pinMv), (double)(s_pinInaMv - s_pinMv) * 100.0 / (double)s_pinMv);
}

static void onRaw(char* line) {
    char* cmd = strtok(line, " \t");
    if (!cmd) return;
    char* a1 = strtok(nullptr, " \t");
    char* a2 = strtok(nullptr, " \t");
    char* a3 = strtok(nullptr, " \t");
    if (strcmp(cmd, "stop") == 0) {
        navStop();
        if (running()) lapEnd("ABORT");
        linkLog("STOP");
        return;
    }
    if (strcmp(cmd, "pause") == 0) { navPause("USER"); linkLog("%s", navModeName()); return; }
    if (strcmp(cmd, "info") == 0) { info(); return; }
    if (strcmp(cmd, "path") == 0) { navPrintPath(); return; }
    if (strcmp(cmd, "help") == 0) { help(); return; }
    if (strcmp(cmd, "pwr") == 0) { powerPrintInfo(); return; }
    if (strcmp(cmd, "i2c") == 0) { i2cHealthPrint(); return; }
    if (strcmp(cmd, "vbat") == 0) { battPrintVbat(); return; }
    if (strcmp(cmd, "bt") == 0) { battCmdBt(a1, millis()); return; }
    if (strcmp(cmd, "mbt") == 0) { mot3sCmdMbt(a1, millis()); return; }
    if (strcmp(cmd, "tof") == 0) { tofCmd(a1); return; }
    if (strcmp(cmd, "pl") == 0) { safetyCmdPl(a1, millis()); return; }
    if (strcmp(cmd, "pin") == 0) { cmdPin(a1); return; }
    if (strcmp(cmd, "pose") == 0 && !a1) { logPose(); return; }
    if (navMode() == NavMode::RUN) { linkLog("dang RUN - chi nhan stop / pause / info / path / pwr / i2c"); return; }
    if (strcmp(cmd, "lap") == 0) cmdLap(a1);
    else if (strcmp(cmd, "go") == 0) {
        const char* why = navGo();
        if (why) linkLog("khong chay duoc: %s (trang thai %s)", why, navModeName());
        else linkLog("chay tiep chang %d/%d", s_leg + 1, s_legTotal);
    } else if (strcmp(cmd, "pose") == 0) {
        if (!a2 || !a3) { linkLog("dung: pose <x_mm> <y_mm> <do>  (khong tham so = xem pose)"); return; }
        navSetPoseManual(strtof(a1, nullptr), strtof(a2, nullptr), strtof(a3, nullptr) / RAD2DEG);
        logPose();
    } else linkLog("lenh la: %s (go 'help')", cmd);
}

// $CSV,PWR,<t_ms>,bat3s_mV,cur_mA,pow_mW,bat1s_mV,v_dat,x_mm,y_mm,th_do,pwmL,pwmR
// Mat INA219 -> 3 truong dau de RONG (khong ghi 0): doc lai CSV se thay ro "khong co so do".
static void csvRow(uint32_t now) {
    float x, y, th;
    poseMm(x, y, th);
    int32_t busMv = 0, curMa = 0, powMw = 0;
    bool ina = powerRead(busMv, curMa, powMw);
    char num[3][14];
    if (ina) {
        snprintf(num[0], sizeof(num[0]), "%ld", (long)busMv);
        snprintf(num[1], sizeof(num[1]), "%ld", (long)curMa);
        snprintf(num[2], sizeof(num[2]), "%ld", (long)powMw);
    } else {
        num[0][0] = num[1][0] = num[2][0] = '\0';
    }
    char body[PROTO_BODY_MAX + 1];
    snprintf(body, sizeof(body), "CSV,PWR,%lu,%s,%s,%s,%ld,%.0f,%.0f,%.0f,%.1f,%.0f,%.0f",
             (unsigned long)(now - s_tRun0), num[0], num[1], num[2], (long)battMilliVolt(),
             (double)followerSpeed(), (double)x, (double)y, (double)th, (double)speedCtrlPctL(),
             (double)speedCtrlPctR());
    linkSendBody(body);
}

// Chay MOI vong loop(): can va cham / pin 1S kiet / vat can -> dung motor ngay (giong t08).
static void safetyGuard() {
    if (!safetyTick(millis())) return;
    if (navMode() == NavMode::RUN) navPause(safetyStopWhy(), tofFiltMm());
    else speedCtrlOff();
}

static void tick() {
    if (!speedCtrlTick()) return;
    uint32_t now = millis();
    float dt = speedCtrlDtMs() / 1000.0f;
    int32_t l, r;
    encRead(l, r);
    bool motorOff = speedCtrlPctL() == 0.0f && speedCtrlPctR() == 0.0f;
    odomTick(l, r, motorOff, dt);
    NavMode before = navMode();
    navTick(now, dt);
    NavMode m = navMode();

    if (running()) {
        if (m == NavMode::RUN && now - s_tCsv >= T09_CSV_MS) {
            s_tCsv = now;
            csvRow(now);
        }
        if (m != before && m == NavMode::DONE) {        // xong 1 chang
            s_leg++;
            linkLog("chang %d/%d XONG (sai so %.0f mm)", s_leg, s_legTotal, followerLastErrMm());
            if (s_leg >= s_legTotal) lapEnd("OK");
            else s_tNextLeg = now + T09_LEG_GAP_MS;     // nghi ngan cho pose on dinh roi lap chang sau
        } else if (m != before && (m == NavMode::PAUSE || m == NavMode::FAULT)) {
            linkLog("luot BI HUY o chang %d/%d: %s", s_leg + 1, s_legTotal, navPauseWhy());
            lapEnd("ABORT");
        }
        if (s_tNextLeg && (int32_t)(now - s_tNextLeg) >= 0) {
            s_tNextLeg = 0;
            legStart();
        }
    }
}

void setup() {
    ioSafePinsInit();   // DONG DAU TIEN
    linkInit();
    linkSendBoot();
    ioInit();
    initMotorMCPWM();   // ket thuc bang motorStopAll()
    encInit();
    speedCtrlInit();
    i2cHealthInit();    // bo dem suc khoe I2C theo tung thiet bi - truoc moi giao dich
    i2cInit();
    powerInit();        // INA219 (sau i2cInit): ap pin 3S + dong motor
    battInit();
    mot3sInit();        // canh bao pin 3S (ban 5.23): CRIT -> dung luot do ngay
    telemetryInit();    // chi kenh PWR ($PWR 1 Hz)
    tofInit();
    s_gyroOk = imuInit();
    odomInit();
    odomSetGyroPresent(s_gyroOk);
    safetyInit();
    navInit();
    navSetCsvEnabled(false);   // $CSV,NAV cua nav.cpp TAT - t09 ghi $CSV,PWR rieng
    linkLog("t09: DO TAI pin 3S. Firmware KHONG tu chay - go `help`. Gyro %s", s_gyroOk ? "co" : "KHONG");
    help();
}

void loop() {
    linkPoll(onRaw);
    ioPoll();
    battPoll(millis());
    powerPoll(millis());          // INA219 moi 200 ms (KHONG cho)
    mot3sPoll(millis());          // muc pin 3S (mat INA219 -> OK, khong bao gio dung xe)
    i2cHealthTick(millis());
    telemetryPwrTick(millis());   // $PWR 1 Hz (5 truong)
    tofPoll(millis());
    safetyGuard();
    tick();
}
