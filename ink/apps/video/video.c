/* video.c: Video of InkOS. A list of the films on his computer, and one film. This program only draws the page around the film: the pictures come from the computer to Ink
 * (core/film.c), the sound stays there, and what he taps goes to host/film/film.py in short words (its DESIGN.md has all of them). */
#include "app.h"
#include "../../line/line.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>

enum { FILMS = 200, EDGE = 56, CONTROLS_MS = 4000, ANSWER_MS = 8000, JUMP_MS = 800, JUMP = 10000, PACE_DOTS = 80, LEVELS = 1000, WORDS_PX = 38, WORDS_LINES = 2 };
enum { FROM_FILM = 32, FROM_WHOLE, FROM_PLAYS, FROM_WORDS, FROM_SAY, FROM_OVER, TO = 32 }; /* host/film/film.py */
enum act { A_BACK, A_BEFORE, A_PLAY, A_AFTER, A_MUTE, A_SPEED, A_FIELDS, A_LOOK, ACTS };
typedef struct { char id[16], title[200]; int length, place, seen; } film;
typedef struct {
    ink_app *a;
    film list[FILMS], coming[FILMS]; int n, coming_n;
    int there, known;                        /* the computer: 1, 0, -1 nobody knows yet; the list has come once */
    int player, controls, removes;           /* the page; its buttons are there; the row he is asked about, -1 none */
    int turned;                              /* the page lay sideways when it was shown last */
    int paused_so;                           /* the buttons came because he stopped the film, not because he asked for them: they go when it goes on */
    char id[16], title[200], given[300], notice[200], over[300], words[WIRE_TEXT]; /* over: why there is no film */
    int length, white, turned_over, muted, speed, fields, wants, film_no; /* white: what is drawn on black may be shown on white */
    int runs, ms, slides, slide_ms, painted_s; double ms_at; box picture;
    int from, to;                            /* of the words, ms of the film */
    char over_film[24]; int side, jump_ms;   /* a word over the film, "" none; at its left (-1), in the middle, at its right (1) */
    int paces, pace_from;                    /* he holds the film: his finger to the right or left makes it faster or slower; the speed it had, as a place in `speeds` */
    double hide_at, word_until, asked;       /* 0: not */
} video;

static const int speeds[] = {50, 75, 100, 125, 150, 200}; /* % */
enum { SPEEDS = sizeof speeds / sizeof *speeds };

static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static int at(const video *v) {
    double ms = v->ms + (v->runs ? (now() - v->ms_at) * v->speed / 100 : 0);
    return v->length && ms > v->length ? v->length : (int)ms;
}
static void time_text(int ms, char out[16]) {
    int s = ms / 1000;
    if (s >= 3600) snprintf(out, 16, "%d:%02d:%02d", s / 3600 % 100, s / 60 % 60, s % 60); else snprintf(out, 16, "%d:%02d", s / 60, s % 60);
}
static void to(video *v, const char *words) { if (!strcmp(words, "pause")) ink_film_stands(v->a); ink_talk(v->a, LINE_FILM, TO, words); }

/* ---- where things are ---- */

