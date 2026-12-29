// turn_core.h - phan THUAN cua lenh TURN (quay tai cho goc TUONG DOI), ban 1.5.0. Khong Arduino, khong board.
// Dung lai DUNG buoc quay ROTATE cua follower (followRotate*, follow_core.h): cung profile, cung toc do, cung
// dung sai MOVE_TOL_MM tren cung tron, roi cho MOVE_SETTLE_MS.
// KHAC ROTATE o cach tinh "con lai": ROTATE so huong dich da quy ve (-180, 180] nen lenh +-180 do co the "toi"
// ngay khi chua quay. TURN CONG DON goc da quay thuc: con lai = yeu cau - da quay.
// Goc: rad, duong = nguoc chieu kim dong ho. Test: test/test_turn.
#pragma once
#include <math.h>
#include <stdint.h>
#include "follow_core.h"

enum class TurnPhase : uint8_t { ROTATE, SETTLE, DONE };

struct TurnCore {
    bool active = false;     // con lenh TURN dang do (ke ca khi PAUSE)
    float req = 0;           // goc yeu cau
    double done = 0;         // goc da quay (cong don, khong quy vong); double: 100 vong = hon 12 000 lan cong
    float thPrev = 0;
    float vPrev = 0;
    int dir = 0;
    TurnPhase ph = TurnPhase::ROTATE;
    uint32_t tPh = 0;
};

inline void turnStart(TurnCore& c, float reqRad, float th) {
    c = TurnCore{};
    c.active = true;
    c.req = reqRad;
    c.thPrev = th;
    c.dir = reqRad > 0 ? 1 : -1;
}

// Goi moi tick khi active (ca khi PAUSE: xe bi xoay tay van duoc tinh -> GO quay not toi dung huong ban dau).
inline void turnTrack(TurnCore& c, float th) {
    c.done += odomWrap(th - c.thPrev);
    c.thPrev = th;
}

// Pose vua bi SUA (POSE / lenh `pose`): buoc nhay do KHONG phai xe quay.
inline void turnRebase(TurnCore& c, float th) { c.thPrev = th; }

// GO sau PAUSE: quay not phan con lai (chieu theo phan con lai).
inline void turnResume(TurnCore& c) {
    c.ph = TurnPhase::ROTATE;
    c.vPrev = 0;
    c.dir = c.req - c.done >= 0 ? 1 : -1;
}

// Cau hinh quay cua $TURN,...,TAY (ban 1.8.5-quay): banh = wDps x tam xe / 2, KHONG theo cfg.vTurn (lenh `v`) va cfg.wMax; kep ve
// vCapMmS (vmax), san MOVE_V_MIN_MM_S (accProfileV cung san o do). Doc tang / giam toc giu theo acc / dec.
inline FollowCfg turnTayCfg(FollowCfg cfg, int wDps, float vCapMmS) {
    float v = wDps * 3.14159265f / 180.0f * cfg.baseMm / 2.0f;
    if (v > vCapMmS) v = vCapMmS;
    if (!(v >= MOVE_V_MIN_MM_S)) v = MOVE_V_MIN_MM_S;
    cfg.vTurn = v;
    cfg.wMax = v * 2.0f / cfg.baseMm;
    return cfg;
}

// Toc do quay THAT sau khi kep [0,1 do/s].
inline int turnTayDps10(const FollowCfg& tayCfg) { return (int)lroundf(tayCfg.wMax * 1800.0f / 3.14159265f); }

// Han ca lan chay theo goc CON LAI va toc do quay THAT (`tayCfg` = turnTayCfg()). Khong bao gio vo han.
inline uint32_t turnTayHanMs(float remRad, const FollowCfg& tayCfg) {
    const float ms = TURN_TAY_HAN_K * fabsf(remRad) / tayCfg.wMax * 1000.0f + (float)TURN_TAY_HAN_EXTRA_MS;
    if (ms <= (float)NAV_PHASE_MAX_MS) return NAV_PHASE_MAX_MS;
    return ms < (float)TURN_TAY_HAN_MAX_MS ? (uint32_t)ms : (uint32_t)TURN_TAY_HAN_MAX_MS;      // NaN / vo cung -> tran
}

// Tra ve w [rad/s] cho tick nay; c.ph == DONE sau khi da quay xong va dung han.
inline float turnStep(TurnCore& c, uint32_t now, float dt, const FollowCfg& cfg) {
    if (c.ph == TurnPhase::ROTATE) {
        const float er = (float)(c.req - c.done);
        if (!followRotateReached(er, c.dir, cfg)) return followRotateW(c.vPrev, er, c.dir, dt, cfg);
        c.ph = TurnPhase::SETTLE;
        c.tPh = now;
    } else if (c.ph == TurnPhase::SETTLE && now - c.tPh >= MOVE_SETTLE_MS) {
        c.ph = TurnPhase::DONE;
    }
    return 0.0f;
}
