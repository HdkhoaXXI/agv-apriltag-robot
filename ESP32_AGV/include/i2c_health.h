// i2c_health.h - theo doi suc khoe bus I2C theo TUNG thiet bi (INA219 / MPU6050 / VL53L0X),
// them 2026-11-24 (ban 5.22 PHA A, nguoi dung duyet). Logic o i2c_health_core.h (test_i2chealth).
//
// Driver cua tung thiet bi goi i2cHealthReport() sau MOI giao dich; file nay phat
//   $EVT,<t_ms>,I2C_LOST,<dev>   khi I2C_LOST_N lan loi LIEN TIEP (nhac lai moi I2C_LOST_REPEAT_MS)
//   $EVT,<t_ms>,I2C_BACK,<dev>   khi doc duoc lai
// "MAT KET NOI" (present = false) KHAC HAN "doc duoc gia tri": noi khac phai hoi i2cDevPresent()
// truoc khi dung so do. Mat INA219 -> $PWR de truong RONG, KHONG duoc coi la pin kiet.
#pragma once
#include <stdint.h>
#include "i2c_health_core.h"

void i2cHealthInit();
// Goi sau moi giao dich I2C cua thiet bi (ok = thanh cong). Tu phat $EVT khi doi trang thai.
// KHONG CHAN (chi so sanh moc thoi gian + 1 khung UART khi co su kien).
void i2cHealthReport(I2cDev dev, bool ok, uint32_t nowMs);
// Goi moi vong loop(): nhac lai $EVT,I2C_LOST cho thiet bi con mat (thua thot, khong spam).
void i2cHealthTick(uint32_t nowMs);

bool i2cDevPresent(I2cDev dev);             // true = dang coi la CO KET NOI
const I2cDevStat& i2cDevStat(I2cDev dev);
const char* i2cDevName(I2cDev dev);         // "INA219" / "MPU6050" / "VL53L0X"
void i2cHealthPrint();                      // 1 dong $LOG cho lenh `info` / `i2c` cua env thu