static int header(void) { return KIT.header; }
static box film_box(const ink_app *a) { return a->turned ? (box){16, 16, WIRE_H - 32, 800} : (box){16, header() + 16, WIRE_W - 32, 780}; }
static box film_at(const video *v) { return box_empty(v->picture) ? film_box(v->a) : v->picture; } /* where it really is, without the empty rest of its place */
static box words_box(const ink_app *a) { box f = film_box(a); return (box){16, f.y + f.h + 6, f.w, 98}; }
static box line_box(const ink_app *a) { return a->turned ? (box){190, 920, WIRE_H - 380, 56} : (box){190, 1132, WIRE_W - 380, 60}; }
static box time_box(const ink_app *a) { box l = line_box(a); return (box){0, l.y - 10, ink_all(a).w, l.h + 20}; } /* the line, and the times beside it */
static box key(const ink_app *a, int act) {
    static const short up[ACTS][3] = {[A_BEFORE] = {0, 3, 0}, [A_PLAY] = {1, 3, 0}, [A_AFTER] = {2, 3, 0}, [A_MUTE] = {0, 4, 1}, [A_SPEED] = {1, 4, 1}, [A_FIELDS] = {2, 4, 1}, [A_LOOK] = {3, 4, 1}};
    int n = a->turned ? 7 : up[act][1], i = a->turned ? act - A_BEFORE : up[act][0], gap = 20, w = (ink_all(a).w - 2 * EDGE - (n - 1) * gap) / n;
    return (box){EDGE + i * (w + gap), a->turned ? 984 : up[act][2] ? 1322 : 1216, w, a->turned ? 76 : 84};
}
static kit_head head(const video *v) { return (kit_head){.title = v->player ? v->title[0] ? v->title : "Video" : "Video"}; }
static box list_window(const ink_app *a) { box all = ink_all(a); return (box){0, header(), all.w, all.h - header()}; }
static int row_height(void) { return kit_row_height(&(kit_row){.name = "", .second = ""}); }
static kit_ask question(const video *v) { return (kit_ask){.thing = kit_row_face((box){0, v->removes * row_height() - v->a->place + list_window(v->a).y, ink_all(v->a).w, row_height()}), .question = "Remove it from the list?", .yes = "Remove"}; }
static paper measure(const ink_app *a) { box all = ink_all(a); return (paper){0, all.w, all.h, wire_stride(a->turned), {0, 0, 0, 0}}; }

/* ---- drawing ---- */

