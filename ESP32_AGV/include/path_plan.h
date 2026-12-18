// path_plan.h - waypoint tu Pi + ghep chang -> finalPath (PLAN_AGV_NEW.md A5). Thuan C++.
#pragma once
#include "map_bounds.h"
#include "pathfinder.h"

enum class PlanResult { OK, BADARG, NOPATH, FULL };

// Ghep chang theo cfg-webdata.h:59-71 (xem path_plan.cpp). Ham thuan, de test:
//  pts[0..nPts-1]: diem (o luoi) - pts[0] la diem dau. out[cap]: ket qua.
//  OK     -> outLen = so node, pathIdx = 1 (giu nguyen ban cu).
//  BADARG -> co diem ngoai luoi (failSeg = chi so diem).
//  NOPATH -> chang failSeg khong co duong (ban cu bo qua; ban moi huy ca duong).
//  FULL   -> khong du cho trong out (ban cu tran mang).
// Loi -> outLen = 0. KHONG goi clearObstacles() (chuyen sang lenh MAPCLR).
PlanResult planBuild(const Node* pts, int nPts, Node* out, int cap, int& outLen, int& pathIdx, int& failSeg);

// Danh dau moi o !gridPlanOk() (grid.h: ngoai tuong / giao vat can da noi le / tam o sat tuong < le / o cam quay tai
// cho) la vat can. Goi sau moi clearObstacles().
// Luu y: planWavefront (nguyen van) khong tu choi diem dau / dich la vat can -> noi nhan diem (planGoto, WP)
// phai tu choi o !gridPlanOk() truoc khi goi planBuild.
void planBlockOutsideMap();

// Lenh GOTO (buoc 8): tu vi tri hien tai (cur, mm) toi TAM O chua (goal, mm). Dat lai ban do vat can tinh
// (clearObstacles + planBlockOutsideMap), chay planBuild 2 diem.
//   OK         -> out[0] = o hien tai, out[outLen - 1] = o dich (gi, gj); startIdx = node dau tien phai di toi
//                 (1; = 0 khi o dich trung o hien tai -> di vao tam o).
//   BAD_GOAL   -> dich ngoai luoi hoac o dich !gridPlanOk()        (NAK RANGE)
//   BAD_START  -> xe dang o ngoai luoi hoac trong o !gridPlanOk()  (NAK STATE)
//   NOPATH / FULL nhu planBuild.
enum class GotoResult { OK, BAD_GOAL, BAD_START, NOPATH, FULL };
GotoResult planGoto(long curXmm, long curYmm, long goalXmm, long goalYmm, Node* out, int cap, int& outLen,
                    int& startIdx, int& gi, int& gj);

// Trang thai duong di dung chung (dinh nghia trong path_plan.cpp)
extern Node pathList[MAX_WAYPOINTS];
extern int totalWaypoints;
extern Node finalPath[FINAL_PATH_MAX];
extern int finalPathLen;
extern int pathIdx;

// Chan (addObstacle) moi o khong lap duong duoc cua ban do `m`; planBlockOutsideMap() = planBlockMap(kMap).
void planBlockMap(const MapDef& m);

// ---------- `planbench` (ban 1.7.0): do thoi gian lap duong XAU NHAT ngay tren ESP32 ----------
constexpr uint32_t PLAN_BENCH_MAX_US = 10000;   // nguong nguoi dung chot 14/12/2026
struct PlanBench {
    uint32_t blockUs, waveUs;   // chan o (planBlockOutsideMap) / song (planWavefront)
    int pathLen, obstN;
};
// nowUs = micros() (test PC truyen dong ho rieng). GHI DE luoi lap duong: khong goi khi dang RUN.
PlanBench planBench(uint32_t (*nowUs)());
