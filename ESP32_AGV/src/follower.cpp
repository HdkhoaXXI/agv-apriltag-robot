// follower.cpp - MOI (PLAN_AGV_NEW.md A19, 2.3; ban 5.13). Ban cu chi co comment trong onTimer (main.cpp:46-48).
// Boc follow_core.h: lay pose tu odometry, duong tu path_plan, doi (v, w) -> RPM banh (L = TRAI, R = PHAI).
#include <math.h>
#include "board.h"
#include "accel.h"
#include "config.h"
#include "follower.h"
#include "kinematics.h"
#include "vmax.h"
#include "odometry.h"
#include "path_plan.h"
#include "wbase.h"

static FollowCore s_c;
static FollowCfg s_cfg;

// Tam xe lay lai MOI LAN (FINALFIX muc 3): lenh go tay `wb` doi duoc luc chay, khong phai nap lai firmware.
// Ban 1.3.0 (hang muc B3): acc / dec cung lay lai MOI LAN - lenh `acc` / `dec` doi duoc luc chay.
static void cfgInit() {
    s_cfg.baseMm = wheelBaseMm();
    s_cfg.accMmS2 = accMmS2();
    s_cfg.decMmS2 = decMmS2();
}

void followerStart(int startIdx) {
    cfgInit();
    followStart(s_c, startIdx);
    pathIdx = startIdx;
}

void followerResume() { cfgInit(); followResume(s_c); }
void followerStop() { followStop(s_c); }

FollowOut followerTick(uint32_t nowMs, float dt, float& rpmL, float& rpmR) {
    cfgInit();
    Pose2D p = odomPose();
    FollowOut o = followStep(s_c, p.x_m * 1000.0f, p.y_m * 1000.0f, p.th_rad, finalPath, finalPathLen, nowMs, dt, s_cfg);
    pathIdx = s_c.idx;
    followerWheelRpm(o.v, o.w, rpmL, rpmR);
    return o;
}

const FollowCfg& followerCfg() { cfgInit(); return s_cfg; }

void followerWheelRpm(float v, float w, float& rpmL, float& rpmR) {
    // Xe vi sai: banh TRAI = v - w * B / 2, banh PHAI = v + w * B / 2 (w duong = quay trai).
    float base = wheelBaseMm();
    float vL = v - w * base / 2.0f, vR = v + w * base / 2.0f;
    float cap = runMaxWheelRpm(vXeMaxMmS());
    rpmL = vL / wheelMmPerEncRev() * 60.0f;
    rpmR = vR / wheelMmPerEncRev() * 60.0f;
    if (rpmL > cap) rpmL = cap;
    if (rpmL < -cap) rpmL = -cap;
    if (rpmR > cap) rpmR = cap;
    if (rpmR < -cap) rpmR = -cap;
}

FPhase followerPhase() { return s_c.ph; }
uint32_t followerPhaseLimitMs() { return followPhaseLimitMs(s_c.ph, s_c.driveMm, s_cfg.vMax); }
const char* followerWhy() { return s_c.why ? s_c.why : ""; }
float followerLastErrMm() { return s_c.lastErrMm; }

void followerSetSpeed(float v) {
    cfgInit();
    if (v < MOVE_V_MIN_MM_S) v = MOVE_V_MIN_MM_S;
    // Ban 1.2.0 (hang muc C): kep ve V_XE_MAX dang dung + in $LOG khi bi kep (le vot lo 12 % da bo).
    v = vXeMaxClamp(v, "v");
    s_cfg.vMax = v;
    s_cfg.vTurn = v;
}
float followerSpeed() { return s_cfg.vMax; }
void followerSetDwell(uint32_t ms) { s_cfg.dwellMs = ms; }
uint32_t followerDwell() { return s_cfg.dwellMs; }
