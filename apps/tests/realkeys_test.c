/* Tests for apps/realkeys.h. Built by test_realkeys.sh with ASan and UBSan. Prints "N checks, M failed" last. */
#define RK_TEST_CLOCK 1
#include "../realkeys.h"
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/wait.h>

static int checks, failed, wfd = -1;
static long long fake_now = 100000;

long long rk_test_clock(void) { return fake_now; }

static void check(int cond, const char *what) {
    checks++;
    if (!cond) {
        failed++;
        if (failed <= 40) printf("FAIL: %s\n", what);
    }
}

static void feed_n(const void *p, size_t n) {
    const char *b = (const char *)p;
    while (n) {
        ssize_t w = write(wfd, b, n);
        if (w > 0) { b += w; n -= (size_t)w; continue; }
        if (w < 0 && errno == EINTR) continue;
        check(0, "feed write");
        return;
    }
}
#define FEED(s) feed_n((s), sizeof(s) - 1)

static void clear_pipe(void) {
    if (wfd >= 0) { close(wfd); wfd = -1; }
    rk_close();
    unlink(RK_PATH);
    rmdir(RK_DIR);
}

static void fresh_pipe(void) {
    clear_pipe();
    fake_now = 100000;
    check(rk_open() == 0, "fresh rk_open");
    wfd = open(RK_PATH, O_WRONLY | O_NONBLOCK);
    check(wfd >= 0, "fresh writer open");
    rk_event ev;
    check(rk_next(&ev) == 0, "fresh pipe empty");
    rk_on_ = 1; /* as after an "on" of long ago: test_late_app() has the app that never heard it */
}

static unsigned mode_of(const char *p) {
    struct stat st;
    return stat(p, &st) == 0 ? (unsigned)(st.st_mode & 0777) : 9999u;
}

