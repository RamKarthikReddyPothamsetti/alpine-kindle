#include <fcntl.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include "../png/png.h"
#include "ink.h"
#ifdef __APPLE__
#define SHM "/tmp"
#else
#define SHM "/dev/shm"
#endif
enum { EDGE_T = 64, SMALL = 412, LARGE = 1010, LEFT = 60, WIDE = 952, PASSAGE_Y = 94, PASSAGE_ROW = 46, SOURCE_Y = 194, TOOLS_Y = 252, FIELD_Y = 356, ANSWER_Y = 356, BUTTON_W = 304, BUTTON_STEP = 324, FIELD_H = 84,
       SHOWS_MS = 300 }; /* the display follows no quicker */
enum { NO = 0x15 }; /* line/PROTOCOL.md: here the answer ends, and the rest says why */
static const char *const ready[3] = {"Explain", "Shorter", "Translate"}, *const after[3] = {"Copy", "Share", "Continue"};

/* ---- where things are ---- */

static box frame(const ink *k) { int h = k->sonnet.is == SONNET_ASKS ? SMALL : LARGE, most = wire_page(k->turned).h - EDGE_T - 24; return (box){24, EDGE_T, 1024, h < most ? h : most}; }
static box covers(void *me) { return kit_shadow_box(frame(me)); }
static box tool(int i) { return (box){LEFT + i * BUTTON_STEP, TOOLS_Y, BUTTON_W, KIT.button}; }
static box answer_box(const ink *k) { box b = frame(k); return (box){b.x + 8, ANSWER_Y, b.w - 18, b.y + b.h - 14 - ANSWER_Y}; }
static kit_field field(const ink *k, char *room) {
    const sonnet *s = &k->sonnet;
    text_read(&s->line, 0, s->line.len, room, SONNET_LINE + 1);
    return (kit_field){.at = {LEFT, FIELD_Y, WIDE, FIELD_H}, .text = room, .hint = "Ask something else", .cursor = s->keys ? s->line.cur : -1, .state = k->turned ? KIT_NOT : KIT_FREE}; /* there is no keyboard on a turned page */
}
static int here(const ink *k) { return k->share.up && k->share.line.here; }
static int tools(const ink *k, const char *const **name) {
    const sonnet *s = &k->sonnet;
    static const char *const stop[] = {"Stop"}, *const again[] = {"Try again"};
    *name = s->is == SONNET_ASKS ? ready : s->is == SONNET_DONE ? after : s->is == SONNET_FAILED ? again : stop;
    return s->is == SONNET_ASKS || s->is == SONNET_DONE ? 3 : s->is == SONNET_WAITS && !here(k) ? 0 : 1; /* nobody is there who could stop */
}

/* ---- the answer ---- */

static int answer_n(const sonnet *s) { const char *no = memchr(s->raw, NO, (size_t)s->raw_n); return no ? (int)(no - s->raw) : s->raw_n; }
static void say(sonnet *s, int look, const char *t) { talk_add(&s->said, look, t, (int)strlen(t)); }
static void answer_shows(ink *k) { /* what is there now, as a text */
    sonnet *s = &k->sonnet;
    int n = answer_n(s), whole = n;
    if (s->is == SONNET_WRITES) while (whole && whole > n - 4 && ((unsigned char)s->raw[whole - 1] & 0xC0) == 0x80) whole--; /* not half a letter */
    if (whole < n && whole) whole--;
    talk_clear(&s->said);
    if (s->own) say(s, TALK_HEAD, s->question);
    if (n) talk_add(&s->said, TALK_SAYS, s->raw, s->is == SONNET_WRITES ? whole : n);
    if (n < s->raw_n) s->raw[s->raw_n] = 0, say(s, TALK_NOTE, s->raw + n + 1);
    if (s->is == SONNET_WAITS) say(s, TALK_NOTE, !here(k) ? "Your computer isn't connected. The question waits, and goes as soon as it is." : "Sonnet is thinking.");
    int rows = talk_rows(&s->said) * TALK_ROW;
    roll_paper(&s->roll, answer_box(k), rows, -1, 0), s->roll.lo = 0, s->roll.hi = s->roll.rows; /* every row is always there */
}
static box answer_changes(ink *k, int is) { /* it is something else now: the buttons change with it */
    int was = k->sonnet.shown;
    k->sonnet.is = k->sonnet.shown = is, k->sonnet.due = 0, answer_shows(k);
    return was == is ? answer_box(k) : covers(k);
}
static void later(ink *k) { if (!k->sonnet.due) k->sonnet.due = ink_now(k) + SHOWS_MS; }

