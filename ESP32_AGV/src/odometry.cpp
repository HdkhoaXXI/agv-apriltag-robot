// odometry.cpp - MOI (PLAN_AGV_NEW.md A19, 2.3). Ban cu chi khai bao robot_X/Y/Theta (main.cpp:35).
// Quang duong tu count: MM_PER_COUNT_L/R (so do san); goc: gyro Z (ZUPT, bias - gyro_core.h) / encoder
// (WHEEL_BASE_MM) - odom_core.h. Pose chi duoc GHI o day, tu task loop (odomTick / odomSetPose), trong vung gang
// s_mux; noi khac doc ban sao (odomPose / odomDiag).
#include <Arduino.h>
#include <math.h>
#include "board.h"
#include "config.h"
#include "odometry.h"
#include "pitch.h"
#include "wbase.h"
#include "gyrocw.h"
#include "gyrocw_core.h"
#include "odom_core.h"
#include "gyro_core.h"
#include "imu.h"

static constexpr float RAD2DEG = 180.0f / 3.14159265f;
static constexpr float DT_NOM = CTRL_PERIOD_MS / 1000.0f;

static portMUX_TYPE s_mux = portMUX_INITIALIZER_UNLOCKED;
static OdomState s_s;                       // xe xuat phat tai goc (0, 0, 0)
static float s_v = 0.0f, s_w = 0.0f;
static OdomDiag s_d = {};
// Chi task loop dung (khong can khoa):
static float s_wGyro = ODOM_GYRO_WEIGHT;
static float s_gk = GYRO_SCALE_CORR;
static float s_moveBias = GYRO_MOVE_BIAS_DPS;   // do/s tho, chi tru khi PWM khac 0
static GyroZ s_g;
static int32_t s_lastL = 0, s_lastR = 0;
static bool s_haveLast = false;
static uint32_t s_nRetry = 0, s_nEncReject = 0, s_nDtBad = 0;
static float s_rawMin = 0, s_rawMax = 0;
static bool s_rawSeen = false;
static float s_vPrevMmS = 0.0f;   // ban 1.3.0: van toc tick truoc, de tinh gia toc doc truc cho goc ngoc

static void resetAngles(float thRad) {
    s_d.thEncDeg = s_d.thGyroDeg = s_d.thFusedDeg = thRad * RAD2DEG;
}

void odomInit() {
    portENTER_CRITICAL(&s_mux);
    s_s = OdomState{};
    s_v = s_w = 0.0f;
    bool present = s_d.gyroPresent;
    s_d = OdomDiag{};
    s_d.gyroPresent = present;
    portEXIT_CRITICAL(&s_mux);
    s_wGyro = ODOM_GYRO_WEIGHT;
    s_gk = GYRO_SCALE_CORR;
    s_moveBias = GYRO_MOVE_BIAS_DPS;
    s_g = GyroZ{};
    s_haveLast = false;
    odomDiagResetStats();
}

void odomSetGyroPresent(bool present) {
    portENTER_CRITICAL(&s_mux);
    s_d.gyroPresent = present;
    portEXIT_CRITICAL(&s_mux);
}

void odomDiagResetStats() {
    s_nRetry = s_nEncReject = s_nDtBad = 0;
    s_g.nFail = s_g.nSat = s_g.nBiasSkip = s_g.nBad = 0;
    s_rawSeen = false;
    s_rawMin = s_rawMax = 0;
}

