// test_protocol - loi giao thuc (PLAN_AGV_NEW.md 3.2-3.3, 4.5).
// Vector khung sinh bang pi_link/agvlink/protocol.py build() (2026-11-11) -> ESP va Pi tinh checksum nhu nhau.
#include <unity.h>
#include <cstring>
#include <string>
#include "protocol.h"

using namespace proto;

void setUp() {}
void tearDown() {}

// Ket qua `python3 -c "from agvlink.protocol import build; print(build(...))"`
static const char* PY_FRAMES[][2] = {
    {"PING,1", "$PING,1*0D\n"},
    {"PING,65535", "$PING,65535*0C\n"},
    {"VEL,12,150,0", "$VEL,12,150,0*74\n"},
    {"VEL,13,-150,-785", "$VEL,13,-150,-785*7F\n"},
    {"WP,7,500,-250", "$WP,7,500,-250*33\n"},
    {"PLAN,9", "$PLAN,9*06\n"},
    {"PLAN,10,-125,375", "$PLAN,10,-125,375*14\n"},
    {"PID,11,W,0.300,1.000,0", "$PID,11,W,0.300,1.000,0*14\n"},
    {"POSE,14,-1499,1499,-3141", "$POSE,14,-1499,1499,-3141*0B\n"},
    {"ACK,12,VEL", "$ACK,12,VEL*15\n"},
    {"NAK,5,WP,RANGE", "$NAK,5,WP,RANGE*05\n"},
    {"PWR,123456,,,", "$PWR,123456,,,*52\n"},
    {"ODO,123456,512,-37,1571,150,0", "$ODO,123456,512,-37,1571,150,0*5A\n"},
    {"LOG,42,i2c 0x68 ok", "$LOG,42,i2c 0x68 ok*38\n"},
};

static Status parse(const char* text, Frame& f, bool allowNoCs = false) {
    static char buf[256];
    strncpy(buf, text, sizeof(buf) - 1);
    buf[sizeof(buf) - 1] = '\0';
    size_t n = strlen(buf);
    if (n && buf[n - 1] == '\n') buf[--n] = '\0';
    return parseLine(buf, n, f, allowNoCs);
}

static void test_build_matches_python() {
    char out[160];
    for (auto& v : PY_FRAMES) {
        size_t n = buildFrame(out, sizeof(out), v[0]);
        TEST_ASSERT_EQUAL_UINT(strlen(v[1]), n);
        TEST_ASSERT_EQUAL_STRING(v[1], out);
    }
}

static void test_parse_python_frames() {
    for (auto& v : PY_FRAMES) {
        Frame f;
        TEST_ASSERT_TRUE(parse(v[1], f) == Status::OK);
        TEST_ASSERT_TRUE(f.hasCs);
        // ghep lai body tu cmd + field phai bang body goc
        std::string body = f.cmd;
        for (int k = 0; k < f.nfield; k++) { body += ","; body += f.field[k]; }
        TEST_ASSERT_EQUAL_STRING(v[0], body.c_str());
    }
    Frame f;
    TEST_ASSERT_TRUE(parse("$PWR,123456,,,*52", f) == Status::OK);   // truong rong
    TEST_ASSERT_EQUAL_INT(4, f.nfield);
    TEST_ASSERT_EQUAL_STRING("", f.field[3]);
}

