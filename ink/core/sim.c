/* sim.c: Ink without a Kindle, and without a window: the screen is memory, the fingers are lines on stdin. The apps are real programs.
 *   sim FOLDER [again]     FOLDER holds apps.txt and places/, and the socket and ink.log are made there
 *   down X Y, move X Y, up     one finger (a fourth word: its slot)          power      the power button
 *   at MS                      when the next finger line really happened, by the sender's clock: so a busy computer changes no gesture
 *   text WORDS                 as if the keyboard had typed them             memory KB  so much is free from now on
 *   end                        (or the end of stdin) Ink ends with 0
 *   glass FILE, page FILE      what the display was given, and what Ink wants to be there, as PGM pictures
 *   state                      one line about everything          film       one line about the film that plays
 *   open NAME                  starts this app, or goes to it
 *   sent                       every refresh since the last time it was asked (mode:x,y,w,h), and how many dots are not finished now */
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include "ink.h"
#include "panel.h"

typedef struct {
    ink *ink;
    uint8_t glass[WIRE_H][WIRE_W];
    char line[4096]; int n, over;
    int x[16], y[16], shows, flashes, sleeps, gone, taps;
    long memory; unsigned marker; double at, behind;
    struct { int mode; box b; } sent[400]; int sends;
} sim;

