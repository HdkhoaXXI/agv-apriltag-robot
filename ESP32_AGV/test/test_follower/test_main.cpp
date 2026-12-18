// test_follower - follower thuan (follow_core.h) tren mo hinh dong hoc xe vi sai + duong tu planGoto.
// Kiem tra: toi dich <= REACH_TOL, tam xe luon trong vung trong (mapBoundsWhy), chi quay o cho duoc quay (mapTurnWhy),
// gop o thang hang, POSE lam nhay pose giua chung, BLOCKED, dwell (PLAN_AGV_NEW.md ban 5.13).
#include <unity.h>
#include <cmath>
#include "follow_core.h"
#include "path_plan.h"

void setUp() {}
void tearDown() {}

static constexpr float DT = 0.02f;
static constexpr float D2R = 3.14159265f / 180.0f;
static Node path[FINAL_PATH_MAX];

struct Sim {
    float x = 0, y = 0, th = 0;
    float kL = 1.0f, kR = 1.0f;       // sai lech toc do banh that so voi lenh
    float base = 157.0f;
    uint32_t now = 1000;
    int nodes = 0, rotStarts = 0, settles = 0, ticks = 0;
    float maxDwellStill = 0;
    bool boundsOk = true, turnOk = true, rotPure = true;
    FPhase prev = FPhase::IDLE;
    void step(float v, float w) {
        float vL = (v - w * base / 2) * kL, vR = (v + w * base / 2) * kR;
        float d = 0.5f * (vL + vR) * DT, dth = (vR - vL) / base * DT;
        x += d * cosf(th + dth / 2);
        y += d * sinf(th + dth / 2);
        th = odomWrap(th + dth);
    }
};

// Chay toi DONE / BLOCKED hoac het maxS giay. hook(tick) cho phep can thiep (nhay pose).
template <typename Hook>
static FPhase run(Sim& s, FollowCore& c, int len, const FollowCfg& cfg, float maxS, Hook hook) {
    for (int k = 0; k < (int)(maxS / DT); k++) {
        hook(s, c, k);
        FollowOut o = followStep(c, s.x, s.y, s.th, path, len, s.now, DT, cfg);
        if (c.ph == FPhase::ROTATE && s.prev != FPhase::ROTATE) {
            s.rotStarts++;
            if (mapTurnWhy(s.x, s.y)) s.turnOk = false;
        }
        if (c.ph == FPhase::SETTLE && s.prev != FPhase::SETTLE) s.settles++;
        if (c.ph == FPhase::ROTATE && o.v != 0.0f) s.rotPure = false;
        if ((c.ph == FPhase::SETTLE || c.ph == FPhase::DWELL || c.ph == FPhase::AIM) && (o.v != 0.0f || o.w != 0.0f)) s.rotPure = false;
        if (o.ev == FEvent::NODE) s.nodes++;
        s.prev = c.ph;
        s.step(o.v, o.w);
        if (mapBoundsWhy(s.x, s.y)) s.boundsOk = false;
        TEST_ASSERT_TRUE(fabsf(o.v) <= cfg.vMax + 0.01f);
        TEST_ASSERT_TRUE(fabsf(o.v) + fabsf(o.w) * s.base / 2 <= V_XE_MAX_MM_S);   // toc do banh <= V_XE_MAX
        s.now += 20;
        s.ticks++;
        if (o.ev == FEvent::DONE || o.ev == FEvent::TURN_BLOCKED) break;
    }
    return c.ph;
}
static void noHook(Sim&, FollowCore&, int) {}

static float goalErr(const Sim& s, int len) {
    long gx, gy;
    gridCenterMm(path[len - 1].x, path[len - 1].y, gx, gy);
    return hypotf(gx - s.x, gy - s.y);
}

static int plan(float x, float y, long gx, long gy, int& idx) {
    int n = 0, gi, gj;
    TEST_ASSERT_TRUE(planGoto(lroundf(x), lroundf(y), gx, gy, path, FINAL_PATH_MAX, n, idx, gi, gj) == GotoResult::OK);
    return n;
}

