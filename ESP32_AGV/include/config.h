// config.h - hang so thuat toan / quy uoc, KHONG phu thuoc bo (PLAN_AGV_NEW.md muc 1.2).
// Gia tri do tren xe nam trong board_*.h. File nay phai bien dich duoc ca tren PC (env native).
#pragma once
#include <stdint.h>

// Ban release 1.0.0 (FINALFIX, 2026-11-28): bo dem diem ky vong thay the (NOFIX), VBAT_CAL diem 2 go tay,
// tam xe `wb` go tay + NVS, le an toan dinh toc do (ban 1.2.0 da BO), TOF_OFFSET_MM -13, log 108 ky tu.
// Ban va 1.1.0 (2026-11-28, 3 loi bao tu xe): (1) `Agvflash --reset-only` bao DAT du ESP khong reset
// (phia Pi); (2)+(3) dong $LOG dai hon ngan sach khung bi BO HAN thay vi cat -> `nf del` va dong bo dem
// `tof info` bien mat. Nay linkLog tinh ngan sach TAI CHO (log_core.h), cat thi co dau '~' + bo dem.
// Ban 1.2.0 (2026-11-28, hang muc A-C): bu ToF chinh duoc tren terminal (`tof bu`, luu NVS) va
// MAC DINH doi -13 -> -21 (do lai 28/11); dong dau `mbt` tach 2 de khong bi cat chu "CRIT".
// Ban 1.6.0 (09/12/2026): PHONG NAP KEM - bien vung chay + hinh chu nhat khong chay lay tu
// include/config_room.h (sinh tu AGV Map). Khong co file do -> hang so y het 1.5.2.
// Ban 1.7.0 (14/12/2026): PHONG LON - MAX_GRID / MAP_OBST_MAX tang, han pha di thang theo do dai chang,
// vat can giua phong vao config_room.h. Khong co file do -> bien vung chay va duong di nhu 1.6.0.
// Ban 1.8.0 (17/12/2026): $EVT,ROOM chi phat sau $BOOT va khi nhan $GET,<seq>,ROOM (het nhac 5 s).
// Ban 1.8.1 (20/12/2026, nguoi dung duyet): KHUNG XE 4 CAN. 4 cong tac o 4 goc nhung chi 2 chan doc
// (mac SONG SONG tung ben) -> suy TRUOC / SAU tu huong chuyen dong 200 ms truoc luc cham
// (bump_dir_core.h, test_bumpdir); khung bao them truong CUOI: $EVT,LIMIT,<L|R>,<F|B|CCW|CW|0>.
// Luat nha (TODO PLAN 2.3 nay da lam): cham phia truoc chi cho LUI, cham phia sau chi cho TIEN.
// Chan va mach KHONG doi (board_new.h giu nguyen 21 / 35).
// Ban 1.8.2 (24/12/2026, nguoi dung duyet): $EVT,PAUSE,TOF them truong CUOI <tof_mm> (so do ToF da loc luc dung,
// pause_evt_core.h, test_pauseevt). Ly do PAUSE khac giu nguyen khung.
// Ban 1.8.3-bien (26/12/2026, THU NGHIEM, nguoi dung duyet): lenh $EXIT - tien thang ra khoi vung sat bien (exit_core.h,
// test_exit). Khong co ai gui $EXIT thi hanh vi y het 1.8.2.
// Ban 1.8.4-xoay (29/12/2026, THU NGHIEM, nguoi dung duyet): tham so tuy chon cuoi $TURN,seq,mrad,TAY = nguoi bam nut "Xoay tai
// cho": cho quay khi cach bien / hinh cam >= MAP_TURN_TAY_MM. $TURN khong co TAY, lap duong, EXIT, quet tag: van 350 mm nhu cu.
// Ban 1.8.5-quay (29/12/2026, THU NGHIEM, nguoi dung duyet): $TURN,...,TAY nhan toi +-100 vong, han gio rieng theo goc va toc do quay
// (turn_core.h turnTayHanMs), bao Pi bang $EVT,TURN_HAN,<ms>. Toc do quay rieng cua TAY: lenh `wtay` (chi RAM), $EVT,TAY_W.
// $TURN khong co TAY, lap duong, quet tag: van +-180 do, W_MAX_RAD_S va han cu.
// Ban 1.8.6-giu (30/12/2026, THU NGHIEM, nguoi dung duyet): lenh $JOG - nhan giu nut tren web de lai tay (jog_core.h, test_jog).
// Khong co ai gui $JOG thi hanh vi y het 1.8.5-quay.
#define FW_VERSION "1.8.6-giu"

// ---------- FIRMWARE QUET TAG (ban 1.9.0, env new_scan, -DSCAN_FW=1; new_release KHONG co co nay) ----------
// Xe tu di qua cac diem + huong dung cua include/config_scan.h (AGV Map sinh, khong vao git) de camera Pi do lai tag.
// Logic: scan_core.h (test native test_scan) + scan.cpp. Moi bao ve cua new_release giu nguyen (PAUSE mat link 500 ms,
// BOUNDS, ToF, can, pin 1S / 3S, han pha / lenh); chi them hang so duoi day. KHONG ghi NVS.
#ifndef SCAN_FW
#define SCAN_FW 0
#endif
#if SCAN_FW
#undef FW_VERSION
#define FW_VERSION "1.9.0-quet"
#endif
constexpr int SCAN_VMAX_MM_S = 120;          // tran toc do luc quet (khong vuot vmax NVS: lay min)
constexpr uint32_t SCAN_SETTLE_MS = 800;     // dung yen lien tuc bay nhieu moi tinh la "dung" (truoc SCAN_DUNG)
constexpr uint32_t SCAN_CFG_PERIOD_MS = 5000;   // $EVT,SCAN_CFG nhac lai
constexpr int SCAN_ARRIVE_MM = 120;          // cach tam diem < nua o (125) -> coi la da o diem do, khong GOTO
constexpr int SCAN_TURN_MIN_MRAD = 35;       // lech huong < ~2 do -> khong quay
constexpr int SCAN_STILL_V_MM_S = 10;      // dung yen = |v| <= 10 mm/s va |w| <= 30 mrad/s (= pi_map/cho_on_dinh.json)
constexpr int SCAN_STILL_W_MRAD_S = 30;
constexpr int SCAN_MAX_POINTS = 12;          // toi da diem (ke ca diem ve)
constexpr int SCAN_MAX_HEADINGS = 4;         // toi da huong dung moi diem

// ---------- Che do chay (chon bang build flag trong platformio.ini; CHI file nay duoc #if RUN_MODE_*) ----------
// BENCH = ke banh (xe tren khong): tran RPM = BENCH_MAX_RPM (board_*.h).
// MAP   = chay tren san (tuong MAP_X/Y_MIN..MAX, vat can MAP_OBST_MM): tran RPM tu V_XE_MAX (lenh `vmax`) va MM_PER_COUNT_*; dung khi ra ngoai bien
//         (khi co odometry). NONE = env khong chay motor (t00, t01, t02) -> moi lenh chay motor bi tu choi.
// Ca 3 che do: watchdog CMD_WATCHDOG_MS va SETPOINT_TTL_MS luon bat (tran 40 % da go 2026-11-28).
#if defined(RUN_MODE_BENCH) && defined(RUN_MODE_MAP)
#error "Chi duoc dinh nghia MOT trong RUN_MODE_BENCH / RUN_MODE_MAP"
#elif defined(RUN_MODE_BENCH)
constexpr int RUN_MODE_ID = 1;
#define RUN_MODE_NAME "BENCH"
#elif defined(RUN_MODE_MAP)
constexpr int RUN_MODE_ID = 2;
#define RUN_MODE_NAME "MAP"
#else
constexpr int RUN_MODE_ID = 0;
#define RUN_MODE_NAME "NONE"
#endif
constexpr bool RUN_MOTOR_ALLOWED = RUN_MODE_ID != 0;
// ---------- Ban do / luoi (quy uoc ROS; BAN DO CHINH THUC, nguoi dung chot 2026-11-14 - thay moi ban truoc) ----------
// Goc (0, 0) = diem xuat phat cua xe (tam truc 2 banh), huong +x. x toi truoc, y sang trai, yaw duong CCW.
// Goc da DOI CHO tren san ngay 2026-11-14 (goc cu bi xoa); vung chay bay gio TRONG - khong co vat can.
// Bien x: -1510 .. 1355 mm - CA HAI la TUONG THAT (do 2026-11-14).
// Bien y: -1000 .. 1200 mm - GIOI HAN TAM, KHONG phai tuong (xem MAP_Y_BOUND_IS_WALL). Mo rong vung chay ve sau
// chi can sua MAP_Y_LIMIT_MIN_MM / MAX_MM. Lanh an toan ap dung y HET NHU tuong (le 0,2 m, cam quay 0,35 m).
// Luoi 0,25 m: 11 x 8 o, i = floor((x + 1510) / 250), j = floor((y + 1000) / 250); x 1240 .. 1355 khong du 1 o.
// MAX_GRID 48 tu ban 1.7.0 (12 o <= 1.6.0; khoi NGUYEN VAN pathfinder.h, chi phan kich thuoc luoi). O chuong ngai (planBlockOutsideMap()) = o ngoai bien,
// o giao vat can da noi le MAP_MARGIN_MM, o co TAM cach bien < MAP_MARGIN_MM (gridUsable(), grid.h).
// O di qua duoc nhung KHONG duoc quay tai cho (tam cach bien / vat can < MAP_TURN_CLEAR_MM): !gridTurnOk().
// PHONG NAP KEM (ban 1.6.0): co file include/config_room.h thi lay bien + vat can + ten phong tu do.
// File do KHONG vao git (sinh tu AGV Map, nut "Xuat cau hinh phong"); KHONG co file -> y het ban 1.5.2.
// Chi dinh nghia hang so o day, KHONG he thong #if nao khac duoc doc ROOM_* (quy tac du an: tuong / vat can /
// le chi nam trong config.h).
// ROOM_FORCE_DEFAULT (env native, test phia Pi): BO QUA config_room.h -> test khong phu thuoc file cuc bo.
#if defined(__has_include) && !defined(ROOM_FORCE_DEFAULT)
#  if __has_include("config_room.h")
#    include "config_room.h"
#  endif
#endif
#ifndef ROOM_NAME
#define ROOM_NAME "macdinh"               // phong mac dinh = BAN DO CHINH THUC 2026-11-14
#define ROOM_HASH "00000000"              // "00000000" = khong co config_room.h
#define ROOM_X_MIN_MM (-1510)
#define ROOM_X_MAX_MM 1355
#define ROOM_Y_MIN_MM (-1000)
#define ROOM_Y_MAX_MM 1200
#define ROOM_OBST_LIST {0, 0, 0, 0}       // PHAN TU GIA - khong dung vi ROOM_OBST_N = 0
#define ROOM_OBST_N 0
#endif