static void middle(paper *p, int px, box b, int y, const char *t, int n) {
    char line[WIRE_TEXT];
    snprintf(line, sizeof line, "%.*s", n, t);
    int w = kit_width(KIT_PLAIN, px, line), x = b.x + (b.w - w) / 2;
    kit_bare(p, (box){x - 10, y - 4, w + 20, px + 14}), kit_text(p, KIT_PLAIN, px, x, y, line, kit_now()->text);
}
/* Lines of at most the width of the box, broken between words. */
static void lines(paper *p, int px, box b, const char *t, int most) {
    int y = b.y + 4;
    for (int i = 0; *t && i < most; i++, y += px + 12) {
        const char *end = strchr(t, '\n');
        int whole = end ? (int)(end - t) : (int)strlen(t), fits = kit_count(KIT_PLAIN, px, t, b.w - 40), n = whole;
        if (fits < whole) { for (n = fits; n > 0 && t[n] != ' '; n--) {} if (!n) n = fits > 0 ? fits : whole; }
        middle(p, px, b, y, t, n);
        for (t += n; *t == ' ' || *t == '\n'; t++) if (*t == '\n') { t++; break; }
    }
}
static const char *speed_text(int s) { return s == 50 ? "0.5x" : s == 75 ? "0.75x" : s == 125 ? "1.25x" : s == 150 ? "1.5x" : s == 200 ? "2x" : "1x"; }
static const char *label(const video *v, int act) {
    switch (act) {
    case A_BEFORE: return "-10 s";
    case A_PLAY:   return v->wants ? "Pause" : "Play";
    case A_AFTER:  return "+10 s";
    case A_MUTE:   return "Mute";
    case A_SPEED:  return speed_text(v->speed);
    case A_FIELDS: return v->fields == 4 ? "Sharper" : "Smoother";
    default:       return v->white ? "As filmed" : "On white";
    }
}
static int usable(const video *v, int act) { return act == A_MUTE ? v->muted ? KIT_ON : KIT_FREE : act != A_LOOK || v->turned_over || !v->white ? KIT_FREE : KIT_NOT; } /* only what is drawn on black can be shown on white */
static kit_slide slide(const video *v) {
    int ms = v->slides ? v->slide_ms : at(v);
    return (kit_slide){.at = line_box(v->a), .levels = LEVELS, .level = v->length ? (int)((double)ms * LEVELS / v->length) : 0};
}
static void draw_times(video *v, paper *p) {
    char t[16], all[16];
    kit_slide s = slide(v);
    int ms = v->slides ? v->slide_ms : at(v), y = s.at.y + s.at.h / 2 - 20;
    time_text(ms, t), v->painted_s = ms / 1000;
    int w = kit_width(KIT_PLAIN, 32, t);
    kit_text(p, KIT_PLAIN, 32, s.at.x - 24 - w, y, t, kit_now()->text);
    if (!v->length) return; /* nobody knows how long it is */
    time_text(v->length, all), kit_text(p, KIT_PLAIN, 32, s.at.x + s.at.w + 24, y, all, kit_now()->text);
    kit_slider(p, &s);
}
static box over_film(const video *v, paper *p) { /* the word over the film, drawn or only measured */
    box f = film_at(v);
    return kit_words(p, v->over_film, f.x + f.w / 2 + v->side * f.w * 3 / 8, f.y + f.h / 2);
}
static void draw_player(video *v, paper *p) {
    const ink_app *a = v->a;
    kit_head h = head(v);
    if (v->over[0]) { kit_header(p, &h), kit_empty(p, (box){0, header(), ink_all(a).w, 600}, v->over, 0); return; }
    if (v->controls) {
        if (!a->turned) kit_header(p, &h);
        for (int i = A_BEFORE; i < ACTS; i++) kit_button(p, key(a, i), label(v, i), usable(v, i));
        draw_times(v, p);
    }
    if (v->notice[0]) lines(p, WORDS_PX, words_box(a), v->notice, 2);
    else if (v->words[0]) lines(p, WORDS_PX, words_box(a), v->words, WORDS_LINES);
    if (v->over_film[0]) over_film(v, p);
}
static const char *empty_text(const video *v) {
    if (!v->there) return "Your computer is not connected. The films are there.";
    if (!v->known) return v->asked ? "" : "Your computer is connected, but the films do not answer.";
    return v->n ? "" : "There are no films yet. Add one on your computer.";
}
static void draw(ink_app *a, paper *p, box part) {
    video *v = a->me;
    (void)part;
    if (v->player) { draw_player(v, p); return; }
    kit_head h = head(v);
    if (!v->n && *empty_text(v)) kit_empty(p, (box){0, header(), p->w, 600}, empty_text(v), 0);
    kit_header(p, &h);
    if (v->removes >= 0) { kit_ask q = question(v); kit_ask_draw(p, &q); }
}
static void strip(ink_app *a, paper *p, int from, int to) {
    video *v = a->me;
    int h = row_height();
    for (int i = from / h; i < v->n && i * h < to; i++) {
        const film *f = &v->list[i];
        char second[80]; int min = (f->length + 30000) / 60000, n = f->length < 60000 ? snprintf(second, sizeof second, "%d s", f->length / 1000) : min < 60 ? snprintf(second, sizeof second, "%d min", min) : snprintf(second, sizeof second, "%d h %d min", min / 60, min % 60);
        if (!f->length) n = snprintf(second, sizeof second, "Length not known");
        if (f->place >= 1000) { char t[16]; time_text(f->place, t), snprintf(second + n, sizeof second - (size_t)n, ", watched to %s", t); } else if (f->seen) snprintf(second + n, sizeof second - (size_t)n, ", watched");
        kit_row_draw(p, i * h - from, from, &(kit_row){.name = f->title, .second = second, .sign = SIGN_FILM, .last = i == v->n - 1});
    }
}

/* ---- pages ---- */

