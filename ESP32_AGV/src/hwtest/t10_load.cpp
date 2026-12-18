// t10_load.cpp - BAN THU TAM (2026-12-01), CHI DO TAI, khong phat hanh. Xoa duoc ma khong anh huong env nao.
// Chuong trinh = NGUYEN VAN t08_path.cpp (include vao day, setup/loop doi ten) + lop do:
//   - thoi gian moi vong loop(): micros() quanh t08_loop()
//   - chu ky giua 2 lan speedCtrlTick() chay: linker --wrap, lay moc luc VAO ham cua lan tra ve true
//   - I2C (MPU6050 0x68, INA219 0x40, VL53L0X 0x29): linker --wrap 3 ham HAL cua core, do tung giao dich
//   - timeout: HAL tra ESP_ERR_TIMEOUT hoac giao dich keo dai >= I2C_TIMEOUT_MS
// Chi tich luy khi navMode() == RUN (xe dang chay lo trinh); du 60 s thi in $LOG "load:", lap lai moi 15 s
// khi xe dung. Chua du 60 s: moi lan xe dung in tien do.
// Co linker can co: -Wl,--wrap=_Z13speedCtrlTickv,--wrap=i2cWrite,--wrap=i2cRead,--wrap=i2cWriteReadNonStop
#include <Arduino.h>
#include <esp_err.h>
#include "esp32-hal-i2c.h"

#define setup t08_setup
#define loop t08_loop
#include "t08_path.cpp"
#undef setup
#undef loop

namespace {

constexpr uint64_t LOAD_WINDOW_US = 60000000ULL;
constexpr uint32_t LOAD_REPEAT_MS = 15000;

// O 2 us duoi 2 ms, o 100 us tu 2 ms den 102 ms, o cuoi = lon hon.
struct Hist {
    static constexpr int N = 2000;
    uint32_t b[N + 1];
    uint32_t n, mx;
    uint64_t sum;
    void add(uint32_t us) {
        uint32_t i = us < 2000 ? us / 2 : 1000 + (us - 2000) / 100;
        if (i > N) i = N;
        b[i]++;
        n++;
        sum += us;
        if (us > mx) mx = us;
    }
    uint32_t p99() const {   // can tren cua o chua mau thu ceil(0,99 n)
        uint32_t need = n - n / 100, c = 0;
        for (int i = 0; i < N; i++) {
            c += b[i];
            if (c >= need) return i < 1000 ? (i + 1) * 2 : 2000 + (i - 999) * 100;
        }
        return mx;
    }
    float avg() const { return n ? (float)((double)sum / n) : 0.0f; }
};

Hist s_hAll, s_hTick, s_hI2c, s_hI2cTick, s_hPeriod;
struct Dev { uint16_t addr; const char* name; uint32_t n, mx; uint64_t sum; };
Dev s_dev[3] = {{I2C_ADDR_MPU, "MPU6050", 0, 0, 0}, {I2C_ADDR_INA219, "INA219", 0, 0, 0},
                {I2C_ADDR_VL53, "VL53L0X", 0, 0, 0}};

bool s_rec = false, s_ticked = false, s_prevTickOk = false, s_prevRun = false, s_done = false;
uint32_t s_loopI2cUs = 0, s_prevTickUs = 0, s_prevT0 = 0, s_lastPrint = 0, s_late = 0;
uint32_t s_toWin = 0, s_toBoot = 0, s_errWin = 0, s_errBoot = 0, s_posted = 0;
uint64_t s_runUs = 0;

void noteI2c(uint16_t addr, uint32_t us, esp_err_t r) {
    bool to = r == ESP_ERR_TIMEOUT || us >= (uint32_t)I2C_TIMEOUT_MS * 1000u;
    if (to) s_toBoot++;
    if (r != ESP_OK) s_errBoot++;
    if (!s_rec) return;
    if (to) s_toWin++;
    if (r != ESP_OK) s_errWin++;
    s_loopI2cUs += us;
    for (Dev& d : s_dev)
        if (d.addr == addr) { d.n++; d.sum += us; if (us > d.mx) d.mx = us; }
}

void row(const char* name, const Hist& h) {
    linkLog("load: %s n=%lu tb=%.1f max=%lu p99=%lu us", name, (unsigned long)h.n, h.avg(),
            (unsigned long)h.mx, (unsigned long)h.p99());
}

void report() {
    linkLog("load: KET QUA cua so %.2f s xe RUN", s_runUs / 1e6);
    row("loop", s_hAll);
    row("loop_co_tick", s_hTick);
    row("i2c/vong", s_hI2c);
    row("i2c/vong_tick", s_hI2cTick);
    row("chu_ky_tick", s_hPeriod);
    linkLog("load: chu ky > %lu ms (+1 ms): %lu lan", (unsigned long)CTRL_PERIOD_MS, (unsigned long)s_late);
    for (const Dev& d : s_dev)
        linkLog("load: %s giaodich=%lu tb=%.1f max=%lu us", d.name, (unsigned long)d.n,
                d.n ? (float)((double)d.sum / d.n) : 0.0f, (unsigned long)d.mx);
    linkLog("load: timeout trong cua so=%lu tu luc boot=%lu", (unsigned long)s_toWin, (unsigned long)s_toBoot);
    linkLog("load: loi i2c (moi loai) cua so=%lu boot=%lu", (unsigned long)s_errWin, (unsigned long)s_errBoot);
}

}  // namespace

