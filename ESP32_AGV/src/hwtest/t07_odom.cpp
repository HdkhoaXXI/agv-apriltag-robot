// t07_odom.cpp - Buoc 7: odometry x, y, theta (PLAN_AGV_NEW.md 4.6). Env old_t07_odom_map (MAP, tren SAN).
// Env old_t07_odom_bench (BENCH, KE BANH): cung code, gw = 0 (huong tu encoder vi than xe khong quay) - de thu
// cong don encoder qua nhieu vong `sq` lien tiep ma khong can san.
// Odometry (odometry.cpp): quang duong tu encoder (MM_PER_COUNT), goc = gyro Z (tru bias, nhan he so `gk`, ZUPT khi
// dung yen) tron voi encoder theo trong so `gw`; gyro hong (GYRO_BAD) -> encoder. Canh di thang: dieu khien nhu t06
// (PID toc do + profile + can bang count, move_core.h). Goc quay: KET THUC THEO HUONG DA HOP NHAT toi huong tuyet doi
// huong_dau + k x 90 do (2026-11-13: gyro sat thuc te hon encoder o ca 2 chieu; huong tuyet doi -> sai so khong cong don).
//
// Lenh go tay (khong '$'):
//   pose [x_mm y_mm do]  dat / xem pose (mac dinh 0 0 0 = goc = diem xuat phat, huong +x)
//   sq <mm> [cw]         hinh vuong canh <mm>, 4 x (di thang, quay 90 do); tu pose 0 0 0:
//                        ccw (mac dinh) (0,0)->(mm,0)->(mm,mm)->(0,mm)->(0,0); cw (0,0)->(mm,0)->(mm,-mm)->(0,-mm)->(0,0); 'go' de chay
//   go | stop | v <mm/s> | gk <he so gyro> | gb <bias gyro khi motor chay, do/s> | gw <0..1 trong so gyro> | info | help
//   stat [0]             chan doan: gyro (bias, tho min/max, troi tu do, loi I2C, bao hoa, GYRO_BAD, ZUPT), encoder
//                        (so lan tran, ngat), mau bi loai; `stat 0` = xoa bo dem + dat moc do troi
//   vbat                 in cua so do ap pin gan nhat + che do hieu chuan VBAT_CAL_* (chi IN)
//   bt <none|low|crit>   EP muc bao pin 1S de thu coi + duong dung motor (`bt crit` -> DUNG, nhu pin kiet that)
//   mbt [none|low|crit]  xem / EP muc bao PIN 3S (ban 5.23; `mbt crit` -> DUNG, nhu pin 3S kiet that)
//   tof on|off|info      bat / tat duong dung xe theo ToF; info = so doc + bo dem (chi IN)
//   pl [test|none]       xem / EP trang thai MAT Pi (`pl test` = ep PI_LOST 20 s de nghe coi tren ban)
// LUON (ca khi dung yen, them 2026-11-21 - nguoi dung duyet): $PWR,<t_ms>,<mV pin>,, moi TLM_PWR_MS = 1000 ms
// qua telemetryPwrTick() - CHI kenh PWR, khong goi telemetryPoll() (se sinh khung trung $ODO/$STA).
// De tools/telemetry_log.py ghi duoc dien ap ra ~/agv_logs/telemetry.log (viec E-11).
// Dung yen: day xe bang tay -> $LOG pose moi 100 ms khi pose doi (kiem tra dau: toi -> x tang, sang trai -> y tang,
// quay trai -> theta tang). Dang chay: $CSV,ODOM,t_ms,x,y,th,th_enc,th_gyro,doan,cntL,cntR,pwmL,pwmR moi 100 ms
// (cnt = count tu luc 'go'). Cuoi moi doan: |goc enc - goc gyro| > ODOM_SLIP_DEG -> $LOG SLIP.
// Ket thuc: sai so dong vong theo odometry (pose cuoi - pose dau) -> so voi do thuc te tren san.
// An toan (them 2026-11-21, nguoi dung duyet cho env nay): CAN VA CHAM nhan -> dung motor ngay (<= ~25 ms:
// chong doi 20 ms cua io.cpp + safetyTick() chay moi vong loop()), $EVT,LIMIT,<L|R>, coi keu;
// PIN kiet (<= BATT_CRIT_MV, loc BATT_CONFIRM_N lan) -> dung motor + coi chu ky 1 s (battery.cpp);
// VAT CAN ToF phia truoc (trung vi TOF_MEDIAN_N mau) < tofStopMm() -> dung motor, < tofWarnMm() -> coi nhac
// (CHI khi dang TIEN; lui / quay tai cho khong bi chan). Mat cam bien ToF -> $EVT,TOF_FAIL, khong treo loop.
// An toan: link > 500 ms -> dung; tuong + vat can (safetyMapBoundsOk) moi tick; khong quay khi gan tuong / vat can
// (safetyMapTurnOk); kiem tra truoc 4 canh + 4 goc hinh vuong; moi doan <= HWTEST_MAX_RUN_MS, ca lenh <= ODOM_SQ_MAX_MS; ket banh / chay nguoc -> dung.
// MAT Pi (them 2026-11-21, nguoi dung duyet): khong nhan duoc khung hop le nao >= PI_LOST_MS (60 s)
// -> $EVT,PI_LOST + coi keu nhip 10 / 100 ms lien tuc (uu tien duoi BATT CRIT, tren BATT WARN) cho den
// khi co khung lai -> tu im + $EVT,PI_BACK,<so giay mat>. GIAM SAT THU DONG: agv-link luon $PING dinh ky
// (200 ms CHAY_XE / 10 s NGHI) nen ESP KHONG gui gi them. KHONG dung motor (viec do la cua watchdog
// lenh 500 ms). Lenh `pl test` ep trang thai 20 s de nghe coi tren ban. Logic: pilost_core.h + safety.cpp.
#include <Arduino.h>
#include <math.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include "battery.h"
#include "vbatthr.h"
#include "board.h"
#include "config.h"
#include "io.h"
#include "uart_link.h"
#include "vmax.h"
#include "telemetry.h"
#include "encoder.h"
#include "motor.h"
#include "safety.h"
#include "speed_ctrl.h"
#include "kinematics.h"
#include "move_core.h"
#include "odom_core.h"
#include "odometry.h"
#include "i2c_bus.h"
#include "i2c_health.h"
#include "motbatt.h"
#include "power.h"
#include "imu.h"
#include "gyrocw.h"
#include "tof.h"

