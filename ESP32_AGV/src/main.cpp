// main.cpp - chuong trinh chinh (env old_agv / new_agv). PLAN_AGV_NEW.md 1.2, 3.6.
#include <Arduino.h>
#include "battery.h"
#include "io.h"
#include "uart_link.h"
#include "safety.h"
#include "telemetry.h"
#include "room.h"

void setup() {
    ioSafePinsInit();   // DONG DAU TIEN - khong chen gi truoc (PLAN 1.3 #5, quy tac du an)
    linkInit();
    safetyInit();
    telemetryInit();
    battInit();         // ADC VBAT + may trang thai coi bao pin yeu (khong chan)
    // TODO: i2cInit -> imuInit / powerInit / tofInit -> ioInit -> initMotorMCPWM -> encInit -> bias gyro
    linkSendBoot();
    roomSendEvt(millis());   // ban 1.6.0: ten phong + ma khung (khung rieng, khong trong $BOOT)
}

void loop() {
    linkPoll(nullptr);
    uint32_t now = millis();
    battPoll(now);        // doc ADC theo chum + chay mau keu (KHONG chan vong dieu khien)
    telemetryPoll(now);
    // TODO: tick 20 ms (encoder -> MPU -> odometry -> safety -> follower -> speedCtrlTick),
    // VL53L0X khi san sang, INA219 200 ms, can 5 ms, telemetry.
}
