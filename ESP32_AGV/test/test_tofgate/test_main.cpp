// test_tofgate - duong dung xe ToF chi chot khi LENH la tien (ban 1.5.2).
#include <unity.h>
#include "tof_gate_core.h"

void setUp() {}
void tearDown() {}

static bool step(bool block, float l, float r, int mm) { return tofBlockStep(block, true, mm, tofCmdForward(l, r), 200, 250); }

void test_chi_tien_moi_la_tien() {
    TEST_ASSERT_TRUE(tofCmdForward(30, 30));
    TEST_ASSERT_TRUE(tofCmdForward(20, 45));
    TEST_ASSERT_FALSE(tofCmdForward(-30, 30));
    TEST_ASSERT_FALSE(tofCmdForward(30, -30));
    TEST_ASSERT_FALSE(tofCmdForward(-30, -30));
    TEST_ASSERT_FALSE(tofCmdForward(0, 0));
    TEST_ASSERT_FALSE(tofCmdForward(0, 30));
}

void test_quay_tai_cho_khong_dung() {
    bool b = false;
    for (int k = 0; k < 500; k++) b = step(b, -25.0f, 25.0f, 50);   // vat sat truoc mat, quay 10 s
    TEST_ASSERT_FALSE(b);
    for (int k = 0; k < 500; k++) b = step(b, 25.0f, -25.0f, 50);
    TEST_ASSERT_FALSE(b);
}

void test_tien_thi_dung_va_chot_toi_khi_don_vat() {
    TEST_ASSERT_FALSE(step(false, 30, 30, 200));     // bang nguong: chua dung
    TEST_ASSERT_TRUE(step(false, 30, 30, 199));
    TEST_ASSERT_TRUE(step(true, 0, 0, 199));         // xe da dung: chot giu
    TEST_ASSERT_TRUE(step(true, 0, 0, 249));
    TEST_ASSERT_TRUE(step(true, 0, 0, -1));          // mat so do: giu
    TEST_ASSERT_FALSE(step(true, 0, 0, 250));
}

void test_tat_duong_dung_thi_nha() {
    TEST_ASSERT_FALSE(tofBlockStep(true, false, 50, true, 200, 250));
}

// Sau khi dung vi ToF, vat con truoc mat: quay va lui duoc, tien thi dung ngay (kieu safetyTick).
static bool stops(bool& block, float l, float r, int mm) {
    block = step(block, l, r, mm);
    return tofStopsMotion(block, tofCmdForward(l, r));
}

void test_chot_chi_chan_lenh_tien() {
    bool b = false;
    TEST_ASSERT_TRUE(stops(b, 30, 30, 150));          // dang tien gap vat -> dung
    TEST_ASSERT_FALSE(stops(b, 0, 0, 150));           // da dung: khong con lenh nao bi chan
    TEST_ASSERT_FALSE(stops(b, -25, 25, 150));        // TURN trai
    TEST_ASSERT_FALSE(stops(b, 25, -25, 150));        // TURN phai
    TEST_ASSERT_FALSE(stops(b, -30, -30, 150));       // lui
    TEST_ASSERT_TRUE(b);                              // chot van giu
    TEST_ASSERT_TRUE(stops(b, 30, 30, 150));          // tien lai: dung ngay
    TEST_ASSERT_TRUE(stops(b, 30, 30, 230));          // trong vung tre (200..250): van chan
    TEST_ASSERT_FALSE(stops(b, -25, 25, 400));        // quay ra khoi vat: chot nha
    TEST_ASSERT_FALSE(b);
    TEST_ASSERT_FALSE(stops(b, 30, 30, 400));
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_chi_tien_moi_la_tien);
    RUN_TEST(test_quay_tai_cho_khong_dung);
    RUN_TEST(test_tien_thi_dung_va_chot_toi_khi_don_vat);
    RUN_TEST(test_tat_duong_dung_thi_nha);
    RUN_TEST(test_chot_chi_chan_lenh_tien);
    return UNITY_END();
}
