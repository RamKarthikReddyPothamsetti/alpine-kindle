/* Mac-side test of the picture receiver and unpacker in lab.c.
 * cc -fsanitize=address,undefined -o /tmp/t test_frames.c && /tmp/t */
#define LAB_TEST
#include "lab.c"
static uint8_t pic[3][PIC], stream[4 * (PIC + 4) + 4096], out[H * 1088];
static int put(int at, const void *p, int n) { memcpy(stream + at, p, n); return at + n; }
static int run(int len, int chunk, int *order) { /* feeds in chunks, returns how many whole pictures matched */
    static frames f; memset(&f, 0, sizeof f);
    int seen = 0;
    for (int at = 0; at < len;) {
        int n = chunk ? chunk : 1 + rand() % 70000; if (n > len - at) n = len - at;
        for (int used = 0, done; used < n;) {
            used += frames_feed(&f, stream + at + used, n - used, &done);
            if (done) { order[seen] = -1; for (int i = 0; i < 3; i++) if (!memcmp(f.pic, pic[i], PIC)) order[seen] = i; seen++; }
        }
        at += n;
    }
    return seen;
}
static int fails;
static void check(const char *what, int ok) { printf("%s  %s\n", ok ? "pass" : "FAIL", what); fails += !ok; }
int main(void) {
    int o[8], n, len;
    srand(7);
    for (int i = 0; i < 3; i++) for (int j = 0; j < PIC; j++) pic[i][j] = rand();
    len = 0; for (int i = 0; i < 3; i++) { len = put(len, MAGIC, 4); len = put(len, pic[i], PIC); }
    int all = 1; for (int k = 0; k < 200; k++) { n = run(len, 0, o); all &= n == 3 && o[0] == 0 && o[1] == 1 && o[2] == 2; }
    check("three pictures in random pieces, 200 times", all);
    n = run(put(0, stream, PIC + 4), 1, o); check("one byte at a time", n == 1 && o[0] == 0);
    len = put(0, "LLALABLAB", 9); len = put(len, MAGIC, 4); len = put(len, pic[1], PIC);
    n = run(len, 0, o); check("near-miss bytes before the start", n == 1 && o[0] == 1);
    len = put(0, MAGIC, 4); len = put(len, pic[0], PIC - 1); n = run(len, 0, o); check("picture one byte short is not shown", n == 0);
    check("empty input", run(0, 5, o) == 0);
    spread_init(); memset(out, 0x55, sizeof out); memset(pic[0], 0, PIC); pic[0][0] = 0x80; pic[0][PIC - 1] = 0x01;
    unpack(pic[0], out, H, 1088);
    check("top-left and bottom-right dots land in place", out[0] == 0 && out[1] == 255 && out[(H - 1) * 1088 + W - 1] == 0 && out[(H - 1) * 1088 + W - 2] == 255);
    check("nothing drawn past the right edge", out[W] == 0x55 && out[1087] == 0x55);
    return fails != 0;
}
