/* stand.c: stands in for app.c and for Ink, so that a real app can be turned and looked at without a screen, a socket or a second program. It is linked with the app instead
 * of app/app.c. What it is told comes on stdin, one thing a line; it answers each line with one line:
 *   show [PLACE]  he opens the app        turn 0|1   Rotate            tap X Y, hold X Y   a finger; hold ends with its lifting
 *   swipe X Y FAR a finger that goes so far to the right (or left, -FAR)
 *   runs ROW      the same, but the paper still runs: the app has not heard where it is
 *   type WORDS, key NAME, enter           go ROW     he scrolls there   talk TYPE WORDS     its half on the computer says so (\n: a line end)
 *   ring ID [WHEN]  what the app has told Ink to ring with this number rings now; it was due at WHEN
 *   told          what the app has said to Ink since the last `told`: rings, shares, questions, words to its half, leaving      fails 0|1   nothing can be handed to Ink
 *   asked ID      Ink has the question the app handed over, and this is its number
 *   given PATH    the next `show` finds this file waiting               dark 0|1
 *   hide          he leaves; the answer is what Ink keeps of it: ROW PLACE
 *   page FILE     what he sees now, as a PGM picture                    wait MS             timers and what the app watches go on meanwhile
 *   state         one line about everything; `bad` counts what an app must never do                 end */
#include "app.h"
#include <poll.h>
#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

static struct { char given[1024], opened[256], bad[200], told[1 << 14]; int bads, papers, shown, runs, fails; } s; /* runs: Ink has the paper there already; 0: where the app thinks */
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static void bad(const char *what) { if (!s.bads++) snprintf(s.bad, sizeof s.bad, "%s", what); }
static void told(const char *how, ...) { /* one thing after the other, on one line */
    size_t n = strlen(s.told);
    va_list v;
    va_start(v, how), vsnprintf(s.told + n, sizeof s.told - n, how, v), va_end(v);
    for (char *c = s.told + n; *c; c++) if (*c == '\n') *c = ' ';
}
/* As app.c: in the other shape the paper and what lay over it are forgotten, and so is all that has a place. */
static void shape(ink_app *a) {
    int turned = a->can && a->wish;
    if (turned != a->turned) a->turned = turned, a->window = a->cover = a->pinch = a->film = a->twice[0] = a->twice[1] = (box){0, 0, 0, 0}, a->rows = 0;
}
static int inside(box b, box in) { return b.x >= in.x && b.y >= in.y && b.x + b.w <= in.x + in.w && b.y + b.h <= in.y + in.h; }
static int last(const ink_app *a) { int l = a->rows - a->window.h; return l > 0 ? l : 0; }

/* Everything he sees, painted whole: the page, then the paper in strips, as Ink asks for them, but not where something lies over it. */
static void rows(ink_app *a, paper *to, box at) { /* the rows that show in this box of the page */
    enum { STRIP = 362 };
    for (int y = at.y, h; y < at.y + at.h; y += h) {
        int row = a->place + y - a->window.y;
        h = STRIP - row % STRIP, h = h < at.y + at.h - y ? h : at.y + at.h - y;
        paper p = {to->px + (long)y * to->stride, to->w, h, to->stride, {at.x, 0, at.w, h}};
        kit_ground(&p, p.clip, row);
        if (a->on->strip && row < a->rows) a->on->strip(a, &p, row, row + h);
    }
}
static int page(ink_app *a, const char *path) {
    box all = ink_all(a);
    const int stride = wire_stride(a->turned); /* apps know it, and reckon with it */
    paper p = {malloc((size_t)stride * (size_t)all.h), all.w, all.h, stride, all};
    kit_ground(&p, all, 0);
    if (a->window.h && !inside(a->window, all)) bad("the paper is larger than the page");
    if (a->window.h && a->keys && a->window.y + a->window.h > ink_free(a).h) bad("the paper goes on under the keyboard");
    a->under = 1, rows(a, &p, box_cut(a->cover, a->window)), a->under = 0;
    if (a->on->draw) a->on->draw(a, &p, all);
    box w = a->window, c = box_cut(a->cover, w); /* above, below, left and right of what lies over it */
    if (box_empty(c)) rows(a, &p, w);
    else rows(a, &p, (box){w.x, w.y, w.w, c.y - w.y}), rows(a, &p, (box){w.x, c.y + c.h, w.w, w.y + w.h - c.y - c.h}), rows(a, &p, (box){w.x, c.y, c.x - w.x, c.h}), rows(a, &p, (box){c.x + c.w, c.y, w.x + w.w - c.x - c.w, c.h});
    if (a->keys) kit_fill(&p, (box){0, ink_free(a).h, all.w, all.h}, 170);
    FILE *f = fopen(path, "w");
    if (f) fprintf(f, "P5 %d %d 255\n", all.w, all.h);
    for (int y = 0; f && y < all.h; y++) fwrite(p.px + (long)y * stride, 1, (size_t)all.w, f);
    if (f) fclose(f);
    free(p.px);
    return f != 0;
}