// Chu L tu goc (0, 0) = o (6, 4) huong +x toi o (8, 6) tam (615, 625) (ban do 2026-11-14).
static void test_l_path_from_origin() {
    Sim s;
    FollowCore c;
    FollowCfg cfg;
    int idx, n = plan(0, 0, 600, 600, idx);
    followStart(c, idx);
    TEST_ASSERT_TRUE(run(s, c, n, cfg, 120, noHook) == FPhase::DONE);
    TEST_ASSERT_TRUE(goalErr(s, n) <= REACH_TOL_M * 1000.0f);
    TEST_ASSERT_TRUE(s.boundsOk);
    TEST_ASSERT_TRUE(s.turnOk);
    TEST_ASSERT_TRUE(s.rotPure);
    TEST_ASSERT_EQUAL_INT(n - 1, c.idx);
    TEST_ASSERT_EQUAL_INT(1, s.nodes);            // 5 node nhung chi 1 node re (o thang hang da gop)
    TEST_ASSERT_TRUE(s.rotStarts >= 2 && s.rotStarts <= 3);
    TEST_ASSERT_TRUE(s.ticks * DT < 40.0f);       // ~1,1 m o 140 mm/s + 2 lan quay
}

// Banh lech 3 % (L nhanh, R cham) + xuat phat lech huong 8 do: van toi dich, khong ra bien.
static void test_wheel_mismatch() {
    Sim s;
    s.kL = 1.03f; s.kR = 0.97f;
    s.th = 8 * D2R;
    FollowCore c;
    FollowCfg cfg;
    int idx, n = plan(0, 0, -885, 625, idx);      // o (2, 6): xa ve -x va +y
    followStart(c, idx);
    TEST_ASSERT_TRUE(run(s, c, n, cfg, 180, noHook) == FPhase::DONE);
    TEST_ASSERT_TRUE(goalErr(s, n) <= REACH_TOL_M * 1000.0f);
    TEST_ASSERT_TRUE(s.boundsOk);
    TEST_ASSERT_TRUE(s.turnOk);
}

// Cheo ca vung (khong con vat can): (1, 1) -> (9, 6), xuat phat lech tam o va huong +y. Tam xe luon trong le.
static void test_far_corner() {
    Sim s;
    long sx, sy, gx, gy;
    gridCenterMm(1, 1, sx, sy);
    gridCenterMm(9, 6, gx, gy);
    s.x = sx + 40; s.y = sy + 30; s.th = 90 * D2R;
    FollowCore c;
    FollowCfg cfg;
    int idx, n = plan(s.x, s.y, gx, gy, idx);
    followStart(c, idx);
    TEST_ASSERT_TRUE(run(s, c, n, cfg, 180, noHook) == FPhase::DONE);
    TEST_ASSERT_TRUE(goalErr(s, n) <= REACH_TOL_M * 1000.0f);
    TEST_ASSERT_TRUE(s.boundsOk);
    TEST_ASSERT_TRUE(s.turnOk);
}

// Moi dich trong 54 o tu goc: toi dich, khong ra bien, chi quay o cho duoc quay.
static void test_all_goals_from_origin() {
    int goals = 0;
    for (int i = 0; i < MAX_GRID; i++)
        for (int j = 0; j < MAX_GRID; j++) {
            if (!gridPlanOk(i, j)) continue;
            long gx, gy;
            gridCenterMm(i, j, gx, gy);
            Sim s;
            FollowCore c;
            FollowCfg cfg;
            int idx, n = plan(0, 0, gx, gy, idx);
            followStart(c, idx);
            TEST_ASSERT_TRUE(run(s, c, n, cfg, 240, noHook) == FPhase::DONE);
            TEST_ASSERT_TRUE(goalErr(s, n) <= REACH_TOL_M * 1000.0f);
            TEST_ASSERT_TRUE(s.boundsOk);
            TEST_ASSERT_TRUE(s.turnOk);
            goals++;
        }
    TEST_ASSERT_EQUAL_INT(54, goals);
}

// Dich trong cung o: di thang vao tam o (startIdx = 0).
static void test_same_cell() {
    Sim s;
    FollowCore c;
    FollowCfg cfg;
    int idx, n = plan(0, 0, 100, 100, idx);
    TEST_ASSERT_EQUAL_INT(1, n);
    followStart(c, idx);
    TEST_ASSERT_TRUE(run(s, c, n, cfg, 60, noHook) == FPhase::DONE);
    TEST_ASSERT_FLOAT_WITHIN(REACH_TOL_M * 1000.0f, 115, s.x);      // tam o (6, 4) = (115, 125)
    TEST_ASSERT_FLOAT_WITHIN(REACH_TOL_M * 1000.0f, 125, s.y);
    // da o san tam o: DONE ngay, khong chay
    Sim t;
    t.x = 115; t.y = 125;
    followStart(c, 0);
    TEST_ASSERT_TRUE(run(t, c, n, cfg, 5, noHook) == FPhase::DONE);
    TEST_ASSERT_EQUAL_INT(0, t.rotStarts);
    TEST_ASSERT_EQUAL_FLOAT(115, t.x);
}

