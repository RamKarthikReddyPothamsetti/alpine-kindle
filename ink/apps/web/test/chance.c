/* chance.c: the whole app, without Ink and with a clock of our own, under a rain of messages and fingers: right ones, cut short, spoilt, for another edition, in any order (SITUATIONS.md 50 to 54). Built with
 * -fsanitize=address,undefined it stops at the first thing that is not right. What it checks itself: store.c against a simple picture of the page; every ROWS is answered; nothing is drawn beside its place.
 *   chance [SEED [ROUNDS]] */
#include <stdarg.h>
#include <time.h>
static double clock_ms = 1e6;
static int our_clock(clockid_t id, struct timespec *t) { (void)id, t->tv_sec = (time_t)(clock_ms / 1e3), t->tv_nsec = (long)((clock_ms - t->tv_sec * 1e3) * 1e6); return 0; }
#define clock_gettime our_clock
#define main web_main
#include "../web.c"
#undef main

static unsigned seed = 1;
static int checks, failed, asked_got, got;
static unsigned any(unsigned below) { seed = seed * 1103515245u + 12345u; return (seed >> 8 & 0x7FFFFF) % (below ? below : 1); }
static void ok(int good, const char *what) { checks++; if (!good) failed++, printf("FAILED: %s\n", what); }

/* ---- Ink, as far as the app calls it ---- */
void ink_talk(ink_app *a, int ch, int type, const char *s) { (void)a; if (ch != LINE_PAGE || strlen(s) > 439) ok(0, "what we say does not fit"); got += type == SAY_GOT; }
void ink_can_turn(ink_app *a, int v) { a->can = v; }
void ink_can_pinch(ink_app *a, box b) { a->pinch = b; }
void ink_change(ink_app *a, box b) { a->dirty = box_join(a->dirty, box_cut(b, ink_all(a))); }
void ink_paper(ink_app *a, box b, int rows, int place) { a->window = b, a->rows = rows; if (b.h) a->turned = 0; if (place != INK_STAY) a->place = place; if (b.h && (b.y < 0 || b.y + b.h > WIRE_H || rows < b.h)) ok(0, "a paper that is none"); }
void ink_go(ink_app *a, int place) { a->place = within(place, 0, a->rows - a->window.h); }
void ink_over(ink_app *a, box b) { a->cover = b; }
void ink_grow(ink_app *a, int rows) { a->rows = rows; }
void ink_rows(ink_app *a, int from, int to) { if (from < 0 || to > a->rows || from > to) ok(0, "rows beside the paper"); }
void ink_part(ink_app *a, int from, int to) { a->part_from = from, a->part_to = to; }
void ink_pressed(ink_app *a, box b, int in) { (void)a, (void)b, (void)in; }
void ink_own_edge(ink_app *a, int v) { a->own_edge = v; }
void ink_own_esc(ink_app *a, int v) { a->own_esc = v; }
void ink_look(ink_app *a, int look, box b) { (void)a, (void)look, (void)b; }
void ink_keys(ink_app *a, int kind, const char *b, const char *c) { a->keys = kind; if (strlen(b) + strlen(c) > 439) ok(0, "too much around the cursor"); if (kind) a->turned = 0; }
int  ink_copy(ink_app *a, const void *c, int n) { (void)a, (void)c; return n > 0; }
int  ink_share(ink_app *a, const void *c, int n, int more) { (void)a, (void)c, (void)more; return n > 0; }
int  ink_ask(ink_app *a, const void *c, int n) { (void)a, (void)c; return n > 0; }
void ink_send(ink_app *a, int id, const ink_seen *s) { (void)a, (void)id, (void)s; }
int  ink_open_file(ink_app *a, const char *name, const char *path) { (void)a, (void)name; return strlen(path) > 3; }
void ink_leave(ink_app *a) { (void)a; }
void ink_timer(ink_app *a, int ms) { a->alarm = ms < 0 ? 0 : clock_ms + ms; }
void ink_film(ink_app *a, int id, box b, int fields) { (void)fields, a->film = b; if (id < 0 || id > 255 || memcmp(&b, &(box){0, 0, 0, 0}, sizeof b) * (b.w < 64 || b.h < 64) || memcmp(&b, &(box[]){box_cut(b, ink_all(a))}[0], sizeof b)) ok(0, "a place for a film that is none"); }
void ink_film_stands(ink_app *a) { (void)a; }
void ink_can_double(ink_app *a, box b, box c) { a->twice[0] = b, a->twice[1] = c; }
void ink_turn_to(ink_app *a, int turned) { a->turned = turned && a->can && !a->window.h && !a->keys; }
int  ink_run(ink_app *a, const ink_calls *on, void *me) { (void)a, (void)on, (void)me; return 0; }