#define MAX_GRID 48                       // 1.7.0 (nguoi dung duyet 14/12/2026); 12 o ban <= 1.6.0, mang 48 x 48 tinh
constexpr int MAP_OBST_MAX = 48;          // so hinh chu nhat khong chay toi da (1.7.0: 24 -> 48; constexpr o flash)
constexpr int GRID_CELL_MM = 250;         // GRID_CELL_M = 0,25
constexpr int MAP_X_MIN_MM = ROOM_X_MIN_MM;   // TUONG THAT (mac dinh -1510, do 2026-11-14)
constexpr int MAP_X_MAX_MM = ROOM_X_MAX_MM;   // TUONG THAT (mac dinh 1355, do 2026-11-14)
// Bien y = GIOI HAN TAM (chua phai tuong): vung chay cat bot theo y, se mo rong sau. Doi vung chay -> sua 2 so nay
// (va cap nhat apriltag.yaml map.y_min_m / y_max_m, docs/ARCHITECTURE.md, test_grid).
constexpr bool MAP_Y_BOUND_IS_WALL = false;   // false = bien y la gioi han tam, khong phai tuong thuc
constexpr int MAP_Y_LIMIT_MIN_MM = ROOM_Y_MIN_MM;
constexpr int MAP_Y_LIMIT_MAX_MM = ROOM_Y_MAX_MM;
constexpr int MAP_Y_MIN_MM = MAP_Y_LIMIT_MIN_MM;
constexpr int MAP_Y_MAX_MM = MAP_Y_LIMIT_MAX_MM;
struct MapRect { int x0, y0, x1, y1; };   // mm, x0 < x1, y0 < y1
// KHONG co vat can (2026-11-14: goc toa do doi cho, vung chay trong). Giu nguyen co che khai bao: them hinh chu nhat
// vao MAP_OBST_MM roi dat MAP_OBST_N = so phan tu thuc (C++ khong cho mang rong nen phai giu 1 phan tu gia).
constexpr MapRect MAP_OBST_MM[] = { ROOM_OBST_LIST };
constexpr int MAP_OBST_N = ROOM_OBST_N;   // co vat can -> = sizeof(MAP_OBST_MM) / sizeof(MAP_OBST_MM[0])
static_assert(MAP_OBST_N >= 0 && MAP_OBST_N <= (int)(sizeof(MAP_OBST_MM) / sizeof(MAP_OBST_MM[0])),
              "MAP_OBST_N phai nam trong so phan tu cua MAP_OBST_MM");
static_assert(MAP_OBST_N <= MAP_OBST_MAX,
              "PHONG CO QUA NHIEU HINH CHU NHAT KHONG CHAY: giam so hinh hoac noi chung lai "
              "(toi da MAP_OBST_MAX)");
constexpr int MAP_MARGIN_MM = 200;        // le an toan quanh bien va vat can: tam xe khong duoc vao
constexpr int MAP_TURN_CLEAR_MM = 350;    // khong quay tai cho khi tam xe cach bien / vat can < 0,35 m
// Rieng $TURN,...,TAY (nguoi bam, dang nhin xe): 150 mm (tam truc -> goc xa nhat, do tay 03/12/2026) + 50 mm le.
constexpr int MAP_TURN_TAY_MM = 200;
static_assert(MAP_TURN_TAY_MM == MAP_MARGIN_MM,
              "dang quay TAY ma tam xe xuong duoi MAP_TURN_TAY_MM thi dung bang kiem BOUNDS moi tick (MAP_MARGIN_MM): hai so phai bang nhau");
// CHUA co odometry (t05 map, t06): coi nhu xe o goc (0, 0) huong +x -> gioi han quang duong 1 lenh di thang.
constexpr int MAP_BACK_MAX_MM = 100;      // lui toi da 1 lenh
constexpr int MAP_NOODOM_FWD_MAX_MM = MAP_X_MAX_MM - MAP_MARGIN_MM;   // 1155
constexpr float GRID_CELL_M = GRID_CELL_MM / 1000.0f;
constexpr float MAP_X_MIN_M = MAP_X_MIN_MM / 1000.0f;
constexpr float MAP_X_MAX_M = MAP_X_MAX_MM / 1000.0f;
constexpr float MAP_Y_MIN_M = MAP_Y_MIN_MM / 1000.0f;
constexpr float MAP_Y_MAX_M = MAP_Y_MAX_MM / 1000.0f;
constexpr float MAP_MARGIN_M = MAP_MARGIN_MM / 1000.0f;
constexpr int MAP_CELLS_X = (MAP_X_MAX_MM - MAP_X_MIN_MM) / GRID_CELL_MM;   // 11 (x 1240 .. 1355 khong du 1 o)
constexpr int MAP_CELLS_Y = (MAP_Y_MAX_MM - MAP_Y_MIN_MM) / GRID_CELL_MM;   // 8 (y -1000 .. 1200 chia het)
static_assert(MAP_CELLS_X >= 1 && MAP_CELLS_X <= MAX_GRID && MAP_CELLS_Y >= 1 && MAP_CELLS_Y <= MAX_GRID,
              "PHONG QUA LON (hoac qua nho): khung bao phai tu 1 den MAX_GRID o 250 mm moi chieu");
static_assert(MAP_X_MIN_MM + MAP_TURN_CLEAR_MM <= 0 && MAP_X_MAX_MM - MAP_TURN_CLEAR_MM >= 0 &&
              MAP_Y_MIN_MM + MAP_TURN_CLEAR_MM <= 0 && MAP_Y_MAX_MM - MAP_TURN_CLEAR_MM >= 0,
              "PHONG KHONG CHUA GOC (0, 0): diem xuat phat phai cach moi bien >= MAP_TURN_CLEAR_MM");
constexpr int MAX_WAYPOINTS = 50;         // pathList[50] (main.cpp:30)
constexpr int FINAL_PATH_MAX = 512;       // finalPath cu 200 khong kiem tra bien; ban moi co kiem tra

// ---------- Motor ----------
constexpr int MAX_PWM_RES = 255;          // cfg-HWdata.h:9

// ---------- Vong dieu khien ----------
constexpr uint32_t CTRL_PERIOD_MS = 20;   // maintestPID.cpp:225
constexpr float EMA_ALPHA = 0.4f;         // maintestPID.cpp:245
// Loc RPM trong speedCtrlTick: >= 1 = trung binh truot N mau 20 ms (nguoi dung yeu cau 2026-11-12, buoc 5);
// 0 = EMA_ALPHA dung nhu ban cu (maintestPID.cpp:243-246).
constexpr int SPEED_MA_WIN = 5;           // 5 x 20 ms = 100 ms. TODO do lai (buoc 5)
constexpr int ENC_DECODE = 4;             // giai ma 4x (1 = tuong duong ban cu)

// ---------- An toan (ca 2 bo) ----------
constexpr uint32_t CMD_WATCHDOG_MS = 500;   // da chot
constexpr uint32_t SETPOINT_TTL_MS = 500;   // da chot: VEL/WHL/PWM phai gui lai
// ---------- TOC DO TOI DA THAT CUA XE (V_XE_MAX) - ban 1.2.0, hang muc B + C ----------
// NGUOI DUNG DUYET 2026-11-28: GO BO hai gioi han cu, thay bang co che nay.
//   - tran PWM ho vong 40 %  -> TEST_MAX_PCT = 100 (PWM va dau ra PID duoc toi 100 %)
//   - tran toc do 200 mm/s + le dinh toc do 12 % (setpoint 176) -> BO; thay bang V_XE_MAX
// Watchdog lenh CMD_WATCHDOG_MS 500 ms, SETPOINT_TTL_MS, PI_LOST_MS, NAV_PHASE_MAX_MS, NAV_RUN_MAX_MS
// GIU NGUYEN - viec go gioi han nay KHONG dong gi den chung.
//
// toc do toi da xe chay la 200 mm/s, dat gia tri hon khong tang toc them
//
// => moi lenh v / goto / profile vuot V_XE_MAX bi KEP VE V_XE_MAX (khong tu choi), kem 1 dong $LOG.
// So mac dinh 200 la so CU, giu tam cho den khi do bang `vtest floor`; doi duoc luc chay bang lenh
// `vmax <mm/s>` (luu NVS) - xem vmax.h.
constexpr int V_XE_MAX_MM_S = 200;          // mac dinh; `vmax` doi duoc luc chay
constexpr int VMAX_MIN_MM_S = 100;          // chan duoi cua lenh `vmax`
constexpr int VMAX_MAX_MM_S = 400;          // chan tren
static_assert(VMAX_MIN_MM_S <= V_XE_MAX_MM_S && V_XE_MAX_MM_S <= VMAX_MAX_MM_S,
              "V_XE_MAX_MM_S phai nam trong khoang cua lenh `vmax`");
// Tran % lenh ho vong. 40 -> 100 (nguoi dung duyet 2026-11-28): gio chi con la kep +-100 % cua phan cung.
constexpr int TEST_MAX_PCT = 100;
// MAP khi CHUA co odometry (buoc 5b, 6): moi lan chay <= 6 s (quy tac du an, khong noi). 6 s -> 5,8 s (2026-11-13) ->
// 5,7 s (2026-11-14, goc moi: tuong +x o 1355 mm): 5,7 s x 200 mm/s = 1,14 m phai <= MAP_NOODOM_FWD_MAX_MM
// (1,155 m tu goc toi tuong truoc tru le). Quang duong 1 lenh: mapMoveWhy() (map_bounds.h).
// Phong nap kem (1.6.0) co the NGAN hon phong mac dinh -> tran nay tu HA theo chinh phong do (phong mac
// dinh: 1155 m / 200 mm/s = 5775 ms > 5700 nen giu dung 5700 ms, hanh vi KHONG doi so voi 1.5.2).
constexpr uint32_t MAP_NOODOM_RUN_MS =
    (uint32_t)(5700UL < (unsigned long)MAP_NOODOM_FWD_MAX_MM * 1000UL / V_XE_MAX_MM_S
               ? 5700UL : (unsigned long)MAP_NOODOM_FWD_MAX_MM * 1000UL / V_XE_MAX_MM_S);
