// battery.cpp - ghep loi batt_core.h voi ADC (power.cpp), coi (io.cpp) va UART (uart_link.cpp).
// KHONG dung delay() / vong lap chan: chuoi 3 tieng mat 2,1 s nhung chi la cac moc millis()
// -> vong dieu khien (PID 20 ms, odometry) khong bi tre.
//
// Ban 1.5.0: them nguon THAP NHAT la coi theo khoang cach ToF (tofbuzz_core.h), chi chen vao luc coi pin /
// mat Pi khong phat chuoi tieng. Env goi buzzTofInput() / buzzTofStopped() (chi t08 / new_release).
// FILE NAY LA TRONG TAI COI (chu duy nhat goi buzzerSet). BANG COI 5 MUC - nguoi dung chot 2026-11-24
// (ban 5.23, PHA B), uu tien GIAM DAN:
//   lv1 BAT1S_CRIT  250/250 ms lien tuc   + DUNG XE  (pin 1S cua Pi, batt_core.h)
//   lv2 BAT3S_CRIT  500/500 ms lien tuc   + DUNG XE  (pin 3S cua motor, motbatt.h)
//   lv3 PI_LOST      10/200 ms lien tuc             (GIU TEN; KHONG dung xe - viec do la watchdog 500 ms)
//   lv4 BAT1S_LOW   5 tieng 200/300 ms, lap moi 20 s
//   lv5 BAT3S_LOW   3 tieng 200/300 ms, lap moi 20 s (chi khi xe dung yen >= 2 s - motbatt_core.h)
// Moi vong loop buzzArbitrate() chon NGUON mong muon theo uu tien tren; chi khi NGUON doi moi nap lai
// mau keu -> khong bao gio cat ngang mau dang keu cua nguon cung muc. PI_LOST (mat khung hop le >=
// PI_LOST_MS) do safety.cpp phat hien, o day chi doc qua safetyPiLost(); muc pin 3S doc qua mot3sEffLevel()
// (MAT INA219 -> muc 3S ve OK, khong bao gio keu - xem motbatt_core.h).
// NHIP LAP cac muc LOW (nguoi dung duyet 2026-11-21, mo rong cho 3S 2026-11-24): lo chi phat chuoi
// tieng MOT LAN luc vua vao muc - nam im trong dai LOW thi khong keu lai, de bo sot. Hai moc nhac lai
// (BUZZ_WARN_REPEAT_MS cho 1S, BUZZ_BAT3S_LOW_REPEAT_MS cho 3S) nam O DAY (s_nextWarnBuzzMs /
// s_next3sBuzzMs) de batt_core.h + motbatt_core.h giu nguyen van. Nhip lap theo muc HIEU LUC
// (ep `bt low` / `mbt low` cung lap) -> thu duoc tren ban. Cac muc CRIT / PI_LOST keu lien tuc nen khong can nhac.
#include <Arduino.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "battery.h"
#include "config.h"
#include "io.h"
#include "motbatt.h"
#include "power.h"
#include "safety.h"
#include "tofbuzz_core.h"
#include "nvstore.h"
#include "uart_link.h"
#include "vbatcal_core.h"
#include "vbatthr.h"

static BattMon s_mon;
static BuzzSeq s_buzz;
static VbatSample s_last;
static bool s_haveSample = false;
static bool s_buzzPin = false;        // muc da ghi ra chan coi (chi ghi khi doi)
static bool s_adcOk = false;
static uint32_t s_nextEvtMs = 0;      // moc nhac lai $EVT khi pin con yeu
static bool s_haveEvt = false;
static BattForce s_force;             // ep muc de thu coi (lenh `bt` cua new_t02_io)
static uint32_t s_nextWarnBuzzMs = 0; // moc nhac lai chuoi tieng BAT1S_LOW ke tiep
static uint32_t s_next3sBuzzMs = 0;   // moc nhac lai chuoi tieng BAT3S_LOW ke tiep

// Nguon dang chiem coi. Xep theo UU TIEN TANG DAN; chi doi mau keu khi nguon doi.
enum class BuzzSrc : uint8_t { NONE, BAT3S_LOW, BAT1S_LOW, PILOST, BAT3S_CRIT, BAT1S_CRIT };
static BuzzSrc s_buzzSrc = BuzzSrc::NONE;

static TofBuzz s_tof;
static bool s_tofRun = false;
static bool s_tofPaused = false;
static int s_tofMm = -1;

