// wbase.h - tam xe (khoang cach 2 banh) DANG DUNG, sua duoc luc chay + luu NVS (FINALFIX muc 3, 2026-11-28).
// Ly do: viec mo D-7 (`turn 360` xe moi thieu ~20 do) do WHEEL_BASE_MM nap tren xe (150 mm luc do) lech han
// tam HIEU DUNG do duoc o buoc 7 ngay 2026-11-21 (158,1 - 159,2 mm qua 3 cach doc lap - data/2026-11-21/README.md
// muc 7). Tam hieu dung phu thuoc truot banh khi quay tai cho -> phai do lai tren san, khong suy ra duoc.
// File nay cho phep do - sua - thu NGAY TREN XE bang lenh go tay `wb` ma khong nap lai firmware;
// so trong board_*.h KHONG doi (van la so do thuoc, van la mac dinh khi chua ai go `wb`).
//
// Noi dung dung: follower.cpp (cfg.baseMm + doi (v, w) -> RPM banh), odometry.cpp (goc tu encoder).
// t06 / t07 giu `realdeg` / `s_baseMm` rieng nhu truoc (khong doi hanh vi cac buoc da chay xong).
#pragma once

float wheelBaseMm();              // mm dang dung (NVS neu co, nguoc lai WHEEL_BASE_MM cua board)
float wheelBaseBoardMm();         // mm trong board_*.h (de in doi chieu)
bool wheelBaseOverridden();       // true = dang dung so go tay / NVS
void wheelBaseInit();             // goi trong setup() SAU nvsInit(): nap so da luu (neu co)
bool wheelBaseSet(float mm);      // false = ngoai WBASE_MIN_MM..WBASE_MAX_MM (khong doi gi)
void wheelBaseReset();            // ve so cua board (chi RAM; nguoi goi xoa NVS rieng)
