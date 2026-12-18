// t03_encoder.cpp - Buoc 3 + dau buoc 4 (gop theo yeu cau nguoi dung 2026-11-12): encoder PCNT 4x va
// HIEU CHUAN CPR LAP TUNG BANH bang motor PWM thap (PLAN_AGV_NEW.md 4.6). Env old_t03_encoder_bench.
//
// Moi luot: quay 5 vong theo CPR dang ap dung, phanh (2 IN cung LOW), cho 1 s, nguoi dung do lech goc so voi vach:
//   CPR_i = count_thuc_te / (5 + d/360).
// Ban 2 (2026-11-12, sau lan hieu chuan dau): CPR ap dung = TRUNG VI cac CPR_i (BO luot 1);
//   DAT khi co >= 4 luot (khong tinh luot 1) va spread (max - min) / trung vi <= 1,5 %; toi da 8 luot / banh.
//   Canh bao khi >= 4 luot LIEN TIEP lech cung dau (sai lech do co dinh). Lenh 'done' chot banh hien tai.
// Luot dau moi banh: quay thu 1 s de hoi chieu (y/n) -> dao chieu motor / encoder tai cho (khong ghi Flash),
// in de xuat MOTOR_x_INVERT / ENC_x_INVERT. Count phai TANG khi banh tien.
// Bu troi: phanh som hon muc tieu bang so count troi sau phanh do duoc o lan quay truoc.
// An toan: chi chay khi link agv-link song (CMD_WATCHDOG_MS); 1 luot <= TEST_REV_MAX_MS; % <= TEST_MAX_PCT;
// ket banh: chua chay sau STALL_START_MS hoac dang chay ma dung STALL_MS -> dung; 'stop' bat ky luc nao.
// Lenh go tay (qua `agvlink term`, khong co '$'): xem help().
#include <Arduino.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "board.h"
#include "config.h"
#include "io.h"
#include "uart_link.h"
#include "encoder.h"
#include "motor.h"
#include "safety.h"

static constexpr int CAL_REVS = 5;
static constexpr int CAL_MIN_SAMPLES = 4;          // so CPR_i toi thieu (khong tinh luot 1)
static constexpr float CAL_SPREAD_PCT = 1.5f;      // (max - min) / trung vi
static constexpr int CAL_SAME_SIGN_WARN = 4;       // so luot lien tiep cung dau -> canh bao
static constexpr int CAL_MAX_LAPS = 8;
static constexpr uint32_t SETTLE_MS = 1000;
static constexpr uint32_t PROBE_MS = 1000;
static constexpr uint32_t STALL_START_MS = 2000;   // thoi gian cho motor bat dau quay (ma sat tinh, L298N)
static constexpr uint32_t STALL_MS = 800;          // dang quay ma dung lau hon -> ket
static constexpr int32_t MOVE_MIN_COUNTS = 4;      // |delta| toi thieu de coi la dang quay (loc nhieu)
static constexpr int32_t PROBE_MIN_COUNTS = 20;

struct Lap { float cprUsed; int32_t target; int32_t actual; float dDeg; float cprNew; };
struct Wheel {
    char name;
    float cpr;        // CPR dang ap dung
    int motSign;      // dao chieu motor tai cho (so voi MOTOR_x_INVERT cua board)
    int encSign;      // dao chieu encoder tai cho (so voi ENC_x_INVERT cua board)
    bool dirOk;
    int laps;
    int sameSign;     // so luot lien tiep lech cung dau (dau = signDir)
    int signDir;
    bool done;        // DAT tu dong
    bool accepted;    // chot bang 'done'
    bool failed;
    float coast;      // count troi sau phanh (uoc luong)
    Lap hist[CAL_MAX_LAPS];
};
struct Stats { int n; bool firstOnly; float med, mn, mx, sd, spreadPct; };

enum class St { IDLE, WAIT_GO, PROBE, PROBE_SETTLE, WAIT_YN, RUN, SETTLE, WAIT_LECH };

