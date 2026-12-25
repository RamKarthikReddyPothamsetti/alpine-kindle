/* home.c: Home of InkOS, the house, which is longer than the screen. An app like any other: it paints into its page and says what changed.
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
    NEW_MS = 700,               /* he has scrolled down: a room there that has not moved yet does so once, one after the other */
    PIECE_MS = 20000,           /* at rest one piece moves after 20 to 40 s ... */
    STILL_MS = 15 * 60 * 1000,  /* ... until he has not touched it for so long */
    AGAIN_MS = 1200,            /* so long after he came it looks once more: the app he left has written down by then that he was there */
    LOOK_MS = 10000,            /* so often it looks at battery, Wi-Fi and computer while he sees it */
    SAVER_LOOK_MS = 60000,      /* the same with the battery saver on */
};
typedef struct {
    house house; facts facts; bar_facts bar;
    int page;                           /* PAGE_DAY: the house, a paper that scrolls under the bar; PAGE_NIGHT: the picture while the Kindle sleeps */
    int laid;                           /* the paper is there */
    char folder[260], opened[300];      /* where the drawings lie; the one that is open */
    int digs;                           /* so often he has poked the digger since Home was started */
    int here, dark, turned, saver;      /* he sees Home; in which look and shape it was painted; the battery saver was on when he came */
    int hour, minute;                   /* what the alarm clock in its room shows */
    int day, second, ticking;           /* month * 100 + day; the second that stands there, -1: none; a tap on the time lets them run */
    char date[40];
    unsigned any;                       /* the last random number */
    double next_step, next_piece, next_look, active, looked; /* steady clock */
    box small;                          /* where the seconds are */
    box film, filmed;                   /* what moves now; what has moved since all was at rest. All boxes here count from the top of the house */
} home;

static unsigned any(home *h) { h->any ^= h->any << 13, h->any ^= h->any >> 17, h->any ^= h->any << 5; return h->any; }
static void piece_later(home *h, double now) { h->next_piece = now + PIECE_MS + any(h) % PIECE_MS; }
/* The rooms further down are not in what moves when he comes: they do so when he gets there. */
static void piece_soon(const ink_app *a, home *h, double now) { if (h->page == PAGE_DAY && !ink_saver(a) && now + NEW_MS < h->next_piece && house_new(&h->house, a->place + HOUSE_BAR, a->place + h->house.screen)) h->next_piece = now + NEW_MS; }

/* This part of the house, or of the night, looks different now. */
static void changed(ink_app *a, const home *h, box b) {
    if (box_empty(b)) return;
    if (h->page == PAGE_NIGHT || b.y < HOUSE_BAR) ink_change(a, h->page == PAGE_NIGHT ? b : box_cut(b, (box){0, 0, h->house.w, HOUSE_BAR}));
    if (h->page == PAGE_DAY && b.y + b.h > HOUSE_BAR) ink_rows(a, b.y > HOUSE_BAR ? b.y - HOUSE_BAR : 0, b.y + b.h - HOUSE_BAR);
}
static int seen(const ink_app *a, const home *h, box b) { return b.y + b.h > a->place + HOUSE_BAR && b.y < a->place + h->house.screen; }