static void test_parse_errors() {
    Frame f;
    TEST_ASSERT_TRUE(parse("$PING,1*0d", f) == Status::OK);            // hex thuong: chap nhan (nhu Python)
    TEST_ASSERT_TRUE(parse("$PING,1*0D\r", f) == Status::OK);          // \r\n
    TEST_ASSERT_TRUE(parse("$PING,1*0E", f) == Status::BAD_CS);
    TEST_ASSERT_EQUAL_STRING("PING", f.cmd);                           // van tach duoc -> NAK CS
    uint16_t seq = 0;
    TEST_ASSERT_TRUE(frameSeq(f, seq));
    TEST_ASSERT_EQUAL_UINT16(1, seq);
    TEST_ASSERT_TRUE(parse("$PING,1", f) == Status::BAD_FMT);          // thieu *CS
    TEST_ASSERT_TRUE(parse("$PING,1", f, true) == Status::OK);         // env test cho phep
    TEST_ASSERT_FALSE(f.hasCs);
    TEST_ASSERT_TRUE(parse("$PING,1*0", f) == Status::BAD_FMT);        // 1 chu so hex
    TEST_ASSERT_TRUE(parse("$PING,1*0DX", f) == Status::BAD_FMT);
    TEST_ASSERT_TRUE(parse("$PING,1*G0", f) == Status::BAD_FMT);
    TEST_ASSERT_TRUE(parse("$*00", f) == Status::BAD_FMT);             // ten lenh rong
    TEST_ASSERT_TRUE(parse("$PI\tNG,1*00", f) == Status::BAD_FMT);     // ky tu la
    TEST_ASSERT_TRUE(parse("rst:0x1 (POWERON_RESET)", f) == Status::NOT_FRAME);
    TEST_ASSERT_TRUE(parse("scan", f) == Status::NOT_FRAME);
    TEST_ASSERT_TRUE(parse("", f) == Status::NOT_FRAME);
    TEST_ASSERT_TRUE(parse("$A,1,2,3,4,5,6,7,8,9,10,11,12,13*00", f) == Status::BAD_FMT);   // qua nhieu truong
}

static void test_max_length() {
    // dung 120 byte (gom '$' va '*CS') -> OK; 121 -> TOO_LONG (khop MAX_FRAME = 120 cua Python)
    std::string body = "LOG,1,";
    while (body.size() < 120 - 4) body += "x";
    char out[200];
    TEST_ASSERT_EQUAL_UINT(121, buildFrame(out, sizeof(out), body.c_str()));   // 120 + '\n'
    Frame f;
    TEST_ASSERT_TRUE(parse(out, f) == Status::OK);
    body += "x";
    TEST_ASSERT_EQUAL_UINT(0, buildFrame(out, sizeof(out), body.c_str()));     // khong ghep khung > 120
    std::string line = "$" + body + "*00";
    TEST_ASSERT_TRUE(parse(line.c_str(), f) == Status::TOO_LONG);
    TEST_ASSERT_EQUAL_UINT(0, buildFrame(out, sizeof(out), "LOG,1,a*b"));      // '*' trong body
    TEST_ASSERT_EQUAL_UINT(0, buildFrame(out, 8, "PING,1"));                   // khong du cho
}

static Nak check(const char* text, uint16_t& seq) {
    Frame f;
    Status st = parse(text, f, true);
    TEST_ASSERT_TRUE(st == Status::OK);
    const CmdSpec* spec = nullptr;
    return checkCommand(f, seq, spec);
}