void buzzTofInput(bool run, bool pausedTof, int mm) {
    s_tofRun = run;
    s_tofPaused = pausedTof;
    s_tofMm = mm;
}
void buzzTofCancel() { s_tof = TofBuzz{}; }
void buzzTofStopped(uint32_t nowMs) { tofBuzzStopped(s_tof, s_buzz.busy(), nowMs); }

bool battAvailable() { return s_adcOk; }
int32_t battMilliVolt() { return s_haveSample ? s_last.battMv : -1; }
BattLevel battLevel() { return s_mon.level; }
bool battBuzzing() { return s_buzz.busy(); }
const VbatSample* battLastSample() { return s_haveSample ? &s_last : nullptr; }
bool battForceActive() { return s_force.on; }
BattLevel battForceLevel() { return s_force.on ? s_force.level : BattLevel::OK; }

// Muc bao pin DANG CO HIEU LUC cho may trang thai coi: ep `bt` de len tren so do that
// (giong battEffLevel() cua safety.cpp). Nhip lap WARN dung muc nay -> `bt low` cung lap.
static BattLevel buzzEffLevel() { return s_force.on ? s_force.level : s_mon.level; }

// Nguon can chiem coi NGAY BAY GIO, theo BANG COI 5 MUC (nguoi dung chot 2026-11-24).
static BuzzSrc buzzWant() {
    const BattLevel lv1 = buzzEffLevel();
    const Bat3sLevel lv3 = mot3sEffLevel();         // MAT INA219 -> OK (khong bao gio keu)
    if (lv1 == BattLevel::CRIT) return BuzzSrc::BAT1S_CRIT;
    if (lv3 == Bat3sLevel::CRIT) return BuzzSrc::BAT3S_CRIT;
    if (safetyPiLost()) return BuzzSrc::PILOST;     // mat khung hop le >= PI_LOST_MS (hoac `pl test`)
    if (lv1 == BattLevel::WARN) return BuzzSrc::BAT1S_LOW;
    if (lv3 == Bat3sLevel::WARN) return BuzzSrc::BAT3S_LOW;
    return BuzzSrc::NONE;
}

// Goi MOI vong loop. Chi so sanh moc thoi gian (khong chan). Nguon doi -> nap mau keu moi;
// nguon khong doi -> chi lo nhip nhac lai cua WARN.
static void buzzArbitrate(uint32_t nowMs) {
    BuzzSrc want = buzzWant();
    if (want != s_buzzSrc) {
        s_buzzSrc = want;
        switch (want) {
            case BuzzSrc::BAT1S_CRIT:                        // lv1
                s_buzz.start(BuzzSeq::INFINITE, BUZZ_CRIT_ON_MS, BUZZ_CRIT_OFF_MS, nowMs);
                break;
            case BuzzSrc::BAT3S_CRIT:                        // lv2
                s_buzz.start(BuzzSeq::INFINITE, BUZZ_BAT3S_CRIT_ON_MS, BUZZ_BAT3S_CRIT_OFF_MS, nowMs);
                break;
            case BuzzSrc::PILOST:                            // lv3
                s_buzz.start(BuzzSeq::INFINITE, BUZZ_PILOST_ON_MS, BUZZ_PILOST_OFF_MS, nowMs);
                break;
            case BuzzSrc::BAT1S_LOW:                         // lv4
                s_buzz.start(BUZZ_WARN_BEEPS, BUZZ_WARN_ON_MS, BUZZ_WARN_OFF_MS, nowMs);
                s_nextWarnBuzzMs = nowMs + BUZZ_WARN_REPEAT_MS;
                break;
            case BuzzSrc::BAT3S_LOW:                         // lv5
                s_buzz.start(BUZZ_BAT3S_LOW_BEEPS, BUZZ_BAT3S_LOW_ON_MS, BUZZ_BAT3S_LOW_OFF_MS, nowMs);
                s_next3sBuzzMs = nowMs + BUZZ_BAT3S_LOW_REPEAT_MS;
                break;
            case BuzzSrc::NONE:
                s_buzz.stop();
                break;
        }
        return;
    }
    // `!busy()` -> khong bao gio cat ngang chuoi tieng dang keu.
    if (want == BuzzSrc::BAT1S_LOW && !s_buzz.busy() && (int32_t)(nowMs - s_nextWarnBuzzMs) >= 0) {
        s_buzz.start(BUZZ_WARN_BEEPS, BUZZ_WARN_ON_MS, BUZZ_WARN_OFF_MS, nowMs);
        s_nextWarnBuzzMs = nowMs + BUZZ_WARN_REPEAT_MS;
    } else if (want == BuzzSrc::BAT3S_LOW && !s_buzz.busy() && (int32_t)(nowMs - s_next3sBuzzMs) >= 0) {
        s_buzz.start(BUZZ_BAT3S_LOW_BEEPS, BUZZ_BAT3S_LOW_ON_MS, BUZZ_BAT3S_LOW_OFF_MS, nowMs);
        s_next3sBuzzMs = nowMs + BUZZ_BAT3S_LOW_REPEAT_MS;
    }
}

