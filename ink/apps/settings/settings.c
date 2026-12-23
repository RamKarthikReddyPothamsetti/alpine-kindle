/* settings.c: Settings of InkOS: three pages (Settings, Battery, This Kindle), the entries, order and words of today's app (apps/ports/settings.patch).
 * All drawing is the kit's. What needs the outside lies in world.h. Restart, Power off, the original Kindle screen and Inkwell are for Ink to do: it asks him
 * first. An Ink that is only on trial cannot (no_power): then they are pale and never hit. */
#include "app.h"
#include "world.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum page { P_SETTINGS, P_BATTERY, P_KINDLE, PAGES };
enum { BUTTON_H = 88, GAP = 24 };
static const char *const TITLE[PAGES] = {"Settings", "Battery", "This Kindle"};
typedef struct { enum page page; world w; } settings;

/* ---- the words of the values ---- */
static void size_text(char *out, size_t n, long mb, const char *tail) {
    if (mb >= 1024) snprintf(out, n, "%.1f GB%s", mb / 1024.0, tail);
    else snprintf(out, n, "%ld MB%s", mb, tail);
}
static void percent_text(char *out, size_t n, int p) { if (p < 0) snprintf(out, n, "? %%"); else snprintf(out, n, "%d %%", p); }

/* The rows of a page. Texts live in `t`, which the caller keeps. */
typedef struct { char t[5][64]; kit_row row[5]; int n, y0; } rows;
static void rows_of(const settings *s, enum page page, rows *r) {
    const world *w = &s->w;
    memset(r, 0, sizeof *r);
    r->y0 = KIT.header;
    if (page == P_SETTINGS) {
        snprintf(r->t[0], sizeof r->t[0], "%s", w->net[0] ? w->net : "Not connected");
        percent_text(r->t[1], sizeof r->t[1], w->battery);
        size_text(r->t[2], sizeof r->t[2], w->storage_free, " free");
        const char *name[3] = {"Wi-Fi", "Battery", "This Kindle"};
        for (int i = 0; i < 3; i++) r->row[i] = (kit_row){.name = name[i], .right = r->t[i], .by_hand = 1, .more = 1, .last = i == 2};
        r->n = 3;
    } else if (page == P_KINDLE) {
        char a[16], b[16];
        if (w->alpine[0]) snprintf(r->t[0], sizeof r->t[0], "InkOS on Alpine %s", w->alpine); else snprintf(r->t[0], sizeof r->t[0], "InkOS on Alpine");
        size_text(a, sizeof a, w->storage_all - w->storage_free, ""), size_text(b, sizeof b, w->storage_all, "");
        snprintf(r->t[1], sizeof r->t[1], "%s of %s used", a, b);
        snprintf(r->t[2], sizeof r->t[2], "%ld of %ld MB used", w->memory_used, w->memory_all);
        long days = w->up / 86400;
        if (days > 0) snprintf(r->t[3], sizeof r->t[3], "%ld day%s %ld h", days, days == 1 ? "" : "s", w->up % 86400 / 3600);
        else snprintf(r->t[3], sizeof r->t[3], "%ldh %02ldm", w->up / 3600, w->up / 60 % 60);
        if (w->cycles >= 0) snprintf(r->t[4], sizeof r->t[4], "%d", w->cycles); else snprintf(r->t[4], sizeof r->t[4], "Unknown");
        const char *name[5] = {"System", "Storage", "Memory", "Running for", "Charge cycles"};
        for (int i = 0; i < 5; i++) r->row[i] = (kit_row){.name = name[i], .right = r->t[i], .last = i == 4};
        r->n = 5;
    }
}
static int row_y(const rows *r, int i) { int y = r->y0; for (int k = 0; k < i; k++) y += kit_row_height(&r->row[k]); return y; }
/* The two buttons of a page: where they are, what they say, what Ink shall do. */
static int buttons(enum page page, const rows *r, box b[2], const char *label[2], int does[2]) {
    if (page == P_SETTINGS) {
        int y = row_y(r, r->n) + 50, w = (WIRE_W - 2 * KIT.edge - GAP) / 2;
        b[0] = (box){KIT.edge, y, w, BUTTON_H}, b[1] = (box){KIT.edge + w + GAP, y, w, BUTTON_H};
        label[0] = "Restart", label[1] = "Power off", does[0] = INK_RESTART, does[1] = INK_OFF;
        return 2;
    }
    if (page == P_KINDLE) {
        int y = row_y(r, r->n) + 70;
        b[0] = (box){KIT.edge, y, WIRE_W - 2 * KIT.edge, BUTTON_H}, b[1] = (box){KIT.edge, y + BUTTON_H + GAP, WIRE_W - 2 * KIT.edge, BUTTON_H};
        label[0] = "Open the original Kindle screen once", label[1] = "Open Inkwell", does[0] = INK_STOCK, does[1] = INK_INKWELL;
        return 2;
    }
    return 0;
}