static_assert(MAP_NOODOM_RUN_MS >= 1000,
              "PHONG QUA NHO: tu goc (0, 0) toi tuong truoc tru le khong du 1 s chay o V_XE_MAX_MM_S");
// Ngoai le (nguoi dung duyet 2026-11-12): 1 lenh hieu chuan ngay sau khi go `calib` (t06) duoc chay toi 12 s.
// Quang duong van bi gioi han boi mapMoveWhy().
constexpr uint32_t MAP_CALIB_RUN_MS = 12000;
static_assert((long)MAP_NOODOM_RUN_MS * V_XE_MAX_MM_S / 1000 <= MAP_NOODOM_FWD_MAX_MM,
              "MAP_NOODOM_RUN_MS x toc do tran vuot vung chay");
constexpr uint32_t HWTEST_MAX_RUN_MS = 10000; // thoi luong toi da lenh go tay trong env test
constexpr int I2C_FAIL_MAX = 5;

// ---------- Can va cham / coi (io.cpp, hwtest t02_io) ----------
constexpr uint32_t BUMPER_DEBOUNCE_MS = 20;   // muc phai giu on dinh 20 ms moi tinh la doi (quy uoc, buoc 2)
constexpr uint32_t BUZZER_MAX_MS = 2000;      // tran 1 lan keu: khong de coi keu mai neu goi sai
constexpr uint32_t BUZZER_BEEP_MS = 100;      // mot tieng tich ngan (lenh `beep` cua t02)
constexpr uint32_t SAFETY_BUMP_BEEP_MS = 500;  // cham can -> keu 1 tieng dai (safety.cpp, them 2026-11-21)
static_assert(SAFETY_BUMP_BEEP_MS <= BUZZER_MAX_MS, "tieng coi cham can khong duoc vuot tran 1 lan keu");
// Khung xe moi: 4 cong tac o 4 goc, mac SONG SONG tung ben (truoc trai // sau trai -> GPIO35;
// truoc phai // sau phai -> GPIO21) nen chan chi noi BEN, phai suy TRUOC / SAU tu huong chuyen dong
// (bump_dir_core.h, them 2026-12-20). Xe chot muc can SAU khi da phanh, nen nho lai huong gan nhat:
constexpr uint32_t BUMP_DIR_WIN_MS = 200;      // cua nho huong chuyen dong truoc luc cham
constexpr float BUMP_DIR_CMD_DEAD = 0.5f;      // lenh dat (rpm vong kin hoac % ho vong): |v| <= day = 0
constexpr float BUMP_DIR_RPM_DEAD = 3.0f;      // rpm DO DUOC (du phong khi khong co lenh dat): nhieu loc con lai
constexpr uint16_t I2C_TIMEOUT_MS = 50;       // tran cho 1 giao dich I2C (= mac dinh cua Wire core 2.x);
                                              // ghi ro de khong bao gio treo vong loop() khi cam bien tut day

// ---------- ToF VL53L0X: nguong + loc (quy uoc, GIONG NHAU tren 2 xe -> config.h, khong o board_*.h) ----------
// Tia chieu NGANG ve PHIA TRUOC xe (nguoi dung xac nhan 2026-11-21) -> chi chan khi xe DANG TIEN
// (2 banh deu duong); lui va quay tai cho KHONG bi chan. Nguong do nguoi dung chot 2026-11-21.
// NGUONG ToF THEO VAN TOC (ban 1.2.0, hang muc D). Ba nguong CUNG cu (dung 200 / nhac 250 / nha 250)
// chi dung khi tran toc do la 200 mm/s; go tran do thi phai cong quang duong di trong luc cho du
// TOF_MEDIAN_N mau. Cong thuc + vi sao: tof_thr_core.h (test `test_vmax`). O 200 mm/s ra dung
// 200 / 250 / 250 nhu truoc, nen khong co bai thu nao phai lam lai o toc do do.
constexpr int TOF_STOP_BASE_MM = 170;         // phan NEN cua nguong dung (luc xe dung yen)
constexpr int TOF_HYST_MM = 50;               // nhac coi = nha chot = nguong dung + 50 mm (tre tro)
constexpr int TOF_MEDIAN_N = 3;               // trung vi 3 mau LIEN TIEP moi duoc dung de dung xe
constexpr int TOF_MAX_VALID_MM = 2000;        // >= 2000 mm (ke ca ma 8190/8191 = ngoai tam) coi la "xa, khong vat can"
constexpr uint32_t TOF_BUDGET_US = 33000;     // timing budget 33 ms (mac dinh cua cam bien)
constexpr uint32_t TOF_PERIOD_MS = 50;        // chu ky do lien tuc (startContinuous) - thua so voi budget
constexpr uint32_t TOF_FAIL_MS = 1000;        // khong co mau hop le qua 1 s -> $EVT,TOF_FAIL (khong treo loop)
constexpr uint32_t TOF_RETRY_MS = 2000;       // mat cam bien -> thu init lai moi 2 s (khong thu moi vong loop)
// Coi theo khoang cach (ban 1.5.0; bang 3 muc nguoi dung duyet 2026-12-17): khi nav RUN, hoac PAUSE vi TOF toi da
// TOF_BUZZ_PAUSE_MS. Moc doc lap voi nguong DUNG (nguong dung van theo van toc, tof_thr_core.h).
// Logic + vi sao: tofbuzz_core.h (test `test_tofbuzz`).
constexpr int TOF_BUZZ_FAR_MM = 300;           // > so nay: im; <= : muc 0
constexpr int TOF_BUZZ_STEP_MM = 100;          // moi 100 mm mot muc: moc 300 / 200 / 100
constexpr int TOF_BUZZ_HYST_MM = 3;            // tre khi di ra xa
constexpr int TOF_BUZZ_LEVELS = 3;
constexpr uint32_t TOF_BUZZ_PERIOD_MS[TOF_BUZZ_LEVELS] = {1000, 500, 100};   // keu 50 %
constexpr uint32_t TOF_BUZZ_PAUSE_MS = 30000;  // PAUSE vi TOF: con keu toi da chung nay ke tu luc dung
static_assert(TOF_BUZZ_HYST_MM >= 0 && TOF_BUZZ_HYST_MM < TOF_BUZZ_STEP_MM, "tre coi ToF phai nho hon buoc muc");
static_assert(TOF_BUZZ_FAR_MM - (TOF_BUZZ_LEVELS - 1) * TOF_BUZZ_STEP_MM > 0, "moc coi ToF gan nhat phai duong");
static_assert(TOF_BUZZ_PAUSE_MS > 0, "han coi ToF khi PAUSE phai duong");
constexpr uint32_t TOF_BUZZ_TEST_MAX_S = TOF_BUZZ_PAUSE_MS / 1000;   // lenh `tof buzz [s]`: mac dinh = toi da
constexpr int TOF_BUZZ_STOP_BEEPS = 3;         // xe dung vi ToF
constexpr uint32_t TOF_BUZZ_STOP_ON_MS = 100;
constexpr uint32_t TOF_BUZZ_STOP_OFF_MS = 100;
static_assert(TOF_STOP_BASE_MM > 0 && TOF_HYST_MM > 0, "nguong ToF va tre tro phai duong");
static_assert(TOF_MEDIAN_N >= 3 && (TOF_MEDIAN_N % 2) == 1, "trung vi can >= 3 mau va so mau phai la so le");

// ---------- Theo doi ap pin + bao coi (batt_core.h, battery.cpp) ----------
// PIN XE MOI = 1S Li-ion (nguoi dung chot 2026-11-18, sau su co Pi sap nguon: do duoi 3,3 V luc sap).
// Cac so 3S cu (10 500 / 9 900 mV) da BO. Xe cu khong do ap pin (HAS_VBAT_ADC = 0 trong board_old.h)
// nen cac nguong duoi KHONG duoc dung tren xe cu - nguoi thu xem dong ho LED tren pin 3S.
// SUA 4 con so nguong + 4 con so thoi luong o day, khong viet cung o noi khac.
// NGUONG CANH BAO 3500 -> 3400 mV ngay 2026-11-28 (nguoi dung duyet, ban 1.3.0 hang muc C): 3500 mV
// bao qua som voi pin 1S dang dung (ap nghi ~3,7 V, sut khi motor keo dong) nen coi keu gan nhu suot
// luot chay; 3400 mV con cach nguong nguy kich 100 mV = dung BATT_HYST_MV. Nguong nguy kich 3300 mV va
// tre tro 100 mV GIU NGUYEN. Hai so nay doi duoc luc chay bang `vbat thr <low> <crit>` (luu NVS,
// hang rao VBAT_THR_* duoi day) - xem vbatthr.h; so o day chi la MAC DINH khi NVS trong.
constexpr int BATT_WARN_MV = 3400;            // <= 3,40 V -> keu 3 tieng, LAP moi BUZZ_WARN_REPEAT_MS
constexpr int BATT_CRIT_MV = 3300;            // <= 3,30 V -> keu lien tuc chu ky 1 s
                                              // 3400 -> 3300 ngay 2026-11-19 (nguoi dung duyet).
                                              // LUU Y: Pi tung sap o < 3,3 V (18/11 16:10 Undervoltage) va
                                              // VBAT moi hieu chuan 1 DIEM, ADC troi +-130 mV -> 3300 la
                                              // nguong SAT muc Pi sap, bao coi se muon hon truoc day.
constexpr int BATT_HYST_MV = 100;             // tre tro: phai hoi >= nguong + 0,10 V moi bao lai
constexpr int BATT_CLEAR_MV = BATT_WARN_MV + BATT_HYST_MV;  // 3600 - nguong cho lenh CLR (PLAN 2.3)
static_assert(BATT_CRIT_MV < BATT_WARN_MV, "nguong nguy kich phai thap hon nguong canh bao");
static_assert(BATT_CRIT_MV + BATT_HYST_MV <= BATT_WARN_MV, "tre tro cua CRIT khong duoc vuot nguong WARN");