static void again(video *v) { ink_change(v->a, ink_all(v->a)); }
static void timer(ink_app *a) {
    video *v = a->me;
    double t = now(), next = 1e18;
    if (v->hide_at && t >= v->hide_at) v->hide_at = 0, v->controls = 0, again(v);
    if (v->over_film[0] && !v->paces && t >= v->word_until) v->over_film[0] = 0, ink_over(a, (box){0, 0, 0, 0});
    if (v->words[0] && at(v) >= v->to) v->words[0] = 0, ink_change(a, words_box(a));
    if (v->asked && t >= v->asked + ANSWER_MS) { v->asked = 0; if (v->player && !v->notice[0]) snprintf(v->notice, sizeof v->notice, "Your computer does not answer yet."); again(v); }
    if (v->hide_at) next = v->hide_at;
    if (v->over_film[0] && !v->paces && v->word_until < next) next = v->word_until;
    if (v->asked && v->asked + ANSWER_MS < next) next = v->asked + ANSWER_MS;
    if (v->words[0] && v->runs) { double end = t + (v->to - at(v)) * 100.0 / v->speed; if (end < next) next = end; }
    ink_timer(a, next < 1e17 ? next > t ? (int)(next - t) + 1 : 1 : -1);
}
static void controls(video *v, int on) { /* they stay while the film stands, and until it has begun */
    if (v->controls != on) v->controls = on, again(v);
    v->hide_at = on && v->runs && v->wants && !v->slides ? now() + CONTROLS_MS : 0;
}
static void place(video *v) { /* the film, in the page as it lies now */
    ink_app *a = v->a;
    if (!v->player || v->over[0]) { ink_film(a, 0, (box){0, 0, 0, 0}, 4), ink_can_double(a, (box){0, 0, 0, 0}, (box){0, 0, 0, 0}); return; }
    box f = film_box(a);
    ink_film(a, v->film_no, f, v->fields);
    ink_can_double(a, (box){f.x, f.y, f.w / 3, f.h}, (box){f.x + f.w - f.w / 3, f.y, f.w / 3, f.h});
}
static void ask(video *v) { /* once more, whenever the computer is new */
    char t[340];
    v->asked = now(), v->known = 0;
    if (!v->player) { v->coming_n = 0, to(v, "list"); return; }
    if (v->over[0]) return;
    if (v->given[0]) snprintf(t, sizeof t, "given %s", v->given);
    else snprintf(t, sizeof t, "open %s%s", v->id, v->wants ? "" : " still");
    to(v, t);
}
static void paper_in(video *v) { /* the rows; without any it is a page with a word on it */
    int rows = v->player || !v->n ? 0 : v->n * row_height(), h = list_window(v->a).h;
    if (rows && rows < h) rows = h;
    ink_paper(v->a, rows ? list_window(v->a) : (box){0, 0, 0, 0}, rows, rows ? INK_STAY : 0);
}
static void list_page(video *v) {
    v->player = 0, v->removes = -1, v->over[0] = v->notice[0] = v->words[0] = v->given[0] = 0, v->over_film[0] = v->paces = 0, v->hide_at = 0, v->runs = 0;
    to(v, "close"), place(v), ink_over(v->a, (box){0, 0, 0, 0});
    paper_in(v), again(v), ask(v), timer(v->a);
}
static void player_page(video *v, const char *id, const char *title, const char *given, int wants) {
    snprintf(v->id, sizeof v->id, "%s", id), snprintf(v->given, sizeof v->given, "%s", given), snprintf(v->title, sizeof v->title, "%s", title);
    v->player = 1, v->removes = -1, v->wants = wants, v->over[0] = v->notice[0] = v->words[0] = 0, v->length = v->ms = v->runs = v->slides = v->over_film[0] = v->paces = 0, v->picture = (box){0, 0, 0, 0}, v->white = 1, v->turned_over = 0, v->film_no = v->film_no % 250 + 1;
    ink_over(v->a, (box){0, 0, 0, 0}), paper_in(v);
    v->controls = 0, controls(v, 1), again(v), place(v), ask(v), timer(v->a);
}
static void show(ink_app *a, const char *kept, int kind) {
    video *v = a->me;
    char path[900], line[300];
    struct stat s;
    if (kind == WIRE_NEW) v->a = a, v->there = -1, v->removes = -1, v->fields = 4, v->speed = 100, v->white = 1;
    ink_can_turn(a, 1);
    int turns = v->turned != a->turned;
    v->turned = a->turned;
    ink_talk(a, LINE_FILM, 0, "");
    if (ink_file_given(a, path, sizeof path)) { /* from Files */
        const char *name = strrchr(path, '/') ? strrchr(path, '/') + 1 : path;
        snprintf(line, sizeof line, "%.250s\t%lld", name, stat(path, &s) ? 0LL : (long long)s.st_size), player_page(v, "", name, line, 1);
    } else if (kind == WIRE_NEW) {
        if (!strncmp(kept, "film ", 5) && strlen(kept) < 20) player_page(v, kept + 5, "", "", 0); else list_page(v);
    } else if (v->player) place(v), controls(v, 1), again(v); /* also when he has turned it, or made it dark: then it goes on */
    else {
        if (turns) v->removes = -1, ink_over(a, (box){0, 0, 0, 0}), paper_in(v); /* the question lay beside a row that is elsewhere now */
        ask(v);
    }
    timer(a);
}
static void hide(ink_app *a, char kept[WIRE_TEXT]) {
    video *v = a->me;
    if (v->player && v->id[0]) snprintf(kept, WIRE_TEXT, "film %s", v->id);
    if (v->player && !v->over[0]) v->wants = 0, v->controls = 1, v->hide_at = 0, to(v, "pause");
    ink_timer(a, -1);
}