void battForce(BattLevel lvl, uint32_t nowMs) {
    (void)battForceSet(s_force, lvl, nowMs, BATT_FORCE_TTL_MS);
    buzzArbitrate(nowMs);              // coi doi ngay trong lan goi nay (khong cho vong loop ke tiep)
}

void battInit() {
    s_mon = BattMon{};
    s_buzz.stop();
    s_haveSample = false;
    s_haveEvt = false;
    s_buzzPin = false;
    s_force = BattForce{};
    s_nextWarnBuzzMs = 0;
    s_next3sBuzzMs = 0;
    s_buzzSrc = BuzzSrc::NONE;
    s_tof = TofBuzz{};
    s_tofRun = false;
    s_tofPaused = false;
    s_tofMm = -1;
    s_adcOk = powerVbatAvailable() && powerVbatInit();
}

// $EVT,<t_ms>,LOWBAT,<mV> / $EVT,<t_ms>,BATT_CRIT,<mV> - dung ban tin san co cua giao thuc (PLAN 3.4).
static void sendEvt(const char* code, int32_t mv) {
    char body[48];
    snprintf(body, sizeof(body), "EVT,%lu,%s,%ld", (unsigned long)millis(), code, (long)mv);
    linkSendBody(body);
}

void battPoll(uint32_t nowMs) {
    // 0. Ep muc het han (BATT_FORCE_TTL_MS) -> lan trong tai duoi day tu tra coi ve so do that.
    (void)battForceExpired(s_force, nowMs);

    // 1. Trong tai coi: CRIT > PI_LOST > WARN (+ nhip nhac lai 3 tieng WARN moi BUZZ_WARN_REPEAT_MS).
    buzzArbitrate(nowMs);

    // 2. Coi: chi so sanh moc thoi gian (khong chan). Ghi chan chi khi muc doi.
    const bool pinOn = s_buzz.tick(nowMs);
    const bool tofOn = tofBuzzTick(s_tof, s_tofRun, s_tofPaused, s_tofMm, nowMs);
    const bool on = buzzMix(s_buzz.busy(), pinOn, tofOn);
    if (on != s_buzzPin) {
        // Tat: khong cat ngang tieng buzzerBeep() dang keu (can va cham / NOFIX) - ioPoll() tu tat.
        if (on || !buzzerBeeping()) buzzerSet(on);
        s_buzzPin = on;
    }

    if (!s_adcOk) return;

    // 3. ADC: moi lan goi lay toi da BATT_ADC_BURST mau; true = vua du BATT_ADC_SAMPLES mau.
    VbatSample s;
    if (powerVbatPoll(nowMs, s)) {
        s_last = s;
        s_haveSample = true;
        // Ban 1.3.0 hang muc C: nguong lay tu vbatThr() (lenh `vbat thr`, luu NVS), khong con
        // la hang so bien dich. Env khong goi vbatThrInit() -> vbatThr() chinh la so cua config.h.
        BattOut o = battStep(s_mon, s.battMv, vbatThr());   // loc BATT_CONFIRM_N lan + tre tro
        buzzArbitrate(nowMs);                        // muc that vua doi -> trong tai nap mau keu moi
        if (o.enterCrit) {
            sendEvt("BATT_CRIT", s.battMv);
            s_nextEvtMs = nowMs + BATT_EVT_REPEAT_MS;
            s_haveEvt = true;
        } else if (o.enterWarn) {
            sendEvt("LOWBAT", s.battMv);
            s_nextEvtMs = nowMs + BATT_EVT_REPEAT_MS;
            s_haveEvt = true;
        } else if (o.recovered) {
            s_haveEvt = false;      // khong co ma $EVT cho "pin da hoi" trong giao thuc -> Pi doc $PWR
        } else if (s_haveEvt && (int32_t)(nowMs - s_nextEvtMs) >= 0) {
            sendEvt(s_mon.level == BattLevel::CRIT ? "BATT_CRIT" : "LOWBAT", s.battMv);
            s_nextEvtMs = nowMs + BATT_EVT_REPEAT_MS;
        }
    }
}

