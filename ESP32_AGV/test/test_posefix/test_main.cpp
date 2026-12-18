// test_posefix - cong chan nhay + tron khi nhan POSE (pose_fix_core.h, PLAN_AGV_NEW.md ban 5.13).
#include <unity.h>
#include "pose_fix_core.h"

void setUp() {}
void tearDown() {}

static constexpr float D2R = 3.14159265f / 180.0f;

static PoseFixState located() {   // da co 1 POSE truoc do
    PoseFixState s;
    PoseFixOut o = poseFixStep(s, 0, 0, 0, 0, 0, 0, true, false);
    TEST_ASSERT_TRUE(o.kind == FixKind::SET);
    return s;
}

static void test_range() {
    PoseFixState s;
    TEST_ASSERT_TRUE(poseFixStep(s, 0, 0, 0, 1456, 0, 0, true, false).kind == FixKind::RANGE);    // tuong +x 1355 + 100
    TEST_ASSERT_TRUE(poseFixStep(s, 0, 0, 0, 1455, 0, 0, true, false).kind == FixKind::SET);
    s = PoseFixState{};
    TEST_ASSERT_TRUE(poseFixStep(s, 0, 0, 0, -1611, 0, 0, true, false).kind == FixKind::RANGE);   // tuong -x -1510 - 100
    TEST_ASSERT_TRUE(poseFixStep(s, 0, 0, 0, 0, 1301, 0, true, false).kind == FixKind::RANGE);    // bien tam +y 1200 + 100
    TEST_ASSERT_TRUE(poseFixStep(s, 0, 0, 0, 0, -1101, 0, true, false).kind == FixKind::RANGE);   // bien tam -y -1000 - 100
    TEST_ASSERT_TRUE(poseFixStep(s, 0, 0, 0, 0, 0, 3.2f, true, false).kind == FixKind::RANGE);
    TEST_ASSERT_FALSE(s.havePose);                       // RANGE khong doi trang thai
    TEST_ASSERT_TRUE(poseFixStep(s, 0, 0, 0, 0, 0, 3.142f, true, false).kind == FixKind::SET);   // 3142 mrad hop le
}

static void test_moving_rejected() {
    PoseFixState s;
    PoseFixOut o = poseFixStep(s, 0, 0, 0, 10, 0, 0, false, false);
    TEST_ASSERT_TRUE(o.kind == FixKind::MOVING);
    TEST_ASSERT_FALSE(o.apply());
    TEST_ASSERT_FALSE(s.havePose);
    StillWin w;
    TEST_ASSERT_EQUAL_INT(25, StillWin::N);              // 500 ms / 20 ms
    for (int k = 0; k < 24; k++) w.push(0, 0);
    TEST_ASSERT_FALSE(w.still());                        // chua du 500 ms
    w.push(49, 0.19f);
    TEST_ASSERT_TRUE(w.still());
    w.push(50, 0);                                       // |v| = 50 mm/s -> khong con dung yen
    TEST_ASSERT_FALSE(w.still());
    for (int k = 0; k < 25; k++) w.push(0, -0.1f);
    TEST_ASSERT_TRUE(w.still());
    w.push(0, -0.2f);                                    // |w| = 200 mrad/s
    TEST_ASSERT_FALSE(w.still());
}

static void test_first_pose_sets() {
    PoseFixState s;                                      // sau BOOT: lech bat ky -> dat thang
    PoseFixOut o = poseFixStep(s, 0, 0, 0, -900, 700, 2.0f, true, false);
    TEST_ASSERT_TRUE(o.kind == FixKind::SET);
    TEST_ASSERT_EQUAL_FLOAT(-900, o.x);
    TEST_ASSERT_EQUAL_FLOAT(700, o.y);
    TEST_ASSERT_EQUAL_FLOAT(2.0f, o.th);
    TEST_ASSERT_TRUE(s.havePose);
    // dang RUN ma chua co POSE nao: KHONG dat thang; lech nho -> tron, lech lon -> JUMP
    PoseFixState r;
    TEST_ASSERT_TRUE(poseFixStep(r, 0, 0, 0, 500, 0, 0, true, true).kind == FixKind::JUMP);
    TEST_ASSERT_FALSE(r.havePose);
    TEST_ASSERT_TRUE(poseFixStep(r, 0, 0, 0, 100, 0, 0, true, true).kind == FixKind::BLEND);
    TEST_ASSERT_TRUE(r.havePose);
}

