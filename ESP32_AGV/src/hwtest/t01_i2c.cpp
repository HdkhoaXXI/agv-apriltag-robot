// t01_i2c.cpp - Buoc 1: bus I2C va cam bien (PLAN_AGV_NEW.md 4.6). Env old_t01_i2c / new_t01_i2c.
// - Khoi dong: quet I2C, doc WHO_AM_I (0x75, mong doi 0x68), khoi tao MPU.
// - Moi 200 ms: $LOG gia tri THO (he truc MPU, chua doi truc) va gia tri sau ma tran truc cua bo (he truc xe).
//   Kiem tra truc (PLAN 4.6 buoc 1): nang dau xe -> ax_xe > 0; nang canh trai -> ay_xe > 0;
//   xoay xe nguoc chieu kim dong ho (nhin tu tren) -> gz_xe > 0.
// - Khong dong toi motor (chan motor giu OUTPUT LOW boi ioSafePinsInit()).
// Lenh go tay (qua `agvlink term`, khong co '$'): scan | stress | im | help
// $PING cua agv-link duoc ACK qua uart_link/commands.
#include <Arduino.h>
#include <string.h>
#include "board.h"
#include "io.h"
#include "uart_link.h"
#include "i2c_bus.h"
#include "imu.h"

static constexpr uint32_t STREAM_MS = 200;
static constexpr int STRESS_N = 10000;         // PLAN 4.6: 10 000 lan doc lien tiep 0 loi
static uint32_t s_last = 0;
static bool s_stream = true;

static void doScan() {
    uint8_t found[16];
    int n = scanI2C(found, 16);
    linkLog("i2c scan: %d thiet bi (xe %s mong doi MPU 0x%02X)", n, BOARD_NAME, I2C_ADDR_MPU);
    for (int k = 0; k < n && k < 16; k++) linkLog("i2c 0x%02X", found[k]);
    uint8_t id = 0;
    if (imuWhoAmI(id)) linkLog("MPU WHO_AM_I = 0x%02X (mong doi 0x68) %s", id, id == 0x68 ? "DAT" : "SAI");
    else linkLog("MPU WHO_AM_I: loi I2C");
    linkLog("MPU init: %s", imuInit() ? "OK" : "LOI I2C");
    // TODO (buoc 1, xe moi): VL53L0X 0xC0 = 0xEE, INA219 0x00 = 0x399F.
}

static void doStress() {
    linkLog("stress: doc %d lan 14 byte...", STRESS_N);
    uint32_t e0 = i2cErrorCount(), t0 = millis();
    ImuRaw r;
    int fail = 0;
    for (int k = 0; k < STRESS_N; k++) {
        if (!imuReadRaw(r)) fail++;
        if ((k & 255) == 0) linkPoll(nullptr);   // van ACK $PING (watchdog agv-link)
    }
    linkLog("stress: %d loi / %d lan; i2c_err +%lu; %lu ms", fail, STRESS_N,
            (unsigned long)(i2cErrorCount() - e0), (unsigned long)(millis() - t0));
}

static void help() {
    linkLog("t01 lenh: scan | stress (10000 lan doc) | im (tat/bat in 200 ms) | help");
    linkLog("tho = he truc MPU (LSB: 16384/g; 131/(do/s)). xe = sau ma tran board (mg; m do/s)");
}

static void onRaw(char* line) {
    if (strcmp(line, "scan") == 0) doScan();
    else if (strcmp(line, "stress") == 0) doStress();
    else if (strcmp(line, "im") == 0) { s_stream = !s_stream; linkLog("t01: in 200 ms = %d", s_stream); }
    else if (strcmp(line, "help") == 0) help();
    else linkLog("lenh la: %s", line);
}

void setup() {
    ioSafePinsInit();   // DONG DAU TIEN
    linkInit();
    linkSendBoot();
    i2cInit();
    doScan();
    help();
    s_last = millis();
}

void loop() {
    linkPoll(onRaw);
    uint32_t now = millis();
    if (!s_stream || now - s_last < STREAM_MS) return;
    s_last = now;

    ImuRaw r;
    if (!imuReadRaw(r)) {
        linkLog("MPU doc loi (i2c_err %lu)", (unsigned long)i2cErrorCount());
        return;
    }
    linkLog("tho a %d %d %d g %d %d %d", r.acc[0], r.acc[1], r.acc[2], r.gyro[0], r.gyro[1], r.gyro[2]);
    ImuSample s;
    if (imuRead(s)) {
        linkLog("xe ax %d ay %d az %d mg | gx %ld gy %ld gz %ld mdps", (int)(s.ax_g * 1000), (int)(s.ay_g * 1000),
                (int)(s.az_g * 1000), (long)(s.gx_dps * 1000), (long)(s.gy_dps * 1000), (long)(s.gz_dps * 1000));
    }
}