// ---------------------------------------------------------------- In dung chung (t02_io / t07_odom / t08_path)
// Lenh `vbat` khong tham so. Chi IN, KHONG doi phep do. Nhap diem hieu chuan: `vbat cal <mV>` (duoi).
void battPrintVbat() {
    if (!battAvailable()) { linkLog("vbat: ADC chua khoi tao duoc (battAvailable = 0)"); return; }
    const VbatSample* v = battLastSample();
    if (!v) {
        linkLog("vbat: dang lay mau (cua so %d mau, chu ky %lu ms) - thu lai sau", BATT_ADC_SAMPLES,
                (unsigned long)BATT_READ_PERIOD_MS);
        return;
    }
    linkLog("vbat raw %d (min %d max %d, sd %.1f LSB) | chan %ld mV | pin %ld mV | t %lu ms | muc that %s%s%s",
            v->raw, v->rawMin, v->rawMax, (double)v->rawSd, (long)v->pinMv, (long)v->battMv,
            (unsigned long)v->tMs, battLevelName(battLevel()), battBuzzing() ? " - COI DANG KEU" : "",
            battForceActive() ? " | DANG EP (xem `bt`)" : "");
    if (battForceActive())
        linkLog("vbat: DANG EP muc %s bang `bt` - coi/dung motor khong theo so do that (tu ve none sau %lu s)",
                battLevelName(battForceLevel()), (unsigned long)(BATT_FORCE_TTL_MS / 1000));
    // Ban 1.1.0: TACH 2 dong (ghep lai dai 178 ky tu -> truoc ban 1.1.0 bi BO HAN, khong in gi).
    linkLog("vbat nguong (pin 1S)%s: canh bao %d / nguy kich %d / tre tro %d mV; loc %d lan lien tiep",
            vbatThrOverridden() ? " [go tay]" : "", vbatThrLowMv(), vbatThrCritMv(), BATT_HYST_MV,
            BATT_CONFIRM_N);
    linkLog("vbat coi: BAT1S_LOW %d tieng %lu/%lu ms lap moi %lu s, BAT1S_CRIT lien tuc chu ky %lu ms",
            BUZZ_WARN_BEEPS,
            (unsigned long)BUZZ_WARN_ON_MS, (unsigned long)BUZZ_WARN_OFF_MS,
            (unsigned long)(BUZZ_WARN_REPEAT_MS / 1000),
            (unsigned long)(BUZZ_CRIT_ON_MS + BUZZ_CRIT_OFF_MS));
    powerVbatPrintCal();   // che do DANH DINH / 1 DIEM / 2 DIEM (so lieu nam o board_*.h)
    if (v->pinMv > 2900) linkLog("vbat: CANH BAO muc tai chan > 2,9 V - sat tran ADC, kiem cau chia R30/R31");
}

// Lenh `bt <none|low|crit>`: ep muc bao pin. Ep tac dong may trang thai coi VA safetyTick()
// (duong dung motor + navPause("BATT")); mV do duoc KHONG doi, KHONG co $EVT gia.
void battCmdBt(const char* arg, uint32_t nowMs) {
    BattLevel lvl;
    if (!arg) arg = "";
    if (strcmp(arg, "none") == 0) lvl = BattLevel::OK;
    else if (strcmp(arg, "low") == 0) lvl = BattLevel::WARN;
    else if (strcmp(arg, "crit") == 0) lvl = BattLevel::CRIT;
    else {
        linkLog("bt: cu phap `bt <none|low|crit>` (dang ep: %s)",
                battForceActive() ? battLevelName(battForceLevel()) : "none");
        return;
    }
    battForce(lvl, nowMs);
    if (lvl == BattLevel::OK)
        linkLog("bt none: THOI ep - coi tra ve theo so do that (muc that %s)", battLevelName(battLevel()));
    else if (lvl == BattLevel::WARN) {
        // Ban 1.1.0 (hang muc B): TACH 2 dong - ghep lai 164 ky tu, LUON bi cat (truoc do bi BO HAN).
        linkLog("bt low: EP muc canh bao pin 1S - coi %d tieng %lu/%lu ms, LAP moi %lu s, KHONG dung motor",
                BUZZ_WARN_BEEPS, (unsigned long)BUZZ_WARN_ON_MS, (unsigned long)BUZZ_WARN_OFF_MS,
                (unsigned long)(BUZZ_WARN_REPEAT_MS / 1000));
        linkLog("bt low: tu ve none sau %lu s; mV do duoc KHONG doi, khong co $EVT gia",
                (unsigned long)(BATT_FORCE_TTL_MS / 1000));
    } else {
        linkLog("bt crit: EP muc nguy kich pin 1S - coi chu ky %lu ms lien tuc VA DUNG MOTOR (BATT)",
                (unsigned long)(BUZZ_CRIT_ON_MS + BUZZ_CRIT_OFF_MS));
        linkLog("bt crit: tu ve none sau %lu s; mV do duoc KHONG doi, khong co $EVT gia",
                (unsigned long)(BATT_FORCE_TTL_MS / 1000));
    }
}