static void test_open_and_pipe(void) {
    clear_pipe();
    check(access(RK_DIR, F_OK) != 0, "fresh: no folder yet");
    check(rk_open() == 0, "rk_open creates");
    struct stat st;
    check(stat(RK_DIR, &st) == 0 && S_ISDIR(st.st_mode) && (st.st_mode & 0777) == 0700, "folder 0700");
    check(stat(RK_PATH, &st) == 0 && S_ISFIFO(st.st_mode) && (st.st_mode & 0777) == 0600, "pipe 0600");
    int fd = rk_fd();
    check(fd >= 0, "rk_fd open");
    int fl = fcntl(fd, F_GETFL);
    check(fl >= 0 && (fl & O_ACCMODE) == O_RDWR && (fl & O_NONBLOCK) != 0, "O_RDWR | O_NONBLOCK");
    struct pollfd pf = { fd, POLLIN, 0 };
    check(poll(&pf, 1, 0) == 0, "poll empty times out");
    rk_event ev;
    check(rk_next(&ev) == 0, "empty next");
    check(rk_here() == 0, "not here before on");
    check(rk_open() == 0 && rk_fd() == fd, "second open keeps reader");
    wfd = open(RK_PATH, O_WRONLY | O_NONBLOCK);
    check(wfd >= 0, "writer open");
    FEED("t poll\n");
    pf.revents = 0;
    int pr = poll(&pf, 1, 100);
    check(pr == 1 && (pf.revents & POLLIN) != 0, "poll sees data");
    check(rk_next(&ev) == 1 && ev.type == RK_ON, "a line without an on before it says: the Mac is here");
    check(rk_next(&ev) == 1 && ev.type == RK_TEXT && strcmp(ev.text, "poll") == 0, "read after poll");
    rk_close();
    check(rk_fd() == -1 && rk_next(&ev) == 0 && rk_here() == 0, "close resets");
    close(wfd); wfd = -1;
    check(rk_open() == 0 && rk_fd() >= 0, "reopen");
    check(rk_here() == 0, "reopen not here");
    rk_close();

    chmod(RK_DIR, 0755);
    chmod(RK_PATH, 0666);
    check(rk_open() == 0 && mode_of(RK_DIR) == 0700 && mode_of(RK_PATH) == 0600, "modes enforced");
    rk_close();

    unlink(RK_PATH);
    int f = open(RK_PATH, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    check(f >= 0, "regular file made");
    if (f >= 0) { check(write(f, "keep", 4) == 4, "regular file written"); close(f); }
    errno = 0;
    check(rk_open() == -1 && errno == EEXIST, "non-fifo refused");
    char rb[8] = {0};
    f = open(RK_PATH, O_RDONLY);
    check(f >= 0 && read(f, rb, 7) == 4 && memcmp(rb, "keep", 4) == 0, "non-fifo not touched");
    if (f >= 0) close(f);
    unlink(RK_PATH);
    check(rk_open() == 0 && mode_of(RK_PATH) == 0600, "fifo made again");
    rk_close();
}

/* An app that opened after "on": the first line that only a switched-over Mac sends gives RK_ON first, then itself. */
static void test_late_app(void) {
    static const struct { const char *line; rk_type type; } first[] = {{"t a\n", RK_TEXT}, {"k esc -\n", RK_KEY}, {"m 3 4\n", RK_MOVE}, {"b 1\n", RK_BUTTON}, {"w -5\n", RK_WHEEL}};
    rk_event ev;
    for (size_t i = 0; i < sizeof first / sizeof *first; i++) {
        fresh_pipe(), rk_on_ = 0;
        feed_n(first[i].line, strlen(first[i].line));
        check(rk_next(&ev) == 1 && ev.type == RK_ON && rk_here() == 1, "late app: RK_ON first, and the Mac is here");
        check(rk_next(&ev) == 1 && ev.type == first[i].type, "late app: then the line itself");
        check(rk_next(&ev) == 0, "late app: and nothing more");
        FEED("off\n");
        check(rk_next(&ev) == 1 && ev.type == RK_OFF && rk_here() == 0, "late app: off ends it");
    }
    fresh_pipe(), rk_on_ = 0;
    FEED("off\n.\n\nrubbish\n");
    check(rk_next(&ev) == 1 && ev.type == RK_OFF, "late app: off alone is off");
    check(rk_next(&ev) == 0 && rk_here() == 0, "late app: a sign of life or rubbish is no on");
}

static void test_lines(void) {
    fresh_pipe();
    rk_event ev;
    rk_on_ = 0;
    FEED("on\n");
    check(rk_next(&ev) == 1 && ev.type == RK_ON && ev.key == RK_K_NONE && ev.mods == 0 &&
          ev.text[0] == 0, "on event");
    check(rk_here() == 1, "here after on");
    FEED(".\n");
    check(rk_next(&ev) == 0, "dot is no event");
    check(rk_here() == 1, "here after dot");
    FEED("t Hello, world! 123\n");
    check(rk_next(&ev) == 1 && ev.type == RK_TEXT && ev.key == RK_K_NONE && ev.mods == 0 &&
          strcmp(ev.text, "Hello, world! 123") == 0, "ascii text with spaces");
    FEED("t caf\xC3\xA9 \xE4\xB8\xAD\xE6\x96\x87 \xF0\x9F\x98\x80\n");
    check(rk_next(&ev) == 1 && ev.type == RK_TEXT &&
          strcmp(ev.text, "caf\xC3\xA9 \xE4\xB8\xAD\xE6\x96\x87 \xF0\x9F\x98\x80") == 0, "utf8 text");
    FEED("t  two spaces\n");
    check(rk_next(&ev) == 1 && ev.type == RK_TEXT && strcmp(ev.text, " two spaces") == 0,
          "one space separates, the next stays");
    FEED("t \n");
    check(rk_next(&ev) == 0, "empty text dropped");
    FEED("off\n");
    check(rk_next(&ev) == 1 && ev.type == RK_OFF && ev.key == RK_K_NONE && ev.mods == 0 &&
          ev.text[0] == 0, "off event");
    check(rk_here() == 0, "not here after off");
    FEED("t late\n");
    check(rk_next(&ev) == 1 && ev.type == RK_ON && rk_next(&ev) == 1 && ev.type == RK_TEXT && strcmp(ev.text, "late") == 0, "text after off: switched over again, its on was lost");
    check(rk_here() == 1, "here again");
    FEED("off\n");
    check(rk_next(&ev) == 1 && ev.type == RK_OFF, "off again");
    rk_on_ = 1;

    static const char *const bad[] = {
        "bogus\n", "\n", "t\n", "tX\n", "k\n", "k \n", "k a\n", "k a \n", "k  a -\n",
        "k a - \n", "k a --\n", "k a x\n", "k a cc\n", "k a csmc\n", "k aa -\n", "k zzz -\n",
        "k f13 -\n", "k F1 -\n", "k enter -x\n", "k enter\n", "k a c a\n", "k a -\r\n",
        "ON\n", "Off\n", " .\n", ". \n", "on \n", "offx\n", "t\ttext\n",
    };
    for (size_t i = 0; i < sizeof bad / sizeof bad[0]; i++) {
        feed_n(bad[i], strlen(bad[i]));
        check(rk_next(&ev) == 0, bad[i]);
    }
    FEED("t after bad\n");
    check(rk_next(&ev) == 1 && ev.type == RK_TEXT && strcmp(ev.text, "after bad") == 0,
          "good line after bad lines");

    fresh_pipe();
    FEED("on\nt one\nk enter -\n");
    check(rk_next(&ev) == 1 && ev.type == RK_ON && rk_here() == 1, "batch on");
    check(rk_next(&ev) == 1 && ev.type == RK_TEXT && strcmp(ev.text, "one") == 0, "batch text");
    check(rk_next(&ev) == 1 && ev.type == RK_KEY && ev.key == RK_K_ENTER && ev.mods == 0, "batch key");
    FEED(".\n");
    check(rk_next(&ev) == 0 && rk_here() == 1, "batch dot keeps here");
    FEED("off\n");
    check(rk_next(&ev) == 1 && ev.type == RK_OFF && rk_here() == 0, "batch off");
    check(rk_next(&ev) == 0, "batch end");
}

static void test_names_and_mods(void) {
    fresh_pipe();
    static const struct { const char *name; rk_key key; } names[] = {
        { "enter", RK_K_ENTER }, { "tab", RK_K_TAB }, { "esc", RK_K_ESC },
        { "back", RK_K_BACK }, { "del", RK_K_DEL }, { "left", RK_K_LEFT },
        { "right", RK_K_RIGHT }, { "up", RK_K_UP }, { "down", RK_K_DOWN },
        { "home", RK_K_HOME }, { "end", RK_K_END }, { "pgup", RK_K_PGUP },
        { "pgdn", RK_K_PGDN }, { "f1", RK_K_F1 }, { "f2", RK_K_F2 },
        { "f3", RK_K_F3 }, { "f4", RK_K_F4 }, { "f5", RK_K_F5 },
        { "f6", RK_K_F6 }, { "f7", RK_K_F7 }, { "f8", RK_K_F8 },
        { "f9", RK_K_F9 }, { "f10", RK_K_F10 }, { "f11", RK_K_F11 },
        { "f12", RK_K_F12 },
    };
    char line[64];
    for (size_t i = 0; i < sizeof names / sizeof names[0]; i++) {
        int n = snprintf(line, sizeof line, "k %s -\n", names[i].name);
        feed_n(line, (size_t)n);
        rk_event ev;
        check(rk_next(&ev) == 1 && ev.type == RK_KEY && ev.key == names[i].key &&
              ev.mods == 0 && ev.text[0] == 0, names[i].name);
    }
    for (char c = 'a'; c <= 'z'; c++) {
        int n = snprintf(line, sizeof line, "k %c -\n", c);
        feed_n(line, (size_t)n);
        rk_event ev;
        check(rk_next(&ev) == 1 && ev.type == RK_KEY && ev.key == (rk_key)(RK_K_A + (c - 'a')) &&
              ev.mods == 0, "lower letter name");
    }
    for (char c = 'A'; c <= 'Z'; c++) {
        int n = snprintf(line, sizeof line, "k %c -\n", c);
        feed_n(line, (size_t)n);
        rk_event ev;
        check(rk_next(&ev) == 1 && ev.type == RK_KEY && ev.key == (rk_key)(RK_K_A + (c - 'A')) &&
              ev.mods == RK_MOD_SHIFT, "upper letter name adds shift");
    }
    for (int mask = 0; mask < 16; mask++) {
        char ms[8];
        int mi = 0;
        if (mask & 1) ms[mi++] = 'c';
        if (mask & 2) ms[mi++] = 'a';
        if (mask & 4) ms[mi++] = 's';
        if (mask & 8) ms[mi++] = 'm';
        if (mi == 0) ms[mi++] = '-';
        ms[mi] = 0;
        int n = snprintf(line, sizeof line, "k a %s\n", ms);
        feed_n(line, (size_t)n);
        rk_event ev;
        unsigned want = 0;
        if (mask & 1) want |= RK_MOD_CTRL;
        if (mask & 2) want |= RK_MOD_ALT;
        if (mask & 4) want |= RK_MOD_SHIFT;
        if (mask & 8) want |= RK_MOD_CMD;
        check(rk_next(&ev) == 1 && ev.type == RK_KEY && ev.key == RK_K_A && ev.mods == want,
              "every modifier mix parses");
    }
    static const char *const orders[] = { "msac\n", "scam\n", "macs\n", "as\n", "ma\n" };
    static const unsigned order_mods[] = {
        RK_MOD_CMD | RK_MOD_SHIFT | RK_MOD_ALT | RK_MOD_CTRL,
        RK_MOD_SHIFT | RK_MOD_CTRL | RK_MOD_ALT | RK_MOD_CMD,
        RK_MOD_CMD | RK_MOD_ALT | RK_MOD_CTRL | RK_MOD_SHIFT,
        RK_MOD_ALT | RK_MOD_SHIFT, RK_MOD_CMD | RK_MOD_ALT,
    };
    for (size_t i = 0; i < sizeof orders / sizeof orders[0]; i++) {
        int n = snprintf(line, sizeof line, "k f5 %s", orders[i]);
        feed_n(line, (size_t)n);
        rk_event ev;
        check(rk_next(&ev) == 1 && ev.type == RK_KEY && ev.key == RK_K_F5 &&
              ev.mods == order_mods[i], "modifier order does not matter");
    }
    FEED("k A c\n");
    rk_event ev;
    check(rk_next(&ev) == 1 && ev.type == RK_KEY && ev.key == RK_K_A &&
          ev.mods == (RK_MOD_SHIFT | RK_MOD_CTRL), "upper letter with ctrl keeps shift");
    FEED("k Z m\n");
    check(rk_next(&ev) == 1 && ev.type == RK_KEY && ev.key == RK_K_Z &&
          ev.mods == (RK_MOD_SHIFT | RK_MOD_CMD), "upper letter with cmd keeps shift");
}

static void feed_t_bytes(const unsigned char *b, size_t n) {
    feed_n("t ", 2);
    feed_n(b, n);
    feed_n("\n", 1);
}

static void expect_text(const unsigned char *b, size_t n, const char *exp, const char *what) {
    feed_t_bytes(b, n);
    rk_event ev;
    check(rk_next(&ev) == 1 && ev.type == RK_TEXT && strcmp(ev.text, exp) == 0, what);
}

static void test_utf8_and_controls(void) {
    fresh_pipe();
#define BAD(s) { (const unsigned char *)(s), sizeof(s) - 1, s }
    static const struct { const unsigned char *b; size_t n; const char *what; } bad[] = {
        BAD("\x80"), BAD("\xBF"), BAD("\xC0"), BAD("\xC1"), BAD("\xF5"), BAD("\xFF"),
        BAD("\xC0\xAF"), BAD("\xC1\xA1"),
        BAD("\xE0\x80\xAF"), BAD("\xE0\x9F\xBF"),
        BAD("\xF0\x80\x80\xAF"), BAD("\xF0\x8F\xBF\xBF"),
        BAD("\xED\xA0\x80"), BAD("\xED\xBF\xBF"),
        BAD("\xF4\x90\x80\x80"), BAD("\xF5\x80\x80\x80"),
        BAD("\xC3"), BAD("\xC2"), BAD("\xE2\x82"), BAD("\xE0\xA0"),
        BAD("\xF0\x9F\x98"), BAD("\xF0\x90\x80"),
        BAD("\xC3\x28"), BAD("\xE2\x28\xA1"), BAD("\xF0\x9F\x28\x80"),
        BAD("a\xC3"), BAD("ok\xFF"), BAD("\xE2\x82"),
    };
    for (size_t i = 0; i < sizeof bad / sizeof bad[0]; i++) {
        feed_t_bytes(bad[i].b, bad[i].n);
        rk_event ev;
        check(rk_next(&ev) == 0, bad[i].what);
    }
    char late[100];
    memset(late, 'x', 63);
    late[63] = (char)0xFF;
    feed_t_bytes((const unsigned char *)late, 64);
    rk_event ev;
    check(rk_next(&ev) == 0, "invalid utf8 past 63 bytes still drops line");

    static const struct { const unsigned char *b; size_t n; const char *want; } good[] = {
        { (const unsigned char *)"\xC2\xA0", 2, "\xC2\xA0" },
        { (const unsigned char *)"\xDF\xBF", 2, "\xDF\xBF" },
        { (const unsigned char *)"\xE0\xA0\x80", 3, "\xE0\xA0\x80" },
        { (const unsigned char *)"\xED\x9F\xBF", 3, "\xED\x9F\xBF" },
        { (const unsigned char *)"\xEE\x80\x80", 3, "\xEE\x80\x80" },
        { (const unsigned char *)"\xEF\xBF\xBF", 3, "\xEF\xBF\xBF" },
        { (const unsigned char *)"\xF0\x90\x80\x80", 4, "\xF0\x90\x80\x80" },
        { (const unsigned char *)"\xF4\x8F\xBF\xBF", 4, "\xF4\x8F\xBF\xBF" },
    };
    for (size_t i = 0; i < sizeof good / sizeof good[0]; i++)
        expect_text(good[i].b, good[i].n, good[i].want, "valid utf8 boundary");

    static const unsigned char controls[] = {
        't', ' ', 'a', '\t', 'b', '\r', 0x7F, 0x01, 0x00, 'z', '\n',
    };
    feed_n(controls, sizeof controls);
    check(rk_next(&ev) == 1 && ev.type == RK_TEXT && strcmp(ev.text, "abz") == 0,
          "ascii controls are dropped from text");
    static const unsigned char c1[] = {
        't', ' ', 'a', 0xC2, 0x80, 'b', 0xC2, 0x9F, 'c', 0xC2, 0xA0, 'd', '\n',
    };
    feed_n(c1, sizeof c1);
    check(rk_next(&ev) == 1 && ev.type == RK_TEXT &&
          strcmp(ev.text, "abc\xC2\xA0" "d") == 0, "c1 controls are dropped, U+00A0 stays");
    static const unsigned char only_controls[] = {
        't', ' ', 0x01, 0x02, '\t', 0x7F, 0xC2, 0x80, 0xC2, 0x9F, '\n',
    };
    feed_n(only_controls, sizeof only_controls);
    check(rk_next(&ev) == 0, "text that is only controls is dropped");

    char text[80], want[80];
    memset(text, 'a', 64);
    feed_t_bytes((const unsigned char *)text, 64);
    check(rk_next(&ev) == 1 && ev.type == RK_TEXT && strlen(ev.text) == 63, "64 ascii cut to 63");
    int all_a = 1;
    for (int i = 0; i < 63; i++) all_a &= ev.text[i] == 'a';
    check(all_a, "cut ascii content");

    for (int i = 0; i < 22; i++) memcpy(text + i * 3, "\xE2\x82\xAC", 3);
    for (int i = 0; i < 21; i++) memcpy(want + i * 3, "\xE2\x82\xAC", 3);
    want[63] = 0;
    expect_text((const unsigned char *)text, 66, want, "22 euro cut to 21 whole characters");

    for (int i = 0; i < 32; i++) memcpy(text + i * 2, "\xC3\xA9", 2);
    for (int i = 0; i < 31; i++) memcpy(want + i * 2, "\xC3\xA9", 2);
    want[62] = 0;
    expect_text((const unsigned char *)text, 64, want, "32 e-acute cut to 31");

    memset(text, 'a', 62);
    memcpy(text + 62, "\xC3\xA9", 2);
    memset(want, 'a', 62);
    want[62] = 0;
    expect_text((const unsigned char *)text, 64, want, "2-byte char does not fit in last byte");

    memset(text, 'a', 60);
    memcpy(text + 60, "\xE2\x82\xAC", 3);
    memset(want, 'a', 60);
    memcpy(want + 60, "\xE2\x82\xAC", 3);
    want[63] = 0;
    expect_text((const unsigned char *)text, 63, want, "3-byte char fits exactly at 63");
#undef BAD
}

static void test_line_limits(void) {
    fresh_pipe();
    char line[210], want[70];
    memset(want, 'a', 63);
    want[63] = 0;
    line[0] = 't'; line[1] = ' ';
    memset(line + 2, 'a', 198);
    line[200] = '\n';
    feed_n(line, 201);
    rk_event ev;
    check(rk_next(&ev) == 1 && ev.type == RK_TEXT && strcmp(ev.text, want) == 0,
          "200 byte line is accepted");
    memset(line + 2, 'a', 199);
    line[201] = '\n';
    feed_n(line, 202);
    check(rk_next(&ev) == 0, "201 byte line is dropped");
    FEED("t ok\n");
    check(rk_next(&ev) == 1 && ev.type == RK_TEXT && strcmp(ev.text, "ok") == 0,
          "line after 201 byte line");

    fresh_pipe();
    memset(line + 2, 'a', 198);
    feed_n(line, 200); /* no newline yet */
    check(rk_next(&ev) == 0, "200 bytes without newline wait");
    feed_n("\n", 1);
    check(rk_next(&ev) == 1 && ev.type == RK_TEXT && strcmp(ev.text, want) == 0,
          "200 bytes complete when newline comes");

    fresh_pipe();
    char junk[300];
    memset(junk, 'y', sizeof junk);
    feed_n(junk, 300);
    check(rk_next(&ev) == 0, "300 bytes no newline no event");
    feed_n(junk, 50);
    check(rk_next(&ev) == 0, "still discarding");
    FEED("\nt after long\n");
    check(rk_next(&ev) == 1 && ev.type == RK_TEXT && strcmp(ev.text, "after long") == 0,
          "resync after long line without newline");

    fresh_pipe();
    for (int i = 0; i < 200; i++) {
        feed_n(junk, 100);
        check(rk_next(&ev) == 0, "huge line gives no event");
    }
    FEED("\nt after huge\n");
    check(rk_next(&ev) == 1 && ev.type == RK_TEXT && strcmp(ev.text, "after huge") == 0,
          "resync after 20000 byte line");
}

static void one_byte_line(const char *s, size_t n, const char *what, rk_event *out) {
    for (size_t i = 0; i < n; i++) {
        feed_n(s + i, 1);
        rk_event ev;
        int got = rk_next(&ev);
        if (i + 1 < n) check(got == 0, what);
        else {
            check(got == 1, what);
            if (got) *out = ev;
        }
    }
}

static void test_one_byte_pieces(void) {
    fresh_pipe();
    rk_event ev;
    one_byte_line("t h\xC3\xA9llo\n", sizeof("t h\xC3\xA9llo\n") - 1, "1-byte pieces text", &ev);
    check(ev.type == RK_TEXT && strcmp(ev.text, "h\xC3\xA9llo") == 0, "1-byte pieces text value");
    one_byte_line("k f12 casm\n", sizeof("k f12 casm\n") - 1, "1-byte pieces key", &ev);
    check(ev.type == RK_KEY && ev.key == RK_K_F12 &&
          ev.mods == (RK_MOD_CTRL | RK_MOD_ALT | RK_MOD_SHIFT | RK_MOD_CMD), "1-byte pieces key value");
    one_byte_line("on\n", 3, "1-byte pieces on", &ev);
    check(ev.type == RK_ON && rk_here() == 1, "1-byte pieces on value");
    feed_n(".", 1);
    check(rk_next(&ev) == 0, "1-byte pieces dot");
    feed_n("\n", 1);
    check(rk_next(&ev) == 0 && rk_here() == 1, "1-byte pieces dot done");
    one_byte_line("off\n", 4, "1-byte pieces off", &ev);
    check(ev.type == RK_OFF && rk_here() == 0, "1-byte pieces off value");
}

/* Probes that arrived while the app was hidden are answered while rk_open drains old lines. */
static void test_open_answers_probes(void) {
    clear_pipe();
    check(rk_open() == 0, "probe-open: make pipe");
    int keep = open(RK_PATH, O_RDWR | O_NONBLOCK);
    check(keep >= 0, "probe-open: keep pipe");
    check(mkfifo(RK_PATH ".ack", 0600) == 0, "probe-open: reply pipe");
    int ack = open(RK_PATH ".ack", O_RDWR | O_NONBLOCK);
    check(ack >= 0, "probe-open: open reply pipe");
    const char *input = "? 0123456789abcdef\n? broken\nt stale\n? fedcba9876543210\n";
    check(write(keep, input, strlen(input)) == (ssize_t)strlen(input), "probe-open: queue old lines");
    rk_close();
    check(rk_open() == 0, "probe-open: reopen drains");
    char reply[128];
    ssize_t n = read(ack, reply, sizeof reply);
    check(n == 38 && !memcmp(reply, "? 0123456789abcdef\n? fedcba9876543210\n", 38),
          "probe-open: both valid probes answered");
    rk_event ev;
    check(rk_next(&ev) == 0, "probe-open: stale lines dropped");
    close(ack);
    unlink(RK_PATH ".ack");
    close(keep);
    rk_close();
    clear_pipe();
}

/* The Mac side's beat (an empty line) is read and dropped, and proves nothing about the Mac's typing. */
static void test_empty_line_beat(void) {
    fresh_pipe();
    fake_now = 2000000;
    rk_event ev;
    FEED("on\n");
    check(rk_next(&ev) == 1 && ev.type == RK_ON && rk_here() == 1, "beat: on");
    fake_now += 4000;
    FEED("\n\n");
    check(rk_next(&ev) == 0 && rk_here() == 1, "beat: empty lines make no event");
    fake_now += 1001;
    check(rk_here() == 0, "beat: and do not renew the sign of life (5 s after the last real line)");
    check(mkfifo(RK_PATH ".ack", 0600) == 0, "reply pipe");
    int fd = open(RK_PATH ".ack", O_RDWR | O_NONBLOCK);
    char reply[64];
    FEED("t first\n? 0123456789abcdef\n? broken\n");
    check(rk_next(&ev) == 1 && !strcmp(ev.text, "first") && read(fd, reply, sizeof reply) < 0 && errno == EAGAIN,
          "no reply until app reaches probe");
    fake_now += 5001;
    check(!rk_next(&ev) && !rk_here(), "probes neither type nor renew on");
    check(read(fd, reply, sizeof reply) == 19 && !memcmp(reply, "? 0123456789abcdef\n", 19), "one matching reply");
    close(fd);
    unlink(RK_PATH ".ack");
    FEED(".\n");
    check(rk_next(&ev) == 0 && rk_here() == 1, "beat: a dot does");
    FEED("t a\n\nt b\n");
    check(rk_next(&ev) == 1 && strcmp(ev.text, "a") == 0 && rk_next(&ev) == 1 && strcmp(ev.text, "b") == 0 && rk_next(&ev) == 0,
          "beat: an empty line between two lines changes neither");
    FEED("t half");
    check(rk_next(&ev) == 0, "beat: a half line waits");
    FEED("\n");
    check(rk_next(&ev) == 1 && strcmp(ev.text, "half") == 0, "beat: and a bare newline ends a half line (the remote's line-ending newline)");
}

/* Run with `env`: INK_SESSION_DIR names the folder (the test script sets it) and the pipe must be made there, not in RK_DIR. */
static int test_env_dir(const char *dir) {
    char path[256];
    snprintf(path, sizeof path, "%s/keys", dir);
    struct stat st;
    unlink(RK_PATH); /* the first run's */
    check(rk_open() == 0, "env: opens");
    check(stat(path, &st) == 0 && S_ISFIFO(st.st_mode) && (st.st_mode & 0777) == 0600, "env: the pipe is in INK_SESSION_DIR, mode 0600");
    check(stat(dir, &st) == 0 && (st.st_mode & 0777) == 0700, "env: the folder is 0700");
    check(access(RK_PATH, F_OK) != 0, "env: nothing in RK_DIR");
    rk_close();
    printf("%d checks, %d failed\n", checks, failed);
    return failed ? 1 : 0;
}

static void test_clock_5s(void) {
    fresh_pipe();
    fake_now = 1000000;
    rk_event ev;
    FEED("t early\n");
    check(rk_next(&ev) == 1 && ev.type == RK_TEXT, "clock: text");
    rk_on_ = 0;
    FEED("on\n");
    check(rk_next(&ev) == 1 && ev.type == RK_ON && rk_here() == 1, "clock: on here");
    fake_now += 4999;
    check(rk_here() == 1, "clock: 4999 ms still here");
    fake_now += 1;
    check(rk_here() == 0, "clock: 5000 ms gone");
    fake_now += 100;
    FEED(".\n");
    check(rk_next(&ev) == 0 && rk_here() == 1, "clock: heartbeat line revives while on");
    fake_now += 2000;
    FEED("t x\n");
    check(rk_next(&ev) == 1 && rk_here() == 1, "clock: text line refreshes");
    fake_now += 4999;
    check(rk_here() == 1, "clock: 4999 after text");
    fake_now += 1;
    check(rk_here() == 0, "clock: 5000 after text");
    FEED("k enter -\n");
    check(rk_next(&ev) == 1 && rk_here() == 1, "clock: key line refreshes");
    fake_now += 3000;
    check(rk_here() == 1, "clock: 3000 after key");
    fake_now += 1999;
    check(rk_here() == 1, "clock: 4999 after key");
    fake_now += 1;
    check(rk_here() == 0, "clock: 5000 after key");
    FEED("off\n");
    check(rk_next(&ev) == 1 && ev.type == RK_OFF && rk_here() == 0, "clock: off ends here");
    fake_now += 10;
    FEED(".\n");
    check(rk_next(&ev) == 0 && rk_here() == 0, "clock: heartbeat after off not here");
    FEED("on\n");
    check(rk_next(&ev) == 1 && rk_here() == 1, "clock: on again");
    fake_now += 4000;
    check(rk_here() == 1, "clock: 4000 into second on");
    FEED("off\n");
    check(rk_next(&ev) == 1 && rk_here() == 0, "clock: second off");
    FEED("on\n");
    check(rk_next(&ev) == 1 && rk_here() == 1, "clock: third on");
    fake_now -= 1;
    check(rk_here() == 0, "clock: backwards clock is not here");
    fake_now += 1;
    check(rk_here() == 1, "clock: back to line time is here");
    rk_close();
    check(rk_here() == 0, "clock: closed is not here");
}

/* ---- rk_bytes table, written out from the xterm manual --------------------------------------------------------
 * Bits of the column index / RK_MOD_*: 1 = Ctrl, 2 = Alt, 4 = Shift, 8 = Cmd.
 * Known for certain from xterm:
 *   - arrows: CSI A/B/C/D in normal mode, SS3 A/B/C/D with application cursor mode (DECCKM)
 *   - arrows with a modifier: CSI 1 ; modifier A/B/C/D, modifier = 1 + Shift(1) + Alt(2) + Ctrl(4)
 *   - Home/End: CSI H/F, and with a modifier CSI 1 ; modifier H/F (application mode SS3 H/F is a likely xterm rule)
 *   - Insert-like keys: Delete CSI 3 ~, PgUp CSI 5 ~, PgDn CSI 6 ~, with modifier CSI code ; modifier ~
 *   - F1..F4: SS3 P/Q/R/S; with a modifier CSI 1 ; modifier P/Q/R/S
 *   - F5..F12: CSI 15/17/18/19/20/21/23/24 ~, with modifier CSI code ; modifier ~
 *   - Ctrl + letter: bytes 1..26; Alt + letter: ESC in front; Shift + letter: uppercase
 *   - Shift+Tab: CSI Z; Tab: HT; Enter: CR; Esc: ESC; Backspace: DEL (Ctrl+Backspace: BS)
 * Guesses and choices (xterm has no single default sequence for these):
 *   - Cmd (m) has no xterm terminal encoding here, so it is ignored on named keys; Cmd + a letter makes no bytes at all (the Mac's menu keys)
 *   - Shift does not change the control byte of Ctrl+letter; Ctrl/Shift/Cmd do not modify Enter/ Esc/Tab
 *   - Shift+Backspace is DEL; Ctrl+Backspace is BS; Alt+Backspace is ESC DEL/ESC BS
 *   - Alt on Tab/Enter/Esc/Back is ESC in front; on CSI/SS3 keys Alt is the modifier parameter
 *   - modified arrows/Home/End always use the CSI 1 ; modifier form, also in application mode
 *   - Home/End follow application cursor mode when no modifier is down (termcap khome=EOH/kend=EOF)
 *   - Alt+Shift+Tab is ESC + CSI Z (ESC in front of Shift+Tab)
 */
#define LMODS(l, u, ctl) { l, ctl, "\x1b" l, "\x1b" ctl, u, ctl, "\x1b" u, "\x1b" ctl, \
    "", "", "", "", "", "", "", "" } /* with Cmd: no bytes */
