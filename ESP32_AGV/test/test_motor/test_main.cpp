// test_motor - so golden: mapMotorPWM + writeRawPWM (5 nhanh) ban MOI (motor_core.h) vs ban CU
// (cfg-motor.h + motor_driver.h, CHI DOC). writeRawPWM so sanh CHUOI LOI GOI MCPWM qua stub ghi log.
#include <Arduino.h>          // stub
#include "driver/mcpwm.h"     // stub ghi log
#include <unity.h>
#include <string>
#include <vector>
#include "motor_core.h"

namespace old_impl {
#include "cfg-motor.h"        // -> motor_driver.h -> cfg-pinIO.h; cfg-HWdata.h
MotorLimits mLimits;
PID_Params pidConfig;
}

void setUp() { mcpwmLog().clear(); }
void tearDown() {}

static void test_map_motor_pwm_sweep() {
    int n = 0;
    for (int dead = 0; dead <= 255; dead++) {
        for (int pct = -300; pct <= 300; pct++) {
            TEST_ASSERT_EQUAL_INT(old_impl::mapMotorPWM(pct, dead), mapMotorPWM(pct, dead));
            n++;
        }
    }
    TEST_ASSERT_EQUAL_INT(256 * 601, n);
    // gia tri biet truoc (SCAN 5.4): pct 1 -> deadband, pct 100 -> 255, pct 0 -> 0, dau giu nguyen
    TEST_ASSERT_EQUAL_INT(15, mapMotorPWM(1, 15));
    TEST_ASSERT_EQUAL_INT(255, mapMotorPWM(100, 15));
    TEST_ASSERT_EQUAL_INT(-255, mapMotorPWM(-150, 15));
    TEST_ASSERT_EQUAL_INT(0, mapMotorPWM(0, 15));
}

static std::vector<std::string> runOld(int pin1, int pin2, int pwm) {
    mcpwmLog().clear();
    old_impl::writeRawPWM(pin1, pin2, pwm);
    return mcpwmLog();
}

static std::vector<std::string> runNew(mcpwm_timer_t t, int pwm) {
    mcpwmLog().clear();
    writeRawPWM(t, pwm);
    return mcpwmLog();
}

static void test_write_raw_pwm_sweep() {
    // Ban cu chon timer theo chan: pin1 == MOTOR_A_IN1 (33) -> TIMER_0, con lai -> TIMER_1.
    int branches[5] = {0, 0, 0, 0, 0};
    for (int pwm = -400; pwm <= 400; pwm++) {
        std::vector<std::string> o0 = runOld(MOTOR_A_IN1, MOTOR_A_IN2, pwm);
        std::vector<std::string> n0 = runNew(MCPWM_TIMER_0, pwm);
        std::vector<std::string> o1 = runOld(MOTOR_B_IN1, MOTOR_B_IN2, pwm);
        std::vector<std::string> n1 = runNew(MCPWM_TIMER_1, pwm);
        TEST_ASSERT_EQUAL_UINT(o0.size(), n0.size());
        TEST_ASSERT_EQUAL_UINT(o1.size(), n1.size());
        TEST_ASSERT_TRUE(o0.size() >= 2);
        for (size_t k = 0; k < o0.size(); k++) TEST_ASSERT_EQUAL_STRING(o0[k].c_str(), n0[k].c_str());
        for (size_t k = 0; k < o1.size(); k++) TEST_ASSERT_EQUAL_STRING(o1[k].c_str(), n1[k].c_str());
        branches[pwm >= 255 ? 0 : pwm <= -255 ? 1 : pwm > 0 ? 2 : pwm < 0 ? 3 : 4]++;
    }
    for (int b = 0; b < 5; b++) TEST_ASSERT_TRUE(branches[b] > 0);   // di qua ca 5 nhanh
}

static void test_write_raw_pwm_known() {
    std::vector<std::string> l = runNew(MCPWM_TIMER_1, 0);   // dung: ca hai LOW
    TEST_ASSERT_EQUAL_UINT(2, l.size());
    TEST_ASSERT_EQUAL_STRING("signal_low u0 t1 g0 ", l[0].c_str());
    TEST_ASSERT_EQUAL_STRING("signal_low u0 t1 g1 ", l[1].c_str());
    l = runNew(MCPWM_TIMER_0, 255);                         // bao hoa tien: A HIGH, B LOW
    TEST_ASSERT_EQUAL_STRING("signal_high u0 t0 g0 ", l[0].c_str());
    TEST_ASSERT_EQUAL_STRING("signal_low u0 t0 g1 ", l[1].c_str());
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_map_motor_pwm_sweep);
    RUN_TEST(test_write_raw_pwm_sweep);
    RUN_TEST(test_write_raw_pwm_known);
    return UNITY_END();
}
