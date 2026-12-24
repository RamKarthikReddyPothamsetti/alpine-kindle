/* test.c: the rules of the keyboard, through touch.c and a field that behaves like an app. ./test DIR (a folder it may write in, with words.txt and
 * made.bin: a few made-up pairs, see test.sh) */
#include <errno.h>
#include <fcntl.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/uio.h>
#include <unistd.h>
#include "field.h"
#include "data.h"
static int checks, failed;
static int breaks; /* the read of this number, counted from now, goes wrong */
ssize_t read(int fd, void *to, size_t n) { struct iovec v = {to, n}; if (breaks && !--breaks) { errno = EIO; return -1; } return readv(fd, &v, 1); }
static keys k; static field f; static const char *dir; static char file[300];
static void ok(int good, const char *what, const char *got) { checks++; if (!good) failed++, printf("FAILED: %s: \"%s\"\n", what, got); }
static void same(const char *got, const char *want, const char *what) { checks++; if (strcmp(got, want)) failed++, printf("FAILED: %s: \"%s\", not \"%s\"\n", what, got, want); }
static void num(double got, double want, const char *what) { checks++; if (got != want) failed++, printf("FAILED: %s: %g, not %g\n", what, got, want); }
static void again(int keep) { if (k.words.pool) keys_close(&k); if (!keep) unlink(file); keys_open(&k, dir); }

/* ---- a hand ---- */
static box key_of(int code) { for (int i = 0; i < k.map.n; i++) if (k.map.k[i].code == code) return k.map.k[i].b; return (box){0, 0, 0, 0}; }
static box key_named(const char *t) { for (int i = 0; i < k.map.n; i++) if (!strcmp(k.map.k[i].label, t)) return k.map.k[i].b; return (box){0, 0, 0, 0}; }
static void at(double ms, int slot, int down, int x, int y) { double t = f.now + ms; field_raw(&f, t, slot, down, x, y), f.now = t; }
static void press_box(box b, double held) {
    if (box_empty(b)) { ok(0, "there is no such key", ""); return; }
    int low = b.y > QUICK_Y + QUICK_H && b.y < 1200 ? 12 : 0;
    at(120, 0, 1, b.x + b.w / 2, b.y + b.h / 2 + low), at(held, 0, 0, b.x + b.w / 2, b.y + b.h / 2 + low);
}
static void press(int code) { press_box(key_of(code), 80); }
static void type(const char *s) {
    for (; *s; s++) {
        if (*s >= 'A' && *s <= 'Z') press(C_SHIFT);
        if (*s != ' ' && !key_letter(*s) && box_empty(key_of(*s)) && !k.page) press(C_PAGE);
        if (key_letter(*s) && k.page) press(C_PAGE);
        press(*s);
    }
}
static void fresh(int kind, const char *s) { field_new(&f, &k, kind, s), f.now += 1000; }
static void rest(double ms) { field_time(&f, f.now + ms); }
static const char *row(void) { static char t[200]; t[0] = 0; for (int i = 0; i < k.map.quick; i++) { if (i) strcat(t, "|"); strncat(t, k.map.k[i].label, 40); } return t; }

static const point *slide_at(int i, int *n) { const point *p = slides; for (int j = 0; j < i; j++) p += slides_n[j]; *n = slides_n[i]; return p; }
static void slide(int i, int every) { int n; const point *p = slide_at(i, &n); double t = f.now + 200; for (int j = 0; j < n; j++) if (j % every == 0 || j >= n - 2) field_raw(&f, t + p[j].t / every, 0, p[j].x >= 0, p[j].x, p[j].y); f.now = t + p[n - 1].t / every + 20; }