#define SIMPLE(b) { b, b, "\x1b" b, "\x1b" b, b, b, "\x1b" b, "\x1b" b, \
    b, b, "\x1b" b, "\x1b" b, b, b, "\x1b" b, "\x1b" b }
#define BACKMODS { "\x7f", "\b", "\x1b\x7f", "\x1b\b", "\x7f", "\b", "\x1b\x7f", "\x1b\b", \
    "\x7f", "\b", "\x1b\x7f", "\x1b\b", "\x7f", "\b", "\x1b\x7f", "\x1b\b" }
#define TABMODS { "\t", "\t", "\x1b" "\t", "\x1b" "\t", "\x1b[Z", "\x1b[Z", "\x1b\x1b[Z", "\x1b\x1b[Z", \
    "\t", "\t", "\x1b" "\t", "\x1b" "\t", "\x1b[Z", "\x1b[Z", "\x1b\x1b[Z", "\x1b\x1b[Z" }
#define CMODS(base, L) { base, "\x1b[1;5" L, "\x1b[1;3" L, "\x1b[1;7" L, \
    "\x1b[1;2" L, "\x1b[1;6" L, "\x1b[1;4" L, "\x1b[1;8" L, \
    base, "\x1b[1;5" L, "\x1b[1;3" L, "\x1b[1;7" L, \
    "\x1b[1;2" L, "\x1b[1;6" L, "\x1b[1;4" L, "\x1b[1;8" L }