static Wheel s_w[2];
static St s_st = St::IDLE;
static int s_cur = 0;                // 0 = L, 1 = R
static int s_pct = TEST_REV_PWM;
static uint32_t s_t0 = 0;
static uint32_t s_lastMoveMs = 0;
static bool s_moved = false;
static int32_t s_moveRef = 0;
static int32_t s_target = 0;
static int32_t s_stopAt = 0;
static int32_t s_brakeCnt = 0;
static int32_t s_actual = 0;
static int32_t s_probeCnt = 0;
static bool s_encPrint = false;
static uint32_t s_lastEncPrint = 0;
static uint32_t s_encPeriodMs = 1000;

static bool running() { return s_st == St::PROBE || s_st == St::RUN; }

static int32_t readWheel(int k) {
    int32_t l, r;
    encRead(l, r);
    return (k == 0 ? l : r) * s_w[k].encSign;
}

static void drive(int k, int pct) {
    if (pct > TEST_MAX_PCT) pct = TEST_MAX_PCT;
    if (pct < -TEST_MAX_PCT) pct = -TEST_MAX_PCT;
    int p = pct * s_w[k].motSign;
    if (k == 0) driveHardware(p, 0);
    else driveHardware(0, p);
}

static void brake() { motorStopAll(); }   // writeRawPWM(0): IN1 = IN2 = LOW -> phanh L298N

static int boardMotInv(int k) { return k == 0 ? MOTOR_L_INVERT : MOTOR_R_INVERT; }
static int boardEncInv(int k) { return k == 0 ? ENC_L_INVERT : ENC_R_INVERT; }
static int sugMotInv(int k) { return (boardMotInv(k) != 0) ^ (s_w[k].motSign < 0); }
static int sugEncInv(int k) { return (boardEncInv(k) != 0) ^ (s_w[k].encSign < 0); }

// Thong ke CPR_i, bo luot 1. Chi co luot 1 -> dung luot 1 (firstOnly = true).
static Stats cprStats(const Wheel& w) {
    Stats s{};
    float v[CAL_MAX_LAPS];
    int n = 0;
    for (int i = 1; i < w.laps; i++) v[n++] = w.hist[i].cprNew;
    if (n == 0 && w.laps >= 1) { v[n++] = w.hist[0].cprNew; s.firstOnly = true; }
    s.n = s.firstOnly ? 0 : n;
    if (n == 0) { s.med = s.mn = s.mx = w.cpr; return s; }
    for (int i = 1; i < n; i++)            // sap xep chen
        for (int j = i; j > 0 && v[j - 1] > v[j]; j--) { float t = v[j]; v[j] = v[j - 1]; v[j - 1] = t; }
    s.med = (n & 1) ? v[n / 2] : 0.5f * (v[n / 2 - 1] + v[n / 2]);
    s.mn = v[0];
    s.mx = v[n - 1];
    float mean = 0;
    for (int i = 0; i < n; i++) mean += v[i];
    mean /= n;
    float ss = 0;
    for (int i = 0; i < n; i++) ss += (v[i] - mean) * (v[i] - mean);
    s.sd = n > 1 ? sqrtf(ss / (n - 1)) : 0.0f;
    s.spreadPct = (s.mx - s.mn) / s.med * 100.0f;
    return s;
}

static void printStats(const Wheel& w) {
    Stats s = cprStats(w);
    if (w.laps == 0) { linkLog("Banh %c: chua co luot nao (CPR %.1f)", w.name, w.cpr); return; }
    if (s.firstOnly) { linkLog("Banh %c: moi co luot 1 - CPR %.1f", w.name, s.med); return; }
    linkLog("Banh %c: n %d (bo luot 1) trung vi %.1f min %.1f max %.1f sd %.1f spread %.2f%%", w.name, s.n, s.med,
            s.mn, s.mx, s.sd, s.spreadPct);
}

static void promptGo() {
    Wheel& w = s_w[s_cur];
    if (!w.dirOk)
        linkLog("Banh %c - kiem tra chieu: 'go' = quay thu %lu ms o %d%% (hoac 'stop')", w.name,
                (unsigned long)PROBE_MS, s_pct);
    else
        linkLog("Banh %c - luot %d - CPR hien tai %.1f. Canh vach thang dung roi go 'go' (hoac 'stop').", w.name,
                w.laps + 1, w.cpr);
    s_st = St::WAIT_GO;
}

