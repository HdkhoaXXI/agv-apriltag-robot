// i2c_bus.h - bus I2C dung chung (PLAN_AGV_NEW.md 1.2, A16).
#pragma once
#include <stddef.h>
#include <stdint.h>

void i2cInit();
// Quet 1..126 (logic maintestMPU.CPP:15-29). Ghi toi da `cap` dia chi vao found, tra ve so thiet bi tim thay.
int scanI2C(uint8_t* found, int cap);
// Doc n byte lien tiep tu thanh ghi reg. false neu loi I2C (dem loi theo dia chi).
bool i2cReadRegs(uint8_t addr, uint8_t reg, uint8_t* buf, size_t n);
bool i2cWriteReg(uint8_t addr, uint8_t reg, uint8_t val);
// Ghi thanh ghi 16 bit (byte CAO truoc) trong 1 giao dich - INA219 config 0x00 (them 2026-11-24).
bool i2cWriteReg16(uint8_t addr, uint8_t reg, uint16_t val);
uint32_t i2cErrorCount();
