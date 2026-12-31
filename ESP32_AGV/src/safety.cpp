// safety.cpp - MOI (PLAN_AGV_NEW.md 2.3, bang an toan).
// Can va cham + pin kiet + vat can ToF (them 2026-11-21, nguoi dung duyet cho env new_t07_odom_map / new_t08_path_map):
// safetyTick() chay moi vong loop() cua env thu -> true = PHAI dung motor ngay. Hoi thiet bi qua
// bumperAvailable() / battAvailable() (KHONG #if HAS_* o day - quy tac cung quy tac du an), nen xe cu
// (HAS_BUMPER = 0, HAS_VBAT_ADC = 0) khong doi hanh vi mot ly nao.
#include <stdio.h>
#include <string.h>

#include "battery.h"
#include "bump_dir_core.h"
#include "config.h"
#include "safety.h"
#include "map_bounds.h"
#include "motbatt.h"
#include "pilost_core.h"
#include "i2c_health.h"
#include "power.h"
#include "tof.h"
#include "tof_gate_core.h"
#include "io.h"
#include "speed_ctrl.h"
#include "uart_link.h"

static uint16_t s_err = 0;
static uint32_t s_lastFrameMs = 0;
static uint32_t s_lastSetpointMs = 0;
static bool s_bmpL = false, s_bmpR = false;   // muc can da bao $EVT (chi phat khi doi muc)
static const char* s_stopWhy = "";
static bool s_tofBlock = false;               // chot vat can ToF: nha khi >= tofResumeMm()
static bool s_tofFailEvt = false;             // da phat $EVT,TOF_FAIL cho lan mat cam bien nay
static PiLostMon s_pi;                        // phat hien mat Pi (pilost_core.h, them 2026-11-21)
// Khung xe moi (2026-12-20): 4 cong tac o 4 goc nhung chi 2 chan doc (mac song song tung ben), nen
// TRUOC / SAU phai suy tu huong chuyen dong trong BUMP_DIR_WIN_MS truoc luc chot muc (bump_dir_core.h).
static BumpDirMon s_bmpDir;
static BumpSpot s_spotL = BumpSpot::UNKNOWN, s_spotR = BumpSpot::UNKNOWN;   // goc dang cham tung ben

void safetyInit() {
    s_err = 0;
    s_lastFrameMs = 0;
    s_lastSetpointMs = 0;
    s_bmpL = s_bmpR = false;
    s_stopWhy = "";
    s_tofBlock = false;
    s_tofFailEvt = false;
    s_pi = PiLostMon{};
    s_bmpDir = BumpDirMon{};
    s_spotL = s_spotR = BumpSpot::UNKNOWN;
}
void safetyOnValidFrame(uint32_t nowMs) { s_lastFrameMs = nowMs; }
void safetyOnSetpointCmd(uint32_t nowMs) { s_lastSetpointMs = nowMs; }

// ---------------------------------------------------------------- mat Pi (pilost_core.h)
bool safetyPiLost() { return piLostActive(s_pi); }
bool safetyPiLostReal() { return s_pi.lost; }
uint32_t safetyPiSilentMs(uint32_t nowMs) { return piLostSilentMs(nowMs, s_lastFrameMs, s_lastFrameMs != 0); }

static bool mapVerdict(const char* reason, const char** why) {
    if (RUN_MODE_ID != 2) reason = nullptr;   // chi che do MAP
    if (why) *why = reason;
    return reason == nullptr;
}
bool safetyMapBoundsOk(float x_mm, float y_mm, const char** why) { return mapVerdict(mapBoundsWhy(x_mm, y_mm), why); }
bool safetyMapTurnOk(float x_mm, float y_mm, const char** why) { return mapVerdict(mapTurnWhy(x_mm, y_mm), why); }
bool safetyMapTurnTayOk(float x_mm, float y_mm, const char** why) { return mapVerdict(mapTurnTayWhy(x_mm, y_mm), why); }
bool safetyMapMoveOk(float fwd_mm, const char** why) { return mapVerdict(mapMoveWhy(fwd_mm), why); }

// Watchdog lenh CMD_WATCHDOG_MS: chua nhan khung hop le nao tu luc khoi dong -> false (khong cho chay motor).
bool safetyLinkOk(uint32_t nowMs) {
    return s_lastFrameMs != 0 && (nowMs - s_lastFrameMs) <= CMD_WATCHDOG_MS;
}

// Muc bao pin DANG CO HIEU LUC: lenh go tay `bt low|crit` (battForce) de len tren so do that de thu
// duoc duong dung motor tren ban. mV do duoc va cac $EVT cua battery.cpp van la cua so do THAT.
static BattLevel battEffLevel() {
    if (!battAvailable()) return BattLevel::OK;
    return battForceActive() ? battForceLevel() : battLevel();
}