static double now(void *me) { (void)me; struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static void row(void *me, int x, int y, int w, const uint8_t *codes) { memcpy(&((sim *)me)->glass[y][x], codes, (size_t)w); }
static unsigned send(void *me, box b, int mode, int full, int told) {
    sim *s = me;
    (void)told;
    if (s->sends < 400) s->sent[s->sends].mode = mode, s->sent[s->sends++].b = b;
    if (s->gone) abort(); /* Ink draws while an old app has the screen */
    s->shows++, s->flashes += full && mode == 2 && b.w == WIRE_W && b.h == WIRE_H;
    return ++s->marker;
}
static void taken(void *me, unsigned marker) { (void)me, (void)marker; }
static const uint8_t *lies(void *me, int y) { return ((sim *)me)->glass[y]; }
static int take(void *me, glass_out *out) { ((sim *)me)->gone = 0; *out = (glass_out){me, row, send, taken, now, taken, lies}; return 0; }
static void let_go(void *me) { ((sim *)me)->gone = 1; }
static int waits(void *me, struct pollfd *p, int most) { (void)me; if (most > 0) p[0] = (struct pollfd){0, POLLIN, 0}; return most > 0; }

static void state(sim *s) {
    const ink *k = s->ink;
    int fds = 0;
    struct rusage u;
    for (int i = 0; i < 256; i++) fds += fcntl(i, F_GETFD) >= 0;
    getrusage(RUSAGE_SELF, &u);
    const app *a = k->front >= 0 ? &k->apps[k->front] : 0;
    int cells = 0; /* that the fast mode has drawn and nothing has finished yet */
    for (int r = 0; r < GLASS_ROWS; r++) for (int c = 0; c < GLASS_COLS; c++) cells += k->glass.open[r][c] > 0;
    printf("cells=%d ", cells);
    printf("turns=%ld front=%s whole=%d due=%d cards=%d sheet=%d turned=%d top=%d rests=%d shows=%d flashes=%d sleeps=%d fds=%d cpu=%ld old=%d places=%d open=", k->turns, a ? a->name : "-", !k->went, k->due != 0, k->cards, k->sheet != 0, k->turned, a ? a->paper.top : 0,
           a ? roll_rests(&a->paper) : 1, s->shows, s->flashes, s->sleeps, fds, (long)(u.ru_utime.tv_sec * 1000 + u.ru_utime.tv_usec / 1000 + u.ru_stime.tv_sec * 1000 + u.ru_stime.tv_usec / 1000), k->old != 0, a ? a->told : 0);
    for (int i = 0; i < k->many; i++) printf("%s%s%s", i ? "," : "", k->apps[k->order[i]].name, k->apps[k->order[i]].state == KEPT ? "*" : "");
    puts("");
}
static int picture(const paper *p, const char *path) {
    FILE *f = fopen(path, "w");
    if (f) fprintf(f, "P5 %d %d 255\n", p->w, p->h);
    for (int y = 0; f && y < p->h; y++) fwrite(p->px + (long)y * p->stride, 1, (size_t)p->w, f);
    if (f) fclose(f);
    return f != 0;
}
static void dump(paper p, const char *path) { puts(picture(&p, path) ? "dumped" : "no such file"); }
static int next(void *me, event *e) {
    sim *s = me;
    *e = (event){.what = EVENT_NONE};
    while (!s->over) {
        char *end = memchr(s->line, '\n', (size_t)s->n), word[16] = "", rest[256] = "";
        if (!end) {
            struct pollfd p = {0, POLLIN, 0};
            if (poll(&p, 1, 0) <= 0) return 0;
            ssize_t got = read(0, s->line + s->n, sizeof s->line - (size_t)s->n);
            if (got <= 0) { s->over = 1; break; }
            s->n += (int)got;
            continue;
        }
        *end = 0;
        sscanf(s->line, "%15s %255[^\n]", word, rest);
        s->n -= (int)(end + 1 - s->line), memmove(s->line, end + 1, (size_t)s->n);
        int x = 0, y = 0, slot = 0, up = !strcmp(word, "up");
        if (up || !strcmp(word, "down") || !strcmp(word, "move")) {
            sscanf(rest, up ? "%d" : "%d %d %d", up ? &slot : &x, &y, &slot), slot &= 15;
            if (!up) s->x[slot] = x, s->y[slot] = y;
            double ms = s->at + s->behind;
            return e->finger = (touch_raw){s->at && ms < now(0) ? ms : now(0), slot, !up, s->x[slot], s->y[slot]}, e->what = EVENT_FINGER;
        }
        if (!strcmp(word, "at")) { /* the shortest way here is the true one: what comes later than that was held up */
            double behind = now(0) - (s->at = atof(rest));
            if (!s->behind || behind < s->behind) s->behind = behind;
            continue;
        }
        if (!strcmp(word, "power")) return e->what = EVENT_POWER;
        if (!strcmp(word, "text")) return snprintf(e->text, sizeof e->text, "%.63s", rest), e->what = EVENT_TEXT;
        if (!strcmp(word, "open")) { apps_open(s->ink, rest); continue; }
        if (!strcmp(word, "saver")) { power_set(s->ink, WIRE_SAVER, atoi(rest)); continue; } /* 0 off, 1 normal, 2 ultra */
        if (!strcmp(word, "dark")) { ink_dark(s->ink, atoi(rest)); continue; }
        if (!strcmp(word, "rotate")) { ink_rotates(s->ink); continue; }
        if (!strcmp(word, "film")) {
            const film *f = &s->ink->film;
            printf("runs=%d ms=%d shown=%d left=%d store=%d stream=%d wide=%d high=%d fields=%d whole=%d placed=%d covered=%d speed=%d sent=%ld worst=%d turned=%d\n", f->runs, (int)(f->place + (f->runs ? (now(0) - f->since) * f->speed / 100 : 0)), f->total, f->total_left, f->many, f->stream, f->wide, f->high, f->fields, f->whole, f->placed, f->covered, f->speed, (long)s->shows, (int)f->late, s->ink->turned), fflush(stdout);
            continue;
        }
        if (!strcmp(word, "sent")) {
            long pale = 0;
            for (y = 0; y < WIRE_H; y++) for (x = 0; x < WIRE_W; x++) pale += s->ink->glass.state[y][x] & 1; /* odd: the ink there lacks pushes */
            printf("pale=%ld sent=", pale);
            for (int i = 0; i < s->sends; i++) printf("%s%d:%d,%d,%d,%d", i ? " " : "", s->sent[i].mode, s->sent[i].b.x, s->sent[i].b.y, s->sent[i].b.w, s->sent[i].b.h);
            s->sends = 0, puts(""), fflush(stdout);
            continue;
        }
        if (!strcmp(word, "memory")) s->memory = atol(rest), s->ink->memory_at = 0;
        else if (!strcmp(word, "glass")) dump((paper){s->glass[0], WIRE_W, WIRE_H, WIRE_W, {0, 0, 0, 0}}, rest);
        else if (!strcmp(word, "page")) { /* put together anew: an app's page must be whole at any moment */
            if (!s->ink->due && !s->ink->old) view_show(s->ink, WHOLE, VIEW_RESTS);
            dump(ink_paper(s->ink, s->ink->screen), rest);
        }
        else if (!strcmp(word, "state")) {
            state(s), fflush(stdout);
            if (!memchr(s->line, '\n', (size_t)s->n)) return e->what = EVENT_NONE; /* a test that asks and asks must not keep Ink from its work */
            continue;
        }
        else if (!strcmp(word, "end")) break;
        else printf("? %s\n", word);
        fflush(stdout);
    }
    return e->what = EVENT_OVER;
}
static long room(void *me) { return ((sim *)me)->memory; }
static int degrees(void *me) { (void)me; return 24; }
static int awake(void *me) { (void)me; return 1; }
static void sleeps(void *me) { ((sim *)me)->sleeps++; }
static void shot(void *me, const paper *page) { (void)me; picture(page, "shot.pgm"); }

/* A made-up world for the real Control Panel. A file "panel" in the folder plugs it in, instead of the sheet for the tests. A file "trial": it cannot restart. */
typedef struct { int level, wifi; } world;
/* The files "dbm" (a number) and "link" in the folder tell the signal and whether the computer is there: the tests write them. */
static void facts(void *me, panel_facts *f) {
    world *w = me;
    FILE *in = fopen("dbm", "r");
    *f = (panel_facts){"9:41 AM", "Tue 22 Dec", "", 91, 0, w->wifi, 0, !access("link", F_OK)};
    if (in) { if (fscanf(in, "%d", &f->dbm) != 1) f->dbm = 0; fclose(in); }
    if (w->wifi) strcpy(f->net, "Attic 5G");
}
static int light(void *me, int level) { world *w = me; return level < 0 ? w->level : (w->level = level); }
static void wifi(void *me, int on) { ((world *)me)->wifi = on; }
/* A sheet for the tests, half a screen high: a tap makes it darker, one at its left edge restarts the Kindle. */
static box sheet_open(void *me, double t, int turn) { (void)me, (void)t, (void)turn; return (box){0, 0, WIRE_W, 700}; }
static void sheet_draw(void *me, paper *p, box part) { kit_fill(p, part, (uint8_t)(200 - *(int *)me)); }
static int sheet_touch(void *me, const gesture *g, box *changed) { *(int *)me += 50, *changed = (box){0, 0, WIRE_W, 700}; return g->what != TAP ? SHEET_STAYS : g->x < 100 ? SHEET_RESTART : SHEET_STAYS; }

int main(int argc, char **argv) {
    static sim s;
    static ink all;
    if (argc < 2 || chdir(argv[1])) { fprintf(stderr, "usage: sim FOLDER [again]\n"); return 2; }
    mkdir("places", 0700);
    kit_open(getenv("INK_FONTS") ? getenv("INK_FONTS") : "");
    s.ink = &all, s.memory = 1 << 20;
    settings set = {.socket = "socket", .apps = "apps.txt", .places = "places", .words = getenv("INK_WORDS"), .home = "home", .ring_file = "ring", .power_file = "power", .hw = power_world_pretend("."), .again = argc > 2, .sheets = {{.me = &s.taps, .opens = PANEL, .open = sheet_open, .draw = sheet_draw, .touch = sheet_touch}}, .log = fopen("ink.log", "a")};
    static world w = {8, 1};
    static panel control = {.w = {&w, facts, light, wifi, 0}};
    control.w.no_power = set.no_power = !access("trial", F_OK);
    if (!access("panel", F_OK)) set.sheets[0] = panel_sheet(&control);
    char socket[108];
    if (!getcwd(socket, sizeof socket - 8)) return 2;
    static char clip[120];
    snprintf(clip, sizeof clip, "%s/clip", socket), set.clip = clip;
    if (getenv("INK_LINE_PORT")) mkdir("line", 0700), mkdir("files", 0700), set.line = "line", set.files = "files", set.port = atoi(getenv("INK_LINE_PORT"));
    if (getenv("INK_NEAR")) set.near[0] = getenv("INK_NEAR"), set.near[1] = set.near[0], set.near[2] = ".";
    set.socket = strcat(socket, "/socket");
    fcntl(fileno(set.log), F_SETFD, FD_CLOEXEC), setvbuf(set.log, 0, _IOLBF, 0);
    host h = {&s, take, let_go, waits, next, now, room, degrees, awake, sleeps, shot};
    if (ink_open(&all, &h, &set)) { fprintf(stderr, "sim: no socket in %s\n", argv[1]); return 1; }
    int code;
    while ((code = ink_turn(&all)) < 0) {}
    ink_close(&all);
    return code;
}
