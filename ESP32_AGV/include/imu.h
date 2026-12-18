// imu.h - MPU6050 doc polling, gia tri trong HE TRUC XE (da ap ma tran truc cua bo) (PLAN_AGV_NEW.md A15).
#pragma once
#include <stdint.h>

struct ImuSample {
    float ax_g, ay_g, az_g;        // gia toc [g], he truc xe
    float gx_dps, gy_dps, gz_dps;  // van toc goc [do/s], he truc xe
};

struct ImuRaw {                    // gia tri tho trong HE TRUC MPU (chua ap ma tran), LSB
    int16_t acc[3];                // X, Y, Z
    int16_t gyro[3];
};

bool imuInit();                    // danh thuc (0x6B <- 0x00), thang, DLPF
bool imuReadRaw(ImuRaw& r);        // burst 14 byte tu 0x3B, khong doi truc
bool imuWhoAmI(uint8_t& id);       // thanh ghi 0x75, mong doi 0x68
bool imuRead(ImuSample& s);        // burst 14 byte tu 0x3B
bool imuCalibrateBias(uint32_t ms);
float imuGyroZBias();              // [do/s]
bool imuOk();
