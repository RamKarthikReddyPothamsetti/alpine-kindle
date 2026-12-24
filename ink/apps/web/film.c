/* film.c: a film in the page (host/web/PROTOCOL.md, "Films"). Chrome plays it, with its sound; its pictures and its clock go to Ink, which shows them. We say where it lies and what he wants, write what is said in it,
 * and draw its buttons. What a finger means on it is as in Video (apps/video). He sees nothing of it, or the page moves: PART says so, then the computer lets it stand, and go on when he sees it again.
 * What he wants is what he did last. No word of how the film is changes that: it can be older than his finger. */
#include "web.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { STEERS = 1, WANTS = 2, SOUND = 4, QUIET = 8, TEXTS = 16, SAID = 32, LARGE = 64, LIVE = 128, HIS = WANTS | QUIET | SAID }; /* flags of FILM. HIS: he can change them */
enum { PLAY = 1, STOP, GO_TO, SPEED, MUTE, WRITE, SMALL }; /* SAY_PLAYER */
enum { OLD_WORD = 5000, CONTROLS = 4000, WORD = 800, SOUGHT = 1500, NEAR = 2000, /* ms: a word from before his finger; the buttons go; the word over the film goes; so long, and so far away, the clock may still tell of the place from before a jump */
       JUMP = 10000, PACE_DOTS = 80, LEVELS = 1000, LEAST = 64,          /* a smaller place is none */
       BAND = 90, ROW = 92, KEY = 88, LINE = 64, LINE_LEAST = 240, LINES = 3, SMALLEST = 18, LARGEST = 34 }; /* the lower edge; the buttons; the play head above them, when there is no room beside them; the letters of what is said */
enum { AT_PLAY, AT_LINE, AT_TIME, AT_SOUND, AT_WORDS, AT_LARGE, PARTS };
static const int speeds[] = {50, 75, 100, 125, 150, 200}; /* % */
enum { SPEEDS = sizeof speeds / sizeof *speeds };
static const box none;

static int at(const film *f) {
    const double ms = f->ms + (f->runs ? (now_ms() - f->ms_at) * f->is.speed / 100 : 0);
    return f->is.length && ms > f->is.length ? f->is.length : (int)ms;
}
static void stays_at(film *f, int ms) { f->ms = ms, f->ms_at = now_ms(); }
static void player(web *w, int what, int value) { if (w->there) w->film.count = (w->film.count + 1) & 255, w->film.wished = now_ms(), tell(w, SAY_PLAYER, "%u %d %d %d", w->film.is.number, what, value, w->film.count); }
static void stops(web *w) { film *f = &w->film; stays_at(f, at(f)), f->runs = 0, ink_film_stands(w->a), player(w, STOP, f->ms); }

/* ---- where it is ---- */

