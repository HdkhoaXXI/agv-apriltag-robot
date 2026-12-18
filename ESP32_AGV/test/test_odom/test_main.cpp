// test_odom - odometry vi sai (odom_core.h): dau theo quy uoc ROS, tron gyro / encoder, dong vong hinh vuong.
#include <unity.h>
#include "odom_core.h"
#include "gyro_core.h"

void setUp() {}
void tearDown() {}

static constexpr float B = 157.0f;
static constexpr float PI_ = 3.14159265f;

static void drive(OdomState& s, float dL, float dR, int n, bool gyro = false, float dthGyro = 0, float w = 1) {
    for (int k = 0; k < n; k++) odomStep(s, dL / n, dR / n, B, gyro, dthGyro / n, w);
}

static void test_signs() {
    OdomState s;
    drive(s, 500, 500, 100);                         // toi -> x tang
    TEST_ASSERT_FLOAT_WITHIN(0.01f, 500, s.x_mm);
    TEST_ASSERT_FLOAT_WITHIN(0.01f, 0, s.y_mm);
    TEST_ASSERT_FLOAT_WITHIN(1e-5f, 0, s.th_rad);
    float arc = PI_ / 2 * B / 2;
    drive(s, -arc, arc, 100);                        // banh PHAI tien, TRAI lui -> quay trai -> theta tang
    TEST_ASSERT_FLOAT_WITHIN(1e-3f, PI_ / 2, s.th_rad);
    TEST_ASSERT_FLOAT_WITHIN(0.05f, 500, s.x_mm);
    drive(s, 300, 300, 100);                         // huong +y (sang trai) -> y tang
    TEST_ASSERT_FLOAT_WITHIN(0.1f, 500, s.x_mm);
    TEST_ASSERT_FLOAT_WITHIN(0.1f, 300, s.y_mm);
    drive(s, -100, -100, 10);                        // lui
    TEST_ASSERT_FLOAT_WITHIN(0.1f, 200, s.y_mm);
}

static void test_square_closes() {
    for (int dir = -1; dir <= 1; dir += 2) {
        OdomState s;
        s.x_mm = 400; s.y_mm = 400;
        float arc = PI_ / 2 * B / 2;
        for (int k = 0; k < 4; k++) {
            drive(s, 600, 600, 200);
            drive(s, -dir * arc, dir * arc, 50);
        }
        TEST_ASSERT_FLOAT_WITHIN(0.5f, 400, s.x_mm);
        TEST_ASSERT_FLOAT_WITHIN(0.5f, 400, s.y_mm);
        TEST_ASSERT_FLOAT_WITHIN(2e-3f, 0, s.th_rad);   // 4 x 90 do cuon ve 0
    }
}

static void test_gyro_blend_and_wrap() {
    OdomState a, b, c;
    float arc = PI_ / 2 * B / 2;
    drive(a, -arc, arc, 50, true, 1.0f, 1.0f);       // w = 1: chi gyro (1 rad), bo qua encoder (pi/2)
    TEST_ASSERT_FLOAT_WITHIN(1e-4f, 1.0f, a.th_rad);
    drive(b, -arc, arc, 50, true, 1.0f, 0.0f);       // w = 0: chi encoder
    TEST_ASSERT_FLOAT_WITHIN(1e-3f, PI_ / 2, b.th_rad);
    drive(c, -arc, arc, 50, false, 1.0f, 1.0f);      // gyro khong hop le -> encoder
    TEST_ASSERT_FLOAT_WITHIN(1e-3f, PI_ / 2, c.th_rad);
    TEST_ASSERT_FLOAT_WITHIN(1e-5f, -PI_ + 0.1f, odomWrap(PI_ + 0.1f));
    TEST_ASSERT_FLOAT_WITHIN(1e-5f, PI_, odomWrap(-PI_));   // (-pi, pi]
    OdomState d;
    drive(d, 0, 0, 100, true, 2 * PI_ * 1.5f, 1.0f);  // 1,5 vong -> pi
    TEST_ASSERT_FLOAT_WITHIN(2e-3f, PI_, fabsf(d.th_rad));
}

// ---------- gyro_core.h: ZUPT, bias, mau hong, GYRO_BAD (2026-11-13) ----------
static constexpr float FS = 250.0f;