static void touch(ink_app *a, int kind, int x, int y) {
    int over = box_has(a->cover, x, y), row = !over && box_has(a->window, x, y) ? y - a->window.y + a->place : -1, opens;
    box free = {0, 0, 0, 0}, b = a->on->thing ? a->on->thing(a, x, y, row) : free;
    if (!box_empty(b) && row < 0 && !inside(b, ink_all(a))) bad("a thing lies beside the page");
    if (!box_empty(b) && row >= 0 && (b.x < 0 || b.x + b.w > ink_all(a).w)) bad("a thing of the paper lies beside the page");
    opens = a->on->tap_keys ? a->on->tap_keys(a, &free) : 0;
    if (kind == WIRE_TAP && box_empty(b) && a->keys && y < ink_free(a).h - WIRE_KEYS_NEAR && box_has(free, x, y)) { a->on->keys_asked(a, 0); return; }
    if (kind == WIRE_TAP && box_empty(b) && !a->keys && opens && y >= ink_all(a).h - WIRE_KEYS_ZONE) { a->on->keys_asked(a, 1); return; }
    if (kind == WIRE_TAP && a->on->tapped) a->on->tapped(a, x, y, row);
    if (kind == WIRE_HOLD && a->on->held) a->on->held(a, x, y, row);
    if (kind == WIRE_HOLD && a->on->other) a->on->other(a, &(wire){.what = WIRE_TOUCH, .kind = WIRE_DRAG_END, .at = {x, y, 0, 0}, .value = row, .more = 1000});
}
static void said(ink_app *a, char *line) {
    char *rest = strchr(line, ' ');
    int x = 0, y = 0;
    if (rest) *rest++ = 0, sscanf(rest, "%d %d", &x, &y); else rest = line + strlen(line);
    if (!strcmp(line, "show")) shape(a), a->visible = 1, a->on->show ? a->on->show(a, rest, s.shown ? WIRE_AGAIN : WIRE_NEW) : (void)0, s.shown = 1;
    else if (!strcmp(line, "turn")) { int was = a->turned; a->wish = x, shape(a); if (a->turned != was && a->on->show) a->on->show(a, "", WIRE_AGAIN); }
    else if (!strcmp(line, "tap")) touch(a, WIRE_TAP, x, y);
    else if (!strcmp(line, "hold")) touch(a, WIRE_HOLD, x, y);
    else if (!strcmp(line, "swipe")) { /* Ink says WIRE_FORWARD where one goes left from the edge; all others end like this */
        int far = 0; sscanf(rest, "%*d %*d %d", &far);
        if (a->on->other) a->on->other(a, &(wire){.what = WIRE_TOUCH, .kind = far < 0 ? WIRE_FORWARD : WIRE_DRAG_END, .at = {x, y, far, 0}, .value = box_has(a->window, x, y) ? y - a->window.y + a->place : -1});
    }
    else if (!strcmp(line, "back")) { if (!a->on->back || !a->on->back(a)) snprintf(s.opened, sizeof s.opened, "(left)"); }
    else if (!strcmp(line, "type")) a->on->typed(a, TYPED_TEXT, 0, 0, 0, rest);
    else if (!strcmp(line, "key")) a->on->typed(a, TYPED_KEY, 0, 0, 0, rest);
    else if (!strcmp(line, "enter")) a->on->typed(a, TYPED_ENTER, 0, 0, 0, "");
    else if (!strcmp(line, "go")) { /* his finger lands, and moves it */
        if (a->on->thing) a->on->thing(a, a->window.w / 2, a->window.y + a->window.h / 2, a->place + a->window.h / 2);
        a->place = x < 0 ? 0 : x > last(a) ? last(a) : x; if (a->on->moved) a->on->moved(a, a->place);
    }
    else if (!strcmp(line, "ring")) { if (a->on->rang) a->on->rang(a, x, y ? y : (long)time(0), ""); }
    else if (!strcmp(line, "asked")) a->on->asked(a, &(wire){.what = WIRE_ASKED, .kind = WIRE_ASK_NUMBER, .id = x});
    else if (!strcmp(line, "told")) { printf("told:%s\n", s.told), s.told[0] = 0; return; }
    else if (!strcmp(line, "fails")) s.fails = x;
    else if (!strcmp(line, "runs")) s.runs = x;
    else if (!strcmp(line, "given")) snprintf(s.given, sizeof s.given, "%s", rest);
    else if (!strcmp(line, "dark")) kit_use(x ? KIT_DARK : KIT_DAY), a->on->show(a, "", WIRE_AGAIN);
    else if (!strcmp(line, "talk")) {
        char *t = strchr(rest, ' '), *o = t = t ? t + 1 : rest + strlen(rest), *to = o;
        for (; *o; o++) if (o[0] == '\\' && o[1] == 'n') *to++ = '\n', o++; else *to++ = *o;
        *to = 0;
        if (a->on->talked) a->on->talked(a, x, t, (int)(to - t));
    }
    else if (!strcmp(line, "hide")) { char at[WIRE_TEXT] = ""; a->on->hide(a, at), printf("%d %s\n", a->place, at); return; }
    else if (!strcmp(line, "end")) a->over = 1;
    else if (!strcmp(line, "page")) { puts(page(a, rest) ? "ok" : "no such file"); return; }
    else if (!strcmp(line, "state")) {
        if (a->place > last(a)) bad("the place lies behind the end");
        printf("turned=%d w=%d h=%d x=%d y=%d wide=%d high=%d rows=%d place=%d keys=%d cover=%d papers=%d bad=%d opened=%s why=%s\n", a->turned, ink_all(a).w, ink_all(a).h, a->window.x, a->window.y, a->window.w, a->window.h, a->rows, a->place, a->keys,
               !box_empty(a->cover), s.papers, s.bads, s.opened[0] ? s.opened : "-", s.bads ? s.bad : "-");
        return;
    }
    else if (strcmp(line, "wait")) { printf("? %s\n", line); return; }
    puts("ok");
}

