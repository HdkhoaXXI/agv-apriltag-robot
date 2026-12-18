// vmax.h - V_XE_MAX DANG DUNG: toc do toi da that cua xe, sua duoc luc chay + luu NVS
// (ban 1.2.0, hang muc C - nguoi dung duyet 2026-11-28).
//
// toc do toi da xe chay la 200 mm/s, dat gia tri hon khong tang toc them
//
// Thay cho hai gioi han cu da BO: tran toc do 200 mm/s + le dinh 12 % (setpoint 176) va tran 40 % PWM.
// Mac dinh = V_XE_MAX_MM_S cua config.h (200, so TAM cho den khi do bang `vtest floor`).
// Cung mau voi wbase.h / gyrocw.h / tofbu.h.
//
// CO Y: lenh `vmax` va vXeMaxInit() CHI co o env release (t08_path) - noi DA co odometry va kiem bien
// ban do. Cac env t05-t07 (ke banh, hoac chua co odometry) khong goi vXeMaxInit() nen luon kep theo
// V_XE_MAX_MM_S bien dich (200), giu nguyen static_assert MAP_NOODOM_RUN_MS x V_XE_MAX_MM_S <=
// MAP_NOODOM_FWD_MAX_MM cua config.h. Noi tran toc do o buoc chua biet xe dang o dau la KHONG an toan.
#pragma once

float vXeMaxMmS();           // [mm/s] dang dung (NVS neu co, nguoc lai V_XE_MAX_MM_S)
bool vXeMaxOverridden();     // true = dang dung so go tay / NVS
void vXeMaxInit();           // goi trong setup() SAU nvsInit()
bool vXeMaxSet(int mmS);     // false = ngoai VMAX_MIN_MM_S..VMAX_MAX_MM_S (khong doi gi)
void vXeMaxReset();          // ve so cua config (chi RAM; nguoi goi xoa NVS rieng)

// KEP mot toc do dat ve V_XE_MAX. Vuot thi tra ve V_XE_MAX va IN 1 dong $LOG:
//   "v <nhap> > toi da <x> mm/s - kep ve <x>, khong tang them"
// `what` = ten lenh de nguoi dung biet cho nao bi kep ("v", "goto", "profile"...); nullptr -> khong in.
float vXeMaxClamp(float wantMmS, const char* what);
