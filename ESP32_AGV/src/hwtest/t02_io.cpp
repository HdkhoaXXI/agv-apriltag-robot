// t02_io.cpp - Buoc 2: can va cham, coi, chan cat nguon Pi, do ap pin (chi xe moi) (PLAN_AGV_NEW.md 4.6).
// Env: new_t02_io. KHONG dong toi motor (4 chan IN giu OUTPUT LOW boi ioSafePinsInit() ca firmware).
//
// Lenh go tay (qua `agvlink term`, khong co '$'): help | st | im | beep | vbat | bt <none|low|crit> | sens
// - st   : in 1 lan day du trang thai (can, coi, GPIO23, chan motor, ADC) - dung sau khi khoi dong vi
//          agv-link bo 2 s dau (settle_s) nen tom tat luc boot co the khong thay.
// - im   : bat / tat in dinh ky 500 ms.
// - beep : coi keu BUZZER_BEEP_MS (100 ms), khong chan.
// - vbat : in cua so do gan nhat cua battery.cpp (trung binh BATT_ADC_SAMPLES = 64 mau, chu ky 200 ms)
//          + CHAN DOAN: do lech chuan raw (LSB), millis() luc gom du mau, nguon he so hieu chuan ADC cua
//          IDF (EFUSE_VREF / EFUSE_TP / DEFAULT_VREF) va vref dang dung - chi IN, KHONG doi phep do.
//          -> raw ADC + mV tai chan + mV pin + muc canh bao. Dung so raw o day de DIEN 2 diem hieu chuan
//          VBAT_CAL_RAW1/MV1, VBAT_CAL_RAW2/MV2 trong board_new.h. Dong in co ca CHE DO dang dung
//          (DANH DINH / 1 DIEM / 2 DIEM).
// - bt   : EP muc bao pin de NGHE mau coi that cua batt_core (khong phai lam can pin):
//          `bt low` = muc canh bao (3 tieng 200/500 ms, LAP moi BUZZ_WARN_REPEAT_MS = 30 s),
//          `bt crit` = keu chu ky 1 s lien tuc, `bt none` = tat ep. Ep CHI tac dong may trang thai coi:
//          mV do duoc KHONG doi, KHONG co $EVT gia (cac $EVT van la cua so do that).
//          Tu ve none sau BATT_FORCE_TTL_MS (70 s -> nghe duoc 2 lan nhac lai).
// - sens : INA219 (bus V, shunt mV, dong mA) + VL53L0X (ID / mm).
// Su kien: can trai / phai doi muc (sau chong doi BUMPER_DEBOUNCE_MS = 20 ms) -> in ngay 1 dong + dem so lan nhan.
//
// CHU Y GPIO35 (LSW_L): chan chi-vao, KHONG co pull-up trong ESP32. Mach dua vao R keo len 10k ngoai
// (so do PCB1, muc 0.9 / 1.8 cua docs/BRINGUP_NEW_PCB.md) - chua do VOM xac nhan luc viet firmware.
// Vi vay `st` in CA muc tho de doi chieu VOM: tha can -> phai la 1 (3,3 V); luon 0 = thieu R keo len / dut day.
//
// ADC: dung driver adc1_get_raw() cua IDF - KHONG dung ham doc analog cua Arduino.
// Nguoi dung duyet doc VBAT_ADC (GPIO36) 2026-11-16. Tu 2026-11-18 viec doc ADC + loc + bao coi nam o
// power.cpp / battery.cpp (pin 1S, cau chia R30 20k / R31 22k -> VBAT_GAIN = 1,909); file nay chi IN.
#include <Arduino.h>
#include <string.h>
#include "battery.h"
#include "board.h"
#include "config.h"
#include "io.h"
#include "uart_link.h"
#include "i2c_bus.h"
#include "power.h"
#include "tof.h"

static constexpr uint32_t STREAM_MS = 500;

static uint32_t s_last = 0;
static bool s_stream = false;
static bool s_bmpL = false, s_bmpR = false;
static uint32_t s_cntL = 0, s_cntR = 0;
static bool s_forced = false;      // trang thai ep muc bao pin lan truoc (de in khi tu het han)
// ---------------------------------------------------------------- ADC (VBAT) - chi IN, doc o battery.cpp
static void doVbat() {
    battPrintVbat();        // phan chung (raw / mV / che do hieu chuan / nguong) - battery.cpp
    if (!battAvailable() || !battLastSample()) return;
    // CHAN DOAN sai lech thang ADC (2026-11-18) - rieng buoc 2: DEFAULT_VREF = chip khong co eFuse vref
    // -> IDF dung 1100 mV danh dinh, sai so co the toi +-10 %. Chi IN, khong doi phep do.
    linkLog("vbat ADC: he so IDF tu %s, vref dung %d mV, atten DB_12, 12 bit, %d mau / %lu ms, chum %d / %lu ms"
            "%s", powerVbatAdcCalSrc(), powerVbatVrefMv(), BATT_ADC_SAMPLES,
            (unsigned long)BATT_READ_PERIOD_MS, BATT_ADC_BURST, (unsigned long)BATT_SAMPLE_GAP_MS,
            buzzerAvailable() && battBuzzing() ? " | COI DANG KEU khi lay mau - so do co the lech" : "");
}

