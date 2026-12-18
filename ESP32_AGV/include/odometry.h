// odometry.h - odometry vi sai, goc tu gyro z ket hop encoder, quy uoc ROS (PLAN_AGV_NEW.md 2.3).
// MOT noi duy nhat ghi pose: odomTick() / odomSetPose() / odomApplyFix(), goi tu task loop. Noi khac doc ban sao qua odomPose() /
// odomDiag() (co khoa portMUX).
#pragma once
#include <stdint.h>

struct Pose2D {
    float x_m;
    float y_m;
    float th_rad;   // (-pi, pi], duong nguoc chieu kim dong ho
};

// Chan doan + goc tich luy KHONG cuon (do) tinh tu lan odomSetPose() / odomInit() gan nhat (bat dau = huong pose).
struct OdomDiag {
    float thEncDeg;      // chi encoder
    float thGyroDeg;     // gyro tich phan TU DO (tru bias, nhan he so; khong ZUPT) - de thay do troi
    float thFusedDeg;    // huong da hop nhat = huong cua pose (gyro chinh, ZUPT, encoder khi GYRO_BAD / mau hong)
    float biasDps;
    int biasN;           // so cua so 1 s da uoc luong bias
    float rawMinDps, rawMaxDps;   // gz tho nho / lon nhat tu lan odomDiagResetStats()
    bool gyroPresent;    // imuInit() thanh cong
    bool gyroBad;        // co GYRO_BAD: huong dang lay tu encoder
    bool zupt;           // dang giu huong (dung yen)
    uint32_t nGyroFail;  // mau gyro doc loi (da thu lai 1 lan)
    uint32_t nGyroRetry; // so lan phai thu lai
    uint32_t nGyroSat;   // mau bao hoa
    uint32_t nGyroBad;   // so lan vao GYRO_BAD
    uint32_t nBiasSkip;  // cua so bias bi bo (xe bi xoay khi banh dung)
    uint32_t nEncReject; // hieu count vuot nguong vat ly -> loai
    uint32_t nDtBad;     // dt bat thuong
};

void odomInit();
void odomSetGyroPresent(bool present);   // ket qua imuInit(); false -> chi encoder
// Goi moi tick 20 ms tu task loop: cntL / cntR = so dem tich luy (encRead), motorOff = PWM 2 banh = 0, dt [s].
// Tu doc MPU (thu lai 1 lan), kiem tra hop le, ZUPT, cap nhat pose. Logic: odom_core.h, gyro_core.h.
void odomTick(int32_t cntL, int32_t cntR, bool motorOff, float dt);
void odomSetPose(const Pose2D& p);   // lenh POSE (AprilTag), cho phep moi trang thai; dat lai goc tich luy
// Sua pose sau khi qua cong pose_fix_core.h (POSE cua Pi: SET / BLEND). Khac odomSetPose(): cac goc tich luy chan
// doan (thEnc / thGyro / thFused) duoc DOI cung luong doi huong (khong dat lai) -> so sanh encoder / gyro van lien tuc.
void odomApplyFix(float x_mm, float y_mm, float th_rad);
Pose2D odomPose();
OdomDiag odomDiag();
void odomDiagResetStats();           // xoa bo dem loi + rawMin / rawMax (khong doi pose, bias)
float odomV();   // [m/s]
float odomW();   // [rad/s]
// Trong so gyro khi tron goc (mac dinh ODOM_GYRO_WEIGHT cua bo): 1 = chi gyro, 0 = chi encoder.
void odomSetGyroWeight(float w);
float odomGyroWeight();
// He so thang gyro (mac dinh GYRO_SCALE_CORR cua bo).
void odomSetGyroScale(float k);
float odomGyroScale();
// Bias them khi PWM khac 0 (mac dinh GYRO_MOVE_BIAS_DPS cua bo), do/s tho.
void odomSetGyroMoveBias(float dps);
float odomGyroMoveBias();