int ink_run(ink_app *a, const ink_calls *on, void *me) {
    static char in[1 << 16];
    int n = 0;
    double until = 0; /* `wait`: it is answered then, and no other line is taken before */
    memset(a, 0, sizeof *a);
    a->on = on, a->me = me, a->sock = -1, a->strip_from = -1;
    for (int i = 0; i < 4; i++) a->watch[i] = -1;
    signal(SIGPIPE, SIG_IGN), setvbuf(stdout, 0, _IOLBF, 0);
    kit_open(getenv("INK_FONTS"));
    while (!a->over) {
        char *end = memchr(in, '\n', (size_t)n);
        if (end && now() >= until) {
            if (!until && !strncmp(in, "wait ", 5)) { until = now() + atoi(in + 5); continue; }
            until = 0, *end = 0, said(a, in), n -= (int)(end + 1 - in), memmove(in, end + 1, (size_t)n);
            continue;
        }
        struct pollfd p[5] = {{end ? -1 : 0, POLLIN, 0}};
        for (int i = 0; i < 4; i++) p[i + 1] = (struct pollfd){a->watch[i], POLLIN, 0};
        double t = a->alarm;
        if (end && (!t || until < t)) t = until;
        poll(p, 5, !t ? -1 : t > now() ? (int)(t - now()) + 1 : 0);
        if (a->alarm && now() >= a->alarm) { a->alarm = 0; if (on->timer) on->timer(a); }
        for (int i = 0; i < 4; i++) if (p[i + 1].revents && a->watch[i] == p[i + 1].fd && on->readable) on->readable(a, a->watch[i]);
        if (p[0].revents) { ssize_t got = read(0, in + n, sizeof in - (size_t)n); if (got <= 0) break; n += (int)got; }
    }
    if (on->quit) on->quit(a);
    return 0;
}

