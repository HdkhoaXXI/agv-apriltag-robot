// room.h - PHONG NAP KEM (ban 1.6.0): bao ten phong + ma khung ra ngoai bang KHUNG RIENG.
// Hang so phong nam trong config.h (ROOM_*, lay tu include/config_room.h neu co file do).
// KHONG them truong nao vao $BOOT va KHONG doi dinh dang khung nao dang co (nguoi dung chot 09/12/2026):
//   $EVT,<t_ms>,ROOM,<ten>,<ma>,<x_min>,<x_max>,<y_min>,<y_max>,<so_hinh_khong_chay>
// Phat ngay sau $BOOT va khi Pi hoi `$GET,<seq>,ROOM` (agv-link hoi khi co chuong trinh noi vao).
// Khong nhac lai dinh ky (phong la hang so bien dich, chi doi khi nap lai).
#pragma once
#include <stdint.h>

void roomSendEvt(uint32_t nowMs);     // phat mot khung $EVT,...,ROOM ngay
