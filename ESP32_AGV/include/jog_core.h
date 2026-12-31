// jog_core.h - lenh JOG: NHAN GIU DE LAI TAY (ban 1.8.6-giu, THU NGHIEM). Thuan C++, test_jog.
//   $JOG,seq,<F|B|L|R>,<ma_giu>  nhip cua mot lan giu nut (Pi chuyen tiep nhip cua trang, ~100 ms/lan)
//   $JOG,seq,0,<ma_giu>          tha nut: giam toc theo dec roi dung
// Mot lan giu chi song khi con nhip moi (JOG_HB_MS). Da ket thuc vi BAT KY ly do gi thi ma do chet han: nhip toi muon cua
// no bi tra NAK END, phai tha ra nhan lai (ma moi). Khong dua vao web: moi luat o day xet bang so do cua xe.
//
// CAN (cong tac cham): can truoc va can sau CUNG BEN dung chung mot chan (GPIO35 trai, GPIO21 phai). Mot can dang bi ep thi
// chan do da LOW san, nen KHONG THE phat hien can kia cung ben bi ep them. Vi vay lan giu "thoat can" chi di thang ra xa goc
// cham, JOG_SLOW_MM_S va toi da JOG_ESC_MM; khong biet goc nao cham thi cam moi huong (safety.cpp safetyJogWhy).
#pragma once
#include <math.h>
#include <stdint.h>
#include "accel_core.h"
#include "config.h"
#include "map_bounds.h"
#include "odom_core.h"

enum class JogDir : uint8_t { NONE = 0, F, B, L, R };

inline JogDir jogDirOf(const char* s) {
    if (!s || !s[0] || s[1]) return JogDir::NONE;
    switch (s[0]) {
        case 'F': return JogDir::F;
        case 'B': return JogDir::B;
        case 'L': return JogDir::L;       // quay trai = nguoc chieu kim dong ho
        case 'R': return JogDir::R;
        default:  return JogDir::NONE;
    }
}
inline const char* jogDirCode(JogDir d) {
    switch (d) {
        case JogDir::F: return "F";
        case JogDir::B: return "B";
        case JogDir::L: return "L";
        case JogDir::R: return "R";
        default:        return "0";
    }
}
inline bool jogTurn(JogDir d) { return d == JogDir::L || d == JogDir::R; }

struct JogCore {
    bool active = false;      // con dang chay (ke ca luc giam toc sau khi tha)
    bool rel = false;         // da tha / het gio: dang giam toc
    bool esc = false;         // lan giu thoat can: cham, toi da JOG_ESC_MM
    uint16_t id = 0;
    int32_t dead = -1;        // ma cua lan giu da ket thuc gan nhat
    JogDir dir = JogDir::NONE;    // huong dang yeu cau
    JogDir run = JogDir::NONE;    // huong banh dang quay that (khac `dir` khi vua doi huong: ve 0 truoc)
    uint32_t t0 = 0, tLast = 0;
    float u = 0;              // toc do banh dang dat [mm/s], >= 0
    float dist = 0, yaw = 0;  // da di [mm], da quay [rad] trong lan giu nay
    float thPrev = 0, thHold = 0;
    const char* why = "OK";   // ly do ket thuc khi giam toc xong
};

enum class JogRx : uint8_t { REFRESH, START, END, DIR };
// Nhip vua nhan thuoc lan giu nao. START = lan giu moi, noi goi phai xet dieu kien roi goi jogStart / jogRefuse.
inline JogRx jogRx(JogCore& c, uint16_t id, JogDir d, uint32_t now) {
    if (c.dead == id) return JogRx::END;
    if (!c.active || c.id != id) return JogRx::START;
    if (d != c.dir) return JogRx::DIR;
    c.tLast = now;
    return JogRx::REFRESH;
}

// Bat dau giam toc. Ma giu chet ngay tu day.
inline void jogRelease(JogCore& c, const char* why) {
    if (!c.active || c.rel) return;
    c.rel = true;
    c.why = why;
    c.dead = c.id;
}
inline void jogRelId(JogCore& c, uint16_t id) {
    if (c.active && c.id == id) jogRelease(c, "OK");
    else if (!c.active) c.dead = id;           // lenh tha toi TRUOC nhip dau: nhip do cung phai bi bo
}
// Tu choi lan giu moi: ma nay chet luon (het nguyen nhan cung phai tha ra nhan lai); lan giu cu (neu con) thi giam toc.
inline void jogRefuse(JogCore& c, uint16_t id) {
    jogRelease(c, "OK");
    c.dead = id;
}
inline void jogStart(JogCore& c, uint16_t id, JogDir d, bool esc, float th, uint32_t now) {
    const bool chay = c.active && c.u > 0;      // doi huong khi chua dung han: giu toc do dang co de giam ve 0 truoc
    const float u = chay ? c.u : 0, hold = c.thHold;
    const JogDir run = chay ? c.run : d;
    const int32_t dead = c.active ? (int32_t)c.id : c.dead;
    c = JogCore{};
    c.active = true;
    c.id = id; c.dead = dead; c.dir = d; c.run = run; c.esc = esc; c.u = u;
    c.t0 = c.tLast = now;
    c.thPrev = th;
    c.thHold = chay ? hold : th;
}
inline void jogKill(JogCore& c) {               // dong co da ngat
    if (c.active) c.dead = c.id;
    c.active = false;
    c.u = 0;
}