// Muc pin 3S CO HIEU LUC (ep bang `mbt low|crit`). MAT INA219 -> mot3sEffLevel() tra OK, nen
// "khong doc duoc" KHONG BAO GIO dung xe (quy tac cung tu PHA A).

// $EVT,<t_ms>,LIMIT,<L|R> / $EVT,<t_ms>,TOF_FAIL (PLAN 2.3 / 3.4).
// LIMIT phat DUNG MOT LAN moi lan can chuyen tu nha -> nhan; TOF_FAIL mot lan moi lan mat cam bien.
static void sendEvt2(const char* code, const char* arg, uint32_t nowMs) {
    char body[40];
    if (arg) snprintf(body, sizeof(body), "EVT,%lu,%s,%s", (unsigned long)nowMs, code, arg);
    else snprintf(body, sizeof(body), "EVT,%lu,%s", (unsigned long)nowMs, code);
    linkSendBody(body);
}

// $EVT,<t_ms>,LIMIT,<L|R>,<F|B|CCW|CW|0>: truong huong THEM O CUOI (2026-12-20) de ban Pi cu
// (chi doc truong 1) khong vo - xem docs/ARCHITECTURE.md bang khung.
static void sendEvt3(const char* code, const char* a, const char* b, uint32_t nowMs) {
    char body[48];
    snprintf(body, sizeof(body), "EVT,%lu,%s,%s,%s", (unsigned long)nowMs, code, a, b);
    linkSendBody(body);
}

// Huong chuyen dong DANG RA LENH (khong phai huong nho lai): dung cho luat nha.
static MoveDir cmdDir() {
    return moveDirOf(speedCtrlCmdL(), speedCtrlCmdR(), BUMP_DIR_CMD_DEAD);
}

// ---------------------------------------------------------------- goc can dang cham (khung xe moi)
const char* safetyBumpSpotL() { return s_bmpL ? bumpSpotCode(s_spotL) : nullptr; }
const char* safetyBumpSpotR() { return s_bmpR ? bumpSpotCode(s_spotR) : nullptr; }

MoveDir safetyBumpEscapeDir() {
    if (!bumperAvailable() || (!s_bmpL && !s_bmpR)) return MoveDir::NONE;
    return bumpEscape(s_bmpL ? s_spotL : BumpSpot::UNKNOWN, s_bmpR ? s_spotR : BumpSpot::UNKNOWN);
}
const char* safetyBumpEscape() {
    const MoveDir d = safetyBumpEscapeDir();
    return d == MoveDir::NONE ? nullptr : moveDirCode(d);
}

bool safetyStopNow() {
    if (bumperAvailable() && (bumperPressedL() || bumperPressedR())) return true;
    if (battEffLevel() == BattLevel::CRIT) return true;
    if (mot3sEffLevel() == Bat3sLevel::CRIT) return true;   // pin 3S kiet (ban 5.23)
    return s_tofBlock;
}

const char* safetyHardStopWhy() {
    if (bumperAvailable() && (bumperPressedL() || bumperPressedR())) return "BUMP";
    if (battEffLevel() == BattLevel::CRIT || mot3sEffLevel() == Bat3sLevel::CRIT) return "BATT";
    return nullptr;   // chot ToF KHONG chan o day: no chi chan lenh tien (safetyTick)
}

const char* safetyJogWhy(MoveDir d, bool& esc) {
    esc = false;
    if (battEffLevel() == BattLevel::CRIT || mot3sEffLevel() == Bat3sLevel::CRIT) return "BATT";
    if (bumperAvailable() && (bumperPressedL() || bumperPressedR())) {
        const MoveDir thoat = safetyBumpEscapeDir();
        if (thoat == MoveDir::NONE || d != thoat) return "BUMP";
        esc = true;
    }
    if (d == MoveDir::FWD && tofAvailable() && tofEnabled()) {
        const int mm = tofFiltMm();
        if (s_tofBlock || (mm >= 0 && mm < tofStopMm())) return "TOF";
    }
    return nullptr;
}
void safetyBumpForget() { s_spotL = s_spotR = BumpSpot::UNKNOWN; }

const char* safetyStopWhy() { return s_stopWhy; }

