/* home.c: Home of InkOS, the house (contract of what it does: desk/SPEC-house.md). An app like any other: it paints into its page and says what changed.
 *   house.c   the house, its clock, what moves      words.c   bar, date, the page "More"
 *   facts.c   battery, Wi-Fi, computer, the time               pen.h     with what it is drawn
 * Two files lie beside the program: house.bin (the drawing) and apps.txt (Ink's list: what "More" may show). */
#include "app.h"
#include "facts.h"
#include "house.h"
#include "pen.h"
#include "words.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum {
    PIECE_MS = 20000,           /* at rest one piece moves after 20 to 40 s ... */
    STILL_MS = 15 * 60 * 1000,  /* ... until he has not touched it for so long */
    LOOK_MS = 10000,            /* so often it looks at battery, Wi-Fi and computer while he sees it */
    SAVER_LOOK_MS = 60000,      /* the same with the battery saver on */
};
static const box ALL = {0, 0, HOUSE_W, HOUSE_H};
enum page { THE_HOUSE, MORE, NIGHT };
typedef struct {
    house house; facts facts; bar_facts bar; more more;
    enum page page;
    int here, dark, saver;              /* he sees Home; in which look it was painted; the battery saver was on when he came */
    char date[40], list[300];
    unsigned any;                       /* the last random number */
    double next_step, next_piece, next_look, active, looked; /* steady clock */
    box film, filmed;                   /* moved since the last painting; moved since the last picture at rest */
} home;

static unsigned any(home *h) { h->any ^= h->any << 13, h->any ^= h->any >> 17, h->any ^= h->any << 5; return h->any; }
static void piece_later(home *h, double now) { h->next_piece = now + PIECE_MS + any(h) % PIECE_MS; }

/* The page as it is at rest now; tells Ink only what differs from what he sees. waking: the clock still lies in pieces. */
static void settle(ink_app *a, home *h, int waking) {
    house *o = &h->house;
    if (h->page == MORE) o->until = 0, more_draw(o->page, &h->more, !h->dark);
    else {
        house_draw(o, h->page == NIGHT ? HOUSE_NIGHT : waking ? HOUSE_PIECES : HOUSE_RESTS);
        if (!o->file) words_rooms(o->page);
        words_date(o->page, h->date, h->page == NIGHT);
        if (h->page != NIGHT) words_bar(o->page, &h->bar); /* asleep it would go stale */
    }
    ink_change(a, house_out(o, ALL));
}
/* 1: the minute or the day is another one. */
static int look_at_clock(home *h) {
    int hour, minute;
    char was[40];
    memcpy(was, h->date, sizeof was);
    facts_time(facts_clock(&h->facts), &hour, &minute, h->date);
    return house_time(&h->house, hour, minute) | (strcmp(was, h->date) != 0);
}
static int look_at_facts(home *h, double now) {
    bar_facts was = h->bar;
    if (now - h->looked < 1000) return 0;
    facts_read(&h->facts, &h->bar), h->looked = now, h->next_look = now + (h->saver ? SAVER_LOOK_MS : LOOK_MS);
    return memcmp(&was, &h->bar, sizeof was) != 0;
}
/* One alarm for all: the next picture, or the next minute, piece or look at the facts. */
static void sleep_until_next(ink_app *a, home *h, double now) {
    if (h->page == NIGHT || !a->visible) { ink_timer(a, -1); return; }
    double t = h->next_step;
    if (!h->house.until) {
        double clock = facts_clock(&h->facts);
        t = now + 60000 - (double)((long long)clock % 60000) + 5;
        if (h->page == MORE) t = 1e18; /* no clock, no bar, nothing moves there */
        else { if (h->next_piece < t) t = h->next_piece; if (h->next_look < t) t = h->next_look; }
    }
    ink_timer(a, t >= 1e18 ? -1 : t > now ? (int)(t - now) + 1 : 0);
}
static void step(ink_app *a, home *h) {
    box b[24];
    for (int i = 0, n = house_step(&h->house, b); i < n; i++) {
        box c = house_out(&h->house, b[i]);
        h->film = box_join(h->film, c), h->filmed = box_join(h->filmed, c), ink_change(a, c);
    }
}
static void comes(ink_app *a, home *h, int waking) {
    double now = facts_steady(&h->facts);
    h->page = THE_HOUSE, h->active = h->next_step = now;
    int saver = ink_saver(a); /* the battery saver: the house keeps still and the bar is looked at seldom */
    h->saver = saver;
    look_at_clock(h), look_at_facts(h, now), settle(a, h, waking && !saver);
    if (!saver) house_come(&h->house, waking);
    piece_later(h, now), sleep_until_next(a, h, now);
}

/* ---- what Ink says ---- */

