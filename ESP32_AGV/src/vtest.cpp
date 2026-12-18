// vtest.cpp - xem vtest.h. Ban 1.2.0 hang muc E; ban 1.3.0 hang muc B2 them `acc` / `brake` / `stop`.
//
// CAU TRUC: mot may trang thai chay tren tick 20 ms co san (speedCtrlTick cua env thu). Moi buoc di qua
// PREP (motor tat, xoa bo dem) -> RUN (lai motor, gom mau) -> dong tom tat -> nghi VTEST_PAUSE_MS -> buoc
// sau. Khong co delay() o dau ca: moi cho doi deu bang moc millis().
//
// VI SAO GOP HAI CHE DO VAO MOT MA: bon buoc dau (tien / lui / cw / ccw) do CUNG mot thu va tom tat
// CUNG mot kieu; chi khac cach lai. Viet hai ban se lech nhau ngay lan sua dau tien.
#include "vtest.h"

#include <Arduino.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>

#include "board.h"
#include "accel.h"
#include "accel_core.h"
#include "config.h"
#include "encoder.h"
#include "gyrocw.h"
#include "kinematics.h"
#include "move_core.h"
#include "odometry.h"
#include "pitch.h"
#include "pitch_core.h"
#include "safety.h"
#include "speed_ctrl.h"
#include "tof.h"
#include "uart_link.h"
#include "vmax.h"
#include "vtest_core.h"
#include "wbase.h"

// ---------------------------------------------------------------- trang thai
enum class Mode { OFF, AIR, FLOOR, ACC, BRAKE, STOP };
enum class St { OFF, PREP, RUN, PAUSE };

// Pha BEN TRONG mot buoc - chi ba che do cua ban 1.3.0 dung.
//   ACC:            P_UP (tang toc do goc ngoc) -> P_BACK (lui ve cho cu)
//   BRAKE / STOP:   P_UP (tang toc den V_XE_MAX) -> P_BRAKE (phanh / cat PWM) -> P_SETTLE (cho yen, doc ToF)
enum class Ph { UP, BACK, BRAKE, SETTLE };

// Khai bao SOM vi stepName() ngay duoi doc no.
static Mode s_mode = Mode::OFF;

// Thu tu buoc. air dung 4 buoc dau; floor dung ca 7.
enum Step { S_FWD = 0, S_BACK, S_CW, S_CCW, S_ACCEL, S_DECEL, S_ESTOP, S_N };

static const char* stepName(int s) {
    if (s_mode == Mode::ACC) return "quet gia toc";
    if (s_mode == Mode::BRAKE) return "phanh ABS";
    if (s_mode == Mode::STOP) return "cat PWM";
    switch (s) {
        case S_FWD: return "tien";
        case S_BACK: return "lui";
        case S_CW: return "xoay cw";
        case S_CCW: return "xoay ccw";
        case S_ACCEL: return "tang toc";
        case S_DECEL: return "giam toc";
        case S_ESTOP: return "dung khan";
        default: return "?";
    }
}

struct StepRes {
    bool done;
    bool ok;             // false = buoc bi dung som (ly do o why)
    const char* why;
    VtAcc vL, vR;        // toc do tung banh [mm/s] (do lon)
    VtAcc wGyro, wEnc;   // omega [do/s] (dau ROS)
    float distMm;        // quang duong trung binh 2 banh (do lon)
    float thErrDeg;      // chi buoc xoay: goc cuoi - 360 (dau giu theo chieu)
    uint32_t ms;
    // --- ban 1.3.0: goc ngoc + so do cua acc / brake / stop
    float pitchMaxDeg;   // |goc ngoc| lon nhat trong buoc (giu DAU cua gia tri lon nhat do)
    float accUsed;       // [mm/s2] muc gia toc da dung (che do ACC)
    float stopMm;        // [mm] quang duong tu luc bat dau phanh / cat PWM den khi dung yen
    float stopTofMm;     // [mm] cung quang do nhung do bang ToF (< 0 = khong co)
    float vAtBrake;      // [mm/s] toc do luc bat dau phanh
    float vPeakMmS;      // [mm/s] toc do dinh cua buoc
    uint32_t nRelease;   // so lan ABS phai NHA
    uint32_t nSlip;      // so tick thay dau hieu truot
    bool pitchHard;      // true = da cham nguong CUNG 8 do -> da cat PWM
};

static St s_st = St::OFF;
static int s_step = 0;
static uint32_t s_tStep = 0;      // moc bat dau buoc (RUN)
static uint32_t s_tPause = 0;
static uint32_t s_tCsv = 0;
static int32_t s_c0L = 0, s_c0R = 0;
static int32_t s_cPrevL = 0, s_cPrevR = 0;
static float s_th0Gyro = 0;
static float s_thPrevGyro = 0, s_thPrevEnc = 0;
static float s_v = 0;             // toc do dat hien tai (profile)
// Che do ACC quet toi VTEST_ACC_SWEEP_MAX muc, NHIEU hon S_N = 7 buoc cua floor -> mang phai lay so LON hon,
// khong thi `s_res[s_step]` ghi tran ra ngoai.
constexpr int VTEST_RES_N = S_N > VTEST_ACC_SWEEP_MAX ? S_N : VTEST_ACC_SWEEP_MAX;
static StepRes s_res[VTEST_RES_N];
static_assert(VTEST_RES_N >= S_N && VTEST_RES_N >= VTEST_ACC_SWEEP_MAX, "mang ket qua phai du cho ca 2 che do");

