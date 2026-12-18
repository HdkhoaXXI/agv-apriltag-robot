// batt_core.h - LOI theo doi ap pin + mau keu coi (pin 1S Li-ion xe moi, nguoi dung chot 2026-11-18).
// THUAN C++ (khong Arduino, khong board) -> test tren PC (test/test_batt). Don vi: mV, ms.
//
// Hai may trang thai, CA HAI deu KHONG CHAN (khong delay, khong vong lap cho):
//   1. BuzzSeq  - phat mau keu bang moc thoi gian millis(): goi tick(now) moi vong loop, tra ve muc chan coi.
//   2. BattMon  - loc nhieu + tre tro: moi lan doc ADC goi battStep(); chi doi muc khi
//                 BATT_CONFIRM_N lan doc LIEN TIEP cung phia nguong (chong bao gia khi motor keo dong lon
//                 lam ap tut vai tram ms), va chi bao lai sau khi ap hoi len nguong + BATT_HYST_MV.
//
// Muc va mau keu (nguoi dung chot 2026-11-18):
//   <= BATT_WARN_MV (3500 mV): FILE NAY phat 3 tieng (CAO 200 ms / THAP 500 ms) DUNG MOT LAN,
//      chi tai thoi diem vua vao muc (o.enterWarn).
//      HANH VI FIRMWARE THAT: chuoi 3 tieng do LAP LAI moi BUZZ_WARN_REPEAT_MS (30 s) cho den khi
//      het muc WARN - moc lap nam o battery.cpp (s_warnBuzzRepeat), KHONG o day. Them 2026-11-21
//      (nguoi dung duyet) sau khi Pi sap luc 21/11 22:33 ma khong ai nghe bao pin. Core giu nguyen
//      van de test_batt khong doi; doc hanh vi day du o dau battery.cpp / battery.h.
//   <= BATT_CRIT_MV (3300 mV, doi tu 3400 ngay 2026-11-19): keu LIEN TUC chu ky 1 s (CAO 500 ms / THAP 500 ms) cho den khi ap hoi phuc.
//   Hoi phuc = >= nguong + BATT_HYST_MV (100 mV), cung phai du BATT_CONFIRM_N lan doc lien tiep.
//
// BAN 1.3.0, HANG MUC C (nguoi dung duyet 2026-11-28): nguong KHONG con la hang so bien dich. battStep()
// nhan them BattThr; mac dinh cua BattThr = BATT_WARN_MV / BATT_CRIT_MV / BATT_HYST_MV cua config.h nen
// moi cho goi cu (va moi bai test cu) giu NGUYEN hanh vi. Gia tri dang dung luc chay nam o vbatthr.h
// (lenh `vbat thr <low> <crit>`, luu NVS). Mac dinh WARN doi 3500 -> 3400 mV cung ngay.
#pragma once
#include <math.h>
#include <stdint.h>
#include "config.h"

enum class BattLevel : uint8_t { OK, WARN, CRIT };

inline const char* battLevelName(BattLevel l) {
    switch (l) {
        case BattLevel::OK:   return "OK";
        case BattLevel::WARN: return "WARN";
        case BattLevel::CRIT: return "CRIT";
    }
    return "?";
}

// ---------------------------------------------------------------- quy doi ADC -> mV
// Muc tai chan ADC (mV) -> ap pin (mV) bang he so cau chia ap (board_*.h: VBAT_GAIN).
inline int32_t battPinMvToBattMv(int32_t pinMv, float gain) {
    return (int32_t)lroundf((float)pinMv * gain);
}

