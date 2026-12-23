/* A talk as one text (talk.c): what stands where, what an answer that grows does to the rows before it, and that nothing is painted beside its place. "N checks, M failed" */
#include "../talk.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static int checks, failed;
static void ok(int good, const char *what) { checks++; if (!good) failed++, printf("FAILED: %s\n", what); }
static talk k;
static int add(int look, const char *s) { return talk_add(&k, look, s, (int)strlen(s)); }
static int says(const char *s) { static char b[TEXT_MOST + 1]; text_read(&k.t, 0, k.t.len, b, sizeof b); return !strcmp(b, s); }
static unsigned char *dots;
static paper strip_at(int y, int h) { return (paper){dots + 1072 * y, 1072, h, 1072, {0, 0, 1072, h}}; }
static paper sheet(int h) { dots = realloc(dots, (size_t)1072 * (size_t)h), memset(dots, 255, (size_t)1072 * (size_t)h); return strip_at(0, h); }
static long ink(int x0, int y0, int x1, int y1) { long n = 0; for (int y = y0; y < y1; y++) for (int x = x0; x < x1; x++) n += dots[y * 1072 + x] < 128; return n; }

int main(void) {
    kit_open(getenv("INK_FONTS") ? getenv("INK_FONTS") : "");
    ok(talk_open(&k, TEXT_MOST), "it opens");
    paper p = sheet(600);
    talk_draw(&k, &p, 56, 0, 0, 600), ok(!ink(0, 0, 1072, 600) && !talk_aside(&k, 0), "nothing is said yet: nothing is painted");
    add(TALK_QUOTE, "\u201Cbread\u201D\nBooks"), add(TALK_ASKED, "Why did it rise so slowly?"), add(TALK_SAYS, "# In short\nBecause.\n## no heading\n#nor this");
    ok(says("\u201Cbread\u201D\nBooks\nWhy did it rise so slowly?\n\nIn short\nBecause.\n## no heading\n#nor this"), "the passage and the question are one bubble, a heading loses its sign");
    ok(k.runs == 5 && k.run[0].look == TALK_QUOTE && k.run[1].look == TALK_ASKED && k.run[3].look == TALK_HEAD && k.run[4].look == TALK_SAYS, "passage, question, answer, its heading, the rest");
    int aside = talk_aside(&k, 0);
    ok(aside > 300 && talk_aside(&k, 1) == aside && talk_aside(&k, 2) == aside, "all rows of a bubble begin at the same place, at the right"), ok(!talk_aside(&k, 4) && !talk_aside(&k, -1) && !talk_aside(&k, 999), "an answer begins at the left");
    int rows = talk_rows(&k);
    talk_draw(&k, &p, 56, 40, 0, 560), ok(ink(56 + aside, 40, 1040, 40 + 3 * TALK_ROW) > 800 && !ink(0, 40, 400, 40 + 3 * TALK_ROW) && ink(56, 40 + 4 * TALK_ROW, 400, 40 + 5 * TALK_ROW) > 200 && !ink(1040, 0, 1072, 600), "painted there, and nothing beside it");
    /* the same in two halves, as Ink asks for strips */
    unsigned char *whole = malloc(1072 * 600);
    memcpy(whole, dots, 1072 * 600), p = sheet(600);
    paper a = strip_at(0, 250), b = strip_at(250, 350);
    talk_draw(&k, &a, 56, 40, 0, 210), talk_draw(&k, &b, 56, 40 - 250, 210, 560);
    ok(!memcmp(whole, dots, 1072 * 600), "in two strips: the same dots"), free(whole);
    /* an answer that grows */
    add(TALK_ASKED, "And?"), add(TALK_SAYS, "");
    int before = k.t.len, was = talk_rows(&k), at, to, shift;
    char s[4000] = "";
    text_news(&k.t, &at, &to, &shift);
    for (int i = 0; i < 200; i++) {
        int n = (int)strlen(s);
        snprintf(s + n, sizeof s - (size_t)n, i % 40 ? "word%d " : "\n# Part %d\n", i);
        talk_answer(&k, s, (int)strlen(s));
        if (text_news(&k.t, &at, &to, &shift) && at < was - 1) { ok(0, "an answer that grows touches the rows before it"); break; }
    }
    ok(k.run[k.runs - 1].look == TALK_SAYS && talk_rows(&k) > was + 10, "it grows"), ok(k.runs == 5 + 2 + 5 * 2, "its headings are counted once, however often it is told");
    talk_answer(&k, "Short", 5), ok(k.t.len == before + 5 && talk_rows(&k) == was, "and it may become shorter"), ok(rows < was, "what stood before is still there");
    /* limits */
    talk_clear(&k), ok(!k.runs && says(""), "cleared");
    int many = 0;
    while (many < 5000 && add(many % 2 ? TALK_SAYS : TALK_ASKED, "x")) many++;
    ok(many == TALK_RUNS, "it takes as many as it can and then says no"), ok(talk_rows(&k) >= many, "all of them stand there");
    talk_clear(&k), add(TALK_ASKED, "Many headings, please");
    static char heads[24000];
    for (int i = 0, n = 0; i < 2000; i++) n += snprintf(heads + n, sizeof heads - (size_t)n, "# H%d\nx\n", i % 100);
    ok(talk_add(&k, TALK_SAYS, heads, (int)strlen(heads)) && k.runs <= TALK_RUNS - TALK_TURNS + 1, "2000 headings: the last ones look like text");
    static char shown[TEXT_MOST + 1];
    text_read(&k.t, 0, k.t.len, shown, sizeof shown), ok(!strstr(shown, "# "), "none of them shows its mark");
    for (many = 0; many < 100 && add(many % 2 ? TALK_SAYS : TALK_ASKED, "x");) many++;
    ok(many == 100, "and there is room for what is said after them");
    talk_clear(&k);
    static char big[TEXT_MOST + 100];
    memset(big, 'a', sizeof big), ok(!talk_add(&k, TALK_SAYS, big, sizeof big), "more than fits: it says no"), ok(add(TALK_NOTE, "Stopped."), "and goes on");
    talk_close(&k), free(dots);
    printf("%d checks, %d failed\n", checks, failed);
    return failed > 0;
}