// rieng buoc 5 / 6 / 7
static float s_vPeak = 0;
static uint32_t s_t90 = 0;        // ms tu dau buoc den khi dat VTEST_T90_FRAC x V_max (0 = chua dat)
static float s_decelStartMm = 0;  // quang duong luc bat dau giam toc
static bool s_decelPhase = false;
static int s_tofTrigMm = -1, s_tofStopMm2 = -1;
static float s_estopEncAtTrig = 0;  // quang duong encoder TAI luc ToF kich hoat
static float s_estopEncMm = 0;      // quang duong encoder TU luc kich hoat den khi dung yen
static int s_stillN = 0;            // so tick lien tiep khong co count nao (de biet xe da dung yen)

// rieng ban 1.3.0: acc / brake / stop
static Ph s_ph = Ph::UP;
static uint32_t s_tPh = 0;          // moc bat dau pha hien tai
static float s_accNow = 0;          // muc gia toc dang quet (che do ACC)
static int s_kLastOk = -1;          // muc quet CUOI CUNG con duoi nguong ngoc (-1 = chua co muc nao dat)
static float s_upDistMm = 0;        // quang duong cua pha UP (de lui ve dung bay nhieu)
static float s_brakeStartMm = 0;    // quang duong luc bat dau phanh
static float s_brakeTofMm = -1;     // ToF luc bat dau phanh
static float s_vPrevTick = 0;       // van toc tick truoc (de tinh giam toc -> phat hien truot)
static AbsState s_abs;

static int stepCount() {
    switch (s_mode) {
        case Mode::AIR: return 4;
        case Mode::FLOOR: return S_N;
        case Mode::ACC: return accSweepSteps();
        default: return 1;   // BRAKE / STOP: mot buoc
    }
}

static bool isNew13() { return s_mode == Mode::ACC || s_mode == Mode::BRAKE || s_mode == Mode::STOP; }

// ---------------------------------------------------------------- tien ich
static void sendCsv(const char* fmt, ...) __attribute__((format(printf, 1, 2)));
static void sendCsv(const char* fmt, ...) {
    char body[PROTO_BODY_MAX + 1];
    int n = snprintf(body, sizeof(body), "CSV,");
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(body + n, sizeof(body) - n, fmt, ap);
    va_end(ap);
    linkSendBody(body);
}

// Chieu cua buoc: +1 / -1 cho di thang, va dau goc cho buoc xoay (ROS: + = ccw).
static bool stepIsTurn(int s) { return s == S_CW || s == S_CCW; }
static float stepDir(int s) {
    switch (s) {
        case S_BACK: return -1.0f;
        case S_CW: return -1.0f;    // cw = goc GIAM (ROS)
        default: return 1.0f;
    }
}

static void motorsOff() {
    speedCtrlSetRpm(0, 0);
    speedCtrlOff();
}

bool vtestActive() { return s_mode != Mode::OFF; }
const char* vtestModeName() {
    switch (s_mode) {
        case Mode::AIR: return "air";
        case Mode::FLOOR: return "floor";
        case Mode::ACC: return "acc";
        case Mode::BRAKE: return "brake";
        case Mode::STOP: return "stop";
        default: return "";
    }
}

// ---------------------------------------------------------------- ket thuc ca bai thu
static void summary();

static void finish(const char* why) {
    motorsOff();
    sendCsv("END,VT,%s", why);
    summary();
    tofClearVCmd();     // tra nguong ToF ve V_XE_MAX (loi truoc 1.5.0: ket o toc do cua bai thu)
    s_mode = Mode::OFF;
    s_st = St::OFF;
}

// ---------------------------------------------------------------- bat dau / ket thuc mot buoc
static void stepBegin(uint32_t nowMs) {
    encRead(s_c0L, s_c0R);
    s_cPrevL = s_c0L;
    s_cPrevR = s_c0R;
    OdomDiag d = odomDiag();
    s_th0Gyro = s_thPrevGyro = d.thGyroDeg;
    s_thPrevEnc = d.thEncDeg;
    s_v = 0;
    s_vPeak = 0;
    s_t90 = 0;
    s_decelPhase = false;
    s_decelStartMm = 0;
    s_tofTrigMm = s_tofStopMm2 = -1;
    s_estopEncAtTrig = 0;
    s_estopEncMm = 0;
    s_stillN = 0;
    // --- ban 1.3.0
    s_ph = Ph::UP;
    s_tPh = nowMs;
    s_upDistMm = 0;
    s_brakeStartMm = 0;
    s_brakeTofMm = -1;
    s_vPrevTick = 0;
    s_accNow = s_mode == Mode::ACC ? accSweepMmS2(s_step) : accMmS2();
    absReset(s_abs, 0.0f);
    // Goc ngoc: xoa de moi buoc do lai tu dau (loc bu hoi ve goc gia toc ke trong ~1 s nghi giua 2 buoc).
    if (isNew13()) pitchResetState();
    StepRes& r = s_res[s_step];
    r = StepRes{};
    r.why = "";
    vtAccReset(r.vL);
    vtAccReset(r.vR);
    vtAccReset(r.wGyro);
    vtAccReset(r.wEnc);
    s_tStep = nowMs;
    s_tCsv = nowMs;
    // Nguong ToF phai tinh theo toc do bai thu nay se dat, khong phai theo lan truoc.
    tofSetVCmd(s_mode == Mode::AIR ? 0.0f : vXeMaxMmS());
    linkLog("vtest %s buoc %d/%d: %s - bat dau", vtestModeName(), s_step + 1, stepCount(), stepName(s_step));
}