#define FMODS(F) { "\x1bO" F, "\x1b[1;5" F, "\x1b[1;3" F, "\x1b[1;7" F, \
    "\x1b[1;2" F, "\x1b[1;6" F, "\x1b[1;4" F, "\x1b[1;8" F, \
    "\x1bO" F, "\x1b[1;5" F, "\x1b[1;3" F, "\x1b[1;7" F, \
    "\x1b[1;2" F, "\x1b[1;6" F, "\x1b[1;4" F, "\x1b[1;8" F }
#define TMODS(C) { "\x1b[" C "~", "\x1b[" C ";5~", "\x1b[" C ";3~", "\x1b[" C ";7~", \
    "\x1b[" C ";2~", "\x1b[" C ";6~", "\x1b[" C ";4~", "\x1b[" C ";8~", \
    "\x1b[" C "~", "\x1b[" C ";5~", "\x1b[" C ";3~", "\x1b[" C ";7~", \
    "\x1b[" C ";2~", "\x1b[" C ";6~", "\x1b[" C ";4~", "\x1b[" C ";8~" }

static const char *const key_table[RK_K_COUNT][16] = {
    [RK_K_ENTER] = SIMPLE("\r"),
    [RK_K_TAB] = TABMODS,
    [RK_K_ESC] = SIMPLE("\x1b"),
    [RK_K_BACK] = BACKMODS,
    [RK_K_DEL] = TMODS("3"),
    [RK_K_LEFT] = CMODS("\x1b[D", "D"),
    [RK_K_RIGHT] = CMODS("\x1b[C", "C"),
    [RK_K_UP] = CMODS("\x1b[A", "A"),
    [RK_K_DOWN] = CMODS("\x1b[B", "B"),
    [RK_K_HOME] = CMODS("\x1b[H", "H"),
    [RK_K_END] = CMODS("\x1b[F", "F"),
    [RK_K_PGUP] = TMODS("5"),
    [RK_K_PGDN] = TMODS("6"),
    [RK_K_F1] = FMODS("P"),
    [RK_K_F2] = FMODS("Q"),
    [RK_K_F3] = FMODS("R"),
    [RK_K_F4] = FMODS("S"),
    [RK_K_F5] = TMODS("15"),
    [RK_K_F6] = TMODS("17"),
    [RK_K_F7] = TMODS("18"),
    [RK_K_F8] = TMODS("19"),
    [RK_K_F9] = TMODS("20"),
    [RK_K_F10] = TMODS("21"),
    [RK_K_F11] = TMODS("23"),
    [RK_K_F12] = TMODS("24"),
    [RK_K_A] = LMODS("a", "A", "\x01"),
    [RK_K_B] = LMODS("b", "B", "\x02"),
    [RK_K_C] = LMODS("c", "C", "\x03"),
    [RK_K_D] = LMODS("d", "D", "\x04"),
    [RK_K_E] = LMODS("e", "E", "\x05"),
    [RK_K_F] = LMODS("f", "F", "\x06"),
    [RK_K_G] = LMODS("g", "G", "\x07"),
    [RK_K_H] = LMODS("h", "H", "\x08"),
    [RK_K_I] = LMODS("i", "I", "\x09"),
    [RK_K_J] = LMODS("j", "J", "\x0a"),
    [RK_K_K] = LMODS("k", "K", "\x0b"),
    [RK_K_L] = LMODS("l", "L", "\x0c"),
    [RK_K_M] = LMODS("m", "M", "\x0d"),
    [RK_K_N] = LMODS("n", "N", "\x0e"),
    [RK_K_O] = LMODS("o", "O", "\x0f"),
    [RK_K_P] = LMODS("p", "P", "\x10"),
    [RK_K_Q] = LMODS("q", "Q", "\x11"),
    [RK_K_R] = LMODS("r", "R", "\x12"),
    [RK_K_S] = LMODS("s", "S", "\x13"),
    [RK_K_T] = LMODS("t", "T", "\x14"),
    [RK_K_U] = LMODS("u", "U", "\x15"),
    [RK_K_V] = LMODS("v", "V", "\x16"),
    [RK_K_W] = LMODS("w", "W", "\x17"),
    [RK_K_X] = LMODS("x", "X", "\x18"),
    [RK_K_Y] = LMODS("y", "Y", "\x19"),
    [RK_K_Z] = LMODS("z", "Z", "\x1a"),
};

