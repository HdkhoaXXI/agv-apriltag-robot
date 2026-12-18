// test_lr - chi so L luon = banh TRAI VAT LY, R = banh PHAI VAT LY tren xe cu (board_old.h), xuyen suot
// motor.cpp -> encoder.cpp -> speed_ctrl.cpp -> move_core.h (t06_move). Yeu cau nguoi dung 2026-11-12 sau khi
// nghi t06 doi L/R (fwd 300: 1 banh quay, "ket banh R").
// Cach test: bien dich CODE THAT cua 3 driver (stub MCPWM / PCNT), noi vao mo hinh 2 banh VAT LY. Day noi cua mo hinh
// lay tu ket qua do tren xe (KHONG lay tu ten hang so L/R cua board):
//   banh TRAI : L298N IN = GPIO33 / 32, quay TIEN khi PWM tren GPIO32 (t03 2026-11-12); encoder GPIO36 (A) / 39 (B)
//   banh PHAI : L298N IN = GPIO25 / 26, quay TIEN khi PWM tren GPIO25;                  encoder GPIO35 (A) / 34 (B)
//   (banh <-> chan encoder: old_t00_pins quay tay 2026-11-12; count tang khi banh tien: old_t03_encoder_bench.)
#define BOARD_OLD 1
#include <Arduino.h>          // stub
#include <unity.h>
#include <cstring>
#include <string>

// --- phan Arduino / FreeRTOS ma driver can, stub khong co ---
static uint32_t g_ms = 1000;
static uint32_t millis() { return g_ms; }
#define IRAM_ATTR
typedef int portMUX_TYPE;
#define portMUX_INITIALIZER_UNLOCKED 0
#define portENTER_CRITICAL(m) ((void)(m))
#define portEXIT_CRITICAL(m) ((void)(m))
#define portENTER_CRITICAL_ISR(m) ((void)(m))
#define portEXIT_CRITICAL_ISR(m) ((void)(m))

// --- CODE THAT ---
#include "../../src/motor.cpp"
#include "../../src/encoder.cpp"
#include "../../src/speed_ctrl.cpp"
#include "move_core.h"

// ---------- Mo hinh xe vat ly ----------
struct Wheel {
    int pinFwd, pinRev;   // chan IN lam banh quay tien / lui
    int encA, encB;
    float rpm = 0;
    double frac = 0;      // phan le count
    long total = 0;       // count vat ly (tien +)
};
static Wheel g_left{32, 33, 36, 39};
static Wheel g_right{25, 26, 35, 34};

static int g_sigGpio[6];      // tin hieu MCPWM (timer * 2 + gen) -> GPIO
static float g_sigDuty[6];    // % duty hien tai cua tin hieu
static size_t g_logPos = 0;

static void pumpMcpwmLog() {
    std::vector<std::string>& log = mcpwmLog();
    for (; g_logPos < log.size(); g_logPos++) {
        const char* s = log[g_logPos].c_str();
        char fn[24];
        int u, t, g, n = 0;
        if (sscanf(s, "%23s u%d t%d g%d %n", fn, &u, &t, &g, &n) < 4) continue;
        const char* extra = s + n;
        if (!strcmp(fn, "gpio_init")) {
            int sig, gpio;
            if (sscanf(extra, "sig%d gpio%d", &sig, &gpio) == 2) g_sigGpio[sig] = gpio;
        } else if (!strcmp(fn, "set_duty")) g_sigDuty[t * 2 + g] = (float)strtod(extra, nullptr);
        else if (!strcmp(fn, "signal_low")) g_sigDuty[t * 2 + g] = 0;
        else if (!strcmp(fn, "signal_high")) g_sigDuty[t * 2 + g] = 100;
    }
}

static float pinDuty(int gpio) {
    float d = 0;
    for (int k = 0; k < 6; k++) if (g_sigGpio[k] == gpio) d = g_sigDuty[k];
    return d;
}

// % duty hieu dung tren banh (duong = tien)
static float wheelDrive(const Wheel& w) { pumpMcpwmLog(); return pinDuty(w.pinFwd) - pinDuty(w.pinRev); }