// In tom tat mot buoc. TACH DONG theo ngan sach khung (PROTO_BODY_MAX) - dong ghep lai se bi cat.
static void stepLog(const StepRes& r) {
    linkLog("vtest %s: %s | %s | %lu ms | quang %.0f mm", vtestModeName(), stepName(s_step),
            r.ok ? "DAT" : "DUNG SOM", (unsigned long)r.ms, (double)r.distMm);
    if (!r.ok) linkLog("vtest %s: ly do dung som = %s - KHONG dung so do nay", stepName(s_step), r.why);
    linkLog("vtest %s: banh L %.0f mm/s (%.0f..%.0f) | banh R %.0f mm/s (%.0f..%.0f)", stepName(s_step),
            (double)vtAccMean(r.vL), (double)r.vL.mn, (double)r.vL.mx, (double)vtAccMean(r.vR),
            (double)r.vR.mn, (double)r.vR.mx);
    if (isNew13())
        linkLog("vtest %s: goc ngoc lon nhat %.1f do (nhac %.0f, cung %.0f) | %s", stepName(s_step),
                (double)r.pitchMaxDeg, (double)PITCH_WARN_DEG, (double)PITCH_HARD_DEG,
                pitchAvailable() ? "do duoc" : "KHONG CO MPU - so nay vo nghia");
    linkLog("vtest %s: lech 2 banh %.1f %% | %d mau (bo %lu ms dau)", stepName(s_step),
            (double)vtDiffPct(vtAccMean(r.vL), vtAccMean(r.vR)), r.vL.n, (unsigned long)VTEST_SKIP_MS);
    if (stepIsTurn(s_step)) {
        linkLog("vtest %s: w gyro %.1f do/s | w encoder %.1f do/s | lech %.1f %%", stepName(s_step),
                (double)vtAccMean(r.wGyro), (double)vtAccMean(r.wEnc),
                (double)vtDiffPct(vtAccMean(r.wGyro), vtAccMean(r.wEnc)));
        if (s_mode == Mode::FLOOR)
            linkLog("vtest %s: goc cuoi lech %.1f do so voi %.0f do", stepName(s_step), (double)r.thErrDeg,
                    (double)VTEST_FLOOR_TURN_DEG);
        else   // air: khong quay du vong nao, chi bao da xoay bao nhieu do trong %lu ms
            linkLog("vtest %s: xoay duoc %.1f do trong %lu ms (ke banh, khong co moc 360 do)",
                    stepName(s_step), (double)r.thErrDeg, (unsigned long)r.ms);
    }
}

static void stepEnd(uint32_t nowMs, bool ok, const char* why) {
    motorsOff();
    StepRes& r = s_res[s_step];
    r.done = true;
    r.ok = ok;
    r.why = why ? why : "";
    r.ms = nowMs - s_tStep;
    r.vPeakMmS = s_vPeak;
    stepLog(r);
    // Rieng ba buoc cuoi cua floor co so lieu rieng.
    if (s_step == S_ACCEL)
        linkLog("vtest tang toc: dat 90 %% cua %.0f mm/s sau %lu ms | dinh %.0f mm/s (vot lo %.1f %%)",
                (double)vXeMaxMmS(), (unsigned long)s_t90, (double)s_vPeak,
                (double)vtOvershootPct(s_vPeak, vXeMaxMmS()));
    else if (s_step == S_DECEL)
        linkLog("vtest giam toc: quang giam toc %.0f mm (hinh thang, A = %.0f mm/s2)",
                (double)(r.distMm - s_decelStartMm), (double)MOVE_ACC_MM_S2);
    else if (s_step == S_ESTOP) {
        if (s_tofTrigMm > 0 && s_tofStopMm2 > 0)
            linkLog("vtest dung khan: ToF kich hoat o %d mm, dung yen o %d mm -> quang that %d mm",
                    s_tofTrigMm, s_tofStopMm2, s_tofTrigMm - s_tofStopMm2);
        else
            linkLog("vtest dung khan: ToF KHONG kich hoat (%d / %d mm) - khong co so truot",
                    s_tofTrigMm, s_tofStopMm2);
        if (s_tofTrigMm > 0 && s_tofStopMm2 > 0)
            linkLog("vtest dung khan: encoder %.0f mm -> TRUOT %.0f mm (am = banh quay ma xe khong di)",
                    (double)s_estopEncMm, (double)vtSlipMm(s_tofTrigMm, s_tofStopMm2, s_estopEncMm));
    }
    s_st = St::PAUSE;
    s_tPause = nowMs;
}

// ---------------------------------------------------------------- tom tat ca bai thu
static void summaryNew13();

static void summary() {
    if (isNew13()) { summaryNew13(); return; }
    const float fL = vtAccMean(s_res[S_FWD].vL), fR = vtAccMean(s_res[S_FWD].vR);
    const float bL = vtAccMean(s_res[S_BACK].vL), bR = vtAccMean(s_res[S_BACK].vR);
    linkLog("vtest %s XONG: tien %.0f/%.0f mm/s | lui %.0f/%.0f mm/s (L/R)", vtestModeName(), (double)fL,
            (double)fR, (double)bL, (double)bR);
    linkLog("vtest: chenh tien/lui L %.1f %% R %.1f %%", (double)vtDiffPct(fL, bL), (double)vtDiffPct(fR, bR));
    const float wCw = vtAccMean(s_res[S_CW].wGyro), wCcw = vtAccMean(s_res[S_CCW].wGyro);
    linkLog("vtest: w cw %.1f | ccw %.1f do/s | chenh %.1f %%", (double)wCw, (double)wCcw,
            (double)vtDiffPct(wCw, wCcw));
    const bool all4 = s_res[S_FWD].ok && s_res[S_BACK].ok && s_res[S_CW].ok && s_res[S_CCW].ok;
    if (!all4) {
        linkLog("vtest: CO BUOC DUNG SOM -> khong de xuat so nao (chay lai sau khi don nguyen nhan)");
        return;
    }
    // HANG MUC B5 (ban 1.3.0, nguoi dung duyet 2026-11-28): KHONG goi y gkcw o che do `air`.
    // Ly do do duoc ngay 28/11 (data/2026-11-28/README.md muc 8.1): xe KE BANH thi banh quay nhung THAN XE
    // dung yen, nen gyro doc dung 0 do/s o CA hai buoc xoay (encoder bao +-700 do/s la goc AO suy tu count).
    // vtSuggestGkcw(0, 0, k) chi tra lai k - mot dong vo nghia lam nguoi doc tuong co so de xuat.
    if (s_mode == Mode::AIR) {
        linkLog("vtest air: khong goi y gkcw - ke banh thi than xe dung yen, gyro doc 0 o ca 2 chieu");
        linkLog("vtest air: so KE BANH la tran tren KHONG TAI - KHONG go vao `vmax`, phai chay `vtest floor`");
        return;
    }
    // De xuat gkcw: chi co y nghia khi hai chieu quay deu nhau (xem vtest_core.h).
    const float k = vtSuggestGkcw(wCw, wCcw, gyroCwK());
    linkLog("vtest: goi y gkcw %.4f (dang %.4f) - chi dung khi goc cuoi cw / ccw lech CUNG chieu",
            (double)k, (double)gyroCwK());
    const int sug = vtSuggestVmax(fL, fR, bL, bR);
    if (sug <= 0) { linkLog("vtest floor: thieu so do -> khong de xuat V_XE_MAX"); return; }
    linkLog("vtest floor: DE XUAT V_XE_MAX = %d mm/s (banh cham nhat %.0f tru %d %%) - go `vmax %d`", sug,
            (double)vtSlowest4(fL, fR, bL, bR), VTEST_VMAX_MARGIN_PCT, sug);
}