static constexpr float PI_F = MOVE_PI;
static constexpr float RAD2DEG = 180.0f / MOVE_PI;
static constexpr uint32_t STALL_MS = 1000;
static constexpr int N_SEG = 8;   // chan = canh, le = goc 90 do

enum class St : uint8_t { IDLE, ARMED, RUN, PAUSE, ABORTED };

static St s_st = St::IDLE;
static float s_side = 0;
static int s_dir = 1;               // +1 = nguoc chieu kim dong ho
static int s_seg = 0;
static bool s_segTurn = false;
static int s_sgnL = 1, s_sgnR = 1;
static float s_segMm = 0, s_v = 0;
static float s_vMax = MOVE_V_DEFAULT_MM_S;
static uint32_t s_tRun0 = 0, s_tSeg0 = 0, s_tPause = 0;
static int32_t s_c0L = 0, s_c0R = 0;       // count dau doan
static int32_t s_cRunL = 0, s_cRunR = 0;   // count luc 'go' (cot cntL / cntR cua CSV)
static float s_thRun0 = 0;                 // huong hop nhat (khong cuon) luc 'go'
static float s_thTgt = 0;                  // huong dich (khong cuon) cua goc dang quay
static float s_segEnc0 = 0, s_segGyro0 = 0;   // goc tich luy dau doan (kiem tra SLIP)
static int s_slipN = 0;
static bool s_gyroBadPrev = false;
static float s_drift0 = 0;                 // moc do troi gyro tu do (`stat 0`)
static uint32_t s_tStat0 = 0;
static uint32_t s_stallSince[2] = {0, 0};
static Pose2D s_start = {0, 0, 0};
static int s_tickN = 0;
static float s_prX = 1e9f, s_prY = 1e9f, s_prTh = 1e9f;   // pose da in lan cuoi (dung yen)

static bool s_gyroOk = false;   // imuInit() thanh cong

static const char* stopMsg(const char* w);   // ly do dung cua safetyTick() -> cau tieng Viet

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
static bool moving() { return s_st == St::RUN || s_st == St::PAUSE || s_st == St::ABORTED; }

// Moi tick 20 ms, MOI trang thai: encoder + gyro -> odometry (noi DUY NHAT cap nhat pose).
static void odomTickAll(float dt) {
    int32_t l, r;
    encRead(l, r);
    bool motorOff = speedCtrlPctL() == 0.0f && speedCtrlPctR() == 0.0f;
    odomTick(l, r, motorOff, dt);
    bool bad = odomDiag().gyroBad;
    if (bad != s_gyroBadPrev) {
        s_gyroBadPrev = bad;
        if (bad) linkLog("CANH BAO GYRO_BAD: gyro loi / bao hoa > %d mau lien tiep - huong chuyen sang ENCODER", GYRO_BAD_MAX);
        else linkLog("gyro tot lai (%d mau lien tiep) - huong tro ve gyro", GYRO_RECOVER_N);
    }
}

static void poseMm(float& x, float& y, float& thDeg) {
    Pose2D p = odomPose();
    x = p.x_m * 1000.0f;
    y = p.y_m * 1000.0f;
    thDeg = p.th_rad * RAD2DEG;
}

