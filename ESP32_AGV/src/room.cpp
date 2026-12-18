// room.cpp - xem room.h. Chi gui khung, khong giu trang thai nao.
#include "room.h"
#include "config.h"
#include <stdio.h>
#include "uart_link.h"

void roomSendEvt(uint32_t nowMs) {
    char body[PROTO_BODY_MAX + 1];
    snprintf(body, sizeof(body), "EVT,%lu,ROOM,%s,%s,%d,%d,%d,%d,%d", (unsigned long)nowMs,
             ROOM_NAME, ROOM_HASH, MAP_X_MIN_MM, MAP_X_MAX_MM, MAP_Y_MIN_MM, MAP_Y_MAX_MM, MAP_OBST_N);
    linkSendBody(body);
}
