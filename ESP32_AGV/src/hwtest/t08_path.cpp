// t08_path.cpp - Buoc 8: nhan POSE cua Pi + GOTO wavefront tren luoi (PLAN_AGV_NEW.md 4.6, ban 5.13).
// Env old_t08_path_map / new_t08_path_map (MAP, tren SAN). Logic: nav.cpp, follower.cpp, pose_fix_core.h, path_plan.cpp.
//
// Lenh khung (Pi, co *CS): $POSE,seq,x_mm,y_mm,th_mrad  $GOTO,seq,x_mm,y_mm  $STOP  $PAUSE  $GO  $GET,seq,STA|PATH
//   Ban 1.5.0: $TURN,seq,goc_mrad (quay tai cho goc TUONG DOI, + = nguoc chieu kim dong ho; chi khung, khong co lenh go tay)
// Lenh go tay (khong '$'):
//   pose [x_mm y_mm do]   xem / dat pose (nguoi dat xe: `pose 0 0 0` tai goc (0, 0) = diem xuat phat, huong +x) -> loc = 1
//   goto <x_mm> <y_mm>    lap duong toi TAM O chua diem do, in duong; `go` de chay
//   go | pause | stop     chay / tam dung (giu duong) / dung han (ve IDLE)
//   path                  in duong ($PATH,t,idx,i,j)
//   planbench             do thoi gian lap duong xau nhat tren ESP (= khung $GET,seq,PLANBENCH); khong chay xe
//   fix on|off            bat / tat ap dung POSE cua Pi (off: van ACK,POSE,OFF)
//   fake <x_mm> <y_mm> <do>  gia lap 1 khung POSE cua Pi (qua DUNG cong pose_fix nhu khung that) - thu 8.1 / 8.5
//   v <mm/s> | dwell <ms> toc do bam duong (40..200) | dung o moi node re (0 = tat)
//   vbat                  in cua so do ap pin gan nhat + che do hieu chuan VBAT_CAL_* (chi IN)
//   vbat cal <mV> | show | clr   nhap diem hieu chuan tu dong ho tai CUC PIN (luu NVS) - FINALFIX muc 2
//   vbat thr <low> <crit> | def  doi NGUONG bao pin 1S (mV, luu NVS) - ban 1.3.0 hang muc C;
//                                `vbat thr` = chi IN. KHONG dinh gi den bang VBAT_CAL o tren.
//   nf [t <ms>|n <1..5>|add <i> <j>|del <i> <j>|pts]   bo dem diem ky vong thay the (luu NVS) - FINALFIX muc 1
//   wb [<mm>|def]         tam xe dang dung (mm), luu NVS - FINALFIX muc 3 (viec mo D-7)
//   bt <none|low|crit>    EP muc bao pin 1S de thu coi + duong dung motor (`bt crit` -> PAUSE BATT)
//   mbt [none|low|crit]   xem / EP muc bao PIN 3S (ban 5.23; `mbt crit` -> PAUSE BAT3S)
//   tof on|off|info       bat / tat duong dung xe theo ToF; info = so doc + bo dem (chi IN)
//   pl [test|none]       xem / EP trang thai MAT Pi (`pl test` = ep PI_LOST 20 s de nghe coi tren ban)
//   info | help
// Dung yen: $LOG pose khi pose doi. Dang RUN: $CSV,NAV moi 100 ms; $ODO 20 Hz, $STA 5 Hz (+ khi doi), $EVT.
// LUON (ca khi dung yen, them 2026-11-21 - nguoi dung duyet): $PWR,<t_ms>,<mV pin>,, moi TLM_PWR_MS = 1000 ms
// qua telemetryPwrTick() - CHI kenh PWR, khong goi telemetryPoll() (se sinh khung trung $ODO/$STA).
// De tools/telemetry_log.py ghi duoc dien ap ra ~/agv_logs/telemetry.log (viec E-11: Pi sap 21/11 22:33
// khong co ban ghi dien ap nao).
// Them 2026-11-24 (ban 5.22, PHA A - CHI DO, khong doi hanh vi dung xe): INA219 doc moi 200 ms
// -> $PWR co 5 truong ($PWR,<t>,<pin1S mV>,<dong mA>,<mW>,<pin3S mV>); suc khoe bus I2C theo tung
// thiet bi -> $EVT,I2C_LOST,<dev> / I2C_BACK,<dev>, mat INA219 -> co ERR_INA + 3 truong sau RONG
// (TUYET DOI khong coi la pin kiet - chua co nguong pin 3S nao). Lenh moi: `pwr`, `i2c`.
// FINALFIX muc 1 (2026-11-28): BO DEM DIEM KY VONG THAY THE. Chang ket thuc tai o trong danh sach (mac dinh
// o (5, 1) = tam (-135, -625) mm) -> giu chang toi da T_cho (mac dinh 2 000 ms, tinh tu luc du dieu kien dung
// yen); co POSE duoc AP (SET / BLEND) -> bo dem = 0, di tiep ngay; het han -> bo dem + 1 ($EVT,NOFIX,<V>,<N>),
// van di tiep. Truoc chang moi bo dem >= N (mac dinh 2) -> navPause("NOFIX") + coi 1 tieng 500 ms; `go` bi tu
// choi (NAK STATE) cho den khi co 1 POSE duoc ap. Khong co lenh tat han luat. Logic: expect_core.h / nofix.cpp.
// An toan: watchdog link 500 ms -> PAUSE; tam xe ra ngoai vung trong -> PAUSE; khong quay o cho cam quay; ket banh.
// Them 2026-11-21 (nguoi dung duyet cho env nay): CAN VA CHAM nhan -> dung motor ngay (<= ~25 ms: chong doi
// 20 ms cua io.cpp + safetyTick() moi vong loop()), $EVT,LIMIT,<L|R> + coi, navPause("BUMP");
// PIN kiet (<= BATT_CRIT_MV, loc BATT_CONFIRM_N lan) -> navPause("BATT") + coi chu ky 1 s (battery.cpp);
// VAT CAN ToF phia truoc (trung vi TOF_MEDIAN_N mau) < tofStopMm() -> navPause("TOF"), < tofWarnMm() -> coi
// nhac (CHI khi dang TIEN). Mat cam bien ToF -> $EVT,TOF_FAIL, khong treo vong loop.
// MAT Pi (them 2026-11-21, nguoi dung duyet): khong nhan duoc khung hop le nao >= PI_LOST_MS (60 s)
// -> $EVT,PI_LOST + coi keu nhip 10 / 100 ms lien tuc (uu tien duoi BATT CRIT, tren BATT WARN) cho den
// khi co khung lai -> tu im + $EVT,PI_BACK,<so giay mat>. GIAM SAT THU DONG: agv-link luon $PING dinh ky
// (200 ms CHAY_XE / 10 s NGHI) nen ESP KHONG gui gi them. KHONG dung motor (viec do la cua watchdog
// lenh 500 ms). Lenh `pl test` ep trang thai 20 s de nghe coi tren ban. Logic: pilost_core.h + safety.cpp.
#include <Arduino.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "battery.h"
#include "board.h"
#include "accel.h"
#include "pitch.h"
#include "accel_core.h"
#include "config.h"
#include "io.h"
#include "uart_link.h"
#include "vmax.h"
#include "tofbuzz_core.h"
#include "vtest.h"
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
#include "room.h"
#if SCAN_FW
#include "scan.h"
#endif
#include "path_plan.h"
#include "protocol.h"
#include "power.h"
#include "motbatt.h"
#include "tof.h"
#include "telemetry.h"
#include "gyrocw.h"
#include "tofbu.h"
#include "nofix.h"
#include "nvstore.h"
#include "wbase.h"
#include "vbatthr.h"

