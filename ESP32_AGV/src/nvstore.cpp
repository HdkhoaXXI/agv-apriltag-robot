// nvstore.cpp - xem nvstore.h. Boc Preferences (NVS cua IDF) - KHONG WiFi, KHONG Bluetooth.
// Moi ham tu mo / dong namespace: khong giu doi tuong Preferences mo suot phien (mot lan ghi = mot lan commit),
// va neu Flash loi thi khong ket lai trang thai nao. Khong co delay() / vong lap cho.
#include <Arduino.h>
#include <Preferences.h>
#include <string.h>

#include "config.h"
#include "accel_core.h"
#include "gyrocw_core.h"
#include "vmax_core.h"
#include "nvstore.h"
#include "uart_link.h"
#include "vbatcal_core.h"

static const char* NS = "agv";
static const char* K_NOFIX = "nofix";
static const char* K_NFORG = "nforg";   // 1.7.0: goc luoi cua phong luc luu `nofix`
static const char* K_VCAL = "vcal";
static const char* K_WBASE = "wbase";
static const char* K_GKCW = "gkcw";
static const char* K_TOFBU = "tofbu";
static const char* K_VMAX = "vmax";
static const char* K_ACC = "acc";
static const char* K_DEC = "dec";
static const char* K_VBTHR = "vbthr";

static bool s_ok = false;

bool nvsOk() { return s_ok; }

void nvsInit() {
    Preferences p;
    s_ok = p.begin(NS, false);
    if (s_ok) p.end();
    else linkLog("NVS: khong mo duoc namespace '%s' - lenh doi gia tri CHI co tac dung trong RAM", NS);
}

// ---------------------------------------------------------------- dung chung
static bool getBlob(const char* key, void* buf, size_t n) {
    if (!s_ok) return false;
    Preferences p;
    if (!p.begin(NS, true)) return false;
    size_t got = p.getBytes(key, buf, n);
    p.end();
    return got == n;
}

static bool putBlob(const char* key, const void* buf, size_t n) {
    if (!s_ok) return false;
    Preferences p;
    if (!p.begin(NS, false)) return false;
    size_t put = p.putBytes(key, buf, n);
    p.end();
    return put == n;
}

static bool delKey(const char* key) {
    if (!s_ok) return false;
    Preferences p;
    if (!p.begin(NS, false)) return false;
    bool ok = p.remove(key) || !p.isKey(key);   // chua co key cung coi la xoa xong
    p.end();
    return ok;
}

// ---------------------------------------------------------------- muc 1: bo dem diem ky vong
// Diem luu theo CHI SO O: chi dung nghia khi goc luoi (MAP_X_MIN, MAP_Y_MIN) khong doi. Ban cu (< 1.7.0) khong
// co khoa goc -> coi nhu luu o phong mac dinh.
struct NfOrigin {
    int32_t x, y;
};

bool nvsLoadExpect(ExpectCfg& c) {
    NfOrigin o{-1510, -1000};
    NfOrigin luu;
    memset(&luu, 0, sizeof(luu));
    if (getBlob(K_NFORG, &luu, sizeof(luu))) o = luu;
    ExpectBlob b;
    memset(&b, 0, sizeof(b));
    if (!getBlob(K_NOFIX, &b, sizeof(b))) return false;
    if (o.x != MAP_X_MIN_MM || o.y != MAP_Y_MIN_MM) {
        linkLog("nf: cau hinh trong NVS thuoc phong co goc luoi khac - BO, dung mac dinh (go `nf add` de them lai)");
        return false;
    }
    return expectUnpack(b, c);
}

bool nvsSaveExpect(const ExpectCfg& c) {
    if (!expectCfgValid(c)) return false;
    ExpectBlob b;
    memset(&b, 0, sizeof(b));
    expectPack(c, b);
    const NfOrigin o{MAP_X_MIN_MM, MAP_Y_MIN_MM};
    return putBlob(K_NFORG, &o, sizeof(o)) && putBlob(K_NOFIX, &b, sizeof(b));
}

// ---------------------------------------------------------------- muc 2: bang hieu chuan VBAT
bool nvsLoadVcal(BattCal& c) {
    VcalBlob b;
    memset(&b, 0, sizeof(b));
    if (!getBlob(K_VCAL, &b, sizeof(b))) return false;
    return vcalUnpack(b, c);
}

bool nvsSaveVcal(const BattCal& c) {
    if (!c.valid()) return false;
    VcalBlob b;
    memset(&b, 0, sizeof(b));
    vcalPack(c, b);
    return putBlob(K_VCAL, &b, sizeof(b));
}

bool nvsClearVcal() { return delKey(K_VCAL); }