extern "C" {
esp_err_t __real_i2cWrite(uint8_t, uint16_t, const uint8_t*, size_t, uint32_t);
esp_err_t __real_i2cRead(uint8_t, uint16_t, uint8_t*, size_t, uint32_t, size_t*);
esp_err_t __real_i2cWriteReadNonStop(uint8_t, uint16_t, const uint8_t*, size_t, uint8_t*, size_t, uint32_t, size_t*);

esp_err_t __wrap_i2cWrite(uint8_t p, uint16_t a, const uint8_t* w, size_t n, uint32_t to) {
    uint32_t t = micros();
    esp_err_t r = __real_i2cWrite(p, a, w, n, to);
    noteI2c(a, micros() - t, r);
    return r;
}
esp_err_t __wrap_i2cRead(uint8_t p, uint16_t a, uint8_t* d, size_t n, uint32_t to, size_t* got) {
    uint32_t t = micros();
    esp_err_t r = __real_i2cRead(p, a, d, n, to, got);
    noteI2c(a, micros() - t, r);
    return r;
}
esp_err_t __wrap_i2cWriteReadNonStop(uint8_t p, uint16_t a, const uint8_t* w, size_t wn, uint8_t* d, size_t rn,
                                     uint32_t to, size_t* got) {
    uint32_t t = micros();
    esp_err_t r = __real_i2cWriteReadNonStop(p, a, w, wn, d, rn, to, got);
    noteI2c(a, micros() - t, r);
    return r;
}
}

bool __real__Z13speedCtrlTickv_cxx() asm("__real__Z13speedCtrlTickv");
bool __wrap__Z13speedCtrlTickv_cxx() asm("__wrap__Z13speedCtrlTickv");

bool __wrap__Z13speedCtrlTickv_cxx() {
    uint32_t t = micros();
    bool ran = __real__Z13speedCtrlTickv_cxx();
    if (ran) {
        s_ticked = true;
        if (s_rec) {
            if (s_prevTickOk) {
                uint32_t p = t - s_prevTickUs;
                s_hPeriod.add(p);
                if (p > (CTRL_PERIOD_MS + 1) * 1000u) s_late++;
            }
            s_prevTickUs = t;
            s_prevTickOk = true;
        }
    }
    return ran;
}

void setup() {
    ioSafePinsInit();   // DONG DAU TIEN (t08_setup goi lai, vo hai)
    t08_setup();
    linkLog("t10_load: BAN DO TAI - tu do khi xe RUN, du 60 s thi in 'load:'");
}

void loop() {
    bool run = !s_done && navMode() == NavMode::RUN;
    s_rec = run;
    s_loopI2cUs = 0;
    s_ticked = false;
    if (!run) s_prevTickOk = false;
    uint32_t t0 = micros();
    t08_loop();
    uint32_t dt = micros() - t0;
    s_rec = false;
    if (run) {
        s_hAll.add(dt);
        s_hI2c.add(s_loopI2cUs);
        if (s_ticked) { s_hTick.add(dt); s_hI2cTick.add(s_loopI2cUs); }
        if (s_prevRun) s_runUs += t0 - s_prevT0;
        if (s_runUs >= LOAD_WINDOW_US) s_done = true;
    }
    // In SAU khi vong da do xong, khong tinh vao so do.
    if (s_prevRun && !run && !s_done) linkLog("load: da do %.1f / 60 s", s_runUs / 1e6);
    s_prevRun = run;
    s_prevT0 = t0;
    if (s_done && navMode() != NavMode::RUN && (s_posted == 0 || millis() - s_lastPrint >= LOAD_REPEAT_MS)) {
        s_lastPrint = millis();
        s_posted++;
        report();
    }
}
