// motbatt_core.h - LOI canh bao PIN 3S (nhanh motor, do bang INA219).
// Them 2026-11-24 ban 5.23 (PHA B) - nguoi dung duyet sau khi doc so do PHA A (data/2026-11-24/README.md).
// THUAN C++ (khong Arduino, khong board) -> test tren PC (test/test_motbatt). Don vi: mV, ms.
//
// KHONG sua batt_core.h: lo 1S (BattMon / BuzzSeq / BattForce) giu NGUYEN VAN de test_batt khong phai
// doi theo. File nay chi lo pin 3S; mau keu van do BuzzSeq cua batt_core.h phat, trong tai o battery.cpp.
//
// BA dac diem phan biet voi lo 1S:
//   1. TRUNG VI BAT3S_MEDIAN_N mau (khong phai "N lan doc lien tiep"): 1-2 mau nhieu bi loai han.
//   2. Muc LOW CHI xet khi xe DUNG YEN LIEN TUC >= BAT3S_IDLE_MS (ca 2 |PWM| < BAT3S_IDLE_PWM_PCT).
//      Luc dung yen dong chi ~26 mA nen ap = ap ho tai -> KHONG THE bao gia vi sut khi tang toc.
//   3. Muc CRIT xet MOI LUC nhung phai duoi nguong LIEN TUC > BAT3S_CRIT_HOLD_MS. So do PHA A:
//      pha sut >= 500 mV dai nhat 3,0 s -> 5 s cho bien +67 %.
//
// MAT SO DO (INA219 mat ket noi): haveReading = false -> muc ve OK va bao `recovered` DUNG MOT LAN
// (coi im). TUYET DOI khong duoc coi "khong doc duoc" la "pin kiet" - do la quy tac cung cua PHA A.
#pragma once
#include <stdint.h>
#include "config.h"

// Ten muc giua la WARN chu khong phai LOW: `LOW` la MACRO cua Arduino (= 0) nen khong dung lam ten
// hang so lap duoc. Muc WARN nay CHINH LA muc "BAT3S_LOW" trong bang coi / ma $EVT / co err_hex
// (bat3sLevelName() in ra "LOW" cho khop voi nhung ten do).
enum class Bat3sLevel : uint8_t { OK, WARN, CRIT };

inline const char* bat3sLevelName(Bat3sLevel l) {
    switch (l) {
        case Bat3sLevel::OK:   return "OK";
        case Bat3sLevel::WARN: return "LOW";
        case Bat3sLevel::CRIT: return "CRIT";
    }
    return "?";
}

struct Bat3sMon {
    Bat3sLevel level = Bat3sLevel::OK;
    int32_t win[BAT3S_MEDIAN_N] = {0};   // cua so trung vi (vong)
    int nWin = 0;                        // so mau da co (toi da BAT3S_MEDIAN_N)
    int iWin = 0;                        // vi tri ghi ke tiep
    bool haveMed = false;                // da du BAT3S_MEDIAN_N mau chua
    int32_t med = 0;                     // trung vi gan nhat (chi co nghia khi haveMed)
    bool belowCrit = false;              // trung vi dang <= BAT3S_CRIT_MV
    uint32_t belowCritSinceMs = 0;       // moc bat dau chuoi duoi nguong CRIT
    bool moving = true;                  // lan quan sat PWM gan nhat: dang chay? (mac dinh: chua biet -> coi la chay)
    uint32_t stillSinceMs = 0;           // moc bat dau chuoi DUNG YEN
    bool haveStill = false;              // da tung quan sat trang thai dung yen chua
};

struct Bat3sOut {
    Bat3sLevel level = Bat3sLevel::OK;
    bool enterLow = false;    // vua vao muc LOW  -> 3 tieng, lap moi BUZZ_BAT3S_LOW_REPEAT_MS
    bool enterCrit = false;   // vua vao muc CRIT -> keu lien tuc + DUNG XE
    bool recovered = false;   // ve OK (hoi phuc, hoac mat so do) -> im coi
    bool changed() const { return enterLow || enterCrit || recovered; }
};

// ---------------------------------------------------------------- quan sat PWM (goi MOI vong loop)
// pctL / pctR = % dang dat ra driver (-100..100). Dung yen = CA HAI |pct| < BAT3S_IDLE_PWM_PCT.
// Tach khoi bat3sStep() vi so do INA219 chi co 5 Hz: neu cho den luc co so do moi xet PWM thi mot cu
// nhuc nhich ngan giua 2 lan doc se bi bo qua va xe van bi coi la "dung yen".
inline void bat3sMoveTick(Bat3sMon& s, float pctL, float pctR, uint32_t nowMs) {
    const float aL = pctL < 0 ? -pctL : pctL;
    const float aR = pctR < 0 ? -pctR : pctR;
    const bool moving = (aL >= BAT3S_IDLE_PWM_PCT) || (aR >= BAT3S_IDLE_PWM_PCT);
    if (moving) {
        s.moving = true;
        s.haveStill = false;
    } else if (!s.haveStill) {
        s.moving = false;
        s.haveStill = true;
        s.stillSinceMs = nowMs;
    } else {
        s.moving = false;
    }
}

// Xe da dung yen DU LAU de tin so do la ap ho tai chua?
inline bool bat3sIdleOk(const Bat3sMon& s, uint32_t nowMs) {
    return s.haveStill && !s.moving && (uint32_t)(nowMs - s.stillSinceMs) >= BAT3S_IDLE_MS;
}