/* ---- a question goes ---- */

static int part(sonnet *s, int at, const char *name, const char *data, int n) { int k = at < 0 || !n ? 0 : line_part(s->parts + at, (int)sizeof s->parts - at, name, data, n); return k < 0 ? -1 : at + k; }
static void source_of(const text_clip *c, char *out, int room) { snprintf(out, (size_t)room, "%s%s%s", c->title, c->title[0] && c->from[0] ? ", " : "", c->from); }
static void picture_path(const ink *k, char out[300]) { snprintf(out, 300, "%s/ask-%s.png", k->set.line, k->sonnet.id); }
static void sends(ink *k, int picture) {
    sonnet *s = &k->sonnet;
    const text_clip *c = &s->clip;
    char from[1400], path[300], around[2 * CLIP_SIDE + 16];
    source_of(c, from, sizeof from), picture_path(k, path);
    int n = part(s, 0, "talk", s->id, (int)strlen(s->id)), m = snprintf(around, sizeof around, "%.*s [...] %.*s", c->before_n, c->before, c->after_n, c->after);
    n = part(s, n, "question", s->question, (int)strlen(s->question));
    n = part(s, n, "source", from, (int)strlen(from)), n = part(s, n, "passage", c->text, c->n);
    n = part(s, n, "around", around, c->before_n + c->after_n ? m : 0);
    if (picture && n >= 0) m = line_part(s->parts + n, (int)sizeof s->parts - n, "picture", 0, 0), n = m < 0 ? m : n + m; /* what follows is the file */
    s->ask = n < 0 || !k->share.up ? 0 : line_put(&k->share.line, LINE_ASK, s->id, s->parts, n, picture ? path : 0);
    if (!s->ask) unlink(path), s->raw_n = snprintf(s->raw, SONNET_ANSWER, "%cThis couldn't be sent.", NO), s->is = SONNET_FAILED;
    else line_ping(&k->share.line, ink_now(k));
    ink_log(k, s->ask ? "asks" : "could not ask", "Sonnet", n), later(k);
}
/* The picture is made by a copy of ourselves, which has the page as it is now, and no sheet. */
static void paints(ink *k) {
    char path[300];
    picture_path(k, path), fflush(0);
    if (!(k->sonnet.painter = fork())) {
        view_bare(k);
        paper p = ink_paper(k, k->screen);
        _exit(png_write(path, p.px, p.w, p.h, p.stride) != 0);
    }
    if (k->sonnet.painter < 0) k->sonnet.painter = 0, sends(k, 0);
}
void sonnet_reaped(ink *k, pid_t p) { if (p == k->sonnet.painter) { char path[300]; k->sonnet.painter = 0, picture_path(k, path), sends(k, !access(path, R_OK)); } }
static box asks(ink *k, const char *question, int own) {
    sonnet *s = &k->sonnet;
    if (question != s->question) snprintf(s->question, sizeof s->question, "%s", question);
    s->own = own, s->ask = 0, s->raw_n = 0, s->keys = 0;
    box b = answer_changes(k, SONNET_WAITS);
    if (k->set.line) paints(k); else sends(k, 0);
    return b;
}

/* ---- the sheet ---- */

