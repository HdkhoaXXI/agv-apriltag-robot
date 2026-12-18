// t04_motor.cpp - Buoc 4: quay tung motor ho vong, do deadband / tan so / RPM (PLAN_AGV_NEW.md 4.6).
// KHUNG - TODO khi toi buoc nay.
#include <Arduino.h>
#include "io.h"
#include "uart_link.h"

void setup() {
    ioSafePinsInit();   // DONG DAU TIEN
    linkInit();
    linkSendBoot();
    linkLog("t04_motor: TODO");
}

void loop() {
    linkPoll(nullptr);
}