// ---------------------------------------------------------------- trung vi (khong cap phat, khong sort thu vien)
inline int32_t bat3sMedianOf(const int32_t* v, int n) {
    int32_t a[BAT3S_MEDIAN_N];
    for (int k = 0; k < n; k++) a[k] = v[k];
    for (int i = 1; i < n; i++) {                    // chen truc tiep: n <= 5
        int32_t x = a[i];
        int j = i - 1;
        while (j >= 0 && a[j] > x) { a[j + 1] = a[j]; j--; }
        a[j + 1] = x;
    }
    return a[n / 2];
}

// ---------------------------------------------------------------- may trang thai
// Goi MOI LAN co so do INA219 moi (5 Hz), VA moi vong loop khi KHONG co so do (haveReading = false).
// Khong cap phat, khong chan; chi so sanh moc thoi gian bang hieu khong dau -> dung ca khi millis() tran.
inline Bat3sOut bat3sStep(Bat3sMon& s, bool haveReading, int32_t mv, uint32_t nowMs) {
    Bat3sOut o;

    // --- MAT SO DO: khong ket luan gi ve pin. Xoa cua so + moc, ve OK (im coi).
    if (!haveReading) {
        s.nWin = 0;
        s.iWin = 0;
        s.haveMed = false;
        s.belowCrit = false;
        if (s.level != Bat3sLevel::OK) {
            s.level = Bat3sLevel::OK;
            o.recovered = true;
        }
        o.level = s.level;
        return o;
    }

    // --- cua so trung vi
    s.win[s.iWin] = mv;
    s.iWin = (s.iWin + 1) % BAT3S_MEDIAN_N;
    if (s.nWin < BAT3S_MEDIAN_N) s.nWin++;
    s.haveMed = (s.nWin >= BAT3S_MEDIAN_N);
    if (!s.haveMed) { o.level = s.level; return o; }   // chua du mau -> chua ket luan
    s.med = bat3sMedianOf(s.win, s.nWin);

    // --- dem thoi gian LIEN TUC duoi nguong CRIT (xet ca khi dang chay)
    if (s.med <= BAT3S_CRIT_MV) {
        if (!s.belowCrit) { s.belowCrit = true; s.belowCritSinceMs = nowMs; }
    } else {
        s.belowCrit = false;
    }
    const bool critHeld = s.belowCrit && (uint32_t)(nowMs - s.belowCritSinceMs) > BAT3S_CRIT_HOLD_MS;
    const bool idleOk = bat3sIdleOk(s, nowMs);

    switch (s.level) {
        case Bat3sLevel::OK:
            if (critHeld) { s.level = Bat3sLevel::CRIT; o.enterCrit = true; }
            else if (idleOk && s.med <= BAT3S_LOW_MV) { s.level = Bat3sLevel::WARN; o.enterLow = true; }
            break;
        case Bat3sLevel::WARN:
            if (critHeld) { s.level = Bat3sLevel::CRIT; o.enterCrit = true; }
            // Ra khoi LOW cung chi xet khi DUNG YEN: khi dang chay ap luon thap hon ap ho tai nen
            // so do khong du tin de tuyen bo "pin da hoi".
            else if (idleOk && s.med >= BAT3S_LOW_MV + BAT3S_HYST_MV) {
                s.level = Bat3sLevel::OK;
                o.recovered = true;
            }
            break;
        case Bat3sLevel::CRIT:
            // Ra khoi CRIT khi hoi >= CRIT + tre tro. Khong doi "dung yen": CRIT da dung xe nen
            // xe se dung yen ngay sau do; cho them dieu kien nua chi lam coi keu lau vo ich.
            if (s.med >= BAT3S_CRIT_MV + BAT3S_HYST_MV) {
                s.belowCrit = false;
                if (s.med <= BAT3S_LOW_MV) {
                    s.level = Bat3sLevel::WARN;      // van yeu -> xuong thang muc LOW (khong qua OK)
                    o.enterLow = true;
                } else {
                    s.level = Bat3sLevel::OK;
                    o.recovered = true;
                }
            }
            break;
    }
    o.level = s.level;
    return o;
}

// ---------------------------------------------------------------- ep muc (chi de THU coi: lenh `mbt`)
// Giong BattForce cua pin 1S: ep CHI tac dong may trang thai coi va duong dung xe, KHONG sua so do
// mV, KHONG sinh $EVT gia. Tu het han sau ttlMs de khong de coi keu mai.
struct Bat3sForce {
    bool on = false;
    Bat3sLevel level = Bat3sLevel::OK;
    bool timed = false;
    uint32_t endMs = 0;
};

// lvl = OK -> huy ep. ttlMs = 0 -> khong tu het han.
inline Bat3sOut bat3sForceSet(Bat3sForce& f, Bat3sLevel lvl, uint32_t nowMs, uint32_t ttlMs) {
    Bat3sOut o;
    if (lvl == Bat3sLevel::OK) {
        o.recovered = f.on;
        f.on = false;
        f.timed = false;
        f.level = Bat3sLevel::OK;
        o.level = Bat3sLevel::OK;
        return o;
    }
    f.on = true;
    f.level = lvl;
    f.timed = (ttlMs != 0);
    f.endMs = nowMs + ttlMs;
    o.level = lvl;
    if (lvl == Bat3sLevel::CRIT) o.enterCrit = true;
    else o.enterLow = true;
    return o;
}

// Goi moi vong loop. true DUNG MOT LAN khi vua het han -> nguoi goi tra coi ve theo so do that.
inline bool bat3sForceExpired(Bat3sForce& f, uint32_t nowMs) {
    if (!f.on || !f.timed) return false;
    if ((int32_t)(nowMs - f.endMs) < 0) return false;
    f.on = false;
    f.timed = false;
    f.level = Bat3sLevel::OK;
    return true;
}