// Dua count vat ly vao unit PCNT dang noi voi 2 chan encoder cua banh (doi A/B -> doi dau).
static void feedEncoder(Wheel& w, long dCount) {
    w.total += dCount;
    for (int u = 0; u < PCNT_UNIT_MAX; u++) {
        PcntStubUnit& p = pcntStub().unit[u];
        if (p.pulse[0] == w.encA && p.ctrl[0] == w.encB) p.count += (int16_t)dCount;
        else if (p.pulse[0] == w.encB && p.ctrl[0] == w.encA) p.count -= (int16_t)dCount;
    }
}

// 1 buoc 20 ms: motor DC don gian (deadband ~18 % duty, ~100 rpm o 50 % duty, tre bac 1), CPR 2040.
static void plantStep(Wheel& w) {
    float d = wheelDrive(w);
    float mag = fabsf(d) > 18.0f ? (fabsf(d) - 14.0f) * 2.8f : 0.0f;
    float target = d >= 0 ? mag : -mag;
    w.rpm += (target - w.rpm) * 0.25f;
    w.frac += w.rpm / 60.0 * 2040.0 * 0.020;
    long whole = (long)w.frac;
    w.frac -= whole;
    feedEncoder(w, whole);
}

static void resetAll() {
    mcpwmLog().clear();
    g_logPos = 0;
    for (int k = 0; k < 6; k++) { g_sigGpio[k] = -1; g_sigDuty[k] = 0; }
    pcntStub() = PcntStub{};
    g_left.rpm = g_right.rpm = 0; g_left.frac = g_right.frac = 0; g_left.total = g_right.total = 0;
    initMotorMCPWM();
    encInit();
    encZero();
    g_ms += 1000;
    speedCtrlInit();
    for (int k = 0; k < 10; k++) { g_ms += 20; speedCtrlTick(); }   // xa bo loc MA ve 0
}

static void runTicks(int n) {
    for (int k = 0; k < n; k++) {
        plantStep(g_left);
        plantStep(g_right);
        g_ms += 20;
        TEST_ASSERT_TRUE(speedCtrlTick());
        if (mcpwmLog().size() > 4000) { pumpMcpwmLog(); mcpwmLog().clear(); g_logPos = 0; }
    }
}

void setUp() { resetAll(); }
void tearDown() {}

// ---------- motor: driveHardware / driveRawDuty ----------
static void test_motor_index() {
    driveHardware(30, 0);
    TEST_ASSERT_TRUE(wheelDrive(g_left) > 10);      // lenh L duong -> banh TRAI vat ly quay TIEN
    TEST_ASSERT_EQUAL_FLOAT(0, wheelDrive(g_right));
    driveHardware(0, 30);
    TEST_ASSERT_EQUAL_FLOAT(0, wheelDrive(g_left));
    TEST_ASSERT_TRUE(wheelDrive(g_right) > 10);     // lenh R duong -> banh PHAI vat ly quay TIEN
    driveHardware(-30, -30);
    TEST_ASSERT_TRUE(wheelDrive(g_left) < -10);
    TEST_ASSERT_TRUE(wheelDrive(g_right) < -10);
    driveRawDuty(100, 0);
    TEST_ASSERT_TRUE(wheelDrive(g_left) > 10);
    TEST_ASSERT_EQUAL_FLOAT(0, wheelDrive(g_right));
    driveRawDuty(0, -100);
    TEST_ASSERT_EQUAL_FLOAT(0, wheelDrive(g_left));
    TEST_ASSERT_TRUE(wheelDrive(g_right) < -10);
    motorStopAll();
    TEST_ASSERT_EQUAL_FLOAT(0, wheelDrive(g_left));
    TEST_ASSERT_EQUAL_FLOAT(0, wheelDrive(g_right));
}

// ---------- encoder: encRead ----------
static void test_encoder_index() {
    int32_t l, r;
    feedEncoder(g_left, 120);                        // quay tay banh TRAI tien
    encRead(l, r);
    TEST_ASSERT_EQUAL_INT32(120, l);
    TEST_ASSERT_EQUAL_INT32(0, r);
    feedEncoder(g_right, -75);                       // quay tay banh PHAI lui
    encRead(l, r);
    TEST_ASSERT_EQUAL_INT32(120, l);
    TEST_ASSERT_EQUAL_INT32(-75, r);
    encZero();
    encRead(l, r);
    TEST_ASSERT_EQUAL_INT32(0, l);
    TEST_ASSERT_EQUAL_INT32(0, r);
}