static void printHistory(int k) {
    Wheel& w = s_w[k];
    for (int i = 0; i < w.laps; i++) {
        const Lap& h = w.hist[i];
        linkLog("%c %d cpr %.1f muc %ld thuc %ld lech %+.1f CPR_i %.1f%s", w.name, i + 1, h.cprUsed, (long)h.target,
                (long)h.actual, h.dDeg, h.cprNew, i == 0 ? " (bo)" : "");
    }
}

static void abortRun(const char* why) {
    brake();
    linkLog("DUNG: %s. Luot khong tinh; 'cal %c' de lam lai", why, s_w[s_cur].name);
    s_st = St::IDLE;
}

static int wheelIdx(const char* s) {
    if (!s) return -1;
    if (s[0] == 'L' || s[0] == 'l') return 0;
    if (s[0] == 'R' || s[0] == 'r') return 1;
    return -1;
}

// Banh hien tai xong (DAT / done / khong hoi tu) -> sang banh con lai neu chua xong.
static void nextWheelOrIdle() {
    int o = 1 - s_cur;
    if (!s_w[o].done && !s_w[o].accepted && !s_w[o].failed) {
        s_cur = o;
        promptGo();
    } else {
        s_st = St::IDLE;
        linkLog("Het banh can hieu chuan - go 'report'");
    }
}

static void cmdCal(const char* arg) {
    int k = wheelIdx(arg);
    if (k < 0) { linkLog("dung: cal L | cal R"); return; }
    Wheel& w = s_w[k];
    if (w.done || w.accepted || w.failed || w.laps >= CAL_MAX_LAPS) {
        linkLog("Banh %c: bat dau lai lich su (giu CPR %.1f va chieu)", w.name, w.cpr);
        w.laps = 0; w.sameSign = 0; w.signDir = 0; w.done = w.accepted = w.failed = false;
    }
    s_cur = k;
    promptGo();
}

static void cmdGo() {
    if (s_st != St::WAIT_GO) { linkLog("khong o trang thai cho 'go' (go 'cal L' / 'cal R')"); return; }
    uint32_t now = millis();
    if (!RUN_MOTOR_ALLOWED) { linkLog("env khong co che do chay (NONE) - khong chay motor"); return; }
    if (!safetyLinkOk(now)) { linkLog("chua co link agv-link (PROTO) - khong chay motor"); return; }
    Wheel& w = s_w[s_cur];
    encZero();                       // moi luot tu 0 -> khong cham gioi han 16 bit cua PCNT trong 1 luot
    s_moveRef = 0;
    s_moved = false;
    s_t0 = s_lastMoveMs = now;
    if (!w.dirOk) {
        drive(s_cur, s_pct);
        s_st = St::PROBE;
        return;
    }
    s_target = lroundf(CAL_REVS * w.cpr);
    int32_t comp = lroundf(w.coast);
    if (comp < 0) comp = 0;
    if (comp > s_target / 4) comp = s_target / 4;
    s_stopAt = s_target - comp;
    linkLog("chay %c %d%%: muc tieu %ld; phanh tai %ld (bu troi %ld)", w.name, s_pct, (long)s_target,
            (long)s_stopAt, (long)comp);
    drive(s_cur, s_pct);
    s_st = St::RUN;
}

static void cmdYesNo(bool yes) {
    if (s_st != St::WAIT_YN) { linkLog("khong o trang thai hoi chieu"); return; }
    Wheel& w = s_w[s_cur];
    if (yes) {
        if (s_probeCnt < 0) w.encSign = -w.encSign;      // banh tien ma count giam -> dao encoder
    } else {
        w.motSign = -w.motSign;                          // banh lui -> dao motor
        if (s_probeCnt > 0) w.encSign = -w.encSign;      // banh lui ma count tang -> dao encoder
    }
    w.dirOk = true;
    linkLog("Banh %c: dao motor tai cho %d; dao encoder tai cho %d", w.name, w.motSign < 0, w.encSign < 0);
    linkLog("de xuat board (bo " BOARD_NAME "): MOTOR_%c_INVERT = %d; ENC_%c_INVERT = %d", w.name, sugMotInv(s_cur), w.name,
            sugEncInv(s_cur));
    promptGo();
}

