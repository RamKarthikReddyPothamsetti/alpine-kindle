/* settings.c: Settings of InkOS: three pages (Settings, Battery, This Kindle), the entries, order and words of today's app (apps/ports/settings.patch).
 * All drawing is the kit's. What needs the outside lies in world.h. Restart, Shut down, the original Kindle screen and Inkwell are for Ink to do: it asks him
 * first. An Ink that is only on trial cannot (no_power): then they are pale and never hit. */
#include "app.h"
#include "shape.h"
#include "world.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum page { P_SETTINGS, P_BATTERY, P_KINDLE, PAGES };
enum { BUTTON_H = 88, GAP = 24, LOOKS_MS = 700 };
static const char *const TITLE[PAGES] = {"Settings", "Battery", "This Kindle"};
enum { ABOUT = 32 };
typedef struct { const char *name; char is[64]; } fact; /* a line of "This Kindle"; nothing in `is`: the name of a group */
typedef struct { enum page page; world w; fact about[ABOUT]; int lines; } settings;

/* ---- the words of the values ---- */
static void size_text(char *out, size_t n, long mb, const char *tail) {
    if (mb >= 1024) snprintf(out, n, "%.1f GB%s", mb / 1024.0, tail);
    else snprintf(out, n, "%ld MB%s", mb, tail);
}
static void percent_text(char *out, size_t n, int p) { if (p < 0) snprintf(out, n, "? %%"); else snprintf(out, n, "%d %%", p); }

