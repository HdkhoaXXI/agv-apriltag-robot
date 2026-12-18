// old_wrap.cpp - goi code CU (CHI DOC qua -I../ESP32_AGV_old/include) de lam golden.
// TU rieng vi header cu `#define MAX_GRID 20` trung ten voi MAX_GRID = 12 cua ban moi.
#include <Arduino.h>   // stub; include truoc de guard chan include lai ben trong namespace
#include "old_wrap.h"

namespace old_impl {
#include "cfg-pathfinder.h"   // ESP32_AGV_old/include/cfg-pathfinder.h (MAX_GRID 20)

// ESP32_AGV_old/src/main.cpp:24-25
int obstacleMap[MAX_GRID][MAX_GRID] = {0};
int waveMap[MAX_GRID][MAX_GRID];

// Bien cua vong ghep chang cu (main.cpp:29-33). finalPath cu chi co 200 phan tu va KHONG kiem tra bien;
// o day cap du lon de so sanh truong hop "khong tran".
static Node pathList[50];
static int totalWaypoints = 0;
static Node finalPath[50 * 400];
static int finalPathLen = 0;
static int pathIdx = 0;
}  // namespace old_impl

static void loadObstacles(const unsigned char* obst) {
    old_impl::clearObstacles();
    if (!obst) return;
    for (int i = 0; i < OLD_TEST_GRID; i++)
        for (int j = 0; j < OLD_TEST_GRID; j++)
            if (obst[i * OLD_TEST_GRID + j]) old_impl::addObstacle(i, j);
}

bool oldPlanWavefront(int sx, int sy, int gx, int gy, const unsigned char* obst, int* xy, int& len) {
    static old_impl::Node path[OLD_TEST_GRID * OLD_TEST_GRID + 1];
    loadObstacles(obst);
    int pathLen = 0;
    bool ok = old_impl::planWavefront(sx, sy, gx, gy, path, pathLen, OLD_TEST_GRID, OLD_TEST_GRID);
    len = pathLen;
    for (int k = 0; k < pathLen; k++) { xy[2 * k] = path[k].x; xy[2 * k + 1] = path[k].y; }
    return ok;
}

void oldBuildFinalPath(const int* pts, int n, int* xy, int& len, int& idx) {
    using namespace old_impl;
    totalWaypoints = 0;
    for (int k = 0; k < n && k < 50; k++) { pathList[totalWaypoints] = {pts[2 * k], pts[2 * k + 1]}; totalWaypoints++; }

    // --- NGUYEN VAN ESP32_AGV_old/include/cfg-webdata.h:59-71 ---
    // Chi doi: gridW, gridH 10 -> OLD_TEST_GRID (12, luoi ban moi); bo isPathRunning / server.send.
    finalPathLen = 0;
    clearObstacles(); // Gọi hàm làm sạch trước khi tính map mới

    for(int i = 0; i < totalWaypoints - 1; i++) {
        int segLen = 0;
        // Chạy Wavefront từng chặng (Node A -> Node B)
        planWavefront(pathList[i].x, pathList[i].y, pathList[i+1].x, pathList[i+1].y,
                     &finalPath[finalPathLen], segLen, OLD_TEST_GRID, OLD_TEST_GRID);
        finalPathLen += segLen;
    }

    pathIdx = 1;
    // --- het doan nguyen van ---

    len = finalPathLen;
    idx = pathIdx;
    for (int k = 0; k < finalPathLen; k++) { xy[2 * k] = finalPath[k].x; xy[2 * k + 1] = finalPath[k].y; }
}