/* ---- the battery page ---- */
enum { SWITCHES = 3, SWITCH_Y = 880, SWITCH_STEP = 150 };      /* the middles of the three switches */
static const int SETS[SWITCHES] = {WIRE_SAVER, WIRE_SAVER_AT_TEN, WIRE_LIMIT};
static const char *const SWITCH_NAME[SWITCHES] = {"Battery saver", "On at 10 %", "Stop charging at 80 %"};
static int switch_y(int i) { return SWITCH_Y + i * SWITCH_STEP; }
static int switch_state(const world *w, int i) { return i == 2 && !w->can_limit ? KIT_NOT : (i == 0 ? w->saver : i == 1 ? w->at_ten : w->limit) ? KIT_ON : KIT_FREE; }
static const char *switch_words(const world *w, int i) {
    if (i == 0) return "Dim light, a still Home, and sleep after 5 minutes.";
    if (i == 1) return "Turns the saver on by itself at 10 %.";
    return w->can_limit ? "Stops at 80 % and starts again below 75 %." : "This Kindle can't stop charging.";
}
static box switch_row(int i) { return (box){KIT.edge, switch_y(i) - 50, WIRE_W - 2 * KIT.edge, 100 + 44}; }
static int switch_at(const settings *s, int x, int y) { /* which one, -1 none; the pale one is never hit */
    box b[SWITCHES];
    for (int i = 0; i < SWITCHES; i++) b[i] = switch_row(i);
    int i = kit_nearest(b, SWITCHES, x, y);
    return i >= 0 && switch_state(&s->w, i) != KIT_NOT ? i : -1;
}
enum { GX = 140, GY = 700, GW = 868, GH = 240 }; /* the corner of the two axes, and their length */
static void words(paper *p, int px, int x, int top, const char *t, int right) {
    int w = kit_width(KIT_PLAIN, px, t), at = right ? x - w : x;
    kit_bare(p, (box){at - 6, top - 4, w + 12, px + 14});
    kit_text(p, KIT_PLAIN, px, at, top, t, kit_now()->text);
}
static void battery_draw(paper *p, const settings *s) {
    const world *w = &s->w;
    char t[32];
    percent_text(t, sizeof t, w->battery);
    kit_bare(p, (box){KIT.edge, 228, (int)kit_hand_width(t, 100) + 24, 130});
    kit_hand(p, t, 64, 340, 100, KIT_LEFT);
    words(p, 32, 64, 372, w->charging ? "Charging" : "Not charging", 0);
    kit_pen k = kit_take(p, 520);
    kit_lines(&k, KIT_P({GX, GY - GH}, {GX, GY}, {GX, GY}, {GX + GW, GY}), 5.5f, 1.3f, 1);
    for (int v = 50; v <= 100; v += 50) {
        int y = GY - GH * v / 100;
        for (int x = GX + 8; x < GX + GW; x += 9) kit_fill(p, (box){x, y, 2, 1}, kit_now()->line);
        snprintf(t, sizeof t, "%d", v);
        words(p, 28, GX - 20, y - 18, t, 1);
    }
    words(p, 28, GX, GY + 20, "24 hours ago", 0);
    words(p, 28, GX + GW, GY + 20, "now", 1);
    for (int i = 0; i < SWITCHES; i++) {
        kit_switch(p, KIT.edge, switch_y(i), SWITCH_NAME[i], switch_state(w, i));
        words(p, 28, KIT.edge + 4, switch_y(i) + 44, switch_words(w, i), 0);
    }
    if (w->n < 2) {
        const char *m = "The graph fills in over the next few hours.";
        words(p, 28, GX + GW / 2 - kit_width(KIT_PLAIN, 28, m) / 2, GY - GH * 3 / 4 - 14, m, 0);
        return;
    }
    float xy[2 * WORLD_POINTS];
    int m = 0, run = 0;
    for (int i = 0; i <= w->n; i++) { /* a pause of over half an hour (off, asleep) leaves a gap */
        if (i == w->n || (i && w->at[i] - w->at[i - 1] > 1800)) {
            if (m >= 2) kit_stroke(p, xy, m, 8, (unsigned)(521 + run++));
            m = 0;
            if (i == w->n) break;
        }
        float x = GX + GW * (float)(w->at[i] - (w->now - 24 * 3600)) / (24 * 3600), y = GY - GH * (float)w->percent[i] / 100;
        xy[2 * m] = x < GX ? GX : x > GX + GW ? GX + GW : x, xy[2 * m + 1] = y;
        m++;
    }
}