static const struct { rk_key key; const char *seq[16]; } app_table[] = {
    { RK_K_LEFT, CMODS("\x1bOD", "D") },
    { RK_K_RIGHT, CMODS("\x1bOC", "C") },
    { RK_K_UP, CMODS("\x1bOA", "A") },
    { RK_K_DOWN, CMODS("\x1bOB", "B") },
    { RK_K_HOME, CMODS("\x1bOH", "H") },
    { RK_K_END, CMODS("\x1bOF", "F") },
};

static unsigned mods_for_index(int i) {
    unsigned m = 0;
    if (i & 1) m |= RK_MOD_CTRL;
    if (i & 2) m |= RK_MOD_ALT;
    if (i & 4) m |= RK_MOD_SHIFT;
    if (i & 8) m |= RK_MOD_CMD;
    return m;
}

static const char *app_cursor_seq(rk_key key, int i) {
    for (size_t j = 0; j < sizeof app_table / sizeof app_table[0]; j++)
        if (app_table[j].key == key) return app_table[j].seq[i];
    return 0;
}

static void test_rk_bytes_table(void) {
    for (int k = 1; k < RK_K_COUNT; k++) {
        check(key_table[k][0] != 0, "key table row written");
        for (int i = 0; i < 16; i++) {
            const char *want = key_table[k][i];
            check(want != 0, "key table entry written");
            if (!want) continue;
            rk_event ev;
            memset(&ev, 0, sizeof ev);
            ev.type = RK_KEY;
            ev.key = (rk_key)k;
            ev.mods = mods_for_index(i);
            char out[64], out2[64];
            memset(out, 0x5A, sizeof out);
            memset(out2, 0x5A, sizeof out2);
            int len = rk_bytes(&ev, out, (int)sizeof out, 0);
            int wl = (int)strlen(want);
            check(len == wl && memcmp(out, want, (size_t)wl) == 0, "rk_bytes normal table");
            const char *appw = app_cursor_seq((rk_key)k, i);
            if (!appw) appw = want;
            len = rk_bytes(&ev, out2, (int)sizeof out2, 1);
            check(len == (int)strlen(appw) && memcmp(out2, appw, strlen(appw)) == 0,
                  "rk_bytes app cursor table");
            char small[64];
            memset(small, 0xCC, sizeof small);
            if (wl > 1)
                check(rk_bytes(&ev, small, wl - 1, 0) == 0 && small[0] == (char)0xCC,
                      "rk_bytes too small writes nothing");
            check(rk_bytes(&ev, small, wl, 0) == wl && memcmp(small, want, (size_t)wl) == 0,
                  "rk_bytes exact size fits");
        }
    }
}

