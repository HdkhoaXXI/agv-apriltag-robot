// i2c_bus.cpp - bus I2C (PLAN_AGV_NEW.md A16). Chan/tan so tu board.h.
#include <Arduino.h>
#include <Wire.h>
#include "board.h"
#include "config.h"
#include "i2c_bus.h"

static uint32_t s_errors = 0;

void i2cInit() {
    Wire.begin(PIN_SDA, PIN_SCL, I2C_FREQ_HZ);
    // Tran cho ro rang (them 2026-11-21): tut day cam bien KHONG bao gio duoc treo vong loop().
    // I2C_TIMEOUT_MS = 50 trung voi mac dinh cua core 2.x -> khong doi hanh vi, chi khong con an.
    Wire.setTimeOut(I2C_TIMEOUT_MS);
}

// Logic NGUYEN VAN maintestMPU.CPP:15-29 (vong 1..126, endTransmission() == 0 -> co thiet bi).
// Doi dau ra: thay Serial.printf bang mang dia chi tra ve (moi byte UART di qua protocol).
int scanI2C(uint8_t* found, int cap) {
    byte error, address;
    int nDevices = 0;
    for(address = 1; address < 127; address++ ) {
        Wire.beginTransmission(address);
        error = Wire.endTransmission();
        if (error == 0) {
            if (nDevices < cap) found[nDevices] = address;
            nDevices++;
        }
    }
    return nDevices;
}

bool i2cReadRegs(uint8_t addr, uint8_t reg, uint8_t* buf, size_t n) {
    Wire.beginTransmission(addr);
    Wire.write(reg);
    if (Wire.endTransmission(false) != 0) { s_errors++; return false; }
    size_t got = Wire.requestFrom((uint16_t)addr, (uint8_t)n, true);
    if (got != n) { s_errors++; return false; }
    for (size_t k = 0; k < n; k++) buf[k] = (uint8_t)Wire.read();   // tung byte rieng (tranh R11)
    return true;
}

bool i2cWriteReg(uint8_t addr, uint8_t reg, uint8_t val) {
    Wire.beginTransmission(addr);
    Wire.write(reg);
    Wire.write(val);
    if (Wire.endTransmission(true) != 0) { s_errors++; return false; }
    return true;
}

// Thanh ghi 16 bit (INA219 config 0x00): byte CAO truoc, trong CUNG MOT giao dich.
bool i2cWriteReg16(uint8_t addr, uint8_t reg, uint16_t val) {
    Wire.beginTransmission(addr);
    Wire.write(reg);
    Wire.write((uint8_t)(val >> 8));
    Wire.write((uint8_t)(val & 0xFF));
    if (Wire.endTransmission(true) != 0) { s_errors++; return false; }
    return true;
}

uint32_t i2cErrorCount() { return s_errors; }
