// accel.h - GIA TOC / GIAM TOC DANG DUNG: sua duoc luc chay + luu NVS (ban 1.3.0, hang muc B3).
// Cung mau voi vmax.h / wbase.h / gyrocw.h / tofbu.h.
//
// Mac dinh = MOVE_ACC_MM_S2 (300) cho CA HAI -> khong go lenh gi thi hanh vi GIONG HET ban 1.2.0
// (co test hoi quy test_accel::test_acc_dec_bang_nhau_thi_GIONG_HET_moveProfileV).
//
// CO Y giong vmax: `acc` / `dec` va accInit() CHI co o env release (t08_path). Cac env t05-t07 khong goi
// accInit() nen luon dung MOVE_ACC_MM_S2 bien dich.
#pragma once

float accMmS2();             // [mm/s2] gia toc dang dung
float decMmS2();             // [mm/s2] giam toc dang dung
bool accOverridden();        // true = acc dang la so go tay / NVS
bool decOverridden();
void accInit();              // goi trong setup() SAU nvsInit()
bool accSet(int mmS2);       // false = ngoai ACC_MIN_MM_S2..ACC_MAX_MM_S2 (khong doi gi)
bool decSet(int mmS2);
void accReset();             // ve so cua config (chi RAM; nguoi goi xoa NVS rieng)
void decReset();
