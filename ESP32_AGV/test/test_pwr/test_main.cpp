// test_pwr - dinh dang than khung $PWR (pwr_fmt.h), ban 5.22 ngay 2026-11-24.
// Kiem: 5 truong, 4 TRUONG DAU GIU NGUYEN NGHIA (tuong thich chuong trinh Pi cu doc 4 truong),
// mat INA219 -> 3 truong sau RONG (KHONG phai 0 - Pi khong duoc hieu la pin kiet),
// khong co so do pin 1S -> truong 2 rong, va so am (dong tai hoac nap) in duoc.
#include <string.h>
#include <unity.h>
#include "pwr_fmt.h"

void setUp() {}
void tearDown() {}

static int nField(const char* body) {
    int n = 1;
    for (const char* p = body; *p; p++) if (*p == ',') n++;
    return n;
}

// ---------------------------------------------------------------- 1. du ca 2 nguon
static void test_du_ca_hai() {
    char b[64];
    PwrFields f;
    f.have1s = true;  f.mv1s = 3720;
    f.haveIna = true; f.curMa = 850; f.powMw = 10200; f.mv3s = 12000;
    pwrFormatBody(b, sizeof(b), 12345, f);
    TEST_ASSERT_EQUAL_STRING("PWR,12345,3720,850,10200,12000", b);
    TEST_ASSERT_EQUAL_INT(6, nField(b));          // ten + t_ms + 4 truong so lieu... = 6 truong
}

// ---------------------------------------------------------------- 2. mat INA219 -> 3 truong sau RONG
static void test_mat_ina_truong_rong() {
    char b[64];
    PwrFields f;
    f.have1s = true; f.mv1s = 3500;
    f.haveIna = false;
    f.curMa = 999; f.powMw = 999; f.mv3s = 999;   // gia tri cu KHONG duoc lot ra khung
    pwrFormatBody(b, sizeof(b), 7, f);
    TEST_ASSERT_EQUAL_STRING("PWR,7,3500,,,", b);
    TEST_ASSERT_NULL(strstr(b, "999"));
    TEST_ASSERT_NULL(strstr(b, "0,0"));           // tuyet doi khong gui 0 thay cho "khong co so do"
}

// ---------------------------------------------------------------- 3. tuong thich 4 truong dau
// Chuong trinh Pi cu doc theo chi so: a[1] = pin 1S, a[2] = dong, a[3] = cong suat.
// Truong thu 5 chi la THEM -> cat bo di van la khung cu.
static void test_tuong_thich_4_truong() {
    char b[64];
    PwrFields f;
    f.have1s = true;  f.mv1s = 3680;
    f.haveIna = true; f.curMa = 120; f.powMw = 1450; f.mv3s = 11800;
    pwrFormatBody(b, sizeof(b), 1000, f);
    // 4 truong dau (bo truong thu 5) = dang khung truoc ban 5.22
    const char* last = strrchr(b, ',');
    TEST_ASSERT_NOT_NULL(last);
    char cut[64];
    size_t n = (size_t)(last - b);
    memcpy(cut, b, n);
    cut[n] = '\0';
    TEST_ASSERT_EQUAL_STRING("PWR,1000,3680,120,1450", cut);
    // pin 1S o DUNG truong 2 (khong bi INA219 chiem cho) - day la diem de Pi cu khong doc sai
    TEST_ASSERT_EQUAL_STRING("PWR,1000,3680,120,1450,11800", b);
}

// ---------------------------------------------------------------- 4. khong co so do nao (xe cu)
static void test_khong_co_gi() {
    char b[64];
    PwrFields f;                                   // have1s = false, haveIna = false
    pwrFormatBody(b, sizeof(b), 42, f);
    TEST_ASSERT_EQUAL_STRING("PWR,42,,,,", b);
    TEST_ASSERT_EQUAL_INT(6, nField(b));
}

// ---------------------------------------------------------------- 5. dong am (nap / phanh)
static void test_dong_am() {
    char b[64];
    PwrFields f;
    f.have1s = true;  f.mv1s = 3900;
    f.haveIna = true; f.curMa = -320; f.powMw = -3744; f.mv3s = 11700;
    pwrFormatBody(b, sizeof(b), 55, f);
    TEST_ASSERT_EQUAL_STRING("PWR,55,3900,-320,-3744,11700", b);
}

// ---------------------------------------------------------------- 6. chi co INA219 (chua co ADC 1S)
static void test_chi_ina() {
    char b[64];
    PwrFields f;
    f.have1s = false;
    f.haveIna = true; f.curMa = 1000; f.powMw = 12000; f.mv3s = 12000;
    pwrFormatBody(b, sizeof(b), 9, f);
    TEST_ASSERT_EQUAL_STRING("PWR,9,,1000,12000,12000", b);
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_du_ca_hai);
    RUN_TEST(test_mat_ina_truong_rong);
    RUN_TEST(test_tuong_thich_4_truong);
    RUN_TEST(test_khong_co_gi);
    RUN_TEST(test_dong_am);
    RUN_TEST(test_chi_ina);
    return UNITY_END();
}