// Hieu chuan raw <-> ap pin THUC (do bang dong ho). Dien so vao board_new.h:
// VBAT_CAL_RAW1/MV1 (diem 1) va VBAT_CAL_RAW2/MV2 (diem 2). Ba che do (nguoi dung chot 2026-11-18):
//   DANH DINH : ca 4 so = 0 (hoac diem 1 thieu) -> dung he so cau chia VBAT_GAIN nhu truoc.
//   1 DIEM    : chi diem 1 co so, diem 2 = 0 -> ti le qua goc: mV_pin = raw x MV1 / RAW1.
//   2 DIEM    : du 2 diem (RAW2 > RAW1 va MV2 > MV1) -> noi suy tuyen tinh qua 2 diem.
// Diem 2 CO so nhung sai thu tu (RAW2 <= RAW1 hoac MV2 <= MV1) -> BO CA BANG, ve DANH DINH (so nghi sai).
enum class BattCalMode : uint8_t { NOMINAL, ONE_POINT, TWO_POINT };

inline const char* battCalModeName(BattCalMode m) {
    switch (m) {
        case BattCalMode::NOMINAL:   return "DANH DINH";
        case BattCalMode::ONE_POINT: return "1 DIEM";
        case BattCalMode::TWO_POINT: return "2 DIEM";
    }
    return "?";
}

struct BattCal {
    int raw1 = 0, mv1 = 0;
    int raw2 = 0, mv2 = 0;
    // Co ham tao tuong minh: Arduino-ESP32 bien dich o gnu++11, kieu co so khoi tao mac dinh
    // KHONG con la aggregate -> khong dung duoc BattCal{...} (loi bien dich tren ESP32).
    constexpr BattCal() {}
    constexpr BattCal(int r1, int m1, int r2, int m2) : raw1(r1), mv1(m1), raw2(r2), mv2(m2) {}

    BattCalMode mode() const {
        if (raw1 <= 0 || mv1 <= 0) return BattCalMode::NOMINAL;          // thieu diem 1 -> danh dinh
        if (raw2 == 0 && mv2 == 0) return BattCalMode::ONE_POINT;        // chi co diem 1
        if (raw2 > raw1 && mv2 > mv1) return BattCalMode::TWO_POINT;
        return BattCalMode::NOMINAL;                                     // diem 2 sai thu tu -> bo bang
    }
    // true = co bang hieu chuan dung duoc (khong phai he so danh dinh).
    bool valid() const { return mode() != BattCalMode::NOMINAL; }

    // raw ADC -> mV tai cuc pin. An toan voi raw <= 0 va khong bao gio chia 0.
    int32_t toMv(int raw) const {
        switch (mode()) {
            case BattCalMode::TWO_POINT: {
                float k = (float)(mv2 - mv1) / (float)(raw2 - raw1);     // raw2 > raw1 -> khong chia 0
                return (int32_t)lroundf((float)mv1 + k * (float)(raw - raw1));
            }
            case BattCalMode::ONE_POINT: {
                if (raw <= 0) return 0;                                  // raw 0 / am -> 0 mV
                return (int32_t)lroundf((float)raw * (float)mv1 / (float)raw1);   // raw1 > 0
            }
            default:
                return 0;                                                // nguoi goi phai dung VBAT_GAIN
        }
    }
};

// ---------------------------------------------------------------- nguong bao pin (sua duoc luc chay)
// Ba so quyet dinh muc bao pin 1S. Mac dinh = hang so config.h -> BattThr() la "y nhu truoc ban 1.3.0".
// hystMv KHONG sua duoc bang lenh (nguoi dung chot: giu 100 mV) nhung de o day cho battStep() mot cho
// duy nhat doc nguong, khong con hang so bien dich rai rac.
struct BattThr {
    int warnMv = BATT_WARN_MV;
    int critMv = BATT_CRIT_MV;
    int hystMv = BATT_HYST_MV;
    // Ham tao tuong minh: gnu++11 coi kieu co khoi tao mac dinh la KHONG aggregate (nhu BattCal).
    constexpr BattThr() {}
    constexpr BattThr(int low, int crit) : warnMv(low), critMv(crit), hystMv(BATT_HYST_MV) {}
    constexpr BattThr(int low, int crit, int hyst) : warnMv(low), critMv(crit), hystMv(hyst) {}
};