// ---------- Hang rao cua lenh `vbat thr <low> <crit>` (ban 1.3.0, hang muc C; luu NVS) ----------
// Chi de chan go nham, KHONG phai de "tat" bao pin: duoi 3100 mV thi Pi da o vung sap nguon (18/11
// 16:10 Undervoltage o < 3,3 V), tren 3700 mV thi pin 1S gan nhu luc nao cung "yeu". Hai nguong phai
// cach nhau >= VBAT_THR_MIN_GAP_MV de con cho tre tro lam viec.
constexpr int VBAT_THR_MIN_MV = 3100;         // chan duoi cho CA HAI nguong
constexpr int VBAT_THR_MAX_MV = 3700;         // chan tren cho CA HAI nguong
constexpr int VBAT_THR_MIN_GAP_MV = 50;       // low - crit phai >= 50 mV
static_assert(VBAT_THR_MIN_MV <= BATT_CRIT_MV && BATT_WARN_MV <= VBAT_THR_MAX_MV,
              "nguong mac dinh phai nam trong hang rao cua lenh `vbat thr`");
static_assert(BATT_WARN_MV - BATT_CRIT_MV >= VBAT_THR_MIN_GAP_MV,
              "hai nguong mac dinh phai cach nhau du VBAT_THR_MIN_GAP_MV");
static_assert(VBAT_THR_MAX_MV - VBAT_THR_MIN_MV > 2 * VBAT_THR_MIN_GAP_MV, "khoang nguong qua hep");

// ---------- Nguong pin 3S (nhanh motor, do bang INA219) - PHA B ngay 2026-11-24, nguoi dung duyet ----------
// CHOT THEO SO DO THAT cua PHA A (4 luot hinh so 8 ngay 2026-11-24, `data/2026-11-24/README.md`):
//   - Ap ho tai di tu 12 104 mV (luot 25 %) xuong 11 776 mV (luot 100 %); day sau nhat 11 216 mV
//     => con du 716 mV so voi BAT3S_LOW_MV va 1 316 mV so voi BAT3S_CRIT_MV.
//   - Sut lon nhat khi tang toc 600 mV. SUT KHONG PHAI XUNG NGAN: pha sut >= 300 mV keo dai toi
//     10,2 s LIEN TUC, >= 400 mV toi 7,8 s, >= 500 mV toi 3,0 s, >= 600 mV chi 0,6 s.
//   - Ap HOI PHUC rat nhanh khi banh dung: trung vi 0,1 s, p90 0,2 s (n = 43 lan dung / luot).
// Gia dinh loai pin: 3S Li-ion (day 12,6 V = 4,20 V/cell; danh dinh 11,1 V = 3,70 V/cell).
//   BAT3S_LOW_MV  10 500 mV = 3,50 V/cell  - chi "sap het pin, nen sac", KHONG dung xe.
//   BAT3S_CRIT_MV  9 900 mV = 3,30 V/cell  - DUNG XE.
// HAI BO LOC KHAC NHAU (day la diem quan trong nhat cua PHA B):
//   LOW  chi xet khi xe DUNG YEN >= BAT3S_IDLE_MS -> dong chi ~26 mA, sut ~ 0 => KHONG THE bao gia.
//   CRIT xet moi luc (ke ca dang chay) nen phai co BAT3S_CRIT_HOLD_MS: pha sut >= 500 mV dai nhat do
//        duoc la 3,0 s, chon 5 s => bien +67 %. Mot pin kiet that thi ap nam duoi lien tuc nen van
//        kich hoat sau dung 5 s.
// MAT INA219 (khong co so do) -> KHONG LOW, KHONG CRIT, muc 3S ve OK: chi co co ERR_INA +
// $EVT,I2C_LOST,INA219. TUYET DOI khong duoc coi "khong doc duoc" la "pin kiet".
// DONG / CONG SUAT KHONG DUOC DUNG LAM NGUONG: INA_SHUNT_OHM / INA_MAX_A chua hieu chuan.
constexpr int BAT3S_LOW_MV = 10500;             // <= 10,50 V (khi DUNG YEN) -> 3 tieng, lap moi 20 s
constexpr int BAT3S_CRIT_MV = 9900;             // <= 9,90 V (giu > 5 s) -> keu lien tuc + DUNG XE
constexpr int BAT3S_HYST_MV = 400;              // tre tro (300 -> 400 theo so do: pha sut 300 mV dai 10,2 s)
constexpr int BAT3S_MEDIAN_N = 5;               // trung vi 5 mau (INA219 5 Hz -> cua so 1,0 s)
constexpr uint32_t BAT3S_CRIT_HOLD_MS = 5000;   // phai duoi nguong LIEN TUC > 5 s moi bao CRIT
constexpr uint32_t BAT3S_IDLE_MS = 2000;        // phai dung yen LIEN TUC >= 2 s moi xet muc LOW
constexpr float BAT3S_IDLE_PWM_PCT = 1.0f;      // |PWM| duoi muc nay (ca 2 banh) = coi nhu dung yen
static_assert(BAT3S_CRIT_MV < BAT3S_LOW_MV, "nguong 3S nguy kich phai thap hon nguong canh bao");
static_assert(BAT3S_CRIT_MV + BAT3S_HYST_MV < BAT3S_LOW_MV, "vung tre tro 3S khong duoc chong lan");
static_assert(BAT3S_MEDIAN_N >= 3 && (BAT3S_MEDIAN_N % 2) == 1, "trung vi can >= 3 mau va so mau le");
static_assert(BAT3S_CRIT_HOLD_MS >= 4000, "pha sut >= 500 mV do duoc dai 3,0 s -> giu it nhat 4 s");
static_assert(BAT3S_IDLE_MS >= 1000, "ap hoi phuc p90 = 0,2 s -> cho dung yen it nhat 1 s");
// Mau keu rieng cua pin 3S (lv2 va lv5 cua bang coi 5 muc).
constexpr uint32_t BUZZ_BAT3S_CRIT_ON_MS = 500;    // CAO 0,5 s
constexpr uint32_t BUZZ_BAT3S_CRIT_OFF_MS = 500;   // THAP 0,5 s (chu ky 1 s - cham hon BAT1S_CRIT)
constexpr int BUZZ_BAT3S_LOW_BEEPS = 3;            // 3 tieng (BAT1S_LOW la 5 tieng -> dem duoc la phan biet duoc)
constexpr uint32_t BUZZ_BAT3S_LOW_ON_MS = 200;
constexpr uint32_t BUZZ_BAT3S_LOW_OFF_MS = 300;
constexpr uint32_t BUZZ_BAT3S_LOW_REPEAT_MS = 20000;   // lap moi 20 s cho den khi het muc LOW
// Mau keu (coi CHU DONG: chi can muc CAO, KHONG dung PWM tao tan so).
// BANG COI 5 MUC - nguoi dung chot 2026-11-24 (ban 5.23, PHA B). Uu tien giam dan:
//   lv1 BAT1S_CRIT 250/250 ms lien tuc  + DUNG XE   (BUZZ_CRIT_*)
//   lv2 BAT3S_CRIT 500/500 ms lien tuc  + DUNG XE   (BUZZ_BAT3S_CRIT_*)
//   lv3 PI_LOST     10/200 ms lien tuc  (GIU TEN, khong dung xe - viec do la watchdog lenh 500 ms)
//   lv4 BAT1S_LOW  5 tieng 200/300 ms, lap moi 20 s (BUZZ_WARN_* + BUZZ_WARN_REPEAT_MS)
//   lv5 BAT3S_LOW  3 tieng 200/300 ms, lap moi 20 s (BUZZ_BAT3S_LOW_*)
// Hai muc CRIT phai PHAN BIET DUOC bang tai: 250/250 (nhanh) vs 500/500 (cham).
constexpr int BUZZ_WARN_BEEPS = 5;            // so tieng o muc BAT1S_LOW (3 -> 5 ngay 2026-11-24)
constexpr uint32_t BUZZ_WARN_ON_MS = 200;     // CAO 0,2 s
constexpr uint32_t BUZZ_WARN_OFF_MS = 300;    // THAP 0,3 s (500 -> 300 ngay 2026-11-24)
constexpr uint32_t BUZZ_CRIT_ON_MS = 250;     // CAO 0,25 s (500 -> 250 ngay 2026-11-24)
constexpr uint32_t BUZZ_CRIT_OFF_MS = 250;    // THAP 0,25 s (chu ky 0,5 s - nhanh hon han BAT3S_CRIT)
static_assert(BUZZ_CRIT_ON_MS + BUZZ_CRIT_OFF_MS < BUZZ_BAT3S_CRIT_ON_MS + BUZZ_BAT3S_CRIT_OFF_MS,
              "coi BAT1S_CRIT phai NHANH hon BAT3S_CRIT de phan biet duoc bang tai");
static_assert(BUZZ_BAT3S_LOW_BEEPS != BUZZ_WARN_BEEPS,
              "so tieng cua BAT3S_LOW va BAT1S_LOW phai khac nhau de nguoi nghe dem duoc");
// Nhac lai chuoi 3 tieng WARN (nguoi dung duyet 2026-11-21, sau khi Pi sap luc 21/11 22:33 ma khong ai
// nghe bao pin): truoc day WARN chi keu DUNG MOT LAN luc vua vao muc -> 2,1 s roi im vinh vien, de bo sot.
// CRIT KHONG doi (da keu lien tuc). Moc lap nam o battery.cpp, batt_core.h giu NGUYEN VAN.
// 30 -> 20 s ngay 2026-11-24 (ban 5.23, bang coi 5 muc).
constexpr uint32_t BUZZ_WARN_REPEAT_MS = 20000;
// Doc ADC: khong chan vong dieu khien -> moi lan goi chi lay BATT_ADC_BURST mau (cach nhau
// BATT_SAMPLE_GAP_MS), gom du BATT_ADC_SAMPLES mau moi tinh trung binh roi chay battStep().
constexpr uint32_t BATT_READ_PERIOD_MS = 200; // 1 gia tri ap moi 200 ms
constexpr int BATT_ADC_SAMPLES = 64;          // so mau trung binh 1 lan doc (giam nhieu)
constexpr int BATT_ADC_BURST = 4;             // mau / lan goi battPoll() (~120 us, khong chan)
constexpr uint32_t BATT_SAMPLE_GAP_MS = 3;    // giua 2 chum mau -> 64 mau xong trong ~48 ms < 200 ms
static_assert(BATT_ADC_SAMPLES % BATT_ADC_BURST == 0, "BATT_ADC_SAMPLES phai chia het cho BATT_ADC_BURST");
static_assert((BATT_ADC_SAMPLES / BATT_ADC_BURST) * BATT_SAMPLE_GAP_MS < BATT_READ_PERIOD_MS,
              "lay du mau phai xong truoc chu ky doc ke tiep");
