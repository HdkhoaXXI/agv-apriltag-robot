// board.h - chon phan cung theo build flag.
// Day la noi DUY NHAT (cung voi platformio.ini) duoc phep re nhanh theo BOARD_OLD / BOARD_NEW.
// Moi file khac chi #include "board.h". (PLAN_AGV_NEW.md muc 1.3)
#pragma once

#if defined(BOARD_OLD) && defined(BOARD_NEW)
#error "Chi duoc dinh nghia MOT trong BOARD_OLD / BOARD_NEW"
#elif defined(BOARD_OLD)
#include "board_old.h"
#elif defined(BOARD_NEW)
#include "board_new.h"
#else
#error "Thieu -DBOARD_OLD hoac -DBOARD_NEW (xem platformio.ini)"
#endif
