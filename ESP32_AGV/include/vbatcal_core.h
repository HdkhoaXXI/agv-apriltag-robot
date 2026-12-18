// vbatcal_core.h - LOI nhap diem hieu chuan VBAT_CAL go tay (FINALFIX muc 2, 2026-11-28).
// THUAN C++ (khong Arduino, khong board) -> test tren PC (test/test_vbatcal). Don vi: raw LSB, mV tai CUC PIN.
//
// Bang hieu chuan la BattCal (batt_core.h): (raw1, mv1) va (raw2, mv2), che do DANH DINH / 1 DIEM / 2 DIEM.
// Lenh `vbat cal <mV>`: firmware doc raw ADC dang co (cua so BATT_ADC_SAMPLES mau gan nhat), ghep voi so mV
// nguoi dung do bang DONG HO tai cuc pin, roi goi vcalAdd(). Hang rao:
//   - mV phai trong VBAT_CAL_MV_MIN..MAX (3000..4250 mV - pin 1S Li-ion);
//   - raw phai trong 1..VBAT_CAL_RAW_MAX;
//   - hai diem phai DON DIEU (raw2 > raw1 VA mv2 > mv1) va cach nhau >= VBAT_CAL_MIN_GAP_MV.
// Nhap diem co dien ap gan mot diem da co (< VBAT_CAL_MIN_GAP_MV) -> THAY diem do (do lai), khong them diem 3.
// Khong bao gio luu mot bang vi pham: moi truong hop loi tra ve ma loi va KHONG sua `c`.
#pragma once
#include <stdint.h>
#include <stdlib.h>
#include "batt_core.h"
#include "config.h"

enum class VcalRes : uint8_t {
    OK_P1,        // da dat DIEM 1 (bang truoc do trong) -> che do 1 DIEM
    OK_P2,        // da du 2 diem -> che do 2 DIEM
    REPLACED_P1,  // do lai diem 1
    REPLACED_P2,  // do lai diem 2
    BAD_MV,       // mV ngoai khoang cho phep
    BAD_RAW,      // raw ngoai 1..4095
    NOT_MONO,     // raw va mV nguoc chieu nhau (cau chia / tiep xuc sai) -> tu choi
};

inline const char* vcalResName(VcalRes r) {
    switch (r) {
        case VcalRes::OK_P1:       return "OK_P1";
        case VcalRes::OK_P2:       return "OK_P2";
        case VcalRes::REPLACED_P1: return "REPLACED_P1";
        case VcalRes::REPLACED_P2: return "REPLACED_P2";
        case VcalRes::BAD_MV:      return "BAD_MV";
        case VcalRes::BAD_RAW:     return "BAD_RAW";
        case VcalRes::NOT_MONO:    return "NOT_MONO";
    }
    return "?";
}

inline bool vcalOk(VcalRes r) {
    return r == VcalRes::OK_P1 || r == VcalRes::OK_P2 || r == VcalRes::REPLACED_P1 || r == VcalRes::REPLACED_P2;
}

inline bool vcalMvOk(long mv) { return mv >= VBAT_CAL_MV_MIN && mv <= VBAT_CAL_MV_MAX; }
inline bool vcalRawOk(long raw) { return raw >= 1 && raw <= VBAT_CAL_RAW_MAX; }

// Bang 2 diem hop le: don dieu CA HAI truc va cach nhau du.
inline bool vcalPairOk(int raw1, int mv1, int raw2, int mv2) {
    return raw2 > raw1 && mv2 > mv1 && (mv2 - mv1) >= VBAT_CAL_MIN_GAP_MV;
}

// Them / thay mot diem hieu chuan. `c` chi bi sua khi tra ve ma OK.
inline VcalRes vcalAdd(BattCal& c, int raw, int mv) {
    if (!vcalMvOk(mv)) return VcalRes::BAD_MV;
    if (!vcalRawOk(raw)) return VcalRes::BAD_RAW;

    const bool haveP1 = c.raw1 > 0 && c.mv1 > 0;
    const bool haveP2 = haveP1 && c.raw2 > 0 && c.mv2 > 0;

    if (!haveP1) {                                   // bang trong (hoac diem 1 la) -> dat diem 1
        c.raw1 = raw; c.mv1 = mv;
        c.raw2 = 0;   c.mv2 = 0;
        return VcalRes::OK_P1;
    }

    if (!haveP2) {                                   // dang 1 DIEM
        if (abs(mv - c.mv1) < VBAT_CAL_MIN_GAP_MV) { // do lai chinh diem 1
            c.raw1 = raw; c.mv1 = mv;
            return VcalRes::REPLACED_P1;
        }
        if (mv > c.mv1) {
            if (!vcalPairOk(c.raw1, c.mv1, raw, mv)) return VcalRes::NOT_MONO;
            c.raw2 = raw; c.mv2 = mv;
        } else {                                      // diem moi THAP hon -> no thanh diem 1
            if (!vcalPairOk(raw, mv, c.raw1, c.mv1)) return VcalRes::NOT_MONO;
            c.raw2 = c.raw1; c.mv2 = c.mv1;
            c.raw1 = raw;    c.mv1 = mv;
        }
        return VcalRes::OK_P2;
    }

    // Dang 2 DIEM: thay diem GAN NHAT theo dien ap, roi kiem lai ca bang.
    const bool near1 = abs(mv - c.mv1) <= abs(mv - c.mv2);
    int r1 = c.raw1, m1 = c.mv1, r2 = c.raw2, m2 = c.mv2;
    if (near1) { r1 = raw; m1 = mv; }
    else { r2 = raw; m2 = mv; }
    if (!vcalPairOk(r1, m1, r2, m2)) return VcalRes::NOT_MONO;
    c.raw1 = r1; c.mv1 = m1; c.raw2 = r2; c.mv2 = m2;
    return near1 ? VcalRes::REPLACED_P1 : VcalRes::REPLACED_P2;
}

// ---------------------------------------------------------------- goi / mo goi de luu NVS
constexpr uint8_t VCAL_BLOB_VER = 1;

struct VcalBlob {
    uint8_t ver;
    uint8_t pad[3];
    int32_t raw1, mv1, raw2, mv2;
};

inline void vcalPack(const BattCal& c, VcalBlob& b) {
    b.ver = VCAL_BLOB_VER;
    b.pad[0] = b.pad[1] = b.pad[2] = 0;
    b.raw1 = c.raw1; b.mv1 = c.mv1;
    b.raw2 = c.raw2; b.mv2 = c.mv2;
}

// false = khoi la / bang khong dung duoc -> nguoi goi giu bang cua board.
inline bool vcalUnpack(const VcalBlob& b, BattCal& c) {
    if (b.ver != VCAL_BLOB_VER) return false;
    BattCal t((int)b.raw1, (int)b.mv1, (int)b.raw2, (int)b.mv2);
    if (!t.valid()) return false;                       // phai la 1 DIEM hoac 2 DIEM
    if (!vcalMvOk(t.mv1) || !vcalRawOk(t.raw1)) return false;
    if (t.mode() == BattCalMode::TWO_POINT) {
        if (!vcalMvOk(t.mv2) || !vcalRawOk(t.raw2)) return false;
        if (!vcalPairOk(t.raw1, t.mv1, t.raw2, t.mv2)) return false;
    }
    c = t;
    return true;
}