// ---------------------------------------------------------------- tom tat ba che do ban 1.3.0
static void summaryNew13() {
    if (s_mode == Mode::ACC) {
        linkLog("vtest acc XONG: quet %d muc, muc cuoi con DAT = %s", s_step + 1,
                s_kLastOk >= 0 ? "co" : "KHONG CO MUC NAO");
        for (int i = 0; i <= s_step && i < VTEST_RES_N; i++) {
            const StepRes& x = s_res[i];
            linkLog("vtest acc: muc %.0f mm/s2 | ngoc lon nhat %.1f do | dinh %.0f mm/s | %s",
                    (double)x.accUsed, (double)x.pitchMaxDeg, (double)x.vPeakMmS,
                    x.pitchHard ? "CAT PWM (nguong cung)" : (pitchOverWarn(x.pitchMaxDeg) ? "ngoc qua" : "DAT"));
        }
        const int sug = accSuggestAcc(s_kLastOk);
        if (sug <= 0) {
            linkLog("vtest acc: NGAY MUC DAU %.0f mm/s2 da ngoc qua - khong de xuat gi, giam VTEST_ACC_START_MM_S2",
                    (double)accSweepMmS2(0));
            return;
        }
        linkLog("vtest acc: DE XUAT acc = %d mm/s2 (muc cuoi con dat %.0f tru %d %%) - go `acc %d`", sug,
                (double)accSweepMmS2(s_kLastOk), VTEST_ACC_MARGIN_PCT, sug);
        linkLog("vtest acc: `dec` KHONG do o day - chay `vtest brake` de co so giam toc");
        return;
    }
    // BRAKE / STOP
    const StepRes& x = s_res[0];
    const StopDist d = stopDistPick(x.stopMm, x.stopTofMm);
    linkLog("vtest %s XONG: toc do luc bat dau %.0f mm/s | ngoc lon nhat %.1f do", vtestModeName(),
            (double)x.vAtBrake, (double)x.pitchMaxDeg);
    linkLog("vtest %s: quang dung %.0f mm (encoder %.0f mm%s)", vtestModeName(), (double)d.useMm,
            (double)d.encMm, d.fromTof ? ", ToF LON hon -> da co truot" : "");
    if (x.stopTofMm > 0.0f)
        linkLog("vtest %s: ToF do duoc %.0f mm - lech encoder %.0f mm = quang BANH KHOA MA XE CON DI",
                vtestModeName(), (double)x.stopTofMm, (double)(x.stopTofMm - x.stopMm));
    else
        linkLog("vtest %s: KHONG co so ToF (khong co vat can truoc mui) -> encoder la CHAN DUOI cua quang dung",
                vtestModeName());
    if (d.useMm > 1e-3f)
        linkLog("vtest %s: giam toc trung binh %.0f mm/s2 | %lu tick thay truot", vtestModeName(),
                (double)stopDecelMmS2(x.vAtBrake, d.useMm), (unsigned long)x.nSlip);
    if (s_mode == Mode::BRAKE) {
        linkLog("vtest brake: ABS phai NHA %lu lan (doc %ld %%/s, nha %ld %%, giu %lu tick)",
                (unsigned long)x.nRelease, VTEST_BRAKE_SLOPE_PCT_S, VTEST_BRAKE_RELEASE_PCT,
                (unsigned long)VTEST_BRAKE_HOLD_TICKS);
        const int sug = (int)stopDecelMmS2(x.vAtBrake, d.useMm);
        if (decOk(sug))
            linkLog("vtest brake: DE XUAT dec = %d mm/s2 (giam toc dat duoc that) - go `dec %d`", sug, sug);
        else
            linkLog("vtest brake: giam toc do duoc %d mm/s2 NGOAI khoang %ld..%ld - khong de xuat", sug,
                    DEC_MIN_MM_S2, DEC_MAX_MM_S2);
    }
}