/* The drawing for this way to hold the Kindle. */
static void right_drawing(ink_app *a, home *h) {
    char file[300];
    snprintf(file, sizeof file, "%shome%s.bin", h->folder, a->turned ? "-wide" : "");
    if (!strcmp(file, h->opened)) return;
    if (house_open(&h->house, file, ink_all(a).w, ink_all(a).h)) fprintf(stderr, "home: no drawing %s: plain rooms\n", file);
    snprintf(h->opened, sizeof h->opened, "%s", file);
}
/* The small seconds stand still. A tap on the time lets them run while he is there. */
static int ticks(ink_app *a, const home *h, double now) { return h->ticking && h->page == PAGE_DAY && (box_empty(h->small) || seen(a, h, h->small)) && h->house.file && !ink_saver(a) && now - h->active <= STILL_MS; }
static void seconds(ink_app *a, home *h, double now, box over) { /* over: painted anew; what stands there comes back */
    if (h->page != PAGE_DAY || !h->house.file) return;
    int second = ticks(a, h, now) || h->second < 0 ? (int)((long long)(facts_clock(&h->facts) / 1e3) % 60) : h->second;
    if (second != h->second || !box_empty(box_cut(over, h->small))) h->small = words_seconds(&h->house, second), h->second = second, changed(a, h, house_out(&h->house, h->small));
}
static void words(home *h) {
    house *o = &h->house;
    words_hands(o, h->hour, h->minute);
    if (!o->file) words_rooms(o, o->page); else words_date(o, o->page, h->date, h->page == PAGE_NIGHT);
    if (h->page != PAGE_NIGHT) words_bar(o->page, o->w, &h->bar); /* asleep it would go stale */
}
/* The page as it is at rest now. waking: the clock still lies in pieces. */
static void settle(ink_app *a, home *h, int waking) {
    const box all = ink_all(a);
    if (h->page == PAGE_DAY && !h->laid) h->laid = 1, ink_paper(a, (box){0, HOUSE_BAR, all.w, all.h - HOUSE_BAR}, h->house.h - HOUSE_BAR, a->place);
    if (h->page == PAGE_NIGHT && a->window.h) h->laid = 0, ink_paper(a, (box){0, 0, 0, 0}, 0, 0);
    house_draw(&h->house, h->page, waking ? CLOCK_PIECES : CLOCK_STANDS), words(h), h->second = -1, h->film = h->filmed = (box){0, 0, 0, 0};
    changed(a, h, house_out(&h->house, (box){0, 0, h->house.w, h->page == PAGE_NIGHT ? h->house.screen : h->house.h}));
    if (!waking) seconds(a, h, facts_steady(&h->facts), (box){0, 0, 0, 0});
}
/* 1: the minute is another one; 2: the day, too. */
static int look_at_clock(home *h) {
    int second;
    char was[40];
    memcpy(was, h->date, sizeof was);
    facts_time(facts_clock(&h->facts), &h->hour, &h->minute, &h->day, &second, h->date);
    return house_time(&h->house, h->hour, h->minute) | (strcmp(was, h->date) ? 2 : 0);
}
static int look_at_facts(home *h, double now) {
    bar_facts was = h->bar;
    if (now - h->looked < 1000) return 0;
    facts_read(&h->facts, &h->bar), h->looked = now, h->next_look = now + (h->saver ? SAVER_LOOK_MS : LOOK_MS);
    return memcmp(&was, &h->bar, sizeof was) != 0;
}
/* What the rooms show. A new file is carried in before his eyes, if he can see that; else it lies there. */
static unsigned marks_now(home *h) {
    room_facts r;
    facts_rooms(&h->facts, &r);
    unsigned m = 0;
    if (!h->bar.computer) m |= 1u << MARK_SNAIL;
    if (h->bar.charging) m |= 1u << MARK_BIKE;
    if (r.asks) m |= 1u << MARK_ASKS; else if (r.answer) m |= 1u << MARK_DONE;
    if (r.file) m |= 1u << MARK_PARCEL;
    if (r.sand) m |= 1u << (MARK_SAND + r.sand - 1);
    if (r.notes != 2) m |= 1u << (r.notes == 0 ? MARK_NO_NOTE : r.notes == 1 ? MARK_ONE : MARK_THREE);
    return m;
}
static void look_at_rooms(ink_app *a, home *h, int moves) { /* moves: a new file may be carried in; not while something else moves */
    box b[MARKS];
    unsigned now = marks_now(h);
    if (h->house.until && h->house.brings != 0) return; /* it is on its way */
    if (now >> MARK_PARCEL & 1 && !(h->house.marks >> MARK_PARCEL & 1)) h->house.brings = moves;
    if (!(now >> MARK_PARCEL & 1)) h->house.brings = 0;
    for (int n = house_true(&h->house, now, b), i = 0; i < n; i++) changed(a, h, house_out(&h->house, b[i]));
}
static void hands(ink_app *a, home *h) { box b = words_hands(&h->house, h->hour, h->minute); if (!box_empty(b)) changed(a, h, house_out(&h->house, b)); }
/* One alarm for all: the next picture, or the next minute, piece or look at the facts. */
static void sleep_until_next(ink_app *a, home *h, double now) {
    if (h->page == PAGE_NIGHT || !a->visible) { ink_timer(a, -1); return; }
    double t = h->next_step;
    if (!h->house.until) {
        double clock = facts_clock(&h->facts);
        t = now + 60000 - (double)((long long)clock % 60000) + 5;
        if (h->next_piece < t) t = h->next_piece;
        if (h->next_look < t) t = h->next_look;
        if (ticks(a, h, now) && now + 1000 - (double)((long long)clock % 1000) + 5 < t) t = now + 1000 - (double)((long long)clock % 1000) + 5;
    }
    ink_timer(a, t >= 1e18 ? -1 : t > now ? (int)(t - now) + 1 : 0);
}
static void step(ink_app *a, home *h) {
    box b[24], all = {0, 0, 0, 0}, film = all;
    int n = house_step(&h->house, b);
    for (int i = 0; i < n; i++) if (!box_empty(box_cut(b[i], house_room(&h->house, SKY)))) { words_date(&h->house, h->house.page, h->date, 0); break; } /* the digits are put there with all that is around them: the date lies in it */
    for (int i = 0; i < n; i++) if (!box_empty(box_cut(b[i], house_room(&h->house, CLOCK)))) { words_hands(&h->house, h->hour, h->minute); break; }
    for (int i = 0; i < n; i++) {
        box c = house_out(&h->house, b[i]);
        film = box_join(film, c), changed(a, h, c);
        if (!box_empty(box_cut(b[i], h->small))) all = h->small;
    }
    h->film = film, h->filmed = box_join(h->filmed, film);
    if (!h->house.until) film = h->filmed, h->film = h->filmed = (box){0, 0, 0, 0}, changed(a, h, film); /* all of it rests: once more, as clean as a page */
    if (h->second >= 0 || !h->house.until) seconds(a, h, facts_steady(&h->facts), all);
}
static void comes(ink_app *a, home *h, int waking) {
    double now = facts_steady(&h->facts);
    h->page = PAGE_DAY, h->ticking = 0, h->active = h->next_step = now;
    int saver = ink_saver(a); /* the battery saver: the house keeps still and the bar is looked at seldom */
    h->saver = saver;
    look_at_clock(h), right_drawing(a, h), look_at_facts(h, now), look_at_rooms(a, h, !saver && a->place < h->house.screen / 4), settle(a, h, waking && !saver);
    if (!saver && a->place < h->house.screen / 4) house_come(&h->house, waking); /* further down he does not see it */
    h->next_look = now + AGAIN_MS;
    h->house.told = 0, piece_later(h, now), piece_soon(a, h, now), sleep_until_next(a, h, now);
}