void ink_can_turn(ink_app *a, int can) { a->can = !!can, shape(a); }
void ink_can_pinch(ink_app *a, box part) { a->pinch = part; }
void ink_leaves(ink_app *a) { a->leaves = 1; }
void ink_change(ink_app *a, box part) { (void)a, (void)part; }
void ink_paper(ink_app *a, box window, int rows, int place) { /* to stay is Ink's business: at a place that is still there */
    a->window = window, a->rows = rows, s.papers++;
    if (place != INK_STAY || s.runs) a->place = place != INK_STAY ? place : s.runs, s.runs = 0;
    a->place = a->place > last(a) ? last(a) : a->place < 0 ? 0 : a->place;
    if (window.h && window.w != ink_all(a).w) bad("the paper is not as wide as the page");
}
void ink_go(ink_app *a, int place) { a->place = place > last(a) ? last(a) : place < 0 ? 0 : place; }
void ink_over(ink_app *a, box b) { a->cover = b; if (!box_empty(b) && !inside(b, ink_all(a))) bad("what lies over the paper lies beside the page"); }
void ink_grow(ink_app *a, int rows) { a->rows = rows, a->place = a->place > last(a) ? last(a) : a->place; }
void ink_rows(ink_app *a, int from, int to) { (void)a, (void)from, (void)to; }
void ink_part(ink_app *a, int from, int to) { (void)a, (void)from, (void)to; }
void ink_pressed(ink_app *a, box part, int in_rows) { (void)a, (void)part, (void)in_rows; }
void ink_pen(ink_app *a, int on) { a->pen = on; }
void ink_own_edge(ink_app *a, int own) { a->own_edge = own; }
void ink_own_esc(ink_app *a, int own) { a->own_esc = own; }
void ink_look(ink_app *a, int look, box part) { (void)a, (void)look, (void)part; }
void ink_keys(ink_app *a, int kind, const char *before, const char *after) { (void)before, (void)after, a->keys = kind; }
int  ink_copy(ink_app *a, const void *clip, int n) { (void)a, (void)clip, (void)n; return 1; }
int  ink_share(ink_app *a, const void *clip, int n, int more) { (void)a, (void)clip, (void)more, told(" [share %d bytes]", n); return !s.fails; }
void ink_share_file(ink_app *a, const char *path, const char *name, int more) { (void)a, (void)more, told(" [share %s as %s]", path, name); }
void ink_send(ink_app *a, int id, const ink_seen *seen) { (void)a, (void)id, (void)seen; }
int  ink_ask(ink_app *a, const void *clip, int n) { (void)a, (void)clip, (void)n; return 1; }
int  ink_ask_this(ink_app *a, const void *parts, int n) { (void)a, (void)parts, told(" [ask %.*s]", n, (const char *)parts); return !s.fails; }
void ink_ring(ink_app *a, int id, long when, const char *text) { (void)a, told(" [ring %d %ld %s]", id, when, text); }
void ink_set(ink_app *a, int what, int value) { (void)a, (void)what, (void)value; }
int  ink_saver(const ink_app *a) { (void)a; return 0; }
void ink_film(ink_app *a, int id, box part, int fields) { a->film = part, a->film_id = id, a->fields = fields; }
void ink_film_stands(ink_app *a) { (void)a; }
void ink_can_double(ink_app *a, box one, box other) { a->twice[0] = one, a->twice[1] = other; }
void ink_open_app(ink_app *a, const char *name) { (void)a, snprintf(s.opened, sizeof s.opened, "%s", name); }
int  ink_open_file(ink_app *a, const char *name, const char *path) { (void)path; return ink_open_app(a, name), 1; }
int  ink_file_given(ink_app *a, char *path, int room) { (void)a; int n = snprintf(path, (size_t)room, "%s", s.given); s.given[0] = 0; return n > 0 && n < room; }
void ink_system(ink_app *a, int what) { (void)a, (void)what; }
void ink_talk(ink_app *a, int channel, int type, const char *text) { (void)a, (void)channel, told(" [talk %d %s]", type, text); }
void ink_leave(ink_app *a) { (void)a, told(" [leave]"), snprintf(s.opened, sizeof s.opened, "(left)"); }
void ink_timer(ink_app *a, int ms) { a->alarm = ms < 0 ? 0 : now() + ms; }
void ink_watch(ink_app *a, int fd, int on) { for (int i = 0; i < 4; i++) if (a->watch[i] == (on ? -1 : fd)) { a->watch[i] = on ? fd : -1; return; } }