/* The part of it that he can see where the page lies now: not under a bar or the keyboard. */
static box in_sight(const web *w) {
    const film *f = &w->film;
    if (box_empty(f->is.at.b) || w->shows != PAGE || w->waits) return none;
    if (f->full) return ink_all(w->a);
    box free = page_window(w);
    if (f->is.at.where) free = (box){0, w->bar ? BAR_H : 0, free.w, w->keys ? wire_keys_top(w->a->turned) : page_glass(w).h}, free.h -= free.y;
    const box b = box_cut(glass_of(w, f->is.at), free);
    return b.w < LEAST || b.h < LEAST ? none : b;
}
int film_here(const web *w) { return !box_empty(in_sight(w)); }
/* The picture itself: in the middle of its place, as Ink last said, or as it will be. */
static box picture(const web *w) {
    const film *f = &w->film;
    box b = f->said;
    if (!box_empty(f->picture)) return f->picture;
    if (!f->full || box_empty(b)) return b;
    int wide = b.w, high = b.w * f->is.at.b.h / f->is.at.b.w;
    if (high > b.h) high = b.h, wide = b.h * f->is.at.b.w / f->is.at.b.h;
    return (box){b.x + (b.w - wide) / 2, b.y + (b.h - high) / 2, wide, high};
}
/* The buttons, a line of them or two; the whole of it at x, y, w dots wide. Gives how high it is. */
static int parts_at(const film *f, int x, int y, int w, box part[PARTS]) {
    char longest[40];
    const int right[] = {AT_LARGE, f->is.flags & TEXTS ? AT_WORDS : -1, f->is.flags & SOUND ? AT_SOUND : -1};
    int end = x + w - 8, time = kit_width(KIT_PLAIN, 28, film_time(f, longest, 1)) + 24;
    for (int i = 0; i < PARTS; i++) part[i] = none;
    part[AT_PLAY] = (box){x + 8, y, KEY, ROW};
    for (int i = 0; i < 3; i++) if (right[i] >= 0) end -= KEY, part[right[i]] = (box){end, y, KEY, ROW};
    const int from = x + 8 + KEY, two = end - from - time < LINE_LEAST;
    if (two && end - from < time) time = 0;
    if (two) for (int i = 0; i < PARTS; i++) part[i].y += LINE;
    if (time) part[AT_TIME] = (box){end - time, y + two * LINE, time, ROW};
    if (f->is.length && !(f->is.flags & LIVE)) part[AT_LINE] = two ? (box){x + 8, y, w - 16, LINE} : (box){from, y, end - time - from, ROW};
    return ROW + two * LINE;
}
/* What we write and draw at the film: `over` is what lies on its picture. Below the picture is room when it is shown as large as the glass; then things go there. */
typedef struct { box over, strip, said, word, part[PARTS]; int px, lines, from[NOTE_LINES + 1]; } plan;
static const char *is_said(const film *f) { /* now. "": nothing */
    const int ms = at(f);
    for (int i = 1; i >= 0; i--) if (ms >= f->said_there[i].from) return ms < f->said_there[i].to && f->is.flags & SAID ? f->said_there[i].words : "";
    return "";
}
static plan plan_of(const web *w) {
    const film *f = &w->film;
    const box p = picture(w), all = f->said;
    plan l = {none, none, none, none, {none}, within(p.w / (p.h > p.w ? 26 : 33), SMALLEST, LARGEST), 0, {0}};
    int y = p.y + p.h;
    if (box_empty(all) || !(f->is.flags & STEERS)) return l;
    if (f->controls) {
        const int high = parts_at(f, all.x, y, all.w, l.part);
        if (all.y + all.h - y >= high) l.strip = (box){all.x, y, all.w, high}, y += high;
        else parts_at(f, p.x, y - high, p.w, l.part), l.over = l.strip = (box){p.x, y - high, p.w, high};
    } else if (f->word[0]) {
        paper q = {.w = all.x + all.w, .h = all.y + all.h}; /* only to measure */
        l.word = l.over = kit_words(&q, f->word, p.x + p.w / 2 + f->side * p.w * 3 / 8, p.y + p.h / 2);
        return l;
    }
    const char *s = is_said(f);
    if (!s[0] || !(l.lines = lines_of(s, l.px, p.w * 23 / 25, l.from, LINES))) return l;
    int high = l.lines * l.px * 5 / 4 + 12, wide = 0;
    if (all.y + all.h - y >= high + 6) { l.said = (box){all.x, y + 6, all.w, high}; return l; }
    if (!box_empty(l.over)) { l.said = (box){p.x, l.strip.y - high, p.w, high}, l.over = box_join(l.over, l.said); return l; }
    for (int i = 0; i < l.lines; i++) { char one[SAID_MOST]; snprintf(one, sizeof one, "%.*s", l.from[i + 1] - l.from[i], s + l.from[i]); int n = kit_width(KIT_PLAIN, l.px, one) + 24; if (n > wide) wide = n; }
    l.said = l.over = (box){p.x + (p.w - wide) / 2, p.y + p.h - high, wide, high}; /* only its own ground: as little as possible of the picture is lost */
    return l;
}
box film_covers(const web *w) { return plan_of(w).over; }
box film_picture(const web *w) { return picture(w); }

/* ---- drawing ---- */

