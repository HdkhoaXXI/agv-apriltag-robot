// test_logfit - CHAN HOI QUY cho loi 2-3 cua ban 1.1.0 (bao 2026-11-28 tren ban 1.0.0 f873200):
// dong $LOG dai hon ngan sach khung bi proto::buildFrame() BO HAN, khong gui gi, khong dau vet
// (`nf del 5 1` im lang; `tof info` mat dong bo dem).
//
// Luat ma bai test nay giu: VOI MOI t_ms (0 .. 2^32-1) VA MOI do dai text (0 .. 400), than khung dung
// theo dung cach cua linkLog() PHAI tao duoc mot khung hop le <= PROTO_MAX_LINE. Bi cat thi phai THAY
// DUOC (ky tu cuoi '~'), khong bao gio bi bo.
#define BOARD_NEW 1
#include <string.h>
#include <unity.h>

#include "config.h"
#include "log_core.h"
#include "protocol.h"

void setUp() {}
void tearDown() {}

// Dung than khung dung nhu linkLog(): dau dong + text bi cat theo ngan sach + danh dau + lam sach.
// Tra ve true neu da bi cat. (linkLog dung vsnprintf; o day text da co san nen dung snprintf.)
static bool buildLogBody(char* body, size_t cap, unsigned long tMs, const char* text, bool sanitize = true) {
    int hn = logHeader(body, cap, tMs);
    TEST_ASSERT_TRUE(hn > 0);
    int budget = logBudget(cap, hn);
    int want = snprintf(body + hn, (size_t)budget + 1, "%s", text);
    if (sanitize) logSanitize(body + hn);
    return logMarkTrunc(body, hn, budget, want);
}

static const unsigned long T_CASES[] = {0UL, 1UL, 9UL, 10UL, 999UL, 1000UL, 65535UL, 311455UL,
                                        297675UL, 999999UL, 1000000UL, 4294967295UL};
static const int T_N = (int)(sizeof(T_CASES) / sizeof(T_CASES[0]));

// ---------------------------------------------------------------- luat chinh
// MOI to hop (t_ms, do dai text) deu phai ra khung hop le.
static void test_moi_do_dai_deu_gui_duoc() {
    char text[401], body[PROTO_BODY_MAX + 1], out[PROTO_MAX_LINE + 4];
    for (int ti = 0; ti < T_N; ti++) {
        for (int len = 0; len <= 400; len++) {
            memset(text, 'x', (size_t)len);
            text[len] = '\0';
            buildLogBody(body, sizeof(body), T_CASES[ti], text);
            size_t n = proto::buildFrame(out, sizeof(out), body);
            TEST_ASSERT_TRUE_MESSAGE(n != 0, "buildFrame tu choi -> dong se bi BO HAN (loi 2-3)");
            TEST_ASSERT_TRUE(n - 1 <= (size_t)PROTO_MAX_LINE);   // n gom ca '\n'
        }
    }
}

// Khung dung ra phai doc lai duoc, va truong text giu dung phan dau.
static void test_khung_doc_lai_duoc() {
    char body[PROTO_BODY_MAX + 1], out[PROTO_MAX_LINE + 4];
    buildLogBody(body, sizeof(body), 311455UL, "nf del: khong bot duoc (5;1)");
    size_t n = proto::buildFrame(out, sizeof(out), body);
    TEST_ASSERT_TRUE(n != 0);
    out[n - 1] = '\0';                     // bo '\n'
    proto::Frame f;
    TEST_ASSERT_EQUAL(proto::Status::OK, proto::parseLine(out, strlen(out), f, false));
    TEST_ASSERT_EQUAL_STRING("LOG", f.cmd);
    TEST_ASSERT_EQUAL_STRING("311455", f.field[0]);
}

// ---------------------------------------------------------------- dau cat
static void test_bi_cat_thi_co_dau_nga_va_bao() {
    char text[301], body[PROTO_BODY_MAX + 1];
    memset(text, 'x', 300);
    text[300] = '\0';
    TEST_ASSERT_TRUE(buildLogBody(body, sizeof(body), 311455UL, text));   // chac chan bi cat
    TEST_ASSERT_EQUAL_INT(PROTO_BODY_MAX, (int)strlen(body));
    TEST_ASSERT_EQUAL_CHAR('~', body[strlen(body) - 1]);
}

// Vua du thi KHONG bao cat va KHONG co dau '~' (khong duoc bao dong gia).
static void test_vua_du_thi_khong_bao_cat() {
    char text[200], body[PROTO_BODY_MAX + 1];
    int hn = logHeader(body, sizeof(body), 311455UL);
    int budget = logBudget(sizeof(body), hn);
    memset(text, 'x', (size_t)budget);
    text[budget] = '\0';
    TEST_ASSERT_FALSE(buildLogBody(body, sizeof(body), 311455UL, text));
    TEST_ASSERT_EQUAL_CHAR('x', body[strlen(body) - 1]);
    // Them 1 ky tu nua la bi cat
    text[budget] = 'x';
    text[budget + 1] = '\0';
    TEST_ASSERT_TRUE(buildLogBody(body, sizeof(body), 311455UL, text));
}

