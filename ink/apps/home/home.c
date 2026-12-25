/* home.c: Home of InkOS, the house, and the cellar under it. An app like any other: it paints into its page and says what changed.
 *   house.c   the drawings, the clock, what moves     words.c   bar and date
 *   facts.c   battery, Wi-Fi, computer, the time      pen.h     with what they are drawn
 * Beside the program lie the drawings (home.sh): home.bin, and home-wide.bin for the Kindle on its side. */
#include "app.h"
#include "facts.h"
#include "house.h"
#include "words.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>

enum {
    PIECE_MS = 20000,           /* at rest one piece moves after 20 to 40 s ... */
    STILL_MS = 15 * 60 * 1000,  /* ... until he has not touched it for so long */
    LOOK_MS = 10000,            /* so often it looks at battery, Wi-Fi and computer while he sees it */
    SAVER_LOOK_MS = 60000,      /* the same with the battery saver on */
};
typedef struct {
    house house; facts facts; bar_facts bar;
    int page;                           /* PAGE_DAY: the house; PAGE_CELLAR; PAGE_NIGHT: the picture while the Kindle sleeps */
    char folder[260], opened[300];      /* where the drawings lie; the one that is open */
    int shelves;                        /* for the days of choosing: the other house; a tap on the date changes them */
    int digs;                           /* so often he has poked the digger since Home was started */
    int here, dark, turned, saver;      /* he sees Home; in which look and shape it was painted; the battery saver was on when he came */
    int day, second, ticking;           /* month * 100 + day; the second that stands there, -1: none; a tap on the time lets them run */
    char date[40];
    unsigned any;                       /* the last random number */
    double next_step, next_piece, next_look, active, looked; /* steady clock */
    int pair, up, pulls;                /* house and cellar are one sheet now, and it moves (ink_pair); up: from the cellar into the house; pulls: his finger began it, and Ink has not taken it over yet */
    uint8_t left[HOUSE_DOTS];           /* the page he leaves on that way. The one he goes to is in house.out */
    box small;                          /* where the seconds are */
    box film, filmed;                   /* moved since the last painting; moved since the last picture at rest */
} home;

static unsigned any(home *h) { h->any ^= h->any << 13, h->any ^= h->any >> 17, h->any ^= h->any << 5; return h->any; }
static void piece_later(home *h, double now) { h->next_piece = now + PIECE_MS + any(h) % PIECE_MS; }