// Chong bao gia do sut ap tuc thoi khi motor keo dong lon: chi doi muc khi N lan doc LIEN TIEP
// cung phia nguong (5 x 200 ms = ~1 s).
constexpr int BATT_CONFIRM_N = 5;
// Ep muc bao pin bang tay (CHI lenh go tay `bt <none|low|crit>` cua env new_t02_io, 2026-11-18):
// tu tra ve do THAT sau khoang nay de khong de coi keu mai neu nguoi thu quen go `bt none`.
// 30 -> 70 s ngay 2026-11-21 (nguoi dung duyet): phai du dai de nghe it nhat 2 lan nhac lai
// BUZZ_WARN_REPEAT_MS trong MOT lan `bt low` (thu nhip lap ngay tren ban).
constexpr uint32_t BATT_FORCE_TTL_MS = 70000;
static_assert(BATT_FORCE_TTL_MS > 2 * BUZZ_WARN_REPEAT_MS,
              "ep `bt low` phai du dai de nghe >= 2 lan nhac lai chuoi tieng BAT1S_LOW");
static_assert(BATT_FORCE_TTL_MS > 2 * BUZZ_BAT3S_LOW_REPEAT_MS,
              "ep `mbt low` phai du dai de nghe >= 2 lan nhac lai chuoi tieng BAT3S_LOW");
constexpr uint32_t BATT_EVT_REPEAT_MS = 30000; // nhac lai $EVT,LOWBAT / BATT_CRIT moi 30 s (PLAN 2.3)

// ---------- INA219 (pin 3S cua motor) + suc khoe bus I2C - PHA A ngay 2026-11-24, nguoi dung duyet ----------
// PHA A CHI DO: khong co nguong 3S, khong mau coi 3S, khong dung xe vi pin 3S (viec do la PHA B).
// INA219 do ap bus (VIN+ = VBAT 3S, LSB 4 mV) va shunt (LSB 10 uV); dong = V_shunt / INA_SHUNT_OHM
// (INA_SHUNT_OHM / INA_MAX_A trong board_new.h CHUA hieu chuan -> dong chi de so sanh tuong doi).
constexpr uint32_t POWER_READ_PERIOD_MS = 200;  // = BATT_READ_PERIOD_MS (1 so do moi 200 ms)
static_assert(POWER_READ_PERIOD_MS == BATT_READ_PERIOD_MS, "doc INA219 phai cung nhip voi ADC pin 1S");
// Suc khoe bus I2C theo TUNG thiet bi (i2c_health_core.h, test_i2chealth): phan biet "doc duoc gia tri"
// voi "MAT KET NOI". Chi ket luan mat sau I2C_LOST_N lan loi LIEN TIEP -> 1 loi le khong sinh su kien.
constexpr int I2C_LOST_N = 3;                       // 3 lan loi lien tiep -> $EVT,I2C_LOST,<dev>
constexpr uint32_t I2C_LOST_REPEAT_MS = 60000;      // nhac lai moi 60 s khi con mat (khong spam)
static_assert(I2C_LOST_N >= 2, "1 loi le khong duoc ket luan mat ket noi");

// ---------- Env do tai new_t09_power (hinh so 8, them 2026-11-24) ----------
// 4 luot 25 / 50 / 75 / 100 % cua V_XE_MAX dang dung (lenh `vmax`).
constexpr int T09_LAP_PCT[] = {25, 50, 75, 100};
constexpr int T09_LAP_N = (int)(sizeof(T09_LAP_PCT) / sizeof(T09_LAP_PCT[0]));
constexpr int T09_LOOPS = 2;                   // so vong hinh so 8 moi luot
constexpr uint32_t T09_CSV_MS = 100;           // $CSV,PWR 10 Hz khi dang chay
constexpr uint32_t T09_LEG_GAP_MS = 400;       // nghi giua 2 chang GOTO (de pose on dinh truoc khi lap duong)
// Hinh so 8 = 6 chang qua 5 tam o, chang cuoi ve lai o giua (cat nhau o giua -> dung la so 8).
// MOI o deu thuoc 54 o lap duong duoc cua ban do chinh thuc (gridPlanOk: i 1..9, j 1..6).
constexpr int T09_WP_I[] = {5, 3, 7, 5, 7, 3};
constexpr int T09_WP_J[] = {3, 5, 5, 3, 1, 1};
constexpr int T09_WP_N = (int)(sizeof(T09_WP_I) / sizeof(T09_WP_I[0]));
static_assert(T09_WP_N == (int)(sizeof(T09_WP_J) / sizeof(T09_WP_J[0])), "T09_WP_I va T09_WP_J phai cung so o");
static_assert(T09_LAP_PCT[T09_LAP_N - 1] <= 100, "luot cuoi khong duoc vuot 100 % cua tran hien co");

// ---------- Phat hien MAT Pi (pilost_core.h, safety.cpp; them 2026-11-21, nguoi dung duyet) ----------
// Nen: Pi sap luc 21/11 22:33 (crash) ma tren xe KHONG co dau hieu nao - ESP van chay t08, khong ai biet.
// GIAM SAT THU DONG: agv-link LUON gui $PING dinh ky (heartbeat_ms = 200 ms o phien CHAY_XE,
// nghi_ping_s = 10 s o phien NGHI - kiem chung trong pi_link/config.ini + agvlink/daemon.py:ping_period)
// => ESP KHONG phai gui gi them, chi so moc khung hop le cuoi (safetyOnValidFrame).
// Khoang im lang xau nhat khi Pi SONG = 10 s, thua so 30 lan so voi PI_LOST_MS -> khong bao gia.
// KHONG lien quan va KHONG duoc lam thay doi watchdog lenh CMD_WATCHDOG_MS (500 ms, dung motor) - do
// la hai co che khac nhau: 500 ms = an toan chuyen dong, 5 phut = bao nguoi "Pi da chet, khong ai ghi log".
// 300 000 -> 60 000 ms ngay 2026-11-24 (ban 5.23, nguoi dung duyet): 5 phut la QUA LAU de biet Pi da chet.
// Van thua 6 lan so voi khoang im lang xau nhat khi Pi SONG (10 s cua phien NGHI) -> khong bao gia.
// TEN `PI_LOST` GIU NGUYEN (khong doi thanh UART_LOST, $EVT phia Pi khong doi).
constexpr uint32_t PI_LOST_MS = 60000;         // 1 phut khong co khung hop le nao -> trang thai PI_LOST
constexpr uint32_t BUZZ_PILOST_ON_MS = 10;     // mau keu PI_LOST: CAO 10 ms
constexpr uint32_t BUZZ_PILOST_OFF_MS = 200;   // THAP 200 ms (100 -> 200 ngay 2026-11-24, bang coi 5 muc)
// Lenh go tay `pl test` (t07 / t08): ep trang thai PI_LOST de NGHE coi tren ban, tu het han sau khoang
// nay. Giong `bt`: ep CHI tac dong may trang thai coi - KHONG sinh $EVT gia, KHONG dung motor.
constexpr uint32_t PI_LOST_TEST_MS = 20000;
static_assert(PI_LOST_MS > CMD_WATCHDOG_MS, "PI_LOST_MS phai dai hon han watchdog lenh (hai co che khac nhau)");
static_assert(PI_LOST_MS >= 6 * 10000u, "PI_LOST_MS phai thua >= 6 lan nhip $PING 10 s cua phien NGHI");
static_assert(BUZZ_PILOST_ON_MS >= 1 && BUZZ_PILOST_OFF_MS >= 1, "mau keu PI_LOST phai co ca 2 pha");
// Hieu chuan CPR (hwtest t03_encoder): % motor khi quay vong (qua driveHardware/mapMotorPWM), <= TEST_MAX_PCT.
constexpr int TEST_REV_PWM = 25;              // TODO do lai (buoc 3): chinh bang lenh `pwm <n>` cho quay ~ 0,5 vong/s
constexpr uint32_t TEST_REV_MAX_MS = 15000;   // gioi han 1 luot hieu chuan 5 vong (nguoi dung chot 2026-11-12)
static_assert(TEST_REV_PWM > 0 && TEST_REV_PWM <= TEST_MAX_PCT, "TEST_REV_PWM phai trong 1..TEST_MAX_PCT");
// PID toc do (hwtest t05_speed): quet ho vong 0..TEST_MAX_PCT, buoc SWEEP_STEP_PCT, moi nac on dinh + do.
constexpr int SWEEP_STEP_PCT = 2;
constexpr uint32_t SWEEP_SETTLE_MS = 1000;
constexpr uint32_t SWEEP_MEASURE_MS = 1000;
constexpr uint32_t SWEEP_RESUME_SETTLE_MS = 1500;  // nac dau sau 'go' tiep tuc (motor vua dung) - nguoi dung yeu cau
constexpr uint32_t SWEEP_DISCARD_MS = 200;         // mau bo sau khi tiep tuc
constexpr int SWEEP_MAX_RETRY = 2;                 // do lai nac co mau vo ly
constexpr uint32_t STEP_DEFAULT_MS = 3000;
// Di thang / quay tai cho (hwtest t06_move): profile hinh thang theo quang duong con lai + can bang count 2 banh.
// 140 mm/s THAT = ~35 rpm (theo ENC_CPR) = toc do on dinh toi thieu, dung toc do banh cua cac lan hieu chuan san
// 2026-11-12 (luc do ghi "120 mm/s" voi mm/count danh dinh 0,1003; mm/count that 0,1164 -> 139 mm/s).
constexpr float MOVE_V_DEFAULT_MM_S = 140.0f;
constexpr float MOVE_V_MIN_MM_S = 40.0f;       // san duoi khi con quang duong (vuot deadband)
constexpr float MOVE_ACC_MM_S2 = 300.0f;       // TODO do lai (buoc 6)
constexpr float MOVE_KC = 2.0f;                // vong P can bang: (mm/s) / mm lech quang duong 2 banh. TODO do lai (buoc 6)
constexpr float MOVE_KC_MAX_FRAC = 0.3f;       // hieu chinh can bang <= 30 % toc do
constexpr float MOVE_TOL_MM = 2.0f;            // con <= 2 mm -> dung
constexpr uint32_t MOVE_SETTLE_MS = 500;       // cho dung han truoc khi in ket qua