/* ---- the app ---- */
static void draw(ink_app *a, paper *p, box part) {
    (void)part;
    const settings *s = a->me;
    rows r;
    box b[2];
    int does[2];
    const char *label[2];
    rows_of(s, s->page, &r);
    kit_header(p, &(kit_head){.title = TITLE[s->page]});
    for (int i = 0; i < r.n; i++) kit_row_draw(p, row_y(&r, i), 0, &r.row[i]);
    if (s->page == P_BATTERY) battery_draw(p, s);
    for (int i = 0, n = buttons(s->page, &r, b, label, does); i < n; i++) kit_button(p, b[i], label[i], a->no_power ? KIT_NOT : KIT_FREE);
}
static int button_at(const ink_app *a, const rows *r, int x, int y, box *dark) { /* what Ink shall do; 0: no button there */
    const settings *s = a->me;
    box b[2];
    const char *label[2];
    int does[2];
    for (int i = 0, n = a->no_power ? 0 : buttons(s->page, r, b, label, does); i < n; i++) if (kit_hit(b[i], x, y) == 0) { *dark = b[i]; return does[i]; }
    return 0;
}
static void go(ink_app *a, enum page page) {
    settings *s = a->me;
    s->page = page;
    ink_change(a, ink_all(a));
}
static void show(ink_app *a, const char *place, int kind) {
    settings *s = a->me;
    int page;
    world_read(&s->w); /* the numbers are as of now */
    if (kind == WIRE_NEW && sscanf(place, "%d", &page) == 1 && page >= 0 && page < PAGES) s->page = (enum page)page;
    ink_change(a, ink_all(a));
}
static void hide(ink_app *a, char place[WIRE_TEXT]) { snprintf(place, WIRE_TEXT, "%d", (int)((settings *)a->me)->page); }
static box thing(ink_app *a, int x, int y, int row) {
    int i;
    (void)row;
    const settings *s = a->me;
    box dark = {0, 0, 0, 0};
    rows r;
    paper p = {0, WIRE_W, WIRE_H, WIRE_STRIDE, ink_all(a)};
    kit_head head = {.title = TITLE[s->page]};
    if (kit_header_hit(&head, x, y, &dark) >= 0) return dark;
    rows_of(s, s->page, &r);
    for (int i = 0; i < r.n; i++) if (s->page == P_SETTINGS && kit_row_hit(&p, row_y(&r, i), &r.row[i], x, y, &dark) >= 0) return dark;
    if (s->page == P_BATTERY && (i = switch_at(s, x, y)) >= 0) return kit_switch_box(KIT.edge, switch_y(i), SWITCH_NAME[i]);
    return button_at(a, &r, x, y, &dark) ? dark : (box){0, 0, 0, 0};
}
static int back(ink_app *a) {
    settings *s = a->me;
    if (s->page == P_SETTINGS) return 0;
    go(a, P_SETTINGS);
    return 1;
}
static void tapped(ink_app *a, int x, int y, int row) {
    (void)row;
    settings *s = a->me;
    box dark;
    rows r;
    paper p = {0, WIRE_W, WIRE_H, WIRE_STRIDE, ink_all(a)};
    kit_head head = {.title = TITLE[s->page]};
    if (kit_header_hit(&head, x, y, &dark) == 0) { if (!back(a)) ink_leave(a); return; }
    rows_of(s, s->page, &r);
    int does = button_at(a, &r, x, y, &dark), on = s->page == P_BATTERY ? switch_at(s, x, y) : -1;
    if (does) { ink_system(a, does); return; }
    if (on >= 0) { /* Ink does it; what is shown follows at once, and is read again the next time he comes */
        int *value = on == 0 ? &s->w.saver : on == 1 ? &s->w.at_ten : &s->w.limit;
        *value = !*value, ink_set(a, SETS[on], *value), ink_change(a, ink_all(a));
        return;
    }
    for (int i = 0; s->page == P_SETTINGS && i < r.n; i++) {
        if (kit_row_hit(&p, row_y(&r, i), &r.row[i], x, y, &dark) < 0) continue;
        if (i == 0) ink_open_app(a, "wifi");
        else go(a, i == 1 ? P_BATTERY : P_KINDLE);
        return;
    }
}
int main(void) {
    static ink_app app;
    static settings s;
    return ink_run(&app, &(ink_calls){.show = show, .draw = draw, .thing = thing, .tapped = tapped, .back = back, .hide = hide}, &s);
}
