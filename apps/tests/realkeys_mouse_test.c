/* Tests for the mouse lines of apps/realkeys.h (apps/SPEC-mackeys.md section 3.1): m DX DY, b 1, b 0, w DY. Last line: "N checks, M failed". */
#include "../realkeys.h"
static int checks, failed;
static void check(int c, const char *what) { checks++; if (!c) { failed++; printf("FAIL: %s\n", what); } }
/* A line that must give this event; the numbers are dx, dy, down. */
static void ok(const char *line, int type, int dx, int dy, int down) {
    rk_event ev;
    int got = rk_parse_line(line, (int)strlen(line), &ev);
    check(got == 1 && (int)ev.type == type && ev.dx == dx && ev.dy == dy && ev.down == down, line);
}
static void bad(const char *line) {
    rk_event ev;
    check(rk_parse_line(line, (int)strlen(line), &ev) == 0, line);
}
int main(void) {
    ok("m 3 -4", RK_MOVE, 3, -4, 0);
    ok("m -12 0", RK_MOVE, -12, 0, 0);
    ok("m 999999 -999999", RK_MOVE, 999999, -999999, 0);
    ok("b 1", RK_BUTTON, 0, 0, 1);
    ok("b 0", RK_BUTTON, 0, 0, 0);
    ok("w 7", RK_WHEEL, 0, 7, 0);
    ok("w -120", RK_WHEEL, 0, -120, 0);
    const char *no[] = {"m", "m ", "m 1", "m 1 ", "m 1  2", "m 1 2 3", "m a b", "m 1 b", "m +1 2", "m 1000000 0", "m 0 1000000", "m 1.5 2", "m - 2", "m -", "m 1\t2",
                        "b", "b ", "b 2", "b -1", "b 01", "b 1 ", "b 10", "b x", "w", "w ", "w 1 2", "w 1.5", "w x", "w +3", "w 1000000", "M 1 2", "mm 1 2", "m1 2", "x 1 2"};
    for (unsigned i = 0; i < sizeof no / sizeof *no; i++) bad(no[i]);
    /* Through the pipe: in order with keys, with on and off. */
    char dir[200];
    snprintf(dir, sizeof dir, "%s/rkmouse-%d", getenv("RK_TMP") ? getenv("RK_TMP") : ".", (int)getpid());
    check(mkdir(dir, 0700) == 0, "tmp dir");
    setenv("INK_SESSION_DIR", dir, 1);
    check(rk_open() == 0, "open");
    int w = open(rk_path_, O_WRONLY | O_NONBLOCK);
    const char *lines = "on\nm 5 6\nb 1\nt a\nm 1 1\nb 0\nw -3\noff\nm 1\nb 5\n";
    check(write(w, lines, strlen(lines)) == (ssize_t)strlen(lines), "write");
    rk_event ev;
    int want[] = {RK_ON, RK_MOVE, RK_BUTTON, RK_TEXT, RK_MOVE, RK_BUTTON, RK_WHEEL, RK_OFF};
    for (unsigned i = 0; i < sizeof want / sizeof *want; i++) check(rk_next(&ev) == 1 && (int)ev.type == want[i], "order in the pipe");
    check(rk_next(&ev) == 0, "bad lines dropped, then nothing");
    close(w);
    rk_close();
    unlink(rk_path_), rmdir(dir);
    printf("%d checks, %d failed\n", checks, failed);
    return failed != 0;
}
