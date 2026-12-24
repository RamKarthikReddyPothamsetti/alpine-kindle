/* settings.c: Settings of InkOS: three pages (Settings, Battery, This Kindle), the entries, order and words of today's app (apps/ports/settings.patch).
 * All drawing is the kit's. What needs the outside lies in world.h. Restart, Power off, the original Kindle screen and Inkwell are for Ink to do: it asks him
 * first. An Ink that is only on trial cannot (no_power): then they are pale and never hit. */
#include "app.h"
#include "shape.h"
#include "world.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum page { P_SETTINGS, P_BATTERY, P_KINDLE, PAGES };
enum { BUTTON_H = 88, GAP = 24 };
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

/* The rows of a page. Texts live in `t`, which the caller keeps. */
typedef struct { char t[3][64]; kit_row row[3]; int n, y0; } rows;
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
    }
}
static void words(paper *p, int px, int x, int top, const char *t, int right) {
    int w = kit_width(KIT_PLAIN, px, t), at = right ? x - w : x;
    kit_bare(p, (box){at - 6, top - 4, w + 12, px + 14});
    kit_text(p, KIT_PLAIN, px, at, top, t, kit_now()->text);
}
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
static int row_y(const rows *r, int i) { int y = r->y0; for (int k = 0; k < i; k++) y += kit_row_height(&r->row[k]); return y; }
/* The two buttons of a page: where they are, what they say, what Ink shall do. wide: how wide the page is. */
static int buttons(enum page page, const rows *r, int low, int wide, box b[2], const char *label[2], int does[2]) {
    if (page == P_SETTINGS) {
        int y = row_y(r, r->n) + 50, w = (wide - 2 * KIT.edge - GAP) / 2;
        b[0] = (box){KIT.edge, y, w, BUTTON_H}, b[1] = (box){KIT.edge + w + GAP, y, w, BUTTON_H};
        label[0] = "Restart", label[1] = "Power off", does[0] = INK_RESTART, does[1] = INK_OFF;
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
enum { SWITCHES = 3, SWITCH_STEP = 150 };
enum { GX = 140, GY = 700, GH = 240 };                         /* the corner of the two axes, and how high the graph is */
/* How long the graph is, and where the first of the switches stands (y: its middle): below the graph, or beside it on a turned page, which is not high enough for both. */
typedef struct { int graph, x, y; } places;
static places places_of(box all) { return all.w > all.h ? (places){all.w / 2 - GX - 64, all.w / 2, 290} : (places){all.w - GX - 64, KIT.edge, 880}; }
static const int SETS[SWITCHES] = {WIRE_SAVER, WIRE_SAVER_AT_TEN, WIRE_LIMIT};
static const char *const SWITCH_NAME[SWITCHES] = {"Battery saver", "On at 10 %", "Stop charging at 80 %"};
static int switch_y(box all, int i) { return places_of(all).y + i * SWITCH_STEP; }
static int switch_state(const world *w, int i) { return i == 2 && !w->can_limit ? KIT_NOT : (i == 0 ? w->saver : i == 1 ? w->at_ten : w->limit) ? KIT_ON : KIT_FREE; }
static const char *switch_words(const world *w, int i) {
    if (i == 0) return "Dim light, a still Home, and sleep after 5 minutes.";
    if (i == 1) return "Turns the saver on by itself at 10 %.";
    return w->can_limit ? "Stops at 80 % and starts again below 75 %." : "This Kindle can't stop charging.";
}
static box switch_row(box all, int i) { int x = places_of(all).x; return (box){x, switch_y(all, i) - 50, all.w - KIT.edge - x, 100 + 44}; }
static int switch_at(const settings *s, box all, int x, int y) { /* which one, -1 none; the pale one is never hit */
    box b[SWITCHES];
    for (int i = 0; i < SWITCHES; i++) b[i] = switch_row(all, i);
    int i = kit_nearest(b, SWITCHES, x, y);
    return i >= 0 && switch_state(&s->w, i) != KIT_NOT ? i : -1;
}
static void battery_draw(paper *p, const settings *s, box all) {
    const world *w = &s->w;
    const places at = places_of(all);
    const int GW = at.graph;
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
        kit_switch(p, at.x, switch_y(all, i), SWITCH_NAME[i], switch_state(w, i));
        words(p, 28, at.x + 4, switch_y(all, i) + 44, switch_words(w, i), 0);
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
    if (s->page == P_BATTERY) battery_draw(p, s, ink_all(a));
    for (int i = 0, n = s->page == P_KINDLE ? 0 : buttons(s->page, &r, 0, ink_all(a).w, b, label, does); i < n; i++) kit_button(p, b[i], label[i], a->no_power ? KIT_NOT : KIT_FREE);
}
static void strip(ink_app *a, paper *p, int from, int to) {
    const settings *s = a->me;
    box b[2];
    int does[2], low = about_y(s->about, s->lines);
    const char *label[2];
    (void)to;
    about_draw(p, s->about, s->lines, from);
    for (int i = 0, n = buttons(P_KINDLE, 0, low, ink_all(a).w, b, label, does); i < n; i++) b[i].y -= from, kit_button(p, b[i], label[i], a->no_power ? KIT_NOT : KIT_FREE);
}
static int button_at(const ink_app *a, const rows *r, int x, int y, box *dark) { /* what Ink shall do; 0: no button there */
    const settings *s = a->me;
    box b[2];
    const char *label[2];
    int does[2];
    for (int i = 0, n = a->no_power ? 0 : buttons(s->page, r, about_y(s->about, s->lines), ink_all(a).w, b, label, does); i < n; i++) if (kit_hit(b[i], x, y) == 0) { *dark = b[i]; return does[i]; }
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
    int i;
    const settings *s = a->me;
    box dark = {0, 0, 0, 0};
    rows r;
    if (row >= 0) return button_at(a, 0, x, row, &dark) ? dark : (box){0, 0, 0, 0};
    const box all = ink_all(a);
    paper p = page_paper(a, all.h);
    kit_head head = {.title = TITLE[s->page], .w = all.w};
    if (kit_header_hit(&head, x, y, &dark) >= 0) return dark;
    rows_of(s, s->page, &r);
    for (int i = 0; i < r.n; i++) if (s->page == P_SETTINGS && kit_row_hit(&p, row_y(&r, i), &r.row[i], x, y, &dark) >= 0) return dark;
    if (s->page == P_BATTERY && (i = switch_at(s, all, x, y)) >= 0) return kit_switch_box(places_of(all).x, switch_y(all, i), SWITCH_NAME[i]);
    return button_at(a, &r, x, y, &dark) ? dark : (box){0, 0, 0, 0};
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
    rows r;
    if (row >= 0) { int does = button_at(a, 0, x, row, &dark); if (does) ink_system(a, does); return; }
    const box all = ink_all(a);
    paper p = page_paper(a, all.h);
    kit_head head = {.title = TITLE[s->page], .w = all.w};
    if (kit_header_hit(&head, x, y, &dark) == 0) { if (!back(a)) ink_leave(a); return; }
    rows_of(s, s->page, &r);
    int does = button_at(a, &r, x, y, &dark), on = s->page == P_BATTERY ? switch_at(s, all, x, y) : -1;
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
    return ink_run(&app, &(ink_calls){.show = show, .draw = draw, .strip = strip, .thing = thing, .tapped = tapped, .back = back, .hide = hide}, &s);
}