// ---------------------------------------------------------------- Lenh `vbat [cal <mV> | show | clr]`
// FINALFIX muc 2 (2026-11-28): nhap DIEM HIEU CHUAN tu dien ap do bang DONG HO tai cuc pin.
// Firmware lay raw cua CUA SO DO GAN NHAT (BATT_ADC_SAMPLES mau, chu ky BATT_READ_PERIOD_MS) tai thoi diem
// go lenh, ghep thanh 1 diem, kiem hang rao (vbatcal_core.h) roi LUU NVS -> giu sau khi khoi dong lai.
// QUY TRINH AN TOAN (bat buoc doc truoc khi cap ap ngoai): docs/VBAT_CAL.md.
static void vbatShow() {
    const BattCal& c = powerVbatCal();
    linkLog("vbat bang hieu chuan (%s, nguon %s): diem 1 raw %d = %d mV; diem 2 raw %d = %d mV",
            battCalModeName(c.mode()), powerVbatCalFromNvs() ? "NVS" : "board", c.raw1, c.mv1, c.raw2, c.mv2);
    const BattCal& b = powerVbatCalBoard();   // so trong board_*.h (file nay khong duoc doc board truc tiep)
    linkLog("vbat: bang cua board raw %d=%d mV / raw %d=%d mV; nhap tay %d..%d mV, 2 diem cach >= %d mV",
            b.raw1, b.mv1, b.raw2, b.mv2, VBAT_CAL_MV_MIN, VBAT_CAL_MV_MAX, VBAT_CAL_MIN_GAP_MV);
}

static void vbatCal(const char* arg) {
    if (!arg) {
        linkLog("dung: vbat cal <mV do bang DONG HO tai cuc pin, %d..%d> - xem quy trinh docs/VBAT_CAL.md",
                VBAT_CAL_MV_MIN, VBAT_CAL_MV_MAX);
        return;
    }
    long mv = strtol(arg, nullptr, 10);
    if (!vcalMvOk(mv)) {
        linkLog("vbat cal: %ld mV ngoai khoang %d..%d mV (pin 1S Li-ion) - KHONG doi gi", mv, VBAT_CAL_MV_MIN,
                VBAT_CAL_MV_MAX);
        return;
    }
    const VbatSample* v = battLastSample();
    if (!battAvailable() || !v) {
        linkLog("vbat cal: chua co cua so do ADC nao (ADC %s) - cho ~%lu ms roi go lai",
                battAvailable() ? "co" : "KHONG khoi tao duoc", (unsigned long)BATT_READ_PERIOD_MS);
        return;
    }
    BattCal c = powerVbatCal();
    VcalRes r = vcalAdd(c, v->raw, (int)mv);
    if (!vcalOk(r)) {
        const char* why = r == VcalRes::BAD_RAW ? "raw ngoai 1..4095 (kiem tiep xuc chan VP / cau chia)"
                        : r == VcalRes::NOT_MONO ? "raw va mV nguoc chieu nhau so voi diem da co "
                                                   "(kiem day do / cau chia) - bang KHONG doi"
                                                 : "gia tri khong hop le";
        linkLog("vbat cal: TU CHOI (%s): %s", vcalResName(r), why);
        vbatShow();
        return;
    }
    if (!powerVbatCalSet(c)) { linkLog("vbat cal: bang moi khong dung duoc - KHONG doi gi"); return; }
    if (nvsSaveVcal(c)) linkLog("vbat cal: %s raw %d <-> %ld mV - DA LUU NVS", vcalResName(r), v->raw, mv);
    else linkLog("vbat cal: %s raw %d <-> %ld mV - KHONG luu duoc NVS (chi RAM den khi reset)", vcalResName(r),
                 v->raw, mv);
    vbatShow();
}

