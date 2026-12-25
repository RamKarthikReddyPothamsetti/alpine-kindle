/* terminal.c: what he does in the Terminal. Whatever changed, update() compares the keeper's screen with what was painted and tells Ink only what differs. */
#include "terminal.h"
#include "wire.h"
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static double now_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static void say(terminal *t, const wire *m, int fd) { if (t->sock >= 0) wire_send(t->sock, m, fd); } /* that the keeper has gone is heard when we read */
static void say_text(terminal *t, int what, int value, const char *text) { wire m = {.what = (uint16_t)what, .id = t->id, .value = value}; snprintf(m.text, sizeof m.text, "%s", text), say(t, &m, -1); }
shell_view *shell_now(const terminal *t) { for (int i = 0; t->share && t->sock >= 0 && i < SHELLS; i++) if (t->share->s[i].id == t->id && t->id) return &t->share->s[i]; return 0; }
int64_t line_end(const terminal *t) { return t->hist + t->rows; }

/* One alarm for all that waits. */
static void alarm_set(terminal *t) {
    double at = 0, all[] = {t->due, t->rest, t->word_until, t->follow ? t->finger : 0}, now = now_ms();
    for (int i = 0; i < 4; i++) if (all[i] && (!at || all[i] < at)) at = all[i];
    ink_timer(t->a, !at ? -1 : at > now ? (int)(at - now) + 1 : 0);
}

/* ---- the paper ---- */

/* How many letters and lines he sees. Below the last line stays as much free as beside the letters. */
static int cols_now(const terminal *t) { int n = (ink_all(t->a).w - 2 * LEFT) / CELL_W; return n < COLS ? n : COLS; }
static int rows_now(const terminal *t) { int n = (ink_free(t->a).h - TOP - LEFT) / LINE_H; return n < ROWS_MOST ? n : ROWS_MOST; }
static void size_say(terminal *t, int what) { /* and the first letter he sees, while he reads further up: in the new width it stands somewhere else */
    wire m = {.what = (uint16_t)what, .id = t->id, .value = rows_now(t), .more = t->told = cols_now(t)};
    if (t->seen && !t->follow) snprintf(m.text, sizeof m.text, "%lld %d", (long long)t->base + t->a->place / LINE_H, t->a->place == t->look_place ? t->look_col : 0);
    say(t, &m, -1);
}

static int place_of(const terminal *t, int64_t line) { return (int)(line - t->base) * LINE_H; }
static int length(const terminal *t) { return place_of(t, line_end(t)); }
static void go(terminal *t, int place) { t->a->rows = length(t), ink_go(t->a, place), t->went = t->a->place; } /* the rows are as they were */
static void to_newest(terminal *t) { t->follow = 1, t->finger = 0; if (t->seen && t->a->place != place_of(t, t->hist)) go(t, place_of(t, t->hist)); }
static void finger_gone(terminal *t) { t->finger = 0; if (t->follow) to_newest(t); }
static void lines_new(terminal *t, int64_t from, int64_t to) { /* these look different now */
    if (from < t->base) from = t->base;
    if (to > line_end(t)) to = line_end(t);
    if (from < to) ink_rows(t->a, place_of(t, from), place_of(t, to));
}
static void word_new(terminal *t) { /* "Copied" stands on the paper, over what he copied */
    int y = t->thing.y + t->thing.h / 2 - TOP + t->a->place;
    ink_rows(t->a, y > 60 ? y - 60 : 0, y + 60);
}

/* ---- what is new on the screen ---- */