/* ---- what the computer says ---- */

static const char *field(char **s) { char *t = *s, *end = strchr(t, '\t'); if (end) *end = 0, *s = end + 1; else *s = t + strlen(t); return t; }
static void talked(ink_app *a, int type, const char *text, int n) {
    video *v = a->me;
    (void)n;
    char b[WIRE_TEXT], *s = b;
    int was = v->there;
    snprintf(b, sizeof b, "%s", text);
    if (type == 0) {
        v->there = 0, v->runs = 0, v->asked = 0;
        if (v->player && !v->over[0]) snprintf(v->notice, sizeof v->notice, "Your computer is not connected.");
        if (was != 0) again(v);
        return;
    }
    v->there = 1;
    if (type <= 2) { if (was != 1) v->notice[0] = 0, again(v); if (type == 2) ask(v); timer(a); return; }
    if (type == FROM_FILM && v->coming_n < FILMS) {
        film *f = &v->coming[v->coming_n++];
        *f = (film){.length = 0};
        snprintf(f->id, sizeof f->id, "%s", field(&s)), f->length = atoi(field(&s)), f->place = atoi(field(&s)), f->seen = atoi(field(&s)), snprintf(f->title, sizeof f->title, "%s", field(&s));
    } else if (type == FROM_WHOLE) {
        int same = v->known && v->n == v->coming_n && !memcmp(v->list, v->coming, sizeof *v->list * (size_t)v->n);
        v->n = v->coming_n, v->coming_n = 0, v->known = 1, v->asked = v->player ? v->asked : 0;
        if (same) return;
        memcpy(v->list, v->coming, sizeof *v->list * (size_t)v->n);
        if (!v->player) v->removes = -1, ink_over(a, (box){0, 0, 0, 0}), paper_in(v), again(v);
    } else if (!v->player) return;
    else if (type == FROM_PLAYS) {
        snprintf(v->id, sizeof v->id, "%s", field(&s)), v->length = atoi(field(&s)), v->white = strcmp(field(&s), "film") != 0, v->turned_over = atoi(field(&s)), v->muted = atoi(field(&s)), snprintf(v->title, sizeof v->title, "%s", field(&s));
        v->given[0] = 0, v->asked = 0;
        if (v->controls) again(v);
    } else if (type == FROM_WORDS) {
        int n = 0;
        v->words[0] = 0;
        if (sscanf(b, "%d %d %n", &v->from, &v->to, &n) == 2 && v->to > v->from) snprintf(v->words, sizeof v->words, "%s", b + n);
        ink_change(a, words_box(a));
    } else if (type == FROM_SAY) snprintf(v->notice, sizeof v->notice, "%s", b), v->asked = 0, ink_change(a, words_box(a));
    else if (type == FROM_OVER) snprintf(v->over, sizeof v->over, "%s", b), v->asked = 0, v->controls = 1, v->hide_at = 0, place(v), again(v);
    timer(a);
}
static void clock_says(ink_app *a, int runs, int ms, int speed, box picture) {
    video *v = a->me;
    int was = v->wants;
    (void)speed;
    v->picture = picture;
    if (!v->player) return;
    v->ms = ms, v->ms_at = now();
    if (v->runs != runs) { v->runs = runs; if (!runs && v->length && ms >= v->length) v->wants = 0; if (was != v->wants) again(v), controls(v, 1); else if (v->controls) controls(v, 1); }
    if (v->controls && !v->slides && ms / 1000 != v->painted_s) ink_change(a, time_box(a));
    timer(a);
}

/* ---- his fingers ---- */