// ---------------------------------------------------------------- Lenh `vbat thr [<low> <crit> | def]`
// Ban 1.3.0 hang muc C (nguoi dung duyet 2026-11-28). KHONG dinh gi den bang VBAT_CAL: `thr` doi
// NGUONG SO SANH, `cal` doi PHEP DO. Khong tham so -> chi IN. `def` -> ve so config.h + xoa NVS.
static void vbatThrPrint() {
    linkLog("vbat thr: canh bao %d / nguy kich %d mV (nguon %s; mac dinh %d / %d)", vbatThrLowMv(),
            vbatThrCritMv(), vbatThrOverridden() ? "go tay/NVS" : "config.h", BATT_WARN_MV, BATT_CRIT_MV);
    linkLog("vbat thr: hang rao %d..%d mV, crit < low, cach nhau >= %d mV; tre tro %d mV KHONG sua duoc",
            VBAT_THR_MIN_MV, VBAT_THR_MAX_MV, VBAT_THR_MIN_GAP_MV, BATT_HYST_MV);
}

static void vbatThrCmd(const char* a1, const char* a2) {
    if (!a1) { vbatThrPrint(); return; }
    if (strcmp(a1, "def") == 0) {
        vbatThrReset();
        if (nvsClearVbatThr()) linkLog("vbat thr def: da XOA trong NVS - ve nguong cua config.h");
        else linkLog("vbat thr def: ve nguong config.h trong RAM, nhung KHONG xoa duoc NVS");
        vbatThrPrint();
        return;
    }
    if (!a2) { linkLog("dung: vbat thr <low_mV> <crit_mV> | vbat thr def | vbat thr"); return; }
    char* e1 = nullptr;
    char* e2 = nullptr;
    long low = strtol(a1, &e1, 10);
    long crit = strtol(a2, &e2, 10);
    if (!*a1 || (e1 && *e1) || !*a2 || (e2 && *e2) || !battThrOk(low, crit)) {
        linkLog("vbat thr: `%s %s` khong hop le - KHONG doi gi", a1, a2);
        vbatThrPrint();
        return;
    }
    if (!vbatThrSet((int)low, (int)crit)) { linkLog("vbat thr: khong dat duoc - KHONG doi gi"); return; }
    if (nvsSaveVbatThr((int)low, (int)crit))
        linkLog("vbat thr: canh bao %ld / nguy kich %ld mV - DA LUU NVS", low, crit);
    else
        linkLog("vbat thr: canh bao %ld / nguy kich %ld mV - KHONG luu duoc NVS (chi RAM)", low, crit);
    // Muc dang chot KHONG bi xoa o day: battStep() se tu danh gia lai theo nguong moi sau
    // BATT_CONFIRM_N lan doc ADC (~1 s) - khong co buoc nhay muc tuc thi.
    vbatThrPrint();
}

// arg = nullptr -> in nhu cu (battPrintVbat). Cac env thu goi ham nay cho lenh `vbat`.
void battCmdVbat(const char* arg, const char* arg2, const char* arg3) {
    if (!arg) { battPrintVbat(); return; }
    if (strcmp(arg, "show") == 0) { vbatShow(); return; }
    if (strcmp(arg, "cal") == 0) { vbatCal(arg2); return; }
    if (strcmp(arg, "thr") == 0) { vbatThrCmd(arg2, arg3); return; }
    if (strcmp(arg, "clr") == 0) {
        powerVbatCalReset();
        if (nvsClearVcal()) linkLog("vbat clr: da XOA bang trong NVS - ve bang VBAT_CAL_* cua board_new.h");
        else linkLog("vbat clr: ve bang cua board trong RAM, nhung KHONG xoa duoc NVS (reset se nap lai)");
        vbatShow();
        return;
    }
    linkLog("vbat: `vbat` | `vbat cal <mV>` | `vbat show` | `vbat clr` | `vbat thr [<low> <crit>|def]`");
}