/* The drawing for this day and this way to hold the Kindle. */
static void right_drawing(ink_app *a, home *h) {
    char file[300];
    snprintf(file, sizeof file, "%shome%s%s.bin", h->folder, h->shelves ? "-shelves" : "", a->turned ? "-wide" : "");
    if (!strcmp(file, h->opened)) return;
    if (house_open(&h->house, file, ink_all(a).w, ink_all(a).h)) fprintf(stderr, "home: no drawing %s: plain rooms\n", file);
    snprintf(h->opened, sizeof h->opened, "%s", file);
}
/* The small seconds stand still. A tap on the time lets them run while he is there. */
static int ticks(ink_app *a, const home *h, double now) { return h->ticking && h->page == PAGE_DAY && h->house.file && !ink_saver(a) && now - h->active <= STILL_MS; }
static void seconds(ink_app *a, home *h, double now, box over) { /* over: painted anew; what stands there comes back */
    if (h->page != PAGE_DAY || !h->house.file) return;
    int second = ticks(a, h, now) || h->second < 0 ? (int)((long long)(facts_clock(&h->facts) / 1e3) % 60) : h->second;
    if (second != h->second || !box_empty(box_cut(over, h->small))) h->small = words_seconds(&h->house, second), h->second = second, ink_change(a, house_out(&h->house, h->small));
}
static void words(home *h) {
    house *o = &h->house;
    if (!o->file) words_rooms(o, o->page);
    if (h->page != PAGE_CELLAR && o->file) words_date(o, o->page, h->date, h->page == PAGE_NIGHT);
    if (h->page != PAGE_NIGHT) words_bar(o->page, o->w, &h->bar); /* asleep it would go stale */
}
/* The page as it is at rest now. waking: the clock still lies in pieces. The answer: what differs from before. */
static box rests(ink_app *a, home *h, int waking) {
    house_draw(&h->house, h->page, waking ? CLOCK_PIECES : CLOCK_STANDS), words(h), h->second = -1;
    return house_out(&h->house, ink_all(a));
}
static void settle(ink_app *a, home *h, int waking) {
    ink_change(a, rests(a, h, waking));
    if (!waking) seconds(a, h, facts_steady(&h->facts), (box){0, 0, 0, 0});
}
/* 1: the minute is another one; 2: the day, too. */
static int look_at_clock(home *h) {
    int hour, minute, second;
    char was[40];
    memcpy(was, h->date, sizeof was);
    facts_time(facts_clock(&h->facts), &hour, &minute, &h->day, &second, h->date);
    return house_time(&h->house, hour, minute) | (strcmp(was, h->date) ? 2 : 0);
}
static int look_at_facts(home *h, double now) {
    bar_facts was = h->bar;
    if (now - h->looked < 1000) return 0;
    facts_read(&h->facts, &h->bar), h->looked = now, h->next_look = now + (h->saver ? SAVER_LOOK_MS : LOOK_MS);
    return memcmp(&was, &h->bar, sizeof was) != 0;
}
/* One alarm for all: the next picture, or the next minute, piece or look at the facts. */
static void sleep_until_next(ink_app *a, home *h, double now) {
    if (h->page == PAGE_NIGHT || !a->visible) { ink_timer(a, -1); return; }
    double t = h->next_step;
    if (h->pair) { ink_timer(a, -1); return; } /* `moved` comes */
    if (!h->house.until) {
        double clock = facts_clock(&h->facts);
        t = now + 60000 - (double)((long long)clock % 60000) + 5;
        if (h->page == PAGE_CELLAR) t = 1e18; /* no clock there. The bar is looked at */
        else if (h->next_piece < t) t = h->next_piece;
        if (h->next_look < t) t = h->next_look;
        if (ticks(a, h, now) && now + 1000 - (double)((long long)clock % 1000) + 5 < t) t = now + 1000 - (double)((long long)clock % 1000) + 5;
    }
    ink_timer(a, t >= 1e18 ? -1 : t > now ? (int)(t - now) + 1 : 0);
}
static void step(ink_app *a, home *h) {
    box b[24], all = {0, 0, 0, 0};
    int n = house_step(&h->house, b), middle, foot;
    house_date(&h->house, &middle, &foot);
    for (int i = 0; i < n; i++) if (h->page == PAGE_DAY && !box_empty(box_cut(b[i], (box){middle - 280, foot - 50, 560, 80}))) { words_date(&h->house, h->house.page, h->date, 0); break; } /* something went past it */
    for (int i = 0; i < n; i++) {
        box c = house_out(&h->house, b[i]);
        h->film = box_join(h->film, c), h->filmed = box_join(h->filmed, c), ink_change(a, c);
        if (!box_empty(box_cut(b[i], h->small))) all = h->small;
    }
    if (h->second >= 0 || !h->house.until) seconds(a, h, facts_steady(&h->facts), all);
}
/* The way into the cellar and out of it: house and cellar are one long sheet, and he sees the ground go by. Ink moves it as every paper, also under his finger. */
static int no_way(ink_app *a, const home *h) { return !h->house.file || ink_saver(a); }
static void way(ink_app *a, home *h, int up, int pulls) {
    memcpy(h->left, h->house.out, sizeof h->left);
    h->house.until = 0, h->film = h->filmed = (box){0, 0, 0, 0};
    h->page = up ? PAGE_DAY : PAGE_CELLAR, h->pair = 1, h->up = up, h->pulls = pulls;
    if (up) look_at_clock(h), right_drawing(a, h);
    rests(a, h, 0);
    if (up) words_seconds(&h->house, (int)((long long)(facts_clock(&h->facts) / 1e3) % 60)), house_out(&h->house, ink_all(a));
    ink_pair(a, HOUSE_BAR, up ? ink_pair_far(a, HOUSE_BAR) : 0);
    if (!pulls) ink_pair_go(a, up ? 0 : ink_pair_far(a, HOUSE_BAR));
    sleep_until_next(a, h, 0);
}
static void way_ends(ink_app *a, home *h) { if (h->pair) h->pair = h->pulls = 0, ink_pair_ends(a), settle(a, h, 0); }
static void strip(ink_app *a, paper *p, int from, int to) {
    home *h = a->me;
    const int half = ink_pair_far(a, HOUSE_BAR), w = h->house.w;
    const uint8_t *house_now = h->up ? h->house.out : h->left, *cellar_now = h->up ? h->left : h->house.out, turn = h->dark ? 255 : 0;
    for (int row = from; row < to && row < 2 * half; row++) {
        const uint8_t *dots = (row < half ? house_now : cellar_now) + (long)(row % half + HOUSE_BAR) * w;
        uint8_t *out = p->px + (long)(row - from) * p->stride;
        for (int x = 0; x < w; x++) out[x] = dots[x] ^ turn;
    }
}
static void comes(ink_app *a, home *h, int waking) {
    double now = facts_steady(&h->facts);
    if (h->pair && h->page == PAGE_DAY) return; /* on the way there */
    if (h->pair) { h->page = PAGE_DAY, h->pulls = 0, ink_pair_go(a, h->up ? ink_pair_far(a, HOUSE_BAR) : 0); return; }
    if (h->page == PAGE_CELLAR && h->here && !no_way(a, h)) { way(a, h, 1, 0); return; }
    h->page = PAGE_DAY, h->ticking = 0, h->active = h->next_step = now;
    int saver = ink_saver(a); /* the battery saver: the house keeps still and the bar is looked at seldom */
    h->saver = saver;
    look_at_clock(h), right_drawing(a, h), look_at_facts(h, now), settle(a, h, waking && !saver);
    if (!saver) house_come(&h->house, waking);
    piece_later(h, now), sleep_until_next(a, h, now);
}