static void test_command_table() {
    uint16_t s = 0;
    TEST_ASSERT_TRUE(check("$PING,1", s) == Nak::NONE);
    TEST_ASSERT_EQUAL_UINT16(1, s);
    TEST_ASSERT_TRUE(check("$PING,60001", s) == Nak::NONE);
    TEST_ASSERT_TRUE(check("$FOO,1", s) == Nak::UNK);
    TEST_ASSERT_TRUE(check("$ping,1", s) == Nak::UNK);                 // ten phan biet hoa/thuong
    TEST_ASSERT_TRUE(check("$PING", s) == Nak::FMT);                   // thieu seq
    TEST_ASSERT_TRUE(check("$PING,65536", s) == Nak::FMT);
    TEST_ASSERT_TRUE(check("$PING,-1", s) == Nak::FMT);
    TEST_ASSERT_TRUE(check("$PING,1,2", s) == Nak::FMT);               // thua truong
    TEST_ASSERT_TRUE(check("$VEL,2,150,-300", s) == Nak::NONE);
    TEST_ASSERT_TRUE(check("$VEL,2,150", s) == Nak::FMT);
    TEST_ASSERT_TRUE(check("$VEL,2,1.5,0", s) == Nak::FMT);            // VEL: so nguyen mm/s, mrad/s
    TEST_ASSERT_TRUE(check("$VEL,2,,0", s) == Nak::FMT);               // truong rong
    TEST_ASSERT_TRUE(check("$WHL,3,12.5,-30", s) == Nak::NONE);        // WHL: so thuc RPM
    TEST_ASSERT_TRUE(check("$PWM,3,30,-30.5", s) == Nak::NONE);
    TEST_ASSERT_TRUE(check("$PLAN,4", s) == Nak::NONE);                // diem dau tuy chon
    TEST_ASSERT_TRUE(check("$PLAN,4,-125,375", s) == Nak::NONE);
    TEST_ASSERT_TRUE(check("$PLAN,4,-125", s) == Nak::FMT);
    TEST_ASSERT_TRUE(check("$PLAN,4,1,2,3", s) == Nak::FMT);
    TEST_ASSERT_TRUE(check("$PID,5,W,0.3,1.0,0", s) == Nak::NONE);
    TEST_ASSERT_TRUE(check("$PID,5,w,0.3,1.0,0", s) == Nak::FMT);      // tu phai in hoa
    TEST_ASSERT_TRUE(check("$PID,5,W,abc,1.0,0", s) == Nak::FMT);
    TEST_ASSERT_TRUE(check("$POSE,6,-1499,1499,-3141", s) == Nak::NONE);
    TEST_ASSERT_TRUE(check("$CAL,7,GYRO", s) == Nak::NONE);
    TEST_ASSERT_TRUE(check("$TLM,8,ENC,20", s) == Nak::NONE);
    TEST_ASSERT_TRUE(check("$GET,9,PATH", s) == Nak::NONE);
    TEST_ASSERT_TRUE(check("$PIOFF,10,5,CONFIRM", s) == Nak::NONE);    // dang dung; NOHW do commands.cpp
    const char* noArgs[] = {"STOP", "CLR", "MAPCLR", "PATHCLR", "GO", "PAUSE"};
    for (const char* c : noArgs) {
        std::string t = std::string("$") + c + ",11";
        TEST_ASSERT_TRUE(check(t.c_str(), s) == Nak::NONE);
        t += ",1";
        TEST_ASSERT_TRUE(check(t.c_str(), s) == Nak::FMT);
    }
    TEST_ASSERT_EQUAL_STRING("NOPATH", nakName(Nak::NOPATH));
    TEST_ASSERT_EQUAL_STRING("NOHW", nakName(Nak::NOHW));
}

static void test_dedupe() {
    Dedupe d;
    TEST_ASSERT_FALSE(d.seenOrRemember(5, "WP"));
    TEST_ASSERT_TRUE(d.seenOrRemember(5, "WP"));        // lap -> ACK lai, khong thuc hien
    TEST_ASSERT_FALSE(d.seenOrRemember(5, "GO"));       // cung seq khac lenh -> khong lap
    TEST_ASSERT_FALSE(d.seenOrRemember(1, "PING"));
    TEST_ASSERT_FALSE(d.seenOrRemember(1, "PING"));     // PING khong chong lap
    TEST_ASSERT_FALSE(d.seenOrRemember(60000, "STOP"));
    TEST_ASSERT_FALSE(d.seenOrRemember(60000, "STOP")); // dai PING cua agv-link
    for (uint16_t k = 100; k < 100 + PROTO_DEDUPE_N; k++) TEST_ASSERT_FALSE(d.seenOrRemember(k, "VEL"));
    TEST_ASSERT_FALSE(d.seenOrRemember(5, "WP"));       // da bi day ra sau 8 muc
    d.clear();
    TEST_ASSERT_FALSE(d.seenOrRemember(5, "WP"));
    // Lenh dung xe khong bao gio bi coi la lap (ra soat 2026-11-13, C1); khong chiem cho trong bang
    for (int k = 0; k < 3; k++) TEST_ASSERT_FALSE(d.seenOrRemember(0, "STOP"));
    for (int k = 0; k < 3; k++) TEST_ASSERT_FALSE(d.seenOrRemember(7, "PAUSE"));
    TEST_ASSERT_TRUE(d.seenOrRemember(5, "WP"));
    TEST_ASSERT_FALSE(d.seenOrRemember(0, "GOTO"));
    TEST_ASSERT_TRUE(d.seenOrRemember(0, "GOTO"));      // GOTO van chong lap (gui lai cung seq khong lap duong lan 2)
}