// ---------------------------------------------------------------- INA219 / VL53L0X
// power.cpp va tof.cpp CON KHUNG (TODO buoc 1) -> o day doc TOI THIEU truc tiep qua i2c_bus de bring-up:
// INA219: 0x01 = shunt (LSB 10 uV), 0x02 = bus (bit 15:3, LSB 4 mV). Khong dung thanh ghi calibration.
// VL53L0X: 0xC0 = model ID (mong doi 0xEE) - chua do duoc mm vi tofInit() chua hien thuc.
static void doSens() {
    linkLog("sens: power.cpp (INA219) con KHUNG (TODO buoc 1) -> doc toi thieu truc tiep I2C");
    linkLog("sens: tof.cpp DA HIEN THUC (2026-11-21) -> xem `tof info`");
    linkLog("sens: powerAvailable %d, powerInit %d | tofAvailable %d, tofOk %d",
            (int)powerAvailable(), (int)powerInit(), (int)tofAvailable(), (int)tofOk());
    uint8_t b[2];
    if (i2cReadRegs(I2C_ADDR_INA219, 0x02, b, 2)) {
        int16_t busRaw = (int16_t)(((uint16_t)b[0] << 8) | b[1]);
        int busMv = (busRaw >> 3) * 4;
        if (i2cReadRegs(I2C_ADDR_INA219, 0x01, b, 2)) {
            int16_t shRaw = (int16_t)(((uint16_t)b[0] << 8) | b[1]);
            float shMv = shRaw * 0.01f;                      // LSB 10 uV
            float ma = shMv / INA_SHUNT_OHM;                 // I = U / R (R = INA_SHUNT_OHM om)
            linkLog("INA219 0x%02X: bus %d mV | shunt %.2f mV | dong %.0f mA (R %.3f om)",
                    I2C_ADDR_INA219, busMv, shMv, ma, INA_SHUNT_OHM);
        } else linkLog("INA219: loi doc 0x01 (shunt)");
    } else linkLog("INA219 0x%02X: khong tra loi (i2c_err %lu)", I2C_ADDR_INA219, (unsigned long)i2cErrorCount());

    uint8_t id = 0, rev = 0;
    if (i2cReadRegs(I2C_ADDR_VL53, 0xC0, &id, 1) && i2cReadRegs(I2C_ADDR_VL53, 0xC2, &rev, 1))
        linkLog("VL53L0X 0x%02X: ID 0x%02X (mong doi 0xEE) %s, rev 0x%02X", I2C_ADDR_VL53, id,
                id == 0xEE ? "DAT" : "SAI", rev);
    else linkLog("VL53L0X 0x%02X: khong tra loi (i2c_err %lu)", I2C_ADDR_VL53, (unsigned long)i2cErrorCount());
    tofPrintInfo();
}

// ---------------------------------------------------------------- trang thai
static void doStatus() {
    linkLog("--- t02 st (xe %s, fw %s) ---", BOARD_NAME, FW_VERSION);
    linkLog("can: co %d | TRAI GPIO%d tho %d nhan %d dem %lu | PHAI GPIO%d tho %d nhan %d dem %lu (nhan = muc %d)",
            (int)bumperAvailable(), PIN_BUMPER_L, bumperRawL(), (int)bumperPressedL(), (unsigned long)s_cntL,
            PIN_BUMPER_R, bumperRawR(), (int)bumperPressedR(), (unsigned long)s_cntR, LIM_ACTIVE_LEVEL);
    linkLog("coi: co %d, GPIO%d (HIGH = keu, tran %lu ms)", (int)buzzerAvailable(), PIN_BUZZER,
            (unsigned long)BUZZER_MAX_MS);
    linkLog("PI_PWR_CUT: GPIO%d muc %d - CHI DOC, INPUT (HAS_PI_PWR_CUT = %d, khong bao gio lai)",
            PIN_PI_PWR_CUT, digitalRead(PIN_PI_PWR_CUT), (int)piCutAvailable());
    linkLog("motor IN (phai luon 0): GPIO%d=%d GPIO%d=%d GPIO%d=%d GPIO%d=%d",
            PIN_MOTOR_R_IN1, digitalRead(PIN_MOTOR_R_IN1), PIN_MOTOR_R_IN2, digitalRead(PIN_MOTOR_R_IN2),
            PIN_MOTOR_L_IN1, digitalRead(PIN_MOTOR_L_IN1), PIN_MOTOR_L_IN2, digitalRead(PIN_MOTOR_L_IN2));
    linkLog("GPIO35 khong co pull-up trong: tha can PHAI doc tho = 1 nho R keo len 10k NGOAI (chua do VOM)");
    doVbat();
}

