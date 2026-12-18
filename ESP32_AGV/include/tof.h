// tof.h - VL53L0X (chi khi HAS_VL53), doc KHONG CHAN. Bo khong co -> tofAvailable() = false.
// Hien thuc 2026-11-21 (nguoi dung duyet): tia chieu NGANG ve PHIA TRUOC xe; che do do LIEN TUC
// (startContinuous), doc theo co SAN SANG (RESULT_INTERRUPT_STATUS) - khong bao gio cho.
// Dia chi 0x29, dung chung bus Wire do i2cInit() mo voi PIN_SDA / PIN_SCL cua board_*.h (xe moi
// SDA = GPIO14, SCL = GPIO27) - KHONG dung chan Wire mac dinh. Nguong + loc: config.h (TOF_*).
// Duong dung xe nam o safety.cpp (co ERR_OBST / ERR_TOF, $EVT,TOF_FAIL); file nay chi la driver.
#pragma once
#include <stdint.h>

bool tofAvailable();
bool tofInit();
// Goi MOI vong loop(). Chi doc khi cam bien bao san sang; mat cam bien -> tu thu init lai moi
// TOF_RETRY_MS. Tra ve true khi co gia tri moi. KHONG delay(), KHONG vong lap cho.
bool tofPoll(uint32_t nowMs);

bool tofOk();        // cam bien dang song (init duoc + con tra mau trong TOF_FAIL_MS)
int tofLastMm();     // mau THO moi nhat [mm] (da cong TOF_OFFSET_MM), -1 = chua co / khong co thiet bi
// Trung vi TOF_MEDIAN_N mau LIEN TIEP [mm]; -1 = chua du mau. DUY NHAT gia tri nay duoc dung de dung xe.
int tofFiltMm();

// Duong dung xe: **MAC DINH BAT khi khoi dong**. `tof off` chi tat duong dung xe (van doc va in duoc)
// - de do thu ma khong bi xe tu dung; trang thai nay giu nguyen khi cam bien tut day roi tu init lai.
bool tofEnabled();
void tofSetEnabled(bool on);

// Lenh go tay cua env thu (t02_io / t07_odom / t08_path): `tof on|off|info`, va tu ban 1.2.0
// `tof bu` (xem) / `tof bu <mm>` (doi, luu NVS) / `tof bu def` (ve so cua board). arg = nullptr -> info.
// Nguoi goi phai TU CHAN `tof bu <mm>` / `tof bu def` khi dang RUN (ghi Flash ~10-20 ms, tre tick 20 ms).
void tofCmd(const char* arg, const char* arg2 = nullptr);
void tofPrintInfo();

// ---------- NGUONG THEO VAN TOC (ban 1.2.0, hang muc D; cong thuc + vi sao: tof_thr_core.h) ----------
// Duong dung xe phai cho TOF_MEDIAN_N mau lien tiep -> tre 0,15 s; nguong phai cong quang duong xe di
// trong luc cho. Nguoi RA LENH CHAY khai bao van toc DAT cua minh bang tofSetVCmd(); mac dinh (chua ai
// khai bao) la V_XE_MAX dang dung, tuc nguong XA NHAT - thieu khai bao thi an toan hon, khong nguy hon.
void tofSetVCmd(float vCmdMmS);
void tofClearVCmd();   // tra lai mac dinh (V_XE_MAX) khi het chay
float tofVCmd();
int tofStopMm();      // < nguong nay -> dung motor + navPause("TOF")
int tofWarnMm();      // < nguong nay -> coi nhac (khong dung xe)
int tofResumeMm();    // >= nguong nay moi nha chot
