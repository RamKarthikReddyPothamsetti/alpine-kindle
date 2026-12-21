/* Tests for apps/undo.h (Cmd+Z, Cmd+Shift+Z). Self-written. Last line: "N checks, M failed". */
#include <stdio.h>
#include <stdlib.h>
#define UNDO_TEXT 512
#include "../undo.h"
static int checks, failed;
static void check(int c, const char *what) { checks++; if (!c) { failed++; if (failed < 20) printf("FAIL: %s\n", what); } }
static undo_hist u;
static char s[UNDO_TEXT];
static int len, cur;
static long long now;
static void start(const char *t) { strcpy(s, t), len = cur = (int)strlen(t), now = 1000, undo_reset(&u, s, len, cur); }
static void see(void) { undo_see(&u, s, len, cur, now); }
static void put(const char *t) { int n = (int)strlen(t); memmove(s + cur + n, s + cur, (size_t)(len - cur) + 1); memcpy(s + cur, t, (size_t)n); len += n, cur += n; }
static void cut(int from, int to) { memmove(s + from, s + to, (size_t)(len - to) + 1); len -= to - from, cur = from; }
static void type(const char *t) { for (; *t; t++) { char c[2] = {*t, 0}; put(c), now += 100, see(); } }
static void back(int n) { while (n--) cut(cur - 1, cur), now += 100, see(); }
static void z(const char *want, int at, const char *what) { undo_step(&u, s, &len, &cur, UNDO_TEXT, -1); if (strcmp(s, want) || cur != at || len != (int)strlen(s)) printf("  got \"%s\" at %d\n", s, cur); check(!strcmp(s, want) && cur == at && len == (int)strlen(s), what); see(); }
static void y(const char *want, int at, const char *what) { undo_step(&u, s, &len, &cur, UNDO_TEXT, 1); if (strcmp(s, want) || cur != at) printf("  got \"%s\" at %d\n", s, cur); check(!strcmp(s, want) && cur == at, what); see(); }
static void steps(void) {
    start(""); type("one two three");
    z("one two ", 8, "a word is a step"); z("one ", 4, "the next word"); z("", 0, "the first"); z("", 0, "nothing is left");
    y("one ", 4, "redo"); y("one two ", 8, "redo 2"); y("one two three", 13, "redo 3"); y("one two three", 13, "no more to redo");
    z("one two ", 8, "undo again"); type("x"); y("one two x", 9, "a new change ends the redo"); z("one two ", 8, "undo the new one"); z("one ", 4, "and the older one");
    start("abcdef"); back(3); z("abcdef", 6, "a run of Backspace is one step");
    start("abcdef"); cut(2, 5); see(); z("abcdef", 6, "a range comes back, the cursor too");
    start("abcdef"); cur = 2, see(); for (int i = 0; i < 2; i++) cut(2, 3), now += 50, see(); z("abcdef", 2, "a run of Del");
    start("teh"); cut(1, 3); put("he "); see(); z("teh", 3, "autocorrect: the word as typed"); y("the ", 4, "and corrected again");
    start(""); type("ab"); now += 5000; type("cd"); z("ab", 2, "a pause begins a step"); z("", 0, "before the pause");
    start(""); type("ab"); cur = 0, see(); type("c"); z("ab", 0, "a moved cursor begins a step"); z("", 0, "before the move");
    start("aaa"); cur = 1, see(); put("a"); now += 9, see(); check(u.r[0].at == 1, "equal letters: the place is the cursor's"); z("aaa", 1, "and it comes back there");
    start("aaaa"); cur = 3, see(); cut(1, 3); see(); z("aaaa", 3, "equal letters, a range");
    start("x"); undo_join(&u); put("one two\nthree "); see(); now += 4000; put("four"); see(); undo_split(&u); type("!"); z("xone two\nthree four", 19, "after a paste"); z("x", 1, "a paste in pieces is one step");
    start("h\xc3\xa9"); cut(1, 3); put("\xc3\xa8"); see(); check(u.r[0].out == 2 && u.r[0].in == 2, "whole letters only"); z("h\xc3\xa9", 3, "an accent comes back");
    start("abc"); s[0] = 'X'; check(!undo_step(&u, s, &len, &cur, UNDO_TEXT, -1), "nothing to undo"); start("abc"); type("d"); s[0] = 'X'; check(!undo_step(&u, s, &len, &cur, UNDO_TEXT, -1) && s[0] == 'X', "an unseen change: the text is left alone");
    start("abc"); type("d"); int l = len; check(!undo_step(&u, s, &l, &cur, 3, -1) , "never past the buffer");
    start("abc"); undo_reset(&u, s, len, 99); check(u.cur == 3, "undo_reset clamps cur above len");
    start("abc"); undo_reset(&u, s, len, -5); check(u.cur == 0, "undo_reset clamps cur below zero");
    start("abc"); cur = 99; see(); check(u.cur == 3, "undo_see clamps cur above len");
    start("abc"); cur = 99; check(!undo_step(&u, s, &len, &cur, UNDO_TEXT, -1) && cur == 3, "undo_step clamps cur even with nothing to do");
}
/* Random edits of every kind. Going back passes only texts that were there, ends at the first (or where the history begins), and redo leads to the last. */
static void fuzz(int seed) {
    static char seen[600][UNDO_TEXT];
    srand((unsigned)seed); start(seed % 3 ? "" : "some text to begin with\nand \xc3\xa9 more");
    int n = 0; strcpy(seen[n++], s);
    for (int k = 0; k < 550; k++) {
        int r = rand() % 10;
        now += rand() % 12 ? 80 : 3000;
        if (r < 5 && len < UNDO_TEXT - 8) { static const char *a[] = {"a", "a", "b", " ", "\n", "\xc3\xa9", "\xf0\x9f\x98\x80"}; put(a[rand() % 7]); }
        else if (r < 6 && cur) { int p = cur - 1; while (p && ((unsigned char)s[p] & 0xC0) == 0x80) p--; cut(p, cur); }
        else if (r < 7 && len) { int p = rand() % len, q = p + rand() % (len - p); while (p && ((unsigned char)s[p] & 0xC0) == 0x80) p--; while (q < len && ((unsigned char)s[q] & 0xC0) == 0x80) q++; if (q > p) cut(p, q); if (rand() % 2 && len < UNDO_TEXT - 40) put("a longer thing"); }
        else if (r < 8) { cur = rand() % (len + 1); while (cur && ((unsigned char)s[cur] & 0xC0) == 0x80) cur--; }
        see(); strcpy(seen[n++], s);
        if (r == 9 && u.pos) { undo_step(&u, s, &len, &cur, UNDO_TEXT, rand() % 3 ? -1 : 1); int ok = 0; for (int i = 0; i < n && !ok; i++) ok = !strcmp(seen[i], s); check(ok, "a step leads to a text that was there"); strcpy(seen[n - 1], s); }
        check(u.used <= UNDO_POOL && u.n <= UNDO_STEPS && cur <= len && len == (int)strlen(s), "in bounds");
    }
    while (undo_step(&u, s, &len, &cur, UNDO_TEXT, 1)) {}
    char end[UNDO_TEXT]; strcpy(end, s);
    int m = u.n, back_n = 0, ok = 1;
    while (undo_step(&u, s, &len, &cur, UNDO_TEXT, -1)) { back_n++; int f = 0; for (int i = 0; i < n && !f; i++) f = !strcmp(seen[i], s); ok &= f; }
    check(ok && back_n == m, "every step back is a text that was there");
    if (m < UNDO_STEPS - 1 && u.used < UNDO_POOL / 2) check(!strcmp(s, seen[0]), "all the way back is the first text");
    while (undo_step(&u, s, &len, &cur, UNDO_TEXT, 1)) {}
    check(!strcmp(s, end), "all the way forward is the last text");
}
static void full(void) { /* a long evening: the oldest steps go, the rest still works */
    start("");
    for (int k = 0; k < 3000; k++) { if (len > 400) cut(0, len), see(); cur = len; put(k % 2 ? "word " : "x"); now += 4000; see(); }
    char end[UNDO_TEXT]; strcpy(end, s);
    int b = 0, f = 0;
    while (undo_step(&u, s, &len, &cur, UNDO_TEXT, -1)) b++;
    while (undo_step(&u, s, &len, &cur, UNDO_TEXT, 1)) f++;
    check(b > 50 && b == f && !strcmp(s, end), "a full history");
}
int main(void) {
    steps(); for (int i = 0; i < 300; i++) fuzz(i); full();
    printf("%d checks, %d failed\n", checks, failed);
    return failed != 0;
}
