/* link_test.c: whatever bytes come from the computer, in whatever pieces, link.c gives only whole lines and pictures that fit, or ends the line. Ends with "N checks, M failed". */
#include "../link.h"
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>
static int checks, failed;
static void ok(int good, const char *what, int i) { checks++; if (!good) failed++, printf("FAILED: %s (%d)\n", what, i); }
static web_link l;
static int lines, frames;
/* Gives it these bytes, `piece` at a time (0: of all lengths). 1: the line holds. */
static int feed(const char *s, int n, int piece) {
    int p[2];
    if (socketpair(AF_UNIX, SOCK_STREAM, 0, p)) exit(1);
    fcntl(p[0], F_SETFL, O_NONBLOCK), link_close(&l), l.fd = p[0], l.state = LINK_ON, lines = frames = 0;
    for (int at = 0, k; at < n && !l.broken; at += k) {
        k = piece ? piece : 1 + rand() % (rand() % 4 ? 9 : 3000);
        if (k > n - at) k = n - at;
        if (write(p[1], s + at, (size_t)k) != k) exit(1);
        while (link_read(&l)) for (int got; (got = link_next(&l));) {
            if (got == LINK_A_LINE) { lines++, l.rows_come = !strncmp(l.line, "ahead ", 6); continue; }
            frames++, ok(l.pic.x >= 0 && l.pic.y >= 0 && l.pic.x + l.pic.w <= VIEW_W && l.pic.y + l.pic.h <= VIEW_H && l.pic.got == l.pic.w / 8 * l.pic.h, "a picture fits", at);
        }
    }
    close(p[1]);
    return !l.broken;
}
static char big[400000];
static int raw(char *to, const char *head, int bytes) { int n = snprintf(to, 500, "%s", head); memset(to + n, 0x55, (size_t)bytes); return n + bytes; }
static void good(const char *head, int bytes, int want_lines, int want_frames) {
    int n = raw(big, head, bytes);
    for (int piece = 0; piece < 4; piece++) ok(feed(big, n, piece) && lines == want_lines && frames == want_frames && !link_half(&l), head, piece);
}
static void bad(const char *head, int bytes) { int n = raw(big, head, bytes); for (int piece = 0; piece < 3; piece++) ok(!feed(big, n, piece), head, piece); }
int main(void) {
    good("ok\nsay Hi\xC3\xA9 \xE2\x82\xAC \xF0\x9F\x98\x80\n\n", 0, 3, 0), good("frame 7 0 0 8 8 raw 8\n", 8, 0, 1), good("frame 7 1064 1447 8 1 raw 1\n", 1, 0, 1), good("ahead 1 0\nframe 0 0 0 1072 2 raw 268\n", 268, 1, 1);
    good("frame 1 0 0 1072 1 pb 4\n\x81\x55\xFB\x55", 0, 0, 1), good("frame 1 0 0 1072 1 pb 6\n\x80\x81\x55\x80\xFB\x55", 0, 0, 1);
    bad("frame 1 0 0 1072 1449 pb 10\n", 0), bad("frame 1 8 0 1072 8 pb 10\n", 0), bad("frame 1 4 0 8 8 raw 8\n", 8), bad("frame 1 0 0 12 8 raw 8\n", 8), bad("frame 1 0 0 1072 1 raw 133\n", 133), bad("frame 1 0 1447 1072 2 raw 268\n", 268);
    bad("frame 0 0 0 1072 1 raw 134\n", 134), bad("ahead 1 0\ntitle x\n", 0), bad("ahead 1 0\nframe 3 0 0 1072 1 raw 134\n", 134), bad("ahead 1 0\nframe 0 0 8 1072 1 raw 134\n", 134), bad("ahead 1 0\nframe 0 0 0 8 1 raw 1\n", 1);
    bad("frame 1 0 0 1072 1 pb 2\n\x81\x55", 0), bad("frame 1 0 0 1072 1 pb 4\n\x81\x55\x81\x55", 0), bad("frame 1 0 0 1072 1 pb 5\n\x81\x55\xFB\x55\x05", 0), bad("frame 1 0 0 8 1 pb 9999\n", 0), bad("frame 1 0 0 8 8 raw 0\n", 0);
    bad("frame -1 0 0 8 8 raw 8\n", 8), bad("frame 1 0 0 8 8 raw 99999999999\n", 8), bad("frame 1 0 0 8 8 gif 8\n", 8), bad("frame 1 0 0 0 8 raw 0\n", 0), bad("frame 1 0 0 8 8 raw 8 9\n", 8), bad("frame 1 0 0 8 8\n", 0);
    bad("title \xFF\n", 0), bad("title \xC0\xAF\n", 0), bad("title \xED\xA0\x80\n", 0), bad("title \xE2\x82\n", 0), bad("title \xF4\x90\x80\x80\n", 0);
    memset(big, 'x', 5000), ok(!feed(big, 5000, 0), "a line without an end", 0), big[4095] = '\n', ok(feed(big, 4096, 0) && lines == 1, "the longest line", 0);
    ok(feed("a\x07 b\n", 5, 0) && !strcmp(l.line, "a  b"), "signs that do things are blanks", 0);
    for (int i = 0; i < 20000; i++) { /* broken copies of a true stream */
        int n = snprintf(big, 500, "title Example\nplace 1 0 900 0 0\nframe 1 0 0 1072 1 pb 4\n\x81\x55\xFB\x55"), m;
        m = n + snprintf(big + n, 500, "ahead 1 0\nframe 0 0 0 1072 1 raw 134\n"), memset(big + m, 0x33, 134), m += 134;
        for (int k = 1 + rand() % 5; k; k--) big[rand() % m] = rand() % 3 ? (char)(rand() % 256) : (char)('0' + rand() % 10);
        feed(big, m, 0);
    }
    const char *s = "12 7";
    ok(link_number(&s) == 12 && link_number(&s) == 7 && !*s, "numbers", 0), s = "1234567890", ok(link_number(&s) < 0, "a number too long", 0), s = "-1", ok(link_number(&s) < 0, "below nothing", 0), s = "", ok(link_number(&s) < 0, "none", 0);
    printf("%d checks, %d failed\n", checks, failed);
    return failed > 0;
}
