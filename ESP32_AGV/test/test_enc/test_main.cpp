// test_enc - cong don tran PCNT, do RPM, loai mau vo ly, dung-chay lai (enc_core.h).
// Hoi quy loi 2026-11-12: sweep old_t05_speed_bench do -800 rpm o nac 32 % vi ISR doc
// pcnt_get_event_status() (IDF 4.4 tra `status >> 2`) roi so voi PCNT_EVT_H_LIM (bit tho 5) -> khong cong 30 000.
#include <initializer_list>
#include <math.h>
#include <unity.h>
#include "enc_core.h"

void setUp() {}
void tearDown() {}

static constexpr int32_t LIM = 30000;
static constexpr float CPR = 2036.0f;

// Mo phong 1 unit PCNT: bo dem 16 bit tu ve 0 khi cham +-LIM, chot bit tho vao status, ISR cong don.
// buggy = true: ISR kieu cu (nhan status da dich >> 2 roi so voi bit tho) -> mat buoc tran.
struct SimPcnt {
    int32_t hw = 0;
    int32_t acc = 0;
    bool buggy = false;
    void isr(uint32_t rawStatus) {
        if (buggy) {
            uint32_t shifted = rawStatus >> 2;                 // pcnt_get_event_status() cua IDF 4.4
            if (shifted & PCNT_RAW_H_LIM) acc += LIM;          // so voi enum PCNT_EVT_H_LIM = 1 << 5
            if (shifted & PCNT_RAW_L_LIM) acc -= LIM;
        } else {
            acc += encLimitStep(rawStatus, LIM);
        }
    }
    void count(int32_t n) {
        int32_t step = n > 0 ? 1 : -1;
        for (int32_t k = 0; k != n; k += step) {
            hw += step;
            if (hw >= LIM) { hw = 0; isr(PCNT_RAW_H_LIM); }
            else if (hw <= -LIM) { hw = 0; isr(PCNT_RAW_L_LIM); }
        }
    }
    int32_t read() const { return acc + hw; }
};

static void test_limit_step_raw_bits() {
    TEST_ASSERT_EQUAL_INT32(LIM, encLimitStep(PCNT_RAW_H_LIM, LIM));
    TEST_ASSERT_EQUAL_INT32(-LIM, encLimitStep(PCNT_RAW_L_LIM, LIM));
    TEST_ASSERT_EQUAL_INT32(0, encLimitStep(1u << 6, LIM));              // zero_lat
    TEST_ASSERT_EQUAL_INT32(0, encLimitStep(1u << 2 | 1u << 3, LIM));    // thres1/thres0
    TEST_ASSERT_EQUAL_INT32(0, encLimitStep(PCNT_RAW_H_LIM >> 2, LIM));  // gia tri da dich KHONG duoc dung
}

static void test_wrap_forward_backward() {
    SimPcnt p;
    p.count(95000);
    TEST_ASSERT_EQUAL_INT32(95000, p.read());
    p.count(-190000);
    TEST_ASSERT_EQUAL_INT32(-95000, p.read());
}

// Tai hien sweep: moi nac 1 s on dinh + 1 s do; cu 4 nac thi dung (khong count) cho 'go'; cong don > 30 000.
static float sweepMinRpm(bool buggy) {
    SimPcnt p;
    p.buggy = buggy;
    p.count(-500);   // lech xuat phat: tran +30 000 roi vao CUA SO DO cua nac 81 rpm (nhu nac 32 % tren xe)
    float minRpm = 1e9f;
    const float rpms[] = {37, 46, 52, 58, 64, 70, 76, 81, 87, 92, 97, 103};
    int n = 0;
    for (float r : rpms) {
        int32_t perSec = lroundf(r / 60.0f * CPR);
        p.count(perSec);                        // on dinh 1 s
        int32_t c0 = p.read();
        p.count(perSec);                        // do 1 s
        float rpm = rpmFromCounts(p.read() - c0, CPR, 1.0f);
        if (rpm < minRpm) minRpm = rpm;
        if (!buggy) TEST_ASSERT_FLOAT_WITHIN(0.1f, r, rpm);
        if (++n % 4 == 0) p.count(0);           // tam dung cho 'go': khong co count
    }
    return minRpm;
}

static void test_sweep_no_spike_after_fix() { TEST_ASSERT_TRUE(sweepMinRpm(false) > 30.0f); }

static void test_old_isr_reproduces_minus_800() {
    float m = sweepMinRpm(true);
    TEST_ASSERT_TRUE(m < -700.0f && m > -900.0f);   // dung muc -800 rpm da do tren xe
}