// ---------------------------------------------------------------- bt: ep muc bao pin (thu coi)
// Ep tac dong may trang thai coi cua batt_core, KHONG sua mV do, KHONG $EVT gia.
// Tu 2026-11-21 t07_odom / t08_path cung co lenh nay (phan chung o battery.cpp) - o 2 env do
// `bt crit` CON dung motor qua safetyTick(); o t02 motor khong chay nen chi nghe coi.
static void doBt(const char* arg) {
    battCmdBt(arg, millis());         // phan chung - battery.cpp
    s_forced = battForceActive();     // da in dong xac nhan -> loop() khong in "het han" nua
}

static void help() {
    linkLog("t02 lenh: help | st (trang thai 1 lan) | im (bat/tat in %lu ms) | beep | vbat",
            (unsigned long)STREAM_MS);
    linkLog("t02 lenh: bt <none|low|crit> | sens | tof on|off|info");
    linkLog("t02: `bt low|crit` EP muc bao pin de nghe mau coi that (tu ve none sau %lu s); `bt none` tat ngay.",
            (unsigned long)(BATT_FORCE_TTL_MS / 1000));
    linkLog("t02: motor khong chay (4 chan IN giu LOW). Nhan can -> in su kien ngay. `st` in lai day du.");
}

static void onRaw(char* line) {
    if (strcmp(line, "st") == 0) doStatus();
    else if (strcmp(line, "im") == 0) { s_stream = !s_stream; linkLog("t02: in %lu ms = %d", (unsigned long)STREAM_MS, s_stream); }
    else if (strcmp(line, "beep") == 0) { buzzerBeep(BUZZER_BEEP_MS); linkLog("t02: coi %lu ms", (unsigned long)BUZZER_BEEP_MS); }
    else if (strcmp(line, "vbat") == 0) doVbat();
    else if (strncmp(line, "bt", 2) == 0 && (line[2] == 0 || line[2] == ' '))
        doBt(line[2] == ' ' ? line + 3 : "");
    else if (strcmp(line, "sens") == 0) doSens();
    else if (strncmp(line, "tof", 3) == 0 && (line[3] == 0 || line[3] == ' '))
        tofCmd(line[3] == ' ' ? line + 4 : nullptr);
    else if (strcmp(line, "help") == 0) help();
    else linkLog("lenh la: %s", line);
}

void setup() {
    ioSafePinsInit();   // DONG DAU TIEN
    linkInit();
    linkSendBoot();
    ioInit();
    i2cInit();
    battInit();         // ADC VBAT + may trang thai coi bao pin yeu (khong chan)
    tofInit();          // VL53L0X (sau i2cInit): do lien tuc; that bai -> tofPoll() tu thu lai
    s_bmpL = bumperPressedL();
    s_bmpR = bumperPressedR();
    doStatus();
    help();
    s_last = millis();
}

void loop() {
    linkPoll(onRaw);
    ioPoll();           // chong doi can + tat coi khi het thoi gian
    battPoll(millis()); // doc ADC theo chum + mau keu bao pin yeu (KHONG chan)
    tofPoll(millis()); // VL53L0X: doc theo co san sang (KHONG chan)

    bool forced = battForceActive();
    if (forced != s_forced) {
        s_forced = forced;
        if (!forced)
            linkLog("bt: het han %lu s -> tu ve none, coi theo so do that (muc that %s)",
                    (unsigned long)(BATT_FORCE_TTL_MS / 1000), battLevelName(battLevel()));
    }

    bool l = bumperPressedL(), r = bumperPressedR();
    if (l != s_bmpL) {
        s_bmpL = l;
        if (l) s_cntL++;
        linkLog("can TRAI (GPIO%d): %s | tho %d | dem %lu", PIN_BUMPER_L, l ? "NHAN" : "nha", bumperRawL(),
                (unsigned long)s_cntL);
    }
    if (r != s_bmpR) {
        s_bmpR = r;
        if (r) s_cntR++;
        linkLog("can PHAI (GPIO%d): %s | tho %d | dem %lu", PIN_BUMPER_R, r ? "NHAN" : "nha", bumperRawR(),
                (unsigned long)s_cntR);
    }

    uint32_t now = millis();
    if (!s_stream || now - s_last < STREAM_MS) return;
    s_last = now;
    linkLog("can tho L %d R %d | nhan L %d R %d | dem L %lu R %lu | GPIO%d %d",
            bumperRawL(), bumperRawR(), (int)l, (int)r, (unsigned long)s_cntL, (unsigned long)s_cntR,
            PIN_PI_PWR_CUT, digitalRead(PIN_PI_PWR_CUT));
}
