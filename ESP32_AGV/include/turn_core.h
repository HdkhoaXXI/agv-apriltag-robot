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
    float done = 0;          // goc da quay (cong don, khong quy vong)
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

// Tra ve w [rad/s] cho tick nay; c.ph == DONE sau khi da quay xong va dung han.
inline float turnStep(TurnCore& c, uint32_t now, float dt, const FollowCfg& cfg) {
    if (c.ph == TurnPhase::ROTATE) {
        const float er = c.req - c.done;
        if (!followRotateReached(er, c.dir, cfg)) return followRotateW(c.vPrev, er, c.dir, dt, cfg);
        c.ph = TurnPhase::SETTLE;
        c.tPh = now;
    } else if (c.ph == TurnPhase::SETTLE && now - c.tPh >= MOVE_SETTLE_MS) {
        c.ph = TurnPhase::DONE;
    }
    return 0.0f;
}
