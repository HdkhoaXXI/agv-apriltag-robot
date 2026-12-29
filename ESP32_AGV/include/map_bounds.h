// map_bounds.h - gioi han vung chay tren san (che do MAP). Thuan C++ (test: test/test_grid).
// Bien MAP_X_MIN..MAX (tuong that) x MAP_Y_MIN..MAX (gioi han TAM, xu ly nhu tuong) + vat can MAP_OBST_MM[]
// (config.h, hien rong), goc (0, 0) = diem xuat phat.
// Ham tra ve ly do (chuoi) khi KHONG duoc phep, nullptr khi duoc. safety.cpp boc lai theo RUN_MODE_ID.
#pragma once
#include "config.h"

// Diem (mm) nam TRONG (khong tinh canh) hinh chu nhat r da noi moi phia `grow` mm.
inline bool mapRectHit(float x_mm, float y_mm, const MapRect& r, int grow) {
    return x_mm > r.x0 - grow && x_mm < r.x1 + grow && y_mm > r.y0 - grow && y_mm < r.y1 + grow;
}

// Mot ban do: bien + hinh chu nhat khong chay. kMap = ban do dang bien dich; `planbench` (path_plan.cpp) truyen
// ban do gia lap de do thoi gian lap duong xau nhat.
struct MapDef {
    int x0, x1, y0, y1;       // mm
    const MapRect* obst;
    int n;
};
constexpr MapDef kMap{MAP_X_MIN_MM, MAP_X_MAX_MM, MAP_Y_MIN_MM, MAP_Y_MAX_MM, MAP_OBST_MM, MAP_OBST_N};

// Tam xe cach moi tuong >= clear va khong nam trong vat can da noi `clear` mm.
inline const char* mapClearWhyIn(const MapDef& m, float x_mm, float y_mm, int clear) {
    if (x_mm > m.x1 - clear) return "qua gan tuong truoc (x_max)";
    if (x_mm < m.x0 + clear) return "qua gan tuong sau (x_min)";
    if (y_mm > m.y1 - clear) return "qua gan tuong trai (y_max)";
    if (y_mm < m.y0 + clear) return "qua gan tuong phai (y_min)";
    for (int k = 0; k < m.n; k++)
        if (mapRectHit(x_mm, y_mm, m.obst[k], clear)) return "qua gan vat can";
    return nullptr;
}

inline const char* mapClearWhy(float x_mm, float y_mm, int clear) { return mapClearWhyIn(kMap, x_mm, y_mm, clear); }

// Tam xe (mm) co trong vung trong khong: le MAP_MARGIN_MM quanh CA 4 tuong va moi vat can.
inline const char* mapBoundsWhy(float x_mm, float y_mm) { return mapClearWhy(x_mm, y_mm, MAP_MARGIN_MM); }

// Quay tai cho: tam xe phai cach tuong va vat can >= MAP_TURN_CLEAR_MM.
inline const char* mapTurnWhy(float x_mm, float y_mm) { return mapClearWhy(x_mm, y_mm, MAP_TURN_CLEAR_MM); }

// Quay tai cho do NGUOI bam ($TURN,...,TAY): >= MAP_TURN_TAY_MM.
inline const char* mapTurnTayWhy(float x_mm, float y_mm) { return mapClearWhy(x_mm, y_mm, MAP_TURN_TAY_MM); }

// CHUA co odometry (buoc 5b, 6): chi gioi han quang duong 1 lenh di thang (mm, am = lui), coi nhu xe o goc huong +x.
inline const char* mapMoveWhy(float fwd_mm) {
    if (fwd_mm > MAP_NOODOM_FWD_MAX_MM) return "fwd dai hon khoang tu goc toi tuong truoc tru le";
    if (fwd_mm < -MAP_BACK_MAX_MM) return "lui qua gioi han 1 lenh";
    return nullptr;
}
