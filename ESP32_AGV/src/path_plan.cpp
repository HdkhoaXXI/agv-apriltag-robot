// path_plan.cpp - ghep chang (PLAN_AGV_NEW.md A5).
// Nguon: ESP32_AGV_old/include/cfg-webdata.h:59-71. Sua nhe (da duyet trong PLAN):
//   (1) gridW, gridH 10 -> MAX_GRID;
//   (2) moi chang vao segBuf rieng, chi chep khi du cho -> ket qua giong het ban cu nhung khong tran;
//   (3) chang that bai -> huy ca duong (ban cu bo qua ket qua false);
//   (4) giu diem noi lap giua 2 chang va pathIdx = 1;
//   (5) bo clearObstacles() (chuyen sang lenh MAPCLR);
//   (6) them kiem tra diem trong luoi (ban cu ghi ngoai mang neu sai).
#include <string.h>
#include "path_plan.h"
#include "grid.h"

Node pathList[MAX_WAYPOINTS];   // CHUA DUNG: danh cho lenh WP / PLAN (AUDIT_2026-11-13 TODO T2b); GOTO khong qua day
int totalWaypoints = 0;
Node finalPath[FINAL_PATH_MAX];
int finalPathLen = 0;
int pathIdx = 0;
static Node segBuf[MAX_GRID * MAX_GRID];   // 1 chang dai toi da MAX_GRID^2 node

PlanResult planBuild(const Node* pts, int nPts, Node* out, int cap, int& outLen, int& pathIdxOut, int& failSeg) {
    outLen = 0;
    failSeg = -1;
    for (int k = 0; k < nPts; k++) {
        if (pts[k].x < 0 || pts[k].x >= MAX_GRID || pts[k].y < 0 || pts[k].y >= MAX_GRID) {
            failSeg = k;
            return PlanResult::BADARG;
        }
    }

    int finalLen = 0;
    // --- Vong ghep chang: theo cfg-webdata.h:62-68 ---
    for(int i = 0; i < nPts - 1; i++) {
        int segLen = 0;
        // Chạy Wavefront từng chặng (Node A -> Node B)
        if (!planWavefront(pts[i].x, pts[i].y, pts[i+1].x, pts[i+1].y,
                           segBuf, segLen, MAX_GRID, MAX_GRID)) {
            failSeg = i;
            return PlanResult::NOPATH;
        }
        if (finalLen + segLen > cap) {
            failSeg = i;
            return PlanResult::FULL;
        }
        memcpy(&out[finalLen], segBuf, sizeof(Node) * segLen);
        finalLen += segLen;
    }

    outLen = finalLen;
    pathIdxOut = 1;   // cfg-webdata.h:70
    return PlanResult::OK;
}

// O khong duoc dung khi lap duong (!gridPlanOk: ngoai tuong, giao vat can da noi le, tam o sat tuong, o cam quay)
// = chuong ngai. Goi sau moi clearObstacles() (khoi dong, MAPCLR, GOTO).
// Ket qua GIONG HET "moi o khong gridPlanOkIn() -> chan" (test_bigroom so tung o), nhung khong quet o x hinh ba lan:
// gridPlanOk = trong tuong && tam o cach tuong va moi hinh cam >= MAP_TURN_CLEAR_MM, vi hai dieu kien con lai
// (tam cach >= MAP_MARGIN_MM; o khong giao hinh da noi MAP_MARGIN_MM, tuc tam cach >= le + nua o) deu yeu hon.
static_assert(MAP_MARGIN_MM + GRID_CELL_MM / 2 <= MAP_TURN_CLEAR_MM,
              "planBlockMap() gia dinh vung cam quay bao trum vung le; doi hai so nay thi viet lai");

static long floorDiv(long a, long b) { return a >= 0 ? a / b : -((-a + b - 1) / b); }

