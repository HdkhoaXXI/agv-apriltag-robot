// test_expect - bo dem "diem ky vong thay the" (luat R.P.V; expect_core.h, FINALFIX muc 1, 2026-11-28).
// Kiem: danh sach diem (them / bot / khong xoa duoc diem cuoi / tran 8 diem / chi so ngoai luoi),
// hang rao gia tri go tay (T_cho 500..10000 ms, N 1..5), T_cho tinh TU LUC du dieu kien dung yen,
// POSE duoc ap -> bo dem = 0 va di tiep ngay, het han -> bo dem + 1 va VAN di tiep, bo dem >= N -> chan,
// STOP thoi cho ma khong dem, va goi / mo goi khoi NVS (ke ca khoi la / phien ban la).
// Moi con so lay TU HANG SO trong config.h, khong viet cung.
#include <string.h>
#include <unity.h>

#include "expect_core.h"

void setUp() {}
void tearDown() {}

// ---------------------------------------------------------------- danh sach diem
static void test_mac_dinh_la_o_5_1() {
    ExpectCfg c;
    TEST_ASSERT_EQUAL_UINT32(NOFIX_WAIT_MS_DEF, c.waitMs);
    TEST_ASSERT_EQUAL_INT(NOFIX_N_DEF, c.n);
    TEST_ASSERT_EQUAL_INT(1, c.nPts);
    TEST_ASSERT_TRUE(expectHas(c, NOFIX_PT_I_DEF, NOFIX_PT_J_DEF));
    TEST_ASSERT_FALSE(expectHas(c, 6, 4));
    TEST_ASSERT_TRUE(expectCfgValid(c));
}

static void test_them_bot_diem() {
    ExpectCfg c;
    TEST_ASSERT_TRUE(expectAddPt(c, 6, 4));
    TEST_ASSERT_EQUAL_INT(2, c.nPts);
    TEST_ASSERT_TRUE(expectHas(c, 6, 4));
    TEST_ASSERT_FALSE(expectAddPt(c, 6, 4));              // trung
    TEST_ASSERT_FALSE(expectAddPt(c, MAX_GRID, 0));       // ngoai luoi
    TEST_ASSERT_FALSE(expectAddPt(c, 0, -1));
    TEST_ASSERT_TRUE(expectDelPt(c, NOFIX_PT_I_DEF, NOFIX_PT_J_DEF));
    TEST_ASSERT_EQUAL_INT(1, c.nPts);
    TEST_ASSERT_TRUE(expectHas(c, 6, 4));                 // phan tu con lai duoc don len dung
}

// KHONG CO LENH TAT HAN LUAT: diem cuoi cung khong xoa duoc.
static void test_khong_xoa_duoc_diem_cuoi() {
    ExpectCfg c;
    TEST_ASSERT_EQUAL_INT(1, c.nPts);
    TEST_ASSERT_FALSE(expectDelPt(c, NOFIX_PT_I_DEF, NOFIX_PT_J_DEF));
    TEST_ASSERT_EQUAL_INT(1, c.nPts);
    TEST_ASSERT_TRUE(expectHas(c, NOFIX_PT_I_DEF, NOFIX_PT_J_DEF));
}

static void test_tran_so_diem() {
    ExpectCfg c;
    int i = 0, j = 0;
    while (c.nPts < NOFIX_PTS_MAX) {
        if (++i >= MAX_GRID) { i = 0; j++; }
        if (expectHas(c, i, j)) continue;
        TEST_ASSERT_TRUE(expectAddPt(c, i, j));
    }
    TEST_ASSERT_EQUAL_INT(NOFIX_PTS_MAX, c.nPts);
    TEST_ASSERT_FALSE(expectAddPt(c, MAX_GRID - 1, MAX_GRID - 1));   // da day
    TEST_ASSERT_TRUE(expectCfgValid(c));
}

// ---------------------------------------------------------------- hang rao gia tri go tay
static void test_hang_rao_t_cho_va_n() {
    TEST_ASSERT_TRUE(expectWaitOk((long)NOFIX_WAIT_MS_MIN));
    TEST_ASSERT_TRUE(expectWaitOk((long)NOFIX_WAIT_MS_MAX));
    TEST_ASSERT_TRUE(expectWaitOk((long)NOFIX_WAIT_MS_DEF));
    TEST_ASSERT_FALSE(expectWaitOk((long)NOFIX_WAIT_MS_MIN - 1));
    TEST_ASSERT_FALSE(expectWaitOk((long)NOFIX_WAIT_MS_MAX + 1));
    TEST_ASSERT_FALSE(expectWaitOk(0));
    TEST_ASSERT_TRUE(expectNOk(NOFIX_N_MIN));
    TEST_ASSERT_TRUE(expectNOk(NOFIX_N_MAX));
    TEST_ASSERT_FALSE(expectNOk(0));                      // 0 se la "tat luat" -> bi chan
    TEST_ASSERT_FALSE(expectNOk(NOFIX_N_MAX + 1));
    ExpectCfg c;
    c.waitMs = NOFIX_WAIT_MS_MAX + 1;
    TEST_ASSERT_FALSE(expectCfgValid(c));
    c = ExpectCfg{};
    c.n = 0;
    TEST_ASSERT_FALSE(expectCfgValid(c));
}