static void printPose(uint32_t now) {
    float x, y, th;
    poseMm(x, y, th);
    if (moving()) {
        OdomDiag d = odomDiag();
        int32_t l, r;
        encRead(l, r);
        sendCsv("ODOM,%lu,%.0f,%.0f,%.1f,%.1f,%.1f,%d,%ld,%ld,%.0f,%.0f", (unsigned long)(now - s_tRun0), x, y, th,
                d.thEncDeg, d.thGyroDeg, s_seg, (long)(l - s_cRunL), (long)(r - s_cRunR), speedCtrlPctL(), speedCtrlPctR());
        return;
    }
    if (fabsf(x - s_prX) < 2.0f && fabsf(y - s_prY) < 2.0f && fabsf(th - s_prTh) < 0.5f) return;
    s_prX = x; s_prY = y; s_prTh = th;
    linkLog("pose x %.0f y %.0f mm th %.1f do", x, y, th);
}

static void report(bool ok) {
    float x, y, th;
    poseMm(x, y, th);
    float dx = x - s_start.x_m * 1000.0f, dy = y - s_start.y_m * 1000.0f;
    float dth = odomWrap(odomPose().th_rad - s_start.th_rad) * RAD2DEG;
    float th0 = s_start.th_rad * RAD2DEG;
    linkLog("sq %.0f %s: %s tai doan %d/%d. pose x %.0f y %.0f mm th %.1f do", s_side, s_dir > 0 ? "ccw" : "cw",
            ok ? "XONG" : "DUNG", ok ? N_SEG : s_seg + 1, N_SEG, x, y, th);
    linkLog("dong vong (odometry): sai so x %.0f y %.0f mm (|d| %.0f) theta %.1f do", dx, dy, sqrtf(dx * dx + dy * dy), dth);
    OdomDiag d = odomDiag();
    linkLog("goc tich luy: encoder %.1f gyro %.1f hop nhat %.1f do (ly tuong %d); gk %.4f gw %.2f bias %.2f", d.thEncDeg - th0,
            d.thGyroDeg - th0, d.thFusedDeg - th0, ok ? 360 * s_dir : 0, odomGyroScale(), odomGyroWeight(), d.biasDps);
    linkLog("doan SLIP %d; gyro loi %lu bao hoa %lu GYRO_BAD %lu; enc loai %lu; dt la %lu", s_slipN,
            (unsigned long)d.nGyroFail, (unsigned long)d.nGyroSat, (unsigned long)d.nGyroBad, (unsigned long)d.nEncReject,
            (unsigned long)d.nDtBad);
    if (ok) linkLog("do tren san: tam xe lech vach xuat phat bao nhieu mm + lech huong -> so voi dong tren");
}

static void abortRun(const char* why) {
    speedCtrlOff();
    linkLog("DUNG: %s", why);
    sendCsv("END,ODOM,ABORT");
    s_tPause = millis();
    s_st = St::ABORTED;   // cho dung han roi in ket qua
}

// Cuoi moi doan (sau khi dung han): so goc encoder voi goc gyro cua rieng doan do.
static void checkSlip() {
    OdomDiag d = odomDiag();
    float dEnc = d.thEncDeg - s_segEnc0, dGyro = d.thGyroDeg - s_segGyro0;
    if (!d.gyroPresent || d.gyroBad || odomGyroWeight() <= 0.0f) return;   // khong co gyro tin duoc de so
    if (fabsf(dEnc - dGyro) > ODOM_SLIP_DEG) {
        s_slipN++;
        linkLog("SLIP doan %d (%s): encoder %.1f gyro %.1f do, lech %.1f > %.0f (banh truot / encoder dem sai)", s_seg + 1,
                s_segTurn ? "quay" : "thang", dEnc, dGyro, dEnc - dGyro, ODOM_SLIP_DEG);
    }
}

static void startSeg() {
    s_segTurn = (s_seg & 1) != 0;
    float x = s_side;
    OdomDiag d = odomDiag();
    s_segEnc0 = d.thEncDeg;
    s_segGyro0 = d.thGyroDeg;
    if (s_segTurn) {
        float px, py, th;
        poseMm(px, py, th);
        const char* why = nullptr;
        if (!safetyMapTurnOk(px, py, &why)) { abortRun(why); return; }
        // Huong dich TUYET DOI: huong luc 'go' + k x 90 do -> lech cua doan thang truoc duoc sua o goc nay.
        s_thTgt = s_thRun0 + s_dir * 90.0f * ((s_seg + 1) / 2);
        x = s_thTgt - d.thFusedDeg;
        if (x * s_dir < ODOM_TURN_MIN_DEG || x * s_dir > ODOM_TURN_MAX_DEG) {
            linkLog("goc can quay %.1f do ngoai %.0f..%.0f (doan thang lech qua nhieu)", x, ODOM_TURN_MIN_DEG, ODOM_TURN_MAX_DEG);
            abortRun("goc quay bat thuong");
            return;
        }
    }
    moveWheelSigns(s_segTurn, x, s_sgnL, s_sgnR);
    s_segMm = moveWheelDistMm(s_segTurn, x, WHEEL_BASE_MM);
    encRead(s_c0L, s_c0R);
    s_v = 0;
    s_stallSince[0] = s_stallSince[1] = 0;
    s_tSeg0 = millis();
    s_st = St::RUN;
}