// Odometry (hwtest t07_odom): lenh `sq` chay 8 doan (4 canh + 4 goc 90 do). Bien ban do co hieu luc (da co odometry)
// nen khong ap han 6 s; moi doan <= HWTEST_MAX_RUN_MS, ca hinh vuong <= ODOM_SQ_MAX_MS.
constexpr uint32_t ODOM_SQ_MAX_MS = 60000;
constexpr uint32_t ODOM_PRINT_MS = 100;        // chu ky in pose
constexpr float ODOM_SQ_MIN_MM = 200.0f;
// Goc quay cua `sq` ket thuc theo HUONG DA HOP NHAT (gyro chinh, encoder du phong) toi huong tuyet doi
// huong_dau + k x 90 do (2026-11-13). Goc can quay ngoai MIN..MAX (doan thang truoc lech qua nhieu) -> dung.
// Banh da quay qua ODOM_TURN_ARC_MAX_FRAC x cung danh dinh ma huong chua toi -> dung (truot / gyro sai).
constexpr float ODOM_TURN_MIN_DEG = 45.0f;
constexpr float ODOM_TURN_MAX_DEG = 135.0f;
constexpr float ODOM_TURN_ARC_MAX_FRAC = 1.5f;
// Canh bao SLIP: trong 1 doan, |goc encoder - goc gyro| > nguong (banh truot hoac encoder dem sai).
constexpr float ODOM_SLIP_DEG = 8.0f;
// Loc so lieu odometry: hieu count 1 tick > ODOM_CNT_MAX_FACTOR x toc do toi da cua motor (MAX_RPM_*) -> loai (coi = 0);
// dt ngoai (0, ODOM_DT_MAX_FACTOR x CTRL_PERIOD_MS] -> khong tich phan gyro tick do (goc lay tu encoder).
constexpr float ODOM_CNT_MAX_FACTOR = 3.0f;
constexpr float ODOM_DT_MAX_FACTOR = 3.0f;

// ---------- Gyro Z (gyro_core.h) ----------
// ZUPT: PWM = 0 va hieu count 2 banh = 0 lien tuc >= GYRO_ZUPT_HOLD_MS -> giu nguyen huong (khong tich phan gyro).
// Trong ZUPT, moi cua so GYRO_BIAS_WIN mau: neu (max - min) < GYRO_STILL_PP_DPS (cam bien thuc su dung yen) thi
// bias += GYRO_BIAS_ALPHA x (trung binh - bias); cua so dau tien gan thang.
constexpr uint32_t GYRO_ZUPT_HOLD_MS = 300;
constexpr int GYRO_BIAS_WIN = 50;              // 50 x 20 ms = 1 s
constexpr float GYRO_STILL_PP_DPS = 1.0f;
constexpr float GYRO_BIAS_ALPHA = 0.2f;
constexpr float GYRO_SAT_FRAC = 0.99f;         // |gz| >= 99 % thang do -> bao hoa, bo mau
// Doc loi: thu lai 1 lan; van loi -> bo mau (tick do goc lay tu encoder). Loi / bao hoa lien tiep > GYRO_BAD_MAX
// -> GYRO_BAD: huong chuyen han sang encoder; tro lai gyro sau GYRO_RECOVER_N mau tot lien tiep.
constexpr int GYRO_BAD_MAX = 5;
constexpr int GYRO_RECOVER_N = 50;

// ---------- Follower (follow_core.h; buoc 8, thiet ke duyet 2026-11-13) ----------
// Moi chang: QUAY tai cho toi huong dich (profile nhu t06 / t07, ket thuc theo huong hop nhat) -> dung han -> DI
// THANG toi tam o (profile + lai theo goc toi dich) -> dung han. Cac o thang hang duoc gop thanh 1 chang.
constexpr float K_HEAD = 2.0f;            // (rad/s) / rad lech huong khi di thang. TODO do lai (buoc 8)
constexpr float K_DIST = 1.0f;            // CHUA DUNG o dau ca (toc do theo profile moveProfileV) - giu vi PLAN muc 6
// 0,10 -> 0,14 m/s (nguoi dung duyet 2026-11-13): 0,10 thap hon toc do on dinh toi thieu ~35 rpm = 140 mm/s
// (MOVE_V_DEFAULT_MM_S); van duoi V_XE_MAX_MM_S = 200.
constexpr float V_MAX_M_S = 0.14f;
constexpr float W_MAX_RAD_S = 1.5f;       // TODO do lai (buoc 8)
constexpr float ACC_MAX_M_S2 = 0.3f;      // = MOVE_ACC_MM_S2. TODO do lai (buoc 8)
constexpr float ROTATE_THRESH_RAD = 0.35f; // dang di ma lech huong toi dich > nguong -> dung, quay lai. TODO do lai (buoc 8)
constexpr float REACH_TOL_M = 0.03f;      // dich cuoi: sai > nguong -> thu lai. TODO do lai (buoc 8)
static_assert(V_MAX_M_S * 1000.0f <= V_XE_MAX_MM_S, "V_MAX_M_S vuot V_XE_MAX_MM_S");
constexpr float FOLLOW_AIM_TOL_RAD = 0.087f;   // dau chang: lech huong > 5 do -> quay tai cho. TODO do lai (buoc 8)
constexpr float FOLLOW_NEAR_MM = 60.0f;        // cach dich < nguong: thoi lai theo goc toi dich (atan2 nhay)
constexpr int FOLLOW_RETRY_MAX = 2;            // dich cuoi: so lan thu lai khi sai > REACH_TOL_M
// Dung tai moi node re (cho Pi kip gui POSE khi xe dung yen). Tuy chon, mac dinh TAT (nguoi dung 2026-11-13);
// bat trong RAM bang lenh `dwell <ms>` cua t08 (goi y 600).
constexpr uint32_t FOLLOW_TURN_DWELL_MS = 0;
constexpr uint32_t NAV_PHASE_MAX_MS = 30000;   // 1 pha quay / cho; SAN cua han pha di thang (2,25 m o 140 mm/s = 16 s)
// Ban 1.7.0 (nguoi dung duyet 14/12/2026): han pha DI THANG theo do dai doan L va toc do dang dat v:
//   T = 1,5 x L / v + 10 s, kep trong [NAV_PHASE_MAX_MS; NAV_DRIVE_MAX_MS]   (follow_core.h followPhaseLimitMs)
constexpr float NAV_DRIVE_K = 1.5f;
constexpr uint32_t NAV_DRIVE_EXTRA_MS = 10000;
constexpr uint32_t NAV_DRIVE_MAX_MS = 120000;   // tran; NAV_RUN_MAX_MS (ca lenh) giu nguyen
constexpr uint32_t NAV_RUN_MAX_MS = 180000;    // ca 1 lenh GOTO
constexpr uint32_t NAV_STALL_MS = 1000;        // |%| >= 10 ma rpm ~ 0 lien tuc -> dung (nhu t06 / t07)
// Lenh TURN (ban 1.5.0): goc tuong doi, mrad; +-180 do = +-3141,6 mrad -> nhan toi +-3142.
constexpr long TURN_MAX_MRAD = 3142;
// $TURN,...,TAY (ban 1.8.5-quay): +-100 vong = +-628318,5 mrad. Han CA lan chay (quay + dung han) tinh lai moi lan RUN, ke ca GO sau PAUSE:
//   T = TURN_TAY_HAN_K x goc con lai / toc do quay dat + TURN_TAY_HAN_EXTRA_MS, kep trong [NAV_PHASE_MAX_MS; TURN_TAY_HAN_MAX_MS]
constexpr long TURN_TAY_MAX_MRAD = 628319;
constexpr float TURN_TAY_HAN_K = 1.5f;
constexpr int TURN_TAY_HAN_EXTRA_MS = 10000;
constexpr int TURN_TAY_HAN_MAX_MS = 1900000;   // tran cung ~32 phut; pi_map doc so nay
// Toc do quay THAN XE cua rieng $TURN,...,TAY [do/s], lenh `wtay` (chi RAM, khoi dong lai ve mac dinh). Khong lien quan W_MAX_RAD_S.
constexpr int TURN_TAY_W_MIN_DPS = 30;
constexpr int TURN_TAY_W_DEF_DPS = 86;         // ~ W_MAX_RAD_S 1,5 rad/s = toc do quay truoc ban 1.8.5
constexpr int TURN_TAY_W_MAX_DPS = 200;        // TRAN TAM: chua do muc rung khi quay nhanh. Gyro thang +-250 do/s. Doi o DAY, web doc theo xe
// Lenh EXIT (ban 1.8.3-bien, thu nghiem): tien thang ra khoi vung sat bien / hinh cam.
constexpr float EXIT_V_MM_S = 60.0f;
constexpr int EXIT_MAX_MM = 300;               // quang toi da
constexpr int EXIT_STEP_MM = 10;               // buoc thu khi kiem duong thang
constexpr int EXIT_LOSS_MM = 10;               // luc dau da < MAP_MARGIN_MM: khong duoc giam qua muc nay
constexpr int EXIT_EXTRA_MM = 20;              // da ra roi: di them toi da
constexpr float EXIT_YAW_MAX_RAD = 0.174533f;  // lech huong > 10 do -> dung
// Lenh JOG (ban 1.8.6-giu, thu nghiem): nhan giu de lai tay.
constexpr uint32_t JOG_HB_MS = 300;           // khong co nhip moi -> ngat dong co
constexpr uint32_t JOG_MAX_MS = 15000;        // mot lan giu toi da
constexpr float JOG_SLOW_MM_S = 60.0f;        // chua co vi tri, hoac dang thoat can
constexpr float JOG_SLOW_DPS = 30.0f;         // chua co vi tri
constexpr float JOG_ESC_MM = 100.0f;          // thoat can: toi da moi lan giu
constexpr float JOG_STEP_MM = 10.0f;          // buoc do duong phia truoc
constexpr float JOG_LOOK_MM = 60.0f;          // nhin xa hon quang phanh bay nhieu
constexpr float JOG_PAD_MM = 15.0f;           // dung som: phan xe con troi sau khi ngat o MOVE_V_MIN_MM_S
static_assert(JOG_HB_MS < CMD_WATCHDOG_MS && JOG_SLOW_MM_S >= MOVE_V_MIN_MM_S && JOG_LOOK_MM > JOG_PAD_MM + JOG_STEP_MM, "JOG_*");
static_assert(EXIT_V_MM_S >= MOVE_V_MIN_MM_S && EXIT_V_MM_S <= V_XE_MAX_MM_S, "EXIT_V_MM_S ngoai dai toc do");
constexpr uint32_t NAV_CSV_MS = 100;           // $CSV,NAV khi dang RUN (env thu)