// ---------- speed_ctrl: vong kin tung banh ----------
static void test_speed_ctrl_index() {
    speedCtrlSetRpm(40, 0);                          // nhu `step L 40`
    runTicks(150);
    TEST_ASSERT_FLOAT_WITHIN(4, 40, g_left.rpm);     // banh TRAI vat ly dat 40 rpm
    TEST_ASSERT_EQUAL_FLOAT(0, g_right.rpm);
    TEST_ASSERT_FLOAT_WITHIN(4, 40, speedCtrlRpmL());
    TEST_ASSERT_FLOAT_WITHIN(0.01f, 0, speedCtrlRpmR());
    TEST_ASSERT_TRUE(speedCtrlPctL() > 0);

    resetAll();
    speedCtrlSetRpm(0, -40);                         // nhu `step R -40`
    runTicks(150);
    TEST_ASSERT_EQUAL_FLOAT(0, g_left.rpm);
    TEST_ASSERT_FLOAT_WITHIN(4, -40, g_right.rpm);   // banh PHAI vat ly lui 40 rpm
    TEST_ASSERT_FLOAT_WITHIN(4, -40, speedCtrlRpmR());
    TEST_ASSERT_FLOAT_WITHIN(0.01f, 0, speedCtrlRpmL());

    resetAll();
    speedCtrlSetOpenPct(0, 25);                      // nhu `jog R 25`
    runTicks(50);
    TEST_ASSERT_EQUAL_INT(0, g_left.total);
    TEST_ASSERT_TRUE(g_right.total > 200);
    int32_t l, r;
    encRead(l, r);
    TEST_ASSERT_EQUAL_INT32(0, l);
    TEST_ASSERT_EQUAL_INT32(g_right.total, r);
}

// ---------- move (t06): fwd / turn qua move_core.h + speed_ctrl ----------
// "vong" = ENC_CPR count (don vi rpm cua speed_ctrl), quang duong theo so do san MM_PER_COUNT_* (kinematics.h)
static constexpr float MM_PER_REV = 0.5f * (MM_PER_COUNT_L * ENC_CPR_L + MM_PER_COUNT_R * ENC_CPR_R);
static constexpr float BASE_MM = WHEEL_BASE_MM;

// Chay 1 lenh nhu tickRun() cua t06_move.cpp. Tra ve so tick; -1 = khong toi dich.
static int runMove(bool turn, float x, float& dLmm, float& dRmm) {
    int sgnL, sgnR;
    moveWheelSigns(turn, x, sgnL, sgnR);
    float target = moveWheelDistMm(turn, x, BASE_MM);
    float mmpcL = MM_PER_COUNT_L, mmpcR = MM_PER_COUNT_R;
    float v = 0;
    for (int k = 0; k < 600; k++) {
        runTicks(1);
        int32_t cl, cr;
        encRead(cl, cr);
        dLmm = cl * mmpcL;
        dRmm = cr * mmpcR;
        float pL = sgnL * dLmm, pR = sgnR * dRmm;
        float rem = target - 0.5f * (pL + pR);
        if (rem <= MOVE_TOL_MM) { speedCtrlOff(); return k; }
        v = moveProfileV(v, 0.020f, MOVE_V_DEFAULT_MM_S, rem);
        float rL, rR;
        moveWheelRpm(v, pL, pR, sgnL, sgnR, MM_PER_REV, 50.5f, rL, rR);
        speedCtrlSetRpm(rL, rR);
    }
    speedCtrlOff();
    return -1;
}

static void test_move_signs() {
    int l, r;
    moveWheelSigns(false, 300, l, r);  TEST_ASSERT_EQUAL_INT(1, l);  TEST_ASSERT_EQUAL_INT(1, r);
    moveWheelSigns(false, -50, l, r);  TEST_ASSERT_EQUAL_INT(-1, l); TEST_ASSERT_EQUAL_INT(-1, r);
    moveWheelSigns(true, 90, l, r);    TEST_ASSERT_EQUAL_INT(-1, l); TEST_ASSERT_EQUAL_INT(1, r);   // CCW: trai lui, phai tien
    moveWheelSigns(true, -90, l, r);   TEST_ASSERT_EQUAL_INT(1, l);  TEST_ASSERT_EQUAL_INT(-1, r);
    TEST_ASSERT_TRUE(moveHeadingDeg(0, 10, 150) > 0);     // banh PHAI di nhieu hon -> quay trai (duong)
    TEST_ASSERT_FLOAT_WITHIN(0.5f, 123.3f, moveWheelDistMm(true, 90, 157));
    // can bang: banh TRAI di truoc 10 mm -> TRAI cham lai, PHAI nhanh len
    float rL, rR;
    moveWheelRpm(120, 20, 10, 1, 1, MM_PER_REV, 50.5f, rL, rR);
    TEST_ASSERT_TRUE(rL < rR);
    TEST_ASSERT_TRUE(rL > 0);
}