// Nhu tickRun() cua t06_move.cpp
static void tickSeg(uint32_t now, float dt) {
    int32_t l, r;
    encRead(l, r);
    float pL = s_sgnL * (l - s_c0L) * MM_PER_COUNT_L, pR = s_sgnR * (r - s_c0R) * MM_PER_COUNT_R;
    float rem = s_segMm - 0.5f * (pL + pR);
    if (s_segTurn) {
        // Quang con lai theo HUONG HOP NHAT (gyro chinh; GYRO_BAD / gw 0 -> encoder), doi ra mm cung banh.
        float remDeg = (s_thTgt - odomDiag().thFusedDeg) * s_dir;
        if (0.5f * (pL + pR) > ODOM_TURN_ARC_MAX_FRAC * s_segMm + 20.0f) {
            abortRun("banh da quay qua 1,5 x cung ma huong chua toi (truot banh / gyro sai)");
            return;
        }
        rem = remDeg > 0 ? moveWheelDistMm(true, remDeg, WHEEL_BASE_MM) : 0.0f;
    }
    if (rem <= MOVE_TOL_MM) {
        speedCtrlOff();
        s_tPause = now;
        s_st = St::PAUSE;
        return;
    }
    s_v = moveProfileV(s_v, dt, s_vMax, rem);
    float rL, rR;
    moveWheelRpm(s_v, pL, pR, s_sgnL, s_sgnR, wheelMmPerEncRev(), runMaxWheelRpm(vXeMaxMmS()), rL, rR);
    speedCtrlSetRpm(rL, rR);

    float rpm[2] = {speedCtrlRpmL(), speedCtrlRpmR()}, pct[2] = {speedCtrlPctL(), speedCtrlPctR()};
    int sg[2] = {s_sgnL, s_sgnR};
    for (int k = 0; k < 2; k++) {
        if (fabsf(pct[k]) >= 10.0f && fabsf(rpm[k]) < 0.5f) {
            if (!s_stallSince[k]) s_stallSince[k] = now;
            if (now - s_stallSince[k] > STALL_MS) { abortRun(k ? "ket banh R" : "ket banh L"); return; }
        } else s_stallSince[k] = 0;
        if (sg[k] * rpm[k] < -10.0f && now - s_tSeg0 > 300) { abortRun(k ? "banh R chay nguoc" : "banh L chay nguoc"); return; }
    }
}

// Kiem tra truoc: 4 canh (moi SQ_CHECK_STEP_MM) trong vung trong; 4 goc du cho quay.
static constexpr float SQ_CHECK_STEP_MM = 50.0f;
static bool squareOk(float side, int dir) {
    float x, y, thDeg;
    poseMm(x, y, thDeg);
    float th = thDeg / RAD2DEG;
    const char* why = nullptr;
    for (int k = 0; k < 4; k++) {
        float x0 = x, y0 = y;
        for (float d = 0; d < side; d += SQ_CHECK_STEP_MM) {
            if (!safetyMapBoundsOk(x0 + d * cosf(th), y0 + d * sinf(th), &why)) {
                linkLog("tu choi sq: canh %d tai x %.0f y %.0f mm: %s", k + 1, x0 + d * cosf(th), y0 + d * sinf(th), why);
                return false;
            }
        }
        x = x0 + side * cosf(th);
        y = y0 + side * sinf(th);
        th += dir * PI_F / 2.0f;
        if (!safetyMapBoundsOk(x, y, &why) || !safetyMapTurnOk(x, y, &why)) {
            linkLog("tu choi sq: goc %d (x %.0f y %.0f mm): %s", k + 1, x, y, why);
            linkLog("goi y: dat xe o goc (0, 0), 'pose 0 0 0' roi sq 600 (goc cach tuong / vat can >= %d mm)",
                    MAP_TURN_CLEAR_MM);
            return false;
        }
    }
    return true;
}