static constexpr float RAD2DEG = 180.0f / 3.14159265f;
static bool s_gyroOk = false;
static bool s_gyroBadPrev = false;
static int s_tickN = 0;
static float s_prX = 1e9f, s_prY = 1e9f, s_prTh = 1e9f;
static uint16_t s_fakeSeq = 50000;   // seq cua lenh `fake` (0..59999, khac dai PING)

static void poseMm(float& x, float& y, float& thDeg) {
    Pose2D p = odomPose();
    x = p.x_m * 1000.0f;
    y = p.y_m * 1000.0f;
    thDeg = p.th_rad * RAD2DEG;
}

static void logPose() {
    float x, y, th;
    poseMm(x, y, th);
    s_prX = x; s_prY = y; s_prTh = th;
    int i = -1, j = -1;
    bool in = gridFromMm(lroundf(x), lroundf(y), i, j);
    linkLog("pose x %.0f y %.0f mm th %.1f do; o (%d;%d)%s; %s loc %u", x, y, th, i, j,
            !in ? " NGOAI LUOI" : (gridPlanOk(i, j) ? "" : " KHONG lap duong duoc"), navModeName(), (unsigned)navLoc());
}

static TofBuzzTest s_buzzTest;          // lenh `tof buzz` (dinh nghia lenh o gan onRaw)

static void info() {
    float kp, ki, kd;
    speedCtrlGetGains(kp, ki, kd);
    linkLog("t08 [%s]: v %.0f mm/s; dwell %lu ms; fix %s; PID %.2f/%.2f/%.2f", RUN_MODE_NAME,
            followerSpeed(), (unsigned long)followerDwell(), navFixEnabled() ? "on" : "off", kp, ki, kd);
    linkLog("V_XE_MAX %.0f mm/s (%s; mac dinh %d) - `vmax <mm/s>` doi, `vmax def` ve mac dinh",
            (double)vXeMaxMmS(), vXeMaxOverridden() ? "go tay / NVS" : "mac dinh", V_XE_MAX_MM_S);
    linkLog("acc %.0f / dec %.0f mm/s2 (%s / %s; mac dinh %ld) - quang phanh tu V_XE_MAX %.0f mm",
            (double)accMmS2(), (double)decMmS2(), accOverridden() ? "NVS" : "mac dinh",
            decOverridden() ? "NVS" : "mac dinh", ACC_DEF_MM_S2,
            (double)accBrakeDistMm(vXeMaxMmS(), decMmS2()));
    linkLog("goc ngoc %.1f do (%s; nhac %.0f, cung %.0f) - do bang gyro Y + accel X/Z, loc bu",
            (double)pitchDeg(), pitchAvailable() ? "do duoc" : "CHUA CO MAU", (double)PITCH_WARN_DEG,
            (double)PITCH_HARD_DEG);
    linkLog("tam xe B %.1f mm (%s; board %.1f mm)", (double)wheelBaseMm(),
            wheelBaseOverridden() ? "go tay / NVS" : "board", (double)wheelBaseBoardMm());
    OdomDiag d = odomDiag();
    linkLog("gyro %s: gk %.4f gkcw %.4f (%s) gb %.3f bias %.2f do/s (%d cua so)%s",
            s_gyroOk ? "co" : "KHONG (chi encoder)", odomGyroScale(), (double)gyroCwK(),
            gyroCwOverridden() ? "go tay / NVS" : "trung tinh", odomGyroMoveBias(), d.biasDps, d.biasN,
            d.gyroBad ? " GYRO_BAD" : "");
    linkLog("bien x %d..%d y(tam) %d..%d mm; le %d; quay >= %d; luoi %d x %d o %d mm", MAP_X_MIN_MM, MAP_X_MAX_MM, MAP_Y_MIN_MM,
            MAP_Y_MAX_MM, MAP_MARGIN_MM, MAP_TURN_CLEAR_MM, MAP_CELLS_X, MAP_CELLS_Y, GRID_CELL_MM);
    linkLog("phong %s ma %s; %d hinh chu nhat khong chay (toi da %d); 1 lenh chua co odom <= %lu ms",
            ROOM_NAME, ROOM_HASH, MAP_OBST_N, MAP_OBST_MAX, (unsigned long)MAP_NOODOM_RUN_MS);
    linkLog("can %s (L %d R %d) | pin %s %s %ld mV (canh bao %d / nguy kich %d) | err %X%s",
            bumperAvailable() ? "co" : "KHONG", (int)bumperPressedL(), (int)bumperPressedR(),
            battAvailable() ? "co" : "KHONG", battLevelName(battLevel()), (long)battMilliVolt(),
            vbatThrLowMv(), vbatThrCritMv(), (unsigned)safetyErrors(),
            battForceActive() ? " | DANG EP muc pin (`bt`)" : "");
    linkLog("ToF %s | duong dung xe %s | tho %d mm, trung vi %d mm | dung < %d, nha >= %d mm",
            tofAvailable() ? (tofOk() ? "co" : "LOI - khong thay cam bien") : "KHONG co tren bo",
            tofEnabled() ? "BAT" : "TAT (`tof on` de bat)", tofLastMm(), tofFiltMm(), tofStopMm(), tofResumeMm());
    linkLog("ToF coi: RUN / PAUSE TOF %lu s, <= %d mm; %lu/%lu/%lu ms; dung: %d tieng",
            (unsigned long)(TOF_BUZZ_PAUSE_MS / 1000), TOF_BUZZ_FAR_MM, (unsigned long)TOF_BUZZ_PERIOD_MS[0],
            (unsigned long)TOF_BUZZ_PERIOD_MS[1], (unsigned long)TOF_BUZZ_PERIOD_MS[2], TOF_BUZZ_STOP_BEEPS);
    static_assert(TOF_BUZZ_LEVELS == 3, "dong log coi ToF in du 3 muc");
    if (s_buzzTest.on) linkLog("DANG TEST coi ToF (`tof buzz off` de tat)");
    linkLog("ToF bu %d mm (%s; board %d mm) - `tof bu <mm>` de doi, `tof bu def` ve board", tofOffsetMm(),
            tofOffsetOverridden() ? "go tay / NVS" : "board", tofOffsetBoardMm());
    // Ban 1.1.0: hai bo dem cua duong log. `bo khung` PHAI luon 0 - khac 0 la co dong bi BO HAN
    // (loi 2-3 ngay 2026-11-28); `cat` > 0 chi la dong bi cat, da co dau '~' o cuoi nen thay duoc.
    linkLog("log: cat %lu dong (dau '~') | bo khung %lu (phai 0) | loi khung RX %lu",
            (unsigned long)linkLogTrunc(), (unsigned long)linkSendFail(),
            (unsigned long)linkFrameErrors());
    powerPrintInfo();    // INA219: pin 3S + dong + cong suat (them 2026-11-24, PHA A - chi DO)
    i2cHealthPrint();    // bo dem loi I2C theo tung thiet bi (INA219 / MPU6050 / VL53L0X)
    linkLog("cong POSE: tron <= %.0f mm / %.0f do (x%.1f / x%.1f); lech lon: 2 khung khop %.0f mm / %.0f do", POSE_FIX_GATE_MM,
            POSE_FIX_GATE_RAD * RAD2DEG, POSE_FIX_K_POS, POSE_FIX_K_TH, POSE_FIX_PEND_MM, POSE_FIX_PEND_RAD * RAD2DEG);
    nofixPrint();
    logPose();
    if (navMode() == NavMode::PAUSE) linkLog("PAUSE vi: %s (node %d/%d)", navPauseWhy(), pathIdx, finalPathLen);
}

