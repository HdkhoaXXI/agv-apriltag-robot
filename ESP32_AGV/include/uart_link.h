// uart_link.h - doc/ghi UART0 (115200) cho giao thuc. DUY NHAT file uart_link.cpp duoc dung Serial.
// Moi byte gui ra deu la khung $...*CS (PLAN_AGV_NEW.md 3.1-3.2, quy tac du an).
#pragma once
#include <stdint.h>

// Dong khong bat dau bang '$' (lenh go tay cua env test). nullptr -> bo qua.
using LinkRawHandler = void (*)(char* line);

void linkInit();
void linkPoll(LinkRawHandler rawHandler);   // doc het byte dang co, xu ly tung dong (khong chan)
bool linkSendBody(const char* body);        // them '$', '*CS', '\n'
void linkLog(const char* fmt, ...) __attribute__((format(printf, 1, 2)));   // $LOG,<t_ms>,<text>
void linkSendBoot();                        // $BOOT,<t_ms>,<fw>,<board>,<has_mask>,<reset_reason>,<run_mode>
void linkAck(uint16_t seq, const char* cmd, const char* info);   // info = nullptr -> khong co
void linkNak(uint16_t seq, const char* cmd, const char* code);
uint32_t linkFrameErrors();
// Ban 1.1.0: dong $LOG dai hon ngan sach khung -> bi CAT (ky tu cuoi '~') chu KHONG bao gio bi bo.
uint32_t linkLogTrunc();                    // so dong $LOG da bi cat
uint32_t linkSendFail();                    // so khung buildFrame tu choi - PHAI luon 0
void linkClearFrameErrors();                // lenh CLR: xoa dem loi khung + overflow (khong phai reset ESP)