static void prepSq(const char* a1, const char* a2) {
    float side = a1 ? strtof(a1, nullptr) : 0;
    int dir = (a2 && strcmp(a2, "cw") == 0) ? -1 : 1;
    float maxSide = (float)(MAP_X_MAX_MM - MAP_X_MIN_MM - 2 * MAP_TURN_CLEAR_MM);
    if (side < ODOM_SQ_MIN_MM || side > maxSide) {
        linkLog("dung: sq <mm> [cw] (%.0f..%.0f mm)", ODOM_SQ_MIN_MM, maxSide);
        return;
    }
    float tSide = side / s_vMax + s_vMax / MOVE_ACC_MM_S2 + 0.3f;
    float arc = moveWheelDistMm(true, 90, WHEEL_BASE_MM);
    float tTurn = arc / s_vMax + s_vMax / MOVE_ACC_MM_S2 + 0.3f;
    float tEst = 4.0f * (tSide + tTurn) + N_SEG * MOVE_SETTLE_MS / 1000.0f;
    if (tSide * 1000.0f > HWTEST_MAX_RUN_MS || tEst * 1000.0f > ODOM_SQ_MAX_MS) {
        linkLog("qua dai: canh %.1f s (<= %.0f), ca vong %.1f s (<= %.0f)", tSide, HWTEST_MAX_RUN_MS / 1000.0f, tEst,
                ODOM_SQ_MAX_MS / 1000.0f);
        return;
    }
    if (!squareOk(side, dir)) return;
    s_side = side;
    s_dir = dir;
    s_st = St::ARMED;
    linkLog("sq %.0f %s: v %.0f mm/s; uoc %.0f s. Dung yen >= 2 s roi 'go'", side, dir > 0 ? "ccw" : "cw", s_vMax, tEst);
}

static void cmdGo() {
    if (s_st != St::ARMED) { linkLog("chua co lenh - sq <mm> truoc"); return; }
    if (!RUN_MOTOR_ALLOWED) { linkLog("env khong co che do chay (NONE)"); return; }
    if (!safetyLinkOk(millis())) { linkLog("chua co link agv-link (PROTO) - khong chay motor"); return; }
    if (safetyStopNow()) {
        linkLog("khong chay: %s (can L %d R %d; pin %s %ld mV; ToF %d mm) - don nguyen nhan roi 'go' lai",
                stopMsg(safetyStopWhy()), (int)bumperPressedL(), (int)bumperPressedR(), battLevelName(battLevel()),
                (long)battMilliVolt(), tofFiltMm());
        return;
    }
    if (!squareOk(s_side, s_dir)) { s_st = St::IDLE; return; }   // pose co the da doi tu luc 'sq'
    odomSetPose(odomPose());   // dat lai goc tich luy (enc / gyro / hop nhat) = huong hien tai
    s_start = odomPose();
    s_thRun0 = odomDiag().thFusedDeg;
    s_slipN = 0;
    odomDiagResetStats();
    encRead(s_cRunL, s_cRunR);
    float kp, ki, kd;
    speedCtrlGetGains(kp, ki, kd);
    sendCsv("META,ODOM,B,%.1f,%.1f,%.4f,%.4f,%.4f,%.1f,%lu,%d,%s,%.1f,%.1f", ENC_CPR_L, ENC_CPR_R, kp, ki, kd,
            mmToRpm(s_vMax), (unsigned long)ODOM_SQ_MAX_MS, SPEED_MA_WIN, RUN_MODE_NAME, s_side * s_dir, WHEEL_BASE_MM);
    if (s_gyroOk && odomDiag().biasN < 1) linkLog("canh bao: chua do duoc bias gyro (can dung yen >= 1,5 s truoc 'go')");
    s_tRun0 = millis();
    s_seg = 0;
    startSeg();
}

static void cmdPose(const char* a1, const char* a2, const char* a3) {
    if (a1 && a2 && a3) {
        float deg = strtof(a3, nullptr);
        odomSetPose(Pose2D{strtof(a1, nullptr) / 1000.0f, strtof(a2, nullptr) / 1000.0f, deg / RAD2DEG});
        if (s_st == St::ARMED) { s_st = St::IDLE; linkLog("pose doi -> huy lenh sq dang cho"); }
    } else if (a1) { linkLog("dung: pose <x_mm> <y_mm> <do>  (khong tham so = xem pose)"); return; }
    float x, y, th;
    poseMm(x, y, th);
    s_prX = x; s_prY = y; s_prTh = th;
    linkLog("pose x %.0f y %.0f mm th %.1f do", x, y, th);
}

