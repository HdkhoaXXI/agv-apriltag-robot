#ifndef CFG_CONTROL_H
#define CFG_CONTROL_H
#include "cfg-pathfinder.h"

// Định nghĩa dữ liệu PID
struct PID_State { float Kp, Ki, Kd, integral, lastErr; };

// BIẾN EXTERN TOÀN CỤC (Giải quyết lỗi "is undefined")
extern int totalWaypoints;
extern int currentTargetIndex;
extern bool isPathRunning;
extern Node pathList[50];
extern Node finalPath[200];
extern int finalPathLen;
extern int pathIdx;
extern float robot_X, robot_Y, robot_Theta;

inline float updatePID(PID_State &p, float target, float measured) {
    float err = target - measured;
    p.integral += err;
    float out = (p.Kp * err) + (p.Ki * p.integral) + (p.Kd * (err - p.lastErr));
    p.lastErr = err;
    return constrain(out, 25, 125); // Khóa dải an toàn cho L9110s
}
#endif