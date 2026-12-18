// commands.h - bang lenh Pi -> ESP32: kiem tra dang (protocol.cpp), chong lap seq, trang thai, goi module
// (PLAN_AGV_NEW.md 3.3).
#pragma once
#include "protocol.h"

void cmdHandle(const proto::Frame& f);

// Lenh dieu huong (STOP, PAUSE, GO, POSE, GOTO, GET) do nav.cpp xu ly khi navInit() da dang ky. Handler tra true neu
// da tra loi (ACK / NAK). Chua dang ky (env t00 - t07) hoac tra false -> NAK STATE nhu truoc.
using CmdNavHandler = bool (*)(const proto::Frame& f, uint16_t seq);
void cmdSetNavHandler(CmdNavHandler h);