// ---------------------------------------------------------------- may trang thai cho
// Mo phong nav: chay tu t0 den t1 (buoc CTRL_PERIOD_MS), tra ve ket qua KHAC WAITING dau tien (hoac NONE).
struct WaitRun {
    ExpectRes res = ExpectRes::NONE;
    uint32_t at = 0;
    uint32_t ticks = 0;
};

static WaitRun run(ExpectState& s, const ExpectCfg& c, uint32_t t0, uint32_t t1, bool still) {
    WaitRun r;
    for (uint32_t t = t0; t <= t1; t += CTRL_PERIOD_MS) {
        ExpectRes x = expectStep(s, c, t, still);
        r.ticks++;
        if (x != ExpectRes::WAITING) { r.res = x; r.at = t; return r; }
    }
    r.res = ExpectRes::WAITING;
    r.at = t1;
    return r;
}

static void test_khong_xet_o_ngoai_danh_sach() {
    ExpectCfg c;
    ExpectState s;
    TEST_ASSERT_FALSE(expectHas(c, 6, 4));                // nav se KHONG goi expectArrive()
    TEST_ASSERT_FALSE(s.waiting);
    TEST_ASSERT_EQUAL(ExpectRes::NONE, expectStep(s, c, 1000, true));
    TEST_ASSERT_EQUAL_UINT8(0, s.miss);
}

// T_cho tinh TU LUC du dieu kien dung yen: xe con dao 5 s thi dong ho CHUA chay.
static void test_t_cho_tinh_tu_luc_dung_yen() {
    ExpectCfg c;
    ExpectState s;
    expectArrive(s);
    WaitRun a = run(s, c, 0, 5000, false);                // chua dung yen
    TEST_ASSERT_EQUAL(ExpectRes::WAITING, a.res);
    TEST_ASSERT_FALSE(s.armed);
    TEST_ASSERT_EQUAL_UINT8(0, s.miss);
    WaitRun b = run(s, c, 5000, 5000 + 2 * c.waitMs, true);
    TEST_ASSERT_EQUAL(ExpectRes::MISSED, b.res);
    TEST_ASSERT_TRUE(b.at >= 5000 + c.waitMs);            // dem du T_cho KE TU 5000 ms
    TEST_ASSERT_TRUE(b.at < 5000 + c.waitMs + 2 * CTRL_PERIOD_MS);
    TEST_ASSERT_EQUAL_UINT8(1, s.miss);
    TEST_ASSERT_FALSE(s.waiting);                         // di tiep (KHONG dung xe o day)
}

static void test_pose_duoc_ap_xoa_bo_dem_va_di_tiep_ngay() {
    ExpectCfg c;
    ExpectState s;
    s.miss = 1;
    expectArrive(s);
    (void)run(s, c, 0, c.waitMs / 2, true);               // dang cho
    TEST_ASSERT_TRUE(s.waiting);
    expectOnFix(s);                                       // POSE SET / BLEND
    TEST_ASSERT_EQUAL_UINT8(0, s.miss);
    TEST_ASSERT_EQUAL(ExpectRes::CLEARED, expectStep(s, c, c.waitMs / 2 + CTRL_PERIOD_MS, true));
    TEST_ASSERT_FALSE(s.waiting);
    TEST_ASSERT_FALSE(expectBlocked(s, c));
}

// POSE duoc ap khi dang PAUSE / READY (khong trong trang thai cho) cung xoa bo dem.
static void test_pose_khi_pause_xoa_bo_dem() {
    ExpectCfg c;
    ExpectState s;
    s.miss = (uint8_t)c.n;
    TEST_ASSERT_TRUE(expectBlocked(s, c));
    expectOnFix(s);
    TEST_ASSERT_EQUAL_UINT8(0, s.miss);
    TEST_ASSERT_FALSE(expectBlocked(s, c));
}

static void test_dem_den_n_thi_chan() {
    ExpectCfg c;
    ExpectState s;
    uint32_t t = 0;
    for (int k = 1; k <= (int)c.n; k++) {
        expectArrive(s);
        WaitRun r = run(s, c, t, t + 2 * c.waitMs, true);
        TEST_ASSERT_EQUAL(ExpectRes::MISSED, r.res);
        TEST_ASSERT_EQUAL_UINT8((uint8_t)k, s.miss);
        t = r.at + CTRL_PERIOD_MS;
        TEST_ASSERT_EQUAL(k >= (int)c.n, expectBlocked(s, c));   // chi chan khi du N lan
    }
    TEST_ASSERT_TRUE(expectBlocked(s, c));
}