bool safetyTick(uint32_t nowMs) {
    // TODO (buoc 4-8): SETPOINT_TTL_MS (VEL/WHL/PWM), I2C, ket banh, trang thai FAULT.
    const char* why = nullptr;

    // 1. Can va cham: io.cpp da chong doi BUMPER_DEBOUNCE_MS (20 ms); safetyTick chay moi vong loop()
    //    nen tu luc chot muc den luc dung motor < 1 ms -> tong <= ~25 ms (yeu cau PLAN: <= 40 ms).
    //    Khung xe moi (2026-12-20): ghi nho huong chuyen dong de biet goc nao cham (bump_dir_core.h).
    //    Uu tien LENH DAT; khong co lenh dat (vd da nha ga, xe con tru) thi lay rpm DO DUOC.
    {
        MoveDir d = cmdDir();
        if (d == MoveDir::NONE) d = moveDirOf(speedCtrlRpmL(), speedCtrlRpmR(), BUMP_DIR_RPM_DEAD);
        bumpDirNote(s_bmpDir, nowMs, d);
    }
    if (bumperAvailable()) {
        bool l = bumperPressedL(), r = bumperPressedR();
        const MoveDir d = bumpDirRecent(s_bmpDir, nowMs, BUMP_DIR_WIN_MS);
        if (l != s_bmpL) {
            s_bmpL = l;
            s_spotL = l ? bumpSpotOf(true, d) : BumpSpot::UNKNOWN;
            if (l) {
                s_err |= ERR_LIM_L;
                sendEvt3("LIMIT", "L", moveDirCode(d), nowMs);
                buzzerBeep(SAFETY_BUMP_BEEP_MS);
            }
        }
        if (r != s_bmpR) {
            s_bmpR = r;
            s_spotR = r ? bumpSpotOf(false, d) : BumpSpot::UNKNOWN;
            if (r) {
                s_err |= ERR_LIM_R;
                sendEvt3("LIMIT", "R", moveDirCode(d), nowMs);
                buzzerBeep(SAFETY_BUMP_BEEP_MS);
            }
        }
        // Con dang nhan -> giu lenh dung, TRU khi dang ra dung lenh thoat (TODO PLAN 2.3 da lam
        // 2026-12-20): cham phia truoc chi cho LUI, cham phia sau chi cho TIEN. Khong ro goc nao,
        // hoac cham ca hai dau xe -> khong co duong thoat, dung nhu cu.
        if (l || r) {
            const MoveDir thoat = safetyBumpEscapeDir();
            if (!(thoat != MoveDir::NONE && cmdDir() == thoat)) why = "BUMP";
        }
    }

    // 2. Pin: mau keu do battery.cpp lo (may trang thai millis(), khong chan). O day chi dung motor
    //    o muc nguy kich; muc canh bao chi bat co de len $STA err_hex.
    if (battAvailable()) {
        BattLevel lv = battEffLevel();
        s_err &= (uint16_t)~(ERR_BATT_LOW | ERR_BATT_CRIT);
        if (lv == BattLevel::CRIT) {
            s_err |= ERR_BATT_CRIT;
            if (!why) why = "BATT";
        } else if (lv == BattLevel::WARN) {
            s_err |= ERR_BATT_LOW;
        }
    }

    // 2b. INA219 (them 2026-11-24, PHA A): MAT KET NOI -> bat co ERR_INA len $STA err_hex.
    //     CHI bao hieu, KHONG dung xe va KHONG coi la pin kiet.
    if (powerAvailable()) {
        if (powerPresent()) s_err &= (uint16_t)~ERR_INA;
        else s_err |= ERR_INA;
    }

    // 2c. Pin 3S cua motor (them 2026-11-24, ban 5.23 PHA B): CRIT -> DUNG XE, LOW -> chi bat co.
    //     mot3sEffLevel() da lo phan "mat INA219 -> OK" nen o day khong can kiem tra lai: khong co
    //     so do thi KHONG BAO GIO dung xe. Uu tien ly do: BUMP > BATT (1S) > BAT3S (giong bang coi).
    if (mot3sAvailable()) {
        const Bat3sLevel lv3 = mot3sEffLevel();
        s_err &= (uint16_t)~(ERR_BAT3S_LOW | ERR_BAT3S_CRIT);
        if (lv3 == Bat3sLevel::CRIT) {
            s_err |= ERR_BAT3S_CRIT;
            if (!why) why = "BAT3S";
        } else if (lv3 == Bat3sLevel::WARN) {
            s_err |= ERR_BAT3S_LOW;
        }
    }

    // 3. ToF phia truoc: CHI chan khi dang tien. Dung TRUNG VI TOF_MEDIAN_N mau lien tiep (tofFiltMm())
    //    nen 1 mau nhieu khong dung xe duoc. Chot lai den khi >= tofResumeMm() moi nha (tre tro) - neu
    //    khong thi `go` lai lao vao vat can ngay. Chot CHI CHAN LENH TIEN: quay / lui van chay (1.5.2).
    if (tofAvailable()) {
        if (!tofOk()) {
            s_err |= ERR_TOF;
            if (!s_tofFailEvt) { s_tofFailEvt = true; sendEvt2("TOF_FAIL", nullptr, nowMs); }
        } else {
            s_err &= (uint16_t)~ERR_TOF;
            s_tofFailEvt = false;
        }
        int mm = tofFiltMm();
        // Chi chan khi LENH la tien (tof_gate_core.h): tia ToF nhin phia truoc, lui / quay tai cho khong bi chan.
        s_tofBlock = tofBlockStep(s_tofBlock, tofEnabled(), mm, speedCtrlCmdForward(), tofStopMm(), tofResumeMm());
        if (s_tofBlock) s_err |= ERR_OBST;          // co bao theo CHOT (vat con do), ke ca khi dang quay / lui
        else s_err &= (uint16_t)~ERR_OBST;
        if (tofStopsMotion(s_tofBlock, speedCtrlCmdForward()) && !why) why = "TOF";
    }

    // 4. MAT Pi (them 2026-11-21, nguoi dung duyet): khong nhan duoc khung hop le nao >= PI_LOST_MS
    //    (60 s) -> coi keu nhip tich lien tuc de NGUOI biet Pi da chet (21/11 22:33 Pi sap ma tren xe
    //    khong co dau hieu nao). GIAM SAT THU DONG - ESP khong gui gi them, vi agv-link luon $PING
    //    dinh ky (200 ms CHAY_XE / 10 s NGHI). KHONG dung motor: viec do la cua watchdog lenh 500 ms
    //    (nav.cpp -> PAUSE LINK) nen KHONG them vao `why`. Mau coi + uu tien: battery.cpp.
    PiLostOut pl = piLostStep(s_pi, nowMs, s_lastFrameMs, s_lastFrameMs != 0);
    if (pl.enterLost) {
        sendEvt2("PI_LOST", nullptr, nowMs);      // Pi dang chet -> khung nay co the khong ai nhan
    } else if (pl.back) {
        char sec[12];
        snprintf(sec, sizeof(sec), "%lu", (unsigned long)pl.downSec);
        sendEvt2("PI_BACK", sec, nowMs);          // Pi len lai -> day la ban ghi "da mat bao lau"
    }

    s_stopWhy = why ? why : "";
    return why != nullptr;
}