static void help() {
    linkLog("t08: pose [x y do] | goto <x> <y> | go | pause | stop | path | info | help");   // <= 95 ky tu / dong
    linkLog("t08: fix on|off | fake <x> <y> <do> | v <mm/s> | dwell <ms>");
#if SCAN_FW
    linkLog("t08: scan start|pause|go|stop|info - QUET TAG (firmware 1.9.0); can pose dat tay truoc");
#endif
    linkLog("t08: planbench - do thoi gian lap duong xau nhat (khong chay xe)");
    linkLog("t08: quay tai cho = khung $TURN (pi_map, o Xoay); pause / go / stop dung duoc khi dang quay");
    linkLog("t08: vbat (pin 1S) | bt <none|low|crit> (thu coi + PAUSE) | tof on|off|info|buzz [s|off]");
    linkLog("t08: mbt [none|low|crit] - xem / EP muc bao PIN 3S (mbt crit = PAUSE BAT3S)");
    linkLog("t08: pl (xem mat Pi) | pl test (ep PI_LOST 20 s de nghe coi) | pl none");
    linkLog("t08: pwr (INA219: pin 3S, dong, cong suat) | i2c (bo dem loi tung thiet bi)");
    linkLog("t08: vbat cal <mV> | vbat show | vbat clr - hieu chuan ap pin 1S (luu NVS)");
    linkLog("t08: vbat thr [<low_mV> <crit_mV>|def] - nguong bao pin 1S (%d..%d; luu NVS)",
            VBAT_THR_MIN_MV, VBAT_THR_MAX_MV);
    linkLog("t08: nf | nf t <ms> | nf n <1..5> | nf add <i> <j> | nf del <i> <j> | nf pts");
    linkLog("t08: wb [<mm>|def] - tam xe dang dung (luu NVS); go `wb` de xem");
    linkLog("t08: gkcw [<0.95..1.05>|def] - he so gyro rieng chieu kim dong ho (luu NVS)");
    linkLog("t08: tof bu [<mm>|def] - bu khoang cach ToF (-50..50; luu NVS); `tof bu` de xem");
    linkLog("t08: vmax [<mm/s>|def] - toc do toi da THAT cua xe (%d..%d; luu NVS); do bang `vtest floor`",
            VMAX_MIN_MM_S, VMAX_MAX_MM_S);
    linkLog("t08: wtay [<do/s>|def] - toc do quay cua nut Xoay tai cho (%d..%d; chi RAM)", TURN_TAY_W_MIN_DPS,
            TURN_TAY_W_MAX_DPS);
    linkLog("t08: acc [<mm/s2>|def] - doc TANG toc cua nav (%ld..%ld; luu NVS); do bang `vtest acc`",
            ACC_MIN_MM_S2, ACC_MAX_MM_S2);
    linkLog("t08: dec [<mm/s2>|def] - doc GIAM toc cua nav (%ld..%ld; luu NVS); do bang `vtest brake`",
            DEC_MIN_MM_S2, DEC_MAX_MM_S2);
    linkLog("t08: vtest air|floor|abort - bai thu van toc (air = KE BANH, floor = TREN SAN); de xuat vmax");
    linkLog("t08: vtest acc|brake|stop - quet gia toc theo GOC NGOC | phanh ABS | cat PWM do truot");
    info();
}