static void test_n_1_chan_ngay_lan_dau() {
    ExpectCfg c;
    c.n = NOFIX_N_MIN;
    ExpectState s;
    expectArrive(s);
    TEST_ASSERT_EQUAL(ExpectRes::MISSED, run(s, c, 0, 2 * c.waitMs, true).res);
    TEST_ASSERT_TRUE(expectBlocked(s, c));
}

static void test_stop_thoi_cho_khong_dem() {
    ExpectCfg c;
    ExpectState s;
    expectArrive(s);
    (void)run(s, c, 0, c.waitMs / 2, true);
    expectCancel(s);
    TEST_ASSERT_FALSE(s.waiting);
    TEST_ASSERT_EQUAL_UINT8(0, s.miss);
    TEST_ASSERT_EQUAL(ExpectRes::NONE, expectStep(s, c, 10000, true));
}

// Dong ho millis() tran: (uint32_t)(now - t0) van dung.
static void test_tran_millis() {
    ExpectCfg c;
    ExpectState s;
    uint32_t t0 = 0xFFFFFFFFu - c.waitMs / 2;
    expectArrive(s);
    TEST_ASSERT_EQUAL(ExpectRes::WAITING, expectStep(s, c, t0, true));
    TEST_ASSERT_TRUE(s.armed);
    TEST_ASSERT_EQUAL(ExpectRes::WAITING, expectStep(s, c, t0 + c.waitMs - 1, true));
    TEST_ASSERT_EQUAL(ExpectRes::MISSED, expectStep(s, c, t0 + c.waitMs, true));
}

// ---------------------------------------------------------------- goi / mo goi NVS
static void test_goi_mo_goi() {
    ExpectCfg c;
    c.waitMs = NOFIX_WAIT_MS_MAX;
    c.n = (uint8_t)NOFIX_N_MAX;
    TEST_ASSERT_TRUE(expectAddPt(c, 9, 6));
    TEST_ASSERT_TRUE(expectAddPt(c, 1, 1));
    ExpectBlob b;
    memset(&b, 0, sizeof(b));
    expectPack(c, b);
    ExpectCfg out;
    TEST_ASSERT_TRUE(expectUnpack(b, out));
    TEST_ASSERT_EQUAL_UINT32(c.waitMs, out.waitMs);
    TEST_ASSERT_EQUAL_INT(c.n, out.n);
    TEST_ASSERT_EQUAL_INT(c.nPts, out.nPts);
    for (int k = 0; k < c.nPts; k++) {
        TEST_ASSERT_EQUAL_INT(c.pt[k].i, out.pt[k].i);
        TEST_ASSERT_EQUAL_INT(c.pt[k].j, out.pt[k].j);
    }
}

static void test_mo_goi_khoi_la_bi_loai() {
    ExpectBlob b;
    memset(&b, 0, sizeof(b));                 // ver = 0, nPts = 0
    ExpectCfg c;
    TEST_ASSERT_FALSE(expectUnpack(b, c));

    expectPack(ExpectCfg{}, b);
    b.ver = (uint8_t)(EXPECT_BLOB_VER + 1);   // phien ban la
    TEST_ASSERT_FALSE(expectUnpack(b, c));

    expectPack(ExpectCfg{}, b);
    b.waitMs = 10;                            // ngoai khoang
    TEST_ASSERT_FALSE(expectUnpack(b, c));

    expectPack(ExpectCfg{}, b);
    b.nPts = NOFIX_PTS_MAX + 1;
    TEST_ASSERT_FALSE(expectUnpack(b, c));

    expectPack(ExpectCfg{}, b);
    b.ij[0] = (int8_t)MAX_GRID;               // chi so ngoai luoi
    TEST_ASSERT_FALSE(expectUnpack(b, c));

    expectPack(ExpectCfg{}, b);               // khoi dung -> phai nhan
    TEST_ASSERT_TRUE(expectUnpack(b, c));
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_mac_dinh_la_o_5_1);
    RUN_TEST(test_them_bot_diem);
    RUN_TEST(test_khong_xoa_duoc_diem_cuoi);
    RUN_TEST(test_tran_so_diem);
    RUN_TEST(test_hang_rao_t_cho_va_n);
    RUN_TEST(test_khong_xet_o_ngoai_danh_sach);
    RUN_TEST(test_t_cho_tinh_tu_luc_dung_yen);
    RUN_TEST(test_pose_duoc_ap_xoa_bo_dem_va_di_tiep_ngay);
    RUN_TEST(test_pose_khi_pause_xoa_bo_dem);
    RUN_TEST(test_dem_den_n_thi_chan);
    RUN_TEST(test_n_1_chan_ngay_lan_dau);
    RUN_TEST(test_stop_thoi_cho_khong_dem);
    RUN_TEST(test_tran_millis);
    RUN_TEST(test_goi_mo_goi);
    RUN_TEST(test_mo_goi_khoi_la_bi_loai);
    return UNITY_END();
}