static box opens(void *me, double now, int turn) { (void)now, (void)turn; return covers(me); }
static void draws(void *me, paper *on, box now) {
    ink *k = me;
    sonnet *s = &k->sonnet;
    const kit_look *l = kit_now();
    const char *const *name, *t = s->clip.text;
    char line[400], room[SONNET_LINE + 1], from[1400];
    (void)now;
    kit_shadow(on, frame(k)), kit_sheet(on, frame(k));
    int i = 0;
    for (; i < 2 && *t; i++) { /* the words he chose, as many as two rows take; a line end in them is a blank */
        int n = snprintf(line, sizeof line, "%s%s", i ? "" : "\u201C", t), w;
        if (n >= (int)sizeof line) for (n = (int)sizeof line - 1; n && (line[n] & 0xC0) == 0x80; line[n--] = 0) {}
        for (char *c = line; *c; c++) if (*c == '\n' || *c == '\t') *c = ' ';
        w = kit_count(KIT_PLAIN, 34, line, WIDE - 20);
        if (!line[w] && w + 4 < (int)sizeof line) memcpy(line + w, "\u201D", 4), t = "";
        else if (i) { char all[400]; memcpy(all, line, sizeof all), kit_fit(KIT_PLAIN, 34, all, WIDE - 20, line, sizeof line), t = ""; }
        else { int cut = w; while (cut > w / 2 && line[cut] != ' ') cut--; if (line[cut] == ' ') w = cut; line[w] = 0, t += w - 3; while (*t == ' ' || *t == '\n') t++; }
        kit_text(on, KIT_PLAIN, 34, LEFT, PASSAGE_Y + i * PASSAGE_ROW, line, l->text);
    }
    source_of(&s->clip, from, sizeof from), kit_fit(KIT_PLAIN, 28, from, WIDE, line, sizeof line), kit_text(on, KIT_PLAIN, 28, LEFT, SOURCE_Y - (2 - i) * PASSAGE_ROW, line, l->hint);
    for (int j = 0, n = tools(k, &name); j < n; j++) kit_button(on, tool(j), name[j], KIT_FREE);
    if (s->is == SONNET_ASKS) { kit_field f = field(k, room); kit_field_draw(on, &f); return; }
    paper p = *on;
    box w = answer_box(k);
    p.clip = box_cut(on->clip, w);
    talk_draw(&s->said, &p, LEFT, w.y - s->roll.top, s->roll.top, s->roll.top + w.h), kit_bar(&p, w, s->roll.top, s->roll.rows);
}
static void stops(ink *k) {
    char hex[20];
    snprintf(hex, sizeof hex, "%016llx", (unsigned long long)k->sonnet.ask);
    line_say(&k->share.line, LINE_ASK, LINE_STOP, hex, 16);
}
static void to_the_app(ink *k) { /* the talk is given as a file is: app.h, ink_file_given() */
    char dir[120], at[160];
    const char *end = strrchr(k->set.socket, '/');
    snprintf(dir, sizeof dir, "%.*s/open", end ? (int)(end - k->set.socket) : 1, end ? k->set.socket : "."), snprintf(at, sizeof at, "%s/sonnet", dir), mkdir(dir, 0700);
    FILE *f = fopen(at, "we");
    if (f) fputs(k->sonnet.id, f), fclose(f);
    int from = k->front;
    apps_open(k, "sonnet");
    if (k->front >= 0 && from >= 0 && k->front != from) k->apps[k->front].before = from;
}
static int tapped(ink *k, int x, int y, box *changed) {
    sonnet *s = &k->sonnet;
    const char *const *name;
    char room[SONNET_LINE + 1], from[1400], title[200];
    box all[3] = {tool(0), tool(1), tool(2)};
    int i = kit_nearest(all, tools(k, &name), x, y), n = answer_n(s);
    if (s->is == SONNET_ASKS) {
        kit_field f = field(k, room);
        int at = kit_field_hit(&f, x, y);
        if (i >= 0) *changed = asks(k, ready[i], 0);
        else if (at >= 0) s->keys = 1, text_place(&s->line, at), *changed = f.at;
        return SHEET_STAYS;
    }
    if (i < 0) return SHEET_STAYS;
    if (s->is == SONNET_FAILED) *changed = asks(k, s->question, s->own);
    else if (s->is != SONNET_DONE) { if (s->ask) stops(k); }
    else if (i == 2) { to_the_app(k); return k->sheet ? SHEET_CLOSES : SHEET_STAYS; }
    else {
        source_of(&s->clip, from, sizeof from), snprintf(title, sizeof title, "%s: %.120s", s->question, s->clip.text);
        if (i) share_note(k, "Sonnet", title, from, s->raw, n); else share_copy(k, "Sonnet", title, from, s->raw, n);
    }
    return SHEET_STAYS;
}
static int touches(void *me, const gesture *g, box *changed) {
    ink *k = me;
    sonnet *s = &k->sonnet;
    double now = ink_now(k);
    box w = answer_box(k);
    if (g->what == TAP) return roll_landed(&s->roll, now) ? SHEET_STAYS : tapped(k, g->x, g->y, changed);
    if (g->what == DRAG_BEGIN) {
        roll_landed(&s->roll, now);
        s->rolls = s->is != SONNET_ASKS && box_has(w, g->x0, g->y0) && s->roll.rows > w.h && (s->roll.top > 0 || g->y < g->y0);
        if (s->rolls) roll_drag(&s->roll, g->y, 1);
    } else if (s->rolls) {
        if (g->what == DRAG || g->what == DRAG_END) roll_drag(&s->roll, g->y, 0);
        if (g->what == DRAG_END || g->what == CANCEL) s->rolls = 0, roll_lift(&s->roll, now, g->what == CANCEL ? 0 : -g->vy);
    } else if (g->what == DRAG_END && g->y - g->y0 > 80) return SHEET_CLOSES;
    return SHEET_STAYS;
}
static int turns(void *me, double now, box *changed) {
    ink *k = me;
    sonnet *s = &k->sonnet;
    int a, b;
    if (s->due && now >= s->due) { *changed = answer_changes(k, s->is); return SHEET_STAYS; }
    if (s->is == SONNET_ASKS || roll_step(&s->roll, now, &a, &b) != ROLL_MOVED) return SHEET_STAYS;
    *changed = answer_box(k);
    return roll_rests(&s->roll) ? SHEET_STAYS : SHEET_MOVES;
}
static double next(void *me) { const sonnet *s = &((ink *)me)->sonnet; return fmin(s->due ? s->due : 1e18, s->is == SONNET_ASKS ? 1e18 : roll_next(&s->roll)); }
static void closed(void *me) { ink *k = me; k->sonnet.keys = 0, k->sonnet.due = 0; }
static int writes(void *me, char *before, char *after) {
    sonnet *s = &((ink *)me)->sonnet;
    if (s->keys && before) text_near(&s->line, before, after, WIRE_TEXT / 2);
    return s->keys;
}
static int typed(void *me, const wire *m, box *changed) {
    ink *k = me;
    sonnet *s = &k->sonnet;
    char q[SONNET_LINE + 1];
    double now = ink_now(k);
    int n = (int)strlen(m->text), i = 0;
    if (s->is != SONNET_ASKS) return SHEET_STAYS;
    if (m->kind == K_NONE || m->kind == K_TEXT) text_put(&s->line, now, m->text, n);
    if (m->kind == K_DELETE) text_back(&s->line, now, m->value > 0 ? m->value : 1);
    if (m->kind == K_REPLACE) text_swap(&s->line, now, m->value, m->text, n);
    if (m->kind == K_MOVE) text_step(&s->line, m->at.x, m->at.y);
    if (m->kind == K_KEY && !strcmp(m->text, "Esc")) return SHEET_CLOSES;
    if (m->kind == K_KEY && !strcmp(m->text, "Cmd+v")) text_put(&s->line, now, k->share.clip.text, k->share.copies ? k->share.clip.n : 0);
    else if (m->kind == K_KEY) text_key(&s->line, now, m->text);
    text_read(&s->line, 0, s->line.len, q, sizeof q);
    while (q[i] == ' ') i++;
    *changed = (box){LEFT, FIELD_Y, WIDE, FIELD_H};
    if (m->kind == K_ENTER && q[i]) *changed = asks(k, q + i, 1);
    return SHEET_STAYS;
}