// ---------- BO DEM DIEM KY VONG THAY THE (luat R.P.V; FINALFIX muc 1, 2026-11-28) ----------
// Xe ket thuc mot chang tai o nam trong danh sach "diem ky vong thay the" -> cho toi da NOFIX_WAIT_MS
// (tinh TU LUC du dieu kien dung yen cua cong POSE - StillWin). Co SET / BLEND duoc ap -> bo dem = 0,
// di tiep ngay. Het han ma khong co -> bo dem + 1, van di tiep. Truoc khi bat dau CHANG MOI: bo dem
// >= NOFIX_N -> navPause("NOFIX") + coi 1 tieng NOFIX_BEEP_MS. navGo() tra NAK STATE khi bo dem >= N.
// O KHONG nam trong danh sach: khong xet. KHONG CO duong tat han luat (lenh `nf` khong xoa duoc diem cuoi).
constexpr int NOFIX_PTS_MAX = 8;                // so diem ky vong toi da (lenh `nf add`)
constexpr uint32_t NOFIX_WAIT_MS_DEF = 2000;    // T_cho mac dinh
constexpr uint32_t NOFIX_WAIT_MS_MIN = 500;     // chan duoi (lenh `nf t`)
constexpr uint32_t NOFIX_WAIT_MS_MAX = 10000;   // chan tren - phai nho hon NAV_PHASE_MAX_MS
constexpr int NOFIX_N_DEF = 2;                  // N mac dinh
constexpr int NOFIX_N_MIN = 1;
constexpr int NOFIX_N_MAX = 5;
// Diem mac dinh khai bang MM (cho tren san), chi so o tinh theo phong dang bien dich (1.7.0). Phong mac dinh: o (5, 1).
// Diem nam ngoai luoi cua phong -> kep ve mep (o do khong lap duong duoc nen luat khong kich hoat - them bang `nf add`).
constexpr int NOFIX_PT_X_MM = -135;
constexpr int NOFIX_PT_Y_MM = -625;
constexpr int nofixCell(int mm, int minMm) {
    return mm < minMm ? 0 : ((mm - minMm) / GRID_CELL_MM < MAX_GRID ? (mm - minMm) / GRID_CELL_MM : MAX_GRID - 1);
}
constexpr int NOFIX_PT_I_DEF = nofixCell(NOFIX_PT_X_MM, MAP_X_MIN_MM);
constexpr int NOFIX_PT_J_DEF = nofixCell(NOFIX_PT_Y_MM, MAP_Y_MIN_MM);
constexpr uint32_t NOFIX_BEEP_MS = 500;         // 1 tieng khi chan chang vi NOFIX
static_assert(NOFIX_WAIT_MS_MAX < NAV_PHASE_MAX_MS, "T_cho toi da phai nho hon han 1 pha cua follower");

// ---------- Tam xe (WHEEL_BASE_MM) sua duoc luc chay: lenh `wb`, luu NVS (FINALFIX muc 3, viec mo D-7) ----------
// Mac dinh = WHEEL_BASE_MM cua board (KHONG doi so do trong board_*.h). Khoang cho phep chi de chan go nham.
constexpr float WBASE_MIN_MM = 100.0f;
constexpr float WBASE_MAX_MM = 250.0f;
// 100 vong o toc do cham nhat (TURN_TAY_W_MIN_DPS; vmax thap nhat + tam xe rong nhat van nhanh hon muc do) khong cham tran cung.
static_assert(VMAX_MIN_MM_S * 2.0f / WBASE_MAX_MM * 57.29578f >= TURN_TAY_W_MIN_DPS, "vmax thap nhat lam TAY quay cham hon TURN_TAY_W_MIN_DPS");
static_assert(TURN_TAY_HAN_K * TURN_TAY_MAX_MRAD * 57.29578f / TURN_TAY_W_MIN_DPS + TURN_TAY_HAN_EXTRA_MS <= TURN_TAY_HAN_MAX_MS,
              "TURN_TAY_HAN_MAX_MS khong du cho 100 vong o toc do cham nhat");
static_assert(TURN_TAY_W_MIN_DPS < TURN_TAY_W_DEF_DPS && TURN_TAY_W_DEF_DPS < TURN_TAY_W_MAX_DPS && TURN_TAY_W_MAX_DPS < 247,
              "toc do quay TAY phai duoi nguong bao hoa gyro (GYRO_SAT_FRAC x 250 do/s)");

// ---------- He so thang gyro RIENG CHO CHIEU KIM DONG HO (lenh `gkcw`, luu NVS; FINALFIX muc 3) ----------
// Viec mo: buoc 7 (2026-11-21) do quay nguoc chieu kim dong ho (ccw) khop, con CHIEU KIM DONG HO (cw) VUOT +7,7 do.
// GYRO_SCALE_CORR cua board la MOT he so cho ca hai chieu -> khong chua duoc lech BAT DOI XUNG theo chieu.
// Day la he so NHAN THEM, CHI khi toc do goc am (cw):  rate_cw = rate * GYRO_CW_CORR.
// MAC DINH 1,000 = KHONG doi hanh vi so voi truoc (cong `test_gyrocw` khang dinh dieu nay).
// CHUA duoc phep chot khac 1,000: hai luot cw trong so lieu doi k khac nhau (1,0267 vs 1,0062 -
// data/2026-11-21/README.md muc 7.3) -> phai do lai >= 2 luot cw voi firmware 1.0.0 roi moi go `gkcw`.
constexpr float GYRO_CW_CORR_DEF = 1.0f;     // mac dinh: trung tinh
constexpr float GYRO_CW_CORR_MIN = 0.95f;    // chan duoi (lenh `gkcw`)
constexpr float GYRO_CW_CORR_MAX = 1.05f;    // chan tren - lech theo chieu lon hon muc nay la loi lap, khong phai thang do
static_assert(GYRO_CW_CORR_MIN < GYRO_CW_CORR_DEF && GYRO_CW_CORR_DEF < GYRO_CW_CORR_MAX,
              "mac dinh he so cw phai nam trong khoang cho phep");

// ---------- Bai thu van toc `vtest` (ban 1.2.0, hang muc E) ----------
// Muc dich: DO ra V_XE_MAX de go vao `vmax`, thay cho hai so DOAN cu (200 mm/s va 40 % PWM).
// Hai che do dung CUNG mot ma: `vtest air` (ke banh) va `vtest floor` (tren san).
constexpr uint32_t VTEST_AIR_STEP_MS = 3000;    // air: moi buoc giu PWM +-100 % trong 3 s
constexpr uint32_t VTEST_SKIP_MS = 500;         // bo 0,5 s dau moi buoc (dang tang toc) truoc khi do
constexpr uint32_t VTEST_PAUSE_MS = 1000;       // nghi giua 2 buoc, motor TAT, de so lieu lang
constexpr float VTEST_FLOOR_DIST_MM = 800.0f;   // floor: tien 800 mm roi lui 800 mm (ve cho cu)
constexpr float VTEST_FLOOR_TURN_DEG = 360.0f;  // floor: quay tai cho 1 vong moi chieu
constexpr float VTEST_STEP_MAX_MM = 1000.0f;    // HANG RAO: 1 buoc floor khong duoc di qua 1000 mm
constexpr uint32_t VTEST_STEP_MAX_MS = 15000;   // HANG RAO: 1 buoc khong duoc lau hon 15 s
constexpr float VTEST_ESTOP_MAX_MM = 1200.0f;   // HANG RAO buoc 7 (chay toi bia cho ToF dung xe)
constexpr int VTEST_VMAX_MARGIN_PCT = 5;        // de xuat V_XE_MAX = banh cham nhat TRU 5 %
constexpr uint32_t VTEST_CSV_MS = 100;          // $CSV,VT 10 Hz (agv_rec.py ghi duoc)
constexpr float VTEST_T90_FRAC = 0.90f;         // buoc 5: thoi gian dat 90 % V_max
constexpr int VTEST_STILL_TICKS = 10;           // buoc 7: 10 tick (0,2 s) khong co count = xe DUNG YEN
static_assert(VTEST_SKIP_MS < VTEST_AIR_STEP_MS, "bo dau phai ngan hon ca buoc, khong thi khong co mau nao");
static_assert(VTEST_FLOOR_DIST_MM < VTEST_STEP_MAX_MM, "hang rao quang duong phai rong hon buoc thu");
static_assert(VTEST_VMAX_MARGIN_PCT > 0 && VTEST_VMAX_MARGIN_PCT < 50, "le de xuat V_XE_MAX phai trong 0..50 %");

// ---------------------------------------------------------------- ban 1.3.0: GOC NGOC (pitch)
// Hang muc B1. Tinh tu gyro Y + accel X/Z, loc bu - lo o pitch_core.h (test test_pitch).
// GOC NGOC DUONG = MUI XE CHECH LEN.
constexpr float PITCH_ALPHA = 0.98f;        // trong so gyro cua loc bu; tau = a x dt / (1-a) = 0,98 s o dt 20 ms
constexpr float PITCH_WARN_DEG = 3.0f;      // nguong NHAC: `vtest acc` DUNG quet gia toc o day
constexpr float PITCH_HARD_DEG = 8.0f;      // nguong CUNG: cat PWM NGAY (nguoi dung chot 2026-11-28)
constexpr float PITCH_ACC_MIN_G = 0.80f;    // |a| ngoai khoang nay = xoc / va cham -> KHONG tin gia toc ke,
constexpr float PITCH_ACC_MAX_G = 1.20f;    //   chi tich phan gyro tick do
static_assert(PITCH_WARN_DEG < PITCH_HARD_DEG, "nguong nhac phai thap hon nguong cung");
static_assert(PITCH_ALPHA > 0.5f && PITCH_ALPHA < 1.0f, "alpha ngoai khoang nay thi loc bu vo nghia");
static_assert(PITCH_ACC_MIN_G < 1.0f && PITCH_ACC_MAX_G > 1.0f, "khoang tin gia toc ke phai chua 1 g");

