#include <fcntl.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include "ink.h"
enum { CLIP_ROOM = TEXT_MOST + 8192, SENDS_MS = 700, WORD_MS = 1500, WAITS_MS = 2500, SENDING_MS = 60000, NAME_MOST = 80 };

/* ---- the word beside his finger ---- */

static box word_at(ink *k) { /* on the page as it lies now */
    paper p = ink_paper(k, k->work);
    p.clip = (box){0, 0, 0, 0}; /* only measured: nothing may be painted */
    return k->share.word.says[0] ? kit_words(&p, k->share.word.says, k->share.word.x, k->share.word.y) : p.clip;
}
static void word_say(ink *k, const char *says, double until) {
    box old = word_at(k);
    snprintf(k->share.word.says, sizeof k->share.word.says, "%s", says), k->share.word.until = until;
    if (!k->due && !k->cards && !k->night && !k->old) view_show(k, box_join(old, word_at(k)), VIEW_RESTS);
}
void share_draw(const ink *k, paper *p) { if (k->share.word.says[0] && k->share.word.app == k->front) kit_words(p, k->share.word.says, k->share.word.x, k->share.word.y); }
static void word_turn(ink *k, double now) {
    if (k->share.word.says[0] && (now >= k->share.word.until || k->share.word.app != k->front)) word_say(k, "", 0);
    if (!k->share.word.id || k->share.word.says[0] || now < k->share.word.since + SENDS_MS) return;
    if (k->share.up && k->share.line.here) word_say(k, "Sending", now + SENDING_MS);
    else k->share.word.id = 0, word_say(k, "Waiting for your computer", now + WAITS_MS);
}
static void cannot(ink *k) { k->share.word.id = 0, word_say(k, "Couldn't be sent", ink_now(k) + WAITS_MS); }
void share_goes(ink *k, int app, uint64_t id, int x, int y) {
    word_say(k, "", 0);
    k->share.word.id = id, k->share.word.app = app, k->share.word.since = ink_now(k), k->share.word.x = x, k->share.word.y = y < 220 ? 280 : y; /* not over the header, nor over whoever sits on it */
    if (!id) cannot(k);
}
static void word_begins(ink *k, int app, uint64_t id) { share_goes(k, app, id, k->finger.tapped_x, k->finger.tapped_y); }
void share_went(ink *k, uint64_t was, uint64_t id) { if (!id) cannot(k); else if (k->share.word.id == was) k->share.word.id = id; }

#ifdef __APPLE__
#define st_mtim st_mtimespec
#endif
/* ---- the clipboard ---- */