static void cmdLech(const char* arg) {
    if (s_st != St::WAIT_LECH) { linkLog("khong o trang thai cho 'lech <d>'"); return; }
    char* end = nullptr;
    float d = arg ? strtof(arg, &end) : 0.0f;
    if (!arg || end == arg || *end != '\0') { linkLog("dung: lech <d> (do; vd lech -12.5)"); return; }
    float revs = CAL_REVS + d / 360.0f;
    if (revs < 0.5f) { linkLog("lech %.1f vo ly (5 + d/360 < 0.5)", d); return; }
    Wheel& w = s_w[s_cur];
    float cprOld = w.cpr;
    float cprI = s_actual / revs;
    w.hist[w.laps] = Lap{cprOld, s_target, s_actual, d, cprI};
    w.laps++;

    int sg = (d > 0) - (d < 0);
    if (sg != 0 && sg == w.signDir) w.sameSign++;
    else { w.signDir = sg; w.sameSign = sg != 0 ? 1 : 0; }

    Stats s = cprStats(w);
    w.cpr = s.med;
    linkLog("Banh %c luot %d: CPR_i %.1f; ap dung %.1f (%s) doi %+.2f%%", w.name, w.laps, cprI, w.cpr,
            s.firstOnly ? "luot 1" : "trung vi", (w.cpr - cprOld) / cprOld * 100.0f);
    printStats(w);
    if (w.sameSign >= CAL_SAME_SIGN_WARN)
        linkLog("CANH BAO: %d luot lien tiep lech %s - sai lech do co dinh (ro hop so / cach do)?", w.sameSign,
                w.signDir > 0 ? "DUONG" : "AM");

    if (s.n >= CAL_MIN_SAMPLES && s.spreadPct <= CAL_SPREAD_PCT) {
        w.done = true;
        linkLog("Banh %c DAT - CPR = %.1f (spread %.2f%% <= %.1f%%)", w.name, w.cpr, s.spreadPct, CAL_SPREAD_PCT);
        nextWheelOrIdle();
        return;
    }
    if (w.laps >= CAL_MAX_LAPS) {
        w.failed = true;
        linkLog("Banh %c KHONG HOI TU sau %d luot (spread %.2f%%). Lich su:", w.name, CAL_MAX_LAPS, s.spreadPct);
        printHistory(s_cur);
        printStats(w);
        linkLog("'done' de chot trung vi hien tai hoac 'cal %c' de lam lai", w.name);
        s_st = St::IDLE;
        return;
    }
    promptGo();
}

static void cmdDone() {
    Wheel& w = s_w[s_cur];
    if (running()) return;
    if (w.laps == 0) { linkLog("Banh %c chua co luot nao - khong chot duoc", w.name); return; }
    Stats s = cprStats(w);
    w.cpr = s.med;
    w.accepted = true;
    w.failed = false;
    linkLog("Banh %c CHOT bang 'done' - CPR = %.1f (%s)", w.name, w.cpr,
            s.firstOnly ? "chi luot 1" : (s.n >= CAL_MIN_SAMPLES && s.spreadPct <= CAL_SPREAD_PCT ? "dat" : "CHUA DAT"));
    printStats(w);
    nextWheelOrIdle();
}

static void cmdReport() {
    linkLog("report: banh luot | cpr dung | muc tieu | thuc te | lech do | CPR_i");
    for (int k = 0; k < 2; k++) printHistory(k);
    for (int k = 0; k < 2; k++) {
        Wheel& w = s_w[k];
        const char* st = w.done ? "DAT" : (w.accepted ? "CHOT TAY" : (w.failed ? "KHONG HOI TU" : "CHUA XONG"));
        printStats(w);
        linkLog("CPR cuoi %c = %.1f (%s; %d luot)", w.name, w.cpr, st, w.laps);
        if (w.dirOk)
            linkLog("goi y board (bo " BOARD_NAME "): ENC_CPR_%c = %.1ff; ENC_%c_INVERT = %d; MOTOR_%c_INVERT = %d", w.name, w.cpr,
                    w.name, sugEncInv(k), w.name, sugMotInv(k));
        else
            linkLog("goi y board (bo " BOARD_NAME "): banh %c chua kiem tra chieu", w.name);
    }
}