// ---------------------------------------------------------------- lai motor cua mot buoc
static void drive(int step, float distDoneMm) {
    int sgnL, sgnR;
    const bool turn = stepIsTurn(step);
    moveWheelSigns(turn, stepDir(step), sgnL, sgnR);
    if (s_mode == Mode::AIR) {
        // Ke banh: ho vong +-100 % - do chinh TRAN cua phan cung, khong qua vong kin.
        speedCtrlSetOpenPct(sgnL * 100.0f, sgnR * 100.0f);
        return;
    }
    const float vMax = vXeMaxMmS();
    float target = turn ? moveWheelDistMm(true, VTEST_FLOOR_TURN_DEG, wheelBaseMm()) : VTEST_FLOOR_DIST_MM;
    if (step == S_ACCEL) {
        // Buoc 5: dat THANG v = V_max (khong profile) de do thoi gian dat 90 % va do vot lo.
        s_v = vMax;
        target = VTEST_STEP_MAX_MM;
    } else if (step == S_DECEL) {
        // Buoc 6: tang toc den V_max roi giam MUOT theo hinh thang (moveProfileV lo phan phanh).
        s_v = moveProfileV(s_v, CTRL_PERIOD_MS / 1000.0f, vMax, target - distDoneMm);
        if (!s_decelPhase && s_v < vMax * 0.999f && distDoneMm > 10.0f) {
            s_decelPhase = true;
            s_decelStartMm = distDoneMm;   // moc bat dau phanh
        }
    } else if (step == S_ESTOP) {
        s_v = vMax;                        // chay thang o V_max cho ToF dung xe
        target = VTEST_ESTOP_MAX_MM;
    } else {
        s_v = moveProfileV(s_v, CTRL_PERIOD_MS / 1000.0f, vMax, target - distDoneMm);
    }
    // CO Y KHONG can bang quang duong 2 banh (pL = pR = 0, khac t06): can bang se EP hai banh di bang
    // nhau, dung cai dang can do - "banh nao cham hon". Doi lai xe co the lech huong; hang rao bien ban
    // do o vtestTick() lo viec do, va moi buoc chi 800 mm nen lech khong kip lon.
    float rL, rR;
    const float cap = runMaxWheelRpm(vMax);
    moveWheelRpm(s_v, 0, 0, sgnL, sgnR, wheelMmPerEncRev(), cap, rL, rR);
    speedCtrlSetRpm(rL, rR);
}

// ---------------------------------------------------------------- ban 1.3.0: lai theo toc do / theo PWM
// Lai thang voi toc do v [mm/s]; dir = +1 tien, -1 lui. Khong can bang 2 banh (nhu drive()).
static void driveV(float v, float dir) {
    int sgnL, sgnR;
    moveWheelSigns(false, dir, sgnL, sgnR);
    float rL, rR;
    moveWheelRpm(v, 0, 0, sgnL, sgnR, wheelMmPerEncRev(), runMaxWheelRpm(vXeMaxMmS()), rL, rR);
    speedCtrlSetRpm(rL, rR);
}

// Pha PHANH cua `vtest brake`: lai HO VONG theo % PWM (vong kin khong phanh nguoc duoc).
static void driveBrakePct(float pct, float dir) {
    speedCtrlSetOpenPct(dir * pct, dir * pct);
}

// Mot tick cua ba che do ban 1.3.0. Tra ve true = da xu ly xong tick nay (nguoi goi return).
static bool tickNew13(uint32_t nowMs, float dt, float dist, float vXe, bool slipNow, float dL, float dR) {
    StepRes& r = s_res[s_step];
    const float vMax = vXeMaxMmS();
    const uint32_t tPh = nowMs - s_tPh;
    const bool ngocQua = pitchAvailable() && pitchOverWarn(pitchDeg());

    if (s_ph == Ph::UP) {
        if (s_mode == Mode::ACC) {
            r.accUsed = s_accNow;
            // Ram tu do theo s_accNow: rem that lon de KHONG co phan phanh cua profile.
            s_v = accProfileV(s_v, dt, vMax, 1e6f, s_accNow, s_accNow);
            driveV(s_v, 1.0f);
            if (ngocQua) {
                linkLog("vtest acc: muc %.0f mm/s2 -> GOC NGOC %.1f do >= %.0f do - DUNG quet o day",
                        (double)s_accNow, (double)pitchDeg(), (double)PITCH_WARN_DEG);
                s_upDistMm = dist;
                s_ph = Ph::BACK;
                s_tPh = nowMs;
                return true;
            }
            if (dist >= VTEST_ACC_DIST_MM) {
                s_kLastOk = s_step;   // muc nay DAT (khong ngoc qua) -> ghi nho
                linkLog("vtest acc: muc %.0f mm/s2 DAT - goc ngoc lon nhat %.1f do, dinh %.0f mm/s",
                        (double)s_accNow, (double)r.pitchMaxDeg, (double)s_vPeak);
                s_upDistMm = dist;
                s_ph = Ph::BACK;
                s_tPh = nowMs;
                return true;
            }
            return true;
        }
        // BRAKE / STOP: tang toc den V_XE_MAX roi chuyen pha
        s_v = accProfileV(s_v, dt, vMax, 1e6f, accMmS2(), decMmS2());
        driveV(s_v, 1.0f);
        if (vXe >= VTEST_T90_FRAC * vMax || dist >= VTEST_BRAKE_MAX_MM * 0.5f) {
            r.vAtBrake = vXe;
            s_brakeStartMm = dist;
            s_brakeTofMm = (float)tofFiltMm();
            s_vPrevTick = vXe;
            // PWM dang dat luc nay = diem khoi dau cua doc phanh.
            absReset(s_abs, 0.5f * (fabsf(speedCtrlPctL()) + fabsf(speedCtrlPctR())));
            s_ph = Ph::BRAKE;
            s_tPh = nowMs;
            if (s_mode == Mode::STOP) {
                motorsOff();   // CAT PWM mot phat - do la ca noi dung cua bai thu nay
                linkLog("vtest stop: CAT PWM o %.0f mm/s - do quang truot", (double)vXe);
            } else {
                linkLog("vtest brake: bat dau phanh ABS o %.0f mm/s (PWM %.0f %%, doc %ld %%/s)",
                        (double)vXe, (double)s_abs.pct, VTEST_BRAKE_SLOPE_PCT_S);
            }
        }
        return true;
    }

    if (s_ph == Ph::BACK) {   // chi che do ACC: lui ve cho cu de con cho cho muc sau
        const float ve = dist - s_upDistMm;
        if (ve >= s_upDistMm || tPh > VTEST_STEP_MAX_MS) {
            motorsOff();
            // Het thang hoac da ngoc qua -> ket thuc buoc; nguoi goi (PAUSE) quyet dinh con quet nua khong.
            stepEnd(nowMs, !r.pitchHard, "");
            return true;
        }
        // Lui ve bang nua V_XE_MAX cho nhe nhang, khong do dac gi o pha nay.
        driveV(vMax * 0.5f, -1.0f);
        return true;
    }

    if (s_ph == Ph::BRAKE) {
        if (s_mode == Mode::BRAKE) {
            const float pct = absBrakeStep(s_abs, slipNow, ngocQua, dt);
            driveBrakePct(pct, 1.0f);
        } else {
            motorsOff();
        }
        if (fabsf(dL) < 1e-3f && fabsf(dR) < 1e-3f) s_stillN++;
        else s_stillN = 0;
        if (s_stillN >= VTEST_STILL_TICKS || tPh > VTEST_STEP_MAX_MS) {
            motorsOff();
            r.stopMm = dist - s_brakeStartMm;
            r.nRelease = s_abs.nRelease;
            s_ph = Ph::SETTLE;
            s_tPh = nowMs;
        }
        return true;
    }

    // Ph::SETTLE - cho so ToF lang roi doc moc cuoi
    motorsOff();
    if (tPh < VTEST_STOP_SETTLE_MS) return true;
    const float tofEnd = (float)tofFiltMm();
    r.stopTofMm = (s_brakeTofMm > 0.0f && tofEnd > 0.0f) ? (s_brakeTofMm - tofEnd) : -1.0f;
    stepEnd(nowMs, !r.pitchHard, "");
    return true;
}