// Dung yen 2 phut, bias that 0,25 do/s + nhieu +-0,1: huong giu nguyen (HOLD), bias hoi tu.
static void test_zupt_holds_heading_and_learns_bias() {
    GyroZ g;
    float th = 0, rate;
    int hold = 0;
    for (int k = 0; k < 6000; k++) {
        float raw = 0.25f + ((k * 8) % 21 - 10) * 0.01f;
        GyroRes r = gyroZStep(g, true, raw, FS, true, true, 20, rate);
        if (r == GyroRes::HOLD) hold++;
        else if (r == GyroRes::OK) th += rate * 0.02f;
    }
    TEST_ASSERT_TRUE(g.zupt);
    TEST_ASSERT_EQUAL_INT(6000 - (int)(GYRO_ZUPT_HOLD_MS / 20) + 1, hold);   // HOLD tu mau thu 15 (300 ms)
    TEST_ASSERT_FLOAT_WITHIN(0.2f, 0.0f, th);            // truoc ZUPT chi tich phan 14 mau x 0,25 do/s
    TEST_ASSERT_FLOAT_WITHIN(0.02f, 0.25f, g.bias);
    TEST_ASSERT_TRUE(g.biasN >= 100);
    // Bat dau chay: thoat ZUPT ngay, toc do da tru bias
    TEST_ASSERT_TRUE(gyroZStep(g, true, 50.25f, FS, false, false, 20, rate) == GyroRes::OK);
    TEST_ASSERT_FALSE(g.zupt);
    TEST_ASSERT_FLOAT_WITHIN(0.05f, 50.0f, rate);
}

// Bias that nhay 5 do/s (cong 3 do/s cu khong bao gio sua duoc): cua so 1 s on dinh -> bias bam theo.
static void test_bias_follows_large_shift() {
    GyroZ g;
    float rate;
    for (int k = 0; k < 200; k++) gyroZStep(g, true, 0.2f, FS, true, true, 20, rate);
    for (int k = 0; k < 1500; k++) gyroZStep(g, true, 5.2f, FS, true, true, 20, rate);
    TEST_ASSERT_FLOAT_WITHIN(0.05f, 5.2f, g.bias);
}

// Xe bi nhac len xoay tay khi banh dung (ZUPT): huong van giu, bias KHONG bi keo theo.
static void test_hand_rotation_does_not_corrupt_bias() {
    GyroZ g;
    float rate;
    for (int k = 0; k < 200; k++) gyroZStep(g, true, 0.2f, FS, true, true, 20, rate);
    float b0 = g.bias;
    for (int k = 0; k < 200; k++) {
        float raw = 0.2f + 30.0f * sinf(k * 0.05f);
        TEST_ASSERT_TRUE(gyroZStep(g, true, raw, FS, true, true, 20, rate) == GyroRes::HOLD);
    }
    TEST_ASSERT_FLOAT_WITHIN(1e-6f, b0, g.bias);
    TEST_ASSERT_TRUE(g.nBiasSkip >= 3);
}

// Banh con lan (encoder doi) hoac PWM khac 0 -> khong ZUPT; dung < 300 ms -> chua ZUPT.
static void test_zupt_conditions() {
    GyroZ g;
    float rate;
    for (int k = 0; k < 100; k++) TEST_ASSERT_TRUE(gyroZStep(g, true, 1.0f, FS, true, false, 20, rate) == GyroRes::OK);
    for (int k = 0; k < 100; k++) TEST_ASSERT_TRUE(gyroZStep(g, true, 1.0f, FS, false, true, 20, rate) == GyroRes::OK);
    for (int k = 0; k < 14; k++) TEST_ASSERT_TRUE(gyroZStep(g, true, 1.0f, FS, true, true, 20, rate) == GyroRes::OK);
    TEST_ASSERT_TRUE(gyroZStep(g, true, 1.0f, FS, true, true, 20, rate) == GyroRes::HOLD);
    TEST_ASSERT_TRUE(gyroZStep(g, true, 1.0f, FS, true, false, 20, rate) == GyroRes::OK);   // 1 count -> thoat
}

