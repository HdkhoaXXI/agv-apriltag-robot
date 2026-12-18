// pathfinder.cpp - dinh nghia ban do cho wavefront (PLAN A4).
// Nguon NGUYEN VAN: ESP32_AGV_old/src/main.cpp:24-25 (chi doi noi dinh nghia).
#include "pathfinder.h"

int obstacleMap[MAX_GRID][MAX_GRID] = {0};
int waveMap[MAX_GRID][MAX_GRID];
