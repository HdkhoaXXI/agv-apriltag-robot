// test_bumpdir - suy goc can tu huong chuyen dong (khung xe moi 4 cong tac, 2 chan doc).
// Bang day du: 2 ben (L / R) x 5 huong (F / B / CCW / CW / dung yen).
#include <unity.h>
#include <string.h>
#include <initializer_list>
#include "bump_dir_core.h"

void setUp() {}
void tearDown() {}

static const char* spot(bool left, MoveDir d) { return bumpSpotCode(bumpSpotOf(left, d)); }

void test_huong_tu_hai_banh() {
    TEST_ASSERT_TRUE(moveDirOf(30, 30, 0.5f) == MoveDir::FWD);
    TEST_ASSERT_TRUE(moveDirOf(-30, -30, 0.5f) == MoveDir::BACK);
    TEST_ASSERT_TRUE(moveDirOf(-30, 30, 0.5f) == MoveDir::CCW);     // banh trai lui, phai tien = quay TRAI
    TEST_ASSERT_TRUE(moveDirOf(30, -30, 0.5f) == MoveDir::CW);
    TEST_ASSERT_TRUE(moveDirOf(0, 0, 0.5f) == MoveDir::NONE);
    TEST_ASSERT_TRUE(moveDirOf(0, 30, 0.5f) == MoveDir::NONE);      // mot banh dung: khong ro
    TEST_ASSERT_TRUE(moveDirOf(30, 0, 0.5f) == MoveDir::NONE);
    TEST_ASSERT_TRUE(moveDirOf(0.4f, 0.4f, 0.5f) == MoveDir::NONE); // trong vung chet
    TEST_ASSERT_EQUAL_STRING("F", moveDirCode(MoveDir::FWD));
    TEST_ASSERT_EQUAL_STRING("B", moveDirCode(MoveDir::BACK));
    TEST_ASSERT_EQUAL_STRING("CCW", moveDirCode(MoveDir::CCW));
    TEST_ASSERT_EQUAL_STRING("CW", moveDirCode(MoveDir::CW));
    TEST_ASSERT_EQUAL_STRING("0", moveDirCode(MoveDir::NONE));
}

// Bang chot (hinh hoc 4 goc, xem dau bump_dir_core.h): 2 ben x 5 huong.
void test_bang_2_ben_x_5_huong() {
    TEST_ASSERT_EQUAL_STRING("TT", spot(true, MoveDir::FWD));
    TEST_ASSERT_EQUAL_STRING("TP", spot(false, MoveDir::FWD));
    TEST_ASSERT_EQUAL_STRING("ST", spot(true, MoveDir::BACK));
    TEST_ASSERT_EQUAL_STRING("SP", spot(false, MoveDir::BACK));
    TEST_ASSERT_EQUAL_STRING("ST", spot(true, MoveDir::CCW));    // quay trai: goc sau trai quet ve sau
    TEST_ASSERT_EQUAL_STRING("TP", spot(false, MoveDir::CCW));   // quay trai: goc truoc phai quet toi truoc
    TEST_ASSERT_EQUAL_STRING("TT", spot(true, MoveDir::CW));
    TEST_ASSERT_EQUAL_STRING("SP", spot(false, MoveDir::CW));
    TEST_ASSERT_EQUAL_STRING("?", spot(true, MoveDir::NONE));
    TEST_ASSERT_EQUAL_STRING("?", spot(false, MoveDir::NONE));
}

// Moi huong quay chi duoc sinh MOT goc truoc + MOT goc sau, va chung o hai ben khac nhau.
void test_quay_sinh_mot_truoc_mot_sau() {
    for (MoveDir d : {MoveDir::CCW, MoveDir::CW}) {
        const BumpSpot a = bumpSpotOf(true, d), b = bumpSpotOf(false, d);
        TEST_ASSERT_TRUE(bumpSpotFront(a) != bumpSpotFront(b));
        TEST_ASSERT_TRUE(bumpSpotRear(a) != bumpSpotRear(b));
    }
}

void test_luat_nha() {
    // cham phia truoc -> chi cho LUI
    TEST_ASSERT_TRUE(bumpEscape(BumpSpot::TT, BumpSpot::UNKNOWN) == MoveDir::BACK);
    TEST_ASSERT_TRUE(bumpEscape(BumpSpot::TT, BumpSpot::TP) == MoveDir::BACK);
    // cham phia sau -> chi cho TIEN
    TEST_ASSERT_TRUE(bumpEscape(BumpSpot::ST, BumpSpot::UNKNOWN) == MoveDir::FWD);
    TEST_ASSERT_TRUE(bumpEscape(BumpSpot::ST, BumpSpot::SP) == MoveDir::FWD);
    // vua truoc vua sau, hoac khong ro -> khong co duong thoat
    TEST_ASSERT_TRUE(bumpEscape(BumpSpot::ST, BumpSpot::TP) == MoveDir::NONE);
    TEST_ASSERT_TRUE(bumpEscape(BumpSpot::TT, BumpSpot::SP) == MoveDir::NONE);
    TEST_ASSERT_TRUE(bumpEscape(BumpSpot::UNKNOWN, BumpSpot::UNKNOWN) == MoveDir::NONE);
    // quay tai cho KHONG phai duong thoat
    for (MoveDir d : {MoveDir::CCW, MoveDir::CW}) {
        const MoveDir e = bumpEscape(bumpSpotOf(true, d), BumpSpot::UNKNOWN);
        TEST_ASSERT_TRUE(e != MoveDir::CCW && e != MoveDir::CW);
    }
}

void test_nho_huong_trong_cua_200ms() {
    BumpDirMon m;
    TEST_ASSERT_TRUE(bumpDirRecent(m, 1000, 200) == MoveDir::NONE);   // chua co lan nao
    bumpDirNote(m, 1000, MoveDir::FWD);
    bumpDirNote(m, 1050, MoveDir::NONE);                              // dung yen KHONG xoa tri nho
    TEST_ASSERT_TRUE(bumpDirRecent(m, 1200, 200) == MoveDir::FWD);    // dung bang cua
    TEST_ASSERT_TRUE(bumpDirRecent(m, 1201, 200) == MoveDir::NONE);   // qua cua -> khong ro
    bumpDirNote(m, 1300, MoveDir::BACK);
    TEST_ASSERT_TRUE(bumpDirRecent(m, 1400, 200) == MoveDir::BACK);   // huong moi de len huong cu
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_huong_tu_hai_banh);
    RUN_TEST(test_bang_2_ben_x_5_huong);
    RUN_TEST(test_quay_sinh_mot_truoc_mot_sau);
    RUN_TEST(test_luat_nha);
    RUN_TEST(test_nho_huong_trong_cua_200ms);
    return UNITY_END();
}
