#ifndef CFG_PINIO_H
#define CFG_PINIO_H
#include <Arduino.h>

#define MOTOR_A_IN1 33
#define MOTOR_A_IN2 32
#define MOTOR_B_IN1 25
#define MOTOR_B_IN2 26

#define ENC_A_A 36
#define ENC_A_B 39
#define ENC_B_A 35
#define ENC_B_B 34

inline void initPinIO() {
    pinMode(MOTOR_A_IN1, OUTPUT); pinMode(MOTOR_A_IN2, OUTPUT);
    pinMode(MOTOR_B_IN1, OUTPUT); pinMode(MOTOR_B_IN2, OUTPUT);
    pinMode(ENC_A_A, INPUT); pinMode(ENC_A_B, INPUT);
    pinMode(ENC_B_A, INPUT); pinMode(ENC_B_B, INPUT);
}
#endif