/* What the three things of the first page say. */
enum { THINGS = 3 };
static void things_of(const world *w, char t[THINGS][64]) {
    snprintf(t[0], sizeof t[0], "%s", w->net[0] ? w->net : "Not connected");
    percent_text(t[1], sizeof t[1], w->battery);
    size_text(t[2], sizeof t[2], w->storage_free, " free");
}
static void words(paper *p, int px, int x, int top, const char *t, int right) { kit_type(p, KIT_PLAIN, px, right ? x - kit_width(KIT_PLAIN, px, t) : x, top + kit_above(KIT_PLAIN, px), t, kit_now()->text); }
/* "This Kindle": all that is known about it, in groups, on a paper that scrolls. What the Kindle does not tell has no line. */
enum { ABOUT_HEAD = 104, ABOUT_ROW = 66 };
static int about_of(const world *w, fact *f) {
    int n = 0;
    char a[16], b[16];
#define GROUP(what) f[n++] = (fact){what, ""}
#define FACT(known, what, ...) do { if (known) f[n].name = what, snprintf(f[n].is, sizeof f[n].is, __VA_ARGS__), n++; } while (0)
    GROUP("Device");
    FACT(w->model, "Model", "%s", w->model);
    FACT(w->chip, "Processor", "%s", w->chip);
    FACT(w->screen, "Screen", "%s", w->screen);
    FACT(w->radio, "Wi-Fi", "%s", w->radio);
    GROUP("System");
    FACT(w->built[0], "InkOS, built on", "%s", w->built + strspn(w->built, " "));
    FACT(w->alpine[0], "Alpine Linux", "%s", w->alpine);
    FACT(w->kernel[0], "Linux kernel", "%s", w->kernel);
    long days = w->up / 86400, hours = w->up % 86400 / 3600;
    if (days > 0) FACT(1, "Running for", "%ld day%s, %ld hour%s", days, days == 1 ? "" : "s", hours, hours == 1 ? "" : "s");
    else FACT(1, "Running for", "%ld h %ld min", hours, w->up / 60 % 60);
    GROUP("Storage and memory");
    size_text(a, sizeof a, w->storage_all - w->storage_free, ""), size_text(b, sizeof b, w->storage_all, "");
    FACT(w->storage_all, "Your files", "%s of %s used", a, b);
    size_text(a, sizeof a, w->system_all - w->system_free, ""), size_text(b, sizeof b, w->system_all, "");
    FACT(w->system_all, "System", "%s of %s used", a, b);
    FACT(w->memory_all, "Memory", "%ld of %ld MB used", w->memory_used, w->memory_all);
    GROUP("Battery");
    FACT(w->battery >= 0, "Level", "%d %%, %s", w->battery, w->charging ? "charging" : "not charging");
    FACT(w->holds > 0, "Capacity when full", "%d mAh", w->holds);
    FACT(w->cycles >= 0, "Charge cycles", "%d", w->cycles);
    FACT(w->warm > 0, "Temperature", "%d °C", w->warm);
    FACT(w->millivolts > 0, "Voltage", "%d.%02d V", w->millivolts / 1000, w->millivolts % 1000 / 10);
    GROUP("Network");
    FACT(1, "Connected to", "%s", w->net[0] ? w->net : "Nothing");
    FACT(w->address[0], "Address", "%s", w->address);
    FACT(w->dbm < 0, "Signal", "%s (%d dBm)", kit_signal(0, w->dbm) == 3 ? "Strong" : kit_signal(0, w->dbm) == 2 ? "Fair" : "Weak", w->dbm);
#undef GROUP
#undef FACT
    return n;
}
static int about_y(const fact *f, int n) { int y = 0; for (int i = 0; i < n; i++) y += f[i].is[0] ? ABOUT_ROW : ABOUT_HEAD; return y; } /* where line n begins */
static void about_draw(paper *p, const fact *f, int n, int from) {
    char fit[64];
    for (int i = 0; i < n; i++) {
        int y = about_y(f, i) - from, end = p->w - KIT.edge, name = KIT.edge + kit_width(KIT_PLAIN, 32, f[i].name);
        if (y >= p->h || y + ABOUT_HEAD <= 0) continue;
        if (!f[i].is[0]) { kit_hand(p, f[i].name, KIT.edge, y + 82, 26, KIT_LEFT); continue; }
        kit_fit(KIT_PLAIN, 32, f[i].is, end - name - 40, fit, sizeof fit);
        words(p, 32, KIT.edge, y + 14, f[i].name, 0), words(p, 32, end, y + 14, fit, 1);
    }
}
/* ---- the first page: three things on a board, each as it is now ---- */
enum { BOARD_Y = 560 };
static box thing_box(int wide, int i) { const int w = (wide - 2 * KIT.edge - (THINGS - 1) * GAP) / THINGS; return (box){KIT.edge + i * (w + GAP), 270, w, 432}; }
static void waves(kit_pen *k, float x, float y, float r, int side) { /* one arc beside the antenna */
    kit_pt at[7];
    for (int i = 0; i < 7; i++) { const float a = (float)(i - 3) * .27f; at[i] = (kit_pt){x + (float)side * r * cosf(a), y + r * sinf(a)}; }
    kit_line(k, at, 7, 5.5f, .7f, 1);
}
static void router(paper *p, float x, int signal) { /* signal: 0 none to 3; the arcs that are missing are grey, as everywhere */
    const float y = BOARD_Y, a = x + 54;
    kit_pen k = kit_take(p, 610);
    kit_lines(&k, KIT_P({a, y - 70}, {a, y - 164}), 7, .8f, 1), kit_disc(&k, a, y - 170, 10, 1);
    kit_block(&k, (box){(int)x - 104, BOARD_Y - 74, 208, 72}, 11, KIT.pen_hold, 0);
    for (int i = 0; i < 3; i++) kit_disc(&k, x - 72 + 26.f * (float)i, y - 36, 6, 1);
    for (int i = 0; i < 3; i++) k.pale = i >= signal, waves(&k, a, y - 170, 30 + 22.f * (float)i, 1), waves(&k, a, y - 170, 30 + 22.f * (float)i, -1);
}
static void cell(paper *p, float x, int percent) {
    const int l = (int)x - 64, full = 176, high = percent < 0 ? 0 : full * percent / 100;
    kit_pen k = kit_take(p, 620);
    kit_block(&k, (box){(int)x - 28, BOARD_Y - 236, 56, 30}, 8, KIT.pen_hold, 0), kit_block(&k, (box){l, BOARD_Y - 210, 128, 208}, 11, KIT.pen_hold, 0);
    if (high > 4) { const float x0 = (float)l + 16, x1 = (float)l + 102, y1 = BOARD_Y - 18, y0 = y1 - (float)high; kit_shape(&k, KIT_P({x0, y0}, {x1, y0}, {x1, y1}, {x0, y1}), 2, 1); }
}
static void kindle(paper *p, float x) {
    const int l = (int)x - 84, t = BOARD_Y - 234;
    const float X = (float)l + 18, Y = (float)t + 20, m = (float)l + 78;
    kit_pen k = kit_take(p, 630);
    kit_block(&k, (box){l, t, 168, 232}, 11, KIT.pen_hold, 0);
    kit_shape(&k, KIT_P({X, Y}, {X + 120, Y}, {X + 120, Y + 160}, {X, Y + 160}), 3, -1);
    kit_disc(&k, m - 24, Y + 62, 7, 1), kit_disc(&k, m + 24, Y + 62, 7, 1);
    kit_line(&k, KIT_P({m - 26, Y + 94}, {m - 12, Y + 106}, {m + 12, Y + 106}, {m + 26, Y + 94}), 5, .6f, 1);
}
static void things_draw(paper *p, const world *w) {
    static const char *const name[THINGS] = {"Wi-Fi", "Battery", "This Kindle"};
    char t[THINGS][64];
    things_of(w, t);
    kit_pen k = kit_take(p, 600);
    kit_block(&k, (box){KIT.edge - 24, BOARD_Y, p->w - 2 * KIT.edge + 48, 20}, 8, KIT.pen_hold, 0);
    for (int i = 0; i < THINGS; i++) {
        const box b = thing_box(p->w, i);
        const float x = (float)b.x + (float)b.w / 2;
        char fit[80];
        if (i == 0) router(p, x, !w->net[0] ? 0 : !w->dbm || w->dbm > -60 ? 3 : w->dbm > -72 ? 2 : 1);
        else if (i == 1) cell(p, x, w->battery);
        else kindle(p, x);
        kit_hand(p, name[i], x, BOARD_Y + 78, KIT.heading, KIT_MIDDLE);
        kit_fit(KIT_PLAIN, KIT.second_px, t[i], b.w, fit, sizeof fit);
        words(p, KIT.second_px, (int)x - kit_width(KIT_PLAIN, KIT.second_px, fit) / 2, BOARD_Y + 100, fit, 0);
    }
}
/* The two buttons of a page: where they are, what they say, what Ink shall do. wide: how wide the page is. */
static int buttons(enum page page, int low, int wide, box b[2], const char *label[2], int does[2]) {
    if (page == P_SETTINGS) {
        int y = BOARD_Y + 230, w = (wide - 2 * KIT.edge - GAP) / 2;
        b[0] = (box){KIT.edge, y, w, BUTTON_H}, b[1] = (box){KIT.edge + w + GAP, y, w, BUTTON_H};
        label[0] = "Restart", label[1] = "Shut down", does[0] = INK_RESTART, does[1] = INK_OFF;
        return 2;
    }
    if (page == P_KINDLE) {
        int y = low + 60; /* on the paper, below the last line */
        b[0] = (box){KIT.edge, y, wide - 2 * KIT.edge, BUTTON_H}, b[1] = (box){KIT.edge, y + BUTTON_H + GAP, wide - 2 * KIT.edge, BUTTON_H};
        label[0] = "Open the original Kindle screen once", label[1] = "Open Inkwell", does[0] = INK_STOCK, does[1] = INK_INKWELL;
        return 2;
    }
    return 0;
}

