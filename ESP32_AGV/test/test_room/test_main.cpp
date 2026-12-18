// test_room - PHONG NAP KEM (ban 1.6.0): phong MAC DINH phai cho hang so Y HET ban 1.5.2.
//
// Chay khong co include/config_room.h: kiem gia tri mac dinh trong config.h.
// Chay KHI CO config_room.h cua phong "macdinh" (AGV Map sinh ra, dung de build fm1.6.0-macdinh):
// cung file test nay phai van DAT - do la dinh nghia cua "ban macdinh khong doi gi so voi 1.5.2".
#include <unity.h>
#include <string.h>
#include "config.h"
#include "grid.h"
#include "map_bounds.h"

void setUp() {}
void tearDown() {}

// So nguyen van cua ban 1.5.2 (include/config.h truoc khi co phong nap kem) - KHONG lay tu ROOM_*.
static const int FM152_X_MIN = -1510, FM152_X_MAX = 1355;
static const int FM152_Y_MIN = -1000, FM152_Y_MAX = 1200;
static const int FM152_CELLS_X = 11, FM152_CELLS_Y = 8, FM152_CELL_MM = 250;
static const int FM152_MARGIN = 200, FM152_TURN_CLEAR = 350, FM152_OBST_N = 0;
static const unsigned long FM152_NOODOM_RUN_MS = 5700;

static void test_bien_va_le_giong_fm152() {
    TEST_ASSERT_EQUAL_INT(FM152_X_MIN, MAP_X_MIN_MM);
    TEST_ASSERT_EQUAL_INT(FM152_X_MAX, MAP_X_MAX_MM);
    TEST_ASSERT_EQUAL_INT(FM152_Y_MIN, MAP_Y_MIN_MM);
    TEST_ASSERT_EQUAL_INT(FM152_Y_MAX, MAP_Y_MAX_MM);
    TEST_ASSERT_EQUAL_INT(FM152_CELL_MM, GRID_CELL_MM);
    TEST_ASSERT_EQUAL_INT(FM152_CELLS_X, MAP_CELLS_X);
    TEST_ASSERT_EQUAL_INT(FM152_CELLS_Y, MAP_CELLS_Y);
    TEST_ASSERT_EQUAL_INT(FM152_MARGIN, MAP_MARGIN_MM);
    TEST_ASSERT_EQUAL_INT(FM152_TURN_CLEAR, MAP_TURN_CLEAR_MM);
    TEST_ASSERT_EQUAL_INT(FM152_OBST_N, MAP_OBST_N);
    TEST_ASSERT_EQUAL_UINT32(FM152_NOODOM_RUN_MS, (uint32_t)MAP_NOODOM_RUN_MS);
    TEST_ASSERT_EQUAL_INT(FM152_X_MAX - FM152_MARGIN, MAP_NOODOM_FWD_MAX_MM);
}

// 54 o lap duong, 70 o dung duoc, goc (0, 0) o o (6, 4) - y het ban do chinh thuc 2026-11-14.
static void test_so_o_giong_fm152() {
    int dung = 0, lap = 0;
    for (int i = 0; i < MAX_GRID; i++)
        for (int j = 0; j < MAX_GRID; j++) {
            if (gridUsable(i, j)) dung++;
            if (gridPlanOk(i, j)) lap++;
        }
    TEST_ASSERT_EQUAL_INT(70, dung);
    TEST_ASSERT_EQUAL_INT(54, lap);
    int i = -1, j = -1;
    TEST_ASSERT_TRUE(gridFromMm(0, 0, i, j));
    TEST_ASSERT_EQUAL_INT(6, i);
    TEST_ASSERT_EQUAL_INT(4, j);
}

// Ten phong mac dinh; ma khung chi la chuoi firmware mang theo, khong tinh gi tu no.
static void test_ten_phong() {
    TEST_ASSERT_EQUAL_STRING("macdinh", ROOM_NAME);
    TEST_ASSERT_EQUAL_INT(8, (int)strlen(ROOM_HASH));
    TEST_ASSERT_TRUE(MAP_OBST_N <= MAP_OBST_MAX);
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_bien_va_le_giong_fm152);
    RUN_TEST(test_so_o_giong_fm152);
    RUN_TEST(test_ten_phong);
    return UNITY_END();
}