static int holds_still(const terminal *t) { return t->menu_n || t->asks || t->holds; } /* what he marks or answers must not run away */
static void shell_pick(terminal *t) { /* which one he sees: the new one he asked for; or the one of before; if that has ended, the one that is in its place now */
    const shell_share *s = t->share;
    int at = -1;
    for (int i = 0; i < s->many; i++) if (s->s[s->order[i]].id == t->id) at = i;
    if (t->wants && s->many > t->many) at = s->many - 1, t->wants = 0;
    if (at < 0) at = t->at < s->many ? t->at : s->many - 1;
    t->id = s->s[s->order[at]].id;
    if (at != t->at || s->many != t->many) t->at = at, t->many = s->many, ink_change(t->a, (box){0, 0, ink_all(t->a).w, TOP});
}
static void name_ends(terminal *t, int keep);
static void update(terminal *t) {
    double now = now_ms();
    cell fresh[ROWS_MOST][COLS];
    if (!t->a->visible || !t->share || t->sock < 0 || holds_still(t)) return;
    t->due = 0;
    if (!t->share->many) {
        if (!t->wants && !t->many) t->wants = 1, say(t, &(wire){.what = SAY_NEW}, -1); /* not when the last one has just ended: then the keeper goes, too */
        say(t, &(wire){.what = SAY_LOOKED}, -1);
        return;
    }
    shell_pick(t);
    const shell_view *v = shell_now(t);
    if (v->cols != cols_now(t)) { say(t, &(wire){.what = SAY_LOOKED}, -1); return; } /* the keeper has not heard of the new width yet */
    int64_t base = v->alt ? v->hist : v->first, hist = v->hist, from = INT64_MAX, to = 0;
    int rows = v->rows > ROWS_MOST ? ROWS_MOST : v->rows, soon = now - t->painted < 4 * FRAME_MS, news = 0;
    int wider = t->seen == t->id && v->cols != t->cols, all = t->seen != t->id || wider || v->alt != t->alt || rows != t->rows || v->cleared != t->cleared || hist < t->hist || base - t->base > SPARE || (v->alt && hist != t->hist);
    if (t->seen != t->id) name_ends(t, 0), t->follow = 1, t->name[0] = 0, ink_change(t->a, (box){0, 0, ink_all(t->a).w, TOP});
    if (strcmp(v->name, t->name)) memcpy(t->name, v->name, sizeof t->name), ink_change(t->a, (box){0, 0, ink_all(t->a).w, TOP});
    for (int r = 0; r < rows; r++) memcpy(fresh[r], v->line[(hist + r) % LINES], sizeof fresh[r]);
    if (v->cur_on && v->cur_row < rows) fresh[v->cur_row][v->cur_col].c ^= CELL_INVERSE; /* the cursor */
    for (int r = 0; !all && r < t->rows; r++) { /* also those that left the screen meanwhile: they may have changed before */
        int64_t n = t->hist + r;
        if (!memcmp(t->line[r], n < hist ? v->line[n % LINES] : fresh[n - hist], sizeof *fresh)) continue;
        if (n < from) from = n;
        to = n + 1, news++;
    }
    int64_t top = t->base * LINE_H + t->a->place, moved = hist - t->hist;
    t->film = soon && (all ? t->seen == t->id : news + moved >= MANY);
    t->seen = t->id, t->alt = v->alt, t->rows = rows, t->cols = v->cols, t->cleared = v->cleared, t->hist = hist, memcpy(t->line, fresh, (size_t)rows * sizeof *fresh);
    if (all) {
        int64_t most = (hist - base) * LINE_H;
        t->base = base, top = (wider && v->at_line >= 0 ? v->at_line * LINE_H + top % LINE_H : top) - base * LINE_H, t->finger = 0, t->film_from = t->film_to = 0;
        if (t->follow || v->alt || top > most) t->follow = 1, top = most;
        t->went = top < 0 ? 0 : (int)top, ink_paper(t->a, window_box(t), length(t), t->went);
        if (wider) t->look_place = t->went, t->look_col = v->at_col;
        ink_change(t->a, (box){0, TOP, ink_all(t->a).w, ink_all(t->a).h - TOP});
    } else {
        lines_new(t, from, to);
        if (moved && t->follow && !t->finger) to_newest(t); else if (moved) ink_grow(t->a, length(t));
    }
    if (all || news || moved) t->painted = now;
    if (t->film) t->rest = now + REST_MS;
    say(t, &(wire){.what = SAY_LOOKED}, -1);
}

/* ---- the keeper ---- */