// POSE lam pose nhay ngang 100 mm (va 6 do) khi dang di thang -> xe tu sua, van toi dich.
static void test_pose_jump_midrun() {
    Sim s;
    FollowCore c;
    FollowCfg cfg;
    int idx, n = plan(0, 0, 865, 125, idx);       // thang theo +x toi o (9, 4)
    followStart(c, idx);
    bool done = false;
    auto hook = [&](Sim& m, FollowCore& fc, int) {
        if (!done && fc.ph == FPhase::DRIVE && m.x > 400) { m.y += 100; m.th += 6 * D2R; done = true; }
    };
    TEST_ASSERT_TRUE(run(s, c, n, cfg, 120, hook) == FPhase::DONE);
    TEST_ASSERT_TRUE(done);
    TEST_ASSERT_TRUE(goalErr(s, n) <= REACH_TOL_M * 1000.0f);
    TEST_ASSERT_TRUE(s.boundsOk);
    // nhay lon lam lech huong toi dich > ROTATE_THRESH -> dung, quay lai roi di tiep
    Sim u;
    n = plan(0, 0, 865, 125, idx);
    followStart(c, idx);
    done = false;
    auto hook2 = [&](Sim& m, FollowCore& fc, int) {
        if (!done && fc.ph == FPhase::DRIVE && m.x > 500) { m.y -= 140; m.th -= 20 * D2R; done = true; }
    };
    TEST_ASSERT_TRUE(run(u, c, n, cfg, 120, hook2) == FPhase::DONE);
    TEST_ASSERT_TRUE(u.rotStarts >= 2);           // quay dau chang + quay lai sau khi nhay
    TEST_ASSERT_TRUE(goalErr(u, n) <= REACH_TOL_M * 1000.0f);
    TEST_ASSERT_TRUE(u.boundsOk);
}

// Can quay o cho cam quay (cach tuong < 0,35 m) -> BLOCKED, khong ra lenh chay.
static void test_turn_blocked() {
    Sim s;
    s.x = 1100; s.y = 125; s.th = 0;              // cach tuong +x 255 mm: di qua duoc, khong duoc quay
    path[0].x = 10; path[0].y = 4;
    path[1].x = 9; path[1].y = 4;                 // dich o phia sau -> phai quay 180 do
    FollowCore c;
    FollowCfg cfg;
    followStart(c, 1);
    TEST_ASSERT_TRUE(run(s, c, 2, cfg, 10, noHook) == FPhase::BLOCKED);
    TEST_ASSERT_NOT_NULL(c.why);
    TEST_ASSERT_EQUAL_INT(0, s.rotStarts);
    TEST_ASSERT_EQUAL_FLOAT(1100, s.x);
    // cung cho do nhung dich o ngay truoc mat (lui ve -x, xe dang huong -x): khong can quay -> di duoc
    Sim t;
    t.x = 1100; t.y = 125; t.th = 180 * D2R;
    followStart(c, 1);
    TEST_ASSERT_TRUE(run(t, c, 2, cfg, 30, noHook) == FPhase::DONE);
}

// Tuy chon dung o node re: mac dinh tat; bat 600 ms -> them dung 600 ms o node re, ket qua nhu cu.
static void test_dwell_option() {
    FollowCfg cfg;
    TEST_ASSERT_EQUAL_UINT32(0, cfg.dwellMs);
    Sim a, b;
    FollowCore c;
    int idx, n = plan(0, 0, 600, 600, idx);
    followStart(c, idx);
    TEST_ASSERT_TRUE(run(a, c, n, cfg, 120, noHook) == FPhase::DONE);
    cfg.dwellMs = 600;
    n = plan(0, 0, 600, 600, idx);
    followStart(c, idx);
    TEST_ASSERT_TRUE(run(b, c, n, cfg, 120, noHook) == FPhase::DONE);
    TEST_ASSERT_EQUAL_INT(a.ticks + 30, b.ticks);  // 1 node re x 600 ms
    TEST_ASSERT_TRUE(b.rotPure);
    TEST_ASSERT_TRUE(goalErr(b, n) <= REACH_TOL_M * 1000.0f);
}

