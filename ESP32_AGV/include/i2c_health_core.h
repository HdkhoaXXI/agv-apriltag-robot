// i2c_health_core.h - LOGIC THUAN phan loai "MAT KET NOI" / "DOC DUOC" cua tung thiet bi I2C
// (them 2026-11-24, ban 5.22 - nguoi dung duyet). Test native: test/test_i2chealth.
//
// Tai sao tach: i2cErrorCount() cu chi co MOT bo dem cho ca bus -> khong biet thiet bi nao hong,
// va khong phan biet duoc "1 lan loi le" voi "tut day". Kien truc giong uart_err cua $STA:
// dem tong + dem lien tiep, nguong I2C_LOST_N lan LIEN TIEP moi ket luan MAT.
//
// Quy tac:
//   - ok  : nOk++, het lien tiep; neu dang MAT -> tro lai CO (bao I2C_BACK).
//   - loi : nErr++, nConsecErr++; dang CO va nConsecErr >= lostN -> MAT (bao I2C_LOST).
//   - Lan dau tien doc duoc (chua tung ok) KHONG sinh I2C_BACK (khong co gi "tro lai").
//   - Thiet bi CHUA bao gio doc duoc va dang loi: present = false nhung chi bao I2C_LOST
//     dung MOT lan (lan dau du nguong) - sau do la nhip nhac lai cua i2c_health.cpp.
// KHONG co delay(), khong gui UART o day (viec do cua i2c_health.cpp).
#pragma once
#include <stdint.h>

// Thu tu phai khop bang ten trong i2c_health.cpp.
enum class I2cDev : uint8_t { INA = 0, MPU = 1, TOF = 2, COUNT = 3 };

struct I2cDevStat {
    uint32_t nOk = 0;            // so lan doc duoc
    uint32_t nErr = 0;           // so lan loi
    uint16_t nConsecErr = 0;     // so lan loi LIEN TIEP gan nhat (0 khi vua doc duoc)
    uint16_t nLost = 0;          // so lan chuyen sang MAT KET NOI
    bool present = true;         // dang coi la CO KET NOI (chua du nguong loi lien tiep)
    bool everOk = false;         // da tung doc duoc it nhat 1 lan
    uint32_t tLastOkMs = 0;
    uint32_t tLastErrMs = 0;
};

struct I2cHealthOut {
    bool lost = false;   // vua chuyen CO -> MAT (phat $EVT,I2C_LOST)
    bool back = false;   // vua chuyen MAT -> CO (phat $EVT,I2C_BACK)
};

// Goi MOI LAN co ket qua giao dich I2C voi thiet bi do (ok = doc/ghi thanh cong).
inline I2cHealthOut i2cHealthStep(I2cDevStat& s, bool ok, uint32_t nowMs, int lostN) {
    I2cHealthOut o;
    if (lostN < 1) lostN = 1;
    if (ok) {
        s.nOk++;
        s.nConsecErr = 0;
        s.tLastOkMs = nowMs;
        if (!s.present) {
            s.present = true;
            o.back = s.everOk;      // chua tung ok -> khong phai "tro lai"
        }
        s.everOk = true;
        return o;
    }
    s.nErr++;
    if (s.nConsecErr < 0xFFFF) s.nConsecErr++;
    s.tLastErrMs = nowMs;
    if (s.present && s.nConsecErr >= (uint16_t)lostN) {
        s.present = false;
        if (s.nLost < 0xFFFF) s.nLost++;
        o.lost = true;
    }
    return o;
}

// Da den luc nhac lai $EVT,I2C_LOST chua (thiet bi dang MAT). Cap nhat moc khi tra true.
inline bool i2cHealthRepeat(uint32_t& nextMs, uint32_t nowMs, uint32_t repeatMs) {
    if (repeatMs == 0) return false;
    if ((int32_t)(nowMs - nextMs) < 0) return false;
    nextMs = nowMs + repeatMs;
    return true;
}