static int keeper_start(const terminal *t) { /* it answers by ending: then it listens, in the background */
    int code = 1;
    pid_t p = fork();
    if (!p) execl(t->keeper, t->keeper, t->socket, (char *)0), _exit(127);
    while (p > 0 && waitpid(p, &code, 0) < 0 && errno == EINTR) {}
    return p > 0 && !code;
}
static void keeper_join(terminal *t) {
    if (t->sock >= 0) return;
    if (t->share) munmap(t->share, sizeof *t->share), t->share = 0;
    if ((t->sock = wire_socket(t->socket, 0)) < 0 && keeper_start(t)) t->sock = wire_socket(t->socket, 0);
    t->in.n = t->seen = t->many = 0;
    if (t->sock < 0) return;
    ink_watch(t->a, t->sock, 1);
    size_say(t, SAY_HELLO);
}
static void keeper_gone(terminal *t) {
    int ended = t->share && !t->share->many, again = t->wants;
    ink_watch(t->a, t->sock, 0), close(t->sock), t->sock = -1, t->seen = t->wants = 0;
    if (again) keeper_join(t); /* it was just ending when he asked for a new one */
    else if (ended && t->a->visible) ink_leave(t->a); /* he closed the last one, or said "exit" */
    if (t->sock < 0) t->rows = 0, ink_paper(t->a, (box){0, 0, 0, 0}, 0, 0), ink_change(t->a, ink_all(t->a));
}
static void readable(ink_app *a, int fd) {
    terminal *t = a->me;
    wire m;
    int with, got;
    (void)fd;
    while (t->sock >= 0 && (got = wire_take(t->sock, &t->in, &m, &with, 0))) {
        if (got < 0) { keeper_gone(t); break; }
        if (m.what == SAY_HERE && with >= 0 && !t->share) {
            void *p = mmap(0, sizeof *t->share, PROT_READ, MAP_SHARED, with, 0);
            t->share = p == MAP_FAILED ? 0 : p;
        }
        if (with >= 0) close(with);
        if (m.what == SAY_CHANGED) t->due = t->painted + FRAME_MS; /* what comes slower than that is painted at once */
    }
    if (t->due && now_ms() >= t->due) update(t);
    alarm_set(t);
}

/* ---- the keyboard, and the name he gives ---- */

static void keys_tell(terminal *t) {
    char before[SHELL_NAME * 2] = "", after[SHELL_NAME * 2] = "";
    if (t->naming) text_near(&t->field, before, after, sizeof before);
    ink_keys(t->a, t->naming ? INK_PROSE : t->keys ? INK_TERMINAL : INK_NO_KEYS, before, after);
}
static void keys_set(terminal *t, int on) { if (t->keys != on) t->keys = on, keys_tell(t), size_say(t, SAY_ROWS); }
static void name_begins(terminal *t) { t->naming = 1, text_set(&t->field, t->name, (int)strlen(t->name)), keys_tell(t), ink_change(t->a, (box){0, 0, ink_all(t->a).w, TOP}); }
static void name_ends(terminal *t, int keep) {
    char name[SHELL_NAME];
    if (!t->naming) return;
    text_read(&t->field, 0, t->field.len, name, sizeof name);
    if (keep && strcmp(name, t->name)) say_text(t, SAY_NAME, 0, name);
    t->naming = 0, keys_tell(t), ink_change(t->a, (box){0, 0, ink_all(t->a).w, TOP});
}
static void name_typed(terminal *t, int what, int n, int dx, const char *s) {
    text *f = &t->field;
    if (what == TYPED_ENTER) { name_ends(t, 1); return; }
    if (what == TYPED_NONE || what == TYPED_TEXT) text_put(f, 0, s, (int)strlen(s));
    if (what == TYPED_DELETE) text_back(f, 0, n > 0 ? n : 1);
    if (what == TYPED_REPLACE) text_swap(f, 0, n, s, (int)strlen(s));
    if (what == TYPED_MOVE) text_step(f, dx, 0);
    if (what == TYPED_KEY) text_key(f, 0, s);
    keys_tell(t), ink_change(t->a, (box){0, 0, ink_all(t->a).w, TOP});
}
static const char *shell_key(const char *name) { /* what the Mac's own terminals make of Cmd: the ends of the line, and the line away */
    static const char *const key[][2] = {{"Cmd+Left", "Ctrl+a"}, {"Cmd+Right", "Ctrl+e"}, {"Cmd+Backspace", "Ctrl+u"}, {"Cmd+k", "Ctrl+l"}};
    for (size_t i = 0; i < sizeof key / sizeof *key; i++) if (!strcmp(name, key[i][0])) return key[i][1];
    return name;
}
static void do_item(terminal *t, int item);
static void typed(ink_app *a, int what, int n, int dx, int dy, const char *s) {
    terminal *t = a->me;
    if (t->naming) { name_typed(t, what, n, dx, s); return; }
    if (what == TYPED_KEY && !strcmp(s, "Cmd+c")) { if (t->mark_a < t->mark_b) do_item(t, DO_COPY); return; }
    if (holds_still(t)) return;
    if (what == TYPED_KEY && !strcmp(s, "Cmd+v")) { do_item(t, DO_PASTE); return; }
    to_newest(t);
    if (what == TYPED_DELETE || what == TYPED_REPLACE) say_text(t, SAY_KEY, n > 0 ? n : 1, "Backspace");
    if (what == TYPED_NONE || what == TYPED_TEXT || what == TYPED_REPLACE) say_text(t, SAY_TEXT, 0, s);
    if (what == TYPED_ENTER) say_text(t, SAY_KEY, 1, "Enter");
    if (what == TYPED_KEY) say_text(t, SAY_KEY, 1, shell_key(s));
    if (what == TYPED_MOVE && dy) say_text(t, SAY_KEY, abs(dy), dy > 0 ? "Down" : "Up");
    if (what == TYPED_MOVE && dx) say_text(t, SAY_KEY, abs(dx), dx > 0 ? "Right" : "Left");
}

