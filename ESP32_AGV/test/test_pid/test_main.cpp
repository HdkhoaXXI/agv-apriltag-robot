// test_pid - so golden: computePID ban MOI (include/pid.h) vs ban CU (cfg-PID.h, CHI DOC). PLAN 4.5.
// Tieu chi: sai khac = 0 (so sanh tung bit float) tren dau ra va trang thai.
#include <Arduino.h>   // stub; truoc namespace de guard chan include lai
#include <unity.h>
#include <cstring>
#include <random>
#include "pid.h"

namespace old_impl {
#include "cfg-PID.h"   // ESP32_AGV_old/include/cfg-PID.h (+ cfg-HWdata.h)
}

void setUp() {}
void tearDown() {}

static bool sameBits(float a, float b) { return std::memcmp(&a, &b, sizeof(float)) == 0; }

static void test_pid_random_sequences() {
    std::mt19937 rng(424242);
    std::uniform_real_distribution<float> u(-1.0f, 1.0f);
    int steps = 0, clampHits = 0;
    for (int s = 0; s < 400; s++) {
        float Kp = (u(rng) + 1.0f) * 2.0f;
        float Ki = (s % 5 == 0) ? 0.0f : (u(rng) + 1.0f) * 5.0f;   // co ca Ki = 0 (R8)
        float Kd = (s % 3 == 0) ? 0.0f : (u(rng) + 1.0f) * 0.2f;
        PID_State n;
        old_impl::PID_State o;
        float sp = u(rng) * 160.0f;
        for (int k = 0; k < 500; k++) {
            if (k % 50 == 0) sp = u(rng) * 200.0f;
            float meas = sp * (0.5f + 0.5f * u(rng)) + u(rng) * 20.0f;
            float dt = 0.020f + (k % 7 == 0 ? 0.001f * (float)(k % 5) : 0.0f);   // dt that co jitter
            float rn = computePID(n, sp, meas, dt, Kp, Ki, Kd);
            float ro = old_impl::computePID(o, sp, meas, dt, Kp, Ki, Kd);
            TEST_ASSERT_TRUE(sameBits(rn, ro));
            TEST_ASSERT_TRUE(sameBits(n.integral, o.integral));
            TEST_ASSERT_TRUE(sameBits(n.lastMeasured, o.lastMeasured));
            if (Ki != 0 && (Ki * n.integral == 100.0f || Ki * n.integral == -100.0f)) clampHits++;
            steps++;
        }
    }
    TEST_ASSERT_EQUAL_INT(200000, steps);
    TEST_ASSERT_TRUE_MESSAGE(clampHits > 100, "phai di qua nhanh anti-windup");
}

static void test_pid_known_values() {
    PID_State s;
    // P = 2*10 = 20; I = 1*(10*0.02) = 0.2; D = -0.5*(0-0)/0.02 = 0 -> 20.2
    float r = computePID(s, 10.0f, 0.0f, 0.02f, 2.0f, 1.0f, 0.5f);
    TEST_ASSERT_FLOAT_WITHIN(1e-5f, 20.2f, r);
    // anti-windup: Ki = 1000 -> I bi kep 100, integral = 100/Ki
    PID_State w;
    computePID(w, 100.0f, 0.0f, 0.02f, 0.0f, 1000.0f, 0.0f);
    TEST_ASSERT_FLOAT_WITHIN(1e-6f, 0.1f, w.integral);
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_pid_random_sequences);
    RUN_TEST(test_pid_known_values);
    return UNITY_END();
}