// Pose bi SUA (khong phai xe quay).
inline void jogRebase(JogCore& c, float dth, float th) { c.thHold = odomWrap(c.thHold + dth); c.thPrev = th; }
inline void jogTrack(JogCore& c, float th, float vMmS, float dt) {
    c.yaw += odomWrap(th - c.thPrev);
    c.thPrev = th;
    c.dist += fabsf(vMmS) * dt;
}

// ---------------------------------------------------------------- bien
// Khoang cach tam xe toi canh / hinh thu k (k < 4: +x, -x, +y, -y), cung cach mapClearWhyIn() (hinh noi deu, goc vuong).
inline float jogGap(const MapDef& m, int k, float x, float y) {
    switch (k) {
        case 0: return m.x1 - x;
        case 1: return x - m.x0;
        case 2: return m.y1 - y;
        case 3: return y - m.y0;
    }
    const MapRect& r = m.obst[k - 4];
    const float a = r.x0 - x > x - r.x1 ? r.x0 - x : x - r.x1, b = r.y0 - y > y - r.y1 ? r.y0 - y : y - r.y1;
    return a > b ? a : b;
}
// Di thang theo huong `th`: quang con di duoc (buoc JOG_STEP_MM), 1e6 = trong tam `look` khong vuong gi. Luat tung canh: cach >=
// MAP_MARGIN_MM, hoac (dang o ngoai) thi MOI buoc phai lam khoang cach do TANG len.
inline float jogFree(const MapDef& m, float x, float y, float th, float look) {
    const float c = cosf(th), s = sinf(th);
    const int n = 4 + m.n;
    for (float q = JOG_STEP_MM; ; q += JOG_STEP_MM) {
        const float x0 = x + (q - JOG_STEP_MM) * c, y0 = y + (q - JOG_STEP_MM) * s, x1 = x + q * c, y1 = y + q * s;
        for (int k = 0; k < n; k++) {
            const float d = jogGap(m, k, x1, y1);
            if (d < MAP_MARGIN_MM && !(d > jogGap(m, k, x0, y0) + 0.01f)) return q - JOG_STEP_MM;
        }
        if (q >= look) return 1.0e6f;
    }
}
inline float jogLook(float u, float dec) { return accBrakeDistMm(u, dec) + JOG_LOOK_MM; }

// ---------------------------------------------------------------- mot tick
// Da dung han sau khi doi huong: tu day chay huong moi. Goi TRUOC khi do bien / xet cho quay cua tick.
inline void jogSwitch(JogCore& c, float th) {
    if (c.run != c.dir && c.u <= 0) { c.run = c.dir; c.thHold = th; }
}
struct JogCfg {
    float vLin, uTurn;       // toc do banh dich khi di thang / khi quay [mm/s]
    float acc, dec, baseMm;
};
struct JogOut {
    const char* end = nullptr;    // khac nullptr = ket thuc, noi goi ngat dong co
    float v = 0, w = 0;           // mm/s, rad/s
};

// `slow` = chua co vi tri: kep JOG_SLOW_MM_S / JOG_SLOW_DPS. `freeMm` = jogFree() theo huong c.run (quay: 1e6).
inline JogOut jogStep(JogCore& c, uint32_t now, float dt, const JogCfg& g, bool slow, float freeMm, float th) {
    JogOut o;
    if (!c.rel && now - c.tLast > JOG_HB_MS) { o.end = "HB"; return o; }
    if (now - c.t0 > JOG_MAX_MS) jogRelease(c, "TIME");
    float rem = freeMm;
    if (c.esc) {
        const float con = JOG_ESC_MM - JOG_PAD_MM - c.dist;
        if (con <= 0) { o.end = c.rel ? c.why : "DIST"; return o; }
        if (con < rem) rem = con;
    }
    if (rem <= 0) { o.end = "BOUNDS"; return o; }
    if (c.rel || c.run != c.dir) {
        c.u -= g.dec * dt;
        if (c.u < MOVE_V_MIN_MM_S) c.u = 0;
        if (c.u <= 0) {
            if (c.rel) o.end = c.why;
            return o;                           // doi huong: mot tick dung han roi moi quay sang huong moi
        }
    } else {
        float dich = jogTurn(c.run) ? g.uTurn : g.vLin;
        if (slow) {
            const float k = jogTurn(c.run) ? JOG_SLOW_DPS * 0.0174533f * g.baseMm / 2.0f : JOG_SLOW_MM_S;
            if (k < dich) dich = k;
        }
        if (c.esc && dich > JOG_SLOW_MM_S) dich = JOG_SLOW_MM_S;
        c.u = accProfileV(c.u, dt, dich, rem, g.acc, g.dec);
    }
    if (jogTurn(c.run)) {
        o.w = (c.run == JogDir::L ? 1 : -1) * c.u * 2.0f / g.baseMm;
        return o;
    }
    o.v = c.run == JogDir::F ? c.u : -c.u;
    const float lim = MOVE_KC_MAX_FRAC * c.u * 2.0f / g.baseMm;     // giu huong, hai banh van cung chieu
    o.w = -K_HEAD * odomWrap(th - c.thHold);
    if (o.w > lim) o.w = lim;
    if (o.w < -lim) o.w = -lim;
    return o;
}