// Chay MOI vong loop(): can va cham / pin kiet -> dung motor ngay. $EVT,LIMIT + coi do safety.cpp lo.
static void safetyGuard() {
    if (!safetyTick(millis())) return;
    if (navMode() == NavMode::RUN) {
        const bool viTof = strcmp(safetyStopWhy(), "TOF") == 0;
        const int tofMm = viTof ? tofFiltMm() : -1;             // ban 1.8.2: doc TRUOC khi dung, gui kem $EVT
        navPause(safetyStopWhy(), tofMm);                       // $EVT,PAUSE,<why>,<pathIdx>[,<tof_mm>]
        if (viTof) buzzTofStopped(millis());                    // ban 1.5.0: 3 tieng ngan MOT lan
    } else speedCtrlOff();
    // Bai thu van toc tu lai motor (khong qua nav) nen phai duoc bao rieng. Rieng buoc DUNG KHAN thi
    // "TOF" la KET QUA can do, khong phai su co - vtest.cpp phan biet.
    if (vtestActive()) vtestOnSafetyStop(safetyStopWhy());
}

static void cmdGotoRaw(const char* a1, const char* a2) {
    if (!a1 || !a2) { linkLog("dung: goto <x_mm> <y_mm>"); return; }
    long x = lroundf(strtof(a1, nullptr)), y = lroundf(strtof(a2, nullptr));
    const char* why = navPlanGoto(x, y);
    if (why) {
        linkLog("tu choi goto %ld %ld: %s%s", x, y, why,
                navLoc() == 0 ? " (chua dinh vi: go 'pose 0 0 0' khi xe o goc (0, 0), hoac cho POSE cua Pi)" : "");
        return;
    }
    Node g = finalPath[finalPathLen - 1];
    long cx, cy;
    gridCenterMm(g.x, g.y, cx, cy);
    linkLog("duong %d node toi o (%d;%d) tam x %ld y %ld mm - 'path' de xem, 'go' de chay", finalPathLen, g.x, g.y, cx, cy);
    navPrintPath();
}

// Gia lap khung POSE cua Pi: di qua cmdHandle() nhu khung that (cong pose_fix, ACK / NAK, $EVT).
static void cmdFake(const char* a1, const char* a2, const char* a3) {
    if (!a1 || !a2 || !a3) { linkLog("dung: fake <x_mm> <y_mm> <do>"); return; }
    char buf[48];
    snprintf(buf, sizeof(buf), "$POSE,%u,%ld,%ld,%ld", (unsigned)s_fakeSeq, lroundf(strtof(a1, nullptr)),
             lroundf(strtof(a2, nullptr)), lroundf(strtof(a3, nullptr) / RAD2DEG * 1000.0f));
    s_fakeSeq = s_fakeSeq >= 59999 ? 50000 : s_fakeSeq + 1;
    proto::Frame f;
    if (proto::parseLine(buf, strlen(buf), f, true) == proto::Status::OK) cmdHandle(f);
}

// Lenh `wb [<mm>|def]`: tam xe DANG DUNG (FINALFIX muc 3). Khong doi khi dang RUN de khong doi B giua chang.
static void cmdWb(const char* a1) {
    if (!a1) {
        linkLog("wb %.1f mm (%s; board %.1f mm; cho phep %.0f..%.0f) - `wb <mm>` de doi, `wb def` ve board",
                (double)wheelBaseMm(), wheelBaseOverridden() ? "go tay / NVS" : "board", (double)wheelBaseBoardMm(),
                (double)WBASE_MIN_MM, (double)WBASE_MAX_MM);
        return;
    }
    if (navMode() == NavMode::RUN) { linkLog("wb: dang RUN - khong doi tam xe giua chang"); return; }
    if (strcmp(a1, "def") == 0) {
        wheelBaseReset();
        if (nvsClearWheelBase()) linkLog("wb def: da XOA so trong NVS - ve board %.1f mm", (double)wheelBaseBoardMm());
        else linkLog("wb def: ve board %.1f mm trong RAM, nhung KHONG xoa duoc NVS", (double)wheelBaseBoardMm());
        return;
    }
    float mm = strtof(a1, nullptr);
    if (!wheelBaseSet(mm)) {
        linkLog("wb: %.1f mm ngoai khoang %.0f..%.0f mm - KHONG doi (hien %.1f)", (double)mm, (double)WBASE_MIN_MM,
                (double)WBASE_MAX_MM, (double)wheelBaseMm());
        return;
    }
    if (nvsSaveWheelBase(mm)) linkLog("wb %.1f mm - DA LUU NVS (giu sau khi khoi dong lai)", (double)mm);
    else linkLog("wb %.1f mm - KHONG luu duoc NVS (chi RAM den khi reset)", (double)mm);
}

// Lenh `gkcw [<k>|def]`: he so thang gyro RIENG cho chieu kim dong ho (FINALFIX muc 3, duyet 2026-11-28).
// Mac dinh 1,000 = trung tinh. Khong doi khi dang RUN (doi he so huong giua chang se lam pose nhay).
// Lenh `vmax` (ban 1.2.0, hang muc C): V_XE_MAX = toc do toi da THAT cua xe.
//
// toc do toi da xe chay la 200 mm/s, dat gia tri hon khong tang toc them
//
// Do bang `vtest floor` roi go so do vao day. Ghi Flash -> khong nhan khi dang RUN.
static void cmdVmax(const char* a1) {
    if (!a1) {
        linkLog("vmax %.0f mm/s (%s; cho phep %d..%d; mac dinh %d) - `vmax <mm/s>` doi, `vmax def` ve mac dinh",
                (double)vXeMaxMmS(), vXeMaxOverridden() ? "go tay / NVS" : "mac dinh", VMAX_MIN_MM_S,
                VMAX_MAX_MM_S, V_XE_MAX_MM_S);
        linkLog("vmax: lenh v / goto / profile vuot so nay bi KEP ve no (khong tu choi); do bang `vtest floor`");
        return;
    }
    if (navMode() == NavMode::RUN) { linkLog("vmax: dang RUN - khong doi toc do toi da giua chang"); return; }
    if (strcmp(a1, "def") == 0) {
        vXeMaxReset();
        if (nvsClearVmax()) linkLog("vmax def: da XOA so trong NVS - ve %d mm/s", V_XE_MAX_MM_S);
        else linkLog("vmax def: ve %d mm/s trong RAM, nhung KHONG xoa duoc NVS", V_XE_MAX_MM_S);
        return;
    }
    char* end = nullptr;
    long v = strtol(a1, &end, 10);
    if (!*a1 || (end && *end) || !vXeMaxSet((int)v)) {
        linkLog("vmax: `%s` khong hop le hoac ngoai %d..%d mm/s - KHONG doi (hien %.0f)", a1, VMAX_MIN_MM_S,
                VMAX_MAX_MM_S, (double)vXeMaxMmS());
        return;
    }
    if (nvsSaveVmax((int)v)) linkLog("vmax %ld mm/s - DA LUU NVS (giu sau khi khoi dong lai)", v);
    else linkLog("vmax %ld mm/s - KHONG luu duoc NVS (chi RAM den khi reset)", v);
    // Toc do dang dat cua follower co the dang cao hon tran moi -> kep lai ngay.
    followerSetSpeed(followerSpeed());
}