static void help() {
    linkLog("t03 lenh: cal L|R | go | stop | y | n | lech <d> | done | report");
    linkLog("phu: cpr L|R <n> | zero | enc (bat/tat in count) | ms <n> (chu ky in) | help");
    linkLog("pwm <n>: %% motor 1..%d (hien %d%%)", TEST_MAX_PCT, s_pct);
    linkLog("lech d: do; duong = qua vach; am = chua toi; qua vach ca vong thi cong 360/vong");
    linkLog("DAT: >= %d luot (bo luot 1) va spread <= %.1f%%; CPR ap dung = trung vi", CAL_MIN_SAMPLES, CAL_SPREAD_PCT);
}

static void onRaw(char* line) {
    char* cmd = strtok(line, " \t");
    if (!cmd) return;
    char* a1 = strtok(nullptr, " \t");
    char* a2 = strtok(nullptr, " \t");

    if (strcmp(cmd, "stop") == 0) {
        bool was = running();
        brake();
        s_st = St::IDLE;
        linkLog("STOP%s. Go 'cal L|R' de tiep tuc.", was ? " (motor dang chay - luot khong tinh)" : "");
        return;
    }
    if (running()) { linkLog("dang chay - chi nhan 'stop'"); return; }

    if (strcmp(cmd, "cal") == 0) cmdCal(a1);
    else if (strcmp(cmd, "go") == 0) cmdGo();
    else if (strcmp(cmd, "y") == 0) cmdYesNo(true);
    else if (strcmp(cmd, "n") == 0) cmdYesNo(false);
    else if (strcmp(cmd, "lech") == 0) cmdLech(a1);
    else if (strcmp(cmd, "done") == 0) cmdDone();
    else if (strcmp(cmd, "report") == 0) cmdReport();
    else if (strcmp(cmd, "cpr") == 0) {
        int k = wheelIdx(a1);
        float v = a2 ? strtof(a2, nullptr) : 0.0f;
        if (k < 0 || v < 10.0f || v > 100000.0f) { linkLog("dung: cpr L|R <n> (10..100000)"); return; }
        s_w[k].cpr = v;
        linkLog("Banh %c: CPR = %.1f (luot sau dung gia tri nay)", s_w[k].name, v);
    } else if (strcmp(cmd, "zero") == 0) {
        encZero();
        linkLog("encoder = 0");
    } else if (strcmp(cmd, "enc") == 0) {
        s_encPrint = !s_encPrint;
        linkLog("in count = %d (chu ky %lu ms)", s_encPrint, (unsigned long)s_encPeriodMs);
    } else if (strcmp(cmd, "pwm") == 0) {
        long v = a1 ? strtol(a1, nullptr, 10) : 0;
        if (v < 1 || v > TEST_MAX_PCT) { linkLog("dung: pwm <n> (%% motor 1..%d)", TEST_MAX_PCT); return; }
        s_pct = (int)v;
        linkLog("motor %d%%", s_pct);
    } else if (strcmp(cmd, "ms") == 0) {
        long v = a1 ? strtol(a1, nullptr, 10) : 0;
        if (v < 100 || v > 10000) { linkLog("dung: ms <n> (chu ky in enc 100..10000 ms)"); return; }
        s_encPeriodMs = (uint32_t)v;
        linkLog("chu ky in enc %lu ms", (unsigned long)s_encPeriodMs);
    } else if (strcmp(cmd, "help") == 0) help();
    else linkLog("lenh la: %s (go 'help')", cmd);
}

// Phat hien ket: chi doc encoder cua banh DANG CHAY, |delta| >= MOVE_MIN_COUNTS moi tinh la quay.
// Chua quay lan nao: cho STALL_START_MS (khoi dong motor); da quay: dung STALL_MS -> ket.
static bool stalled(uint32_t now, int32_t c) {
    if (labs(c - s_moveRef) >= MOVE_MIN_COUNTS) { s_moveRef = c; s_lastMoveMs = now; s_moved = true; }
    uint32_t lim = s_moved ? STALL_MS : STALL_START_MS;
    return now - s_lastMoveMs > lim;
}