/* ---- the battery page ---- */
/* Four rows below the graph: the saver with its three modes, when normal and when ultra starts by itself, and the limit for charging. */
enum { R_SAVER, R_NORMAL_AT, R_ULTRA_AT, R_LIMIT, ROWS, MODES = 3, STEP = 5, AT_MOST = 50 };
enum { GX = 140, GY = 640, GH = 200, KEY = 92, TURNED_X = 464 };              /* the corner of the two axes, and how high the graph is; a minus or a plus; where the rows begin on a turned page */
/* How long the graph is, and where the rows begin: below the graph, or beside it on a turned page, which is not high enough for both. */
typedef struct { int graph, x, y; } places;
static places places_of(box all) { return all.w > all.h ? (places){TURNED_X - GX - 4, TURNED_X, KIT.header} : (places){all.w - GX - KIT.edge, 0, 712}; }
static const char *const MODE_NAME[MODES] = {"Off", "Normal", "Ultra"};
static const short MODE_X[MODES + 1] = {0, 128, 320, 484};    /* the three buttons from the first one's left edge on; the last: where they end, with a gap */
static const char *mode_words(int saver) {
    return saver == 2 ? "Light, Wi-Fi, videos and movement off. Sleep after 2 minutes." : saver ? "Dim light, a still Home, sleep after 5 minutes." : "Full light, sleep after 15 minutes.";
}
static kit_row battery_row(const world *w, box all, int i) {
    const int x = places_of(all).x;
    if (i == R_SAVER) return (kit_row){.name = "Saver", .second = mode_words(w->saver), .by_hand = 1, .x = x};
    if (i == R_LIMIT) return (kit_row){.name = "Stop charging at 80 %", .second = w->can_limit ? "Starts again below 75 %." : "This Kindle can't stop charging.", .by_hand = 1, .x = x,
        .toggle = 1 + (!w->can_limit ? KIT_NOT : w->limit ? KIT_ON : KIT_FREE), .state = w->can_limit ? KIT_FREE : KIT_NOT, .last = 1};
    return (kit_row){.name = i == R_NORMAL_AT ? "Normal starts at" : "Ultra starts at", .by_hand = 1, .x = x};
}
static int row_y(const world *w, box all, int i) { int y = places_of(all).y; for (int k = 0; k < i; k++) { kit_row r = battery_row(w, all, k); y += kit_row_height(&r); } return y; }
static box mode_box(const world *w, box all, int m) { return (box){all.w - KIT.right - MODE_X[MODES] + 12 + MODE_X[m], row_y(w, all, R_SAVER) + 24, MODE_X[m + 1] - MODE_X[m] - 12, 78}; }
static box key_box(const world *w, box all, int i, int plus) { return (box){all.w - KIT.right - (plus ? KEY : 2 * KEY + 170), row_y(w, all, i) + 34, KEY, 84}; }
/* What lies at this place: which = 10 * row + the mode, or + 0 for minus and 1 for plus. -1: nothing. What is not possible is never hit. */
static int battery_at(const settings *s, const paper *p, box all, int x, int y, box *dark) {
    const world *w = &s->w;
    for (int m = 0; m < MODES; m++) if (kit_hit(mode_box(w, all, m), x, y) == 0) { *dark = mode_box(w, all, m); return m; }
    for (int i = R_NORMAL_AT; i <= R_ULTRA_AT; i++) for (int plus = 0; plus < 2; plus++) {
        const int at = w->at[i - R_NORMAL_AT];
        if (kit_hit(key_box(w, all, i, plus), x, y) == 0 && (plus ? at < AT_MOST : at > 0)) { *dark = key_box(w, all, i, plus); return 10 * i + plus; }
    }
    kit_row r = battery_row(w, all, R_LIMIT);
    return kit_row_hit(p, row_y(w, all, R_LIMIT), &r, x, y, dark) >= 0 ? 10 * R_LIMIT : -1;
}
static void key_draw(paper *p, box b, int plus, int can) {
    const float x = (float)b.x + (float)b.w / 2 - 3, y = (float)b.y + (float)b.h / 2 - 3;
    kit_button(p, b, "", can ? KIT_FREE : KIT_NOT);
    kit_pen k = kit_take(p, 530);
    k.pale = !can, kit_lines(&k, KIT_P({x - 14, y}, {x + 14, y}), 5, .5f, 1);
    if (plus) kit_lines(&k, KIT_P({x, y - 14}, {x, y + 14}), 5, .5f, 1);
}
static void rows_draw(paper *p, const world *w, box all) {
    for (int i = 0; i < ROWS; i++) { kit_row r = battery_row(w, all, i); kit_row_draw(p, row_y(w, all, i), 0, &r); }
    for (int m = 0; m < MODES; m++) kit_button(p, mode_box(w, all, m), MODE_NAME[m], w->saver == m ? KIT_ON : KIT_FREE);
    for (int i = R_NORMAL_AT; i <= R_ULTRA_AT; i++) {
        const int at = w->at[i - R_NORMAL_AT];
        const box less = key_box(w, all, i, 0), more = key_box(w, all, i, 1);
        char t[16];
        if (at) snprintf(t, sizeof t, "%d %%", at); else snprintf(t, sizeof t, "never");
        key_draw(p, less, 0, at > 0), key_draw(p, more, 1, at < AT_MOST);
        kit_hand(p, t, (float)(less.x + less.w + more.x) / 2, less.y + 58, 43, KIT_MIDDLE);
    }
}
static void battery_draw(paper *p, const settings *s, box all) {
    const world *w = &s->w;
    const places at = places_of(all);
    const int GW = at.graph;
    char t[32];
    percent_text(t, sizeof t, w->battery);
    kit_bare(p, (box){KIT.edge, 228, (int)kit_hand_width(t, 100) + 24, 130});
    kit_hand(p, t, KIT.edge, 340, 100, KIT_LEFT);
    words(p, 32, KIT.edge, 372, w->charging ? "Charging" : "Not charging", 0);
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
    rows_draw(p, w, all);
    if (w->n < 2) {
        const char *m = "The graph fills in over the next few hours.";
        words(p, 28, GX + GW / 2 - kit_width(KIT_PLAIN, 28, m) / 2, GY - GH * 3 / 4 - 14, m, 0);
        return;
    }
    float xy[2 * WORLD_POINTS];
    int m = 0, run = 0;
    for (int i = 0; i <= w->n; i++) { /* a pause of over half an hour (off, asleep) leaves a gap */
        if (i == w->n || (i && w->when[i] - w->when[i - 1] > 1800)) {
            if (m >= 2) kit_stroke(p, xy, m, 8, (unsigned)(521 + run++));
            m = 0;
            if (i == w->n) break;
        }
        float x = GX + GW * (float)(w->when[i] - (w->now - 24 * 3600)) / (24 * 3600), y = GY - GH * (float)w->percent[i] / 100;
        xy[2 * m] = x < GX ? GX : x > GX + GW ? GX + GW : x, xy[2 * m + 1] = y;
        m++;
    }
}