static void test_rk_bytes_misc(void) {
    rk_event ev;
    memset(&ev, 0, sizeof ev);
    ev.type = RK_TEXT;
    strcpy(ev.text, "hi\xC3\xA9");
    char out[32];
    memset(out, 0xEE, sizeof out);
    check(rk_bytes(&ev, out, 3, 0) == 0 && out[0] == (char)0xEE, "text too small writes nothing");
    check(rk_bytes(&ev, out, 4, 0) == 4 && memcmp(out, "hi\xC3\xA9", 4) == 0, "text exact size");
    check(rk_bytes(&ev, out, 31, 0) == 4 && memcmp(out, "hi\xC3\xA9", 4) == 0, "text with room");
    ev.text[0] = 0;
    check(rk_bytes(&ev, out, 32, 0) == 0, "empty text no bytes");
    ev.type = RK_ON;
    check(rk_bytes(&ev, out, 32, 0) == 0, "on no bytes");
    ev.type = RK_OFF;
    check(rk_bytes(&ev, out, 32, 0) == 0, "off no bytes");
    memset(&ev, 0, sizeof ev);
    ev.type = RK_KEY;
    ev.key = RK_K_NONE;
    check(rk_bytes(&ev, out, 32, 0) == 0, "no key no bytes");
    ev.key = RK_K_COUNT;
    check(rk_bytes(&ev, out, 32, 0) == 0, "bad key no bytes");
    check(rk_bytes(&ev, out, 0, 0) == 0, "zero room no bytes");
    check(rk_bytes(0, out, 32, 0) == 0, "null event no bytes");
    check(rk_bytes(&ev, 0, 32, 0) == 0, "null out no bytes");

    fresh_pipe();
    FEED("k A -\n");
    check(rk_next(&ev) == 1 && ev.type == RK_KEY && ev.key == RK_K_A &&
          ev.mods == RK_MOD_SHIFT && rk_bytes(&ev, out, 32, 0) == 1 && out[0] == 'A',
          "parsed upper letter bytes");
    FEED("k A c\n");
    check(rk_next(&ev) == 1 && rk_bytes(&ev, out, 32, 0) == 1 && out[0] == 1,
          "parsed shift+ctrl letter bytes");
    FEED("k A a\n");
    check(rk_next(&ev) == 1 && rk_bytes(&ev, out, 32, 0) == 2 && out[0] == 27 && out[1] == 'A',
          "parsed alt+shift letter bytes");
    FEED("t bytes\n");
    check(rk_next(&ev) == 1 && rk_bytes(&ev, out, 32, 0) == 5 && memcmp(out, "bytes", 5) == 0,
          "parsed text bytes");
}

