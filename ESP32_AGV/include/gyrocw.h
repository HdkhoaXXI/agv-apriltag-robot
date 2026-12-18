// gyrocw.h - he so thang gyro cho chieu kim dong ho DANG DUNG: sua duoc luc chay + luu NVS
// (FINALFIX muc 3, nguoi dung duyet 2026-11-28). Lo tinh toan: gyrocw_core.h.
//
// Cung mau voi wbase.h: mac dinh = hang so cua config.h (GYRO_CW_CORR_DEF = 1,000 = trung tinh),
// nguoi dung go `gkcw <k>` de thu NGAY TREN XE ma khong nap lai firmware, so duoc giu qua khoi dong lai.
// odometry.cpp doc gyroCwK() moi tick (khong giu ban sao) - giong cach doc wheelBaseMm().
#pragma once

float gyroCwK();            // he so dang dung (NVS neu co, nguoc lai GYRO_CW_CORR_DEF)
bool gyroCwOverridden();    // true = dang dung so go tay / NVS
void gyroCwInit();          // goi trong setup() SAU nvsInit(): nap so da luu (neu co)
bool gyroCwSet(float k);    // false = ngoai GYRO_CW_CORR_MIN..MAX (khong doi gi)
void gyroCwReset();         // ve 1,000 (chi RAM; nguoi goi xoa NVS rieng)