// ---------------------------------------------------------------- ban 1.3.0: `acc` / `dec`
// Hang muc B3: gia toc / giam toc dat duoc, sua luc chay + luu NVS ("acc" / "dec"). Lo: accel_core.h.
// Mac dinh = MOVE_ACC_MM_S2 (300) cho CA HAI -> khong doi hanh vi cho den khi nguoi dung go lenh.
constexpr long ACC_MIN_MM_S2 = 50;          // duoi nua thi mot chang 250 mm khong kip tang toc
constexpr long ACC_MAX_MM_S2 = 3000;        // tren nua thi chac chan truot / ngoc (xem data/2026-11-28)
constexpr long DEC_MIN_MM_S2 = 50;
constexpr long DEC_MAX_MM_S2 = 3000;
constexpr long ACC_DEF_MM_S2 = (long)MOVE_ACC_MM_S2;
constexpr long DEC_DEF_MM_S2 = (long)MOVE_ACC_MM_S2;
static_assert(ACC_MIN_MM_S2 <= ACC_DEF_MM_S2 && ACC_DEF_MM_S2 <= ACC_MAX_MM_S2, "mac dinh acc ngoai khoang");
static_assert(DEC_MIN_MM_S2 <= DEC_DEF_MM_S2 && DEC_DEF_MM_S2 <= DEC_MAX_MM_S2, "mac dinh dec ngoai khoang");

// ---------------------------------------------------------------- ban 1.3.0: `vtest acc` / `brake` / `stop`
// Hang muc B2. Quet gia toc tang dan, dung khi goc ngoc >= PITCH_WARN_DEG.
constexpr long VTEST_ACC_START_MM_S2 = 300;   // muc dau = MOVE_ACC_MM_S2 hien tai (da chay duoc)
constexpr long VTEST_ACC_STEP_MM_S2 = 300;    // moi muc tang 300
constexpr long VTEST_ACC_MAX_MM_S2 = 3000;    // = ACC_MAX_MM_S2
constexpr int VTEST_ACC_SWEEP_MAX = 12;       // HANG RAO: khong bao gio quet qua 12 muc
constexpr int VTEST_ACC_MARGIN_PCT = 20;      // de xuat `acc` = muc cuoi con DAT tru 20 % (le rong hon vmax
                                              //   vi ngoc len la mat banh dan, hau qua nang hon chay cham)
constexpr float VTEST_ACC_DIST_MM = 600.0f;   // moi muc tang toc trong toi da 600 mm
// Phanh kieu ABS.
constexpr long VTEST_BRAKE_SLOPE_PCT_S = 150;   // ha PWM 150 %/s (tu +100 ve -50 mat ~1 s)
constexpr long VTEST_BRAKE_RELEASE_PCT = 15;    // thay truot / chui mui -> NHA lai 15 %
constexpr uint32_t VTEST_BRAKE_HOLD_TICKS = 3;  // giu pha nha 3 tick (60 ms)
constexpr long VTEST_BRAKE_MAX_PCT = 60;        // phanh nguoc toi da 60 % (khong dao chieu chay)
constexpr float VTEST_SLIP_DEC_MM_S2 = 5000.0f; // giam toc do duoc > 0,51 g = BANH BI KHOA (xem accel_core.h)
constexpr float VTEST_BRAKE_MAX_MM = 1500.0f;   // HANG RAO quang duong ca buoc phanh
constexpr uint32_t VTEST_STOP_SETTLE_MS = 2000; // sau khi dung yen, cho 2 s roi moi doc moc ToF cuoi
static_assert(VTEST_ACC_START_MM_S2 >= ACC_MIN_MM_S2, "muc quet dau phai trong khoang `acc`");
static_assert(VTEST_ACC_MAX_MM_S2 <= ACC_MAX_MM_S2, "muc quet cuoi phai trong khoang `acc`");
static_assert(VTEST_ACC_MARGIN_PCT > 0 && VTEST_ACC_MARGIN_PCT < 50, "le de xuat `acc` phai trong 0..50 %");
static_assert(VTEST_BRAKE_MAX_PCT > 0 && VTEST_BRAKE_MAX_PCT <= 100, "phanh nguoc toi da phai trong 0..100 %");

// ---------- Bu ToF (TOF_OFFSET_MM) sua duoc luc chay: lenh `tof bu`, luu NVS (ban 1.2.0, hang muc A) ----------
// Mac dinh = TOF_OFFSET_MM cua board (KHONG doi so do trong board_*.h). Khoang chi de chan go nham:
// bu lon hon the thi khong con la hieu chuan cam bien nua.
constexpr int TOF_BU_MIN_MM = -50;
constexpr int TOF_BU_MAX_MM = 50;
static_assert(TOF_BU_MIN_MM < 0 && TOF_BU_MAX_MM > 0, "khoang bu ToF phai chua 0");

// ---------- Hieu chuan VBAT_CAL go tay (lenh `vbat cal <mV>`, luu NVS; FINALFIX muc 2) ----------
constexpr int VBAT_CAL_MV_MIN = 3000;        // chan duoi dien ap nhap tay (pin 1S Li-ion)
constexpr int VBAT_CAL_MV_MAX = 4250;        // chan tren
constexpr int VBAT_CAL_MIN_GAP_MV = 200;     // 2 diem phai cach nhau >= 0,2 V
constexpr int VBAT_CAL_RAW_MAX = 4095;       // ADC 12 bit
static_assert(VBAT_CAL_MV_MAX - VBAT_CAL_MV_MIN > 2 * VBAT_CAL_MIN_GAP_MV, "khoang dien ap cho phep qua hep");

// ---------- Sua pose bang POSE cua Pi / AprilTag (pose_fix_core.h; buoc 8, nguong nguoi dung duyet 2026-11-13) ----------
constexpr float POSE_FIX_RANGE_MM = 100.0f;    // POSE ngoai tuong qua 100 mm -> RANGE (pi_nav cung bo o nguong nay)
constexpr float POSE_FIX_STILL_V_MM_S = 50.0f; // "dung yen": max |v|, |w| trong POSE_FIX_STILL_MS gan nhat duoi nguong
constexpr float POSE_FIX_STILL_W_RAD_S = 0.2f;
constexpr uint32_t POSE_FIX_STILL_MS = 500;    // phu do tre chup -> ESP nhan 0,1 - 0,4 s
constexpr float POSE_FIX_GATE_MM = 150.0f;     // lech <= cong (ca vi tri va goc) -> tron
constexpr float POSE_FIX_GATE_RAD = 0.1745f;   // 10 do
constexpr float POSE_FIX_K_POS = 0.5f;         // he so tron vi tri
constexpr float POSE_FIX_K_TH = 0.2f;          // he so tron huong (gyro 0,4 do / vong tot hon tag 1 sigma 2 do)
constexpr float POSE_FIX_PEND_MM = 50.0f;      // lech lon: 2 POSE lien tiep khop nhau trong nguong nay -> dat thang
constexpr float POSE_FIX_PEND_RAD = 0.0873f;   // 5 do
constexpr int POSE_FIX_JUMP_PAUSE_N = 3;       // dang RUN: so POSE lech lon lien tiep -> PAUSE
static_assert(NOFIX_WAIT_MS_MIN >= POSE_FIX_STILL_MS, "T_cho toi thieu (NOFIX) phai du cho cua so dung yen");

// ---------- Giao thuc / UART ----------
constexpr uint32_t UART_BAUD = 115200;
constexpr int UART_RX_BUF = 512;
// Bo dem TX (ra soat 2026-11-13, T3): khong co thi Serial.write cho FIFO 128 byte -> `info` / `path` / GET,PATH
// (400 - 700 byte) chan vong 20 ms 40 - 60 ms khi dang RUN. 1024 byte = ~90 ms du lieu o 115200.
constexpr int UART_TX_BUF = 1024;
// Xa bo dem RX ngay sau Serial.begin (2026-11-14): luc len nguon chan RX0 noi -> rac trong bo dem lam
// khung dau tien tu Pi bi dinh duoi (xem uart_link.cpp linkInit, protocol.cpp LineReader::feed).
constexpr uint32_t UART_BOOT_FLUSH_MS = 50;
constexpr int PROTO_MAX_LINE = 120;       // gom '$' va '*CS' (khop pi_link/agvlink/protocol.py)
// Ngan sach THAT cho phan giua 2 dau: '$' + body + '*' + 2 hex = PROTO_MAX_LINE. Body dai hon bay nhieu
// -> proto::buildFrame() tra 0 va KHONG GUI GI (loi 2-3 cua ban 1.1.0, 2026-11-28: dong `tof` bo dem va
// `nf del` bien mat khong dau vet). Moi bo dem dung de dung khung PHAI la [PROTO_BODY_MAX + 1] de
// snprintf tu cat cho vua, thay vi de buildFrame bo ca dong.
constexpr int PROTO_BODY_MAX = PROTO_MAX_LINE - 4;
static_assert(PROTO_BODY_MAX > 32, "than khung qua ngan");
constexpr uint16_t PROTO_PING_SEQ_MIN = 60000; // 60000-65535 danh cho $PING cua agv-link
constexpr int PROTO_DEDUPE_N = 8;
#ifndef PROTO_ALLOW_NO_CS
#define PROTO_ALLOW_NO_CS 0               // env test bat = 1 de go tay khong can *CS
#endif

// ---------- Telemetry mac dinh (ms, 0 = tat) ----------
constexpr uint32_t TLM_ODO_MS = 50;
constexpr uint32_t TLM_ENC_MS = 100;
constexpr uint32_t TLM_IMU_MS = 0;
constexpr uint32_t TLM_PWR_MS = 1000;
constexpr uint32_t TLM_SNS_MS = 100;
constexpr uint32_t TLM_STA_MS = 200;