static void test_blend() {
    PoseFixState s = located();
    PoseFixOut o = poseFixStep(s, 100, 200, 0.5f, 200, 160, 0.5f + 5 * D2R, true, false);
    TEST_ASSERT_TRUE(o.kind == FixKind::BLEND);
    TEST_ASSERT_FLOAT_WITHIN(0.01f, 150, o.x);           // x0,5
    TEST_ASSERT_FLOAT_WITHIN(0.01f, 180, o.y);
    TEST_ASSERT_FLOAT_WITHIN(1e-4f, 0.5f + 1 * D2R, o.th);   // x0,2
    TEST_ASSERT_FLOAT_WITHIN(0.01f, 100, o.dx);
    TEST_ASSERT_FLOAT_WITHIN(0.01f, -40, o.dy);
    // bien cong: 150 mm / 10 do van tron; 151 mm hoac 10,5 do -> lech lon
    TEST_ASSERT_TRUE(poseFixStep(s, 0, 0, 0, 150, 0, 9.9f * D2R, true, false).kind == FixKind::BLEND);
    TEST_ASSERT_TRUE(poseFixStep(s, 0, 0, 0, 151, 0, 0, true, false).kind == FixKind::HOLD);
    s.havePend = false;
    TEST_ASSERT_TRUE(poseFixStep(s, 0, 0, 0, 0, 0, 10.5f * D2R, true, false).kind == FixKind::HOLD);
    // dang RUN: lech nho van tron
    TEST_ASSERT_TRUE(poseFixStep(s, 0, 0, 0, 100, 0, 0, true, true).kind == FixKind::BLEND);
}

static void test_blend_wrap() {
    PoseFixState s = located();                          // odo +179 do, POSE -179 do: lech +2 do (qua +-pi)
    PoseFixOut o = poseFixStep(s, 0, 0, 179 * D2R, 0, 0, -179 * D2R, true, false);
    TEST_ASSERT_TRUE(o.kind == FixKind::BLEND);
    TEST_ASSERT_FLOAT_WITHIN(1e-4f, 2 * D2R, o.dth);
    TEST_ASSERT_FLOAT_WITHIN(1e-4f, 179.4f * D2R, o.th);
    o = poseFixStep(s, 0, 0, 179.9f * D2R, 0, 0, -178.1f * D2R, true, false);   // ket qua vuot +pi -> cuon ve am
    TEST_ASSERT_TRUE(o.kind == FixKind::BLEND);
    TEST_ASSERT_FLOAT_WITHIN(1e-3f, -179.7f * D2R, o.th);
}

static void test_large_needs_two_consistent() {
    PoseFixState s = located();
    TEST_ASSERT_TRUE(poseFixStep(s, 0, 0, 0, 400, 0, 0, true, false).kind == FixKind::HOLD);
    TEST_ASSERT_TRUE(s.havePend);
    // khung 2 KHONG khop khung 1 (lech 60 mm > 50) -> van HOLD, khung 2 thanh moc moi
    TEST_ASSERT_TRUE(poseFixStep(s, 0, 0, 0, 460, 0, 0, true, false).kind == FixKind::HOLD);
    // khung 3 khop khung 2 -> dat thang
    PoseFixOut o = poseFixStep(s, 0, 0, 0, 440, 30, 2 * D2R, true, false);
    TEST_ASSERT_TRUE(o.kind == FixKind::SET);
    TEST_ASSERT_EQUAL_FLOAT(440, o.x);
    TEST_ASSERT_EQUAL_FLOAT(30, o.y);
    TEST_ASSERT_FALSE(s.havePend);
    // goc khong khop (6 do > 5) -> HOLD
    TEST_ASSERT_TRUE(poseFixStep(s, 0, 0, 0, 0, 0, 30 * D2R, true, false).kind == FixKind::HOLD);
    TEST_ASSERT_TRUE(poseFixStep(s, 0, 0, 0, 0, 0, 36 * D2R, true, false).kind == FixKind::HOLD);
    TEST_ASSERT_TRUE(poseFixStep(s, 0, 0, 0, 0, 0, 33 * D2R, true, false).kind == FixKind::SET);
    // 1 POSE tron xen giua xoa moc cho
    TEST_ASSERT_TRUE(poseFixStep(s, 0, 0, 0, 400, 0, 0, true, false).kind == FixKind::HOLD);
    TEST_ASSERT_TRUE(poseFixStep(s, 0, 0, 0, 20, 0, 0, true, false).kind == FixKind::BLEND);
    TEST_ASSERT_TRUE(poseFixStep(s, 0, 0, 0, 400, 0, 0, true, false).kind == FixKind::HOLD);
    // MOVING khong dung toi moc cho
    TEST_ASSERT_TRUE(poseFixStep(s, 0, 0, 0, 400, 0, 0, false, false).kind == FixKind::MOVING);
    TEST_ASSERT_TRUE(poseFixStep(s, 0, 0, 0, 400, 0, 0, true, false).kind == FixKind::SET);
}