static void info() {
    float kp, ki, kd;
    speedCtrlGetGains(kp, ki, kd);
    linkLog("t07 [%s]: v %.0f mm/s (tran %d); PID %.2f/%.2f/%.2f; mm/count %.4f/%.4f; B %.1f mm", RUN_MODE_NAME, s_vMax,
            (int)vXeMaxMmS(), kp, ki, kd, MM_PER_COUNT_L, MM_PER_COUNT_R, WHEEL_BASE_MM);
    OdomDiag d = odomDiag();
    linkLog("gyro %s: gk %.4f gb %.3f gw %.2f bias %.2f do/s (%d cua so 1 s)%s", s_gyroOk ? "co" : "KHONG (chi encoder)",
            odomGyroScale(), odomGyroMoveBias(), odomGyroWeight(), d.biasDps, d.biasN, d.gyroBad ? " GYRO_BAD" : "");
    linkLog("tuong x %d..%d y %d..%d mm; le %d; quay cach tuong/vat can >= %d", MAP_X_MIN_MM, MAP_X_MAX_MM, MAP_Y_MIN_MM,
            MAP_Y_MAX_MM, MAP_MARGIN_MM, MAP_TURN_CLEAR_MM);
    linkLog("can %s (L %d R %d) | pin %s %s %ld mV (canh bao %d / nguy kich %d) | err %X%s",
            bumperAvailable() ? "co" : "KHONG", (int)bumperPressedL(), (int)bumperPressedR(),
            battAvailable() ? "co" : "KHONG", battLevelName(battLevel()), (long)battMilliVolt(),
            vbatThrLowMv(), vbatThrCritMv(), (unsigned)safetyErrors(),
            battForceActive() ? " | DANG EP muc pin (`bt`)" : "");
    linkLog("ToF %s | duong dung xe %s | tho %d mm, trung vi %d mm | dung < %d, coi < %d, nha >= %d mm",
            tofAvailable() ? (tofOk() ? "co" : "LOI - khong thay cam bien") : "KHONG co tren bo",
            tofEnabled() ? "BAT" : "TAT (`tof on` de bat)", tofLastMm(), tofFiltMm(), tofStopMm(), tofWarnMm(),
            tofResumeMm());
    for (int k = 0; k < MAP_OBST_N; k++)
        linkLog("vat can %d: x %d..%d y %d..%d mm", k + 1, MAP_OBST_MM[k].x0, MAP_OBST_MM[k].x1, MAP_OBST_MM[k].y0,
                MAP_OBST_MM[k].y1);
}

// Chan doan (kiem tra dung yen: `stat 0`, cho 2 phut, `stat`).
static void stat(bool reset) {
    if (reset) {
        odomDiagResetStats();
        s_drift0 = odomDiag().thGyroDeg;
        s_tStat0 = millis();
        linkLog("stat: da xoa bo dem, dat moc do troi");
        return;
    }
    OdomDiag d = odomDiag();
    EncDiag e;
    encDiag(e);
    float x, y, th;
    poseMm(x, y, th);
    linkLog("stat %lu s: pose th %.2f do; gyro TU DO troi %.2f do; %s%s", (unsigned long)((millis() - s_tStat0) / 1000), th,
            d.thGyroDeg - s_drift0, d.zupt ? "ZUPT (giu huong)" : "khong ZUPT", d.gyroBad ? " GYRO_BAD" : "");
    linkLog("gyro: bias %.3f do/s (%d cua so, bo %lu); tho min %.2f max %.2f; loi %lu thu lai %lu bao hoa %lu GYRO_BAD %lu; I2C loi %lu",
            d.biasDps, d.biasN, (unsigned long)d.nBiasSkip, d.rawMinDps, d.rawMaxDps, (unsigned long)d.nGyroFail,
            (unsigned long)d.nGyroRetry, (unsigned long)d.nGyroSat, (unsigned long)d.nGyroBad, (unsigned long)i2cErrorCount());
    int32_t l, r;
    encRead(l, r);
    linkLog("enc: count L %ld R %ld; tran L %lu R %lu; ngat gioi han L %lu R %lu, ngat la L %lu R %lu; timer %s",
            (long)l, (long)r, (unsigned long)e.wrapsL, (unsigned long)e.wrapsR, (unsigned long)e.isrLimL,
            (unsigned long)e.isrLimR, (unsigned long)e.isrOtherL, (unsigned long)e.isrOtherR, e.pollTimer ? "co" : "KHONG");
    linkLog("loc: enc loai %lu; dt la %lu; mau RPM loai %lu", (unsigned long)d.nEncReject, (unsigned long)d.nDtBad,
            (unsigned long)speedCtrlRejects());
}

static void help() {
    linkLog("t07: pose [x y do] | sq <mm> [cw] | go | stop | v <mm/s> | info | stat [0]");
    linkLog("t07: gk <k> | gkcw <k> | gb <do/s> | gw <0..1> - he so gyro (chi RAM o buoc 7)");
    linkLog("t07: vbat (do ap pin 1S) | bt <none|low|crit> (thu coi + duong dung) | tof on|off|info");
    linkLog("t07: mbt [none|low|crit] - xem / EP muc bao PIN 3S (mbt crit = dung xe, nhu pin 3S kiet)");
    linkLog("t07: pl (xem mat Pi) | pl test (ep PI_LOST 20 s de nghe coi) | pl none");
    info();
}