/* ---- two programs that open the pipe one after the other ------------------------------------------------------ */

static int app_child(int mode, int sync_w) {
    if (rk_open() != 0) _exit(2);
    if (rk_here() != 0) _exit(3);
    char c = 'x';
    if (write(sync_w, &c, 1) != 1) _exit(4);
    close(sync_w);
    int phase = 0, target = 2;
    for (int tries = 0; tries < 200 && phase < target; tries++) {
        struct pollfd pf = { rk_fd(), POLLIN, 0 };
        int pr = poll(&pf, 1, 50);
        if (pr < 0) _exit(5);
        if (pr == 0) continue;
        rk_event ev;
        while (rk_next(&ev)) {
            if (mode == 1) {
                if (phase == 0) {
                    if (ev.type != RK_ON || rk_here() != 1) _exit(10);
                    phase = 1;
                } else {
                    if (ev.type != RK_TEXT || strcmp(ev.text, "first") != 0 || rk_here() != 1)
                        _exit(11);
                    phase = 2;
                }
            } else {
                if (rk_here() != 1) _exit(12); /* it opened after "on": its first line tells it so */
                if (phase == 0) {
                    if (ev.type != RK_ON) _exit(13);
                    phase = 1;
                } else {
                    if (ev.type != RK_TEXT || strcmp(ev.text, "second") != 0) _exit(14);
                    phase = 2;
                }
            }
        }
    }
    if (phase != target) _exit(6);
    rk_close();
    if (rk_fd() != -1 || rk_here() != 0) _exit(7);
    _exit(0);
}

static int run_child_with_payload(int mode, const char *payload, const char *what) {
    int sp[2];
    if (pipe(sp) != 0) { check(0, what); return -1; }
    pid_t pid = fork();
    if (pid < 0) { check(0, what); close(sp[0]); close(sp[1]); return -1; }
    if (pid == 0) {
        close(sp[0]);
        return app_child(mode, sp[1]);
    }
    close(sp[1]);
    char c;
    ssize_t r = read(sp[0], &c, 1);
    close(sp[0]);
    if (r != 1) { waitpid(pid, 0, 0); check(0, what); return -1; }
    int fd = open(RK_PATH, O_WRONLY | O_NONBLOCK);
    if (fd < 0) { waitpid(pid, 0, 0); check(0, what); return -1; }
    const char *b = payload;
    size_t left = strlen(payload);
    while (left) {
        ssize_t w = write(fd, b, left);
        if (w > 0) { b += w; left -= (size_t)w; continue; }
        if (w < 0 && errno == EINTR) continue;
        break;
    }
    close(fd);
    int st = 0;
    waitpid(pid, &st, 0);
    int ok = left == 0 && WIFEXITED(st) && WEXITSTATUS(st) == 0;
    check(ok, what);
    return ok ? 0 : -1;
}

static void test_two_programs(void) {
    clear_pipe();
    run_child_with_payload(1, "on\nt first\n", "first program opens and reads");
    run_child_with_payload(2, "t second\n", "second program opens and reads");
}