// ---------------------------------------------------------------- ban 1.3.0 (hang muc B3): `acc` / `dec`
// Mot ham cho ca hai lenh - chung het logic, chi khac bo ham va ten. Viet hai ban se lech nhau ngay lan
// sua dau tien (giong ly do gop hai che do cua vtest vao mot ma).
static void cmdAccDec(const char* ten, const char* a1, bool laAcc) {
    const long lo = laAcc ? ACC_MIN_MM_S2 : DEC_MIN_MM_S2;
    const long hi = laAcc ? ACC_MAX_MM_S2 : DEC_MAX_MM_S2;
    const long def = laAcc ? ACC_DEF_MM_S2 : DEC_DEF_MM_S2;
    const float now = laAcc ? accMmS2() : decMmS2();
    const bool over = laAcc ? accOverridden() : decOverridden();
    if (!a1) {
        linkLog("%s %.0f mm/s2 (%s; cho phep %ld..%ld; mac dinh %ld) - `%s <mm/s2>` doi, `%s def` ve mac dinh",
                ten, (double)now, over ? "go tay / NVS" : "mac dinh", lo, hi, def, ten, ten);
        linkLog("%s: %s cua nav / goto; quang phanh tu %.0f mm/s la %.0f mm. Do bang `vtest %s`", ten,
                laAcc ? "doc TANG toc" : "doc GIAM toc", (double)vXeMaxMmS(),
                (double)accBrakeDistMm(vXeMaxMmS(), decMmS2()), laAcc ? "acc" : "brake");
        return;
    }
    if (navMode() == NavMode::RUN) { linkLog("%s: dang RUN - khong doi doc gia toc giua chang", ten); return; }
    if (strcmp(a1, "def") == 0) {
        if (laAcc) accReset();
        else decReset();
        const bool xoa = laAcc ? nvsClearAcc() : nvsClearDec();
        if (xoa) linkLog("%s def: da XOA so trong NVS - ve %ld mm/s2", ten, def);
        else linkLog("%s def: ve %ld mm/s2 trong RAM, nhung KHONG xoa duoc NVS", ten, def);
        return;
    }
    char* end = nullptr;
    long v = strtol(a1, &end, 10);
    const bool okSet = laAcc ? accSet((int)v) : decSet((int)v);
    if (!*a1 || (end && *end) || !okSet) {
        linkLog("%s: `%s` khong hop le hoac ngoai %ld..%ld mm/s2 - KHONG doi (hien %.0f)", ten, a1, lo, hi,
                (double)now);
        return;
    }
    const bool luu = laAcc ? nvsSaveAcc((int)v) : nvsSaveDec((int)v);
    if (luu) linkLog("%s %ld mm/s2 - DA LUU NVS (giu sau khi khoi dong lai)", ten, v);
    else linkLog("%s %ld mm/s2 - KHONG luu duoc NVS (chi RAM den khi reset)", ten, v);
    if (!laAcc)
        linkLog("dec %ld mm/s2 -> quang phanh tu %.0f mm/s la %.0f mm", v, (double)vXeMaxMmS(),
                (double)accBrakeDistMm(vXeMaxMmS(), (float)v));
}

// Lenh `wtay [<do/s>|def]` (ban 1.8.5-quay): toc do quay cua RIENG $TURN,...,TAY. Chi RAM: khoi dong lai ve mac dinh.
static void cmdWtay(const char* a1) {
    if (a1 && navMode() == NavMode::RUN) { linkLog("wtay: dang RUN - khong doi toc do quay giua chang"); return; }
    if (a1 && strcmp(a1, "def") == 0) navSetTayW(TURN_TAY_W_DEF_DPS);
    else if (a1) {
        char* end = nullptr;
        const long w = strtol(a1, &end, 10);
        if (!*a1 || (end && *end) || w < TURN_TAY_W_MIN_DPS || w > TURN_TAY_W_MAX_DPS || !navSetTayW((int)w)) {
            linkLog("wtay: `%s` khong hop le hoac ngoai %d..%d do/s - KHONG doi (hien %d)", a1, TURN_TAY_W_MIN_DPS,
                    TURN_TAY_W_MAX_DPS, navTayW());
            return;
        }
    }
    const int t = navTayWThat10();
    linkLog("wtay %d do/s (chi trong RAM); chay that %d.%d do/s (vmax %.0f, tam xe %.1f mm)", navTayW(), t / 10, t % 10,
            (double)vXeMaxMmS(), (double)wheelBaseMm());
    navSendTayW();
}

static void cmdGkcw(const char* a1) {
    if (!a1) {
        // Ban 1.1.0: dai hon ngan sach khung thi bi CAT (dau '~' + bo dem), khong con bi bo am tham
        linkLog("gkcw %.4f (%s; cho phep %.2f..%.2f; mac dinh %.4f) - `gkcw <k>` doi, `gkcw def` ve mac dinh",
                (double)gyroCwK(), gyroCwOverridden() ? "go tay / NVS" : "trung tinh", (double)GYRO_CW_CORR_MIN,
                (double)GYRO_CW_CORR_MAX, (double)GYRO_CW_CORR_DEF);
        linkLog("gkcw: chi nhan voi chieu kim dong ho (rate < 0); ccw van dung gk %.4f cua board", odomGyroScale());
        return;
    }
    if (navMode() == NavMode::RUN) { linkLog("gkcw: dang RUN - khong doi he so huong giua chang"); return; }
    if (strcmp(a1, "def") == 0) {
        gyroCwReset();
        if (nvsClearGyroCw()) linkLog("gkcw def: da XOA so trong NVS - ve %.4f (trung tinh)", (double)GYRO_CW_CORR_DEF);
        else linkLog("gkcw def: ve %.4f trong RAM, nhung KHONG xoa duoc NVS", (double)GYRO_CW_CORR_DEF);
        return;
    }
    float k = strtof(a1, nullptr);
    if (!gyroCwSet(k)) {
        linkLog("gkcw: %.4f ngoai khoang %.2f..%.2f - KHONG doi (hien %.4f)", (double)k, (double)GYRO_CW_CORR_MIN,
                (double)GYRO_CW_CORR_MAX, (double)gyroCwK());
        return;
    }
    if (nvsSaveGyroCw(k)) linkLog("gkcw %.4f - DA LUU NVS (giu sau khi khoi dong lai)", (double)k);
    else linkLog("gkcw %.4f - KHONG luu duoc NVS (chi RAM den khi reset)", (double)k);
}