// ---------------------------------------------------------------- tick
void vtestTick(uint32_t nowMs, float dt) {
    if (s_mode == Mode::OFF) return;

    if (s_st == St::PAUSE) {
        motorsOff();
        if ((uint32_t)(nowMs - s_tPause) < VTEST_PAUSE_MS) return;
        // Che do ACC: "dung o muc ngoc >= 3 do" - khong quet tiep sau khi da cham nguong.
        if (s_mode == Mode::ACC) {
            const StepRes& last = s_res[s_step];
            if (last.pitchHard || pitchOverWarn(last.pitchMaxDeg)) {
                linkLog("vtest acc: da cham nguong ngoc o muc %.0f mm/s2 - KHONG quet muc cao hon",
                        (double)last.accUsed);
                finish("NGOC");
                return;
            }
        }
        if (++s_step >= stepCount()) { finish("OK"); return; }
        s_st = St::PREP;
        return;
    }
    if (s_st == St::PREP) {
        stepBegin(nowMs);
        s_st = St::RUN;
        return;
    }
    if (s_st != St::RUN) return;

    // --- so do cua tick nay
    int32_t cl, cr;
    encRead(cl, cr);
    const float dL = (float)(cl - s_cPrevL) * MM_PER_COUNT_L;
    const float dR = (float)(cr - s_cPrevR) * MM_PER_COUNT_R;
    s_cPrevL = cl;
    s_cPrevR = cr;
    const float distL = (float)(cl - s_c0L) * MM_PER_COUNT_L;
    const float distR = (float)(cr - s_c0R) * MM_PER_COUNT_R;
    const float dist = 0.5f * (fabsf(distL) + fabsf(distR));
    OdomDiag d = odomDiag();
    const float wG = dt > 1e-4f ? (d.thGyroDeg - s_thPrevGyro) / dt : 0.0f;
    const float wE = dt > 1e-4f ? (d.thEncDeg - s_thPrevEnc) / dt : 0.0f;
    s_thPrevGyro = d.thGyroDeg;
    s_thPrevEnc = d.thEncDeg;
    const float vL = dt > 1e-4f ? fabsf(dL) / dt : 0.0f;
    const float vR = dt > 1e-4f ? fabsf(dR) / dt : 0.0f;
    const uint32_t tIn = nowMs - s_tStep;

    StepRes& r = s_res[s_step];
    r.distMm = dist;
    if (tIn >= VTEST_SKIP_MS) {   // bo giai doan tang toc: chi do luc da ON DINH
        vtAccAdd(r.vL, vL);
        vtAccAdd(r.vR, vR);
        vtAccAdd(r.wGyro, wG);
        vtAccAdd(r.wEnc, wE);
    }
    const float vXe = 0.5f * (vL + vR);
    if (vXe > s_vPeak) s_vPeak = vXe;

    // --- ban 1.3.0: theo doi GOC NGOC va dau hieu TRUOT
    const float pDeg = pitchDeg();
    if (fabsf(pDeg) > fabsf(r.pitchMaxDeg)) r.pitchMaxDeg = pDeg;
    // Giam toc do duoc [mm/s2] (duong = dang cham lai). Truot = cham lai nhanh hon muc vat ly cho phep.
    const float decNow = dt > 1e-4f ? (s_vPrevTick - vXe) / dt : 0.0f;
    s_vPrevTick = vXe;
    const bool slipNow = accSlipByDecel(decNow, VTEST_SLIP_DEC_MM_S2);
    if (slipNow) r.nSlip++;
    // NGUONG CUNG 8 do: cat PWM NGAY, khong doi het pha / het buoc (nguoi dung chot 2026-11-28).
    if (isNew13() && pitchAvailable() && pitchOverHard(pDeg)) {
        motorsOff();
        r.pitchHard = true;
        linkLog("vtest %s: GOC NGOC %.1f do >= nguong CUNG %.0f do - CAT PWM NGAY", vtestModeName(),
                (double)pDeg, (double)PITCH_HARD_DEG);
        stepEnd(nowMs, false, "NGOC QUA NGUONG CUNG");
        return;
    }
    if (s_step == S_ACCEL && s_t90 == 0 && vXe >= VTEST_T90_FRAC * vXeMaxMmS()) s_t90 = tIn;

    // --- $CSV 10 Hz
    if ((uint32_t)(nowMs - s_tCsv) >= VTEST_CSV_MS) {
        s_tCsv = nowMs;
        // Ban 1.3.0: them 3 cot cuoi - goc ngoc [do], toc do ngoc [do/s], muc gia toc dang dung [mm/s2].
        sendCsv("VT,%lu,%s,%d,%.0f,%.0f,%.0f,%.1f,%.1f,%.0f,%.1f,%.1f,%d,%.2f,%.1f,%.0f",
                (unsigned long)nowMs, vtestModeName(), s_step, (double)s_v, (double)vL, (double)vR,
                (double)wG, (double)wE, (double)dist, (double)speedCtrlPctL(), (double)speedCtrlPctR(),
                tofFiltMm(), (double)pitchDeg(), (double)pitchRateDps(), (double)s_accNow);
    }

    // --- HANG RAO (truoc khi lai tiep)
    if (tIn > VTEST_STEP_MAX_MS) { stepEnd(nowMs, false, "QUA THOI GIAN BUOC"); return; }
    float limMm = s_step == S_ESTOP ? VTEST_ESTOP_MAX_MM : VTEST_STEP_MAX_MM;
    // Ban 1.3.0: ba che do moi di xa hon mot buoc (ACC co ca pha LUI VE) nen co han rieng.
    if (s_mode == Mode::ACC) limMm = 2.0f * VTEST_ACC_DIST_MM + 200.0f;
    else if (s_mode == Mode::BRAKE || s_mode == Mode::STOP) limMm = VTEST_BRAKE_MAX_MM;
    if (s_mode != Mode::AIR && !stepIsTurn(s_step) && dist > limMm) {
        stepEnd(nowMs, false, "QUA QUANG DUONG BUOC");
        return;
    }
    // HANG MUC B4 (ban 1.3.0, nguoi dung duyet 2026-11-28): KHONG kiem bien ban do trong khi chay vtest.
    // Ca hai luot `vtest floor` ngay 28/11 bi cat ngan boi chinh hang rao nay (han x = 1155 mm) chu khong
    // boi hiem hoa nao - data/2026-11-28/README.md muc 8.3. Hang rao THAT con lai: watchdog lenh 500 ms,
    // ToF (tuong +x la vat can ToF thay duoc), cong tac cham can, pin, va hai han o tren (quang / thoi gian).

    // --- ban 1.3.0: ba che do moi co may trang thai rieng (pha UP / BACK / BRAKE / SETTLE)
    if (isNew13()) {
        tickNew13(nowMs, dt, dist, vXe, slipNow, dL, dR);
        return;
    }

    // --- xong buoc?
    if (s_mode == Mode::AIR) {
        if (tIn >= VTEST_AIR_STEP_MS) {
            if (stepIsTurn(s_step)) r.thErrDeg = d.thGyroDeg - s_th0Gyro;   // air: GOC DA XOAY (khong phai lech)
            stepEnd(nowMs, true, "");
            return;
        }
    } else if (stepIsTurn(s_step)) {
        const float need = moveWheelDistMm(true, VTEST_FLOOR_TURN_DEG, wheelBaseMm());
        if (dist >= need) {
            // Goc cuoi: lay huong GYRO tich luy (khong cuon) - do chinh la cai dang kiem.
            const float turned = d.thGyroDeg - s_th0Gyro;
            r.thErrDeg = fabsf(turned) - VTEST_FLOOR_TURN_DEG;
            stepEnd(nowMs, true, "");
            return;
        }
    } else if (s_step == S_ACCEL) {
        if (s_t90 > 0 && tIn >= VTEST_SKIP_MS * 3) { stepEnd(nowMs, true, ""); return; }
    } else if (s_step == S_DECEL) {
        if (s_decelPhase && s_v <= MOVE_V_MIN_MM_S * 1.01f) { stepEnd(nowMs, true, ""); return; }
        if (dist >= VTEST_FLOOR_DIST_MM) { stepEnd(nowMs, true, ""); return; }
    } else if (s_step == S_ESTOP && s_tofTrigMm > 0) {
        // ToF DA kich hoat (vtestOnSafetyStop ghi moc): tu day KHONG lai motor nua, chi cho xe dung
        // han de do quang truot. "Dung yen" = khong them count nao trong VTEST_STILL_TICKS tick lien tiep.
        motorsOff();
        if (fabsf(dL) < 1e-3f && fabsf(dR) < 1e-3f) s_stillN++;
        else s_stillN = 0;
        if (s_stillN >= VTEST_STILL_TICKS) {
            s_tofStopMm2 = tofFiltMm();
            s_estopEncMm = dist - s_estopEncAtTrig;
            stepEnd(nowMs, true, "");
        }
        return;
    } else if (dist >= VTEST_FLOOR_DIST_MM) {
        stepEnd(nowMs, true, "");
        return;
    }

    drive(s_step, dist);
}

