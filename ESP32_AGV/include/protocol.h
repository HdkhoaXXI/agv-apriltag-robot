// protocol.h - loi giao thuc UART (PLAN_AGV_NEW.md muc 3.2-3.3). THUAN C++ (khong Arduino) -> test tren PC.
// Khung: $<LENH>,<f1>,...*<CS>\n ; CS = XOR moi byte giua '$' va '*', 2 hex (gui in hoa, nhan ca thuong).
// Khop pi_link/agvlink/protocol.py. Doc/ghi UART nam o uart_link.cpp, xu ly lenh o commands.cpp.
#pragma once
#include <stddef.h>
#include <stdint.h>
#include "config.h"

namespace proto {

constexpr int MAX_FIELDS = 12;    // so truong sau ten lenh (gom seq)

enum class Status : uint8_t {
    OK,
    NOT_FRAME,   // khong bat dau bang '$' (ROM bootloader, lenh go tay env test)
    TOO_LONG,    // > PROTO_MAX_LINE
    BAD_FMT,     // thieu/sai '*CS', ky tu la, qua nhieu truong
    BAD_CS,      // sai checksum (Frame van duoc tach de tra NAK CS neu doc duoc seq)
};

struct Frame {
    const char* cmd = nullptr;            // tro vao bo dem dong (da tach)
    const char* field[MAX_FIELDS] = {};   // truong sau ten lenh; lenh Pi->ESP: field[0] = seq
    int nfield = 0;
    bool hasCs = false;
};

uint8_t checksum(const char* s, size_t n);

// Phan tich 1 dong (khong gom '\n'; '\r' cuoi duoc bo). SUA bo dem `line` tai cho.
Status parseLine(char* line, size_t len, Frame& out, bool allowNoCs);

// Ghep khung "$<body>*CS\n" vao out. Tra ve so byte (khong gom '\0'), 0 neu khong du cho / body sai.
size_t buildFrame(char* out, size_t cap, const char* body);

// Doc so. Truong rong hoac co ky tu thua -> false.
bool toLong(const char* s, long lo, long hi, long& v);
bool toFloat(const char* s, float& v);

// Gom byte UART thanh dong.
class LineReader {
public:
    enum class Event : uint8_t { NONE, LINE, OVERFLOW };
    // Nap 1 byte. LINE -> line()/length() hop le toi lan feed ke tiep. OVERFLOW -> dong qua dai da bi bo.
    // '$' bat dau dong moi (bo phan rac dang gom dang do) - sua 2026-11-14, xem protocol.cpp.
    Event feed(char c);
    char* line() { return buf_; }
    size_t length() const { return len_; }
    uint32_t overflows() const { return overflows_; }
    void clearOverflows() { overflows_ = 0; }   // lenh CLR
private:
    char buf_[PROTO_MAX_LINE + 2] = {};
    size_t len_ = 0;
    bool discarding_ = false;
    bool ready_ = false;
    uint32_t overflows_ = 0;
};

// Ma NAK (PLAN 3.3)
enum class Nak : uint8_t { NONE, CS, FMT, UNK, RANGE, STATE, FULL, NOPATH, FAULT, NOHW, BUMP, BATT, NOLOC, WALL, TOF };
const char* nakName(Nak n);

// Bang lenh Pi -> ESP32. types: 1 ky tu / truong sau seq: 'i' so nguyen, 'f' so thuc, 'w' tu (chu/so).
// argMask: bit n = 1 neu cho phep n truong sau seq (vd PLAN: 0 hoac 2).
struct CmdSpec {
    const char* name;
    const char* types;
    uint16_t argMask;
};
const CmdSpec* findCmd(const char* name);

// Kiem tra dang lenh: ten, seq (0..65535), so truong, kieu tung truong. Pham vi gia tri (RANGE)
// va trang thai (STATE) do commands.cpp kiem tra.
Nak checkCommand(const Frame& f, uint16_t& seq, const CmdSpec*& spec);

// Lay seq tu khung (de tra NAK CS / FMT khi con doc duoc). false neu khong co / sai.
bool frameSeq(const Frame& f, uint16_t& seq);

// Chong lap: nho PROTO_DEDUPE_N cap (seq, lenh) gan nhat ngoai dai PING. STOP / PAUSE KHONG chong lap (luon thuc hien).
class Dedupe {
public:
    // true neu (seq, cmd) da gap -> ACK lai, khong thuc hien lan 2. false -> ghi nho va thuc hien.
    bool seenOrRemember(uint16_t seq, const char* cmd);
    void clear();
private:
    struct Entry { uint16_t seq; char cmd[8]; bool used; };
    Entry e_[PROTO_DEDUPE_N] = {};
    int next_ = 0;
};

}  // namespace proto