/* ---- the rules ---- */
static void test_places(void) {
    num(KEYS_END + KEY_GAP, PAGE_H - 130, "130 dots are free under the last gap"), num(keys_top(&k), KEYS_Y - 22 - 74, "the quick row is 74 high");
    box q = key_of('q'), a = key_of('a'), s = key_of(' ');
    num(q.h, 84, "a key is 84 high"), num(a.y - q.y, 94, "gaps of 10"), num(s.y + s.h, KEYS_END, "the space bar is the last row");
    for (int i = 0; i < k.map.n; i++) for (int j = 0; j < i; j++) if (!box_empty(box_cut(k.map.k[i].b, k.map.k[j].b))) ok(0, "keys do not overlap", k.map.k[i].label);
    for (int page = 0; page < 3; page++) { layout_keys(&k.map, page, 0, "return"); for (int i = 0; i < k.map.n; i++) { box b = k.map.k[i].b; if (b.x < 0 || b.x + b.w > PAGE_W || b.y + b.h > KEYS_END) ok(0, "keys lie on the glass", k.map.k[i].label); } }
    char all[128] = "";
    for (int page = 1; page < 3; page++) { layout_keys(&k.map, page, 0, "return"); for (int i = k.map.quick; i < k.map.n; i++) if (k.map.k[i].code > ' ') all[k.map.k[i].code] = 1; }
    for (int c = '!'; c < 127; c++) if (!key_letter(c) && !all[c]) { char t[2] = {(char)c, 0}; ok(0, "every sign has a key", t); }
    layout_keys(&k.map, 0, 0, "return");
    /* His thumbs land low, up to 33 dots under the middle in the upper row, and between keys. */
    fresh(KEYS_PROSE, "");
    for (const char *c = "qwertyuiopasdfghjklzxcvbnm"; *c; c++) {
        box b = key_of(*c);
        int r = (b.y - KEYS_Y) / KEY_STEP, low = r == 0 ? 42 : r == 1 ? 33 : 24, i = layout_at(&k.map, &k.hand, b.x + b.w / 2, b.y + b.h / 2 + low);
        char t[2] = {*c, 0};
        ok(i >= 0 && k.map.k[i].code == *c, "a low thumb means the key above it", t);
        i = layout_at(&k.map, &k.hand, b.x + b.w / 2, b.y + 14);
        ok(i >= 0 && k.map.k[i].code == *c, "a high one too", t);
    }
    num(layout_at(&k.map, &k.hand, 500, KEYS_END + KEY_GAP), -1, "the free strip is no key"), num(layout_at(&k.map, &k.hand, 500, KEYS_END + 9) >= 0, 1, "the last gap is still the space bar's");
    at(100, 0, 1, 500, KEYS_END + 40), at(80, 0, 0, 500, KEYS_END + 40), same(f.said, "", "a tap in the free strip types nothing");
}
/* On a turned page: the same keys, wide and low; what he types, slides and holds means the same, and where he lands is learned for itself. */
static void test_turned(void) {
    again(0), fresh(KEYS_PROSE, "");
    float g = k.hand.dx['g' - 'a'];
    for (int i = 0; i < 30; i++) { box b = key_of('g'); at(150, 0, 1, b.x + b.w / 2 - 30, b.y + b.h / 2), at(80, 0, 0, b.x + b.w / 2 - 30, b.y + b.h / 2); press_box(key_of('o'), 80), press(' '); }
    ok(k.hand.dx['g' - 'a'] < g - 5, "learned upright", "");
    static key_map up; up = k.map;
    keys_turn(&k, 1), g = k.hands[0].dx['g' - 'a']; /* the turn ended the last word, and that was learned, too */
    box all = keys_box(&k), s = key_of(' ');
    num(keys_top(&k), 528, "528 rows stay free"), num(all.w, 1448, "as wide as the page"), num(s.y + s.h + KEY_GAP, 1072 - 120, "120 dots are free under the last gap"), num(k.map.n, up.n, "the same keys");
    for (int page = 0; page < 3; page++) for (int i = (layout_keys(&k.map, page, 0, "return"), 0); i < k.map.n; i++) {
        box b = k.map.k[i].b;
        if (b.x < 0 || b.x + b.w > 1448 || b.y < 528 || b.y + b.h > s.y + s.h || (i >= k.map.quick && b.h < 66)) ok(0, "a key lies on the page, 66 high or more", k.map.k[i].label);
        for (int j = 0; j < i; j++) if (!box_empty(box_cut(b, k.map.k[j].b))) ok(0, "keys do not overlap", k.map.k[i].label);
    }
    layout_keys(&k.map, 0, 0, "return"), num(k.hand.dx['g' - 'a'], -8, "how he lands is another thing on a turned page");
    for (const char *c = "qwertyuiopasdfghjklzxcvbnm"; *c; c++) {
        box b = key_of(*c);
        int row = (b.y - TURNED_Y) / TURNED_STEP, high = layout_at(&k.map, &k.hand, b.x + b.w / 2, b.y + 12), low = layout_at(&k.map, &k.hand, b.x + b.w / 2, b.y + b.h / 2 + (row == 0 ? 36 : row == 1 ? 28 : 20));
        ok(high >= 0 && low >= 0 && k.map.k[high].code == *c && k.map.k[low].code == *c, "a low thumb and a high one mean the key", (char[]){*c, 0});
    }
    /* touch.c counts the glass; in the core typing.c turns its fingers. Here the fingers go straight to the keys. */
    key_out o[8];
    double t = f.now + 1000;
#define TURNED_AT(ms, down, X, Y) (t += (ms), field_do(&f, o, keys_time(&k, t - .001, o)), field_do(&f, o, keys_touch(&k, (touch_raw){t, 0, down, (int)(X), (int)(Y)}, o)))
    fresh(KEYS_PROSE, "");
    for (const char *c = "teh cat "; *c; c++) { box b = key_of(*c); TURNED_AT(120, 1, b.x + b.w / 2, b.y + b.h / 2 + 8); TURNED_AT(80, 0, b.x + b.w / 2, b.y + b.h / 2 + 8); }
    same(f.s, "the cat ", "typed, and corrected");
    static const char *const slid[] = {"water", "hello", "through", "keyboard", "morning", "people"};
    for (int i = 0; i < 6; i++) {
        fresh(KEYS_PROSE, "");
        const char *w = slid[i];
        float x = k.hand.x[*w - 'a'], y = k.hand.y[*w - 'a'];
        TURNED_AT(400, 1, x, y);
        for (w++; *w; w++) for (int n = 1; n <= 10; n++) { float u = k.hand.x[w[-1] - 'a'], v = k.hand.y[w[-1] - 'a']; x = u + (k.hand.x[*w - 'a'] - u) * (float)n / 10, y = v + (k.hand.y[*w - 'a'] - v) * (float)n / 10; TURNED_AT(12, 1, x, y); }
        TURNED_AT(12, 0, x, y);
        ok(!strncasecmp(f.s, slid[i], strlen(slid[i])), "a slid word", f.s);
    }
    fresh(KEYS_PROSE, "abc"); TURNED_AT(400, 1, 700, 906); for (int i = 1; i <= 6; i++) TURNED_AT(20, 1, 700 - 12 * i, 906); TURNED_AT(60, 1, 628, 906); TURNED_AT(20, 0, 628, 906);
    ok(strstr(f.said, "[move -") != 0, "the space bar moves the cursor", f.said);
    fresh(KEYS_PROSE, ""); box q = key_of('q'); TURNED_AT(400, 1, q.x + 60, q.y + 40); TURNED_AT(600, 0, q.x + 60, q.y + 40); same(f.s, "1", "a held letter gives its digit");
    static uint8_t px[1456 * 1072];
    paper p = {px, 1448, 1072, 1456, {0, 0, 1448, 1072}};
    memset(px, 77, sizeof px), keys_again(&k), all = keys_draw(&k, &p);
    int above = 0, below = 0;
    for (int y = 0; y < 1072; y++) for (int x = 0; x < 1448; x++) if (y < 528) above += px[y * 1456 + x] != 77; else below += px[y * 1456 + x] == 77;
    num(above + below, 0, "it draws all of its place, and nothing else"), num(all.y + all.h, 1072, "down to the edge");
    for (int i = 0; i < 30; i++) { box b = key_of('g'); TURNED_AT(150, 1, b.x + b.w / 2 + 40, b.y + b.h / 2); TURNED_AT(80, 0, b.x + b.w / 2 + 40, b.y + b.h / 2); b = key_of('o'); TURNED_AT(150, 1, b.x + b.w / 2, b.y + b.h / 2); TURNED_AT(80, 0, b.x + b.w / 2, b.y + b.h / 2); TURNED_AT(150, 1, 700, 906); TURNED_AT(80, 0, 700, 906); }
    float side = k.hand.dx['g' - 'a'];
    ok(side > 0, "learned on the turned page", ""), f.now = t, keys_turn(&k, 0), side = k.hands[1].dx['g' - 'a'], num(k.hand.dx['g' - 'a'], g, "which changes nothing upright"), ok(!memcmp(&up.k[up.quick].b, &k.map.k[k.map.quick].b, sizeof(box)), "the keys lie as before", "");
    k.words.dirty = 1, again(1), ok(fabsf(k.hand.dx['g' - 'a'] - g) < .1f && fabsf(k.hands[1].dx['g' - 'a'] - side) < .1f, "both are in the file", ""), again(0);
}
static void test_plain(void) {
    fresh(KEYS_PROSE, ""), type("cat"), same(f.s, "cat", "letters");
    press(' '), same(f.s, "cat ", "space");
    fresh(KEYS_PROSE, "ab"), type("Hi"), same(f.s, "abHi", "shift counts for one letter");
    fresh(KEYS_PROSE, ""), press(C_PAGE), type("12"), press(C_MORE), press('{'), same(f.s, "12{", "digits and signs on their pages");
    press(' '), num(k.page, PAGE_LETTERS, "after a space the letters are back");
    press_box(key_of('q'), 600), press_box(key_of('p'), 600), press_box(key_of('a'), 600), same(f.s, "12{ 10@", "a held letter gives its digit or sign");
    fresh(KEYS_PROSE, "x"), press_box(key_of('d'), 460), same(f.s, "xd", "460 ms are still a letter");
    fresh(KEYS_PROSE, ""), press(C_ENTER), same(f.said, "[enter]", "enter is said, not written"), num(f.enters, 1, "once");
    fresh(KEYS_PROSE, "a\xC3\xA9"), press(C_DELETE), same(f.s, "a", "delete takes a whole letter of two bytes");
    press(C_DELETE), press(C_DELETE), same(f.said, "[-1][-1]", "nothing is said at the start of the text");
}
/* What the panel does with quick thumbs. */
static void test_thumbs(void) {
    box h = key_of('h'), e = key_of('e'), l = key_of('l'), s = key_of(' ');
#define MID(b) b.x + b.w / 2, b.y + b.h / 2 + 10
    fresh(KEYS_ADDRESS, ""), at(100, 0, 1, MID(h)), at(90, 0, 1, MID(e)), at(90, 0, 0, MID(e)), same(f.s, "he", "two taps joined into one touch");
    fresh(KEYS_ADDRESS, ""), at(100, 0, 1, MID(h)), at(90, 0, 1, h.x - 60, h.y + 50), at(23, 0, 1, h.x - 58, h.y + 50), at(23, 0, 1, h.x - 58, h.y + 51), at(60, 0, 0, h.x - 58, h.y + 51), same(f.s, "hg", "also to the next key");
    fresh(KEYS_ADDRESS, ""), at(100, 0, 1, MID(e)), at(80, 0, 0, MID(e)), at(60, 0, 1, MID(l)), at(250, 0, 0, MID(l)), same(f.s, "ell", "a double letter is one long press");
    fresh(KEYS_ADDRESS, ""), at(100, 0, 1, MID(l)), at(250, 0, 0, MID(l)), same(f.s, "l", "a slow press alone is one letter");
    fresh(KEYS_ADDRESS, ""), at(100, 0, 1, MID(e)), at(80, 0, 0, MID(e)), at(60, 0, 1, MID(h)), at(250, 0, 0, MID(h)), same(f.s, "eh", "h is hardly ever typed twice");
    fresh(KEYS_ADDRESS, ""), at(100, 0, 1, MID(h)), at(50, 1, 1, MID(e)), at(40, 0, 0, MID(h)), at(40, 1, 0, MID(e)), same(f.s, "he", "the second thumb is down before the first has lifted");
    fresh(KEYS_ADDRESS, ""), at(100, 0, 1, MID(h)), at(50, 1, 1, MID(s)), at(40, 1, 0, MID(s)), at(40, 0, 0, MID(h)), same(f.s, "h ", "the first may lift last");
    fresh(KEYS_ADDRESS, ""), at(100, 0, 1, MID(h)), at(20, 0, 1, h.x + 90, h.y + 60), at(20, 0, 1, h.x + 100, h.y + 60), at(30, 0, 0, h.x + 100, h.y + 60), same(f.s, "h", "the key it landed on counts, wherever it rolls");
    fresh(KEYS_ADDRESS, ""), at(100, 0, 1, MID(h)), keys_show(&k, KEYS_PROSE, "", ""), at(50, 0, 0, MID(h)), same(f.said, "", "another field: a finger that is down means nothing");
}
static void test_correct(void) {
    again(0);
    fresh(KEYS_PROSE, ""), type("teh "), same(f.s, "the ", "a finished word is corrected"), same(f.said, "[t][e][h][-3+the ]", "in one change");
    press(C_DELETE), same(f.s, "", "one delete takes the whole corrected word"), ok(!strncmp(row(), "teh|the|", 8), "and the row offers what he typed", row());
    press_box(key_named("teh"), 80), same(f.s, "teh ", "a tap puts it back");
    type("teh "), same(f.s, "teh teh ", "then it is not corrected any more"), ok(words_known(&k.words, "teh"), "and it is learned", "");
    again(0);
    fresh(KEYS_PROSE, "so "), type("teh"), press(C_PAGE), press('?'), same(f.s, "so the?", "also before other signs");
    press(C_DELETE), type("teh "), same(f.s, "so teh ", "typed again after the delete it stays");
    again(0);
    fresh(KEYS_PROSE, ""), type("Teh "), same(f.s, "The ", "as big as he typed it");
    fresh(KEYS_PROSE, ""), type("inthe "), same(f.s, "in the ", "a lost space");
    fresh(KEYS_PROSE, ""), type("beautif "), same(f.s, "beautif ", "the beginning of a word is not made longer by itself");
    fresh(KEYS_PROSE, ""), type("fir "), same(f.s, "fir ", "a word of the list stays");
    box i = key_of('i');
    fresh(KEYS_PROSE, ""), type("f"), at(120, 0, 1, i.x + i.w / 2 + 42, i.y + 62), at(80, 0, 0, i.x + i.w / 2 + 42, i.y + 62), type("r "), same(f.s, "fir ", "also when his finger was almost on another key");
    fresh(KEYS_PROSE, ""), type("xqzkv "), same(f.s, "xqzkv ", "what is near no word stays");
    fresh(KEYS_PROSE, ""), type("arse "), same(f.s, "arse ", "a word that is never offered stays when it is typed");
    fresh(KEYS_PROSE, "www."), type("teh "), same(f.s, "www.teh ", "a part of an address is no word");
    fresh(KEYS_PROSE, "2"), type("teh "), same(f.s, "2teh ", "nor what hangs on a digit");
    fresh(KEYS_PROSE, ""), type("tEh "), same(f.s, "tEh ", "nor his own way of writing");
    fresh(KEYS_PROSE, "teh"), type(" "), same(f.s, "teh ", "an old word is left alone");
    fresh(KEYS_PROSE, ""), strcpy(f.s, "abc"), f.cur = 0, keys_show(&k, KEYS_PROSE, "", "abc"), type("teh "), same(f.s, "teh abc", "in the middle of a word nothing is corrected");
    fresh(KEYS_PROSE, ""), type("don"), press_box(key_named("?123"), 80), press('\''), type("t "), same(f.s, "don't ", "a word with an apostrophe");
    fresh(KEYS_PROSE, ""), type("tomor"), ok(!strncmp(row(), "tomor|tomorrow|", 15), "the row knows how it goes on", row()), press_box(key_named("tomorrow"), 80), same(f.s, "tomorrow ", "a tap puts the word in");
    press('.'), same(f.s, "tomorrow.", "a sign takes the place of our own space");
    fresh(KEYS_PROSE, ""), type("tomo"), press_box(key_named("tomorrow"), 80), press(' '), same(f.s, "tomorrow ", "his own space is not a second one"), type("a"), same(f.s, "tomorrow a", "and the next word goes on");
    fresh(KEYS_PROSE, ""), same(row(), ".|,|?|!|'|\"|-|:|(|)", "signs until he types");
}
static void test_learn(void) {
    again(0);
    for (int i = 0; i < 2; i++) fresh(KEYS_PROSE, ""), type("kubectl "), type("is ");
    ok(!words_known(&k.words, "kubectl"), "a word typed twice is not his yet", "");
    fresh(KEYS_PROSE, ""), type("kubectl "), type("is ");
    ok(words_known(&k.words, "kubectl"), "after three times it is", "");
    fresh(KEYS_PROSE, ""), type("kube"), ok(strstr(row(), "kubectl") != 0, "then it is offered", row());
    fresh(KEYS_PROSE, ""), type("kubctl "), same(f.s, "kubectl ", "and corrected to");
    press(C_DELETE), type("qqzjv is "), rest(9000);
    char t[4000] = ""; int fd = open(file, O_RDONLY); struct stat st;
    ok(fd >= 0 && read(fd, t, sizeof t - 1) > 0 && strstr(t, "\nkubectl 3\n"), "the file says it in plain words", t), close(fd);
    ok(!strstr(t, "qqzjv") && !strstr(t, "kubctl"), "a word seen once is not written down", t), ok(!stat(file, &st) && (st.st_mode & 077) == 0, "only he can read it", "");
    again(1), ok(words_known(&k.words, "kubectl"), "it is there after a restart", "");
    /* He takes a line out while the keyboard runs, and it learns on. */
    FILE *o = fopen(file, "w"); fprintf(o, "# mine\nzettelkasten\n  hello   7 \r\nbad\x01line 3\n%0300d\nthere 0\n@h 12 20 50\n", 7), fclose(o);
    k.words.dirty = 1, keys_save(&k);
    ok(!words_known(&k.words, "kubectl"), "a line he took out is forgotten", ""), ok(words_known(&k.words, "zettelkasten"), "a word he wrote in is known", "");
    again(1), ok(words_known(&k.words, "zettelkasten") && !words_known(&k.words, "kubectl"), "also after a restart", "");
    keys_forget(&k, "zettelkasten"), ok(!words_known(&k.words, "zettelkasten"), "a word can be taken out from here", "");
    again(1), ok(!words_known(&k.words, "zettelkasten"), "and stays out", "");
    /* A disk that is full or gone must not cost the old file. */
    char tmp[320]; snprintf(tmp, sizeof tmp, "%s.new", file), mkdir(tmp, 0700);
    k.words.dirty = 1, num(keys_save(&k), 0, "a save that fails says so"), ok(!stat(file, &st) && st.st_size > 100, "and the old file is whole", ""), rmdir(tmp);
    num(keys_save(&k), 1, "the next one works");
    /* A corrected word that he takes back must not be learned, nor anything of the other kinds. */
    again(0);
    for (int i = 0; i < 5; i++) fresh(KEYS_PROSE, ""), type("teh "), press(C_DELETE);
    fresh(KEYS_TERMINAL, ""), type("kubectl kubectl kubectl kubectl "), fresh(KEYS_ADDRESS, ""), type("zxsite zxsite zxsite zxsite "), fresh(KEYS_PASSWORD, ""), type("hunter hunter hunter hunter ");
    num(k.words.mines, 0, "nothing was learned");
    /* How he lands: thirty times a good way to the left and low. */
    again(0);
    box g = key_of('g');
    for (int i = 0; i < 30; i++) { fresh(KEYS_PROSE, ""), type("do"); at(120, 0, 1, g.x + g.w / 2 - 30, g.y + 60), at(80, 0, 0, g.x + g.w / 2 - 30, g.y + 60), type(" is "); }
    ok(k.hand.dx['g' - 'a'] < -20 && k.hand.dx['g' - 'a'] >= -30 && k.hand.seen['g' - 'a'] > 20, "the keyboard learns where his finger lands", "");
    ok(fabsf(k.hand.dx['f' - 'a'] + 8) < 1, "only for that key", "");
    for (int i = 0; i < 3000; i++) { char w[20]; int n = 0; for (int j = i + 1000; j; j /= 10) w[n++] = (char)('b' + j % 10); w[n++] = 'q', w[n] = 0, words_used(&k.words, w, 3); }
    ok(k.words.mines <= MINE_MOST, "there is an end to it", ""), keys_save(&k), again(1), ok(k.words.mines > 900, "a full file is read again", ""), again(0);
}
/* What he takes back or wants instead, and what he writes together. All of it from the file, too. */
static const char *in_file(void) { static char t[60000]; int fd = open(file, O_RDONLY), n = fd < 0 ? 0 : (int)read(fd, t, sizeof t - 1); t[n > 0 ? n : 0] = 0; if (fd >= 0) close(fd); return t; }
static void without(const char *line) { /* he takes this line out */
    char t[60000]; snprintf(t, sizeof t, "%s", in_file());
    char *a = strstr(t, line); ok(a != 0, "the line is there", line);
    if (!a) return;
    memmove(a, a + strlen(line), strlen(a + strlen(line)) + 1);
    FILE *o = fopen(file, "w"); fputs(t, o), fclose(o);
}
static void test_wanted(void) {
    again(0), fresh(KEYS_PROSE, "so "), type("teh "), press(C_DELETE), type("teh is ");
    again(1), fresh(KEYS_PROSE, ""), type("teh "), same(f.s, "teh ", "typed again after the delete it is his word, also after a restart");
    keys_save(&k), without("teh 3 !\n"), again(1), fresh(KEYS_PROSE, ""), type("teh "), same(f.s, "the ", "until he takes its line out");
    again(0), fresh(KEYS_PROSE, ""), type("teh "), press(C_DELETE), press_box(key_named("teh"), 80), type("is "), again(1), fresh(KEYS_PROSE, ""), type("teh "), same(f.s, "teh ", "so is one that he took back in the row");
    char first[80], other[80];
    again(0);
    for (int i = 0; i < 4; i++) {
        fresh(KEYS_PROSE, ""), type("tge ");
        if (!i) same(f.s, "the ", "what these letters are read as");
        if (i == 1) same(f.s, "the ", "one slip turns nothing round");
        if (i == 3) same(f.s, "toe ", "three times the same does");
        else press(C_DELETE), type("toe is ");
    }
    ok(!words_own(&k.words, "the") && words_own(&k.words, "toe")->n == 3, "the wrong word does not count", "");
    again(1), fresh(KEYS_PROSE, ""), type("tge "), same(f.s, "toe ", "also after a restart"), press(C_DELETE), press('x');
    without("@> tge toe 3\n"), again(1), k.words.mines = 0, fresh(KEYS_PROSE, ""), type("tge "), same(f.s, "the ", "and it is forgotten with its line");
    again(0), fresh(KEYS_PROSE, ""), slide(5, 1), snprintf(first, sizeof first, "%s ", k.cell[0]), snprintf(other, sizeof other, "%s", k.cell[1]), press(C_DELETE);
    for (int i = 0; i < 3; i++) {
        fresh(KEYS_PROSE, ""), slide(5, 1);
        if (i < 2) same(f.s, first, "a slide stays what it was after one other choice");
        if (strncmp(f.s, other, strlen(other))) press_box(key_named(other), 80);
        type("is ");
    }
    again(1), strcat(other, " "), fresh(KEYS_PROSE, ""), slide(5, 1), same(f.s, other, "after three it is the other word");
    /* His own pairs, without any list of pairs. */
    char alone[80]; again(0), fresh(KEYS_PROSE, "qorvan "), type("har "), snprintf(alone, sizeof alone, "%s", f.s), press(C_DELETE);
    for (int i = 0; i < 3; i++) fresh(KEYS_PROSE, ""), type("qorvan harm "), type("is ");
    again(1), k.words.mines = 0, ok(strcmp(alone, "qorvan harm ") != 0, "alone it is another word", alone);
    fresh(KEYS_PROSE, "qorvan "), type("har "), same(f.s, "qorvan harm ", "what he writes behind a word comes right behind it"), press(C_DELETE);
    fresh(KEYS_PROSE, "there "), type("har "), ok(strcmp(f.s, "there harm ") != 0, "and only there", f.s), press(C_DELETE);
    int there = 0; while (strcmp(slides_word[there].word, "there")) there++;
    fresh(KEYS_PROSE, "qorvan "), slide(there, 1), same(f.s, "qorvan the ", "a slide"), press(C_DELETE);
    for (int i = 0; i < 3; i++) words_two_used(&k.words, TWO_PAIR, "qorvan", "there");
    fresh(KEYS_PROSE, "qorvan "), slide(there, 1), same(f.s, "qorvan there ", "knows them, too"), press(C_DELETE);
    for (int i = 0; i < 1500; i++) { char w[20]; int n = 0; for (int j = i + 1000; j; j /= 10) w[n++] = (char)('b' + j % 10); w[n++] = 'q', w[n] = 0, words_two_used(&k.words, TWO_PAIR, w, "is"), words_two_used(&k.words, TWO_PAIR, w, "is"); }
    num(k.words.two[TWO_PAIR].many, TWO_MOST, "there is an end to them"), ok(words_two(&k.words, TWO_PAIR, "qorvan", 0) != 0, "the most used stay", ""), again(0);
}
/* Two programs with one file, one of them perhaps from before there were pairs. */
static void test_shared(void) {
    static keys b;
    again(0), k.words.dirty = 1, keys_save(&k), keys_open(&b, dir);
    const word_hand start = k.hand;
    for (int i = 0; i < 3; i++) {
        words_used(&k.words, "qorvan", 1), words_two_used(&k.words, TWO_PAIR, "qorvan", "harm"), words_keep(&k.words, "teh"), k.hand.dx[6] -= 5, k.hand.seen[6]++;
        words_used(&b.words, "zeltik", 1), words_two_used(&b.words, TWO_PAIR, "qorvan", "harm"), words_two_used(&b.words, TWO_SLID, "the", "there"), b.hand.dx[7] -= 5, b.hand.seen[7]++;
    }
    keys_save(&k), keys_save(&b), k.words.dirty = 1, keys_save(&k);
    ok(fabsf(k.hand.dx[6] - start.dx[6] + 15) < .1f && fabsf(k.hand.dx[7] - start.dx[7] + 15) < .1f && k.hand.seen[7] == 3 && b.hand.seen[6] == 3, "where the finger lands: each has what both learned", "");
    ok(strstr(in_file(), "\nqorvan 3\n") && strstr(in_file(), "\nzeltik 3\n") && strstr(in_file(), "\nteh 3 !\n") && strstr(in_file(), "@+ qorvan harm 6\n") && strstr(in_file(), "@~ the there 3\n"), "and so has the file", in_file());
    int lock = open(dir, O_RDONLY); flock(lock, LOCK_EX), words_used(&k.words, "zeltik", 1);
    num(keys_save(&k), 0, "while the other one writes, this one waits, but not for ever"), close(lock), num(keys_save(&k), 1, "and writes later");
    FILE *o = fopen(file, "w"); fputs("# Learned by the keyboard: a word and how often you used it.\nqorvan 5\nteh 3\n@g -23.0 9.0 3\n", o), fclose(o);
    k.words.dirty = 1, keys_save(&k), ok(strstr(in_file(), "@+ qorvan harm 6\n") && strstr(in_file(), "\nteh 3 !\n") && strstr(in_file(), "\nqorvan 5\n") && !strstr(in_file(), "zeltik"), "an older keyboard that writes the file does not take the new lines out", in_file());
    without("@+ qorvan harm 6\n"), k.words.dirty = 1, keys_save(&k), ok(!strstr(in_file(), "@+ qorvan"), "he does, while it runs", "");
    keys_show(&b, KEYS_PROSE, "", ""), keys_hide(&b), words_keep(&k.words, "plimzo"), keys_save(&k);
    ok(!words_own(&b.words, "plimzo"), "a keyboard that is put away knows nothing of it yet", ""), keys_show(&b, KEYS_TERMINAL, "", "");
    ok(words_own(&b.words, "plimzo") != 0, "when it comes up again it knows what the other one has learned", in_file());
    char away[600]; snprintf(away, sizeof away, "%s-away", dir), words_used(&k.words, "zeltik", 3), rename(dir, away);
    num(keys_save(&k), 0, "the folder is away: it cannot write"), rename(away, dir), num(keys_save(&k), 1, "when it is there again it can");
    ok(strstr(in_file(), "\nplimzo 3 !\n") && strstr(in_file(), "\nzeltik 3\n"), "and nothing that it had learned is lost", in_file());
    b.words.dirty = 0, keys_close(&b), again(0);
}
/* The file cannot be read to its end: no word is lost, neither from the memory nor from the file. */
static void test_half_read(void) {
    static char was[60000];
    struct stat st;
    again(0);
    for (int i = 0; i < 700; i++) { char w[20]; int n = 0; for (int j = i + 1000; j; j /= 10) w[n++] = (char)('b' + j % 10); w[n++] = 'q', w[n] = 0, words_used(&k.words, w, 3); }
    words_two_used(&k.words, TWO_PAIR, "qorvan", "harm"), words_two_used(&k.words, TWO_PAIR, "qorvan", "harm"), keys_save(&k), stat(file, &st);
    int mines = k.words.mines;
    ok(st.st_size > 4096, "the file is longer than one read", ""), snprintf(was, sizeof was, "%s", in_file());
    k.words.stamp[1]--, breaks = 2, words_fresh(&k.words, k.hands, file);
    ok(k.words.mines == mines && words_two(&k.words, TWO_PAIR, "qorvan", 0), "read in part: what was not read stays known", "");
    words_used(&k.words, "zeltik", 3), k.words.stamp[1]--, breaks = 2;
    num(keys_save(&k), 0, "and the file is not written over"), same(in_file(), was, "it is as it was");
    k.words.mines = 0, breaks = 2, words_load(&k.words, k.hands, file), words_used(&k.words, "zeltik", 3), keys_save(&k);
    ok(k.words.mines == mines + 1 && strstr(in_file(), "\nzeltik 3\n") && strstr(in_file(), "@+ qorvan harm 2\n"), "broken at the start: the next time all of it is there", ""), again(0);
}
static void test_kinds(void) {
    fresh(KEYS_TERMINAL, ""), same(row(), "esc|tab|ctrl|||/|-|~||||", "the terminal's row") , type("teh "), same(f.s, "teh ", "the terminal corrects nothing");
    f.said[0] = 0, press(C_ESC), press(C_TAB), press(C_CTRL), press('c'), press(C_UP), press(C_LEFT), press(C_CTRL), press(' ');
    same(f.said, "[key Esc][key Tab][key Ctrl+c][move 0 -1][move -1 0][key Ctrl+Space]", "keys of a terminal");
    f.said[0] = 0, press(C_CTRL), press(C_CTRL), press('c'), same(f.said, "[c]", "ctrl twice is off again");
    fresh(KEYS_ADDRESS, ""), same(row(), ".com|.in|.org|/|:|.|-|@", "an address has its signs"), type("teh"), press_box(key_named(".com"), 80), same(f.s, "teh.com", "and corrects nothing");
    /* A terminal: only slid words may be learned. Nothing of what he types, or what stood beside it. */
    again(0), fresh(KEYS_TERMINAL, "");
    for (int i = 0; i < 4; i++) slide(0, 1), type("hunter "), slide(1, 1), press(C_DELETE), type("hunter "), slide(1, 1), press(C_DELETE), press(C_DELETE);
    for (int i = 0; i < 3; i++) fresh(KEYS_ADDRESS, ""), slide(1, 1), type("hunter "), fresh(KEYS_PASSWORD, ""), type("hunter "), fresh(KEYS_TERMINAL, "");
    ok(k.words.mines == 1 && words_own(&k.words, "hello") && words_own(&k.words, "hello")->n == 4, "a terminal learns the slid word that stays, and nothing else", k.words.mines > 1 ? k.words.mine[1].s : "");
    num(k.words.two[TWO_PAIR].many + k.words.two[TWO_TYPED].many + k.words.two[TWO_SLID].many, 0, "nor what stood together");
    keys_save(&k), ok(strstr(in_file(), "\nhello 4\n") && !strstr(in_file(), "hunter"), "so says the file", in_file());
    fresh(KEYS_PASSWORD, "");
    static const char *const secret = "correcthorsebattery";
    type("correcthorsebattery"), press(C_DELETE), press('y'), same(f.s, secret, "a password is typed");
    keys_hide(&k);
    static const char bits[] = "correcthorse";
    for (size_t i = 0; i + 4 < sizeof k; i++) if (!memcmp((const char *)&k + i, bits, 4) || !memcmp((const char *)&k + i, "batt", 4)) { ok(0, "nothing of a password stays in memory", ""); break; }
    for (int i = 0; i < WORD_LONG; i++) if (k.tap[i].at || k.use.tap[i].at) { ok(0, "nor where the fingers were", ""); break; }
    for (int i = 0; i < SLIDE_MOST; i++) if (k.f.path[i][0]) { ok(0, "nor their way", ""); break; }
    struct stat st; k.words.dirty = 1, keys_save(&k);
    char t[4000] = ""; int fd = open(file, O_RDONLY); ok(!stat(file, &st) && read(fd, t, sizeof t - 1) > 0 && !strstr(t, "horse"), "nor in the file", t), close(fd);
}
static void test_held(void) {
    char s[600] = ""; for (int i = 0; i < 40; i++) strcat(s, "word nine ");
    fresh(KEYS_PROSE, s);
    box d = key_of(C_DELETE);
    int x = d.x + d.w / 2, y = d.y + d.h / 2, all = (int)strlen(s);
    at(100, 0, 1, x, y), rest(399), num((int)strlen(f.s), all, "delete waits 400 ms"), rest(2), num((int)strlen(f.s), all - 1, "then the first letter goes");
    rest(720), num((int)strlen(f.s), all - 10, "ten letters, one every 80 ms"), rest(1000);
    int now = (int)strlen(f.s), gone = all - 10 - now;
    ok(gone >= 25, "after that it is much faster, by whole words", f.said), ok(f.s[now - 1] == ' ' || now == 0, "it stops between two words", f.s + (now > 12 ? now - 12 : 0));
    at(1, 0, 0, x, y), rest(500), num((int)strlen(f.s), now, "nothing goes after the lift, and the lift itself deletes nothing");
    at(100, 0, 1, x, y), rest(500), at(1, 0, 1, x - 160, y), now = (int)strlen(f.s), rest(1000), num((int)strlen(f.s), now, "a finger that rolls off stops it for good"), at(1, 0, 0, x - 160, y);
    fresh(KEYS_PROSE, "one\ntwo"), at(100, 0, 1, x, y), rest(3000), same(f.s, "", "it goes on over lines, to the start"), at(1, 0, 0, x, y);
    fresh(KEYS_TERMINAL, ""), at(100, 0, 1, x, y), rest(2000), at(1, 0, 0, x, y), ok(strstr(f.said, "[-5]") != 0, "in a terminal it gets faster too", f.said);
    /* When the system was busy, what is late is dropped. */
    fresh(KEYS_PROSE, s), at(100, 0, 1, x, y);
    key_out out[8]; int n = keys_time(&k, f.now + 5000, out); num(n, 1, "a second that was missed is not made up for"), field_do(&f, out, n), f.now += 5000, at(1, 0, 0, x, y);
}
static void space_to(const int *xy, int n, double ms) { for (int i = 0; i < n; i++) at(ms, 0, 1, xy[2 * i], xy[2 * i + 1]); at(100, 0, 0, xy[2 * n - 2], xy[2 * n - 1]); }
static void test_space(void) {
    const char *s = "one two three four five six seven";
    fresh(KEYS_PROSE, s), space_to((int[]){500, 1266, 480, 1266, 455, 1268, 430, 1266, 431, 1266}, 5, 60), same(f.said, "[move -1 0][move -1 0]", "a letter every 24 dots"), num(f.cur, (int)strlen(s) - 2, "the cursor goes there");
    ok(!strstr(f.s, "seven "), "and no space is typed", f.s);
    fresh(KEYS_PROSE, s), space_to((int[]){500, 1266, 500, 1238, 501, 1210, 501, 1190, 501, 1190}, 5, 100), same(f.said, "[move 0 -1][move 0 -1]", "a line every 28 dots");
    fresh(KEYS_PROSE, s), space_to((int[]){500, 1266, 500, 1210, 500, 1154, 500, 1154}, 4, 23), same(f.said, "[move 0 -2][move 0 -2]", "a quick finger goes no farther than a slow one");
    fresh(KEYS_PROSE, s), space_to((int[]){500, 1266, 500, 1306, 500, 1346, 500, 1386, 500, 1430, 500, 1430}, 6, 200), same(f.said, "[move 0 1][move 0 1][move 0 2][move 0 1]", "down over the free strip");
    fresh(KEYS_PROSE, s), space_to((int[]){500, 1266, 526, 1260, 552, 1230, 578, 1200, 604, 1170, 604, 1170}, 6, 60), same(f.said, "[move 1 0][move 1 0][move 1 0][move 1 0]", "a slanted hand stays in its line");
    fresh(KEYS_PROSE, s), space_to((int[]){500, 1266, 510, 1270, 512, 1270}, 3, 60), same(f.said, "[ ]", "less than 24 dots is a space");
    fresh(KEYS_PROSE, s), at(100, 0, 1, 500, 1266), at(23, 0, 1, 530, 1266), at(23, 0, 1, 560, 1266), at(23, 0, 0, 560, 1266), same(f.said, "[move 1 0]", "the place it rolls to at the lift does not count") ;
    fresh(KEYS_PROSE, s), at(100, 0, 1, 500, 1266), at(40, 0, 1, 526, 1266), rest(60), same(f.said, "[move 1 0]", "a finger that rests has moved it"), at(50, 0, 0, 526, 1266);
    fresh(KEYS_PROSE, "teh"), space_to((int[]){500, 1266, 526, 1266, 526, 1266}, 3, 60), type(" "), same(f.s, "teh ", "after a move no old word is corrected");
    fresh(KEYS_PASSWORD, ""), space_to((int[]){500, 1266, 474, 1266, 474, 1266}, 3, 60), same(f.said, "[move -1 0]", "it works in every field");
}
static void test_slide(void) {
    again(0);
    fresh(KEYS_PROSE, ""), slide(0, 1), same(f.s, "hello ", "a slide is a word and a space"), num(k.cells, 3, "with two others to choose from");
    slide(1, 1), same(f.s, "hello this ", "one after the other");
    press(C_DELETE), same(f.s, "hello ", "one delete takes the slid word"), press_box(key_named("this"), 80), same(f.s, "hello this ", "the row puts it back");
    char other[80]; snprintf(other, sizeof other, "hello %s ", k.cell[1]), press_box(key_named(k.cell[1]), 80), same(f.s, other, "a tap takes another one instead");
    press_box(key_of('.'), 80), other[strlen(other) - 1] = '.', same(f.s, other, "a sign after it"), slide(0, 1), strcat(other, " hello "), same(f.s, other, "and the next sentence gets its space");
    fresh(KEYS_PROSE, "so"), slide(0, 1), same(f.s, "so hello ", "a word that hangs on another gets a space"), press(C_DELETE), same(f.s, "so", "which goes with it");
    fresh(KEYS_PROSE, ""), press(C_SHIFT), slide(0, 1), same(f.s, "Hello ", "with shift it begins big");
    fresh(KEYS_ADDRESS, ""), slide(0, 1), slide(1, 1), same(f.s, "hello this ", "in an address a slid word gets its space, too: it can be a search"), press_box(key_named("/"), 80), same(f.s, "hello this/", "and what belongs to the word takes its place"), press_box(key_named(".com"), 80), same(f.s, "hello this/.com", "which is no space of ours any more");
    fresh(KEYS_ADDRESS, ""), slide(0, 1), type("."), type("s"), same(f.s, "hello.s", "a dot, too"), slide(1, 1), same(f.s, "hello.s this ", "after a letter a slid word is a new one"), type(" "), same(f.s, "hello.s this ", "a space that he types is there already");
    fresh(KEYS_TERMINAL, ""), slide(0, 1), same(f.s, "hello ", "a terminal gets the word and its space"), slide(1, 1), same(f.s, "hello this ", "and a second one"), press(C_DELETE), same(f.s, "hello ", "one delete takes it"), type("-"), same(f.s, "hello -", "a - begins the next word"), slide(1, 1), type("/"), same(f.s, "hello -this/", "a / goes on in this one");
    fresh(KEYS_TERMINAL, ""), slide(0, 1), type("s"), slide(1, 1), same(f.s, "hello s this ", "after a tap comes a new word"), type("a"), press(C_TAB), slide(0, 1), ok(strstr(f.s, "a hello") == 0, "but not after Tab", f.s);
    fresh(KEYS_PASSWORD, ""), slide(0, 1), ok(!strstr(f.s, "hello"), "nor does a password", f.s);
    /* His recordings. Today's keyboard: 61 of 64 slides, 35 of 39 typed words. */
    int right = 0, quick = 0, unseen = 0; char got[40], want[40];
    for (int i = 0; i < 64; i++) {
        snprintf(want, sizeof want, "%s ", slides_word[i].word);
        fresh(KEYS_PROSE, ""), slide(i, 1), right += !strcmp(f.s, want), unseen += !strchr(f.s, ' '), k.use.by = 0;
        fresh(KEYS_PROSE, ""), slide(i, 2), quick += !strcmp(f.s, want), unseen += !strchr(f.s, ' '), k.use.by = 0;
    }
    snprintf(got, sizeof got, "%d, twice as fast %d", right, quick);
    ok(right >= 61, "his 64 slides: at least 61 right", got), ok(quick >= 56, "and most of them at twice the speed", got), num(unseen, 0, "none is taken for taps");
    const point *p = typing; int words = 0, all = 0;
    for (int i = 0; i < 5; i++) {
        char *a, *b, *c = 0, *d = 0, x[200], y[200];
        again(0), fresh(KEYS_PROSE, "");
        double t = f.now;
        for (int j = 0; j < typing_n[i]; j++, p++) field_raw(&f, t + p->t, 0, p->x >= 0, p->x, p->y), f.now = t + p->t;
        rest(500), snprintf(x, sizeof x, "%s", f.s), snprintf(y, sizeof y, "%s", typing_text[i]);
        for (a = strtok_r(x, " ", &c), b = strtok_r(y, " ", &d); b; b = strtok_r(0, " ", &d), all++) { words += a && !strcmp(a, b); if (a) a = strtok_r(0, " ", &c); }
    }
    snprintf(got, sizeof got, "%d of %d", words, all), ok(words >= 37, "his typing: at least 37 words right", got);
}
/* The word before. The pairs are made up: "my hair", "my friend", "no harm", "over there", "<S> hair", "i dont". */
static const char *after(const char *before, const char *typed) { fresh(KEYS_PROSE, before), k.words.mines = 0, type(typed); return f.s + strlen(before); }
static void test_pairs(void) {
    char made[300], pairs[300], alone[80];
    snprintf(made, sizeof made, "%s/made.bin", dir), snprintf(pairs, sizeof pairs, "%s/pairs.bin", dir);
    again(0), snprintf(alone, sizeof alone, "%s", after("their ", "har "));
    fresh(KEYS_PROSE, "over "); int there = 0; while (strcmp(slides_word[there].word, "there")) there++;
    slide(there, 1), same(f.s, "over the ", "without pairs this slide is read as another word");
    link(made, pairs), again(0), ok(k.words.pairs.words > 5, "the pairs are there", "");
    same(after("my ", "har "), "hair ", "the word before decides"), same(after("no ", "har "), "harm ", "another one, another word"), same(after("No ", "har "), "harm ", "written big too");
    same(after("their ", "har "), alone, "a word before that says nothing changes nothing"), same(after("no, ", "har "), alone, "nor one behind a comma"), same(after("a.no ", "har "), alone, "nor a part of an address");
    same(after("", "har "), "hair ", "the start of a text begins a sentence"), same(after("no. ", "har "), "hair ", "so does a full stop"), same(after("no\n", "har "), "hair ", "and a new line");
    same(after("my ", "fried "), "fried ", "a right word stays, though friend is likely there"), same(after("my ", "harm "), "harm ", "also when it never follows");
    after("no ", "har"), same(k.cell[1], "harm", "it counts for the row"), after("my ", "h"), ok(strstr(row(), "|hair|") != 0, "from the first letter on", row());
    fresh(KEYS_PROSE, "over "), slide(there, 1), same(f.s, "over there ", "and for a slide");
    k.words.mines = 0;
    for (int i = 0; i < 3; i++) words_used(&k.words, "hair", 1);
    ok(pairs_more(&k.words, pairs_before(&k.words, "my"), k.words.mine[0].pair) > 0, "a word he uses often keeps its pairs", "");
    ok(pairs_more(&k.words, pairs_before(&k.words, "i"), pairs_number(&k.words, "don't")) > 0, "what the web writes dont counts for don't", "");
    /* A file that is cut or broken is no file, or at least does no harm. */
    static uint8_t b[4000]; int fd = open(pairs, O_RDONLY), n = (int)read(fd, b, sizeof b), taken = 0; close(fd), unlink(pairs);
    for (int i = 0; i < n + 200; i++) {
        uint8_t was = i < n ? 0 : b[i * 7919 % n];
        if (i >= n) b[i * 7919 % n] = (uint8_t)(was ^ (1 << i % 8));
        fd = open(pairs, O_WRONLY | O_CREAT | O_TRUNC, 0600), ok(write(fd, b, (size_t)(i < n ? i : n)) >= 0, "written", ""), close(fd), checks--;
        int is = pairs_open(&k.words, pairs); word_found w; word_tap t[] = {{.c = 2}, {.c = 18}, {.c = 19}};
        if (i < n) taken += is; else b[i * 7919 % n] = was;
        words_find(&k.words, &k.hand, "my", t, 3, &w);
    }
    num(taken, 0, "a file that ends too early is not taken"), unlink(pairs), again(0);
}
/* An app that is slow shows a text that is some letters old. */
static void test_late(void) {
    for (int late = 1; late < 6; late++) { again(0), fresh(KEYS_PROSE, ""), f.late = late, type("teh qick fox"), ok(!strcmp(f.s, "the quick fox"), "nothing is lost with a slow app", f.s); }
    fresh(KEYS_PROSE, ""), type("ab"), keys_show(&k, KEYS_PROSE, "a", ""), rest(1500), strcpy(f.s, "a"), f.cur = 1, at(1, 0, 1, 500, 1266), at(80, 0, 0, 500, 1266), same(k.before, "a ", "an app that refuses a letter is right in the end");
    fresh(KEYS_PROSE, ""), type("ab"), keys_show(&k, KEYS_PROSE, "zz top", ""), same(k.before, "zz top", "a text we never made counts at once");
    char big[1200]; memset(big, 'a', sizeof big - 1), big[sizeof big - 1] = 0; for (int i = 5; i < 1190; i += 6) big[i] = ' ';
    big[1198] = ' ';
    fresh(KEYS_PROSE, big), type("teh "), ok(!strcmp(f.s + strlen(f.s) - 4, "the "), "a long text", f.s + strlen(f.s) - 8);
}
static void test_look(void) {
    static uint8_t one[1088 * PAGE_H], two[1088 * PAGE_H], old[1088 * PAGE_H];
    paper p = {one, PAGE_W, PAGE_H, 1088, {0, 0, PAGE_W, PAGE_H}}, q = p;
    q.px = two, memset(one, 77, sizeof one), memset(two, 77, sizeof two);
    kit_use(KIT_DAY), again(0), fresh(KEYS_PROSE, "");
    box all = keys_draw(&k, &p); num(all.y, QUICK_Y, "the first picture is all of it"), num(all.y + all.h, PAGE_H, "down to the edge");
    num(keys_draw(&k, &p).w, 0, "nothing new, nothing drawn");
    box h = key_of('h');
    at(100, 0, 1, h.x + 40, h.y + 50);
    box c = keys_draw(&k, &p); ok(c.w == h.w && c.y == h.y, "a pressed key is one small change", "");
    int dark = 0; for (int y = h.y; y < h.y + h.h; y++) for (int x = h.x; x < h.x + h.w; x++) dark += !one[y * 1088 + x];
    ok(dark > h.w * h.h * 3 / 4, "it turns dark", ""), at(60, 0, 0, h.x + 40, h.y + 50);
    static const char *const does[] = {"teh ", "Is", " a", "12 ", "tomo"};
    int bad = 0, outside = 0, grey = 0;
    for (int i = 0; i < 5; i++) {
        memcpy(old, one, sizeof one), type(does[i]), c = keys_draw(&k, &p);
        for (int y = 0; y < PAGE_H; y++) for (int x = 0; x < 1088; x++) outside += old[y * 1088 + x] != one[y * 1088 + x] && !box_has(c, x, y);
        keys_again(&k), keys_draw(&k, &q), bad += memcmp(one, two, sizeof one) != 0;
    }
    num(bad, 0, "drawn in pieces it is the same picture"), num(outside, 0, "what it says has changed is all that has");
    for (int y = QUICK_Y; y < PAGE_H; y++) for (int x = 0; x < PAGE_W; x++) { /* grey is only an edge: something lighter lies beside it */
        int v = one[y * 1088 + x], lighter = 0;
        for (int j = y - 2; j <= y + 2 && j < PAGE_H; j++) for (int i = x > 2 ? x - 2 : 0; i <= x + 2 && i < PAGE_W; i++) lighter += one[j * 1088 + i] > v;
        grey += v && v != 255 && ((v != 85 && v != 170) || !lighter);
    }
    num(grey, 0, "black, white, and grey only at an edge");
    kit_use(KIT_DARK), num(keys_draw(&k, &q).h, PAGE_H - QUICK_Y, "another look draws it anew"); bad = 0;
    for (int y = QUICK_Y; y < PAGE_H; y++) for (int x = 0; x < PAGE_W; x++) bad += one[y * 1088 + x] == two[y * 1088 + x];
    num(bad, 0, "dark is the same with the colours turned round"), kit_use(KIT_DAY);
    p.clip = (box){100, 900, 300, 100}, memset(one, 77, sizeof one), keys_again(&k), keys_draw(&k, &p), outside = 0;
    for (int y = 0; y < PAGE_H; y++) for (int x = 0; x < 1088; x++) outside += one[y * 1088 + x] != 77 && !box_has(p.clip, x, y);
    num(outside, 0, "nothing outside the clip");
}
static int dice(int n) { static unsigned s = 7; return (int)((s = s * 1103515245u + 12345u) >> 8 & 0xFFFFFF) % n; }
static void test_wild(void) { /* fingers without any sense: it must stay in one piece and know its text */
    int lost = 0;
    again(0);
    for (int r = 0; r < 60; r++) {
        int kind = dice(4);
        fresh(kind, dice(2) ? "some old text " : ""), f.late = 0;
        for (int i = 0; i < 120; i++) {
            int slot = dice(3), x = dice(1072), y = dice(4) ? QUICK_Y + dice(500) : dice(1448);
            for (int j = 1 + dice(6); j; j--) { x += dice(9) ? dice(30) - 15 : dice(300) - 150, y += dice(30) - 15; int wait = dice(5) ? dice(40) : dice(900); at(wait, slot, 1, x, y); }
            if (dice(5)) at(dice(30), slot, 0, x, y);
            if (strlen(f.s) > 3000) break;
            if ((k.kind == KEYS_PROSE || k.kind == KEYS_ADDRESS) && !k.lost) {
                int n = k.have; /* the text it believes in is the end of the real one */
                lost += n > f.cur || memcmp(f.s + f.cur - n, k.before, (size_t)n);
            }
            f.said[0] = 0;
        }
    }
    num(lost, 0, "it knows the text before the cursor"), num(k.missed, 0, "no change got lost"), num(f.t.missed, 0, "nor a finger");
}
int main(int c, char **v) {
    if (c < 2) return 2;
    dir = v[1], snprintf(file, sizeof file, "%s/learned.txt", dir), f.now = 1000, again(0);
    ok(k.words.many > 80000, "the word list is there", "");
    test_places(), test_turned(), test_plain(), test_thumbs(), test_correct(), test_learn(), test_wanted(), test_shared(), test_half_read(), test_kinds(), test_held(), test_space(), test_slide(), test_pairs(), test_late(), test_look(), test_wild();
    keys_close(&k);
    static keys none; num(keys_open(&none, "/nowhere"), 0, "without a list"), k = none, dir = "/nowhere";
    fresh(KEYS_PROSE, ""), type("teh "), same(f.s, "teh ", "it still types"), keys_close(&k);
    printf("%d checks, %d failed\n", checks, failed);
    return failed > 0;
}