/* ---- the app ---- */
static void draw(ink_app *a, paper *p, box part) {
    (void)part;
    const settings *s = a->me;
    box b[2];
    int does[2];
    const char *label[2];
    kit_header(p, &(kit_head){.title = TITLE[s->page]});
    if (s->page == P_SETTINGS) things_draw(p, &s->w);
    if (s->page == P_BATTERY) battery_draw(p, s, ink_all(a));
    for (int i = 0, n = s->page == P_KINDLE ? 0 : buttons(s->page, 0, ink_all(a).w, b, label, does); i < n; i++) kit_button(p, b[i], label[i], a->no_power ? KIT_NOT : KIT_FREE);
}
static void strip(ink_app *a, paper *p, int from, int to) {
    const settings *s = a->me;
    box b[2];
    int does[2], low = about_y(s->about, s->lines);
    const char *label[2];
    (void)to;
    about_draw(p, s->about, s->lines, from);
    for (int i = 0, n = buttons(P_KINDLE, low, ink_all(a).w, b, label, does); i < n; i++) b[i].y -= from, kit_button(p, b[i], label[i], a->no_power ? KIT_NOT : KIT_FREE);
}
static int button_at(const ink_app *a, int x, int y, box *dark) { /* what Ink shall do; 0: no button there */
    const settings *s = a->me;
    box b[2];
    const char *label[2];
    int does[2];
    for (int i = 0, n = a->no_power ? 0 : buttons(s->page, about_y(s->about, s->lines), ink_all(a).w, b, label, does); i < n; i++) if (kit_hit(b[i], x, y) == 0) { *dark = b[i]; return does[i]; }
    return 0;
}
static void page_new(ink_app *a, int place) {
    settings *s = a->me;
    box all = ink_all(a), window = {0, KIT.header, all.w, all.h - KIT.header};
    s->lines = about_of(&s->w, s->about);
    int rows = about_y(s->about, s->lines) + 60 + 2 * BUTTON_H + GAP + 60, most = rows > window.h ? rows - window.h : 0;
    if (s->page == P_KINDLE) ink_paper(a, window, rows, place > most ? most : place); else ink_paper(a, (box){0, 0, 0, 0}, 0, 0);
    ink_change(a, all);
}
static void go(ink_app *a, enum page page) {
    settings *s = a->me;
    s->page = page;
    page_new(a, 0);
}
static void show(ink_app *a, const char *place, int kind) {
    settings *s = a->me;
    int page;
    ink_can_turn(a, 1);
    world_read(&s->w); /* the numbers are as of now */
    if (kind == WIRE_NEW && sscanf(place, "%d", &page) == 1 && page >= 0 && page < PAGES) s->page = (enum page)page;
    page_new(a, INK_STAY); /* Ink keeps the place on the paper */
}
static void hide(ink_app *a, char place[WIRE_TEXT]) { snprintf(place, WIRE_TEXT, "%d", (int)((settings *)a->me)->page); }
static box thing(ink_app *a, int x, int y, int row) {
    const settings *s = a->me;
    box dark = {0, 0, 0, 0};
    if (row >= 0) return button_at(a, x, row, &dark) ? dark : (box){0, 0, 0, 0};
    const box all = ink_all(a);
    paper p = page_paper(a, all.h);
    kit_head head = {.title = TITLE[s->page], .w = all.w};
    if (kit_header_hit(&head, x, y, &dark) >= 0) return dark;
    for (int i = 0; i < THINGS; i++) if (s->page == P_SETTINGS && box_has(thing_box(all.w, i), x, y)) return thing_box(all.w, i);
    if (s->page == P_BATTERY && battery_at(s, &p, all, x, y, &dark) >= 0) return dark;
    return button_at(a, x, y, &dark) ? dark : (box){0, 0, 0, 0};
}
static int back(ink_app *a) {
    settings *s = a->me;
    if (s->page == P_SETTINGS) return 0;
    go(a, P_SETTINGS);
    return 1;
}
static void tapped(ink_app *a, int x, int y, int row) {
    settings *s = a->me;
    box dark;
    if (row >= 0) { int does = button_at(a, x, row, &dark); if (does) ink_system(a, does); return; }
    const box all = ink_all(a);
    paper p = page_paper(a, all.h);
    kit_head head = {.title = TITLE[s->page], .w = all.w};
    if (kit_header_hit(&head, x, y, &dark) == 0) { if (!back(a)) ink_leave(a); return; }
    int does = button_at(a, x, y, &dark), on = s->page == P_BATTERY ? battery_at(s, &p, all, x, y, &dark) : -1;
    if (does) { ink_system(a, does); return; }
    if (on >= 0) { /* Ink does it; what is shown follows at once. A moment later the page looks again: a mode may have started by itself, as he has set it just now */
        world *w = &s->w;
        const int row = on / 10, to = on % 10;
        if (row == R_SAVER) w->saver = to, ink_set(a, WIRE_SAVER, to);
        else if (row == R_LIMIT) w->limit = !w->limit, ink_set(a, WIRE_LIMIT, w->limit);
        else { int *at = &w->at[row - R_NORMAL_AT]; *at += to ? STEP : -STEP, *at -= *at % STEP, ink_set(a, row == R_NORMAL_AT ? WIRE_SAVER_AT : WIRE_ULTRA_AT, *at); }
        ink_change(a, ink_all(a)), ink_timer(a, LOOKS_MS);
        return;
    }
    for (int i = 0; s->page == P_SETTINGS && i < THINGS; i++) {
        if (!box_has(thing_box(all.w, i), x, y)) continue;
        if (i == 0) ink_open_app(a, "wifi");
        else go(a, i == 1 ? P_BATTERY : P_KINDLE);
        return;
    }
}
static void timer(ink_app *a) {
    settings *s = a->me;
    const world was = s->w;
    world_read(&s->w);
    if (s->page == P_BATTERY && (was.saver != s->w.saver || was.at[0] != s->w.at[0] || was.at[1] != s->w.at[1] || was.limit != s->w.limit)) ink_change(a, ink_all(a));
}
int main(void) {
    static ink_app app;
    static settings s;
    return ink_run(&app, &(ink_calls){.show = show, .draw = draw, .strip = strip, .thing = thing, .tapped = tapped, .back = back, .hide = hide, .timer = timer}, &s);
}
