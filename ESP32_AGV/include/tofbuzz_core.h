// tofbuzz_core.h - COI THEO KHOANG CACH ToF (ban 1.5.0; bang 3 muc nguoi dung duyet 2026-12-17). Lo THUAN, test_tofbuzz.
//   - Keu khi nav = RUN, hoac PAUSE vi TOF trong TOF_BUZZ_PAUSE_MS (30 s) ke tu luc dung. PAUSE ly do khac / IDLE /
//     DONE: im. Vat ra xa roi vao lai trong 30 s: keu lai, moc 30 s KHONG dem lai.
//   - 3 muc: 200 < d <= 300 mm chu ky 1000 ms; 100 < d <= 200: 500 ms; d <= 100: 100 ms; > 300: im.
//     Moi chu ky keu 50 %, im 50 %. Tre TOF_BUZZ_HYST_MM (3 mm) khi di ra xa.
//   - Doi muc giua nhip: nhip dang chay chay not, chu ky moi ap dung tu dau nhip ke tiep.
//   - Xe dung VI ToF: 3 tieng ngan MOT lan; coi muc cao hon dang keu thi BO.
//   - Uu tien: pin nguy kich > mat Pi > pin yeu > ToF. ToF chi chen vao luc coi pin KHONG phat chuoi tieng
//     (khoang lang 20 s giua hai chuoi cua pin yeu van keu duoc).
#pragma once
#include <stdint.h>
#include "batt_core.h"
#include "config.h"

// Muc dang keu: -1 = im, 0..TOF_BUZZ_LEVELS-1. `prev` = muc truoc do (tre tro).
inline int tofBuzzLevel(int prev, int mm) {
    int enter = -1, keep = -1;
    for (int k = 0; k < TOF_BUZZ_LEVELS; k++) {
        const int mark = TOF_BUZZ_FAR_MM - k * TOF_BUZZ_STEP_MM;
        if (mm <= mark) enter = k;
        if (mm < mark + TOF_BUZZ_HYST_MM) keep = k;
    }
    const int held = prev < keep ? prev : keep;
    return enter > held ? enter : held;
}

struct TofBuzz {
    int level = -1;
    uint32_t t0 = 0;            // dau nhip dang chay
    uint32_t period = 0;        // chu ky cua nhip dang chay (0 = khong co nhip)
    uint32_t stopMs = 0;        // luc xe dung vi ToF
    bool inPauseWindow = false; // con trong han TOF_BUZZ_PAUSE_MS
    BuzzSeq stop3;              // 3 tieng bao xe dung vi ToF
};

// pausedTof = nav PAUSE voi ly do "TOF". mm < 0 = khong co so do / ToF tat. Tra ve muc coi ma phan ToF muon.
inline bool tofBuzzTick(TofBuzz& s, bool run, bool pausedTof, int mm, uint32_t now) {
    // Het han thi ha co (khong de millis() quay vong lam song lai).
    if (s.inPauseWindow && now - s.stopMs >= TOF_BUZZ_PAUSE_MS) s.inPauseWindow = false;
    const bool allow = run || (pausedTof && s.inPauseWindow);
    s.level = allow && mm >= 0 ? tofBuzzLevel(s.level, mm) : -1;
    if (s.level < 0) s.period = 0;
    else if (s.period == 0) {                       // tu im sang keu: vao nhip ngay
        s.t0 = now;
        s.period = TOF_BUZZ_PERIOD_MS[s.level];
    } else if (now - s.t0 >= s.period) {            // het nhip: nhip ke lay chu ky cua muc hien tai
        const uint32_t next = s.t0 + s.period;
        s.period = TOF_BUZZ_PERIOD_MS[s.level];
        s.t0 = now - next < s.period ? next : now;  // vong loop bi tre ca nhip thi bat dau lai
    }
    const bool three = s.stop3.tick(now);
    if (s.stop3.busy()) return three;
    return s.period != 0 && now - s.t0 < s.period / 2;
}

inline void tofBuzzStopped(TofBuzz& s, bool higherBusy, uint32_t now) {
    s.stopMs = now;
    s.inPauseWindow = true;
    if (!higherBusy) s.stop3.start(TOF_BUZZ_STOP_BEEPS, TOF_BUZZ_STOP_ON_MS, TOF_BUZZ_STOP_OFF_MS, now);
}

// Tron voi bang coi pin / mat Pi: dang phat chuoi (hoac keu lien tuc) thi nguon do thang.
inline bool buzzMix(bool pinSeqBusy, bool pinSeqOn, bool tofOn) { return pinSeqBusy ? pinSeqOn : tofOn; }

// ---------------------------------------------------------------- lenh thu coi luc dung: `tof buzz [s|off]`
// Gia lap "PAUSE vi TOF" (3 tieng + coi theo so do ToF THAT) khi xe dung. Khong chay motor, khong doi nav.
enum class TofTestEnd : uint8_t { NONE, TIMEOUT, NAV_CMD, TOF_LOST };
struct TofBuzzTest {
    bool on = false;
    uint32_t t0 = 0, durMs = 0;
    uint32_t navSeq = 0;        // bo dem lenh nav luc bat: doi = co GOTO / GO / TURN / STOP
    int level = -1;             // muc da bao $LOG gan nhat
};

// false = khong nhan: nav dang khong dung yen (`stopped` = IDLE / READY / PAUSE / DONE), mat ToF, hoac sai so giay.
inline bool tofTestStart(TofBuzzTest& s, bool stopped, int mm, long secs, uint32_t navSeq, uint32_t now) {
    if (!stopped || mm < 0 || secs < 1 || secs > (long)TOF_BUZZ_TEST_MAX_S) return false;
    s.on = true;
    s.t0 = now;
    s.durMs = (uint32_t)secs * 1000u;
    s.navSeq = navSeq;
    s.level = -1;
    return true;
}

// Goi moi vong loop. Khac NONE = vua tu tat vi ly do do.
inline TofTestEnd tofTestCheck(TofBuzzTest& s, bool stopped, uint32_t navSeq, int mm, uint32_t now) {
    if (!s.on) return TofTestEnd::NONE;
    TofTestEnd e = TofTestEnd::NONE;
    if (navSeq != s.navSeq || !stopped) e = TofTestEnd::NAV_CMD;
    else if (mm < 0) e = TofTestEnd::TOF_LOST;
    else if (now - s.t0 >= s.durMs) e = TofTestEnd::TIMEOUT;
    if (e != TofTestEnd::NONE) s.on = false;
    return e;
}