/* ---- messages ---- */
static uint8_t m[1 << 17]; static int n;
static void num(uint32_t v, int size) { for (int i = 0; i < size; i++) m[n++] = (uint8_t)(v >> 8 * i); }
static void words(int most) { static const char *const bit[] = {"a", " ", "word", "\xC3\xA9", "\xE2\x82\xAC", "\n", "\xFF", "https://x.example/", "\xF0\x9F\x99\x82", "\xC3"}; for (int k = (int)any((unsigned)most); k > 0; k--) { const char *s = bit[any(10)]; memcpy(m + n, s, strlen(s)), n += (int)strlen(s); } m[n++] = 0; }
static void a_box(void) { num(any(3), 1), num(any(1200), 2), num(any(9) ? any(9000) : 0xFFFFFFF0u, 4), num(any(1300), 2), num(any(900), 2); }
static void pack_row(int bytes, uint8_t v) { while (bytes) { int k = bytes > 128 ? 128 : bytes; if (k == 1 || any(4)) m[n++] = (uint8_t)(k - 1), memset(m + n, v, (size_t)k), n += k; else m[n++] = (uint8_t)(257 - k), m[n++] = v; bytes -= k; } }
/* The page as it should be: what each row looks like (0: he need not have it). */
enum { ROWS_MOST = 40000 };
static uint8_t look[ROWS_MOST], after[ROWS_MOST], led[ROWS_MOST]; static uint32_t edition = 1; static int wide = WIRE_W, rows = 9000;
static const int widths[] = {WIRE_W, WIRE_W, WIRE_W, 2144, 1448, 5360, 8, 1073};
static void page(int new) {
    if (new) edition += 1 + any(3), wide = widths[any(8)], rows = (int)any(any(4) ? 9000 : ROWS_MOST), memset(look, 0, sizeof look);
    num(edition, 4), num((uint32_t)rows, 4), num(any(3) ? any((unsigned)rows + 1) : (uint32_t)-(int)any(900), 4), num((uint32_t)wide, 2), num(any(2) ? 65535 : any(900), 2), num(200, 2), num(any(64), 2); if (any(9)) words(9); else m[n++] = 0; words(9);
}
static void put(void) { /* rows of the page */
    int first = (int)any(ROWS_MOST - 64), many = 1 + (int)any(any(5) ? 40 : 64);
    num(any(1 << 20), 4), num(edition, 4), num(0, 1), num((uint32_t)first, 4), num((uint32_t)many, 2);
    for (int i = 0; i < many; i++) { uint8_t v = (uint8_t)(1 + any(250)); pack_row((wide + 7) / 8, v), look[first + i] = v; }
}
static void moved(void) {
    int pieces = 1 + (int)any(5);
    memset(after, 0, sizeof after), memset(led, 0, sizeof led), num(edition, 4), num(edition + 1, 4), num((uint32_t)pieces, 2);
    for (; pieces; pieces--) {
        int from = (int)any(ROWS_MOST), many = (int)any(9000), to = (int)any(ROWS_MOST);
        num((uint32_t)from, 4), num((uint32_t)many, 4), num((uint32_t)to, 4);
        for (int i = 0; i < many && to + i < ROWS_MOST; i++) after[to + i] = led[to + i]++ || from + i >= ROWS_MOST ? 0 : look[from + i]; /* two pieces that lead to one row: nobody can say what it is */
    }
}
static web w; static ink_app a;
static int right(void) { /* a row that the app has is the row of the page; two pieces that come from one place make it lose rows, never mix them up */
    for (int r = 0; r < ROWS_MOST; r++) { const uint8_t *d = store_row(&w.s, r); if (d && w.s.edition == edition && look[r] && (d[0] != look[r] || d[w.s.bytes - 1] != look[r])) return 0; }
    return 1;
}
static void hears(int type) { uint8_t *copy = malloc((size_t)n + 1); memcpy(copy, m, (size_t)n), copy[n] = 0, asked_got += type == 17 && n >= 15, web_calls.talked(&a, type, (char *)copy, n), free(copy), n = 0; } /* a copy of just that size: reading beyond it is noticed */
static void message(void) {
    static const int types[] = {16, 17, 17, 17, 17, 18, 17, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 35, 35, 99};
    int type = types[any(27)], spoilt = !any(6);
    if (type == 16) page(!any(3));
    else if (type == 17 && any(4)) { put(); int first = m[9] | m[10] << 8; for (int i = 0; spoilt && i < 64 && first + i < ROWS_MOST; i++) look[first + i] = 0; } /* spoilt: whatever it is, it may be there or not */
    else if (type == 17) { int many = 1 + (int)any(90), bytes = 1 + (int)any(134); num(any(1 << 20), 4), num(any(5) ? edition : any(99), 4), num(1 + any(6), 1), num(any(60), 4), num((uint32_t)many, 2); for (int i = 0; i < many; i++) pack_row(any(3) && w.s.layers ? layer_bytes(&w.s.layer[any((unsigned)w.s.layers)]) : bytes, (uint8_t)any(256)); }
    else if (type == 18) { int k = (int)any(20); num((uint32_t)k, 1); while (k--) { int bar = (int)any(2); num(any(20), 1), num(any(4), 1), num(bar ? 0 : any(900), 2), num(bar ? any(3) * 60 : any(1500), 2), num(bar ? (uint32_t)wide : any(1100), 2), num(any(any(9) ? 200 : 2000), 2); } }
    else if (type == 19) { int k = (int)any(120); num(any(2), 1), num((uint32_t)k, 2); while (k--) a_box(); words(5); }
    else if (type == 20) words(9000), words(3000), words(3000);
    else if (type == 21) num(any(7), 1), num(any(2), 1), num(any(3) ? (uint32_t)w.sent : any(99), 4), a_box(), a_box(), words(60), words(60);
    else if (type == 23) a_box();
    else if (type == 32) num(any(4000), 4), num(any(9000), 4), words(90);
    else if (type == 33) num(any(90000), 4), num(any(3) ? 0 : any(200000), 4);
    else if (type == 34) num(any(2), 1), words(9000);
    else if (type == 35) { const int k = (int)any(any(9) ? 4 : 60); num(any(3), 4); if (any(5)) num(any(9) ? 0 : any(5), 1), num(any(900), 2), num(any(2) ? (uint32_t)(w.y + (int)any(1200)) : any(9000), 4), num(any(1072), 2), num(any(900), 2); else num(0, 4), num(0, 4), num(0, 3); num(any(512), 2), num(any(300), 2), num(any(2) * any(4000), 4), num((uint32_t)k, 1); for (int i = 0; i < k; i++) a_box(), n -= 3; num(any(2) ? (uint32_t)w.film.count : any(256), 1); }
    else if (type == 26) { int k = (int)any(9); num((uint32_t)k, 1); while (k--) num(any(900), 2), num(any(9000), 4), num(any(1100), 2), num(any(3000), 4), num(any(5), 1); }
    else if (type == 28) { moved(); if (!spoilt) { hears(28); if (any(5)) { edition++, memcpy(look, after, sizeof look), type = 16, page(0); } else return; } }
    else if (type == 22 || type == 30) num(any(2) * any(120), 1), words(40);
    else words(20);
    if (spoilt) { if (type == 16 || type == 28) memset(look, 0, sizeof look), edition += 9; if (any(2)) n = (int)any((unsigned)n + 1); else for (int k = 1 + (int)any(4); k > 0 && n; k--) m[any((unsigned)n)] = (uint8_t)any(256); }
    hears(type);
}
static wire finger(int kind) { return (wire){.what = WIRE_TOUCH, .kind = kind, .at = {(int)any(1072), (int)any(1448), (int)any(1800) - 900, (int)any(2400) - 1200}, .value = any(2) ? (int)any(9000) : -1, .more = 200 + (int)any(4000)}; }
static void he_does(void) {
    static const int drags[] = {WIRE_DRAG_BEGIN, WIRE_DRAG, WIRE_DRAG, WIRE_DRAG_END, WIRE_CANCEL, WIRE_PINCH_END, WIRE_FORWARD, WIRE_DOUBLE, WIRE_PULL};
    static const char *const keys[] = {"Esc", "Cmd+v", "Alt+Left", "PageDown", "Home", "End", "Cmd+l", "Cmd+r", "Tab"}, *const typed[] = {"a", " ", "word ", "\xC3\xA9", "\n", "", "a longer piece of words that goes in one"};
    wire t = finger(drags[any(9)]); char out[WIRE_TEXT];
    switch (any(12)) {
    case 0: case 1: web_calls.thing(&a, t.at.x, t.at.y, t.value); break;
    case 2: web_calls.tapped(&a, t.at.x, t.at.y, t.value); break;
    case 3: web_calls.held(&a, t.at.x, t.at.y, t.value); break;
    case 4: case 5: case 6: if (t.kind == WIRE_CANCEL) t.at = (box){0, 0, 0, 0}; web_calls.other(&a, &t); break;
    case 7: if (a.window.h) { int p = (int)any((unsigned)(a.rows - a.window.h + 1)); if (any(2)) web_calls.moves(&a, p, any(2) ? p : (int)any((unsigned)a.rows)); else a.place = p, web_calls.moved(&a, p); } break;
    case 8: { int what = (int)any(7); web_calls.typed(&a, what, (int)any(5), (int)any(5) - 2, (int)any(3) - 1, what == TYPED_KEY ? keys[any(9)] : typed[any(7)]); break; }
    case 9: if (!any(9)) web_calls.back(&a); break;
    case 10: if (!any(12)) { web_calls.hide(&a, out), a.visible = 0; if (!any(3)) a.dark = !a.dark, kit_use(a.dark ? KIT_DARK : KIT_DAY); if (!any(3)) a.turned = a.can && !a.window.h && !a.keys && !a.turned; a.visible = 1, web_calls.show(&a, out, any(9) ? WIRE_AGAIN : WIRE_NIGHT); } break;
    default: if (!any(4)) web_calls.talked(&a, (int)any(3), "", 0); else if (!any(9)) web_calls.send(&a, 1 + (int)any(9)); else if (!box_empty(a.film)) web_calls.clock(&a, (int)any(2), (int)any(5000), 100, any(4) ? a.film : box_cut(a.film, (box){0, 0, 640, 480}));
    }
}
static int draws(void) { /* a part of the page, and a strip; what lies beside the part stays as it was */
    static uint8_t px[WIRE_STRIDE * WIRE_H + 8 * WIRE_TURNED_STRIDE];
    const box all = ink_all(&a); const int stride = wire_stride(a.turned);
    paper p = {px, all.w, all.h, stride, {(int)any((unsigned)all.w), (int)any((unsigned)all.h), 1 + (int)any(900), 1 + (int)any(300)}};
    p.clip = box_cut(p.clip, all), memset(px, 7, (size_t)(stride * all.h)), web_calls.draw(&a, &p, p.clip);
    int beside = 0;
    for (int y = 0; y < all.h; y++) for (int x = 0; x < stride; x++) if (px[y * stride + x] != 7 && !box_has(p.clip, x, y)) beside++;
    if (a.window.h) {
        int from = (int)any((unsigned)a.rows), to = from + 1 + (int)any(300);
        if (to > a.rows) to = a.rows;
        uint8_t *own = malloc((size_t)(to - from) * WIRE_STRIDE);
        paper s = {own, WIRE_W, to - from, WIRE_STRIDE, {0, 0, WIRE_W, to - from}};
        a.part_from = from, a.part_to = to, web_calls.strip(&a, &s, from, to), free(own);
        if (a.part_from < from || a.part_to > to || a.part_from > a.part_to) beside++;
    }
    return !beside;
}
int main(int argc, char **argv) {
    seed = argc > 1 ? (unsigned)atoi(argv[1]) : 1;
    const int rounds = argc > 2 ? atoi(argv[2]) : 60000;
    int mixed = 0, spilt = 0, late = 0, held = 0;
    if (kit_open(getenv("INK_FONTS"))) { puts("FAILED: no fonts\n1 checks, 1 failed"); return 1; }
    w.a = &a, a.me = &w, a.visible = 1, a.on = &web_calls, web_calls.show(&a, "", WIRE_NEW), web_calls.talked(&a, 1, "", 0);
    for (int i = 0; i < rounds; i++) {
        clock_ms += any(3) ? any(30) : any(400);
        if (any(3)) message(); else he_does();
        if (a.alarm && clock_ms >= a.alarm) { a.alarm = 0, web_calls.timer(&a); if (a.alarm && a.alarm <= clock_ms) late++; }
        if (!any(40)) spilt += !draws();
        if (!any(200)) mixed += !right();
        held += !box_empty(a.film) && (w.moving ? !w.film.is.at.where && !w.film.full : a.window.h);
    }
    ok(!mixed, "a row that is not that of the page"), ok(!spilt, "something is drawn beside its place"), ok(got == asked_got, "a ROWS without an answer"), ok(late < 3, "the clock goes round and round"), ok(!held, "a film stays where it is while its page moves");
    if (failed) printf("mixed %d, spilt %d, got %d of %d, late %d\n", mixed, spilt, got, asked_got, late);
    printf("%d checks, %d failed\n", checks, failed);
    return failed > 0;
}