static void test_jump_while_running() {
    PoseFixState s = located();
    PoseFixOut o = poseFixStep(s, 0, 0, 0, 300, 0, 0, true, true);
    TEST_ASSERT_TRUE(o.kind == FixKind::JUMP);
    TEST_ASSERT_FALSE(o.apply());
    TEST_ASSERT_FALSE(o.pauseReq);
    TEST_ASSERT_FALSE(poseFixStep(s, 0, 0, 0, 300, 0, 0, true, true).pauseReq);
    o = poseFixStep(s, 0, 0, 0, 300, 0, 0, true, true);            // lan 3 lien tiep -> PAUSE
    TEST_ASSERT_TRUE(o.kind == FixKind::JUMP);
    TEST_ASSERT_TRUE(o.pauseReq);
    // da PAUSE (khong RUN): POSE ke khop moc -> dat thang
    o = poseFixStep(s, 0, 0, 0, 310, 5, 0, true, false);
    TEST_ASSERT_TRUE(o.kind == FixKind::SET);
    // 1 POSE tron xen giua dat lai bo dem
    TEST_ASSERT_TRUE(poseFixStep(s, 0, 0, 0, 300, 0, 0, true, true).kind == FixKind::JUMP);
    TEST_ASSERT_TRUE(poseFixStep(s, 0, 0, 0, 300, 0, 0, true, true).kind == FixKind::JUMP);
    TEST_ASSERT_TRUE(poseFixStep(s, 0, 0, 0, 30, 0, 0, true, true).kind == FixKind::BLEND);
    TEST_ASSERT_FALSE(poseFixStep(s, 0, 0, 0, 300, 0, 0, true, true).pauseReq);
    TEST_ASSERT_FALSE(poseFixStep(s, 0, 0, 0, 300, 0, 0, true, true).pauseReq);
    TEST_ASSERT_TRUE(poseFixStep(s, 0, 0, 0, 300, 0, 0, true, true).pauseReq);
}

static void test_thresholds_as_approved() {
    TEST_ASSERT_EQUAL_FLOAT(150.0f, POSE_FIX_GATE_MM);
    TEST_ASSERT_FLOAT_WITHIN(1e-3f, 10 * D2R, POSE_FIX_GATE_RAD);
    TEST_ASSERT_EQUAL_FLOAT(0.5f, POSE_FIX_K_POS);
    TEST_ASSERT_EQUAL_FLOAT(0.2f, POSE_FIX_K_TH);
    TEST_ASSERT_EQUAL_FLOAT(50.0f, POSE_FIX_PEND_MM);
    TEST_ASSERT_FLOAT_WITHIN(1e-3f, 5 * D2R, POSE_FIX_PEND_RAD);
    TEST_ASSERT_EQUAL_FLOAT(0.14f, V_MAX_M_S);
    TEST_ASSERT_EQUAL_UINT32(0, FOLLOW_TURN_DWELL_MS);   // dung o node re: mac dinh TAT
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_range);
    RUN_TEST(test_moving_rejected);
    RUN_TEST(test_first_pose_sets);
    RUN_TEST(test_blend);
    RUN_TEST(test_blend_wrap);
    RUN_TEST(test_large_needs_two_consistent);
    RUN_TEST(test_jump_while_running);
    RUN_TEST(test_thresholds_as_approved);
    return UNITY_END();
}