static void test_writer_dies(void) {
    fresh_pipe();
    close(wfd);
    wfd = -1;
    fake_now = 500000;
    pid_t pid = fork();
    if (pid == 0) {
        int fd = open(RK_PATH, O_WRONLY);
        if (fd < 0) _exit(2);
        const char *s = "on\nt fromchild\n";
        if (write(fd, s, strlen(s)) != (ssize_t)strlen(s)) _exit(3);
        kill(getpid(), SIGKILL); /* dies without closing */
        _exit(4);
    }
    int st = 0;
    waitpid(pid, &st, 0);
    check(WIFSIGNALED(st) && WTERMSIG(st) == SIGKILL, "writer child killed");
    rk_event ev;
    check(rk_next(&ev) == 1 && ev.type == RK_ON, "writer died: on still read");
    check(rk_here() == 1, "here after writer died line");
    check(rk_next(&ev) == 1 && ev.type == RK_TEXT && strcmp(ev.text, "fromchild") == 0,
          "writer died: text still read");
    check(rk_next(&ev) == 0, "writer died: no EOF event or spin");
    struct pollfd pf = { rk_fd(), POLLIN, 0 };
    check(poll(&pf, 1, 50) == 0, "writer died: poll quiet");
    fake_now += 4999;
    check(rk_here() == 1, "writer died: 4999 ms here");
    fake_now += 1;
    check(rk_here() == 0, "writer died: 5000 ms gone");

    pid = fork();
    if (pid == 0) {
        int fd = open(RK_PATH, O_WRONLY);
        if (fd < 0) _exit(2);
        if (write(fd, "t half", 6) != 6) _exit(3);
        kill(getpid(), SIGKILL);
        _exit(4);
    }
    waitpid(pid, &st, 0);
    check(WIFSIGNALED(st) && WTERMSIG(st) == SIGKILL, "half-line writer child killed");
    check(rk_next(&ev) == 0, "half line from dead writer waits");
    wfd = open(RK_PATH, O_WRONLY | O_NONBLOCK);
    check(wfd >= 0, "new writer opens after old died");
    FEED(" line\n");
    check(rk_next(&ev) == 1 && ev.type == RK_TEXT && strcmp(ev.text, "half line") == 0,
          "new writer completes half line");
    check(rk_here() == 1, "new line after timeout revives between on/off");
}

/* ---- 100,000 random bytes ------------------------------------------------------------------------------------ */

static uint64_t rng_state = 0x9E3779B97F4A7C15ull;

static uint32_t rnd32(void) {
    rng_state ^= rng_state << 13;
    rng_state ^= rng_state >> 7;
    rng_state ^= rng_state << 17;
    return (uint32_t)(rng_state >> 32);
}

static int valid_utf8_text(const char *s, size_t len) {
    const unsigned char *u = (const unsigned char *)s;
    size_t i = 0;
    while (i < len) {
        unsigned b = u[i], cp;
        size_t need;
        if (b < 0x80) { cp = b; need = 1; }
        else if (b >= 0xC2 && b <= 0xDF) { cp = b & 0x1Fu; need = 2; }
        else if (b >= 0xE0 && b <= 0xEF) { cp = b & 0x0Fu; need = 3; }
        else if (b >= 0xF0 && b <= 0xF4) { cp = b & 0x07u; need = 4; }
        else return 0;
        if (i + need > len) return 0;
        for (size_t j = 1; j < need; j++) {
            if ((u[i + j] & 0xC0) != 0x80) return 0;
            cp = (cp << 6) | (u[i + j] & 0x3Fu);
        }
        if ((need == 2 && cp < 0x80) || (need == 3 && cp < 0x800) ||
            (need == 4 && cp < 0x10000) || cp > 0x10FFFF ||
            (cp >= 0xD800 && cp <= 0xDFFF)) return 0;
        if (cp < 0x20 || cp == 0x7F || (cp >= 0x80 && cp <= 0x9F)) return 0;
        i += need;
    }
    return len > 0;
}

static int valid_event(const rk_event *ev) {
    if (ev->type == RK_TEXT) {
        size_t len = 0;
        while (len < sizeof ev->text && ev->text[len]) len++;
        if (len == 0 || len >= sizeof ev->text) return 0;
        if (!valid_utf8_text(ev->text, len)) return 0;
        return ev->key == RK_K_NONE && ev->mods == 0;
    }
    if (ev->type == RK_KEY) {
        if (ev->key < RK_K_ENTER || ev->key > RK_K_Z) return 0;
        if (ev->mods & ~(RK_MOD_CTRL | RK_MOD_ALT | RK_MOD_SHIFT | RK_MOD_CMD)) return 0;
        return ev->text[0] == 0;
    }
    if (ev->type == RK_ON || ev->type == RK_OFF)
        return ev->key == RK_K_NONE && ev->mods == 0 && ev->text[0] == 0;
    return 0;
}

static int random_events;

static void receive_random_events(void) {
    rk_event ev;
    while (rk_next(&ev)) {
        random_events++;
        check(valid_event(&ev), "random event well formed");
    }
}

static void test_random_100k(void) {
    fresh_pipe();
    int done = 0, write_bad = 0;
    unsigned char buf[512];
    while (done < 100000 && !write_bad) {
        int chunk = 1 + (int)(rnd32() % 512u);
        if (chunk > 100000 - done) chunk = 100000 - done;
        for (int i = 0; i < chunk; i++) buf[i] = (unsigned char)(rnd32() & 0xFFu);
        int off = 0;
        while (off < chunk) {
            ssize_t w = write(wfd, buf + off, (size_t)(chunk - off));
            if (w > 0) { off += (int)w; done += (int)w; continue; }
            if (w < 0 && errno == EINTR) continue;
            if (w < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) {
                receive_random_events();
                continue;
            }
            write_bad = 1;
            check(0, "random write failed");
            break;
        }
        receive_random_events();
    }
    receive_random_events();
    check(done == 100000 && !write_bad, "100,000 random bytes fed");
    FEED("\nt alive\n");
    rk_event ev;
    int got = 0;
    for (int tries = 0; tries < 100 && !got; tries++) {
        if (rk_next(&ev)) {
            if (ev.type == RK_TEXT && strcmp(ev.text, "alive") == 0) got = 1;
        } else {
            struct pollfd pf = { rk_fd(), POLLIN, 0 };
            if (poll(&pf, 1, 10) <= 0) break;
        }
    }
    check(got, "valid line after random bytes");
}

int main(int argc, char **argv) {
    if (argc == 3 && !strcmp(argv[1], "env")) return test_env_dir(argv[2]);
    test_open_and_pipe();
    test_late_app();
    test_lines();
    test_names_and_mods();
    test_utf8_and_controls();
    test_line_limits();
    test_one_byte_pieces();
    test_clock_5s();
    test_open_answers_probes();
    test_empty_line_beat();
    test_rk_bytes_table();
    test_rk_bytes_misc();
    test_two_programs();
    test_writer_dies();
    test_random_100k();
    if (wfd >= 0) close(wfd);
    rk_close();
    printf("%d checks, %d failed\n", checks, failed);
    return failed ? 1 : 0;
}