// Hang rao cua lenh `vbat thr <low> <crit>`: VBAT_THR_MIN_MV <= crit < low <= VBAT_THR_MAX_MV va
// low - crit >= VBAT_THR_MIN_GAP_MV. Dung `long` de so go tay qua lon khong tran int.
inline bool battThrOk(long low, long crit) {
    if (crit < VBAT_THR_MIN_MV || low > VBAT_THR_MAX_MV) return false;
    if (crit >= low) return false;
    return (low - crit) >= VBAT_THR_MIN_GAP_MV;
}

// ---------------------------------------------------------------- may trang thai coi (khong chan)
// start() dat moc thoi gian; tick(now) chi so sanh moc -> khong bao gio chan vong dieu khien.
// beeps = so tieng (BUZZ_INFINITE = keu mai cho den stop()).
class BuzzSeq {
public:
    static constexpr int INFINITE = -1;

    void stop() { active_ = false; on_ = false; left_ = 0; }

    void start(int beeps, uint32_t onMs, uint32_t offMs, uint32_t nowMs) {
        if (beeps == 0 || onMs == 0) { stop(); return; }
        onMs_ = onMs;
        offMs_ = offMs;
        left_ = (beeps == INFINITE) ? INFINITE : beeps - 1;
        on_ = true;
        active_ = true;
        phaseEnd_ = nowMs + onMs;
    }

    // Goi moi vong loop. Tra ve muc can ghi ra chan coi (true = CAO = keu).
    bool tick(uint32_t nowMs) {
        if (!active_) return false;
        // for (khong while): chan hau neu bi goi tre nhieu chu ky.
        for (int guard = 0; guard < 64; guard++) {
            if ((int32_t)(nowMs - phaseEnd_) < 0) break;
            if (on_) {                                  // het pha CAO -> sang pha THAP
                on_ = false;
                phaseEnd_ += offMs_;
            } else if (left_ != 0) {                    // het pha THAP, con tieng -> CAO tiep
                if (left_ > 0) left_--;
                on_ = true;
                phaseEnd_ += onMs_;
            } else {                                    // het tieng cuoi -> dung (khong lap lai)
                stop();
                return false;
            }
        }
        return on_;
    }

    bool busy() const { return active_; }
    bool on() const { return on_; }
    int left() const { return left_; }

private:
    bool active_ = false;
    bool on_ = false;
    int left_ = 0;            // so tieng CON LAI sau pha hien tai; INFINITE = keu mai
    uint32_t onMs_ = 0, offMs_ = 0;
    uint32_t phaseEnd_ = 0;
};

// ---------------------------------------------------------------- loc + tre tro
struct BattMon {
    BattLevel level = BattLevel::OK;
    int nBelowWarn = 0;    // so lan doc lien tiep <= BATT_WARN_MV
    int nBelowCrit = 0;    // ... <= BATT_CRIT_MV
    int nAboveWarnClr = 0; // ... >= BATT_WARN_MV + BATT_HYST_MV
    int nAboveCritClr = 0; // ... >= BATT_CRIT_MV + BATT_HYST_MV
    int32_t mv = 0;        // lan doc gan nhat
    bool haveMv = false;
};

struct BattOut {
    BattLevel level = BattLevel::OK;
    bool enterWarn = false;   // vua vao muc canh bao -> phat 3 tieng (battery.cpp lo viec lap moi 30 s)
    bool enterCrit = false;   // vua vao muc nguy kich -> keu lien tuc
    bool recovered = false;   // ap da hoi phuc tren nguong canh bao + tre tro -> im coi
    bool changed() const { return enterWarn || enterCrit || recovered; }
};

inline void battBump(int& n, bool cond) {
    if (cond) { if (n < BATT_CONFIRM_N) n++; } else n = 0;
}

