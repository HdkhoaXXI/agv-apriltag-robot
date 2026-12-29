// exit_core.h - lenh EXIT: TIEN THANG ra khoi vung sat bien / hinh cam (ban 1.8.3-bien, THU NGHIEM). Thuan C++, test_exit.
// Ban Python cho cung ket qua: pi_map/thoat_bien.py (pi_map/tests/test_thoat_bien.py bien dich chinh file nay de so).
//   khoang cach = tinh rieng tung bien, tung hinh, cung cach mapClearWhyIn() (hinh noi deu, goc vuong);
//   luat        = luc dau >= MAP_MARGIN_MM thi khong duoc < MAP_MARGIN_MM; luc dau < MAP_MARGIN_MM thi khong giam qua EXIT_LOSS_MM;
//   DA RA       = cach moi bien va hinh >= MAP_TURN_CLEAR_MM va dang o o gridPlanOk.
// Don vi mm, rad. Dung double de may tinh va ESP32 cho cung ket luan.
#pragma once
#include <math.h>
#include "accel_core.h"
#include "config.h"
#include "grid.h"
#include "map_bounds.h"
#include "odom_core.h"

constexpr int EXIT_N_MAX = 4 + MAP_OBST_MAX;

// Khoang cach tung hinh theo 4 phia: +x, -x, +y, -y (am = da qua canh do). Khoang cach toi hinh = so LON NHAT:
// < clear <=> mapRectHit(x, y, r, clear).
inline double exitRectGap(double x, double y, const MapRect& r, int& side) {
    const double g[4] = {r.x0 - x, x - r.x1, r.y0 - y, y - r.y1};
    side = 0;
    for (int k = 1; k < 4; k++)
        if (g[k] > g[side]) side = k;
    return g[side];
}

// d[0..3] = bien +x, -x, +y, -y; d[4..] = tung hinh. near4 (tuy chon) = khoang cach nho nhat moi phia. Tra ve so phan tu.
inline int exitDist(const MapDef& m, double x, double y, double* d, double* near4 = nullptr) {
    d[0] = m.x1 - x; d[1] = x - m.x0; d[2] = m.y1 - y; d[3] = y - m.y0;
    if (near4) for (int k = 0; k < 4; k++) near4[k] = d[k];
    const int n = m.n < MAP_OBST_MAX ? m.n : MAP_OBST_MAX;
    for (int k = 0; k < n; k++) {
        int side;
        d[4 + k] = exitRectGap(x, y, m.obst[k], side);
        if (near4 && d[4 + k] < near4[side]) near4[side] = d[4 + k];
    }
    return 4 + n;
}

inline double exitMin(const double* d, int n) {
    double v = d[0];
    for (int k = 1; k < n; k++) if (d[k] < v) v = d[k];
    return v;
}

inline bool exitLawOk(const double* d0, const double* d, int n) {
    for (int k = 0; k < n; k++)
        if (d0[k] >= MAP_MARGIN_MM ? d[k] < MAP_MARGIN_MM : d[k] < d0[k] - EXIT_LOSS_MM) return false;
    return true;
}

inline bool exitOut(const MapDef& m, double x, double y, const double* d, int n) {
    if (exitMin(d, n) < MAP_TURN_CLEAR_MM) return false;
    return gridPlanOkIn(m, (int)floor((x - m.x0) / GRID_CELL_MM), (int)floor((y - m.y0) / GRID_CELL_MM));
}

enum class ExitWhy : uint8_t { OK, ROOM, CLEAR, NARROW, WALL };
inline const char* exitWhyName(ExitWhy w) {
    switch (w) {
        case ExitWhy::OK:     return "OK";
        case ExitWhy::ROOM:   return "ROOM";     // tam xe ngoai khung phong / trong hinh cam
        case ExitWhy::CLEAR:  return "CLEAR";    // da ra roi
        case ExitWhy::NARROW: return "NARROW";   // khe hep / ngo cut: hai phia doi dien cung < MAP_TURN_CLEAR_MM
        case ExitWhy::WALL:   return "WALL";     // huong nay pham luat hoac khong ra duoc trong EXIT_MAX_MM
    }
    return "?";
}

// Vi tri nay co duoc xet thoat khong (chua xet huong).
inline ExitWhy exitPlace(const MapDef& m, double x, double y) {
    double d[EXIT_N_MAX], q[4];
    const int n = exitDist(m, x, y, d, q);
    if (exitMin(d, n) < 0) return ExitWhy::ROOM;
    if (exitOut(m, x, y, d, n)) return ExitWhy::CLEAR;
    if ((q[0] < MAP_TURN_CLEAR_MM && q[1] < MAP_TURN_CLEAR_MM) || (q[2] < MAP_TURN_CLEAR_MM && q[3] < MAP_TURN_CLEAR_MM))
        return ExitWhy::NARROW;
    return ExitWhy::OK;
}

