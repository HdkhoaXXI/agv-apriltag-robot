// motbatt.cpp - ghep lo motbatt_core.h (pin 3S) voi INA219 (power.cpp), % PWM (speed_ctrl.cpp)
// va UART (uart_link.cpp). Them 2026-11-24 ban 5.23 (PHA B) - nguoi dung duyet theo so do PHA A.
//
// KHONG goi buzzerSet(): battery.cpp van la TRONG TAI COI duy nhat, o day chi cung cap mot3sEffLevel().
// KHONG dung xe truc tiep: safety.cpp doc mot3sEffLevel() == CRIT -> safetyStopNow() / why = "BAT3S".
//
// NHIP: INA219 doc 5 Hz (POWER_READ_PERIOD_MS 200 ms) nen may trang thai chi chay khi co SO DO MOI
// (nhan ra bang moc tMs cua PowerSample doi). Rieng viec quan sat % PWM thi chay MOI VONG LOOP, vi
// mot cu nhuc nhich ngan giua 2 lan doc INA219 van phai lam mat trang thai "dung yen".
// MAT INA219 -> bat3sStep(haveReading = false): muc ve OK, coi im, KHONG coi la pin kiet.
#include <Arduino.h>
#include <stdio.h>
#include <string.h>

#include "config.h"
#include "motbatt.h"
#include "power.h"
#include "speed_ctrl.h"
#include "uart_link.h"

static Bat3sMon s_mon;
static Bat3sForce s_force;
static uint32_t s_lastSampleMs = 0;   // tMs cua so do INA219 da xu ly gan nhat
static bool s_haveSeen = false;
static uint32_t s_nextEvtMs = 0;
static bool s_haveEvt = false;

bool mot3sAvailable() { return powerAvailable(); }
Bat3sLevel mot3sLevel() { return s_mon.level; }
bool mot3sForceActive() { return s_force.on; }
Bat3sLevel mot3sForceLevel() { return s_force.on ? s_force.level : Bat3sLevel::OK; }
bool mot3sHaveReading() { return s_mon.haveMed; }
int32_t mot3sMilliVolt() { return s_mon.haveMed ? s_mon.med : -1; }

// Muc CO HIEU LUC: ep `mbt low|crit` de len tren so do that (giong battEffLevel() cua pin 1S).
Bat3sLevel mot3sEffLevel() {
    if (!mot3sAvailable()) return Bat3sLevel::OK;
    return s_force.on ? s_force.level : s_mon.level;
}

void mot3sInit() {
    s_mon = Bat3sMon{};
    s_force = Bat3sForce{};
    s_lastSampleMs = 0;
    s_haveSeen = false;
    s_nextEvtMs = 0;
    s_haveEvt = false;
}

// $EVT,<t_ms>,BAT3S_LOW,<mV> / $EVT,<t_ms>,BAT3S_CRIT,<mV> (2 ma MOI cua ban 5.23).
static void sendEvt3s(const char* code, int32_t mv, uint32_t nowMs) {
    char body[48];
    snprintf(body, sizeof(body), "EVT,%lu,%s,%ld", (unsigned long)nowMs, code, (long)mv);
    linkSendBody(body);
}

void mot3sPoll(uint32_t nowMs) {
    if (!mot3sAvailable()) return;

    // 0. Ep muc het han -> tra ve so do that.
    (void)bat3sForceExpired(s_force, nowMs);

    // 1. Quan sat % PWM MOI VONG LOOP (khong doi so do INA219).
    bat3sMoveTick(s_mon, speedCtrlPctL(), speedCtrlPctR(), nowMs);

    // 2. May trang thai: chi chay khi co SO DO MOI; mat ket noi thi chay voi haveReading = false.
    Bat3sOut o;
    const PowerSample* p = powerLastSample();
    if (!powerPresent() || p == nullptr) {
        o = bat3sStep(s_mon, false, 0, nowMs);              // KHONG co so do -> khong ket luan gi
    } else if (!s_haveSeen || p->tMs != s_lastSampleMs) {
        s_lastSampleMs = p->tMs;
        s_haveSeen = true;
        o = bat3sStep(s_mon, true, p->busMv, nowMs);
    } else {
        return;                                              // chua co so do moi -> khong co gi de bao
    }

    // 3. $EVT (nhac lai moi BATT_EVT_REPEAT_MS khi con yeu - giong pin 1S).
    const int32_t mv = s_mon.haveMed ? s_mon.med : 0;
    if (o.enterCrit) {
        sendEvt3s("BAT3S_CRIT", mv, nowMs);
        s_nextEvtMs = nowMs + BATT_EVT_REPEAT_MS;
        s_haveEvt = true;
    } else if (o.enterLow) {
        sendEvt3s("BAT3S_LOW", mv, nowMs);
        s_nextEvtMs = nowMs + BATT_EVT_REPEAT_MS;
        s_haveEvt = true;
    } else if (o.recovered) {
        s_haveEvt = false;      // khong co ma $EVT "pin da hoi" -> Pi doc truong thu 5 cua $PWR
    } else if (s_haveEvt && (int32_t)(nowMs - s_nextEvtMs) >= 0) {
        sendEvt3s(s_mon.level == Bat3sLevel::CRIT ? "BAT3S_CRIT" : "BAT3S_LOW", mv, nowMs);
        s_nextEvtMs = nowMs + BATT_EVT_REPEAT_MS;
    }
}

