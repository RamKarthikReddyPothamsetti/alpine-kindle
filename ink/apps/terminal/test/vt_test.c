/* vt_test.c: what a program writes, and what is then on the screen. No process, no socket. Ends with "N checks, M failed". */
#include "vt.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int checks, failed;
static void ok(int good, const char *what) { checks++; if (!good) failed++, printf("FAILED: %s\n", what); }

typedef struct { vt_shell t; shell_view *v; char said[4096]; int n; } one;
static void heard(const char *b, size_t n, void *me) { one *o = me; if (o->n + (int)n < (int)sizeof o->said) memcpy(o->said + o->n, b, n), o->n += (int)n, o->said[o->n] = 0; }
static one *begin(int rows) {
    one *o = calloc(1, sizeof *o);
    o->v = malloc(sizeof *o->v), memset(o->v, 0xEE, sizeof *o->v); /* what nobody wrote must not be taken for empty */
    ok(vt_open(&o->t, o->v, rows, 80, heard, o), "a screen opens");
    return o;
}
static void end(one *o) { vt_close(&o->t), free(o->v), free(o); }
static void feed(one *o, const char *s) { vt_feed(&o->t, s, strlen(s)); }
static const cell *row_of(one *o, int64_t n) { return o->v->line[n % LINES]; }
static int is(one *o, int64_t n, const char *want) { /* plain letters; '?' for all others */
    char s[COLS + 1];
    int k = 0;
    for (int i = 0; i < COLS; i++) { uint32_t c = row_of(o, n)[i].c & CELL_LETTER; s[i] = c > 126 ? '?' : c ? (char)c : ' '; if (c) k = i + 1; }
    s[k] = 0;
    if (!strcmp(s, want)) return 1;
    printf("   line %lld is \"%s\", not \"%s\"\n", (long long)n, s, want);
    return 0;
}
static int has(one *o, const char *want) { /* somewhere on the screen */
    for (int r = 0; r < o->v->rows; r++) {
        char s[COLS + 1];
        for (int i = 0; i < COLS; i++) { uint32_t c = row_of(o, o->v->hist + r)[i].c & CELL_LETTER; s[i] = c > 126 ? '?' : c ? (char)c : ' '; }
        s[COLS] = 0;
        if (strstr(s, want)) return 1;
    }
    return 0;
}
static char *file(const char *dir, const char *name, size_t *n) {
    char path[300];
    snprintf(path, sizeof path, "%s/%s", dir, name);
    FILE *f = fopen(path, "rb");
    char *b = calloc(1, 1 << 20);
    *n = f ? fread(b, 1, 1 << 20, f) : 0;
    if (f) fclose(f);
    ok(*n > 1000, name);
    return b;
}