/* ---- what Ink says ---- */

static void show(ink_app *a, const char *place, int kind) {
    home *h = a->me;
    (void)place; /* he always comes back to the house, never to the cellar */
    ink_can_turn(a, 1);
    int stays = h->here && kind == WIRE_AGAIN && h->page != PAGE_NIGHT, look = stays && a->dark != h->dark, turn = stays && a->turned != h->turned;
    h->here = 1, h->dark = a->dark, h->turned = a->turned;
    if (turn) { h->pair = 0, ink_pair_ends(a), h->active = facts_steady(&h->facts), right_drawing(a, h), settle(a, h, 0), ink_change(a, ink_all(a)), sleep_until_next(a, h, h->active); return; }
    if (look) { ink_change(a, ink_all(a)); return; } /* he switched the dark look: what moves goes on */
    if (kind != WIRE_NIGHT) { comes(a, h, h->page == PAGE_NIGHT); return; } /* also when he is there already: from the cellar the Home gesture leads to the house */
    way_ends(a, h), h->page = PAGE_NIGHT, look_at_clock(h), right_drawing(a, h), settle(a, h, 0), sleep_until_next(a, h, 0);
}
/* A wrong time is worse than a moment of waiting. */
static int same(ink_app *a) { home *h = a->me; return !look_at_clock(h); }
static void hide(ink_app *a, char place[WIRE_TEXT]) {
    home *h = a->me;
    (void)place;
    way_ends(a, h), ink_timer(a, -1), h->house.until = 0;
    h->here = 0;
    if (h->page == PAGE_CELLAR) h->page = PAGE_DAY, ink_leaves(a); /* he always comes back to the house */
    if (h->page == PAGE_NIGHT) h->page = PAGE_DAY; /* he woke it in another app: when he comes here the clock stands */
}
static void timer(ink_app *a) {
    home *h = a->me;
    double now = facts_steady(&h->facts);
    if (h->pair) return;
    if (h->page != PAGE_NIGHT && h->house.until) {
        if (now < h->next_step) { sleep_until_next(a, h, now); return; }
        h->next_step = now - h->next_step > HOUSE_MS ? now + HOUSE_MS : h->next_step + HOUSE_MS; /* late: the pace goes on from here */
        step(a, h);
        if (!h->house.until) piece_later(h, now);
    } else if (h->page != PAGE_NIGHT) {
        int quiet = now - h->active > STILL_MS || ink_saver(a), new = h->page == PAGE_DAY ? look_at_clock(h) : 0;
        if (new == 1 && !quiet) house_minute(&h->house, any(h)), h->second = -1, h->next_step = now, piece_later(h, now); /* the new minute is put up before his eyes */
        else if (new) right_drawing(a, h), settle(a, h, 0);
        if (now >= h->next_look && look_at_facts(h, now)) words_bar(h->house.page, h->house.w, &h->bar), ink_change(a, house_out(&h->house, (box){0, 0, h->house.w, HOUSE_BAR}));
        if (!h->house.until) seconds(a, h, now, (box){0, 0, 0, 0});
        if (h->page == PAGE_DAY && now >= h->next_piece) {
            piece_later(h, now);
            if (!quiet && !h->house.until) house_piece(&h->house, any(h)), h->next_step = now;
        }
    }
    sleep_until_next(a, h, now);
}
static void draw(ink_app *a, paper *p, box b) {
    home *h = a->me;
    uint8_t turn = h->dark && h->page != PAGE_NIGHT ? 255 : 0; /* the dark look is the drawing turned over, as today. The house at night is dark by itself */
    for (int y = b.y; y < b.y + b.h; y++) {
        uint8_t *to = p->px + (long)y * p->stride + b.x;
        const uint8_t *from = h->house.out + (long)y * h->house.w + b.x;
        if (!turn) memcpy(to, from, (size_t)b.w);
        else for (int x = 0; x < b.w; x++) to[x] = from[x] ^ 255;
    }
    if (h->house.until && !box_empty(h->film)) ink_look(a, INK_FILM, h->film);
    else if (!box_empty(h->filmed)) ink_look(a, INK_TEXT, h->filmed), h->filmed = (box){0, 0, 0, 0}; /* all of it rests again */
    h->film = (box){0, 0, 0, 0};
}
static box thing(ink_app *a, int x, int y, int row) {
    home *h = a->me;
    int i = house_hit(&h->house, x, y);
    (void)row;
    return h->page != PAGE_NIGHT && i >= 0 && !h->pair ? house_lamp(&h->house, i) : (box){0, 0, 0, 0};
}
static void cellar(ink_app *a, home *h) {
    if (no_way(a, h)) h->page = PAGE_CELLAR, settle(a, h, 0), sleep_until_next(a, h, facts_steady(&h->facts));
    else way(a, h, 0, 0);
}
/* The sheet rests: at one of its two pages, or somewhere else because he has left (then `hide` comes). */
static void moved(ink_app *a, int place) {
    home *h = a->me;
    const int far = ink_pair_far(a, HOUSE_BAR);
    if (!h->pair || h->pulls || (place && place != far)) return;
    const int new = !place && h->up;
    h->page = place ? PAGE_CELLAR : PAGE_DAY, way_ends(a, h), h->next_step = facts_steady(&h->facts);
    if (new) house_come(&h->house, 0), piece_later(h, h->next_step);
    sleep_until_next(a, h, h->next_step);
}
static int back(ink_app *a) { /* out of the cellar. The house itself is where everything begins */
    home *h = a->me;
    if (h->page == PAGE_CELLAR) comes(a, h, 0);
    return 1;
}
/* He digs, and now and then something comes to light. */
static void dig(ink_app *a, home *h, double now) {
    static const int comes_up[FINDS] = {3, 7, 12, 20};
    if (h->house.until) return;
    h->digs++;
    for (int i = 0; i < FINDS; i++) if (h->digs == comes_up[i]) h->house.found = i + 1, settle(a, h, 0);
    house_play(&h->house, HS_DIG), h->next_step = now, sleep_until_next(a, h, now);
}
static void tapped(ink_app *a, int x, int y, int row) {
    static const char *const app[ROOMS] = {"web", "sonnet", "books", "notes", "terminal", "files", "settings", [SKETCH] = "sketch", [CLOCK] = "clock", [VIDEO] = "video", [ILLUSIONS] = "illusions"};
    home *h = a->me;
    double now = facts_steady(&h->facts);
    int i = h->page == PAGE_NIGHT ? -1 : house_hit(&h->house, x, y);
    (void)row, h->active = now, way_ends(a, h);
    if (i < 0 || y < HOUSE_BAR) return;
    if (app[i]) ink_open_app(a, app[i]);
    else if (i == DATE) { h->shelves = !h->shelves, comes(a, h, 0); char f[300]; snprintf(f, sizeof f, "%sshelves", h->folder); if (h->shelves) { int fd = open(f, O_CREAT | O_WRONLY | O_CLOEXEC, 0644); if (fd >= 0) close(fd); } else unlink(f); }
    else if (i == SIGN) cellar(a, h);
    else if (i == SKY) h->ticking = !h->ticking, seconds(a, h, now, (box){0, 0, 0, 0}), sleep_until_next(a, h, now);
    else if (i == LADDER) back(a);
    else if (i == DIGGER) dig(a, h, now);
}
/* His finger rests on something: whoever lives there answers. On the first digit it is the sleeper, on the others the clock falls down and is built again, on the date all of them move. */
static void held(ink_app *a, int x, int y, int row) {
    static const signed char answer[ROOMS] = {[WEB] = HS_GLOBE, [SONNET] = HS_WAVE, [BOOKS] = HS_READER, [NOTES] = HS_PENCIL, [TERMINAL] = HS_SCREEN, [FILES] = HS_DRAWER, [SETTINGS] = HS_GEARS, [SIGN] = HS_RUNNER, [SKY] = HS_BUILD};
    home *h = a->me;
    double now = facts_steady(&h->facts);
    int i = house_hit(&h->house, x, y);
    (void)row, h->active = now, way_ends(a, h);
    if (h->page != PAGE_DAY || i < 0 || i > DATE || y < HOUSE_BAR || !h->house.file) return;
    box sky = house_room(&h->house, SKY);
    int what = i == SKY && x < sky.x + sky.w / 4 ? HS_SLEEPER : answer[i];
    if (h->house.until || what == HS_BUILD) settle(a, h, what == HS_BUILD); /* something else was moving */
    if (i == DATE) house_come(&h->house, 0); else house_play(&h->house, what);
    h->next_step = now, piece_later(h, now), sleep_until_next(a, h, now);
}
/* He pulls the page up: under the house is the cellar. And down again. */
static void other(ink_app *a, const wire *m) {
    home *h = a->me;
    const int up = h->page == PAGE_CELLAR, along = (up ? m->at.h : -m->at.h) > 0 && abs(m->at.h) > abs(m->at.w), far = ink_pair_far(a, HOUSE_BAR), from = h->up ? far : 0;
    if (m->kind == WIRE_CANCEL && h->pulls) { h->pulls = 0; if (m->more != -1) ink_pair_go(a, from); return; } /* -1: Ink moves the sheet with his finger now */
    if (m->kind == WIRE_DRAG_END && h->pulls) { h->pulls = 0, ink_pair_go(a, abs(m->at.h) >= 80 ? far - from : from); return; } /* a flick, over before the sheet was there */
    if (h->pair || h->page == PAGE_NIGHT || !along) return;
    h->active = facts_steady(&h->facts);
    if (m->kind == WIRE_DRAG_BEGIN && !no_way(a, h)) way(a, h, up, 1);
    else if (m->kind == WIRE_DRAG_END && no_way(a, h) && abs(m->at.h) >= 80) { if (up) back(a); else cellar(a, h); }
}

static const ink_calls calls = {.show = show, .draw = draw, .strip = strip, .moved = moved, .thing = thing, .tapped = tapped, .held = held, .other = other, .back = back, .same = same, .hide = hide, .timer = timer};

static void home_open(home *h, const char *program, const char *root) {
    const char *slash = strrchr(program, '/');
    snprintf(h->folder, sizeof h->folder, "%.*s", slash ? (int)(slash - program) + 1 : 0, program);
    facts_open(&h->facts, root), h->looked = -1e9;
    char f[300]; snprintf(f, sizeof f, "%sshelves", h->folder), h->shelves = !access(f, F_OK);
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
