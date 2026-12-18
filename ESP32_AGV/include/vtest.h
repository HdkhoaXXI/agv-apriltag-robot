// vtest.h - BAI THU VAN TOC / GIA TOC / PHANH (ban 1.2.0 hang muc E; them 3 che do o ban 1.3.0 hang muc B2).
//
// MOT ma cho NAM che do:
//   `vtest air`   - KE BANH (xe tren khong): moi buoc giu PWM +-100 % trong VTEST_AIR_STEP_MS.
//                   Do duoc toc do KHONG TAI -> tran tren cua xe; KHONG duoc dung so nay cho `vmax`.
//   `vtest floor` - TREN SAN: tien / lui VTEST_FLOOR_DIST_MM o V_XE_MAX, quay 360 do moi chieu, roi
//                   3 buoc rieng: tang toc nhanh, giam toc hinh thang, DUNG KHAN bang ToF.
//                   So de xuat cho `vmax` lay tu day (banh cham nhat cua tien/lui, tru 5 %).
//   `vtest acc`   - BAN 1.3.0 (hang muc B2): QUET GIA TOC tang dan (300, 600, 900... mm/s2), moi muc
//                   tang toc VTEST_ACC_DIST_MM roi LUI VE cho cu. DUNG quet khi GOC NGOC >= 3 do.
//                   Nguong CUNG 8 do -> cat PWM NGAY. De xuat so cho lenh `acc`.
//   `vtest brake` - BAN 1.3.0: tang toc den V_XE_MAX roi PHANH KIEU ABS (ha PWM theo doc, NHA khi thay
//                   truot / chui mui). Do quang dung + so lan phai nha.
//   `vtest stop`  - BAN 1.3.0: tang toc den V_XE_MAX roi CAT PWM mot phat, do quang truot.
//   `vtest abort` - huy ngay, tat motor.
//
// `air` va `floor` dung CHUNG bon buoc dau (tien, lui, xoay cw, xoay ccw), khac nhau duy nhat la CACH LAI
// (ho vong +-100 % vs vong kin theo quang duong) - nen phep do, $CSV va dong tom tat dung chung ma.
// Ba che do cua ban 1.3.0 moi cai mot buoc rieng, nhung dung chung HET phan do dac / $CSV / hang rao.
//
// AN TOAN: chi khoi dong khi IDLE / DONE va khong co nguyen nhan dung xe nao. Dung ngay khi: `stop` /
// `vtest abort`, cham can, pin kiet, mat link (watchdog lenh 500 ms - KHONG noi),
// qua VTEST_STEP_MAX_MM mot buoc, qua VTEST_STEP_MAX_MS mot buoc.
//
// BAN 1.3.0, hang muc B4 (nguoi dung duyet 2026-11-28): TRONG KHI CHAY `vtest` thi KHONG kiem bien ban do.
// Ly do: ca hai luot `vtest floor` ngay 28/11 bi CAT NGAN boi chinh hang rao nay (han x = 1355 - 200 =
// 1155 mm) chu khong boi hiem hoa nao - xem data/2026-11-28/README.md muc 8.3. Sa ban 2,865 m khong du
// cho bai thu (800 tien + 800 lui + 800 tang/giam toc + quang dung). Con lai nhung hang rao THAT:
// watchdog lenh 500 ms, ToF (chinh tuong +x la vat can ToF thay duoc), cong tac cham can, pin,
// VTEST_STEP_MAX_MM / _MS. NGUOI THU PHAI DI THEO XE, TAY SAN CONG TAC PIN. Moi lan dung deu co dong $LOG noi RO
// ly do - mot buoc dung som ma khong biet vi sao thi so do khong dung duoc.
#pragma once
#include <stdint.h>

bool vtestActive();            // true = dang chay -> noi goi KHONG duoc chay navTick()
const char* vtestModeName();   // "air" / "floor" / "acc" / "brake" / "stop" / "" (khong chay)

// Lenh `vtest [air|floor|acc|brake|stop|abort]`. arg = nullptr -> in trang thai + cach dung.
// Nguoi goi phai TU CHAN khi dang RUN (bai thu tu lai motor, khong duoc chen vao giua chang).
void vtestCmd(const char* arg);

// Goi moi tick 20 ms (sau odomTick) KHI vtestActive(). Tu tat motor va ket thuc khi xong.
void vtestTick(uint32_t nowMs, float dt);

// Noi goi phat hien duong an toan da dung motor (safetyGuard) -> bai thu ghi nhan va ket thuc buoc.
// `why` = safetyStopWhy(). Rieng buoc DUNG KHAN thi "TOF" chinh la ket qua can do, khong phai su co.
void vtestOnSafetyStop(const char* why);