// Doc loi: 1..GYRO_BAD_MAX mau lien tiep -> SKIP, chua GYRO_BAD; > GYRO_BAD_MAX -> GYRO_BAD; tot lai sau N mau.
static void test_read_fail_and_gyro_bad() {
    GyroZ g;
    float rate;
    gyroZStep(g, true, 10.0f, FS, false, false, 20, rate);
    for (int k = 0; k < GYRO_BAD_MAX; k++) {
        TEST_ASSERT_TRUE(gyroZStep(g, false, 0, FS, false, false, 20, rate) == GyroRes::SKIP);
        TEST_ASSERT_EQUAL_FLOAT(0, rate);
        TEST_ASSERT_FALSE(g.bad);
    }
    TEST_ASSERT_TRUE(gyroZStep(g, true, 10.0f, FS, false, false, 20, rate) == GyroRes::OK);   // tot lai -> xoa chuoi loi
    for (int k = 0; k <= GYRO_BAD_MAX; k++) gyroZStep(g, false, 0, FS, false, false, 20, rate);
    TEST_ASSERT_TRUE(g.bad);
    TEST_ASSERT_EQUAL_UINT32(1, g.nBad);
    TEST_ASSERT_EQUAL_UINT32(2 * GYRO_BAD_MAX + 1, g.nFail);
    for (int k = 0; k < GYRO_RECOVER_N - 1; k++)
        TEST_ASSERT_TRUE(gyroZStep(g, true, 10.0f, FS, false, false, 20, rate) == GyroRes::SKIP);   // van dung encoder
    TEST_ASSERT_TRUE(gyroZStep(g, true, 10.0f, FS, false, false, 20, rate) == GyroRes::OK);
    TEST_ASSERT_FALSE(g.bad);
}

static void test_saturation_skipped() {
    GyroZ g;
    float rate;
    TEST_ASSERT_TRUE(gyroZStep(g, true, 250.1f, FS, false, false, 20, rate) == GyroRes::SKIP);
    TEST_ASSERT_TRUE(gyroZStep(g, true, -249.0f, FS, false, false, 20, rate) == GyroRes::SKIP);
    TEST_ASSERT_EQUAL_UINT32(2, g.nSat);
    TEST_ASSERT_TRUE(gyroZStep(g, true, 240.0f, FS, false, false, 20, rate) == GyroRes::OK);
}

// Loc so lieu vao: hieu count vuot nguong vat ly (vd mat buoc tran 30 000), dt bat thuong.
static void test_input_validation() {
    int32_t mx = odomMaxCounts(160.0f, 2036.0f, 0.02f, 3.0f);   // 3 x 160 rpm trong 20 ms
    TEST_ASSERT_INT32_WITHIN(2, 326, mx);
    TEST_ASSERT_TRUE(odomCountsOk(34, mx));        // 200 mm/s
    TEST_ASSERT_TRUE(odomCountsOk(-mx, mx));
    TEST_ASSERT_FALSE(odomCountsOk(mx + 1, mx));
    TEST_ASSERT_FALSE(odomCountsOk(-30000, mx));   // loi 2026-11-13
    TEST_ASSERT_TRUE(odomDtOk(0.020f, 0.02f, 3.0f));
    TEST_ASSERT_TRUE(odomDtOk(0.060f, 0.02f, 3.0f));
    TEST_ASSERT_FALSE(odomDtOk(0.061f, 0.02f, 3.0f));
    TEST_ASSERT_FALSE(odomDtOk(0.0f, 0.02f, 3.0f));
    TEST_ASSERT_FALSE(odomDtOk(-0.01f, 0.02f, 3.0f));
}

// Huong hop nhat khi 1 banh dem thieu (cw1 2026-11-13: encoder bao thang, xe that lech +24 do / canh):
// gw = 1 -> pose theo gyro, khong theo encoder.
static void test_fused_heading_follows_gyro() {
    OdomState s;
    for (int k = 0; k < 270; k++) odomStep(s, 600.0f / 270, 600.0f / 270, B, true, 24.0f / 57.29578f / 270, 1.0f);
    TEST_ASSERT_FLOAT_WITHIN(0.01f, 24.0f / 57.29578f, s.th_rad);
    TEST_ASSERT_TRUE(s.y_mm > 100.0f);   // xe that lech sang trai
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_signs);
    RUN_TEST(test_square_closes);
    RUN_TEST(test_gyro_blend_and_wrap);
    RUN_TEST(test_zupt_holds_heading_and_learns_bias);
    RUN_TEST(test_bias_follows_large_shift);
    RUN_TEST(test_hand_rotation_does_not_corrupt_bias);
    RUN_TEST(test_zupt_conditions);
    RUN_TEST(test_read_fail_and_gyro_bad);
    RUN_TEST(test_saturation_skipped);
    RUN_TEST(test_input_validation);
    RUN_TEST(test_fused_heading_follows_gyro);
    return UNITY_END();
}