// ---------------------------------------------------------------- lenh go tay
void mot3sPrintInfo(uint32_t nowMs) {
    if (!mot3sAvailable()) {
        linkLog("mbt: bo khong co INA219 (HAS_INA219 = 0) - khong theo doi duoc pin 3S");
        return;
    }
    if (!s_mon.haveMed) {
        linkLog("mbt: CHUA du %d mau trung vi (%s) - chua ket luan muc 3S nao", BAT3S_MEDIAN_N,
                powerPresent() ? "dang gom mau" : "INA219 MAT KET NOI -> khong LOW/CRIT, chi co ERR_INA");
    } else {
        // Ban 1.2.0 (hang muc C): TACH 2 dong. Ghep lai la 108 ky tu -> bi CAT ngay chu "CRIT" cuoi
        // ("... tren nguong CR~" tren xe ngay 2026-11-28).
        linkLog("mbt: muc that %s | trung vi %ld mV (%d mau) | xe %s%s", bat3sLevelName(s_mon.level),
                (long)s_mon.med, BAT3S_MEDIAN_N, s_mon.moving ? "DANG CHAY" : "dung yen",
                (!s_mon.moving && s_mon.haveStill)
                    ? (bat3sIdleOk(s_mon, nowMs) ? " (du lau -> xet duoc muc LOW)" : " (chua du 2 s)") : "");
        linkLog("mbt: %s", s_mon.belowCrit ? "DANG duoi nguong CRIT" : "tren nguong CRIT");
    }
    // Ban 1.1.0: TACH 2 dong (ghep lai dai 198 ky tu -> truoc ban 1.1.0 bi BO HAN, khong in gi).
    linkLog("mbt nguong: LOW %d mV (CHI khi dung yen >= %lu ms) / CRIT %d mV (giu > %lu ms)",
            BAT3S_LOW_MV, (unsigned long)BAT3S_IDLE_MS, BAT3S_CRIT_MV,
            (unsigned long)BAT3S_CRIT_HOLD_MS);
    linkLog("mbt: tre tro %d mV; trung vi %d mau; coi LOW %dx%lu/%lu ms lap %lu s, CRIT %lu ms + DUNG XE",
            BAT3S_HYST_MV, BAT3S_MEDIAN_N,
            BUZZ_BAT3S_LOW_BEEPS, (unsigned long)BUZZ_BAT3S_LOW_ON_MS, (unsigned long)BUZZ_BAT3S_LOW_OFF_MS,
            (unsigned long)(BUZZ_BAT3S_LOW_REPEAT_MS / 1000),
            (unsigned long)(BUZZ_BAT3S_CRIT_ON_MS + BUZZ_BAT3S_CRIT_OFF_MS));
    if (s_force.on)
        linkLog("mbt: DANG EP muc %s - coi va duong dung xe khong theo so do that (tu ve none sau %lu s)",
                bat3sLevelName(s_force.level), (unsigned long)(BATT_FORCE_TTL_MS / 1000));
}

// Lenh `mbt <none|low|crit>`: ep muc pin 3S. Ep tac dong may trang thai coi VA safetyTick()
// (duong dung xe + navPause("BAT3S")); mV do duoc KHONG doi, KHONG co $EVT gia.
void mot3sCmdMbt(const char* arg, uint32_t nowMs) {
    if (!arg || !arg[0]) { mot3sPrintInfo(nowMs); return; }
    Bat3sLevel lvl;
    if (strcmp(arg, "none") == 0) lvl = Bat3sLevel::OK;
    else if (strcmp(arg, "low") == 0) lvl = Bat3sLevel::WARN;
    else if (strcmp(arg, "crit") == 0) lvl = Bat3sLevel::CRIT;
    else {
        linkLog("mbt: cu phap `mbt` (xem) | `mbt <none|low|crit>` (dang ep: %s)",
                s_force.on ? bat3sLevelName(s_force.level) : "none");
        return;
    }
    if (!mot3sAvailable()) { linkLog("mbt: bo khong co INA219 - ep khong co tac dung"); return; }
    (void)bat3sForceSet(s_force, lvl, nowMs, BATT_FORCE_TTL_MS);
    if (lvl == Bat3sLevel::OK)
        linkLog("mbt none: THOI ep - coi tra ve theo so do that (muc that %s)", bat3sLevelName(s_mon.level));
    else if (lvl == Bat3sLevel::WARN) {
        // Ban 1.1.0 (hang muc B): TACH 2 dong - ghep lai 141 ky tu, LUON bi cat.
        linkLog("mbt low: EP muc canh bao pin 3S - coi %d tieng %lu/%lu ms, LAP moi %lu s, KHONG dung xe",
                BUZZ_BAT3S_LOW_BEEPS, (unsigned long)BUZZ_BAT3S_LOW_ON_MS,
                (unsigned long)BUZZ_BAT3S_LOW_OFF_MS, (unsigned long)(BUZZ_BAT3S_LOW_REPEAT_MS / 1000));
        linkLog("mbt low: tu ve none sau %lu s; mV do duoc KHONG doi, khong co $EVT gia",
                (unsigned long)(BATT_FORCE_TTL_MS / 1000));
    } else {
        linkLog("mbt crit: EP muc nguy kich pin 3S - coi chu ky %lu ms lien tuc VA DUNG XE (BAT3S)",
                (unsigned long)(BUZZ_BAT3S_CRIT_ON_MS + BUZZ_BAT3S_CRIT_OFF_MS));
        linkLog("mbt crit: tu ve none sau %lu s; mV do duoc KHONG doi, khong co $EVT gia",
                (unsigned long)(BATT_FORCE_TTL_MS / 1000));
    }
}