// ---------------------------------------------------------------- duong an toan da dung motor
void vtestOnSafetyStop(const char* why) {
    if (s_mode == Mode::OFF || s_st != St::RUN) return;
    const uint32_t now = millis();
    const bool isTof = why && strcmp(why, "TOF") == 0;
    if (s_step == S_ESTOP && isTof) {
        // Day la KET QUA can do, khong phai su co: ghi moc ToF luc kich hoat roi cho xe dung yen.
        if (s_tofTrigMm < 0) {
            s_tofTrigMm = tofFiltMm();
            int32_t cl, cr;
            encRead(cl, cr);
            s_estopEncAtTrig = 0.5f * (fabsf((float)(cl - s_c0L) * MM_PER_COUNT_L) +
                                       fabsf((float)(cr - s_c0R) * MM_PER_COUNT_R));
            s_stillN = 0;
            linkLog("vtest dung khan: ToF kich hoat o %d mm - cho xe dung yen de do quang truot",
                    s_tofTrigMm);
        }
        return;
    }
    stepEnd(now, false, isTof ? "VAT CAN ToF" : (why && why[0] ? why : "DUONG AN TOAN"));
    finish("SAFE");
}

// ---------------------------------------------------------------- lenh
static void usage() {
    linkLog("vtest: `vtest air` (KE BANH, PWM +-100 %% x %lu ms moi buoc) | `vtest floor` (TREN SAN)",
            (unsigned long)VTEST_AIR_STEP_MS);
    linkLog("vtest: `vtest floor` = tien/lui %.0f mm o V_XE_MAX + xoay 360 do 2 chieu + tang/giam toc + dung khan",
            (double)VTEST_FLOOR_DIST_MM);
    linkLog("vtest: `vtest acc` = quet gia toc %ld, %ld, %ld... mm/s2 (moi muc %.0f mm roi lui ve)",
            VTEST_ACC_START_MM_S2, VTEST_ACC_START_MM_S2 + VTEST_ACC_STEP_MM_S2,
            VTEST_ACC_START_MM_S2 + 2 * VTEST_ACC_STEP_MM_S2, (double)VTEST_ACC_DIST_MM);
    linkLog("vtest acc: DUNG quet khi goc ngoc >= %.0f do; nguong CUNG %.0f do -> cat PWM ngay",
            (double)PITCH_WARN_DEG, (double)PITCH_HARD_DEG);
    linkLog("vtest: `vtest brake` = tang toc roi PHANH ABS - do quang dung + so lan nha");
    linkLog("vtest: `vtest stop` = tang toc roi CAT PWM mot phat - do quang truot");
    linkLog("vtest: ba che do tren KHONG kiem bien ban do (hang muc B4) - di theo xe, tay san cong tac pin");
    linkLog("vtest: `vtest abort` huy ngay. Dang: %s", vtestActive() ? vtestModeName() : "khong chay");
}