// Lenh go tay `pl [test|none]` (env t07 / t08). `pl test` ep trang thai PI_LOST PI_LOST_TEST_MS de
// NGHE mau coi tren ban; giong `bt` cua pin: KHONG sinh $EVT gia, KHONG dung motor, tu thoi khi het han.
void safetyCmdPl(const char* arg, uint32_t nowMs) {
    if (arg && strcmp(arg, "test") == 0) {
        piLostForce(s_pi, nowMs, PI_LOST_TEST_MS);
        // Ban 1.1.0 (hang muc B): TACH 2 dong - ghep lai 118 ky tu, LUON bi cat.
        linkLog("pl test: EP trang thai PI_LOST %lu s - coi keu nhip %lu/%lu ms (uu tien duoi BATT CRIT)",
                (unsigned long)(PI_LOST_TEST_MS / 1000), (unsigned long)BUZZ_PILOST_ON_MS,
                (unsigned long)BUZZ_PILOST_OFF_MS);
        linkLog("pl test: KHONG co $EVT gia, KHONG dung motor");
        return;
    }
    if (arg && strcmp(arg, "none") == 0) {
        piLostForce(s_pi, nowMs, 0);
        linkLog("pl none: THOI ep - coi tra ve theo so do that (PI_LOST that: %d)", (int)s_pi.lost);
        return;
    }
    if (arg && arg[0]) { linkLog("pl: cu phap `pl` (xem) | `pl test` (ep %lu s) | `pl none`",
                                 (unsigned long)(PI_LOST_TEST_MS / 1000)); return; }
    uint32_t im = safetyPiSilentMs(nowMs);
    linkLog("pl: im lang %.1f s / nguong %lu s; PI_LOST that %d, dang ep %d; khung hop le cuoi %s",
            im / 1000.0, (unsigned long)(PI_LOST_MS / 1000), (int)s_pi.lost, (int)s_pi.force,
            s_lastFrameMs != 0 ? "co" : "CHUA CO LAN NAO (tinh tu luc khoi dong)");
}

uint16_t safetyErrors() { return s_err; }

// Lenh CLR: tu choi khi nguyen nhan con (can con nhan / pin con kiet).
// TODO (PLAN 2.3): can VAN dang nhan khi CLR -> chi cho phep lui, lenh khac NAK BUMP.
// Chot ToF cung duoc nha o day (nguoi dung co the da don vat can).
bool safetyClear() {
    if (tofAvailable() && tofEnabled() && s_tofBlock) {
        int mm = tofFiltMm();
        if (mm >= 0 && mm >= tofResumeMm()) s_tofBlock = false;   // vat can da don -> nha chot
    }
    if (safetyStopNow()) return false;
    s_err = 0;
    s_bmpL = s_bmpR = false;
    s_stopWhy = "";
    s_tofBlock = false;
    return true;
}
