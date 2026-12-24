// bump_dir_core.h - SUY VI TRI CAN VA CHAM TU HUONG CHUYEN DONG (khung xe moi, 4 cong tac V156-1C25).
// Lo THUAN (khong phan cung, khong millis), test_bumpdir.
//
// KHUNG MOI: 4 cong tac o 4 GOC xe, nhung chi co HAI chan doc (nguoi dung chot 2026-12-20, da di day):
//   - GPIO35 (LSW_L) = truoc TRAI // sau TRAI  mac SONG SONG
//   - GPIO21 (LSW_R) = truoc PHAI // sau PHAI  mac SONG SONG
// => chan chi noi "ben nao", KHONG noi "truoc hay sau". Phai suy tu HUONG CHUYEN DONG luc cham.
//
// Toa do (he ROS cua du an: x tien, y trai; so do mo hinh KhungRobotDATN_LapRap.iam, mm):
//   TT (+96,0; +78,4)   TP (+96,0; -78,4)   ST (-65,6; +78,4)   SP (-65,6; -78,4)
// Can gat moi cong tac chia RA NGOAI theo truc DOC (nghieng ~25 do ra hong), nen mot cong tac chi bi ep
// khi GOC do chay DUNG CHIEU can gat chia ra:
//   - tien  -> hai goc TRUOC bi ep  (TT / TP)
//   - lui   -> hai goc SAU   bi ep  (ST / SP)
//   - quay tai cho: v = omega x r. CCW: TP chay TOI TRUOC (+78,4 mm/s theo x) va ST chay VE SAU
//     => CCW: kenh L = ST, kenh R = TP.   CW (nguoc lai): kenh L = TT, kenh R = SP.
// CHO DAO CHIEU: neu do lai tren xe thay can gat chia ra HONG (khong phai ra truoc / sau) thi hai dong
// danh dau "CHO QUAY" ben duoi doi cho nhau - khong sua cho nao khac.
#pragma once
#include <stdint.h>

// Huong chuyen dong suy tu hai banh. NONE = dung yen / khong ro (vd mot banh chay, mot banh dung).
enum class MoveDir : uint8_t { NONE = 0, FWD, BACK, CCW, CW };

// Goc xe bi cham. UNKNOWN = khong suy duoc (dung yen luc cham).
enum class BumpSpot : uint8_t { UNKNOWN = 0, TT, TP, ST, SP };

// Hai banh (lenh dat HOAC rpm do duoc; cung don vi, chi dung DAU) -> huong. |v| <= dead = coi nhu 0.
inline MoveDir moveDirOf(float l, float r, float dead) {
    const int sl = l > dead ? 1 : (l < -dead ? -1 : 0);
    const int sr = r > dead ? 1 : (r < -dead ? -1 : 0);
    if (sl > 0 && sr > 0) return MoveDir::FWD;
    if (sl < 0 && sr < 0) return MoveDir::BACK;
    if (sl < 0 && sr > 0) return MoveDir::CCW;    // banh trai lui + banh phai tien = quay TRAI
    if (sl > 0 && sr < 0) return MoveDir::CW;
    return MoveDir::NONE;
}

// Ma cho khung $EVT,LIMIT,<L|R>,<ma>. "0" = khong ro (giu nguyen mot ky tu nhu cac ma khac).
inline const char* moveDirCode(MoveDir d) {
    switch (d) {
        case MoveDir::FWD:  return "F";
        case MoveDir::BACK: return "B";
        case MoveDir::CCW:  return "CCW";
        case MoveDir::CW:   return "CW";
        default:            return "0";
    }
}

// Ben nao cua xe (true = kenh L / GPIO35) + huong luc cham -> goc nao.
inline BumpSpot bumpSpotOf(bool left, MoveDir d) {
    switch (d) {
        case MoveDir::FWD:  return left ? BumpSpot::TT : BumpSpot::TP;
        case MoveDir::BACK: return left ? BumpSpot::ST : BumpSpot::SP;
        case MoveDir::CCW:  return left ? BumpSpot::ST : BumpSpot::TP;   // CHO QUAY (xem dau file)
        case MoveDir::CW:   return left ? BumpSpot::TT : BumpSpot::SP;   // CHO QUAY
        default:            return BumpSpot::UNKNOWN;
    }
}

inline const char* bumpSpotCode(BumpSpot s) {
    switch (s) {
        case BumpSpot::TT: return "TT";
        case BumpSpot::TP: return "TP";
        case BumpSpot::ST: return "ST";
        case BumpSpot::SP: return "SP";
        default:           return "?";
    }
}

inline bool bumpSpotFront(BumpSpot s) { return s == BumpSpot::TT || s == BumpSpot::TP; }
inline bool bumpSpotRear(BumpSpot s) { return s == BumpSpot::ST || s == BumpSpot::SP; }

// LUAT NHA (TODO PLAN 2.3): cham phia truoc -> chi cho LUI, cham phia sau -> chi cho TIEN.
// Hai goc dang cham nam o hai dau xe (vd vua truoc vua sau) hoac khong ro -> KHONG co duong thoat.
// Quay tai cho KHONG duoc coi la duong thoat (goc kia van quet vao vat).
inline MoveDir bumpEscape(BumpSpot a, BumpSpot b) {
    const bool truoc = bumpSpotFront(a) || bumpSpotFront(b);
    const bool sau = bumpSpotRear(a) || bumpSpotRear(b);
    if (truoc && sau) return MoveDir::NONE;
    if (truoc) return MoveDir::BACK;
    if (sau) return MoveDir::FWD;
    return MoveDir::NONE;
}

// Nho huong chuyen dong GAN NHAT khac NONE (xe phanh xong roi moi chot muc can: luc chot co the
// da dung yen, nen phai nho lai cua ~200 ms truoc do - BUMP_DIR_WIN_MS trong config.h).
struct BumpDirMon {
    uint32_t tMs = 0;                 // luc ghi (0 = chua co lan nao)
    MoveDir dir = MoveDir::NONE;
};

inline void bumpDirNote(BumpDirMon& m, uint32_t nowMs, MoveDir d) {
    if (d == MoveDir::NONE) return;
    m.tMs = nowMs;
    m.dir = d;
}

// Huong con hieu luc tai nowMs (trong cua winMs ke tu lan ghi cuoi), nguoc lai NONE.
inline MoveDir bumpDirRecent(const BumpDirMon& m, uint32_t nowMs, uint32_t winMs) {
    if (m.dir == MoveDir::NONE || m.tMs == 0) return MoveDir::NONE;
    return (nowMs - m.tMs) <= winMs ? m.dir : MoveDir::NONE;
}
