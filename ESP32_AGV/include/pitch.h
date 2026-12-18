// pitch.h - GOC NGOC DANG DUNG (ban 1.3.0, hang muc B1).
//
// Ai tinh: odometry.cpp, ngay trong odomTick(), bang CHINH mau MPU6050 no da doc cho gyro Z -
// KHONG them mot lan doc I2C nao (tick 20 ms khong con cho de doc hai lan). Lo tinh: pitch_core.h.
// Gia toc doc truc de BU lay tu ENCODER (odometry tu tinh), doc lap voi IMU - xem pitch_core.h muc 2.
//
// Noi khac CHI DOC qua pitchDeg() / pitchRateDps() / pitchAvailable().
#pragma once
#include <stdint.h>

// Chi odometry.cpp goi. `aDocMmS2` = gia toc doc truc xe do bang encoder (duong = tang toc toi truoc).
void pitchFeed(bool imuOk, float ax_g, float ay_g, float az_g, float gy_dps, float aDocMmS2, float dt);

float pitchDeg();        // [do], duong = MUI CHECH LEN. 0 khi chua co mau nao.
float pitchRateDps();    // [do/s], duong = mui dang len
float pitchAccDeg();     // goc tu gia toc ke (da bu) - chi de chan doan
bool pitchAvailable();   // false = chua co mau nao (khong co MPU / chua chay) -> KHONG duoc coi la 0 do
uint32_t pitchSkipN();   // so tick khong doc duoc MPU
uint32_t pitchNoAccN();  // so tick chi tich phan gyro (xoc / va cham)
void pitchResetState();  // xoa trang thai (goi khi bat dau mot bai thu)