// ---------------------------------------------------------------- `tof buzz [s|off]`: thu coi ToF luc xe dung
static bool navStopped() {
    const NavMode m = navMode();
    return m == NavMode::IDLE || m == NavMode::READY || m == NavMode::PAUSE || m == NavMode::DONE;
}
static int buzzMm() { return tofEnabled() && tofOk() ? tofFiltMm() : -1; }

static void cmdTofBuzz(const char* a) {
    if (a && strcmp(a, "off") == 0) {
        if (s_buzzTest.on) { s_buzzTest.on = false; buzzTofCancel(); }
        linkLog("tof buzz: ket thuc (off)");
        return;
    }
    char* end = nullptr;
    const long s = a ? strtol(a, &end, 10) : (long)TOF_BUZZ_TEST_MAX_S;
    if (a && (!*a || *end)) { linkLog("dung: tof buzz [1..%lu giay] | tof buzz off", (unsigned long)TOF_BUZZ_TEST_MAX_S); return; }
    if (!navStopped()) { linkLog("tof buzz: dang %s - chi thu khi xe dung (IDLE / READY / PAUSE / DONE)", navModeName()); return; }
    if (buzzMm() < 0) { linkLog("tof buzz: khong co so do ToF (mat cam bien hoac `tof off`)"); return; }
    if (!tofTestStart(s_buzzTest, true, buzzMm(), s, navCmdSeq(), millis())) {
        linkLog("dung: tof buzz [1..%lu giay] | tof buzz off", (unsigned long)TOF_BUZZ_TEST_MAX_S);
        return;
    }
    buzzTofCancel();
    buzzTofStopped(millis());           // nhu vua dung vi ToF: 3 tieng ngan
    linkLog("tof buzz: bat dau %ld s (khong chay motor)", s);
}

// Goi moi vong loop, truoc battPoll(): nap dau vao cho coi ToF.
static void tofBuzzFeed(uint32_t now) {
    const int mm = buzzMm();
    const TofTestEnd e = tofTestCheck(s_buzzTest, navStopped(), navCmdSeq(), mm, now);
    if (e != TofTestEnd::NONE) {
        buzzTofCancel();
        linkLog("tof buzz: ket thuc (%s)",
                e == TofTestEnd::TIMEOUT ? "het gio" : e == TofTestEnd::NAV_CMD ? "co lenh nav" : "mat ToF");
    }
    if (s_buzzTest.on) {
        const int lv = tofBuzzLevel(s_buzzTest.level, mm);
        if (lv != s_buzzTest.level) {
            s_buzzTest.level = lv;
            linkLog("tof buzz: %d mm muc %d chu ky %lu", mm, lv,
                    (unsigned long)(lv < 0 ? 0 : TOF_BUZZ_PERIOD_MS[lv]));
        }
        buzzTofInput(false, true, mm);
        return;
    }
    const bool pausedTof = navMode() == NavMode::PAUSE && strcmp(navPauseWhy(), "TOF") == 0;
    buzzTofInput(navMode() == NavMode::RUN, pausedTof, mm);
}