char *film_time(const film *f, char out[40], int longest) { /* where it is, and how long it is; or the word that he has to see now */
    char part[2][16];
    const int ms[] = {longest && f->is.length ? f->is.length : f->slides ? f->slide_ms : at(f), f->is.length};
    if (f->word[0] && !longest) { snprintf(out, 40, "%s", f->word); return out; }
    for (int i = 0; i < 2; i++) { const int s = ms[i] / 1000; if (s >= 3600) snprintf(part[i], 16, "%d:%02d:%02d", s / 3600 % 1000, s / 60 % 60, s % 60); else snprintf(part[i], 16, "%d:%02d", s / 60, s % 60); }
    if (f->is.flags & LIVE) snprintf(out, 40, "Live"); else if (!f->is.length) snprintf(out, 40, "%s", longest ? "0:00:00" : part[0]); else snprintf(out, 40, "%s / %s", part[0], part[1]);
    return out;
}
static kit_slide slide(const film *f, box line) { const double ms = f->slides ? f->slide_ms : at(f); return (kit_slide){.at = line, .levels = LEVELS, .level = f->is.length ? (int)(ms * LEVELS / f->is.length) : 0}; }
static void sign(paper *p, const film *f, int what, box b) {
    kit_pen k = kit_take(p, 50 + (unsigned)what);
    const float x = b.x + b.w / 2.f, y = b.y + b.h / 2.f;
    if (box_empty(b)) return;
    if (what == AT_PLAY) {
        if (f->is.flags & WANTS) for (int i = -1; i < 2; i += 2) kit_shape(&k, KIT_P({x + i * 11 - 5, y - 21}, {x + i * 11 + 5, y - 20}, {x + i * 11 + 5, y + 21}, {x + i * 11 - 5, y + 20}), 3, 1);
        else kit_shape(&k, KIT_P({x - 14, y - 23}, {x + 21, y}, {x - 14, y + 23}), 4, 1);
    } else if (what == AT_SOUND) {
        kit_shape(&k, KIT_P({x - 27, y - 8}, {x - 16, y - 8}, {x - 3, y - 20}, {x - 3, y + 20}, {x - 16, y + 8}, {x - 27, y + 8}), 4, 1);
        if (f->is.flags & QUIET) kit_lines(&k, KIT_P({x + 8, y - 10}, {x + 27, y + 10}), 5, .6f, 1), kit_lines(&k, KIT_P({x + 27, y - 10}, {x + 8, y + 10}), 5, .6f, 1);
        else for (int i = 0; i < 2; i++) kit_line(&k, KIT_P({x + 7 + i * 9, y - 9 - i * 7}, {x + 13 + i * 11, y}, {x + 7 + i * 9, y + 9 + i * 7}), 5, .6f, 1);
    } else if (what == AT_WORDS) {                  /* filled: they are written */
        const int on = !!(f->is.flags & SAID);
        kit_shape(&k, KIT_P({x - 32, y - 23}, {x + 32, y - 22}, {x + 31, y + 23}, {x - 31, y + 22}), 4.5f, on), k.turned = on;
        kit_lines(&k, KIT_P({x - 20, y + 1}, {x + 4, y + 1}), 5, .6f, 1), kit_lines(&k, KIT_P({x + 13, y}, {x + 20, y}), 5, .6f, 1), kit_lines(&k, KIT_P({x - 20, y + 12}, {x - 9, y + 12}), 5, .6f, 1), kit_lines(&k, KIT_P({x, y + 12}, {x + 20, y + 12}), 5, .6f, 1);
    } else {                                        /* four corners; when it is large they point inwards */
        const float in = f->full ? 10 : 25, out = f->full ? 25 : 10;
        for (int i = 0; i < 4; i++) { const float a = i & 1 ? 1 : -1, b2 = i & 2 ? 1 : -1; kit_lines(&k, KIT_P({x + a * out, y + b2 * in}, {x + a * in, y + b2 * in}, {x + a * in, y + b2 * out}), 5, .6f, 1); }
    }
}
void film_draw(const web *w, paper *p) {
    const film *f = &w->film;
    const plan l = plan_of(w);
    char s[40];
    if (!box_empty(l.said)) {
        kit_fill(p, l.said, kit_now()->board);
        for (int i = 0; i < l.lines; i++) line_draw(p, is_said(f), l.from + i, l.px, l.said.x + l.said.w / 2, KIT_MIDDLE, l.said.y + 4 + i * l.px * 5 / 4, kit_now()->text);
    }
    if (!box_empty(l.word)) kit_words(p, f->word, l.word.x + l.word.w / 2, l.word.y + l.word.h / 2);
    if (box_empty(l.strip)) return;
    kit_fill(p, l.strip, kit_now()->board);
    for (int i = 0; i < PARTS; i++) if (i != AT_LINE && i != AT_TIME) sign(p, f, i, l.part[i]);
    if (!box_empty(l.part[AT_LINE])) { const kit_slide line = slide(f, l.part[AT_LINE]); kit_slider(p, &line); }
    if (!box_empty(l.part[AT_TIME])) kit_text(p, KIT_PLAIN, 28, l.part[AT_TIME].x + 12, l.part[AT_TIME].y + ROW / 2 - 18, film_time(f, s, 0), kit_now()->text);
}
static void again(web *w) { /* something of that looks different. (Below the picture it is a part of the page) */
    film *f = &w->film;
    const box p = picture(w), all = f->said;
    const int low = p.y + p.h;
    over_new(w), f->painted_s = at(f) / 1000, f->painted = is_said(f);
    if (all.y + all.h > low) ink_change(w->a, (box){all.x, low, all.w, all.y + all.h - low});
}