static void test_line_reader() {
    LineReader r;
    const char* in = "rst:0x1\r\n$PING,1*0D\r\n";
    int lines = 0;
    std::string got[4];
    for (const char* p = in; *p; p++) {
        if (r.feed(*p) == LineReader::Event::LINE) got[lines++] = std::string(r.line(), r.length());
    }
    TEST_ASSERT_EQUAL_INT(2, lines);
    TEST_ASSERT_EQUAL_STRING("rst:0x1\r", got[0].c_str());
    TEST_ASSERT_EQUAL_STRING("$PING,1*0D\r", got[1].c_str());

    // dong qua dai bi bo, dong sau van nhan dung
    int overflow = 0;
    lines = 0;
    for (int k = 0; k < 300; k++) if (r.feed('A') == LineReader::Event::OVERFLOW) overflow++;
    TEST_ASSERT_EQUAL_INT(1, overflow);
    TEST_ASSERT_TRUE(r.feed('\n') == LineReader::Event::NONE);
    for (const char* p = "$PING,2*0E\n"; *p; p++) {
        if (r.feed(*p) == LineReader::Event::LINE) got[lines++] = std::string(r.line(), r.length());
    }
    TEST_ASSERT_EQUAL_INT(1, lines);
    TEST_ASSERT_EQUAL_STRING("$PING,2*0E", got[0].c_str());
    TEST_ASSERT_EQUAL_UINT32(1, r.overflows());
    r.clearOverflows();
    TEST_ASSERT_EQUAL_UINT32(0, r.overflows());
}

// E1 (2026-11-14): rac khong co '\n' dinh TRUOC khung -> '$' bat dau lai dong, khung van hop le.
static void test_line_reader_garbage_prefix() {
    LineReader r;
    std::string got;
    int lines = 0;
    const char* in = "\xff\xfe\x80 rac rac$PING,1*0D\n";
    for (const char* p = in; *p; p++) {
        if (r.feed(*p) == LineReader::Event::LINE) { got = std::string(r.line(), r.length()); lines++; }
    }
    TEST_ASSERT_EQUAL_INT(1, lines);
    TEST_ASSERT_EQUAL_STRING("$PING,1*0D", got.c_str());
    Frame f;
    char buf[64];
    strcpy(buf, got.c_str());
    TEST_ASSERT_TRUE(parseLine(buf, strlen(buf), f, false) == Status::OK);

    // rac dai hon mot dong (gay OVERFLOW) roi moi den '$': khung sau do van nhan duoc
    LineReader r2;
    lines = 0;
    for (int k = 0; k < 300; k++) r2.feed('A');
    for (const char* p = "$PING,2*0E\n"; *p; p++) {
        if (r2.feed(*p) == LineReader::Event::LINE) { got = std::string(r2.line(), r2.length()); lines++; }
    }
    TEST_ASSERT_EQUAL_INT(1, lines);
    TEST_ASSERT_EQUAL_STRING("$PING,2*0E", got.c_str());

    // checksum VAN duoc kiem tra: rac dinh dau + checksum sai -> BAD_CS (khong phai OK)
    strcpy(buf, "$PING,1*00");
    TEST_ASSERT_TRUE(parseLine(buf, strlen(buf), f, false) == Status::BAD_CS);
}

static void test_numbers() {
    long v;
    float f;
    TEST_ASSERT_TRUE(toLong("-1500", -1500, 1499, v));
    TEST_ASSERT_EQUAL_INT32(-1500, v);
    TEST_ASSERT_FALSE(toLong("1500", -1500, 1499, v));
    TEST_ASSERT_FALSE(toLong("12a", -100, 100, v));
    TEST_ASSERT_FALSE(toLong("", -100, 100, v));
    TEST_ASSERT_TRUE(toFloat("0.300", f));
    TEST_ASSERT_FLOAT_WITHIN(1e-6f, 0.3f, f);
    TEST_ASSERT_FALSE(toFloat("nan", f));
    TEST_ASSERT_FALSE(toFloat("1.0.0", f));
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_build_matches_python);
    RUN_TEST(test_parse_python_frames);
    RUN_TEST(test_parse_errors);
    RUN_TEST(test_max_length);
    RUN_TEST(test_command_table);
    RUN_TEST(test_dedupe);
    RUN_TEST(test_line_reader);
    RUN_TEST(test_line_reader_garbage_prefix);
    RUN_TEST(test_numbers);
    return UNITY_END();
}
