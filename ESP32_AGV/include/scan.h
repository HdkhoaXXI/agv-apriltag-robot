// scan.h - FIRMWARE QUET TAG (ban 1.9.0, env new_scan, -DSCAN_FW=1). Logic thuan: scan_core.h (test_scan).
// Xe KHOI DONG O IDLE; chi chay khi nhan `$SCAN,seq,START` (hoac go tay `scan start`) VA da co pose dat tay VA link song.
// Duyet cac diem + huong dung cua include/config_scan.h (AGV Map sinh, khong vao git) bang nav / pathfinder san co.
// Khung ESP -> Pi (them, khong doi khung nao dang co):
//   $EVT,<t>,SCAN_CFG,<ma_quet>,<so_diem>,<so_vong>      moi SCAN_CFG_PERIOD_MS (5 s), ke ca luc IDLE
//   $EVT,<t>,SCAN_START | SCAN_PAUSE,<ly_do> | SCAN_GO | SCAN_STOP | SCAN_ABORT,<ly_do> | SCAN_DONE
//   $EVT,<t>,SCAN_DUNG,<vong>,<diem>,<huong_deg>          xe da dung yen o diem / huong do (bat dau do tag)
//   $EVT,<t>,SCAN_DI                                      het thoi gian dung
//   $EVT,<t>,SCAN_SKIP,<vong>,<diem>,<huong_deg>,<ly_do>  bo huong (NAK TURN) hoac ca diem (GOTO hong, huong = 0)
// Chi co khi SCAN_FW. new_release KHONG bien dich file nay (scan.cpp bao trong #if SCAN_FW).
#pragma once
#include "config.h"
#if SCAN_FW
#include "protocol.h"

void scanInit();
void scanTick(uint32_t nowMs);                    // goi moi vong loop(), SAU tick()
bool scanActive();                                // dang quet hoac dang PAUSE giua chung
bool scanFrame(const proto::Frame& f, uint16_t seq);   // $SCAN,seq,START|PAUSE|GO|STOP
const char* scanCmdGo();                          // frame GO / `go` khi dang quet: nullptr = ok, nguoc lai ma NAK
const char* scanCmdPause();
bool scanRawHook(const char* cmd, const char* a1, const char* a2);   // go tay: `scan ...` + chan lenh khi dang quet
#endif