/* ---- what it does ---- */

/* The quarter of a second in which a tap waits for a second one: only where two mean something. */
static void doubles(web *w) {
    const box b = w->film.said, strip = plan_of(w).strip;
    const int third = b.w / 3, high = (box_empty(strip) ? b.y + b.h : strip.y) - b.y;
    if (box_empty(b) || !(w->film.is.flags & STEERS) || w->film.is.flags & LIVE) ink_can_double(w->a, none, none);
    else ink_can_double(w->a, (box){b.x, b.y, third, high}, (box){b.x + b.w - third, b.y, third, high});
}
static void controls(web *w, int on) { /* they stay while the film stands, for he has asked for them */
    film *f = &w->film;
    box part[PARTS];
    const box p = picture(w);
    if (on && 2 * parts_at(f, p.x, p.y, p.w, part) > f->said.h) on = 0; /* no room in so small a film */
    f->hide_at = on && f->is.flags & WANTS && !f->slides ? now_ms() + CONTROLS : 0;
    if (f->controls != on) f->controls = on, doubles(w), again(w);
}
/* Wherever it may lie elsewhere now, or be seen no more. */
void film_lies(web *w) {
    film *f = &w->film;
    const int moves = w->moving && !f->is.at.where && !f->full; /* Ink shows it at a place of the glass and cannot carry it along */
    const box b = moves ? none : in_sight(w);
    if (memcmp(&b, &f->said, sizeof b)) {
        if (box_empty(b)) stays_at(f, at(f)), f->runs = 0;
        f->said = b, f->picture = none, f->controls = f->slides = f->paces = f->word[0] = 0, f->hide_at = 0, ink_film(w->a, (int)(f->is.number % 256), b, 4), doubles(w), again(w), f->told = 0;
    }
    if (!f->is.number || f->told) return;
    const box from = glass_of(w, f->is.at), all = ink_all(w->a);
    if (f->full) tell(w, SAY_PART, "%u 0 0 %d %d 1", f->is.number, all.w, all.h);
    else if (box_empty(b)) tell(w, SAY_PART, "%u 0 0 0 0 0", f->is.number);
    else tell(w, SAY_PART, "%u %d %d %d %d 0", f->is.number, b.x - from.x, b.y - from.y, b.w, b.h);
    f->told = w->there;
}
void film_full(web *w, int on) { /* 2: because he has turned the Kindle, so it ends when he turns it back */
    film *f = &w->film;
    if (!f->full == !on) return;
    if (on) sel_off(w), keys_away(w), hand_stops(w), w->moving = 0;
    f->full = on;
    if (!on) ink_turn_to(w->a, w->shape.w == WIRE_H);       /* the page lies as it did */
    f->told = 0, fingers_new(w), page_lay(w, 1), film_lies(w), over_new(w), ink_change(w->a, ink_all(w->a));
}
void film_leaves(web *w) { if (w->film.is.flags & LARGE) player(w, SMALL, 0); film_full(w, 0); }
void film_away(web *w) { /* he goes elsewhere: it will stand as he left it */
    film *f = &w->film;
    if (f->is.flags & WANTS) stays_at(f, at(f)), f->runs = 0, ink_film_stands(w->a);
    f->is.flags &= ~WANTS, f->slides = f->paces = 0, controls(w, 0);
}
void film_is(web *w, const film_news *n) {
    film *f = &w->film;
    const film_news old = f->is;
    const int other = n->number != old.number || box_empty(old.at.b), fresh = other || n->last == f->count || now_ms() >= f->wished + OLD_WORD;
    f->is = *n;
    if (box_empty(n->at.b)) f->is.at.b = none, f->is.flags = 0;
    if (n->speed <= 0) f->is.speed = 100;
    if (other) f->runs = f->ms = f->controls = f->slides = f->paces = f->word[0] = 0, f->hide_at = f->sought = 0, f->picture = none, f->said.w = -1, memset(f->said_there, 0, sizeof f->said_there); /* -1: Ink hears of it, whatever its place is */
    else if (!fresh) f->is.flags = (f->is.flags & ~HIS) | (old.flags & HIS), f->is.speed = old.speed;
    f->told = 0;
    if ((other ? 0 : old.flags & LARGE) != (f->is.flags & LARGE) || (f->full && box_empty(f->is.at.b))) film_full(w, !!(f->is.flags & LARGE));
    page_lay(w, 0), film_lies(w), again(w);
}
void film_clock(web *w, int runs, int ms, box picture) {
    film *f = &w->film;
    const box was = f->picture;
    f->picture = picture, f->runs = runs && f->is.flags & WANTS;
    if (now_ms() > f->sought + SOUGHT || abs(ms - at(f)) < NEAR) stays_at(f, ms);
    if (memcmp(&was, &picture, sizeof was)) ink_change(w->a, f->said), again(w); /* what is written below it lies elsewhere now */
    else if ((f->controls && !f->slides && at(f) / 1000 != f->painted_s) || f->painted != is_said(f)) again(w);
}
void film_said(web *w, int from, int to, const char *words) { /* it can come a little early: the one before stands until then */
    film *f = &w->film;
    if (at(f) >= f->said_there[1].from) f->said_there[0] = f->said_there[1];
    f->said_there[1].from = from, f->said_there[1].to = to, snprintf(f->said_there[1].words, SAID_MOST, "%s", words), f->painted = 0, again(w);
}
double film_next(const web *w) { /* when film_turn() is due. 0: not */
    const film *f = &w->film;
    double t = f->hide_at;
    if (f->word[0] && !f->paces && (!t || f->word_until < t)) t = f->word_until;
    if (f->runs) for (int i = 0, ms = at(f); i < 4; i++) {  /* what is said begins, or ends */
        const int when = i & 1 ? f->said_there[i / 2].to : f->said_there[i / 2].from;
        const double due = f->ms_at + (when - f->ms) * 100. / f->is.speed + 1;
        if (when > ms && (!f->is.length || when < f->is.length) && (!t || due < t)) t = due;
    }
    return t;
}
void film_turn(web *w, double now) {
    film *f = &w->film;
    if (f->hide_at && now >= f->hide_at) controls(w, 0);
    if (f->word[0] && !f->paces && now >= f->word_until) f->word[0] = 0, again(w);
    if (f->painted != is_said(f)) again(w);
}

