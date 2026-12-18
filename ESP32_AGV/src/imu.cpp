// imu.cpp - MPU6050 (PLAN_AGV_NEW.md A15).
// Giu tu maintestMOVE.cpp:173-177, 211-227: 0x6B <- 0x00, burst 14 byte tu 0x3B, 16384 LSB/g, 131 LSB/(do/s).
// Sua: ghep byte hi/lo bang 2 lenh doc rieng (R11), kiem tra loi I2C, DLPF/thang, bias,
// ap ma tran IMU_AXIS_SRC/SIGN cua bo. KHONG hoan doi truc nao khac.
#include <Arduino.h>
#include "board.h"
#include "config.h"
#include "imu.h"
#include "i2c_bus.h"
#include "i2c_health.h"

static bool s_ok = false;
static float s_biasZ = 0.0f;

static constexpr float ACC_LSB_PER_G = 16384.0f;                       // +-2 g (0x1C = 0)
static constexpr float GYRO_LSB_PER_DPS = 131.0f / (1 << IMU_GYRO_FS_SEL);

bool imuInit() {
    bool ok = i2cWriteReg(I2C_ADDR_MPU, 0x6B, 0x00);                    // danh thuc (maintestMOVE.cpp:175)
    ok = ok && i2cWriteReg(I2C_ADDR_MPU, 0x1A, (uint8_t)(IMU_DLPF_CFG & 0x07));
    ok = ok && i2cWriteReg(I2C_ADDR_MPU, 0x1B, (uint8_t)((IMU_GYRO_FS_SEL & 0x03) << 3));
    ok = ok && i2cWriteReg(I2C_ADDR_MPU, 0x1C, 0x00);                   // +-2 g nhu ban cu
    s_ok = ok;
    i2cHealthReport(I2cDev::MPU, ok, millis());   // them 2026-11-24: dem loi theo tung thiet bi
    return ok;
}

bool imuWhoAmI(uint8_t& id) {
    return i2cReadRegs(I2C_ADDR_MPU, 0x75, &id, 1);
}

bool imuReadRaw(ImuRaw& r) {
    uint8_t b[14];
    bool got = i2cReadRegs(I2C_ADDR_MPU, 0x3B, b, sizeof(b));
    i2cHealthReport(I2cDev::MPU, got, millis());   // them 2026-11-24 (I2C_LOST_N lan lien tiep -> $EVT)
    if (!got) { s_ok = false; return false; }
    for (int k = 0; k < 3; k++) {
        r.acc[k] = (int16_t)(((uint16_t)b[2 * k] << 8) | b[2 * k + 1]);
        r.gyro[k] = (int16_t)(((uint16_t)b[8 + 2 * k] << 8) | b[8 + 2 * k + 1]);   // bo qua nhiet do (6-7)
    }
    s_ok = true;
    return true;
}

bool imuRead(ImuSample& s) {
    ImuRaw r;
    if (!imuReadRaw(r)) { s = ImuSample{0, 0, 0, 0, 0, 0}; return false; }
    float a[3], g[3];
    for (int k = 0; k < 3; k++) {   // hang k = truc xe k = IMU_AXIS_SIGN[k] * truc MPU IMU_AXIS_SRC[k]
        a[k] = IMU_AXIS_SIGN[k] * r.acc[IMU_AXIS_SRC[k]] / ACC_LSB_PER_G;
        g[k] = IMU_AXIS_SIGN[k] * r.gyro[IMU_AXIS_SRC[k]] / GYRO_LSB_PER_DPS;
    }
    s = ImuSample{a[0], a[1], a[2], g[0], g[1], g[2]};
    return true;
}

bool imuCalibrateBias(uint32_t) {
    // TODO (buoc 6): trung binh gz khi encoder dung yen.
    return false;
}

float imuGyroZBias() { return s_biasZ; }
bool imuOk() { return s_ok; }