// PAUSE giua chung roi tiep tuc (followStop / followResume): giu node dich, van toi.
static void test_pause_resume() {
    Sim s;
    FollowCore c;
    FollowCfg cfg;
    int idx, n = plan(0, 0, 600, 600, idx);
    followStart(c, idx);
    auto hook = [&](Sim& m, FollowCore& fc, int k) {
        if (k == 150) { followStop(fc); TEST_ASSERT_TRUE(fc.ph == FPhase::IDLE); }
        if (k == 200) followResume(fc);
        (void)m;
    };
    TEST_ASSERT_TRUE(run(s, c, n, cfg, 120, hook) == FPhase::DONE);
    TEST_ASSERT_TRUE(goalErr(s, n) <= REACH_TOL_M * 1000.0f);
    TEST_ASSERT_TRUE(s.boundsOk);
}

static void test_run_end_merge() {
    Node p[6] = {{6, 6}, {7, 6}, {8, 6}, {8, 7}, {8, 8}, {8, 8}};
    TEST_ASSERT_EQUAL_INT(2, followRunEnd(p, 6, 1));
    TEST_ASSERT_EQUAL_INT(2, followRunEnd(p, 6, 2));
    TEST_ASSERT_EQUAL_INT(4, followRunEnd(p, 6, 3));
    TEST_ASSERT_EQUAL_INT(5, followRunEnd(p, 6, 5));   // node lap (0, 0): khong gop
    TEST_ASSERT_EQUAL_INT(0, followRunEnd(p, 6, 0));
}

// Ban 1.7.0: han pha di thang = 1,5 x L / v + 10 s, kep [30 s; 120 s]; pha khac giu 30 s.
static void test_phase_limit() {
    TEST_ASSERT_EQUAL_UINT32(30000, followPhaseLimitMs(FPhase::ROTATE, 9000.0f, 140.0f));
    TEST_ASSERT_EQUAL_UINT32(30000, followPhaseLimitMs(FPhase::DRIVE, 250.0f, 140.0f));      // san
    TEST_ASSERT_EQUAL_UINT32(30000, followPhaseLimitMs(FPhase::DRIVE, 1000.0f, 0.0f));       // toc do hong
    TEST_ASSERT_UINT32_WITHIN(5, 42143, followPhaseLimitMs(FPhase::DRIVE, 3000.0f, 140.0f));
    TEST_ASSERT_UINT32_WITHIN(5, 95714, followPhaseLimitMs(FPhase::DRIVE, 8000.0f, 140.0f));
    TEST_ASSERT_EQUAL_UINT32(120000, followPhaseLimitMs(FPhase::DRIVE, 11750.0f, 140.0f));   // tran
}

// Doan thang dai nhat (MAX_GRID - 1 o) o 140 mm/s: qua 30 s nhung van trong han moi (khong con PAUSE TIMEOUT).
static void test_long_segment_within_limit() {
    static Node path[MAX_GRID];
    const int n = MAX_GRID - 6;                       // tu o xuat phat (6; 4) di thang +x
    for (int k = 0; k < n; k++) path[k] = {6 + k, 4};
    FollowCfg cfg;
    FollowCore c;
    followStart(c, 1);
    long x0, y0;
    gridCenterMm(6, 4, x0, y0);
    float x = (float)x0, y = (float)y0;
    uint32_t now = 0, tDrive = 0, longest = 0;
    for (int k = 0; k < 20000 && c.ph != FPhase::DONE; k++, now += 20) {
        const FPhase before = c.ph;
        FollowOut o = followStep(c, x, y, 0.0f, path, n, now, 0.02f, cfg);
        x += o.v * 0.02f;
        if (c.ph == FPhase::DRIVE) {
            if (before != FPhase::DRIVE) tDrive = now;
            TEST_ASSERT_TRUE(now - tDrive <= followPhaseLimitMs(c.ph, c.driveMm, cfg.vMax));
            if (now - tDrive > longest) longest = now - tDrive;
        }
    }
    TEST_ASSERT_TRUE(c.ph == FPhase::DONE);
    TEST_ASSERT_TRUE(longest > NAV_PHASE_MAX_MS);
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_run_end_merge);
    RUN_TEST(test_l_path_from_origin);
    RUN_TEST(test_wheel_mismatch);
    RUN_TEST(test_far_corner);
    RUN_TEST(test_all_goals_from_origin);
    RUN_TEST(test_same_cell);
    RUN_TEST(test_pose_jump_midrun);
    RUN_TEST(test_turn_blocked);
    RUN_TEST(test_dwell_option);
    RUN_TEST(test_pause_resume);
    RUN_TEST(test_phase_limit);
    RUN_TEST(test_long_segment_within_limit);
    return UNITY_END();
}
