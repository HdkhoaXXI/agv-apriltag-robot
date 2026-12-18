// motor.cpp - khoi tao MCPWM va driveHardware (PLAN_AGV_NEW.md A10, A11). Hai xe cung L298N.
#include <Arduino.h>
#include "board.h"
#include "motor.h"
#include "motor_core.h"

static int s_dutyL = 0;
static int s_dutyR = 0;
static int s_dbL = MOTOR_DEADBAND_L;
static int s_dbR = MOTOR_DEADBAND_R;

// Tin hieu MCPWM cua 1 timer: timer t -> MCPWM{t}A / MCPWM{t}B (enum IDF 4.4 xep lien tiep).
static mcpwm_io_signals_t sigA(int t) { return (mcpwm_io_signals_t)(MCPWM0A + 2 * t); }
static mcpwm_io_signals_t sigB(int t) { return (mcpwm_io_signals_t)(MCPWM0B + 2 * t); }

// Theo motor_driver.h:9-31. Sua: chan + timer theo banh tu board.h; tan so PWM_FREQ_HZ
// (comment "20kHz" cu la sai, code cu 2000 Hz); bo Serial.println (moi byte UART di qua protocol).
void initMotorMCPWM() {
    mcpwm_gpio_init(MCPWM_UNIT_0, sigA(MOTOR_TIMER_L), PIN_MOTOR_L_IN1);
    mcpwm_gpio_init(MCPWM_UNIT_0, sigB(MOTOR_TIMER_L), PIN_MOTOR_L_IN2);
    mcpwm_gpio_init(MCPWM_UNIT_0, sigA(MOTOR_TIMER_R), PIN_MOTOR_R_IN1);
    mcpwm_gpio_init(MCPWM_UNIT_0, sigB(MOTOR_TIMER_R), PIN_MOTOR_R_IN2);

    mcpwm_config_t pwm_config;
    pwm_config.frequency = PWM_FREQ_HZ;
    pwm_config.cmpr_a = 0;        // Duty A mặc định 0%
    pwm_config.cmpr_b = 0;        // Duty B mặc định 0%
    pwm_config.counter_mode = MCPWM_UP_COUNTER;
    pwm_config.duty_mode = MCPWM_DUTY_MODE_0;

    mcpwm_init(MCPWM_UNIT_0, (mcpwm_timer_t)MOTOR_TIMER_L, &pwm_config);
    mcpwm_init(MCPWM_UNIT_0, (mcpwm_timer_t)MOTOR_TIMER_R, &pwm_config);
    motorStopAll();
}

// Theo cfg-motor.h:18-24. Sua: chan/timer theo banh tu board.h; dao chieu MOTOR_x_INVERT;
// deadband tu board.h (thay mLimits).
void driveHardware(int speedPercentL, int speedPercentR) {
    int dutyL = mapMotorPWM(speedPercentL, s_dbL);
    int dutyR = mapMotorPWM(speedPercentR, s_dbR);
    if (MOTOR_L_INVERT) dutyL = -dutyL;
    if (MOTOR_R_INVERT) dutyR = -dutyR;
    s_dutyL = dutyL;
    s_dutyR = dutyR;

    writeRawPWM((mcpwm_timer_t)MOTOR_TIMER_L, dutyL);
    writeRawPWM((mcpwm_timer_t)MOTOR_TIMER_R, dutyR);
}

void motorStopAll() { driveHardware(0, 0); }

void driveRawDuty(int dutyL, int dutyR) {
    if (dutyL > MAX_PWM_RES) dutyL = MAX_PWM_RES;
    if (dutyL < -MAX_PWM_RES) dutyL = -MAX_PWM_RES;
    if (dutyR > MAX_PWM_RES) dutyR = MAX_PWM_RES;
    if (dutyR < -MAX_PWM_RES) dutyR = -MAX_PWM_RES;
    if (MOTOR_L_INVERT) dutyL = -dutyL;
    if (MOTOR_R_INVERT) dutyR = -dutyR;
    s_dutyL = dutyL;
    s_dutyR = dutyR;
    writeRawPWM((mcpwm_timer_t)MOTOR_TIMER_L, dutyL);
    writeRawPWM((mcpwm_timer_t)MOTOR_TIMER_R, dutyR);
}
int motorLastDutyL() { return s_dutyL; }
int motorLastDutyR() { return s_dutyR; }
void motorSetDeadband(int dbL, int dbR) { s_dbL = dbL; s_dbR = dbR; }
int motorDeadbandL() { return s_dbL; }
int motorDeadbandR() { return s_dbR; }
