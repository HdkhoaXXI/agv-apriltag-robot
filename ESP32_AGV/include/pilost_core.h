// pilost_core.h - LOI phat hien MAT Pi (them 2026-11-21, nguoi dung duyet sau khi Pi sap luc 21/11 22:33).
// THUAN C++ (khong Arduino, khong board) -> test tren PC (test/test_pilost). Don vi: ms.
//
// GIAM SAT THU DONG - ESP KHONG gui thu gi de "hoi tham" Pi:
//   agv-link LUON gui $PING dinh ky (200 ms o phien CHAY_XE, 10 s o phien NGHI - xem
//   pi_link/config.ini: heartbeat_ms / nghi_ping_s va agvlink/daemon.py:ping_period()).
//   Moi khung hop le (PING hay lenh) goi safetyOnValidFrame() -> day la moc duy nhat can theo.
//   Khoang im lang xau nhat khi Pi SONG = 10 s, thua so 6 lan so voi PI_LOST_MS = 60 s.
//
// Trang thai: im lang >= PI_LOST_MS -> PI_LOST (coi keu nhip BUZZ_PILOST_ON/OFF_MS lien tuc, uu tien
// duoi BATT CRIT - xem battery.cpp). Co khung lai -> tu thoi, kem so giay da mat.
// KHONG dung motor: viec dung motor la cua watchdog lenh CMD_WATCHDOG_MS (500 ms, nav.cpp -> PAUSE LINK).
#pragma once
#include <stdint.h>
#include "config.h"

struct PiLostMon {
    bool lost = false;            // dang MAT Pi theo so do THAT
    uint32_t silentSinceMs = 0;   // moc bat dau im lang (= khung hop le cuoi, hoac 0 = tu luc khoi dong)
    bool force = false;           // dang EP trang thai de thu coi (lenh `pl test`)
    uint32_t forceEndMs = 0;
};

struct PiLostOut {
    bool enterLost = false;   // vua vao PI_LOST -> $EVT,PI_LOST (Pi dang chet nen co the khong ai nhan)
    bool back = false;        // vua co khung lai -> $EVT,PI_BACK,<downSec> (Pi len lai thi doc duoc)
    uint32_t downSec = 0;     // so GIAY im lang (chi co nghia khi back)
};

// Goi MOI vong loop (trong safetyTick). lastFrameMs = moc khung hop le cuoi; haveFrame = da tung
// nhan khung nao chua. CHUA tung nhan khung nao (ESP bat truoc Pi, hoac Pi khong bao gio len) thi
// moc im lang tinh TU LUC KHOI DONG (0) -> sau 60 s cung bao PI_LOST.
// Chi so sanh moc thoi gian (hieu khong dau -> dung ca khi millis() tran), khong cap phat, khong chan.
inline PiLostOut piLostStep(PiLostMon& s, uint32_t nowMs, uint32_t lastFrameMs, bool haveFrame) {
    PiLostOut o;
    if (s.force && (int32_t)(nowMs - s.forceEndMs) >= 0) s.force = false;   // het han ep
    const uint32_t since = haveFrame ? lastFrameMs : 0u;
    const bool silent = (uint32_t)(nowMs - since) >= PI_LOST_MS;
    if (!s.lost) {
        if (silent) {
            s.lost = true;
            s.silentSinceMs = since;
            o.enterLost = true;
        }
    } else if (!silent) {
        s.lost = false;
        o.back = true;
        o.downSec = (uint32_t)(nowMs - s.silentSinceMs) / 1000u;
    }
    return o;
}

// Ep trang thai PI_LOST de NGHE coi tren ban (lenh `pl test`). ttlMs = 0 -> thoi ep ngay.
// Giong `bt` cua pin: ep CHI tac dong may trang thai coi, KHONG sinh $EVT gia, KHONG dung motor.
inline void piLostForce(PiLostMon& s, uint32_t nowMs, uint32_t ttlMs) {
    s.force = (ttlMs != 0);
    s.forceEndMs = nowMs + ttlMs;
}

// Trang thai CO HIEU LUC cho coi (that hoac dang ep).
inline bool piLostActive(const PiLostMon& s) { return s.lost || s.force; }

// So ms im lang hien tai (de in ra bang lenh `pl`).
inline uint32_t piLostSilentMs(uint32_t nowMs, uint32_t lastFrameMs, bool haveFrame) {
    return (uint32_t)(nowMs - (haveFrame ? lastFrameMs : 0u));
}