static box none(void) { return (box){0, 0, 0, 0}; }
/* His rule: a tap on the film stops it or lets it go on, one near its lower edge or below it brings the buttons. Upright and turned alike. */
static int near_edge(const video *v, int y) { box f = film_at(v); return y >= f.y + f.h - f.h / 5; }
static int act_at(const video *v, int x, int y) {
    box b[ACTS];
    if (!v->controls || v->over[0]) return -1;
    for (int i = A_BEFORE; i < ACTS; i++) b[i - A_BEFORE] = key(v->a, i);
    int i = kit_nearest(b, ACTS - A_BEFORE, x, y);
    return i < 0 || usable(v, i + A_BEFORE) == KIT_NOT ? -1 : i + A_BEFORE;
}
static box thing(ink_app *a, int x, int y, int row) {
    video *v = a->me;
    box dark = none();
    kit_head h = head(v);
    paper p = measure(a);
    if (v->removes >= 0) { kit_ask q = question(v); return kit_ask_hit(&p, &q, x, y, &dark) >= 0 ? dark : none(); }
    if (row >= 0) { int i = row / row_height(); return i < v->n ? (box){0, i * row_height(), ink_all(a).w, row_height()} : none(); }
    if ((!v->player || (v->controls && !a->turned) || v->over[0]) && kit_header_hit(&h, x, y, &dark) == 0) return dark;
    int act = v->player ? act_at(v, x, y) : -1;
    return act >= 0 ? key(a, act) : none();
}
static void seek(video *v, int ms) {
    char t[32];
    ms = ms < 0 ? 0 : v->length && ms > v->length ? v->length : ms;
    v->ms = ms, v->ms_at = now(), v->words[0] = 0, snprintf(t, sizeof t, "seek %d", ms), to(v, t), ink_change(v->a, time_box(v->a)), ink_change(v->a, words_box(v->a));
}
static void plays(video *v, int on) { /* the button says it at once */
    v->wants = on;
    if (!on) v->ms = at(v), v->ms_at = now(), v->runs = 0;
    to(v, on ? "play" : "pause");
    controls(v, 1), ink_change(v->a, key(v->a, A_PLAY));
}
static int back(ink_app *a) {
    video *v = a->me;
    if (v->removes >= 0) { v->removes = -1, ink_over(a, none()); return 1; }
    if (!v->player) return 0;
    list_page(v);
    return 1;
}
static void word_shows(video *v, int side) {
    paper p = measure(v->a);
    v->side = side, v->word_until = now() + JUMP_MS, ink_over(v->a, over_film(v, &p)), timer(v->a);
}
static int pace_at(const video *v) { int i = 0; while (speeds[i] != v->speed) i++; return i; }
static void pace(video *v, int i) {
    char t[32];
    v->ms = at(v), v->ms_at = now(), v->speed = speeds[i], snprintf(t, sizeof t, "speed %d", v->speed), to(v, t);
    if (v->controls) ink_change(v->a, key(v->a, A_SPEED));
}
static void pace_shows(video *v) { snprintf(v->over_film, sizeof v->over_film, "%gx", v->speed / 100.), word_shows(v, 0); }
static void does(video *v, int act) {
    switch (act) {
    case A_BEFORE: seek(v, at(v) - JUMP); break;
    case A_AFTER:  seek(v, at(v) + JUMP); break;
    case A_PLAY:   plays(v, !v->wants); return;
    case A_MUTE:   v->muted = !v->muted, to(v, v->muted ? "mute 1" : "mute 0"); break;
    case A_SPEED:  pace(v, (pace_at(v) + 1) % SPEEDS); break;
    case A_FIELDS: v->fields = v->fields == 4 ? 1 : 4, place(v); break;
    case A_LOOK:   v->white = !v->white, to(v, v->white ? "look auto" : "look film"); break;
    default: return;
    }
    ink_change(v->a, key(v->a, act)), controls(v, 1);
}
static void tapped(ink_app *a, int x, int y, int row) {
    video *v = a->me;
    kit_head h = head(v);
    paper p = measure(a);
    if (v->removes >= 0) {
        kit_ask q = question(v);
        if (kit_ask_hit(&p, &q, x, y, 0) == 1) { char t[40]; snprintf(t, sizeof t, "forget %s", v->list[v->removes].id), to(v, t); }
        v->removes = -1, ink_over(a, none());
        return;
    }
    if (row >= 0) { int i = row / row_height(); if (i < v->n && v->there) player_page(v, v->list[i].id, v->list[i].title, "", 1), v->length = v->list[i].length, v->ms = v->list[i].place; return; }
    if ((!v->player || (v->controls && !a->turned) || v->over[0]) && kit_header_hit(&h, x, y, 0) == 0) { if (!back(a)) ink_leave(a); return; }
    if (!v->player || v->over[0]) return;
    if (!v->controls && near_edge(v, y)) { v->paused_so = 0, controls(v, 1), timer(a); return; }
    int act = act_at(v, x, y), level;
    kit_slide s = slide(v);
    if (act >= 0) v->paused_so = 0, does(v, act);
    else if (v->controls && v->length && (level = kit_slider_hit(&s, x, y)) >= 0) v->paused_so = 0, seek(v, (int)((double)v->length * level / LEVELS)), controls(v, 1);
    else if (box_has(film_box(a), x, y) && !near_edge(v, y)) {
        int on = !v->wants, alone = !v->controls;
        plays(v, on);
        if (!on) v->paused_so = alone; else if (v->paused_so) controls(v, 0);
    } else if (v->controls) controls(v, !v->wants);
    timer(a);
}
static void held(ink_app *a, int x, int y, int row) {
    video *v = a->me;
    if (v->player && !v->over[0] && box_has(film_box(a), x, y)) { v->paces = 1, v->pace_from = pace_at(v), pace_shows(v); return; }
    if (row < 0 || v->player || v->removes >= 0 || row / row_height() >= v->n) return;
    v->removes = row / row_height();
    paper p = measure(a);
    kit_ask q = question(v);
    ink_over(a, kit_ask_changed(&p, &q));
}
static void other(ink_app *a, const wire *m) {
    video *v = a->me;
    if (!v->player || v->over[0]) return;
    if (m->kind == WIRE_DOUBLE) { /* each further one adds ten seconds */
        int side = m->at.x < ink_all(a).w / 2 ? -1 : 1;
        v->jump_ms = v->over_film[0] && v->side == side ? v->jump_ms + side * JUMP : side * JUMP;
        seek(v, at(v) + side * JUMP), snprintf(v->over_film, sizeof v->over_film, "%+d s", v->jump_ms / 1000), word_shows(v, side);
        return;
    }
    if (v->paces) {
        int i = v->pace_from + (int)lround((double)m->at.w / PACE_DOTS), ends = m->kind == WIRE_DRAG_END || m->kind == WIRE_CANCEL;
        i = i < 0 ? 0 : i >= SPEEDS ? SPEEDS - 1 : i;
        if (m->kind != WIRE_CANCEL && i != pace_at(v)) pace(v, i), pace_shows(v);
        if (ends) v->paces = 0, v->word_until = now() + JUMP_MS, timer(a);
        return;
    }
    kit_slide s = slide(v);
    int x0 = m->at.x - m->at.w, y0 = m->at.y - m->at.h;
    if (m->kind == WIRE_DRAG_BEGIN && v->controls && v->length && kit_slider_hit(&s, x0, y0) >= 0) v->slides = 1, v->hide_at = 0, v->paused_so = 0;
    if (!v->slides) return;
    if (m->kind == WIRE_CANCEL) v->slides = 0;
    else v->slide_ms = (int)((double)v->length * kit_slider_level(&s, m->at.x) / LEVELS);
    if (m->kind == WIRE_DRAG_END) v->slides = 0, seek(v, v->slide_ms), controls(v, 1);
    ink_change(a, time_box(a)), timer(a);
}

int main(void) {
    static ink_app a;
    static video v;
    static const ink_calls on = {.show = show, .draw = draw, .strip = strip, .thing = thing, .tapped = tapped, .held = held, .back = back, .other = other, .hide = hide, .timer = timer, .talked = talked, .clock = clock_says};
    v.removes = v.there = -1, v.fields = 4, v.speed = 100, v.a = &a;
    return ink_run(&a, &on, &v);
}