// Dung roi chay lai qua vong 20 ms + MA 5 (nhu speedCtrlTick), co tran o giua lan chay lai.
static void test_stop_restart_speed_loop() {
    SimPcnt p;
    p.count(LIM - 3000);                            // gan tran truoc khi bat dau
    MovAvg<5> ma;
    int32_t last = p.read();
    const float dt = 0.02f;
    float maxSeen = -1e9f, minSeen = 1e9f, y = 0;
    auto tick = [&](float rpm) {
        p.count(lroundf(rpm / 60.0f * CPR * dt));
        int32_t c = p.read();
        float raw = rpmFromCounts(c - last, CPR, dt);
        last = c;
        if (!rpmMagnitudeOk(raw, 100.0f)) raw = y;   // speed_ctrl (8)
        y = ma.push(raw);
        if (y > maxSeen) maxSeen = y;
        if (y < minSeen) minSeen = y;
    };
    for (int k = 0; k < 100; k++) tick(80);         // chay 2 s
    for (int k = 0; k < 150; k++) tick(0);          // dung 3 s
    for (int k = 0; k < 100; k++) tick(80);         // chay lai 2 s (qua tran 30 000)
    TEST_ASSERT_TRUE(minSeen > -1.0f);
    TEST_ASSERT_TRUE(maxSeen < 88.0f);
    TEST_ASSERT_FLOAT_WITHIN(5.0f, 80.0f, y);
}

static void test_reject_lost_wrap_sample() {
    MovAvg<5> ma;
    float y = 0;
    for (int k = 0; k < 5; k++) y = ma.push(80.0f);
    float spike = rpmFromCounts(2750 - LIM, CPR, 1.0f);      // mat 30 000 count trong 1 s -> ~-803 rpm
    TEST_ASSERT_TRUE(spike < -800.0f && spike > -810.0f);
    TEST_ASSERT_FALSE(rpmMagnitudeOk(spike, 100.0f));
    if (!rpmMagnitudeOk(spike, 100.0f)) spike = y;
    TEST_ASSERT_FLOAT_WITHIN(0.01f, 80.0f, ma.push(spike));
}

static void test_plausibility_helpers() {
    TEST_ASSERT_TRUE(rpmMagnitudeOk(199.0f, 100.0f));
    TEST_ASSERT_FALSE(rpmMagnitudeOk(201.0f, 100.0f));
    TEST_ASSERT_FALSE(rpmMagnitudeOk(-802.0f, 100.0f));
    TEST_ASSERT_TRUE(rpmSignOk(-0.5f, 20.0f, 1.0f));         // nhieu quanh 0
    TEST_ASSERT_FALSE(rpmSignOk(-5.0f, 20.0f, 1.0f));        // PWM duong ma quay nguoc
    TEST_ASSERT_FALSE(rpmSignOk(5.0f, -20.0f, 1.0f));
    TEST_ASSERT_TRUE(rpmSignOk(-50.0f, 0.0f, 1.0f));         // khong co lenh -> khong xet dau
    TEST_ASSERT_EQUAL_FLOAT(0.0f, rpmFromCounts(100, CPR, 0.0f));
}

// ---------- Cong don bang hieu co dau (2026-11-13) ----------
// Mo phong bo dem phan cung: tu ve 0 khi cham +-lim. KHONG co ISR - chi doc dinh ky.
struct SimHw {
    int32_t lim;
    int32_t hw = 0;
    int64_t truth = 0;
    void count(int32_t n) {
        int32_t step = n > 0 ? 1 : -1;
        for (int32_t k = 0; k != n; k += step) {
            hw += step;
            truth += step;
            if (hw >= lim || hw <= -lim) hw = 0;
        }
    }
};

static void test_wrap_delta_edges() {
    for (int32_t lim : {30000, 32767}) {
        TEST_ASSERT_EQUAL_INT32(0, encWrapDelta(0, 0, lim));
        TEST_ASSERT_EQUAL_INT32(5, encWrapDelta(100, 105, lim));
        TEST_ASSERT_EQUAL_INT32(-5, encWrapDelta(-100, -105, lim));
        TEST_ASSERT_EQUAL_INT32(200, encWrapDelta(-100, 100, lim));           // qua 0, khong tran
        TEST_ASSERT_EQUAL_INT32(1, encWrapDelta((int16_t)(lim - 1), 0, lim)); // cham +lim -> 0
        TEST_ASSERT_EQUAL_INT32(11, encWrapDelta((int16_t)(lim - 1), 10, lim));
        TEST_ASSERT_EQUAL_INT32(-1, encWrapDelta((int16_t)(-lim + 1), 0, lim)); // cham -lim -> 0
        TEST_ASSERT_EQUAL_INT32(-11, encWrapDelta((int16_t)(-lim + 1), -10, lim));
        // tran duong roi dao chieu ngay: +2 (toi lim -> 0), +1, -2 -> hw = -1; that = +1
        TEST_ASSERT_EQUAL_INT32(1, encWrapDelta((int16_t)(lim - 2), -1, lim));
        TEST_ASSERT_EQUAL_INT32(-1, encWrapDelta((int16_t)(-lim + 2), 1, lim));
    }
    // sat +-32767 voi lim = 32767 (gia tri lon nhat PCNT cho phep)
    TEST_ASSERT_EQUAL_INT32(27, encWrapDelta(32760, 20, 32767));
    TEST_ASSERT_EQUAL_INT32(-27, encWrapDelta(-32760, -20, 32767));
    TEST_ASSERT_EQUAL_INT32(6, encWrapDelta(32760, 32766, 32767));
}