static void letters_and_colours(void) {
    one *o = begin(24);
    feed(o, "plain \033[1mbold\033[0m \033[4munder\033[0m \033[7minverse\033[0m \033[91mred\033[32mgreen\033[90mgrey\033[0m \033[44mon blue\033[0m \033[38;2;120;150;130mrgb\033[38;5;255mlight\033[0m\r\n");
    feed(o, "\346\261\211 e\314\201 \xF0\x9F\x98\x80|\r\n");      /* a wide letter, an accent on its own, a small picture */
    feed(o, "a\xFF" "b\xC3" "c\xE2\x82" "d\r\nnext"), vt_publish(&o->t);
    const cell *l = row_of(o, 0);
    ok(is(o, 0, "plain bold under inverse redgreengrey on blue rgblight"), "the letters are there");
    ok(!(l[0].c >> 21) && l[6].c >> 21 == CELL_BOLD >> 21 && l[11].c >> 21 == CELL_UNDER >> 21 && l[17].c >> 21 == CELL_INVERSE >> 21, "bold, underlined, inverse");
    ok(!(l[25].c & CELL_PALE) && l[28].c & CELL_PALE && l[33].c & CELL_PALE, "red is ink, green and grey are pale");
    ok(l[38].c & CELL_FILL && l[40].c & CELL_FILL && !(l[37].c & CELL_FILL) && l[46].c & CELL_PALE && !(l[49].c & CELL_PALE), "a coloured ground is grey; other colours by how light they are");
    l = row_of(o, 1);
    ok((l[0].c & CELL_LETTER) == 0x6C49 && l[0].c & CELL_WIDE && l[1].c & CELL_TAIL && !(l[2].c & CELL_LETTER), "a wide letter takes two places");
    ok((l[3].c & CELL_LETTER) == 'e' && l[3].more == 0x301 && (l[5].c & CELL_LETTER) == 0x1F600 && (l[7].c & CELL_LETTER) == '|', "an accent sits on its letter; a small picture is wide");
    ok(is(o, 2, "a?b?c?d") && is(o, 3, "next"), "broken UTF-8 breaks nothing else");
    ok(o->v->cur_row == 3 && o->v->cur_col == 4 && o->v->cur_on, "the cursor");
    feed(o, "\033[?25l"), vt_publish(&o->t), ok(!o->v->cur_on, "a program hides it");
    end(o);
}
static void back_lines(void) {
    one *o = begin(20);
    char s[40];
    for (int i = 0; i < 5000; i++) snprintf(s, sizeof s, "%sline %d", i ? "\r\n" : "", i), feed(o, s);
    vt_publish(&o->t);
    ok(o->v->hist == 4980 && o->v->first == 2980, "2,000 lines are kept before the screen");
    ok(is(o, 2980, "line 2980") && is(o, 4979, "line 4979") && is(o, 4980, "line 4980") && is(o, 4999, "line 4999"), "and they are the right ones");
    ok(is(o, 2980 - SPARE, "line 2580"), "older ones can still be read for a while");
    vt_size(&o->t, 38, 80, -1, 0), vt_publish(&o->t);
    ok(o->v->hist == 4962 && o->v->rows == 38 && is(o, 4962, "line 4962") && is(o, 4999, "line 4999") && o->v->cur_row == 37, "a larger screen takes lines back");
    vt_size(&o->t, 21, 80, -1, 0), vt_publish(&o->t);
    ok(o->v->hist == 4979 && is(o, 4979, "line 4979") && is(o, 4999, "line 4999") && o->v->cur_row == 20, "a smaller one gives them away again");
    feed(o, "\033[H\033[2J\033[3J"), vt_publish(&o->t), ok(o->v->first == o->v->hist && o->v->cleared == 1, "\"clear\" takes the old lines, too");
    end(o);
    o = begin(38), feed(o, "one\r\ntwo\r\n$ "), vt_size(&o->t, 21, 80, -1, 0), vt_publish(&o->t);
    ok(!o->v->hist && is(o, 0, "one") && o->v->cur_row == 2, "nearly empty: nothing leaves the screen when it gets smaller");
    end(o);
}
static char *letters_of(one *o, int64_t a, int64_t b) { /* lines a to b as one text, joined where they go on */
    char *s = malloc((size_t)(b - a) * (COLS + 1) + 1), *e = s;
    for (int64_t n = a; n < b; n++) {
        char *keep = e;
        for (int i = 0; i < o->v->cols; i++) { uint32_t c = row_of(o, n)[i].c & CELL_LETTER; *e++ = c > 126 ? '?' : c ? (char)c : ' '; if (c) keep = e; }
        if (!(row_of(o, n)[0].c & CELL_ON)) e = keep, *e++ = '\n';
    }
    return *e = 0, s;
}
/* The page is turned: lines that were too long are broken anew, those that were only full are not joined, and everything comes back as it was. */
static void turned(void) {
    one *o = begin(38);
    char s[400], full[81];
    memset(full, '=', 80), full[80] = 0;
    for (int i = 0; i < 300; i++) snprintf(s, sizeof s, "line %d %.*s end\r\n", i, i % 4 * 45, "of words that take more than a single line of the page, whichever way he holds it, and even some more than that, so that three are needed"), feed(o, s);
    feed(o, full), feed(o, "\r\nafter the rule\r\n$ "), vt_publish(&o->t);
    char *was = letters_of(o, o->v->first, o->v->hist + 38), *now;
    int64_t first = o->v->first, hist = o->v->hist, look = first + 200;
    cell there[4];
    memcpy(there, row_of(o, look) + 3, sizeof there);
    vt_size(&o->t, 27, 109, look, 3), vt_publish(&o->t), now = letters_of(o, o->v->first, o->v->hist + 27);
    ok(o->v->cols == 109 && o->v->rows == 27 && !strncmp(was, now, strlen(was) - 60) && strstr(now, "after the rule\n$\n"), "turned, the text is the same, also a full line and what follows it"), free(now);
    ok(o->v->hist + 27 < hist + 38, "and takes fewer lines"), ok(!memcmp(there, row_of(o, o->v->at_line) + o->v->at_col, sizeof there), "it is known where the letter he looked at stands now");
    ok(is(o, o->v->hist + o->v->cur_row, "$") && o->v->cur_col == 2, "the cursor stands where it was");
    vt_size(&o->t, 38, 80, o->v->at_line, o->v->at_col), vt_publish(&o->t), now = letters_of(o, o->v->first, o->v->hist + 38);
    ok(!strcmp(was, now) && o->v->hist == hist && o->v->at_line == look && o->v->at_col == 3, "turned back, everything is as it was"), free(now);
    vt_size(&o->t, 21, 80, -1, 0), vt_size(&o->t, 11, 109, -1, 0), vt_size(&o->t, 27, 109, -1, 0), vt_size(&o->t, 38, 80, -1, 0), vt_publish(&o->t), now = letters_of(o, o->v->first, o->v->hist + 38);
    ok(!strcmp(was, now), "also with the keyboard in between"), free(now), free(was);
    feed(o, "\033[H\033[2J$ "), vt_size(&o->t, 27, 109, -1, 0), vt_publish(&o->t), ok(is(o, o->v->hist, "$"), "a cleared screen stays clear"), end(o);
    o = begin(38);
    for (int i = 0; i < 2500; i++) snprintf(s, sizeof s, "%d %s\r\n", i, full), feed(o, s); /* two lines each: more than is kept */
    vt_size(&o->t, 27, 109, -1, 0), vt_size(&o->t, 38, 80, o->t.first, 0), vt_publish(&o->t), ok(o->v->hist - o->v->first <= BACK && o->v->at_line >= o->v->first && has(o, "2499 ="), "never more lines than there is room for"), end(o);
}
static void recordings(const char *dir) {
    size_t n;
    char *b = file(dir, "vim.rec", &n);
    one *o = begin(38);
    vt_feed(&o->t, "before\r\n", 8), vt_feed(&o->t, b, n), vt_publish(&o->t);
    ok(o->v->alt && has(o, "#include <stdio.h>") && has(o, "new line here") && has(o, "for (int i = 0; i < 10; i++)") && has(o, "~"), "vim");
    int keyword = 0, found = 0;
    for (int r = 0; r < 7; r++) for (int c = 0; c < COLS; c++) keyword += !!(row_of(o, o->v->hist + r)[c].c & CELL_PALE), found += !!(row_of(o, o->v->hist + r)[c].c & (CELL_FILL | CELL_INVERSE));
    ok(keyword >= 4 && found >= 3, "its colours, and what it found");
    o->n = 0, vt_paste(&o->t, 1), vt_text(&o->t, "x"), vt_paste(&o->t, 0), ok(!strcmp(o->said, "\033[200~x\033[201~"), "it asked to be told what is pasted");
    o->n = 0, vt_wheel(&o->t, 2, 5, 5), ok(!strcmp(o->said, "\033OB\033OB"), "without the mouse, scrolling is arrow keys, as it wants them");
    vt_size(&o->t, 21, 80, -1, 0), vt_publish(&o->t), ok(o->v->alt && o->v->rows == 21, "it may get smaller");
    feed(o, "\033[?1049l"), vt_publish(&o->t), ok(!o->v->alt && is(o, 0, "before"), "and after it, all is as before");
    end(o), free(b);
    b = file(dir, "less.rec", &n), o = begin(38), vt_feed(&o->t, b, n), vt_publish(&o->t);
    ok(o->v->alt && has(o, "120. The path goes over hill number 840, \"wide ? ? \"") && o->v->hist == 0, "less"), end(o), free(b);
    b = file(dir, "top.rec", &n), o = begin(38), vt_feed(&o->t, b, n), vt_publish(&o->t);
    ok(has(o, "Processes:") && has(o, "PID") && has(o, "sleep"), "top");
    size_t half = n / 2; /* the same with a new size in the middle of the output */
    one *q = begin(38);
    vt_feed(&q->t, b, half), vt_size(&q->t, 21, 80, -1, 0), vt_feed(&q->t, b + half, n - half), vt_size(&q->t, 38, 80, -1, 0), vt_publish(&q->t), ok(q->v->rows == 38 && q->v->cur_row < 38, "and its size may change in the middle of a code");
    end(q), end(o), free(b);
}
static void keys(void) {
    static const struct { const char *key, *code; } k[] = {{"Esc", "\033"}, {"Tab", "\t"}, {"Enter", "\r"}, {"Backspace", "\177"}, {"Ctrl+c", "\003"}, {"Ctrl+C", "\003"}, {"Ctrl+[", "\033"}, {"Ctrl+m", "\r"}, {"Alt+b", "\033b"}, {"Ctrl+Alt+x", "\033\030"},
        {"Up", "\033[A"}, {"Ctrl+Right", "\033[1;5C"}, {"Shift+Tab", "\033[Z"}, {"Delete", "\033[3~"}, {"F5", "\033[15~"}, {"PageUp", "\033[5~"}, {"~", "~"}};
    one *o = begin(24);
    for (size_t i = 0; i < sizeof k / sizeof *k; i++) o->n = 0, o->said[0] = 0, vt_key(&o->t, k[i].key, 1), ok(!strcmp(o->said, k[i].code), k[i].key);
    o->n = 0, vt_key(&o->t, "Ctrl+Space", 1), ok(o->n == 1 && !o->said[0], "Ctrl+Space");
    o->n = 0, ok(!vt_key(&o->t, "Hyper", 1) && !vt_key(&o->t, "", 1) && !vt_key(&o->t, "Ctrl+", 1) && !o->n, "a key nobody knows does nothing");
    o->n = 0, feed(o, "\033[?1h"), vt_key(&o->t, "Up", 2), ok(!strcmp(o->said, "\033OA\033OA"), "arrows as the program wants them");
    o->n = 0, vt_text(&o->t, "a\xC3\xA9\xE6\xB1\x89\n\xFF" "b"), ok(!strcmp(o->said, "a\xC3\xA9\xE6\xB1\x89\rb"), "typed letters");
    o->n = 0, o->said[0] = 0, vt_paste(&o->t, 1), ok(!o->n, "no word about pasting to a program that did not ask");
    feed(o, "\033[?1000h\033[?1006h"), vt_wheel(&o->t, -4, 9, 4), ok(!strcmp(o->said, "\033[<64;10;5M\033[<64;10;5M"), "the wheel, for one that asked for the mouse");
    o->n = 0, feed(o, "\033[c"), ok(o->n > 3, "it answers what it is asked");
    end(o);
}
static void nonsense(void) { /* anything, in any size: it only has to survive (the checks for memory are on) */
    static const char *const bit[] = {"\033[", "\033]0;", "\007", "\033[?1049h", "\033[?1049l", "\033[2J", "\033[3J", "\033M", "\033[5;10r", "\033[r", "\033[99999;99999H", "\033[38;5;300m", "\033[48;2;1;2m", "\033c", "\033(0", "\033[!p", "\033[999L", "\033[999M", "\033[999P", "\033[999@", "\033#6", "\r\n", "\t",
        "\xE6\xB1\x89", "\xF0\x9F\x98\x80", "\xCC\x81", "\xFF", "\033P", "\033\\", "\033[6n", "\033[999S", "\033[999T", "words and words "};
    one *o = begin(24);
    unsigned r = 7;
    int good = 1;
    for (int i = 0; i < 60000; i++) {
        r = r * 1103515245 + 12345;
        unsigned d = r >> 8;
        if (d % 97 == 0) vt_size(&o->t, 2 + (int)(d / 97 % (ROWS_MOST - 1)), d % 3 ? o->t.cols : 2 + (int)(d / 7 % (COLS - 1)), o->t.first + (int)(d % 50), (int)(d % 9));
        else if (d % 5) feed(o, bit[d / 5 % (sizeof bit / sizeof *bit)]);
        else { char c[3] = {(char)(d / 5 % 95 + 32), (char)(d >> 15), 0}; feed(o, c); }
        if (d % 41 == 0) vt_publish(&o->t), good &= o->v->hist >= o->v->first && o->v->hist - o->v->first <= BACK && o->v->cur_row < o->v->rows && o->v->rows <= ROWS_MOST, o->n = 0;
    }
    ok(good, "60,000 pieces of nonsense");
    end(o);
}
int main(int argc, char **argv) {
    letters_and_colours(), back_lines(), turned(), recordings(argc > 1 ? argv[1] : "test/streams"), keys(), nonsense();
    printf("%d checks, %d failed\n", checks, failed);
    return failed > 0;
}