static void test_move_fwd_both_wheels() {
    float dL, dR;
    TEST_ASSERT_TRUE(runMove(false, 300, dL, dR) > 0);
    // CA HAI banh vat ly quay tien, quang duong gan bang nhau, count L/R gan bang nhau
    TEST_ASSERT_FLOAT_WITHIN(15, 300, g_left.total * MM_PER_REV / 2040.0f);
    TEST_ASSERT_FLOAT_WITHIN(15, 300, g_right.total * MM_PER_REV / 2040.0f);
    TEST_ASSERT_FLOAT_WITHIN(8, 0, dL - dR);
    TEST_ASSERT_FLOAT_WITHIN(3, 0, moveHeadingDeg(dL, dR, BASE_MM));
}

static void test_move_turn_ccw() {
    float dL, dR;
    TEST_ASSERT_TRUE(runMove(true, 90, dL, dR) > 0);
    TEST_ASSERT_TRUE(g_left.total < -500);           // banh TRAI vat ly lui
    TEST_ASSERT_TRUE(g_right.total > 500);           // banh PHAI vat ly tien
    TEST_ASSERT_FLOAT_WITHIN(6, 90, moveHeadingDeg(dL, dR, BASE_MM));
}

// Tai hien hien tuong 2026-11-12 (move_181238...): kenh PHAI khong co count (motor khong quay / encoder mat tin hieu)
// -> count chi o L, R = 0, pwm R len tran, goc am. Day la loi PHAN CUNG kenh R, khong phai doi chi so.
//
// Ban 1.2.0: tran PWM 40 % da go (TEST_MAX_PCT = 100) nen tich phan phai di xa hon moi den tran -> 60
// tick (1,2 s) chi toi 60,9 %. Giu DUNG dau hieu can bat (PWM chay len TRAN, khong dung giua duong) bang
// cach chay du lau: 240 tick = 4,8 s, vua bang han RUN_LIMIT_MS cua mot lenh t06.
static void test_dead_right_channel_signature() {
    Wheel saved = g_right;
    g_right.pinFwd = g_right.pinRev = -2;            // motor PHAI khong duoc cap
    float dL, dR;
    int sgnL, sgnR;
    moveWheelSigns(false, 300, sgnL, sgnR);
    float v = 0, mmpc = MM_PER_COUNT_L;
    for (int k = 0; k < 240; k++) {
        runTicks(1);
        int32_t cl, cr;
        encRead(cl, cr);
        dL = cl * mmpc; dR = cr * mmpc;
        v = moveProfileV(v, 0.020f, MOVE_V_DEFAULT_MM_S, 300 - 0.5f * (dL + dR));
        float rL, rR;
        moveWheelRpm(v, dL, dR, sgnL, sgnR, MM_PER_REV, 50.5f, rL, rR);
        speedCtrlSetRpm(rL, rR);
    }
    TEST_ASSERT_TRUE(dL > 20);
    TEST_ASSERT_EQUAL_FLOAT(0, dR);
    TEST_ASSERT_EQUAL_FLOAT(TEST_MAX_PCT, speedCtrlPctR());   // chay len TRAN (gio la 100 %, truoc la 40 %)
    TEST_ASSERT_TRUE(moveHeadingDeg(dL, dR, BASE_MM) < -5);
    speedCtrlOff();
    g_right = saved;
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_motor_index);
    RUN_TEST(test_encoder_index);
    RUN_TEST(test_speed_ctrl_index);
    RUN_TEST(test_move_signs);
    RUN_TEST(test_move_fwd_both_wheels);
    RUN_TEST(test_move_turn_ccw);
    RUN_TEST(test_dead_right_channel_signature);
    return UNITY_END();
}