static void onRaw(char* line) {
    char* cmd = strtok(line, " \t");
    if (!cmd) return;
    char* a1 = strtok(nullptr, " \t");
    char* a2 = strtok(nullptr, " \t");
    char* a3 = strtok(nullptr, " \t");
#if SCAN_FW
    if (scanRawHook(cmd, a1, a2)) return;      // `scan ...` + pause / go / stop / goto ... khi dang quet
#endif
    // `stop` phai dung duoc CA bai thu van toc (no tu lai motor, khong qua nav).
    if (strcmp(cmd, "stop") == 0) {
        if (vtestActive()) vtestCmd("abort");
        navStop();
        linkLog("STOP");
        return;
    }
    if (strcmp(cmd, "pause") == 0) { navPause("USER"); linkLog("%s", navModeName()); return; }
    if (strcmp(cmd, "fake") == 0) { cmdFake(a1, a2, a3); return; }
    if (strcmp(cmd, "info") == 0) { info(); return; }
    if (strcmp(cmd, "path") == 0) { navPrintPath(); return; }
    if (strcmp(cmd, "planbench") == 0) { navPlanBench(); return; }
    if (strcmp(cmd, "help") == 0) { help(); return; }
    // Lenh HIEU CHUAN co ghi NVS (Flash): mot lan commit mat ~10-20 ms -> se lam tre tick 20 ms cua vong
    // toc do. Vi vay khi dang RUN chi nhan dang CHI XEM. (`wb` tu chan trong cmdWb.)
    if (strcmp(cmd, "vbat") == 0) {
        // Dang CHI XEM thi luon nhan (khong ghi Flash): `vbat`, `vbat show`, `vbat thr` (khong so).
        const bool chiXem = !a1 || strcmp(a1, "show") == 0 || (strcmp(a1, "thr") == 0 && !a2);
        if (!chiXem && navMode() == NavMode::RUN) {
            linkLog("dang RUN - `vbat %s` ghi Flash, khong nhan; go `vbat` de xem", a1);
            return;
        }
        battCmdVbat(a1, a2, a3);
        return;
    }
    if (strcmp(cmd, "nf") == 0) {
        bool ro = !a1 || strcmp(a1, "pts") == 0;
        if (!ro && navMode() == NavMode::RUN) { linkLog("dang RUN - lenh `nf` doi gia tri ghi Flash, khong nhan; go `nf` de xem"); return; }
        nofixCmd(a1, a2, a3);
        return;
    }
    if (strcmp(cmd, "wb") == 0) { cmdWb(a1); if (a1) navSendTayW(); return; }
    if (strcmp(cmd, "gkcw") == 0) { cmdGkcw(a1); return; }
    if (strcmp(cmd, "vmax") == 0) { cmdVmax(a1); if (a1) navSendTayW(); return; }
    if (strcmp(cmd, "wtay") == 0) { cmdWtay(a1); return; }
    if (strcmp(cmd, "acc") == 0) { cmdAccDec("acc", a1, true); return; }
    if (strcmp(cmd, "dec") == 0) { cmdAccDec("dec", a1, false); return; }
    // `vtest abort` phai nhan duoc MOI LUC (ke ca dang chay bai thu); `air` / `floor` thi CHI khi
    // IDLE / DONE - bai thu tu lai motor nen khong duoc chen vao giua mot chang dang chay.
    if (strcmp(cmd, "vtest") == 0) {
        const bool batDau = a1 && strcmp(a1, "abort") != 0;
        if (batDau && (navMode() == NavMode::RUN || navMode() == NavMode::PAUSE)) {
            linkLog("vtest: dang %s - go `stop` truoc (bai thu can tu lai motor)",
                    navMode() == NavMode::RUN ? "RUN" : "PAUSE");
            return;
        }
        vtestCmd(a1);
        return;
    }
    // `bt` nhan ca khi dang RUN: `bt crit` chinh la bai thu duong PAUSE vi pin kiet.
    if (strcmp(cmd, "bt") == 0) { battCmdBt(a1, millis()); return; }
    if (strcmp(cmd, "mbt") == 0) { mot3sCmdMbt(a1, millis()); return; }
    if (strcmp(cmd, "tof") == 0) {
        // `tof bu <mm>` / `tof bu def` ghi Flash -> khong nhan khi dang RUN (giong `nf` / `vbat` / `wb`).
        bool ghi = a1 && strcmp(a1, "bu") == 0 && a2;
        if (ghi && navMode() == NavMode::RUN) {
            linkLog("dang RUN - `tof bu %s` ghi Flash, khong nhan; go `tof bu` de xem", a2);
            return;
        }
        if (a1 && strcmp(a1, "buzz") == 0) { cmdTofBuzz(a2); return; }
        tofCmd(a1, a2);
        return;
    }
    if (strcmp(cmd, "pl") == 0) { safetyCmdPl(a1, millis()); return; }
    if (strcmp(cmd, "pwr") == 0) { powerPrintInfo(); return; }
    if (strcmp(cmd, "i2c") == 0) { i2cHealthPrint(); return; }
    if (strcmp(cmd, "pose") == 0 && !a1) { logPose(); return; }
    if (navMode() == NavMode::RUN) { linkLog("dang RUN - chi nhan stop / pause / fake / info / path"); return; }
    if (strcmp(cmd, "go") == 0) {
        const char* chan = safetyHardStopWhy();   // chot ToF khong chan o day: xe quay / nham duoc, tien thi PAUSE
        if (chan) {
            linkLog("khong chay: %s (can L %d R %d; pin %s %ld mV; ToF %d mm) - don nguyen nhan roi 'go' lai",
                    chan, (int)bumperPressedL(), (int)bumperPressedR(),
                    battLevelName(battLevel()), (long)battMilliVolt(), tofFiltMm());
            return;
        }
        if (s_gyroOk && odomDiag().biasN < 1) linkLog("canh bao: chua do duoc bias gyro (can dung yen >= 1,5 s truoc 'go')");
        if (nofixBlocked()) {
            // Ban 1.1.0: TACH 2 dong (ghep lai dai 151 ky tu -> truoc ban 1.1.0 bi BO HAN: nguoi dung thay
            // `go` khong chay ma KHONG co dong nao giai thich vi sao).
            linkLog("khong chay: bo dem diem ky vong V = %u >= N = %u (NOFIX)", (unsigned)nofixMiss(),
                    (unsigned)nofixCfg().n);
            linkLog("can 1 POSE duoc AP (SET/BLEND) de xoa bo dem; `nf` de xem, `fake <x> <y> <do>` de thu");
            return;
        }
        const char* why = navGo();
        if (why) linkLog("khong chay duoc: %s (trang thai %s; can goto truoc, link agv-link, xe trong vung trong)", why, navModeName());
        else linkLog("RUN: %d node, v %.0f mm/s", finalPathLen, followerSpeed());
    } else if (strcmp(cmd, "goto") == 0) cmdGotoRaw(a1, a2);
    else if (strcmp(cmd, "pose") == 0) {
        if (!a2 || !a3) { linkLog("dung: pose <x_mm> <y_mm> <do>  (khong tham so = xem pose)"); return; }
        navSetPoseManual(strtof(a1, nullptr), strtof(a2, nullptr), strtof(a3, nullptr) / RAD2DEG);
        logPose();
    } else if (strcmp(cmd, "fix") == 0) {
        if (a1 && strcmp(a1, "on") == 0) navSetFixEnabled(true);
        else if (a1 && strcmp(a1, "off") == 0) navSetFixEnabled(false);
        linkLog("fix %s (POSE cua Pi %s)", navFixEnabled() ? "on" : "off", navFixEnabled() ? "duoc ap dung qua cong" : "bi bo qua");
    } else if (strcmp(cmd, "v") == 0) {
        float v = a1 ? strtof(a1, nullptr) : 0;
        if (v < MOVE_V_MIN_MM_S) {
            linkLog("dung: v <mm/s> (>= %.0f; hien %.0f; tren %.0f thi bi KEP, khong tu choi)",
                    MOVE_V_MIN_MM_S, followerSpeed(), (double)vXeMaxMmS());
            return;
        }
        followerSetSpeed(v);        // tu kep ve V_XE_MAX + in $LOG (ban 1.2.0, hang muc C)
        linkLog("v %.0f mm/s (chi trong RAM)", followerSpeed());
    } else if (strcmp(cmd, "dwell") == 0) {
        long ms = a1 ? strtol(a1, nullptr, 10) : -1;
        if (ms < 0 || ms > 5000) { linkLog("dung: dwell <0..5000 ms> (hien %lu)", (unsigned long)followerDwell()); return; }
        followerSetDwell((uint32_t)ms);
        linkLog("dwell %lu ms tai node re (chi trong RAM)", (unsigned long)followerDwell());
    } else linkLog("lenh khong hop le: %s (xem lai bang 'help')", cmd);
}

