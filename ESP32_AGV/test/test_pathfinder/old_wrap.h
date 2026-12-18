// old_wrap.h - giao dien toi code cu (khong lo kieu Node / MAX_GRID cu ra ngoai).
#pragma once

// Ma cu khai bao mang 20 x 20: so golden tren dung luoi do; luoi moi lon hon thi phan ngoai bi chan (loadNew).
constexpr int OLD_TEST_GRID = 20;

// obst: mang OLD_TEST_GRID x OLD_TEST_GRID (obst[i*20+j] != 0 -> vat can) hoac nullptr.
// xy: [x0, y0, x1, y1, ...]. Tra ve ket qua planWavefront cu.
bool oldPlanWavefront(int sx, int sy, int gx, int gy, const unsigned char* obst, int* xy, int& len);

// pts: [x0, y0, ...] n diem. Chay vong ghep chang cu (khong vat can, nhu ban cu luon clearObstacles()).
void oldBuildFinalPath(const int* pts, int n, int* xy, int& len, int& idx);
