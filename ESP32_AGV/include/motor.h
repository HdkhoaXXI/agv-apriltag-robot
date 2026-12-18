// motor.h - MCPWM + L298N (PWM tren chan IN), dung chung 2 xe (PLAN_AGV_NEW.md A9-A11).
// Phan thuan (mapMotorPWM, writeRawPWM) o motor_core.h.
#pragma once

void initMotorMCPWM();
// %L, %R trong -100..100 (mot don vi tu PID toi driver - sua loi SCAN 8.2).
void driveHardware(int speedPercentL, int speedPercentR);
void motorStopAll();
// Duty tho -255..255 (KHONG qua mapMotorPWM / deadband), van ap MOTOR_x_INVERT. Dung de do deadband (t05 sweep).
void driveRawDuty(int dutyL, int dutyR);
// Duty thuc (-255..255) lan goi driveHardware cuoi - de bao len Pi.
int motorLastDutyL();
int motorLastDutyR();
// Deadband runtime (mac dinh MOTOR_DEADBAND_L/R tu board_*.h). Doi bang lenh `db` cua t05.
void motorSetDeadband(int dbL, int dbR);
int motorDeadbandL();
int motorDeadbandR();