/* ---- his fingers ---- */

static void goes_to(web *w, double ms) {
    film *f = &w->film;
    ms = ms < 0 ? 0 : f->is.length && ms > f->is.length ? f->is.length : ms;
    stays_at(f, (int)ms), f->sought = f->ms_at, player(w, GO_TO, (int)ms), again(w);
}
static void word_stays(web *w, int side) { w->film.side = side, w->film.word_until = now_ms() + WORD, again(w); }
static int pace(const film *f) { int i = 0; while (i < SPEEDS - 1 && speeds[i] < f->is.speed) i++; return i; }
static void pace_shows(web *w) { snprintf(w->film.word, sizeof w->film.word, "%gx", w->film.is.speed / 100.), word_stays(w, 0); }
static int part_at(const web *w, int x, int y) {
    const plan l = plan_of(w);
    const int i = box_empty(l.strip) ? -1 : kit_nearest(l.part, PARTS, x, y);
    return i == AT_TIME ? -1 : i;
}
static int in_strip(const web *w, int x, int y) { return box_has(plan_of(w).strip, x, y); }
int film_has(const web *w, int x, int y, box *dark) { /* is this finger the film's? Else it is one on the page: beside it, on what the page has laid over it, or on something that only moves */
    const film *f = &w->film;
    if (!(f->is.flags & STEERS) || !box_has(f->said, x, y)) return 0;
    const int i = part_at(w, x, y), strip = in_strip(w, x, y);
    if (i >= 0 && i != AT_LINE) *dark = plan_of(w).part[i];
    if (i >= 0 || strip || f->full) return 1;
    const box b = glass_of(w, f->is.at);
    for (int k = 0; k < f->is.overs; k++) if (box_has(f->is.over[k], x - b.x, y - b.y)) return 0;
    return 1;
}
void film_tapped(web *w, int x, int y) {
    film *f = &w->film;
    const plan l = plan_of(w);
    const box p = picture(w);
    const int part = part_at(w, x, y), band = within(p.h / 5, BAND < p.h * 2 / 5 ? BAND : p.h * 2 / 5, p.h);
    if (part < 0 && in_strip(w, x, y)) { controls(w, 1); return; }
    if (part < 0 && !f->controls && y >= p.y + p.h - band) { controls(w, 1); return; }
    if (part != AT_LARGE && !deed(w)) return;
    switch (part) {
    case AT_LINE: { const kit_slide s = slide(f, l.part[AT_LINE]); goes_to(w, (double)f->is.length * kit_slider_level(&s, x) / LEVELS); break; }
    case AT_SOUND: f->is.flags ^= QUIET, player(w, MUTE, !!(f->is.flags & QUIET)); break;
    case AT_WORDS: f->is.flags ^= SAID, player(w, WRITE, !!(f->is.flags & SAID)); break;
    case AT_LARGE: if (f->full) film_leaves(w); else film_full(w, 1); return;
    default:
        f->is.flags ^= WANTS;
        if (f->is.flags & WANTS) player(w, PLAY, 0); else stops(w);
    }
    controls(w, f->controls), again(w);
}
void film_twice(web *w, int x) { /* each further tap ten seconds more */
    film *f = &w->film;
    const box p = picture(w);
    const int side = x < p.x + p.w / 2 ? -1 : 1;
    if (!deed(w)) return;
    f->jumped = f->word[0] && f->side == side ? f->jumped + side * JUMP : side * JUMP;
    goes_to(w, at(f) + side * JUMP), snprintf(f->word, sizeof f->word, "%+d s", f->jumped / 1000), word_stays(w, side), controls(w, f->controls);
}
void film_held(web *w, int x, int y) {
    film *f = &w->film;
    if (part_at(w, x, y) >= 0 || in_strip(w, x, y) || f->is.flags & LIVE || !deed(w)) return;
    f->paces = 1, f->pace_from = pace(f), pace_shows(w);
}
int film_drag(web *w, const wire *m) { /* 1: this finger is ours */
    film *f = &w->film;
    const int ends = m->kind == WIRE_DRAG_END || m->kind == WIRE_CANCEL, x0 = m->at.x - m->at.w, y0 = m->at.y - m->at.h;
    if (f->paces) {
        const int i = within(f->pace_from + (int)lround((double)m->at.w / PACE_DOTS), 0, SPEEDS - 1);
        if (m->kind != WIRE_CANCEL && speeds[i] != f->is.speed) stays_at(f, at(f)), f->is.speed = speeds[i], player(w, SPEED, speeds[i]), pace_shows(w);
        if (ends) f->paces = 0, f->word_until = now_ms() + WORD;
        return 1;
    }
    if (m->kind == WIRE_DRAG_BEGIN) f->slides = f->is.length && part_at(w, x0, y0) == AT_LINE && deed(w), f->hide_at = f->slides ? 0 : f->hide_at;
    if (!f->slides) return f->full || in_strip(w, x0, y0);
    const kit_slide s = slide(f, plan_of(w).part[AT_LINE]);
    if (m->kind != WIRE_CANCEL) f->slide_ms = (int)((double)f->is.length * kit_slider_level(&s, m->at.x) / LEVELS);
    if (ends) f->slides = 0, controls(w, 1);
    if (m->kind == WIRE_DRAG_END) goes_to(w, f->slide_ms); else again(w);
    return 1;
}