char *share_whole(int fd, int most, int *n) { /* a file whole, from its beginning; 0: too long, or not to be read. Yours to free */
    struct stat s;
    char *b = 0;
    if (fd < 0 || fstat(fd, &s) || !S_ISREG(s.st_mode) || s.st_size > most || !(b = malloc((size_t)s.st_size + 1))) return 0;
    for (*n = 0; *n < s.st_size;) {
        ssize_t r = pread(fd, b + *n, (size_t)(s.st_size - *n), *n);
        if (r <= 0) { free(b); return 0; }
        *n += (int)r;
    }
    return b;
}
static int put_file(const char *path, const char *b, int n) { /* in memory, so it takes no time; whole or not at all, because apps may be reading the old one */
    char new[300];
    snprintf(new, sizeof new, "%s.new", path);
    int fd = open(new, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600), good = fd >= 0 && write(fd, b, (size_t)n) == n;
    if (fd >= 0) good &= !close(fd);
    return good && !rename(new, path);
}
void share_shows(ink *k, int i) {
    app *a = &k->apps[i];
    if (!k->share.copies || a->clip == k->share.copies || a->sock < 0 || a->state != OPEN) return;
    int fd = open(k->set.clip, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return;
    if (wire_send(a->sock, &(wire){.what = WIRE_CLIP}, fd)) a->asked = -1e9;
    else a->clip = k->share.copies;
    close(fd);
}
static int other_file(ink *k) { /* is the clipboard another file than the one we know? From now on we know it */
    struct stat s;
    if (!k->set.clip || stat(k->set.clip, &s)) return 0;
    const long long is[2] = {(long long)s.st_ino, (long long)s.st_mtim.tv_sec * 1000000000 + s.st_mtim.tv_nsec};
    const int other = memcmp(is, k->share.file, sizeof is) != 0;
    memcpy(k->share.file, is, sizeof is);
    return other;
}
void share_again(ink *k) { if (other_file(k)) k->share.copies++; } /* he copied something in an old app: the others hear of it when he sees them. The computer has it already */
static int copied(ink *k, int app, const char *b, int n) { /* app: it knows already; -1: it came from the computer */
    if (!put_file(k->set.clip, b, n)) return 0;
    other_file(k), k->share.copies++;
    if (app >= 0) k->apps[app].clip = k->share.copies;
    if (k->front >= 0) share_shows(k, k->front);
    return 1;
}
static void given_out(ink *k, int app, const char *b, int n) { /* share.clip, and the same as a file: to every app and to the computer */
    const text_clip *c = &k->share.clip;
    char big[300];
    if (!copied(k, app, b, n) || !k->share.up) return;
    snprintf(big, sizeof big, "%s.text", k->set.clip);
    if (c->n <= LINE_SMALL) line_put(&k->share.line, LINE_CLIP, "", c->text, c->n, 0);
    else if (put_file(big, c->text, c->n)) line_put(&k->share.line, LINE_CLIP, "", 0, 0, big); /* if he copies again before it went, the newer text goes: that is what a clipboard is */
}
static void from_app(ink *k, int i, int fd) {
    int n;
    char *b = k->set.clip ? share_whole(fd, CLIP_ROOM, &n) : 0;
    if (b && clip_read(&k->share.clip, b, n)) given_out(k, i, b, n); else ink_log(k, "copied nonsense", k->apps[i].name, 0);
    free(b);
}
void share_copy(ink *k, const char *app, const char *title, const char *from, const char *text, int n) {
    char *b = k->set.clip ? malloc(CLIP_ROOM) : 0;
    int good = b && clip_set(&k->share.clip, app, title, from, time(0), text, n, "", 0, "", 0) && (n = clip_write(&k->share.clip, b, CLIP_ROOM)) <= CLIP_ROOM;
    if (good) given_out(k, -1, b, n);
    free(b), share_word(k, good ? "Copied" : "Couldn't be copied");
}
int share_reads(text_clip *c, int fd) { int n; char *b = share_whole(fd, CLIP_ROOM, &n); int good = b && clip_read(c, b, n); free(b); return good; }
int share_pasted(ink *k, const char *text, int n) {
    char *b = k->set.clip ? malloc(CLIP_ROOM) : 0;
    int good = b && clip_set(&k->share.clip, "", "", "From your computer", time(0), text, n, "", 0, "", 0) && (n = clip_write(&k->share.clip, b, CLIP_ROOM)) <= CLIP_ROOM && copied(k, -1, b, n);
    free(b);
    return good;
}
static void from_computer(ink *k, const char *path) {
    int fd = open(path, O_RDONLY | O_CLOEXEC), n;
    char *text = share_whole(fd, TEXT_MOST, &n);
    if (text) share_pasted(k, text, n);
    if (fd >= 0) close(fd);
    free(text);
}

/* ---- share ---- */

void share_line(char *out, size_t room, const char *s) { /* cut between two letters */
    size_t n = strlen(s);
    if (n >= room) for (n = room - 1; n && (s[n] & 0xC0) == 0x80; n--) {}
    for (size_t i = 0; i < n; i++) out[i] = (unsigned char)s[i] < ' ' ? ' ' : s[i];
    out[n] = 0;
}
/* Words become a note in Markdown, as `alpine sharerun` of v1.0 writes them: his agents on the computer know that form. */
static uint64_t note_of(ink *k, const text_clip *c) {
    int h;
    char title[NAME_MOST], name[LINE_NAME], when[24], *out = k->share.note;
    time_t t = time(0);
    share_line(title, sizeof title, c->title[0] ? c->title : "Text");
    strftime(when, sizeof when, "%Y-%m-%d %H:%M", localtime(&t));
    h = snprintf(out, sizeof k->share.note, "# %s\n\n- kind: text\n- app: %s\n%s%s%s- time: %s\n\n---\n\n", title, c->app, c->from[0] ? "- source: " : "", c->from, c->from[0] ? "\n" : "", when);
    if (h + c->n + 1 > (int)sizeof k->share.note) return 0;
    memcpy(out + h, c->text, (size_t)c->n), h += c->n;
    if (out[h - 1] != '\n') out[h++] = '\n';
    when[13] = '.', snprintf(name, sizeof name, "%s %s.md", when, title);
    return line_put(&k->share.line, LINE_FILE, name, out, h, 0);
}
static uint64_t share_file(ink *k, const char *text) { /* "path\nname" */
    char path[WIRE_TEXT], name[LINE_NAME], *end;
    snprintf(path, sizeof path, "%s", text);
    if ((end = strchr(path, '\n'))) *end = 0;
    share_line(name, sizeof name, end && end[1] ? end + 1 : strrchr(path, '/') ? strrchr(path, '/') + 1 : path);
    return path[0] == '/' && !access(path, R_OK) ? line_put(&k->share.line, LINE_FILE, name, 0, 0, path) : 0;
}
void share_hears(ink *k, int i, const wire *m, int fd) {
    if (m->what == WIRE_COPY) { from_app(k, i, fd); return; }
    uint64_t id = !k->share.up ? 0 : m->kind ? share_file(k, m->text) : share_reads(&k->share.clip, fd) ? note_of(k, &k->share.clip) : 0;
    if (!id || !m->more) word_begins(k, i, id); /* several at once: one word, for the last of them */
    ink_log(k, id ? "shares" : "could not share", k->apps[i].name, m->kind);
}
void share_note(ink *k, const char *app, const char *title, const char *from, const char *text, int n) {
    word_begins(k, k->front, k->share.up && clip_set(&k->share.clip, app, title, from, time(0), text, n, "", 0, "", 0) ? note_of(k, &k->share.clip) : 0);
}
void share_word(ink *k, const char *says) { word_begins(k, k->front, 1), k->share.word.id = 0, word_say(k, says, ink_now(k) + WORD_MS); }

/* ---- the line ---- */

static int got(void *me, int channel, int type, const uint8_t *d, int n, int more) {
    if (near_holds(me, channel)) return 1;
    if (channel == LINE_KEYS) typing_computer(me, type, d, n, more);
    else if (channel == LINE_ASK) sonnet_got(me, type, d, n, more);
    else if (channel == LINE_FILM) film_hears(me, type, d, n, more);
    else if (channel == LINE_PAGE) half_hears(me, channel, type, d, n, more);
    return 1;
}
static void arrived(ink *k, const char *path) { /* every open app hears it, not only the one he sees */
    wire m = {.what = WIRE_ARRIVED};
    snprintf(m.text, sizeof m.text, "%.*s", (int)(strrchr(path, '/') ? strrchr(path, '/') - path : 0), path);
    for (int i = 0; i < APPS; i++) if (k->apps[i].state == OPEN) apps_say(k, i, m);
}
static void happened(void *me, const line_event *e) {
    ink *k = me;
    double now = ink_now(k);
    if (e->what == LINE_HERE || e->what == LINE_AWAY) ink_log(k, e->what == LINE_HERE ? "the computer is here" : "no computer", "line", 0);
    sonnet_event(k, e), sight_event(k, e);
    if (e->what == LINE_JOIN) k->typing.takes = -1, k->typing.pasted = 0;
    if (e->what == LINE_JOIN || e->what == LINE_AWAY) film_line(k), mouse_gone(k);
    half_line(k, e->what);
    if (e->what == LINE_GOT && e->channel == LINE_CLIP) from_computer(k, e->path);
    if (e->what == LINE_GOT && e->channel == LINE_FILE) arrived(k, e->path);
    if (!e->id || e->id != k->share.word.id) return;
    const char *says = e->what == LINE_SENT ? "Sent" : e->what == LINE_FAILED ? "Couldn't be sent" : e->what == LINE_WAITS ? "Your computer is full" : 0;
    if (says) k->share.word.id = 0, word_say(k, says, now + (e->what == LINE_SENT ? WORD_MS : WAITS_MS));
}
void share_open(ink *k) {
    share *s = &k->share;
    if (!k->set.clip || !clip_open(&s->clip, TEXT_MOST)) { k->set.clip = 0; return; }
    s->copies = other_file(k); /* the clipboard of the Ink before this one */
    if (!k->set.line) return;
    s->up = !line_open(&s->line, &(line_rules){.me = k, .got = got, .event = happened, .port = k->set.port, .state = k->set.line, .files = k->set.files}, ink_now(k));
    if (!s->up) ink_log(k, "no line: is another Ink running?", "line", 0);
}
void   share_close(ink *k) { if (k->share.up) line_close(&k->share.line); if (k->set.clip) clip_close(&k->share.clip); }
int    share_fds(const ink *k, struct pollfd p[4]) { return k->share.up ? line_fds(&k->share.line, p) : 0; }
void   share_turn(ink *k, double now) { if (k->share.up) line_turn(&k->share.line, now), typing_told(k), half_turn(k); if (k->share.word.id || k->share.word.says[0]) word_turn(k, now); }
double share_next(const ink *k) {
    double t = k->share.up ? line_next(&k->share.line) : 1e18;
    if (k->share.word.says[0]) t = fmin(t, k->share.word.until);
    else if (k->share.word.id) t = fmin(t, k->share.word.since + SENDS_MS);
    return t;
}