/* ---- marking. A word is everything between two blanks, so a path or an address is one; a line that is full to its end goes on in the next ---- */

static int filled(const terminal *t, int64_t at) { return at >= t->base * t->cols && at < line_end(t) * t->cols && (line_at(t, at / t->cols)[at % t->cols].c & (CELL_LETTER | CELL_TAIL)); }
static int64_t spot(const terminal *t, int x, int y) { /* x, y: on the glass */
    int row = y - TOP + t->a->place, col = (x - LEFT) / CELL_W;
    int64_t line = t->base + (row < 0 ? 0 : row / LINE_H);
    if (line >= line_end(t)) line = line_end(t) - 1;
    return line * t->cols + (col < 0 ? 0 : col >= t->cols ? t->cols - 1 : col);
}
static void word_around(const terminal *t, int64_t at, int64_t *a, int64_t *b) { for (*a = *b = at; filled(t, *a - 1) && filled(t, at);) --*a; while (filled(t, *b)) ++*b; }
static void mark(terminal *t, int64_t a, int64_t b) {
    int64_t from = a < t->mark_a || t->mark_a == t->mark_b ? a : t->mark_a, to = b > t->mark_b ? b : t->mark_b;
    if (a == t->mark_a && b == t->mark_b) return;
    if (a == b) from = t->mark_a;
    t->mark_a = a, t->mark_b = b, lines_new(t, from / t->cols, (to + t->cols - 1) / t->cols);
}
static void unmark(terminal *t) { mark(t, 0, 0), t->mark_a = t->mark_b = 0; }
static box marked_box(const terminal *t) {
    int64_t a = t->mark_a / t->cols, b = (t->mark_b - 1) / t->cols;
    int one = a == b, y = TOP + place_of(t, a) - t->a->place;
    box r = {one ? LEFT + (int)(t->mark_a % t->cols) * CELL_W : LEFT, y, (one ? (int)(t->mark_b - t->mark_a) : t->cols) * CELL_W, (int)(b - a + 1) * LINE_H};
    return box_cut(r, window_box(t));
}
static int cells_text(const terminal *t, int64_t at, int64_t to, char *out) { /* without the blanks at the end of lines. Its size is no question: a screen at most */
    char *o = out;
    for (int64_t end; at < to; at = end) {
        const cell *l = line_at(t, at / t->cols);
        end = (at / t->cols + 1) * t->cols;
        if (end > to) end = to;
        char *last = o;
        for (int c = (int)(at % t->cols); at < end; at++, c++) {
            if (l[c].c & CELL_TAIL) continue;
            uint32_t letter = l[c].c & CELL_LETTER;
            o = letter_put(o, letter ? letter : ' ');
            if (l[c].more) o = letter_put(o, l[c].more);
            if (letter) last = o;
        }
        o = last;
        if (end < to && !(l[t->cols - 1].c & (CELL_LETTER | CELL_TAIL))) *o++ = '\n';
    }
    *o = 0;
    return (int)(o - out);
}

enum { AROUND = 20 }; /* lines */
static int marked_clip(terminal *t) { /* the marked words, and some lines before and after them */
    int64_t from = t->mark_a - AROUND * t->cols, to = t->mark_b + AROUND * t->cols, first = t->base * t->cols, last = line_end(t) * t->cols;
    char *before = t->work, *text = before + cells_text(t, from > first ? from : first, t->mark_a, before) + 1, *after = text + cells_text(t, t->mark_a, t->mark_b, text) + 1;
    int after_n = cells_text(t, t->mark_b, to < last ? to : last, after);
    return after - text > 1 && clip_set(&t->clip, "Terminal", t->name, "", time(0), text, (int)(after - text) - 1, before, (int)(text - before) - 1, after, after_n);
}