// ---------------------------------------------------------------- muc 3: tam xe
bool nvsLoadWheelBase(float& mm) {
    float v = 0;
    if (!getBlob(K_WBASE, &v, sizeof(v))) return false;
    if (!(v >= WBASE_MIN_MM && v <= WBASE_MAX_MM)) return false;   // NaN cung bi loai o day
    mm = v;
    return true;
}

bool nvsSaveWheelBase(float mm) {
    if (!(mm >= WBASE_MIN_MM && mm <= WBASE_MAX_MM)) return false;
    return putBlob(K_WBASE, &mm, sizeof(mm));
}

bool nvsClearWheelBase() { return delKey(K_WBASE); }

// ---------------------------------------------------------------- muc 3: he so gyro chieu kim dong ho
bool nvsLoadGyroCw(float& k) {
    float v = 0;
    if (!getBlob(K_GKCW, &v, sizeof(v))) return false;
    if (!gyroCwOk(v)) return false;   // NaN cung bi loai o day
    k = v;
    return true;
}

bool nvsSaveGyroCw(float k) {
    if (!gyroCwOk(k)) return false;
    return putBlob(K_GKCW, &k, sizeof(k));
}

bool nvsClearGyroCw() { return delKey(K_GKCW); }

// ---------------------------------------------------------------- ban 1.2.0: bu ToF
bool nvsLoadTofBu(int& mm) {
    int32_t v = 0;
    if (!getBlob(K_TOFBU, &v, sizeof(v))) return false;
    if (v < TOF_BU_MIN_MM || v > TOF_BU_MAX_MM) return false;
    mm = (int)v;
    return true;
}

bool nvsSaveTofBu(int mm) {
    if (mm < TOF_BU_MIN_MM || mm > TOF_BU_MAX_MM) return false;
    int32_t v = (int32_t)mm;
    return putBlob(K_TOFBU, &v, sizeof(v));
}

bool nvsClearTofBu() { return delKey(K_TOFBU); }

// ---------------------------------------------------------------- ban 1.2.0: V_XE_MAX
bool nvsLoadVmax(int& mmS) {
    int32_t v = 0;
    if (!getBlob(K_VMAX, &v, sizeof(v))) return false;
    if (!vmaxOk(v)) return false;
    mmS = (int)v;
    return true;
}

bool nvsSaveVmax(int mmS) {
    if (!vmaxOk(mmS)) return false;
    int32_t v = (int32_t)mmS;
    return putBlob(K_VMAX, &v, sizeof(v));
}

bool nvsClearVmax() { return delKey(K_VMAX); }

// ---------------------------------------------------------------- ban 1.3.0: `acc` / `dec`
bool nvsLoadAcc(int& mmS2) {
    int32_t v = 0;
    if (!getBlob(K_ACC, &v, sizeof(v))) return false;
    if (!accOk(v)) return false;
    mmS2 = (int)v;
    return true;
}

bool nvsSaveAcc(int mmS2) {
    if (!accOk(mmS2)) return false;
    int32_t v = (int32_t)mmS2;
    return putBlob(K_ACC, &v, sizeof(v));
}

bool nvsClearAcc() { return delKey(K_ACC); }

bool nvsLoadDec(int& mmS2) {
    int32_t v = 0;
    if (!getBlob(K_DEC, &v, sizeof(v))) return false;
    if (!decOk(v)) return false;
    mmS2 = (int)v;
    return true;
}

bool nvsSaveDec(int mmS2) {
    if (!decOk(mmS2)) return false;
    int32_t v = (int32_t)mmS2;
    return putBlob(K_DEC, &v, sizeof(v));
}

bool nvsClearDec() { return delKey(K_DEC); }

// ---------------------------------------------------------------- ban 1.3.0: nguong bao pin 1S
// Blob 2 x int32 de hai nguong LUON di cung nhau (xem nvstore.h).
struct VbatThrBlob {
    int32_t low;
    int32_t crit;
};

bool nvsLoadVbatThr(int& lowMv, int& critMv) {
    VbatThrBlob b;
    memset(&b, 0, sizeof(b));
    if (!getBlob(K_VBTHR, &b, sizeof(b))) return false;
    if (!battThrOk(b.low, b.crit)) return false;   // so hong / tu ban cu -> dung mac dinh config.h
    lowMv = (int)b.low;
    critMv = (int)b.crit;
    return true;
}

bool nvsSaveVbatThr(int lowMv, int critMv) {
    if (!battThrOk(lowMv, critMv)) return false;
    VbatThrBlob b;
    b.low = (int32_t)lowMv;
    b.crit = (int32_t)critMv;
    return putBlob(K_VBTHR, &b, sizeof(b));
}

bool nvsClearVbatThr() { return delKey(K_VBTHR); }
