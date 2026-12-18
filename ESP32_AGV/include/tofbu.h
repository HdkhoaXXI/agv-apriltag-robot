// tofbu.h - bu khoang cach ToF (TOF_OFFSET_MM) DANG DUNG: sua duoc luc chay + luu NVS
// (ban 1.2.0, hang muc A - nguoi dung yeu cau 2026-11-28).
//
// Vi sao: bu nay la so DO TREN XE va phu thuoc bia / goc dat cam bien, nen phai do - sua - thu lai
// nhieu lan. Truoc 1.2.0 moi lan doi phai sua board_new.h roi NAP LAI firmware; nay go `tof bu <mm>`
// la xong, va so duoc giu qua khoi dong lai. Cung mau voi wbase.h / gyrocw.h.
//
// Noi dung dung: tof.cpp (cong vao mau tho) va tofPrintInfo(). So trong board_*.h KHONG doi - no van
// la mac dinh va la cho quay ve khi go `tof bu def`.
#pragma once

int tofOffsetMm();          // bu dang dung [mm] (NVS neu co, nguoc lai TOF_OFFSET_MM cua board)
int tofOffsetBoardMm();     // so trong board_*.h (de in doi chieu)
bool tofOffsetOverridden(); // true = dang dung so go tay / NVS
void tofOffsetInit();       // goi trong setup() SAU nvsInit(): nap so da luu (neu co)
bool tofOffsetSet(int mm);  // false = ngoai TOF_BU_MIN_MM..TOF_BU_MAX_MM (khong doi gi)
void tofOffsetReset();      // ve so cua board (chi RAM; nguoi goi xoa NVS rieng)
