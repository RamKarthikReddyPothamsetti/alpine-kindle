/* inkkeys.c: see inkkeys.h. */
#include "inkkeys.h"
#include "../../ink/core/ink.h"
#include <string.h>

static keys k;
static int kind;                          /* INKKEYS_... */
static uint8_t page[PAGE_H * PAGE_W];     /* its picture, as a page of its own (as in ink/core/typing.h), upright or sideways; only the rows from inkkeys_top() on are used */
_Static_assert(INKKEYS_PITCH == WIRE_TURNED_STRIDE, "turn.c counts with it");

/* What only Web's address line has: two more keys in InkOS's row of signs. In an empty line such a key goes there at once. */
static const struct { const char *label, *address; } site[] = {{"youtube", "youtube.com"}, {"claude", "claude.ai"}};
enum { SITES = sizeof site / sizeof *site };
static int site_at(const key_spot *s) { for (int i = 0; i < SITES; i++) if (s->code == C_WRITE && !strcmp(s->label, site[i].label)) return i; return -1; }
static void add_sites(void) {
    const key_map was = k.map;
    quick_key row[16];
    int n = was.quick;
    if (kind != INKKEYS_ADDRESS || was.k[0].code != C_WRITE || site_at(&was.k[n - 1]) >= 0) return; /* words stand there, or they are there already */
    for (int i = 0; i < n; i++) row[i] = (quick_key){was.k[i].code, was.k[i].label, 0};
    for (int i = 0; i < SITES; i++) row[n++] = (quick_key){C_WRITE, site[i].label, 0};
    layout_quick(&k.map, row, n);
}
static int site_pressed(void) {
    if (kind != INKKEYS_ADDRESS || k.f.slot < 0 || k.f.code != C_WRITE || k.have || k.inside) return -1;
    int i = layout_at(&k.map, &k.hand, k.f.x0, k.f.y0);
    return i < 0 ? -1 : site_at(&k.map.k[i]);
}

/* What the keys said, for the app. */
static int given(const key_out *o, int n, int pressed, inkkeys_out *out) {
    int m = 0;
    for (int i = 0; i < n; i++) {
        if (o[i].what == K_ENTER) k.lost = 1; /* only the app knows what stands around the cursor now */
        inkkeys_out one = {.what = o[i].what == K_ENTER ? INKKEYS_ENTER : o[i].what == K_MOVE ? INKKEYS_MOVE : INKKEYS_PUT, .n = o[i].n, .dx = o[i].dx, .dy = o[i].dy};
        memcpy(one.text, o[i].text, sizeof one.text), out[m++] = one;
    }
    if (pressed >= 0 && m) strcpy(out[m - 1].text, site[pressed].address), out[m++] = (inkkeys_out){.what = INKKEYS_ENTER};
    add_sites();
    return m;
}
/* A field may hold more than the app knows of: "del" goes out also where our text ends. */
static void before_text(void) { if (!k.have) k.more = k.f.slot >= 0 && k.f.code == C_DELETE; }

void inkkeys_open(const char *dir) { keys_open(&k, dir); }
int  inkkeys_top(void) { return keys_top(&k); }
void inkkeys_show(int what, const char *before, const char *after) {
    static const int as[] = {KEYS_PROSE, KEYS_ADDRESS, KEYS_PASSWORD, KEYS_ADDRESS};
    if (what != kind) keys_hide(&k), kind = what; /* the row may be another one, though the keys are the same */
    keys_show(&k, as[what], before, after), add_sites();
}
int inkkeys_finger(double ms, int how, int x, int y, inkkeys_out out[INKKEYS_MOST]) {
    key_out o[8];
    if (how == INKKEYS_LANDS) { /* the app hears of one finger at a time: whichever was down is gone */
        if (k.f.slot >= 0) fingers_drop(&k);
        k.f.down = 0;
    }
    if (how == INKKEYS_GONE) fingers_drop(&k);
    before_text();
    int pressed = how == INKKEYS_LIFTS ? site_pressed() : -1;
    return given(o, keys_touch(&k, (touch_raw){.ms = ms, .down = how > INKKEYS_LIFTS, .x = x, .y = y}, o), pressed, out);
}
int inkkeys_time(double now, inkkeys_out out[INKKEYS_MOST]) {
    key_out o[8];
    before_text();
    return given(o, keys_time(&k, now, o), -1, out);
}
double inkkeys_next(void) { return keys_next(&k); }
void inkkeys_drop(void) { fingers_drop(&k); }
void inkkeys_hide(void) { keys_hide(&k); }

int inkkeys_draw(int b[4]) {
    const key_board *a = layout_board(k.map.turned);
    paper p = {page, a->w, a->h, a->w, {0, keys_top(&k), a->w, a->h - keys_top(&k)}};
    box c = keys_draw(&k, &p);
    b[0] = c.x, b[1] = c.y, b[2] = c.w, b[3] = c.h;
    return !box_empty(c);
}
void inkkeys_copy(unsigned char *to, int pitch, const int b[4]) {
    static const uint8_t grey[16] = {0, 0, 0, 0x55, 0x55, 0x55, 0x55, 0x55, 0xAA, 0xAA, 0xAA, 0xAA, 0xAA, 0xFF, 0xFF, 0xFF}; /* as InkOS gives them to the display: ink/glass/glass_dots.c, keep_row() */
    const int wide = layout_board(k.map.turned)->w;
    for (int y = 0; y < b[3]; y++) {
        uint8_t row[PAGE_H]; /* the glass is slow to write dot by dot */
        for (int x = 0; x < b[2]; x++) row[x] = grey[page[(b[1] + y) * wide + b[0] + x] >> 4];
        memcpy(to + (size_t)y * (size_t)pitch, row, (size_t)b[2]);
    }
}
void inkkeys_lie(int sideways) { keys_turn(&k, sideways); }
void inkkeys_turn(const unsigned char *from, unsigned char *glass, const int b[4]) { turn_page(from, glass, (box){b[0], b[1], b[2], b[3]}); }
const char *inkkeys_spot(int i, int b[4]) {
    if (i >= k.map.n) return 0;
    const key_spot *s = &k.map.k[i];
    b[0] = s->b.x, b[1] = s->b.y, b[2] = s->b.w, b[3] = s->b.h;
    return s->code == ' ' ? "space" : s->label;
}