void odomTick(int32_t cntL, int32_t cntR, bool motorOff, float dt) {
    if (!s_haveLast) { s_lastL = cntL; s_lastR = cntR; s_haveLast = true; }
    int32_t dl = cntL - s_lastL, dr = cntR - s_lastR;
    s_lastL = cntL;
    s_lastR = cntR;

    bool dtOk = odomDtOk(dt, DT_NOM, ODOM_DT_MAX_FACTOR);
    if (!dtOk) s_nDtBad++;
    float dtUse = dtOk ? dt : DT_NOM;
    // Hieu count vuot kha nang vat ly cua motor (vd mat buoc tran 30 000) -> loai, khong dua vao pose.
    if (!odomCountsOk(dl, odomMaxCounts(MAX_RPM_L, ENC_CPR_L, dtUse, ODOM_CNT_MAX_FACTOR))) { dl = 0; s_nEncReject++; }
    if (!odomCountsOk(dr, odomMaxCounts(MAX_RPM_R, ENC_CPR_R, dtUse, ODOM_CNT_MAX_FACTOR))) { dr = 0; s_nEncReject++; }

    bool present = s_d.gyroPresent;   // chi task nay ghi -> doc khong can khoa
    const float kcw = gyroCwK();      // `gkcw` doi duoc luc chay (mac dinh GYRO_CW_CORR_DEF = 1,000)
    GyroRes res = GyroRes::SKIP;
    float rate = 0;       // do/s, da tru bias
    float freeDeg = 0;    // gyro tich phan tu do (khong ZUPT) - chi de chan doan do troi
    if (present) {
        ImuSample m;
        bool ok = imuRead(m);
        if (!ok) { s_nRetry++; ok = imuRead(m); }   // thu lai 1 lan
        float mb = motorOff ? 0.0f : s_moveBias;   // bias them khi motor chay (board)
        static constexpr float FS_DPS = 250.0f * (1 << IMU_GYRO_FS_SEL);
        res = gyroZStep(s_g, ok, m.gz_dps, FS_DPS, motorOff, dl == 0 && dr == 0, (uint32_t)(dtUse * 1000.0f + 0.5f), rate);
        if (ok) {
            if (!s_rawSeen) { s_rawMin = s_rawMax = m.gz_dps; s_rawSeen = true; }
            if (m.gz_dps < s_rawMin) s_rawMin = m.gz_dps;
            if (m.gz_dps > s_rawMax) s_rawMax = m.gz_dps;
            if (dtOk && fabsf(m.gz_dps) < GYRO_SAT_FRAC * FS_DPS)
                freeDeg = gyroCwApply((m.gz_dps - s_g.bias - mb) * s_gk, kcw) * dtUse;
        }
        if (res == GyroRes::OK && !dtOk) res = GyroRes::SKIP;   // dt la: khong tich phan gyro
        // FINALFIX muc 3: he so NHAN THEM chi cho chieu kim dong ho (rate < 0). Mac dinh 1,000 = khong doi gi.
        rate = res == GyroRes::OK ? gyroCwApply((rate - mb) * s_gk, kcw) : 0.0f;
        // Ban 1.3.0 (hang muc B1): GOC NGOC tinh tu CHINH mau nay - khong them lan doc I2C nao.
        // `aDoc` = gia toc doc truc do bang ENCODER (doc lap voi IMU) de BU phan gia toc lam gia toc ke
        // trong giong mui chech len (pitch_core.h muc 2). Lay van toc truoc do cua chinh odometry.
        const float vNowMmS = 0.5f * (dl * MM_PER_COUNT_L + dr * MM_PER_COUNT_R) / dtUse;
        const float aDoc = (vNowMmS - s_vPrevMmS) / dtUse;
        s_vPrevMmS = vNowMmS;
        pitchFeed(ok, m.ax_g, m.ay_g, m.az_g, m.gy_dps, aDoc, dtUse);
    }

    float dL = dl * MM_PER_COUNT_L, dR = dr * MM_PER_COUNT_R;
    OdomState s = s_s;   // chi task nay ghi s_s
    float th0 = s.th_rad;
    const float base = wheelBaseMm();   // FINALFIX muc 3: `wb` doi duoc luc chay (mac dinh = WHEEL_BASE_MM)
    if (res == GyroRes::HOLD) odomStep(s, dL, dR, base, true, 0.0f, 1.0f);   // giu huong
    else odomStep(s, dL, dR, base, res == GyroRes::OK, rate / RAD2DEG * dtUse, s_wGyro);
    float dth = odomWrap(s.th_rad - th0);

    portENTER_CRITICAL(&s_mux);
    s_s = s;
    s_v = 0.5f * (dL + dR) / 1000.0f / dtUse;
    s_w = dth / dtUse;
    s_d.thEncDeg += (dR - dL) / base * RAD2DEG;
    s_d.thGyroDeg += freeDeg;
    s_d.thFusedDeg += dth * RAD2DEG;
    s_d.biasDps = s_g.bias;
    s_d.biasN = s_g.biasN;
    s_d.rawMinDps = s_rawMin;
    s_d.rawMaxDps = s_rawMax;
    s_d.gyroBad = present && s_g.bad;
    s_d.zupt = present && s_g.zupt;
    s_d.nGyroFail = s_g.nFail;
    s_d.nGyroRetry = s_nRetry;
    s_d.nGyroSat = s_g.nSat;
    s_d.nGyroBad = s_g.nBad;
    s_d.nBiasSkip = s_g.nBiasSkip;
    s_d.nEncReject = s_nEncReject;
    s_d.nDtBad = s_nDtBad;
    portEXIT_CRITICAL(&s_mux);
}

void odomSetPose(const Pose2D& p) {
    portENTER_CRITICAL(&s_mux);
    s_s.x_mm = p.x_m * 1000.0f;
    s_s.y_mm = p.y_m * 1000.0f;
    s_s.th_rad = odomWrap(p.th_rad);
    resetAngles(s_s.th_rad);
    portEXIT_CRITICAL(&s_mux);
}

void odomApplyFix(float x_mm, float y_mm, float th_rad) {
    portENTER_CRITICAL(&s_mux);
    float dDeg = odomWrap(th_rad - s_s.th_rad) * RAD2DEG;
    s_s.x_mm = x_mm;
    s_s.y_mm = y_mm;
    s_s.th_rad = odomWrap(th_rad);
    s_d.thEncDeg += dDeg;
    s_d.thGyroDeg += dDeg;
    s_d.thFusedDeg += dDeg;
    portEXIT_CRITICAL(&s_mux);
}

Pose2D odomPose() {
    portENTER_CRITICAL(&s_mux);
    Pose2D p{s_s.x_mm / 1000.0f, s_s.y_mm / 1000.0f, s_s.th_rad};
    portEXIT_CRITICAL(&s_mux);
    return p;
}

OdomDiag odomDiag() {
    portENTER_CRITICAL(&s_mux);
    OdomDiag d = s_d;
    portEXIT_CRITICAL(&s_mux);
    return d;
}

float odomV() { portENTER_CRITICAL(&s_mux); float v = s_v; portEXIT_CRITICAL(&s_mux); return v; }
float odomW() { portENTER_CRITICAL(&s_mux); float w = s_w; portEXIT_CRITICAL(&s_mux); return w; }
void odomSetGyroWeight(float w) { s_wGyro = w < 0 ? 0 : (w > 1 ? 1 : w); }
float odomGyroWeight() { return s_wGyro; }
void odomSetGyroScale(float k) { s_gk = k; }
float odomGyroScale() { return s_gk; }
void odomSetGyroMoveBias(float dps) { s_moveBias = dps; }
float odomGyroMoveBias() { return s_moveBias; }