void vtestCmd(const char* arg) {
    if (!arg) { usage(); return; }
    if (strcmp(arg, "abort") == 0) {
        if (!vtestActive()) { linkLog("vtest: khong co bai thu nao dang chay"); return; }
        linkLog("vtest: HUY theo yeu cau - tat motor");
        finish("ABORT");
        return;
    }
    Mode want = Mode::OFF;
    if (strcmp(arg, "air") == 0) want = Mode::AIR;
    else if (strcmp(arg, "floor") == 0) want = Mode::FLOOR;
    else if (strcmp(arg, "acc") == 0) want = Mode::ACC;
    else if (strcmp(arg, "brake") == 0) want = Mode::BRAKE;
    else if (strcmp(arg, "stop") == 0) want = Mode::STOP;
    if (want == Mode::OFF) { usage(); return; }
    const bool air = want == Mode::AIR;
    if (vtestActive()) { linkLog("vtest: dang chay %s - go `vtest abort` truoc", vtestModeName()); return; }
    if (safetyStopNow()) {
        linkLog("vtest: khong chay duoc - %s (don nguyen nhan roi go lai)", safetyStopWhy());
        return;
    }
    // Ba che do cua ban 1.3.0 can GOC NGOC - khong co MPU thi chung vo nghia, phai noi ro truoc khi chay.
    if ((want == Mode::ACC || want == Mode::BRAKE || want == Mode::STOP) && !odomDiag().gyroPresent) {
        linkLog("vtest %s: KHONG co MPU6050 -> khong do duoc goc ngoc, bai thu nay vo nghia. Tu choi chay.",
                arg);
        return;
    }
    s_mode = want;
    s_step = 0;
    s_kLastOk = -1;
    s_st = St::PREP;
    for (int i = 0; i < VTEST_RES_N; i++) s_res[i] = StepRes{};
    // BAN 1.3.0 - sua loi dan nhan cua ban 1.2.0 (data/2026-11-28/README.md muc 8.9): agv_rec.py gan nhan
    // META theo VI TRI, nen thu tu o day PHAI khop danh sach khoa cua no. Tu ban nay `analysis/agv_rec.py`
    // co danh sach RIENG cho loai VT (`META_KEYS_VT`) - sua thu tu duoi day thi phai sua ca danh sach do.
    sendCsv("META,VT,%s,%s,%.0f,%.0f,%.0f,%.1f,%.4f,%.4f,%.4f,%.0f,%.0f", vtestModeName(), RUN_MODE_NAME,
            (double)vXeMaxMmS(), (double)accMmS2(), (double)decMmS2(), (double)wheelBaseMm(),
            (double)MM_PER_COUNT_L, (double)MM_PER_COUNT_R, (double)gyroCwK(), (double)PITCH_WARN_DEG,
            (double)PITCH_HARD_DEG);
    linkLog("vtest %s: %d buoc, V_XE_MAX %.0f mm/s. %s", vtestModeName(), stepCount(), (double)vXeMaxMmS(),
            air ? "KE BANH - bo banh khoi mat dat!" : "TREN SAN - di theo xe, tay san cong tac pin");
}