/* ---- the app Sonnet ---- */

static int app_of(const ink *k) { for (int i = 0; i < APPS; i++) if (k->sonnet.app[0] && k->apps[i].state == OPEN && !strcmp(k->apps[i].name, k->sonnet.app)) return i; return -1; }
static void tells(ink *k, int kind, uint64_t number, int value, const char *t, int n, int fd) {
    int i = app_of(k);
    wire m = {.what = WIRE_ASKED, .kind = kind, .id = (int32_t)(uint32_t)number, .more = (int32_t)(uint32_t)(number >> 32), .value = value};
    if (i < 0) return;
    if (n) memcpy(m.text, t, (size_t)n);
    if (wire_send(k->apps[i].sock, &m, fd)) k->apps[i].asked = -1e9;
}
static void app_asks(ink *k, const wire *m, int fd) {
    struct stat st;
    ssize_t n = fd < 0 || fstat(fd, &st) || !S_ISREG(st.st_mode) ? -1 : pread(fd, k->sonnet.parts, sizeof k->sonnet.parts, 0);
    uint64_t id = n > 0 && st.st_size == n && k->share.up ? line_put(&k->share.line, LINE_ASK, "", k->sonnet.parts, (int)n, 0) : 0;
    if (id) line_ping(&k->share.line, ink_now(k));
    tells(k, WIRE_ASK_NUMBER, id, m->id, "", 0, -1);
}
static void file_ends(sonnet *s) { if (s->file >= 0) close(s->file); s->file = -1; }
static void for_the_app(ink *k, int type, const uint8_t *d, int n, int more) { /* it can be long: so it goes on as a file without a name */
    sonnet *s = &k->sonnet;
    char name[64];
    if (s->file < 0 || type != s->file_type) {
        file_ends(s), snprintf(name, sizeof name, SHM "/ink-asked-%d", (int)getpid()), unlink(name);
        s->file = open(name, O_RDWR | O_CREAT | O_EXCL | O_CLOEXEC, 0600), s->file_type = type;
        if (s->file >= 0) unlink(name);
    }
    if (s->file >= 0 && write(s->file, d, (size_t)n) != n) file_ends(s);
    if (s->file >= 0 && !more) tells(k, type, 0, 0, "", 0, s->file), file_ends(s);
}