static void show(ink_app *a, const char *place, int kind) {
    home *h = a->me;
    (void)place; /* he always comes back to the house, never to "More" */
    int only_look = h->here && kind == WIRE_AGAIN && h->page != NIGHT && a->dark != h->dark;
    h->here = 1, h->dark = a->dark;
    if (only_look) { if (h->page == MORE) settle(a, h, 0); ink_change(a, ink_all(a)); return; } /* he switched the dark look: what moves goes on */
    if (kind != WIRE_NIGHT) { comes(a, h, h->page == NIGHT); return; } /* also when he is there already: from "More" the Home gesture leads to the house */
    h->page = NIGHT, look_at_clock(h), settle(a, h, 0), sleep_until_next(a, h, 0);
}
/* A wrong time is worse than a moment of waiting. */
static int same(ink_app *a) { home *h = a->me; return !look_at_clock(h); }
static void hide(ink_app *a, char place[WIRE_TEXT]) {
    home *h = a->me;
    (void)place;
    ink_timer(a, -1), h->house.until = 0;
    h->here = 0;
    if (h->page == MORE) ink_leaves(a); /* he always comes back to the house */
    if (h->page == NIGHT) h->page = THE_HOUSE; /* he woke it in another app: when he comes here the clock stands */
}
static void timer(ink_app *a) {
    home *h = a->me;
    double now = facts_steady(&h->facts);
    if (h->page == THE_HOUSE && h->house.until) {
        if (now < h->next_step) { sleep_until_next(a, h, now); return; }
        h->next_step = now - h->next_step > HOUSE_MS ? now + HOUSE_MS : h->next_step + HOUSE_MS; /* late: the pace goes on from here */
        step(a, h);
        if (!h->house.until) piece_later(h, now);
    } else if (h->page == THE_HOUSE) {
        int new = look_at_clock(h);
        if (now >= h->next_look) new |= look_at_facts(h, now);
        if (new) settle(a, h, 0);
        if (now >= h->next_piece) {
            piece_later(h, now);
            if (now - h->active <= STILL_MS && !ink_saver(a)) house_piece(&h->house, any(h)), h->next_step = now;
        }
    }
    sleep_until_next(a, h, now);
}
static void draw(ink_app *a, paper *p, box b) {
    home *h = a->me;
    uint8_t turn = h->dark && h->page != NIGHT ? 255 : 0; /* the dark look is the drawing turned over, as today. The house at night is dark by itself */
    for (int y = b.y; y < b.y + b.h; y++) {
        uint8_t *to = p->px + (long)y * p->stride + b.x;
        const uint8_t *from = h->house.out + y * HOUSE_W + b.x;
        if (!turn) memcpy(to, from, (size_t)b.w);
        else for (int x = 0; x < b.w; x++) to[x] = from[x] ^ 255;
    }
    if (h->house.until && !box_empty(h->film)) ink_look(a, INK_FILM, h->film);
    else if (!box_empty(h->filmed)) ink_look(a, INK_TEXT, h->filmed), h->filmed = (box){0, 0, 0, 0}; /* all of it rests again */
    h->film = (box){0, 0, 0, 0};
}
static box thing(ink_app *a, int x, int y, int row) {
    home *h = a->me;
    int i;
    (void)row;
    if (h->page == MORE) return more_box(&h->more, more_hit(&h->more, x, y));
    return h->page == THE_HOUSE && (i = house_room(x, y)) >= 0 ? house_lamp(i) : (box){0, 0, 0, 0};
}
static int back(ink_app *a) { /* from "More" to the house. The house itself is where everything begins */
    home *h = a->me;
    if (h->page != MORE) return 1;
    comes(a, h, 0);
    return 1;
}
static void tapped(ink_app *a, int x, int y, int row) {
    static const char *const app[HOUSE_MORE] = {"web", "sonnet", "books", "notes", "terminal", "files", "settings"}; /* as house_rooms */
    home *h = a->me;
    double now = facts_steady(&h->facts);
    (void)row, h->active = now;
    if (h->page == MORE) {
        int i = more_hit(&h->more, x, y);
        if (i == MORE_BACK) back(a);
        else if (i >= 0) ink_open_app(a, more_rows[i].app);
        return;
    }
    int i = h->page == THE_HOUSE ? house_room(x, y) : -1;
    if (i >= 0 && i < HOUSE_MORE) ink_open_app(a, app[i]);
    if (i < 0 && h->page == THE_HOUSE && y >= HOUSE_BAR && y < house_rooms[0].y) ink_open_app(a, "clock"); /* the clock and the sky around it: nothing else lives there */
    if (i != HOUSE_MORE) return;
    h->page = MORE, more_find(&h->more, h->list), settle(a, h, 0), sleep_until_next(a, h, now);
}
static void held(ink_app *a, int x, int y, int row) {
    home *h = a->me;
    double now = facts_steady(&h->facts);
    (void)row, h->active = now;
    if (h->page != THE_HOUSE || house_room(x, y) != HOUSE_SONNET) return;
    if (h->house.until) settle(a, h, 0); /* something else was moving */
    house_wave(&h->house), h->next_step = now, piece_later(h, now), sleep_until_next(a, h, now);
}

static const ink_calls calls = {.show = show, .draw = draw, .thing = thing, .tapped = tapped, .held = held, .back = back, .same = same, .hide = hide, .timer = timer};

static void home_open(home *h, const char *program, const char *root) {
    const char *slash = strrchr(program, '/');
    int n = slash ? (int)(slash - program) + 1 : 0;
    char file[300];
    facts_open(&h->facts, root), h->looked = -1e9;
    snprintf(h->list, sizeof h->list, "%.*sapps.txt", n, program), snprintf(file, sizeof file, "%.*shouse.bin", n, program);
    if (house_open(&h->house, file)) fprintf(stderr, "home: no house in %s: plain rooms\n", file);
    h->any = (unsigned)(long long)facts_clock(&h->facts) | 1;
}
#ifndef HOME_TEST /* the tests bring their own main() */
int main(int argc, char **argv) {
    static ink_app a;
    static home h;
    const char *root = getenv("HOME_ROOT"); /* only in the tests: a folder instead of the Kindle's files */
    home_open(&h, argc ? argv[0] : "", root ? root : "");
    return ink_run(&a, &calls, &h);
}
#endif