static void test_accum_many_wraps() {
    for (int32_t lim : {30000, 32767}) {
        SimHw h{lim};
        EncAccum a;
        for (int k = 0; k < 4000; k++) {          // tien 4000 x 109 = 436 000 count (14 lan tran)
            h.count(109);
            TEST_ASSERT_EQUAL_INT32((int32_t)h.truth, encAccumPoll(a, (int16_t)h.hw, lim));
        }
        TEST_ASSERT_TRUE(a.wraps >= 13);
        for (int k = 0; k < 9000; k++) {          // lui qua 0 toi -545 000
            h.count(-109);
            TEST_ASSERT_EQUAL_INT32((int32_t)h.truth, encAccumPoll(a, (int16_t)h.hw, lim));
        }
        TEST_ASSERT_EQUAL_INT32(436000 - 981000, a.total);
    }
}

// 10 vong `sq 600` lien tiep KHONG reset (loi 2026-11-13: tu vong 2-3 goc encoder nhay +-1274,6 do).
// Moi vong: 4 x (canh 600 mm = 5155 count 2 banh; goc 90 do = 1059 count, 2 banh nguoc chieu). Doc moi 5 ms
// (6 count), xen ke cac khoang 20 ms / 100 ms; rung +-1 count quanh diem dung.
static void test_ten_squares_no_reset() {
    for (int dir = -1; dir <= 1; dir += 2) {
        SimHw L{30000}, R{30000};
        EncAccum aL, aR;
        uint32_t rnd = 12345;
        auto poll = [&]() {
            encAccumPoll(aL, (int16_t)L.hw, 30000);
            encAccumPoll(aR, (int16_t)R.hw, 30000);
        };
        auto move = [&](int32_t nL, int32_t nR) {
            int32_t doneL = 0, doneR = 0;
            while (doneL != nL || doneR != nR) {
                rnd = rnd * 1664525u + 1013904223u;
                int32_t chunk = (rnd >> 28) == 0 ? 120 : ((rnd >> 28) < 4 ? 24 : 6);   // 100 ms / 20 ms / 5 ms
                int32_t sL = nL - doneL, sR = nR - doneR;
                if (sL > chunk) sL = chunk;
                if (sL < -chunk) sL = -chunk;
                if (sR > chunk) sR = chunk;
                if (sR < -chunk) sR = -chunk;
                L.count(sL); R.count(sR);
                doneL += sL; doneR += sR;
                poll();
            }
            L.count(1); R.count(-1); poll(); L.count(-1); R.count(1); poll();   // rung quanh diem dung
        };
        for (int lap = 0; lap < 10; lap++) {
            for (int k = 0; k < 4; k++) {
                move(5155, 5155);
                move(-dir * 1059, dir * 1059);
            }
            TEST_ASSERT_EQUAL_INT32((int32_t)L.truth, aL.total);
            TEST_ASSERT_EQUAL_INT32((int32_t)R.truth, aR.total);
        }
        TEST_ASSERT_EQUAL_INT32(10 * 4 * (5155 - dir * 1059), aL.total);
        TEST_ASSERT_EQUAL_INT32(10 * 4 * (5155 + dir * 1059), aR.total);
        TEST_ASSERT_TRUE(aL.wraps >= 5 && aR.wraps >= 5);
    }
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_limit_step_raw_bits);
    RUN_TEST(test_wrap_forward_backward);
    RUN_TEST(test_sweep_no_spike_after_fix);
    RUN_TEST(test_old_isr_reproduces_minus_800);
    RUN_TEST(test_stop_restart_speed_loop);
    RUN_TEST(test_reject_lost_wrap_sample);
    RUN_TEST(test_plausibility_helpers);
    RUN_TEST(test_wrap_delta_edges);
    RUN_TEST(test_accum_many_wraps);
    RUN_TEST(test_ten_squares_no_reset);
    return UNITY_END();
}