/* ---- from outside ---- */

static void sheet_begins(ink *k, int fd) {
    sonnet *s = &k->sonnet;
    if (s->painter) { int status; waitpid(s->painter, &status, 0), sonnet_reaped(k, s->painter); } /* the question before this one goes first, it is still ours */
    if (!s->raw || !share_reads(&s->clip, fd)) { share_word(k, "That's too much to ask about"); return; }
    unsigned salt = (unsigned)time(0);
    int f = open("/dev/urandom", O_RDONLY | O_CLOEXEC);
    if (f >= 0) { if (read(f, &salt, sizeof salt) < 0) {} close(f); }
    snprintf(s->id, sizeof s->id, "%08x", salt);
    text_set(&s->line, "", 0), s->is = s->shown = SONNET_ASKS, s->ask = 0, s->raw_n = s->keys = s->rolls = 0, s->due = 0;
    memset(&s->roll, 0, sizeof s->roll), talk_clear(&s->said);
    ink_sheet(k, &s->sheet);
}
void sonnet_hears(ink *k, int i, const wire *m, int fd) {
    sonnet *s = &k->sonnet;
    if (!m->kind) { if (i == k->front) sheet_begins(k, fd); return; }
    snprintf(s->app, sizeof s->app, "%s", k->apps[i].name);
    if (m->kind == WIRE_ASK_THIS) app_asks(k, m, fd);
    else if (m->kind == WIRE_ASK_LISTEN) tells(k, WIRE_ASK_COMPUTER, 0, here(k), "", 0, -1);
    else if (k->share.up) line_say(&k->share.line, LINE_ASK, m->kind, m->text, (int)strlen(m->text));
}
void sonnet_got(ink *k, int type, const uint8_t *d, int n, int more) {
    sonnet *s = &k->sonnet;
    if (type != LINE_PIECE) { for_the_app(k, type, d, n, more); return; }
    if (n < 12 || more) return;
    uint64_t number = get64(d);
    int at = (int)get32(d + 8);
    d += 12, n -= 12;
    if (number == s->ask && (s->is == SONNET_WAITS || s->is == SONNET_WRITES) && at >= 0 && at <= s->raw_n && at + n < SONNET_ANSWER) memcpy(s->raw + at, d, (size_t)n), s->raw_n = at + n, s->is = SONNET_WRITES, later(k);
    for (int i = 0, m; i < n; i += m) m = n - i < WIRE_TEXT ? n - i : WIRE_TEXT - 1, tells(k, LINE_PIECE, number, at + i, (const char *)d + i, m, -1);
}
static void answered(ink *k, const line_event *e) {
    sonnet *s = &k->sonnet;
    uint64_t number = e->id & ~(1ull << 63);
    int fd = number == s->ask && s->is != SONNET_ASKS ? open(e->path, O_RDONLY | O_CLOEXEC) : -1;
    ssize_t n = fd < 0 ? -1 : read(fd, s->raw, SONNET_ANSWER - 1);
    if (n >= 0) s->raw_n = (int)n, s->is = answer_n(s) ? SONNET_DONE : SONNET_FAILED, later(k);
    if (fd >= 0) close(fd);
    unlink(e->path), tells(k, WIRE_ASK_DONE, number, 0, "", 0, -1);
}
void sonnet_event(ink *k, const line_event *e) {
    sonnet *s = &k->sonnet;
    int waits = k->sheet == &s->sheet && s->is == SONNET_WAITS;
    if (e->what == LINE_HERE || e->what == LINE_AWAY) { tells(k, WIRE_ASK_COMPUTER, 0, e->what == LINE_HERE, "", 0, -1); if (waits) later(k); }
    if (e->what == LINE_JOIN) file_ends(s);
    if (e->channel != LINE_ASK) return;
    if (e->what == LINE_GOT) answered(k, e);
    if (e->what != LINE_SENT && e->what != LINE_FAILED) return;
    if (e->path && e->path[0]) unlink(e->path); /* the picture has gone along */
    if (e->what == LINE_SENT) tells(k, WIRE_ASK_SENT, e->id, 0, "", 0, -1);
    else if (e->id == s->ask) s->raw_n = snprintf(s->raw, SONNET_ANSWER, "%cThis couldn't be sent.", NO), s->is = SONNET_FAILED, later(k);
}
void sonnet_open(ink *k) {
    sonnet *s = &k->sonnet;
    s->file = -1, s->sheet = (sheet){.me = k, .open = opens, .draw = draws, .touch = touches, .turn = turns, .next = next, .closed = closed, .at = covers, .writes = writes, .typed = typed};
    if (!clip_open(&s->clip, SONNET_WORDS) || !text_open(&s->line, SONNET_LINE, TEXT_ONE_LINE) || !talk_open(&s->said, SONNET_ANSWER + SONNET_LINE)) return;
    s->raw = malloc(SONNET_ANSWER);
}
void sonnet_close(ink *k) {
    sonnet *s = &k->sonnet;
    if (s->painter) { int status; waitpid(s->painter, &status, 0), sonnet_reaped(k, s->painter); }
    file_ends(s), clip_close(&s->clip), text_close(&s->line), talk_close(&s->said), free(s->raw);
}