// Chay MOI vong loop(): can va cham / pin kiet -> dung motor ngay. $EVT,LIMIT + coi do safety.cpp lo.
static const char* stopMsg(const char* w) {
    if (strcmp(w, "BUMP") == 0) return "cham can va cham (BUMP)";
    if (strcmp(w, "BATT") == 0) return "pin kiet (BATT)";
    if (strcmp(w, "TOF") == 0) return "vat can phia truoc (TOF)";
    return "an toan";
}

static void safetyGuard() {
    if (!safetyTick(millis())) return;
    if (s_st != St::RUN && s_st != St::PAUSE) return;
    abortRun(stopMsg(safetyStopWhy()));
}

static void onRaw(char* line) {
    char* cmd = strtok(line, " \t");
    if (!cmd) return;
    char* a1 = strtok(nullptr, " \t");
    char* a2 = strtok(nullptr, " \t");
    char* a3 = strtok(nullptr, " \t");
    if (strcmp(cmd, "stop") == 0) {
        if (s_st == St::RUN || s_st == St::PAUSE) abortRun("stop");
        else if (s_st != St::ABORTED) { speedCtrlOff(); s_st = St::IDLE; }
        linkLog("STOP");
        return;
    }
    if (strcmp(cmd, "vbat") == 0) { battPrintVbat(); return; }
    // `bt` nhan ca khi dang chay: `bt crit` chinh la bai thu duong dung motor vi pin kiet.
    if (strcmp(cmd, "bt") == 0) { battCmdBt(a1, millis()); return; }
    if (strcmp(cmd, "mbt") == 0) { mot3sCmdMbt(a1, millis()); return; }
    if (strcmp(cmd, "tof") == 0) { tofCmd(a1, a2); return; }
    if (strcmp(cmd, "pl") == 0) { safetyCmdPl(a1, millis()); return; }
    if (moving()) { linkLog("dang chay - chi nhan 'stop'"); return; }
    if (strcmp(cmd, "sq") == 0) prepSq(a1, a2);
    else if (strcmp(cmd, "go") == 0) cmdGo();
    else if (strcmp(cmd, "pose") == 0) cmdPose(a1, a2, a3);
    else if (strcmp(cmd, "v") == 0) {
        float v = a1 ? strtof(a1, nullptr) : 0;
        if (v < MOVE_V_MIN_MM_S) {
            linkLog("dung: v <mm/s> (>= %.0f; tren %.0f thi bi kep)", MOVE_V_MIN_MM_S, (double)vXeMaxMmS());
            return;
        }
        s_vMax = vXeMaxClamp(v, "v");   // ban 1.2.0 (hang muc C): KEP, khong tu choi
        if (s_st == St::ARMED) s_st = St::IDLE;
        linkLog("v toi da %.0f mm/s (%.1f rpm)", s_vMax, mmToRpm(s_vMax));
    } else if (strcmp(cmd, "gk") == 0) {
        float k = a1 ? strtof(a1, nullptr) : 0;
        if (k < 0.9f || k > 1.1f) { linkLog("dung: gk <0.9..1.1> (hien %.4f; board %.4f)", odomGyroScale(), GYRO_SCALE_CORR); return; }
        odomSetGyroScale(k);
        linkLog("he so gyro %.4f (chi trong RAM; chot thi sua GYRO_SCALE_CORR)", odomGyroScale());
    } else if (strcmp(cmd, "gkcw") == 0) {
        // He so thang gyro RIENG cho chieu kim dong ho (FINALFIX muc 3). O t07 CHI trong RAM (buoc 7 khong co NVS):
        // dung de do lai >= 2 luot cw roi moi go `gkcw` (luu NVS) o env release.
        if (!a1) { linkLog("dung: gkcw <%.2f..%.2f> (hien %.4f; mac dinh %.4f = trung tinh)", (double)GYRO_CW_CORR_MIN,
                           (double)GYRO_CW_CORR_MAX, (double)gyroCwK(), (double)GYRO_CW_CORR_DEF); return; }
        if (!gyroCwSet(strtof(a1, nullptr))) {
            linkLog("gkcw: ngoai khoang %.2f..%.2f - KHONG doi (hien %.4f)", (double)GYRO_CW_CORR_MIN,
                    (double)GYRO_CW_CORR_MAX, (double)gyroCwK());
            return;
        }
        linkLog("he so gyro chieu kim dong ho %.4f (chi RAM o t07; luu NVS bang `gkcw` cua t08)", (double)gyroCwK());
    } else if (strcmp(cmd, "gb") == 0) {
        float b = a1 ? strtof(a1, nullptr) : 9.0f;
        if (b < -1.0f || b > 1.0f) { linkLog("dung: gb <-1..1 do/s> (hien %.3f; board %.3f)", odomGyroMoveBias(), GYRO_MOVE_BIAS_DPS); return; }
        odomSetGyroMoveBias(b);
        linkLog("bias gyro khi motor chay %.3f do/s (chi trong RAM; chot thi sua GYRO_MOVE_BIAS_DPS)", odomGyroMoveBias());
    } else if (strcmp(cmd, "gw") == 0) {
        if (!a1) { linkLog("dung: gw <0..1> (hien %.2f; 1 = chi gyro, 0 = chi encoder)", odomGyroWeight()); return; }
        odomSetGyroWeight(strtof(a1, nullptr));
        linkLog("trong so gyro %.2f (chi trong RAM; chot thi sua ODOM_GYRO_WEIGHT)", odomGyroWeight());
    } else if (strcmp(cmd, "info") == 0) info();
    else if (strcmp(cmd, "stat") == 0) stat(a1 && strcmp(a1, "0") == 0);
    else if (strcmp(cmd, "help") == 0) help();
    else linkLog("lenh la: %s (go 'help')", cmd);
}