// ---------------------------------------------------------------- ngan sach phu thuoc t_ms
static void test_ngan_sach_giam_khi_t_ms_dai_ra() {
    char body[PROTO_BODY_MAX + 1];
    int b6 = logBudget(sizeof(body), logHeader(body, sizeof(body), 311455UL));        // 6 chu so
    int b10 = logBudget(sizeof(body), logHeader(body, sizeof(body), 4294967295UL));   // 10 chu so
    TEST_ASSERT_EQUAL_INT(PROTO_BODY_MAX - 11, b6);     // "LOG," + 6 + "," = 11
    TEST_ASSERT_EQUAL_INT(PROTO_BODY_MAX - 15, b10);
    TEST_ASSERT_TRUE(b10 < b6);
    TEST_ASSERT_TRUE(logHeader(body, sizeof(body), 4294967295UL) <= LOG_PREFIX_MAX);
}

// ---------------------------------------------------------------- ngan sach khop voi buildFrame
// PROTO_BODY_MAX phai dung bang gioi han that cua buildFrame - khong doan.
static void test_proto_body_max_dung_bang_gioi_han_that() {
    char body[PROTO_MAX_LINE + 8], out[PROTO_MAX_LINE + 8];
    int maxOk = -1;
    for (int n = 1; n <= PROTO_MAX_LINE + 2; n++) {
        memset(body, 'A', (size_t)n);
        body[n] = '\0';
        if (proto::buildFrame(out, sizeof(out), body) != 0) maxOk = n;
    }
    TEST_ASSERT_EQUAL_INT(PROTO_BODY_MAX, maxOk);
    TEST_ASSERT_EQUAL_INT(PROTO_MAX_LINE - 4, PROTO_BODY_MAX);
    TEST_ASSERT_EQUAL_INT(120, PROTO_MAX_LINE);   // phai khop pi_link/agvlink/protocol.py MAX_FRAME
}

// ---------------------------------------------------------------- cach CU phai that bai
// Hai dong THAT da mat tren xe. Dung lai cach cu (text[108] + body[120]) -> buildFrame tra 0.
static void test_cach_cu_bo_dong_that_da_mat() {
    const char* MAT[] = {
        "tof: doc 15000 mau (mau cuoi t 311455 ms) | ngoai tam 0 | loi I2C 0 | init 1 (that bai 0) | "
        "budget 33000 us, chu ky 50 ms",
        "nf del: khong bot duoc (5;1) - khong co trong danh sach, hoac do la DIEM CUOI "
        "(luat luon phai co >= 1 diem)"};
    char out[PROTO_MAX_LINE + 8];
    for (int k = 0; k < 2; k++) {
        char textCu[108], bodyCu[PROTO_MAX_LINE];
        snprintf(textCu, sizeof(textCu), "%s", MAT[k]);          // cach CU
        snprintf(bodyCu, sizeof(bodyCu), "LOG,%lu,%s", 311455UL, textCu);
        TEST_ASSERT_EQUAL_UINT(0, proto::buildFrame(out, sizeof(out), bodyCu));   // bi BO HAN

        char body[PROTO_BODY_MAX + 1];                           // cach MOI
        TEST_ASSERT_TRUE(buildLogBody(body, sizeof(body), 311455UL, MAT[k]));
        TEST_ASSERT_TRUE(proto::buildFrame(out, sizeof(out), body) != 0);
    }
}

// ---------------------------------------------------------------- lam sach ky tu
static void test_lam_sach_ky_tu_cam() {
    char body[PROTO_BODY_MAX + 1], out[PROTO_MAX_LINE + 8];
    buildLogBody(body, sizeof(body), 1000UL, "a,b*c$d\te\x01");
    TEST_ASSERT_EQUAL_STRING("LOG,1000,a;b_c_d_e_", body);
    TEST_ASSERT_TRUE(proto::buildFrame(out, sizeof(out), body) != 0);
}

// Ky tu bi cat la ',' thi dau '~' van phai nam dung cho (khong de lai ',' lam lech truong).
static void test_cat_giua_dau_phay() {
    char text[301], body[PROTO_BODY_MAX + 1];
    memset(text, ',', 300);
    text[300] = '\0';
    int hn = logHeader(body, sizeof(body), 311455UL);
    TEST_ASSERT_TRUE(buildLogBody(body, sizeof(body), 311455UL, text));
    TEST_ASSERT_EQUAL_CHAR('~', body[strlen(body) - 1]);
    TEST_ASSERT_NULL(strchr(body + hn, ','));   // trong truong text khong con dau phay nao
    char out[PROTO_MAX_LINE + 8];
    TEST_ASSERT_TRUE(proto::buildFrame(out, sizeof(out), body) != 0);
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_moi_do_dai_deu_gui_duoc);
    RUN_TEST(test_khung_doc_lai_duoc);
    RUN_TEST(test_bi_cat_thi_co_dau_nga_va_bao);
    RUN_TEST(test_vua_du_thi_khong_bao_cat);
    RUN_TEST(test_ngan_sach_giam_khi_t_ms_dai_ra);
    RUN_TEST(test_proto_body_max_dung_bang_gioi_han_that);
    RUN_TEST(test_cach_cu_bo_dong_that_da_mat);
    RUN_TEST(test_lam_sach_ky_tu_cam);
    RUN_TEST(test_cat_giua_dau_phay);
    return UNITY_END();
}