struct ExitRay {
    int out = 0;         // quang toi luc DA RA (0 = khong ra duoc)
    int stop = 0;        // quang du kien se dung (out + phan di them)
    int free = 0;        // quang di duoc ma khong pham luat, toi da EXIT_MAX_MM (dung o out neu ra duoc)
};

// Di thang tu (x, y) theo huong th, thu tung buoc EXIT_STEP_MM.
inline ExitRay exitRay(const MapDef& m, double x, double y, double th) {
    double d0[EXIT_N_MAX], d[EXIT_N_MAX];
    const int n = exitDist(m, x, y, d0);
    const double c = cos(th), s = sin(th);
    ExitRay r;
    for (int k = EXIT_STEP_MM; k <= EXIT_MAX_MM; k += EXIT_STEP_MM) {
        const double px = x + k * c, py = y + k * s;
        exitDist(m, px, py, d);
        if (!exitLawOk(d0, d, n)) break;
        const bool out = exitOut(m, px, py, d, n);
        if (r.out) {
            if (!out || k > r.out + EXIT_EXTRA_MM) break;
            r.stop = k;
            continue;
        }
        r.free = k;
        if (out) r.out = r.stop = k;
    }
    return r;
}

inline ExitWhy exitPlan(const MapDef& m, double x, double y, double th, ExitRay& r) {
    r = ExitRay{};
    const ExitWhy w = exitPlace(m, x, y);
    if (w != ExitWhy::OK) return w;
    r = exitRay(m, x, y, th);
    return r.out ? ExitWhy::OK : ExitWhy::WALL;
}

// ---------------------------------------------------------------- dang chay
enum class ExitStep : uint8_t { RUN, DONE, LAW, DIST, YAW };

struct ExitCore {
    bool active = false;
    double x0 = 0, y0 = 0, d0[EXIT_N_MAX] = {};
    float th0 = 0;            // huong khoa luc nhan lenh
    float vPrev = 0;
    float s = 0, yaw = 0;     // quang da di; lech huong (hien tai - khoa)
    float outAt = -1;         // quang luc DA RA (< 0 = chua)
};

inline void exitStart(ExitCore& c, const MapDef& m, float x, float y, float th) {
    c = ExitCore{};
    c.active = true;
    c.x0 = x; c.y0 = y; c.th0 = th;
    exitDist(m, x, y, c.d0);
}

// Kiem luat bang pose hien tai. Goi moi tick TRUOC khi ra lenh toc do.
inline ExitStep exitCheck(ExitCore& c, const MapDef& m, float x, float y, float th) {
    double d[EXIT_N_MAX];
    const int n = exitDist(m, x, y, d);
    c.s = (float)hypot(x - c.x0, y - c.y0);
    c.yaw = odomWrap(th - c.th0);
    const bool law = exitLawOk(c.d0, d, n), yawOk = fabsf(c.yaw) <= EXIT_YAW_MAX_RAD;
    if (c.outAt < 0) {
        if (!law) return ExitStep::LAW;
        if (c.s > EXIT_MAX_MM) return ExitStep::DIST;
        if (exitOut(m, x, y, d, n)) c.outAt = c.s;
        else return yawOk ? ExitStep::RUN : ExitStep::YAW;
    }
    // Da ra: di them toi da EXIT_EXTRA_MM neu buoc ke con dung luat, con DA RA va con trong EXIT_MAX_MM.
    if (!law || !yawOk || c.s - c.outAt >= EXIT_EXTRA_MM || c.s + EXIT_STEP_MM > EXIT_MAX_MM) return ExitStep::DONE;
    const double px = x + EXIT_STEP_MM * cos((double)th), py = y + EXIT_STEP_MM * sin((double)th);
    exitDist(m, px, py, d);
    return exitLawOk(c.d0, d, n) && exitOut(m, px, py, d, n) ? ExitStep::RUN : ExitStep::DONE;
}

// Toc do cho tick nay: chi tien; w chi du de giu huong (hai banh van cung tien).
inline void exitSpeed(ExitCore& c, float dt, float baseMm, float acc, float dec, float& v, float& w) {
    c.vPrev = accProfileV(c.vPrev, dt, EXIT_V_MM_S, 1.0e6f, acc, dec);
    v = c.vPrev;
    const float lim = MOVE_KC_MAX_FRAC * v * 2.0f / baseMm;
    w = -K_HEAD * c.yaw;
    if (w > lim) w = lim;
    if (w < -lim) w = -lim;
}