/* ---- what Ink says ---- */

static void show(ink_app *a, const char *place, int kind) {
    home *h = a->me;
    (void)place; /* a->place is the row he left */
    ink_can_turn(a, 1);
    const int stays = h->here && kind == WIRE_AGAIN && h->page == PAGE_DAY, look = stays && a->dark != h->dark, turn = stays && a->turned != h->turned, wakes = h->page == PAGE_NIGHT && kind != WIRE_NIGHT;
    const long was = h->house.h - h->house.screen;
    if (a->turned != h->turned || a->dark != h->dark) h->laid = 0; /* all its rows are new */
    if (a->turned != h->turned || !h->house.w) { /* as far down as before, also when it was turned in another app */
        right_drawing(a, h);
        const long is = h->house.h - h->house.screen, to = was > 0 ? a->place * is / was : a->place;
        a->place = (int)(to < is ? to : is);
    }
    h->here = 1, h->dark = a->dark, h->turned = a->turned;
    if (kind == WIRE_NIGHT || wakes) a->place = 0;
    if (kind == WIRE_NIGHT) { h->page = PAGE_NIGHT, look_at_clock(h), right_drawing(a, h), settle(a, h, 0), sleep_until_next(a, h, 0); return; }
    if (turn) h->active = facts_steady(&h->facts), settle(a, h, 0), ink_change(a, ink_all(a)), sleep_until_next(a, h, h->active);
    else if (look) settle(a, h, 0), ink_change(a, ink_all(a)), sleep_until_next(a, h, facts_steady(&h->facts));
    else if (stays && a->place) ink_glide(a, 0); /* the Home gesture, and he is there already: up to the clock */
    else comes(a, h, wakes);
}
/* A wrong time is worse than a moment of waiting. */
static int same(ink_app *a) {
    home *h = a->me;
    if (look_at_clock(h) && (seen(a, h, house_room(&h->house, SKY)) || seen(a, h, house_room(&h->house, CLOCK)))) return 0;
    look_at_facts(h, facts_steady(&h->facts));
    return marks_now(h) == h->house.marks;
}
static void hide(ink_app *a, char place[WIRE_TEXT]) {
    home *h = a->me;
    (void)place;
    ink_timer(a, -1), h->house.until = 0;
    h->here = 0;
    if (h->page == PAGE_NIGHT) h->page = PAGE_DAY; /* he woke it in another app: when he comes here the clock stands */
}
static void timer(ink_app *a) {
    home *h = a->me;
    double now = facts_steady(&h->facts);
    if (h->page != PAGE_NIGHT && h->house.until) {
        if (now < h->next_step) { sleep_until_next(a, h, now); return; }
        h->next_step = now - h->next_step > HOUSE_MS ? now + HOUSE_MS : h->next_step + HOUSE_MS; /* late: the pace goes on from here */
        step(a, h);
        if (now >= h->next_look && h->house.until) look_at_rooms(a, h, 0), h->next_look = now + AGAIN_MS;
        if (!h->house.until) h->next_look = now, piece_later(h, now), piece_soon(a, h, now);
    } else if (h->page != PAGE_NIGHT) {
        int quiet = now - h->active > STILL_MS || ink_saver(a), new = look_at_clock(h);
        if (new == 1 && !quiet && seen(a, h, house_room(&h->house, SKY))) house_minute(&h->house, any(h)), h->second = -1, h->next_step = now, piece_later(h, now), hands(a, h); /* the new minute is put up before his eyes */
        else if (new) settle(a, h, 0);
        if (now >= h->next_look) {
            h->next_look = now + (h->saver ? SAVER_LOOK_MS : LOOK_MS);
            if (look_at_facts(h, now)) words_bar(h->house.page, h->house.w, &h->bar), changed(a, h, house_out(&h->house, (box){0, 0, h->house.w, HOUSE_BAR}));
            if (!h->house.until) look_at_rooms(a, h, !quiet && seen(a, h, house_room(&h->house, FILES)));
            if (h->house.brings) house_play(&h->house, HS_DRAWER), h->next_step = now, piece_later(h, now);
        }
        if (!h->house.until) seconds(a, h, now, (box){0, 0, 0, 0});
        if (now >= h->next_piece) {
            piece_later(h, now);
            if (!quiet && !h->house.until && house_piece(&h->house, any(h), a->place + HOUSE_BAR, a->place + h->house.screen) >= 0) h->next_step = now;
        }
    }
    sleep_until_next(a, h, now);
}
/* Rows of the house, w dots wide, into the paper from its row y on. The dark look is the drawing turned over; the house at night is dark by itself. */
static void copy(const home *h, paper *p, int y, int row, box b) {
    const uint8_t turn = h->dark && h->page != PAGE_NIGHT ? 255 : 0;
    for (int i = 0; i < b.h; i++) {
        uint8_t *to = p->px + (long)(y + i) * p->stride + b.x;
        const uint8_t *from = h->house.out + (long)(row + i) * h->house.w + b.x;
        if (!turn) memcpy(to, from, (size_t)b.w);
        else for (int x = 0; x < b.w; x++) to[x] = from[x] ^ 255;
    }
}
static void draw(ink_app *a, paper *p, box b) {
    home *h = a->me;
    if (h->page == PAGE_DAY) b = box_cut(b, (box){0, 0, p->w, HOUSE_BAR});
    copy(h, p, b.y, b.y, b);
}
static void strip(ink_app *a, paper *p, int from, int to) {
    home *h = a->me;
    if (to > h->house.h - HOUSE_BAR) to = h->house.h - HOUSE_BAR;
    if (h->page != PAGE_DAY || from >= to) return;
    copy(h, p, 0, from + HOUSE_BAR, (box){0, 0, h->house.w, to - from});
    box film = h->film;
    film.y -= from + HOUSE_BAR, film = box_cut(film, (box){0, 0, p->w, to - from});
    if (!box_empty(film)) ink_look(a, INK_FILM, film);
}
static box thing(ink_app *a, int x, int y, int row) {
    home *h = a->me;
    int i = row >= 0 ? house_hit(&h->house, x, row + HOUSE_BAR) : -1;
    if (h->page != PAGE_DAY || i < 0) return (box){0, 0, 0, 0};
    box b = house_lamp(&h->house, i);
    (void)y, b.y -= HOUSE_BAR;
    return b;
}
static void moved(ink_app *a, int place) { /* he has scrolled */
    home *h = a->me;
    (void)place, h->active = facts_steady(&h->facts), piece_soon(a, h, h->active), sleep_until_next(a, h, h->active);
}
static int back(ink_app *a) { /* the clock is where everything begins */
    if (a->place) ink_glide(a, 0);
    return 1;
}
/* The ball turns, and he dances. */
static void disco(ink_app *a, home *h, double now) {
    if (h->house.until) settle(a, h, 0); /* he was digging */
    house_play(&h->house, HS_DISCO), h->next_step = now, sleep_until_next(a, h, now);
}
/* He digs, and now and then something comes to light. */
static void dig(ink_app *a, home *h, double now) {
    static const int comes_up[FINDS] = {3, 7, 12, 20};
    if (h->house.until && h->house.plan[0].what == HS_DIG) return; /* he is still at it */
    if (h->house.until) settle(a, h, 0); /* a room beside him was moving: that must not swallow the tap */
    h->digs++;
    for (int i = 0; i < FINDS; i++) if (h->digs == comes_up[i]) h->house.found = i + 1, settle(a, h, 0);
    house_play(&h->house, HS_DIG), h->next_step = now, sleep_until_next(a, h, now);
}
static void tapped(ink_app *a, int x, int y, int row) {
    static const char *const app[ROOMS] = {"web", "sonnet", "books", "notes", "terminal", "files", "settings", [DATE] = "clock", [SKETCH] = "sketch", [CLOCK] = "clock", [VIDEO] = "video", [ILLUSIONS] = "illusions"};
    home *h = a->me;
    double now = facts_steady(&h->facts);
    int i = h->page != PAGE_DAY || row < 0 ? -1 : house_hit(&h->house, x, y = row + HOUSE_BAR);
    h->active = now;
    if (i < 0) return;
    if (app[i]) ink_open_app(a, app[i]);
    else if (i == SKY) h->ticking = !h->ticking, seconds(a, h, now, (box){0, 0, 0, 0}), sleep_until_next(a, h, now);
    else if (i == DIGGER && y < house_room(&h->house, DIGGER).y + house_room(&h->house, DIGGER).h * 45 / 100) disco(a, h, now); /* the ball hangs in the upper half */
    else if (i == DIGGER) dig(a, h, now);
}
/* His finger rests on something: whoever lives there answers. On the first digit it is the sleeper, on the others the clock falls down and is built again, on the date all of them move. */
static void held(ink_app *a, int x, int y, int row) {
    static const signed char answer[ROOMS] = {[WEB] = HS_GLOBE, [SONNET] = HS_WAVE, [BOOKS] = HS_READER, [NOTES] = HS_PENCIL, [TERMINAL] = HS_SCREEN, [FILES] = HS_DRAWER, [SETTINGS] = HS_GEARS, [SKETCH] = HS_SKETCH, [CLOCK] = HS_CLOCK, [VIDEO] = HS_VIDEO, [ILLUSIONS] = HS_ILLUSIONS, [SKY] = HS_BUILD};
    home *h = a->me;
    double now = facts_steady(&h->facts);
    int i = h->page != PAGE_DAY || row < 0 ? -1 : house_hit(&h->house, x, y = row + HOUSE_BAR);
    h->active = now;
    if (i < 0 || !h->house.file) return;
    if (i == DIGGER) { disco(a, h, now); return; }
    box sky = house_room(&h->house, SKY);
    int what = i == SKY && x < sky.x + sky.w / 4 ? HS_SLEEPER : answer[i];
    if (h->house.until || what == HS_BUILD) settle(a, h, what == HS_BUILD); /* something else was moving */
    if (i == DATE) house_come(&h->house, 0); else house_play(&h->house, what);
    h->next_step = now, piece_later(h, now), sleep_until_next(a, h, now);
}
static const ink_calls calls = {.show = show, .draw = draw, .strip = strip, .moved = moved, .thing = thing, .tapped = tapped, .held = held, .back = back, .same = same, .hide = hide, .timer = timer};

static void home_open(home *h, const char *program, const char *root) {
    const char *slash = strrchr(program, '/');
    snprintf(h->folder, sizeof h->folder, "%.*s", slash ? (int)(slash - program) + 1 : 0, program);
    facts_open(&h->facts, root), h->looked = -1e9;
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
