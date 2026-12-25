// test_pauseevt - khung $EVT,PAUSE co them so do ToF o CUOI (ban 1.8.2).
#include <unity.h>
#include "pause_evt_core.h"
#include "protocol.h"

void setUp() {}
void tearDown() {}

static char b[PROTO_BODY_MAX + 1];

void test_tof_co_so_do_o_cuoi() {
    pauseEvtBody(b, sizeof(b), 1234, "TOF", 3, 187);
    TEST_ASSERT_EQUAL_STRING("EVT,1234,PAUSE,TOF,3,187", b);
    pauseEvtBody(b, sizeof(b), 1234, "TOF", 3, 0);
    TEST_ASSERT_EQUAL_STRING("EVT,1234,PAUSE,TOF,3,0", b);
}

void test_tof_chua_co_so_do_thi_nhu_cu() {
    pauseEvtBody(b, sizeof(b), 1234, "TOF", 3, -1);
    TEST_ASSERT_EQUAL_STRING("EVT,1234,PAUSE,TOF,3", b);
}

void test_ly_do_khac_giu_nguyen_khung() {
    const char* ds[] = {"USER", "BUMP", "BATT", "BAT3S", "LINK", "BOUNDS", "TIMEOUT", "NOFIX", "TURN", "STALL_L", "POSE_JUMP"};
    char cu[sizeof(b)];
    for (const char* w : ds) {
        pauseEvtBody(b, sizeof(b), 99, w, 0, 150);
        snprintf(cu, sizeof(cu), "EVT,%lu,PAUSE,%s,%d", 99ul, w, 0);
        TEST_ASSERT_EQUAL_STRING(cu, b);
    }
}

void test_dai_nhat_van_vua_khung() {
    int n = pauseEvtBody(b, sizeof(b), 4294967295ul, "TOF", 2147483647, 2147483647);
    TEST_ASSERT_TRUE(n > 0 && n <= PROTO_BODY_MAX);
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_tof_co_so_do_o_cuoi);
    RUN_TEST(test_tof_chua_co_so_do_thi_nhu_cu);
    RUN_TEST(test_ly_do_khac_giu_nguyen_khung);
    RUN_TEST(test_dai_nhat_van_vua_khung);
    return UNITY_END();
}