static void tick() {
    if (!speedCtrlTick()) return;
    uint32_t now = millis();
    float dt = speedCtrlDtMs() / 1000.0f;
    odomTickAll(dt);
    if (++s_tickN >= (int)(ODOM_PRINT_MS / CTRL_PERIOD_MS)) { s_tickN = 0; printPose(now); }

    if (s_st == St::RUN || s_st == St::PAUSE) {
        float x, y, th;
        poseMm(x, y, th);
        const char* why = nullptr;
        if (!safetyLinkOk(now)) { abortRun("mat ket noi agv-link > 500 ms"); return; }
        if (!safetyMapBoundsOk(x, y, &why)) { abortRun(why); return; }
        if (now - s_tRun0 > ODOM_SQ_MAX_MS) { abortRun("qua thoi gian toi da ca lenh"); return; }
    }
    if (s_st == St::RUN) {
        if (now - s_tSeg0 > HWTEST_MAX_RUN_MS) { abortRun("qua thoi gian toi da 1 doan"); return; }
        tickSeg(now, dt);
    } else if (s_st == St::PAUSE && now - s_tPause >= MOVE_SETTLE_MS) {
        checkSlip();
        if (++s_seg >= N_SEG) {
            sendCsv("END,ODOM,OK");
            s_st = St::IDLE;
            report(true);
        } else startSeg();
    } else if (s_st == St::ABORTED && now - s_tPause >= MOVE_SETTLE_MS) {
        s_st = St::IDLE;
        report(false);
    }
}

void setup() {
    ioSafePinsInit();   // DONG DAU TIEN
    linkInit();
    linkSendBoot();
    ioInit();           // can va cham (chong doi) + coi - them 2026-11-21
    initMotorMCPWM();   // ket thuc bang motorStopAll()
    encInit();
    speedCtrlInit();
    i2cInit();
    powerInit();        // INA219 (sau i2cInit): ap pin 3S - can cho canh bao pin 3S (ban 5.23)
    battInit();
    mot3sInit();        // canh bao pin 3S (motbatt.h): LOW chi khi dung yen, CRIT -> dung xe         // ADC VBAT + may trang thai coi bao pin yeu (khong chan)
    telemetryInit();    // chi dung kenh PWR ($PWR 1 Hz, telemetryPwrTick trong loop)
    tofInit();          // VL53L0X (sau i2cInit): do lien tuc; that bai -> tofPoll() tu thu lai
    safetyInit();
    s_gyroOk = imuInit();
    odomInit();
    odomSetGyroPresent(s_gyroOk);
    if (RUN_MODE_ID == 1) {   // BENCH (ke banh): than xe khong quay -> huong tu encoder
        odomSetGyroWeight(0.0f);
        linkLog("BENCH: gw = 0 (huong tu encoder)");
    }
    help();
}

void loop() {
    linkPoll(onRaw);
    ioPoll();            // chong doi can + tat coi khi het thoi gian
    battPoll(millis());  // doc ADC theo chum + mau keu bao pin yeu (KHONG chan)
    powerPoll(millis()); // INA219 moi POWER_READ_PERIOD_MS = 200 ms (2 giao dich ngan, KHONG cho)
    mot3sPoll(millis()); // muc pin 3S (trung vi 5 mau; mat INA219 -> OK, khong bao gio dung xe)
    i2cHealthTick(millis());      // nhac lai $EVT,I2C_LOST moi 60 s khi con mat thiet bi
    telemetryPwrTick(millis());   // $PWR 1 Hz (CHI kenh PWR - xem telemetry.h) de Pi ghi duoc dien ap
    tofPoll(millis());   // VL53L0X: doc theo co san sang (KHONG chan), tu thu init lai khi mat
    safetyGuard();       // can / pin / vat can -> dung motor (truoc tick de phan ung nhanh nhat)
    tick();
}
