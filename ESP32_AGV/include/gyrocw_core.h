// gyrocw_core.h - lo THUAN C++ (test `test_gyrocw`) cua he so thang gyro rieng cho CHIEU KIM DONG HO.
// Viec mo buoc 7 (2026-11-21): quay ccw khop, quay cw VUOT +7,7 do -> lech BAT DOI XUNG theo chieu, ma
// GYRO_SCALE_CORR (mot he so cho ca hai chieu) khong bieu dien duoc.
//
// Phep tinh duy nhat: rate < 0 (cw, quy uoc ROS: duong = nguoc chieu kim dong ho) -> nhan them k.
// Mac dinh k = GYRO_CW_CORR_DEF = 1,000 -> ham la PHEP DONG NHAT: hanh vi giong het truoc FINALFIX.
// KHONG sua gyro_core.h / odom_core.h (khoi giu NGUYEN VAN): he so nay duoc ap trong odometry.cpp SAU
// khi gyroZStep() da tru bias / ZUPT / xet GYRO_BAD, va truoc khi dua vao odomStep().
#pragma once
#include "config.h"

// true = k nam trong khoang cho phep cua lenh `gkcw` (NaN bi loai vi moi so sanh deu false).
inline bool gyroCwOk(float k) { return k >= GYRO_CW_CORR_MIN && k <= GYRO_CW_CORR_MAX; }

// Ap he so cho MOT mau toc do goc [do/s] (hoac cho mot luong goc da nhan dt - cung dau nen cung ket qua).
inline float gyroCwApply(float rate, float k) { return rate < 0.0f ? rate * k : rate; }