// Goi MOI LAN doc xong 1 gia tri ap pin (mv). Chi doi muc khi du BATT_CONFIRM_N lan lien tiep.
// `t` = nguong dang dung (mac dinh = so cua config.h -> giong het truoc ban 1.3.0).
inline BattOut battStep(BattMon& s, int32_t mv, const BattThr& t = BattThr()) {
    BattOut o;
    s.mv = mv;
    s.haveMv = true;
    battBump(s.nBelowWarn, mv <= t.warnMv);
    battBump(s.nBelowCrit, mv <= t.critMv);
    battBump(s.nAboveWarnClr, mv >= t.warnMv + t.hystMv);
    battBump(s.nAboveCritClr, mv >= t.critMv + t.hystMv);

    switch (s.level) {
        case BattLevel::OK:
            if (s.nBelowCrit >= BATT_CONFIRM_N) { s.level = BattLevel::CRIT; o.enterCrit = true; }
            else if (s.nBelowWarn >= BATT_CONFIRM_N) { s.level = BattLevel::WARN; o.enterWarn = true; }
            break;
        case BattLevel::WARN:
            if (s.nBelowCrit >= BATT_CONFIRM_N) { s.level = BattLevel::CRIT; o.enterCrit = true; }
            else if (s.nAboveWarnClr >= BATT_CONFIRM_N) { s.level = BattLevel::OK; o.recovered = true; }
            break;
        case BattLevel::CRIT:
            if (s.nAboveCritClr >= BATT_CONFIRM_N) {
                if (s.nAboveWarnClr >= BATT_CONFIRM_N) { s.level = BattLevel::OK; o.recovered = true; }
                else { s.level = BattLevel::WARN; o.enterWarn = true; }   // chi roi khoi CRIT, van yeu
            }
            break;
    }
    o.level = s.level;
    return o;
}

// Ap mau keu tuong ung ket qua battStep() vao BuzzSeq (dung chung cho firmware va test).
inline void battApplyBuzz(BuzzSeq& b, const BattOut& o, uint32_t nowMs) {
    if (o.enterCrit) b.start(BuzzSeq::INFINITE, BUZZ_CRIT_ON_MS, BUZZ_CRIT_OFF_MS, nowMs);
    else if (o.enterWarn) b.start(BUZZ_WARN_BEEPS, BUZZ_WARN_ON_MS, BUZZ_WARN_OFF_MS, nowMs);
    else if (o.recovered) b.stop();
}

// ---------------------------------------------------------------- ep muc bao pin (chi de THU coi)
// Dung cho lenh go tay `bt <none|low|crit>` cua env new_t02_io: nghe mau coi that ma khong phai
// lam can pin. Ep CHI tac dong may trang thai coi (va dong in) - KHONG sua gia tri mV do duoc,
// KHONG sinh $EVT gia. Tu het han sau ttlMs de khong de coi keu mai.
struct BattForce {
    bool on = false;
    BattLevel level = BattLevel::OK;   // muc dang ep (chi co nghia khi on)
    bool timed = false;                // co tu het han khong
    uint32_t endMs = 0;
};

// Dat hoac huy ep. lvl = OK -> huy ep. ttlMs = 0 -> khong tu het han.
// Tra ve BattOut de nguoi goi dung lai battApplyBuzz() (cung mau coi voi pin yeu that).
inline BattOut battForceSet(BattForce& f, BattLevel lvl, uint32_t nowMs, uint32_t ttlMs) {
    BattOut o;
    if (lvl == BattLevel::OK) {
        o.recovered = f.on;            // chi bao "ra" khi truoc do dang ep
        f.on = false;
        f.timed = false;
        f.level = BattLevel::OK;
        o.level = BattLevel::OK;
        return o;
    }
    f.on = true;
    f.level = lvl;
    f.timed = (ttlMs != 0);
    f.endMs = nowMs + ttlMs;
    o.level = lvl;
    if (lvl == BattLevel::CRIT) o.enterCrit = true;
    else o.enterWarn = true;
    return o;
}

// Goi moi vong loop. true DUNG MOT LAN khi vua het han -> nguoi goi tra coi ve theo so do that.
inline bool battForceExpired(BattForce& f, uint32_t nowMs) {
    if (!f.on || !f.timed) return false;
    if ((int32_t)(nowMs - f.endMs) < 0) return false;
    f.on = false;
    f.timed = false;
    f.level = BattLevel::OK;
    return true;
}