static void tick() {
    if (!speedCtrlTick()) return;
    uint32_t now = millis();
    float dt = speedCtrlDtMs() / 1000.0f;
    int32_t l, r;
    encRead(l, r);
    bool motorOff = speedCtrlPctL() == 0.0f && speedCtrlPctR() == 0.0f;
    odomTick(l, r, motorOff, dt);   // noi DUY NHAT cap nhat pose theo encoder / gyro
    bool bad = odomDiag().gyroBad;
    if (bad != s_gyroBadPrev) {
        s_gyroBadPrev = bad;
        if (bad) linkLog("CANH BAO GYRO_BAD: huong chuyen sang ENCODER");
        else linkLog("gyro tot lai - huong tro ve gyro");
    }
    // Bai thu van toc (hang muc E) tu lai motor: dang chay thi nav KHONG duoc chen vao.
    if (vtestActive()) {
        vtestTick(now, dt);
        return;
    }
    NavMode before = navMode();
    navTick(now, dt);
    if (navMode() != before) {
        if (navMode() == NavMode::PAUSE && navLastWasExit()) linkLog("PAUSE: %s - EXIT dung giua chung, 'go' khong chay not", navPauseWhy());
        else if (navMode() == NavMode::PAUSE) linkLog("PAUSE: %s (node %d/%d) - 'go' de chay tiep, 'stop' de huy", navPauseWhy(), pathIdx, finalPathLen);
        if (navMode() == NavMode::DONE && navLastWasTurn()) { linkLog("XONG TURN (goc: xem EVT TURN_DONE)"); logPose(); }
        else if (navMode() == NavMode::DONE && navLastWasExit()) { linkLog("XONG EXIT (quang: xem EVT EXIT)"); logPose(); }
        else if (navMode() == NavMode::DONE) { linkLog("XONG: sai so toi tam o dich %.0f mm (odometry)", followerLastErrMm()); logPose(); }
    }
    if (++s_tickN >= (int)(ODOM_PRINT_MS / CTRL_PERIOD_MS)) {
        s_tickN = 0;
        float x, y, th;
        poseMm(x, y, th);
        if (navMode() != NavMode::RUN && (fabsf(x - s_prX) >= 2.0f || fabsf(y - s_prY) >= 2.0f || fabsf(th - s_prTh) >= 0.5f)) logPose();
    }
}

void setup() {
    ioSafePinsInit();   // DONG DAU TIEN
    linkInit();
    linkSendBoot();
    navSendCap();            // ban 1.8.4-xoay: khung rieng, gui TRUOC ROOM
    roomSendEvt(millis());   // ban 1.6.0: ten phong + ma khung - KHUNG RIENG, khong nam trong $BOOT
    ioInit();           // can va cham (chong doi) + coi - them 2026-11-21
    initMotorMCPWM();   // ket thuc bang motorStopAll()
    encInit();
    speedCtrlInit();
    i2cHealthInit();    // bo dem suc khoe I2C theo tung thiet bi (them 2026-11-24) - truoc moi giao dich
    i2cInit();
    nvsInit();          // NVS (Flash): cau hinh hieu chuan go tay - FINALFIX (nofix / vbat cal / wb)
    wheelBaseInit();    // tam xe: nap so da luu (mac dinh = WHEEL_BASE_MM cua board)
    gyroCwInit();       // he so gyro chieu kim dong ho: nap so da luu (mac dinh 1,000 = trung tinh)
    tofOffsetInit();    // bu ToF: nap so da luu (mac dinh = TOF_OFFSET_MM cua board)
    vXeMaxInit();       // V_XE_MAX: nap so da luu (mac dinh = V_XE_MAX_MM_S cua config.h)
    accInit();          // ban 1.3.0: acc / dec (mac dinh = MOVE_ACC_MM_S2 cho ca hai)
    vbatThrInit();      // ban 1.3.0 hang muc C: nguong bao pin 1S (mac dinh 3400 / 3300 cua config.h)
    nofixInit();        // bo dem diem ky vong thay the: nap T_cho / N / danh sach diem
    powerInit();        // INA219 (sau i2cInit): ap pin 3S + dong motor; that bai -> $PWR de truong rong
    powerVbatCalInit(); // bang hieu chuan VBAT: nap tu NVS neu co (mac dinh = VBAT_CAL_* cua board)
    battInit();         // ADC VBAT + may trang thai coi bao pin yeu (khong chan)
    mot3sInit();        // canh bao pin 3S (motbatt.h): LOW chi khi dung yen, CRIT -> PAUSE BAT3S
    telemetryInit();    // chi dung kenh PWR ($PWR 1 Hz, telemetryPwrTick trong loop)
    tofInit();          // VL53L0X (sau i2cInit): do lien tuc; that bai -> tofPoll() tu thu lai
    s_gyroOk = imuInit();
    odomInit();
    odomSetGyroPresent(s_gyroOk);
    safetyInit();
    navInit();
    navSendTayW();      // bao lai: luc navSendCap() o tren vmax / wb chua nap tu NVS nen so "chay that" co the sai
#if SCAN_FW
    scanInit();
#endif
    help();
}

void loop() {
    linkPoll(onRaw);
    ioPoll();            // chong doi can + tat coi khi het thoi gian
    // Ban 1.5.0: coi theo khoang cach ToF khi nav RUN; 2026-12-17: ca PAUSE vi TOF va lenh thu `tof buzz`.
    tofBuzzFeed(millis());
    battPoll(millis());  // doc ADC theo chum + mau keu bao pin yeu (KHONG chan)
    powerPoll(millis()); // INA219 moi POWER_READ_PERIOD_MS = 200 ms (2 giao dich ngan, KHONG cho)
    mot3sPoll(millis()); // muc pin 3S (trung vi 5 mau; mat INA219 -> OK, khong bao gio dung xe)
    i2cHealthTick(millis());      // nhac lai $EVT,I2C_LOST moi 60 s khi con mat thiet bi
    telemetryPwrTick(millis());   // $PWR 1 Hz (CHI kenh PWR - xem telemetry.h) de Pi ghi duoc dien ap
    tofPoll(millis());   // VL53L0X: doc theo co san sang (KHONG chan), tu thu init lai khi mat
    safetyGuard();       // can / pin / vat can -> PAUSE (truoc tick de phan ung nhanh nhat)
    tick();
#if SCAN_FW
    scanTick(millis());  // firmware quet tag: duyet diem / huong (SAU tick: nav da cap nhat)
#endif
}
