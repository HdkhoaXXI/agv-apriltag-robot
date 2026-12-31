// protocol.cpp - loi giao thuc (PLAN_AGV_NEW.md muc 3.2-3.3). Thuan C++, bien dich ca trong env native.
#include "protocol.h"
#include <errno.h>
#include <stdlib.h>
#include <string.h>

namespace proto {

uint8_t checksum(const char* s, size_t n) {
    uint8_t cs = 0;
    for (size_t i = 0; i < n; i++) cs ^= (uint8_t)s[i];
    return cs;
}

static int hexVal(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    return -1;
}

static bool splitBody(char* body, Frame& out) {
    out.cmd = body;
    out.nfield = 0;
    for (char* p = body; *p; p++) {
        if (*p == ',') {
            *p = '\0';
            if (out.nfield >= MAX_FIELDS) return false;
            out.field[out.nfield++] = p + 1;
        }
    }
    return true;
}

Status parseLine(char* line, size_t len, Frame& out, bool allowNoCs) {
    out = Frame();
    if (len > 0 && line[len - 1] == '\r') line[--len] = '\0';
    if (len == 0 || line[0] != '$') return Status::NOT_FRAME;
    if (len > (size_t)PROTO_MAX_LINE) return Status::TOO_LONG;

    // '*' cuoi cung
    size_t star = len;
    for (size_t k = len; k-- > 1;) {
        if (line[k] == '*') { star = k; break; }
    }
    size_t bodyEnd;
    int csWant = -1;
    if (star < len) {
        if (len - star != 3) return Status::BAD_FMT;
        int hi = hexVal(line[star + 1]), lo = hexVal(line[star + 2]);
        if (hi < 0 || lo < 0) return Status::BAD_FMT;
        csWant = hi * 16 + lo;
        bodyEnd = star;
        out.hasCs = true;
    } else {
        if (!allowNoCs) return Status::BAD_FMT;
        bodyEnd = len;
    }
    for (size_t k = 1; k < bodyEnd; k++) {
        char c = line[k];
        if (c < 32 || c > 126 || c == '$' || c == '*') return Status::BAD_FMT;
    }
    bool csOk = (csWant < 0) || (checksum(line + 1, bodyEnd - 1) == (uint8_t)csWant);
    line[bodyEnd] = '\0';
    if (!splitBody(line + 1, out)) return Status::BAD_FMT;
    if (out.cmd[0] == '\0') return Status::BAD_FMT;
    return csOk ? Status::OK : Status::BAD_CS;
}

size_t buildFrame(char* out, size_t cap, const char* body) {
    size_t n = strlen(body);
    size_t total = n + 5;   // '$' + body + '*' + 2 hex + '\n'
    if (total + 1 > cap || total - 1 > (size_t)PROTO_MAX_LINE) return 0;
    for (size_t k = 0; k < n; k++) {
        char c = body[k];
        if (c < 32 || c > 126 || c == '$' || c == '*') return 0;
    }
    static const char HEX[] = "0123456789ABCDEF";
    uint8_t cs = checksum(body, n);
    out[0] = '$';
    memcpy(out + 1, body, n);
    out[n + 1] = '*';
    out[n + 2] = HEX[cs >> 4];
    out[n + 3] = HEX[cs & 0x0F];
    out[n + 4] = '\n';
    out[n + 5] = '\0';
    return total;
}

bool toLong(const char* s, long lo, long hi, long& v) {
    if (!s || !*s) return false;
    char* end = nullptr;
    errno = 0;
    long x = strtol(s, &end, 10);
    if (errno != 0 || *end != '\0' || x < lo || x > hi) return false;
    v = x;
    return true;
}

bool toFloat(const char* s, float& v) {
    if (!s || !*s) return false;
    char* end = nullptr;
    errno = 0;
    float x = strtof(s, &end);
    if (errno != 0 || *end != '\0' || x != x) return false;   // x != x: NaN
    v = x;
    return true;
}

LineReader::Event LineReader::feed(char c) {
    if (ready_) { len_ = 0; ready_ = false; }
    if (c == '\n') {
        if (discarding_) { discarding_ = false; len_ = 0; return Event::NONE; }
        buf_[len_] = '\0';
        ready_ = true;
        return Event::LINE;
    }
    // E1 (2026-11-14): moi khung bat dau tu '$' GAN NHAT. Luc khoi dong nguoi, bo dem RX con rac
    // (khong co '\n') -> khung $PING dinh duoi duoi rac se thanh khung sai va ESP khong ACK ->
    // agv-link khong bao gio len PROTO. Checksum van kiem tra nhu truoc, chi doi diem bat dau dong.
    if (c == '$') {
        discarding_ = false;
        len_ = 0;
        buf_[len_++] = c;
        return Event::NONE;
    }
    if (discarding_) return Event::NONE;
    if (len_ >= (size_t)PROTO_MAX_LINE + 1) {   // cho phep 1 byte '\r' vuot 120
        discarding_ = true;
        len_ = 0;
        overflows_++;
        return Event::OVERFLOW;
    }
    buf_[len_++] = c;
    return Event::NONE;
}

const char* nakName(Nak n) {
    switch (n) {
        case Nak::NONE:   return "NONE";
        case Nak::CS:     return "CS";
        case Nak::FMT:    return "FMT";
        case Nak::UNK:    return "UNK";
        case Nak::RANGE:  return "RANGE";
        case Nak::STATE:  return "STATE";
        case Nak::FULL:   return "FULL";
        case Nak::NOPATH: return "NOPATH";
        case Nak::FAULT:  return "FAULT";
        case Nak::NOHW:   return "NOHW";
        case Nak::BUMP:   return "BUMP";
        case Nak::BATT:   return "BATT";
        case Nak::NOLOC:  return "NOLOC";
        case Nak::WALL:   return "WALL";
        case Nak::TOF:    return "TOF";
    }
    return "?";
}

// Bang lenh PLAN 3.3 (so truong tinh SAU seq)
static constexpr uint16_t A(int n) { return (uint16_t)(1u << n); }
static const CmdSpec CMDS[] = {
    {"PING",    "",     A(0)},
    {"STOP",    "",     A(0)},
    {"CLR",     "",     A(0)},
    {"MAPCLR",  "",     A(0)},
    {"OBS",     "ii",   A(2)},
    {"PATHCLR", "",     A(0)},
    {"WP",      "ii",   A(2)},
    {"PLAN",    "ii",   (uint16_t)(A(0) | A(2))},   // diem dau tuy chon
    {"GO",      "",     A(0)},
    {"PAUSE",   "",     A(0)},
    {"SPD",     "ii",   A(2)},
    {"VEL",     "ii",   A(2)},
    {"WHL",     "ff",   A(2)},
    {"PWM",     "ff",   A(2)},
    {"PID",     "wfff", A(4)},
    {"POSE",    "iii",  A(3)},
    {"GOTO",    "ii",   A(2)},              // x_mm, y_mm (ban 5.13)
    {"TURN",    "iw",   (uint16_t)(A(1) | A(2))},   // goc tuong doi mrad, + = nguoc chieu kim dong ho (1.5.0) [, TAY (1.8.4-xoay)]
    {"EXIT",    "",     A(0)},              // tien thang ra khoi vung sat bien (ban 1.8.3-bien)
    {"JOG",     "wi",   A(2)},              // F | B | L | R | 0 (tha), ma lan giu (ban 1.8.6-giu)
    {"CAL",     "w",    A(1)},
    {"TLM",     "wi",   A(2)},
    {"GET",     "w",    A(1)},
    {"BEEP",    "i",    A(1)},
    {"PIOFF",   "iw",   A(2)},
#if SCAN_FW
    {"SCAN",    "w",    A(1)},              // START | PAUSE | GO | STOP (firmware quet tag 1.9.0)
#endif
};

const CmdSpec* findCmd(const char* name) {
    for (const CmdSpec& c : CMDS) {
        if (strcmp(c.name, name) == 0) return &c;
    }
    return nullptr;
}

bool frameSeq(const Frame& f, uint16_t& seq) {
    long v;
    if (f.nfield < 1 || !toLong(f.field[0], 0, 65535, v)) return false;
    seq = (uint16_t)v;
    return true;
}

static bool isWord(const char* s) {
    if (!*s) return false;
    for (; *s; s++) {
        char c = *s;
        if (!((c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_')) return false;
    }
    return true;
}

Nak checkCommand(const Frame& f, uint16_t& seq, const CmdSpec*& spec) {
    spec = findCmd(f.cmd);
    if (!spec) return Nak::UNK;
    if (!frameSeq(f, seq)) return Nak::FMT;
    int nargs = f.nfield - 1;
    if (nargs < 0 || nargs > 15 || !(spec->argMask & (1u << nargs))) return Nak::FMT;
    for (int k = 0; k < nargs; k++) {
        const char* s = f.field[k + 1];
        char t = spec->types[k];
        long lv; float fv;
        if (t == 'i' && !toLong(s, -2147483647L, 2147483647L, lv)) return Nak::FMT;
        if (t == 'f' && !toFloat(s, fv)) return Nak::FMT;
        if (t == 'w' && !isWord(s)) return Nak::FMT;
    }
    return Nak::NONE;
}

bool Dedupe::seenOrRemember(uint16_t seq, const char* cmd) {
    if (seq >= PROTO_PING_SEQ_MIN || strcmp(cmd, "PING") == 0) return false;   // PING khong chong lap
    // Lenh DUNG xe luon duoc thuc hien, ke ca khi trung seq (ra soat 2026-11-13, C1): script gui `$STOP,0` 2 lan
    // khong duoc bi bo lan 2. Hai lenh nay lap lai khong gay hai (STOP -> IDLE; PAUSE khi khong RUN -> NAK STATE).
    if (strcmp(cmd, "STOP") == 0 || strcmp(cmd, "PAUSE") == 0) return false;
    for (const Entry& e : e_) {
        if (e.used && e.seq == seq && strncmp(e.cmd, cmd, sizeof(e.cmd)) == 0) return true;
    }
    Entry& e = e_[next_];
    e.used = true;
    e.seq = seq;
    strncpy(e.cmd, cmd, sizeof(e.cmd) - 1);
    e.cmd[sizeof(e.cmd) - 1] = '\0';
    next_ = (next_ + 1) % PROTO_DEDUPE_N;
    return false;
}

void Dedupe::clear() {
    for (Entry& e : e_) e.used = false;
    next_ = 0;
}

}  // namespace proto