static void tick() {
    uint32_t now = millis();

    if (running()) {
        if (!safetyLinkOk(now)) { abortRun("mat ket noi agv-link > 500 ms"); return; }
        if (now - s_t0 > TEST_REV_MAX_MS) { abortRun("qua 15 s"); return; }
        int32_t c = readWheel(s_cur);
        if (stalled(now, c)) {
            int32_t l, r;
            encRead(l, r);
            linkLog("ket banh %c: enc L %ld R %ld; %s", s_w[s_cur].name, (long)l, (long)r,
                    s_moved ? "dung > 0,8 s" : "chua quay sau 2 s");
            abortRun("encoder dung (ket/% thap/sai chan)");
            return;
        }
        if (s_st == St::PROBE) {
            if (now - s_t0 >= PROBE_MS) { brake(); s_brakeCnt = c; s_t0 = now; s_st = St::PROBE_SETTLE; }
        } else {
            if (c < -(int32_t)(s_w[s_cur].cpr / 8)) { abortRun("count GIAM khi chay tien - kiem tra chieu"); return; }
            if (c >= s_stopAt) { brake(); s_brakeCnt = c; s_t0 = now; s_st = St::SETTLE; }
        }
        return;
    }

    if (s_st == St::PROBE_SETTLE && now - s_t0 >= SETTLE_MS) {
        Wheel& w = s_w[s_cur];
        s_probeCnt = readWheel(s_cur);
        if (labs(s_probeCnt) < PROBE_MIN_COUNTS) {
            linkLog("encoder banh %c gan nhu khong doi (%ld) - kiem tra day/chan hoac tang 'pwm'", w.name,
                    (long)s_probeCnt);
            promptGo();
            return;
        }
        w.coast = (float)labs(s_probeCnt - s_brakeCnt);
        linkLog("thu %c: count %ld (troi sau phanh %ld)", w.name, (long)s_probeCnt, (long)(s_probeCnt - s_brakeCnt));
        linkLog("Banh quay TIEN dung khong? 'y'/'n'");
        s_st = St::WAIT_YN;
        return;
    }

    if (s_st == St::SETTLE && now - s_t0 >= SETTLE_MS) {
        Wheel& w = s_w[s_cur];
        s_actual = readWheel(s_cur);
        int32_t coast = s_actual - s_brakeCnt;
        w.coast = 0.5f * w.coast + 0.5f * (float)(coast > 0 ? coast : 0);
        linkLog("Banh %c: muc tieu %ld - THUC TE %ld (phanh tai %ld; troi %ld)", w.name, (long)s_target,
                (long)s_actual, (long)s_brakeCnt, (long)coast);
        linkLog("Nhap do lech: 'lech <d>' (do, duong = qua vach, am = chua toi)");
        s_st = St::WAIT_LECH;
        return;
    }

    if (s_encPrint && now - s_lastEncPrint >= s_encPeriodMs) {
        s_lastEncPrint = now;
        int32_t l, r;
        encRead(l, r);
        linkLog("enc L %ld R %ld (da ap board ENC_INVERT L%d R%d; dao tai cho: L x%d R x%d)", (long)l, (long)r,
                ENC_L_INVERT, ENC_R_INVERT, s_w[0].encSign, s_w[1].encSign);
    }
}

void setup() {
    ioSafePinsInit();   // DONG DAU TIEN
    linkInit();
    linkSendBoot();
    initMotorMCPWM();   // ket thuc bang motorStopAll()
    encInit();
    for (int k = 0; k < 2; k++) {
        s_w[k] = Wheel{};
        s_w[k].name = k == 0 ? 'L' : 'R';
        s_w[k].cpr = k == 0 ? ENC_CPR_L : ENC_CPR_R;   // bat dau tu CPR tam cua board
        s_w[k].motSign = 1;
        s_w[k].encSign = 1;
    }
    linkLog("t03_encoder [%s]: PCNT 4x; L = %d/%d; R = %d/%d; CPR dau L %.0f R %.0f; motor %d%%", RUN_MODE_NAME, PIN_ENC_L_A,
            PIN_ENC_L_B, PIN_ENC_R_A, PIN_ENC_R_B, s_w[0].cpr, s_w[1].cpr, s_pct);
    help();
}

void loop() {
    linkPoll(onRaw);
    tick();
}
