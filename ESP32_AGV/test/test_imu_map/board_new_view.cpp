// Doc hang so cua board_new.h trong TU rieng (2 file bo dinh nghia cung ten).
#include "board_new.h"
#include "board_view.h"

BoardView boardNewView() {
    BoardView v{};
    for (int k = 0; k < 3; k++) { v.src[k] = IMU_AXIS_SRC[k]; v.sign[k] = IMU_AXIS_SIGN[k]; }
    v.nSafe = 0;
    for (int p : BOARD_SAFE_LOW_PINS) v.safe[v.nSafe++] = p;
    v.motor[0] = PIN_MOTOR_L_IN1; v.motor[1] = PIN_MOTOR_L_IN2;
    v.motor[2] = PIN_MOTOR_R_IN1; v.motor[3] = PIN_MOTOR_R_IN2;
    v.timerL = MOTOR_TIMER_L; v.timerR = MOTOR_TIMER_R;
    v.encInv[0] = ENC_L_INVERT; v.encInv[1] = ENC_R_INVERT;
    v.hasPiCut = HAS_PI_PWR_CUT;
    v.buzzer = PIN_BUZZER; v.piCut = PIN_PI_PWR_CUT;
    return v;
}
