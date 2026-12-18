#pragma once

struct BoardView {
    int src[3], sign[3];
    int safe[16], nSafe;
    int motor[4];          // L_IN1, L_IN2, R_IN1, R_IN2
    int timerL, timerR;
    int encInv[2];         // ENC_L_INVERT, ENC_R_INVERT
    int hasPiCut;
    int buzzer = -1, piCut = -1;
};

BoardView boardOldView();
BoardView boardNewView();
