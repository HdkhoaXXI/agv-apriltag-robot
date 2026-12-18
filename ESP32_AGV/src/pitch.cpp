// pitch.cpp - xem pitch.h.
#include "pitch.h"

#include "config.h"
#include "pitch_core.h"

static PitchState s_p = PitchState{0, 0, 0, false, 0, 0};

void pitchFeed(bool imuOk, float ax_g, float ay_g, float az_g, float gy_dps, float aDocMmS2, float dt) {
    pitchStep(s_p, imuOk, ax_g, ay_g, az_g, gy_dps, aDocMmS2, dt, PITCH_ALPHA);
}

float pitchDeg() { return s_p.deg; }
float pitchRateDps() { return s_p.rateDps; }
float pitchAccDeg() { return s_p.accDeg; }
bool pitchAvailable() { return s_p.init; }
uint32_t pitchSkipN() { return s_p.nSkip; }
uint32_t pitchNoAccN() { return s_p.nNoAcc; }
void pitchResetState() { pitchStateReset(s_p); }