void planBlockMap(const MapDef& m) {
    constexpr long nua = GRID_CELL_MM / 2, ho = MAP_TURN_CLEAR_MM;
    const int nx = (m.x1 - m.x0) / GRID_CELL_MM, ny = (m.y1 - m.y0) / GRID_CELL_MM;
    for (int i = 0; i < MAX_GRID; i++) {
        const long x = m.x0 + (long)i * GRID_CELL_MM + nua;
        const bool cot = i >= nx || x > m.x1 - ho || x < m.x0 + ho;
        for (int j = 0; j < MAX_GRID; j++) {
            const long y = m.y0 + (long)j * GRID_CELL_MM + nua;
            if (cot || j >= ny || y > m.y1 - ho || y < m.y0 + ho) addObstacle(i, j);
        }
    }
    // Moi hinh: cac o co tam nam TRONG (khong tinh canh) hinh da noi `ho` (mapRectHit).
    for (int k = 0; k < m.n; k++) {
        const MapRect& r = m.obst[k];
        long i0 = floorDiv(r.x0 - ho - m.x0 - nua, GRID_CELL_MM) + 1;
        long i1 = -floorDiv(-(r.x1 + ho - m.x0 - nua), GRID_CELL_MM) - 1;
        long j0 = floorDiv(r.y0 - ho - m.y0 - nua, GRID_CELL_MM) + 1;
        long j1 = -floorDiv(-(r.y1 + ho - m.y0 - nua), GRID_CELL_MM) - 1;
        if (i0 < 0) i0 = 0;
        if (j0 < 0) j0 = 0;
        if (i1 > MAX_GRID - 1) i1 = MAX_GRID - 1;
        if (j1 > MAX_GRID - 1) j1 = MAX_GRID - 1;
        for (long i = i0; i <= i1; i++)
            for (long j = j0; j <= j1; j++) addObstacle((int)i, (int)j);
    }
}
void planBlockOutsideMap() { planBlockMap(kMap); }

// Xau nhat, cong hai pha cua hai ban do gia lap MAX_GRID x MAX_GRID o (can tren cho moi phong):
//   chan = MAP_OBST_MAX hinh cam, hinh nao cung phu ca phong (to moi o MAP_OBST_MAX lan);
//   song = phong trong, quet tu goc toi goc doi dien.
PlanBench planBench(uint32_t (*nowUs)()) {
    static MapRect hinh[MAP_OBST_MAX];
    volatile int canh = MAX_GRID * GRID_CELL_MM;   // volatile: trinh bien dich khong rut gon duoc vong lap
    for (int k = 0; k < MAP_OBST_MAX; k++) hinh[k] = MapRect{0, 0, canh, canh};
    MapDef m{0, canh, 0, canh, hinh, MAP_OBST_MAX};
    PlanBench b{};
    b.obstN = MAP_OBST_MAX;
    const uint32_t t0 = nowUs();
    clearObstacles();
    planBlockMap(m);
    const uint32_t t1 = nowUs();
    m.n = 0;
    clearObstacles();
    planBlockMap(m);
    int len = 0;
    const uint32_t t2 = nowUs();
    const bool ok = planWavefront(1, 1, MAX_GRID - 2, MAX_GRID - 2, segBuf, len, MAX_GRID, MAX_GRID);
    const uint32_t t3 = nowUs();
    b.blockUs = t1 - t0;
    b.waveUs = t3 - t2;
    b.pathLen = ok ? len : 0;
    clearObstacles();                      // planGoto() tu dung lai luoi moi lan; day chi de khong de lai rac
    return b;
}

GotoResult planGoto(long curXmm, long curYmm, long goalXmm, long goalYmm, Node* out, int cap, int& outLen,
                    int& startIdx, int& gi, int& gj) {
    outLen = 0;
    startIdx = 0;
    gi = gj = -1;
    int si, sj;
    if (!gridFromMm(goalXmm, goalYmm, gi, gj) || !gridPlanOk(gi, gj)) return GotoResult::BAD_GOAL;
    if (!gridFromMm(curXmm, curYmm, si, sj) || !gridPlanOk(si, sj)) return GotoResult::BAD_START;
    clearObstacles();
    planBlockOutsideMap();
    Node pts[2];
    pts[0].x = si; pts[0].y = sj;
    pts[1].x = gi; pts[1].y = gj;
    int idx = 0, fail = 0;
    PlanResult r = planBuild(pts, 2, out, cap, outLen, idx, fail);
    if (r == PlanResult::NOPATH || r == PlanResult::BADARG) return GotoResult::NOPATH;
    if (r == PlanResult::FULL) return GotoResult::FULL;
    if (outLen < 1) return GotoResult::NOPATH;
    startIdx = outLen > 1 ? 1 : 0;
    return GotoResult::OK;
}