static void send_page(ink_app *a, int id) { /* what is on the screen, and all that was said before */
    terminal *t = a->me;
    if (!shell_now(t) || !t->seen) { ink_send(a, id, &(ink_seen){0}); return; }
    int64_t first = t->base * t->cols, last = line_end(t) * t->cols, from = (t->base + a->place / LINE_H) * t->cols, to = from + (int64_t)(window_box(t).h / LINE_H) * t->cols;
    if (to > last) to = last;
    enum { LETTER = 8, ROOM = COLS * LETTER + 1 }; /* bytes of a letter with its accent; of a line */
    char *b = malloc((size_t)((last - first + to - from) / t->cols) * ROOM + 2), *seen = b;
    int all_n = b ? cells_text(t, first, last, b) : 0, seen_n = b ? cells_text(t, from, to, seen = b + all_n + 1) : 0;
    ink_send(a, id, &(ink_seen){.title = t->name[0] ? t->name : "Terminal", .seen = seen, .seen_n = seen_n, .text = b, .text_n = all_n});
    free(b);
}

/* ---- the menus ---- */

static void menu_open(terminal *t, box thing, const int *items, int n) { t->thing = thing, t->menu_n = n, memcpy(t->menu, items, (size_t)n * sizeof *items), ink_over(t->a, over_box(t)); }
static int menu_away(terminal *t) { /* 0: the shell it belonged to has ended meanwhile, and he sees another one */
    int id = t->id;
    t->menu_n = t->asks = t->holds = 0, ink_over(t->a, over_box(t)), unmark(t), update(t);
    return t->id == id;
}
static void close_it(terminal *t) { if (menu_away(t)) say_text(t, SAY_CLOSE, 0, ""); }
static void paste(terminal *t) {
    char name[64];
    snprintf(name, sizeof name, "%s-paste-%d", t->socket, (int)getpid()), unlink(name);
    int fd = open(name, O_RDWR | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    if (fd < 0) return;
    unlink(name);
    if (write(fd, t->clip.text, (size_t)t->clip.n) == t->clip.n) say(t, &(wire){.what = SAY_PASTE, .id = t->id}, fd);
    close(fd);
}
static void do_item(terminal *t, int item) {
    const shell_view *v = shell_now(t);
    if (item == DO_CLOSE && v && v->runs) { t->menu_n = 0, t->asks = 1, ink_over(t->a, over_box(t)); return; }
    if (item == DO_CLOSE) { close_it(t); return; }
    if (item <= DO_SHARE && marked_clip(t)) { /* with the marked words */
        int n = clip_write(&t->clip, t->work, t->work_room);
        if (item == DO_ASK) ink_ask(t->a, t->work, n);
        else if (item == DO_SHARE) ink_share(t->a, t->work, n, 0); /* what became of it, Ink says */
        else if (ink_copy(t->a, t->work, n)) t->word_until = now_ms() + WORD_MS;
    }
    if (!menu_away(t)) return;
    if (item == DO_COPY) word_new(t);
    if (item == DO_PASTE) to_newest(t), paste(t);
    if (item == DO_RENAME) name_begins(t);
}
static void word_away(terminal *t) { t->word_until = 0, word_new(t); }

/* ---- fingers ---- */

static void shell_go(terminal *t, int way) {
    int at = t->at + way;
    if (holds_still(t) || t->naming || !t->share || t->sock < 0 || at < 0 || at >= t->share->many) return;
    t->id = t->share->s[t->share->order[at]].id, update(t);
}
static box thing(ink_app *a, int x, int y, int row) {
    terminal *t = a->me;
    box dark;
    int which;
    (void)row; /* what is pressed lies over the paper: it is counted on the glass, also where the paper is under it */
    t->finger = now_ms() + FINGER_MS, t->bottom = t->hist, alarm_set(t);
    terminal_hit(t, x, y, &dark, &which);
    if (row >= 0 && !box_empty(dark)) dark.y += a->place - TOP;
    return dark;
}
static void tapped(ink_app *a, int x, int y, int row) {
    terminal *t = a->me;
    box dark;
    int which, hit = terminal_hit(t, x, y, &dark, &which);
    (void)row;
    if (hit == HIT_YES) close_it(t);
    else if (hit == HIT_MENU) do_item(t, t->menu[which]);
    else if (holds_still(t)) menu_away(t);
    else if (t->naming && y >= TOP) name_ends(t, 1);
    else if (hit == HIT_BACK) ink_leave(a);
    else if (hit == HIT_NEW) t->wants = 1, say(t, &(wire){.what = SAY_NEW}, -1);
    else if (hit == HIT_PAGE && t->sock < 0) keeper_join(t);
    else if (hit == HIT_PAGE) t->follow = 1; /* a tap on the text brings him to the newest line */
    finger_gone(t), alarm_set(t);
}
/* Taps and the keyboard (app.h): the text above it is free ground, and the lowest rows open it, unless something waits for his answer. */
static int tap_keys(ink_app *a, box *free) {
    terminal *t = a->me;
    int plain = t->sock >= 0 && !holds_still(t) && !t->naming;
    if (plain) *free = ink_free(a), free->y = TOP, free->h -= TOP;
    return plain && !t->keys;
}
static void keys_asked(ink_app *a, int open) { terminal *t = a->me; keys_set(t, open), t->follow = 1, finger_gone(t), alarm_set(t); } /* as `tapped` ends */
static void held(ink_app *a, int x, int y, int row) {
    terminal *t = a->me;
    box dark;
    int which, hit = terminal_hit(t, x, y, &dark, &which);
    if (holds_still(t) || t->naming || !shell_now(t)) return;
    if (hit == HIT_NAME) menu_open(t, name_box(t), (const int[]){DO_RENAME, DO_CLOSE}, 2);
    if (hit != HIT_PAGE || row < 0) return;
    if (t->word_until) word_away(t);
    t->holds = 1, word_around(t, spot(t, x, y), &t->word_a, &t->word_b), mark(t, t->word_a, t->word_b);
}
static void other(ink_app *a, const wire *m) {
    terminal *t = a->me;
    int ends = m->kind == WIRE_DRAG_END || m->kind == WIRE_CANCEL, w = m->at.w, h = m->at.h;
    if (t->holds) {
        int64_t p, q;
        if (m->kind == WIRE_DRAG_BEGIN || m->kind == WIRE_DRAG || m->kind == WIRE_DRAG_END) word_around(t, spot(t, m->at.x, m->at.y), &p, &q), mark(t, p < t->word_a ? p : t->word_a, q > t->word_b ? q : t->word_b);
        if (!ends) return;
        int items[4], n = 0;
        if (t->mark_a < t->mark_b) items[n++] = DO_COPY, items[n++] = DO_ASK, items[n++] = DO_SHARE;
        if (t->clip.n) items[n++] = DO_PASTE;
        t->holds = 0;
        if (n) menu_open(t, t->mark_a < t->mark_b ? marked_box(t) : (box){m->at.x - 20, m->at.y - 17, 40, LINE_H}, items, n); else menu_away(t);
        return;
    }
    if (m->kind == WIRE_FORWARD) shell_go(t, 1);
    if (m->kind == WIRE_DRAG_BEGIN) t->wheel = 0;
    if (t->alt && !holds_still(t) && (m->kind == WIRE_DRAG || m->kind == WIRE_DRAG_END) && m->at.y - h >= TOP && abs(h) > abs(w)) { /* a program of the whole screen scrolls itself */
        int lines = -h / LINE_H, more = lines - t->wheel;
        if (more) t->wheel = lines, say(t, &(wire){.what = SAY_WHEEL, .id = t->id, .value = more, .at = {spot(t, m->at.x - w, 0) % t->cols, (m->at.y - h - TOP) / LINE_H, 0, 0}}, -1);
    }
    if (m->kind == WIRE_DRAG_END && !t->wheel && abs(w) >= 150 && abs(w) > 2 * abs(h)) shell_go(t, w < 0 ? 1 : -1);
    if (ends) finger_gone(t), alarm_set(t);
}
static void moved(ink_app *a, int place) {
    terminal *t = a->me;
    if (!t->finger || (t->follow && place == t->went)) return; /* we moved it */
    t->follow = place >= place_of(t, t->bottom);
    if (t->menu_n || t->asks) menu_away(t); /* what it belongs to is somewhere else now */
    if (t->word_until) word_away(t);
    finger_gone(t), alarm_set(t);
}
static int back(ink_app *a) {
    terminal *t = a->me;
    if (holds_still(t)) menu_away(t);
    else if (t->naming) name_ends(t, 0);
    else if (t->keys) keys_set(t, 0);
    else return 0;
    return 1;
}

/* ---- coming and going ---- */

/* He has turned the page: other lines, and the shell hears of it. What was marked or asked is gone, its place is another one now. */
static void turned(terminal *t) {
    name_ends(t, 1), t->menu_n = t->asks = t->holds = 0, t->mark_a = t->mark_b = 0, t->finger = t->word_until = 0;
    size_say(t, SAY_ROWS);
    const shell_view *v;
    for (double now = now_ms(), end = now + TURN_MS; (v = shell_now(t)) && v->cols != cols_now(t) && now < end; now = now_ms()) {
        struct pollfd p = {t->sock, POLLIN, 0};
        if (poll(&p, 1, (int)(end - now) + 1) > 0) readable(t->a, t->sock), update(t);
    }
}
static void show(ink_app *a, const char *place, int kind) {
    terminal *t = a->me;
    ink_can_turn(a, 1);
    if (kind == WIRE_NEW) sscanf(place, "shell %d %d", &t->id, &t->keys), keys_tell(t);
    if (t->sock >= 0 && t->told != cols_now(t)) turned(t);
    ink_own_esc(a, 1), keeper_join(t), update(t), alarm_set(t); /* Esc is for the shell */
}
static void hide(ink_app *a, char place[WIRE_TEXT]) {
    terminal *t = a->me;
    if (holds_still(t)) menu_away(t);
    name_ends(t, 1), snprintf(place, WIRE_TEXT, "shell %d %d", t->id, t->keys);
}
static void timer(ink_app *a) {
    terminal *t = a->me;
    double now = now_ms();
    if (t->due && now >= t->due) update(t);
    if (t->rest && now >= t->rest) t->rest = 0, t->film = 0, lines_new(t, t->film_from, t->film_to), t->film_from = t->film_to = 0;
    if (t->word_until && now >= t->word_until) word_away(t);
    if (t->finger && now >= t->finger) finger_gone(t);
    alarm_set(t);
}
static void clip(ink_app *a, int fd) {
    terminal *t = a->me;
    int n = 0;
    for (ssize_t r; n < t->work_room && (r = read(fd, t->work + n, (size_t)(t->work_room - n))) > 0;) n += (int)r;
    if (n < t->work_room) clip_read(&t->clip, t->work, n); /* a clip that is not whole changes nothing */
}
static int no_width(void *me, uint32_t c) { (void)me, (void)c; return 1; } /* the field shows itself (kit) */

/* The socket lies beside Ink's, the keeper's program beside ours. The number: a new one whenever shell_share changes, because the keeper of before an update lives on. */
static void beside(char *out, size_t room, const char *path, const char *name) { const char *end = strrchr(path, '/'); snprintf(out, room, "%.*s%s", end ? (int)(end - path + 1) : 0, path, name); }
int main(int argc, char **argv) {
    static ink_app a;
    static terminal t = {.a = &a, .sock = -1, .keys = 1, .follow = 1};
    (void)argc;
    beside(t.socket, sizeof t.socket, getenv("INK_SOCKET") ? getenv("INK_SOCKET") : WIRE_SOCKET, "shells-2.socket"), beside(t.keeper, sizeof t.keeper, argv[0], "shells");
    t.work_room = TEXT_MOST + 2 * CLIP_SIDE + 4096;
    if (!text_open(&t.field, SHELL_NAME - 1, TEXT_ONE_LINE) || !clip_open(&t.clip, TEXT_MOST) || !(t.work = malloc((size_t)t.work_room))) return 1;
    text_shape(&t.field, 0, 1, no_width, 0);
    return ink_run(&a, &(ink_calls){.show = show, .draw = terminal_draw, .strip = terminal_strip, .thing = thing, .tapped = tapped, .held = held, .back = back, .tap_keys = tap_keys, .keys_asked = keys_asked, .typed = typed, .other = other, .moved = moved, .hide = hide,
        .timer = timer, .readable = readable, .clip = clip, .send = send_page}, &t);
}
