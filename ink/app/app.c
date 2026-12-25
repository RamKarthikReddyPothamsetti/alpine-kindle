#include "app.h"
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

enum { PATIENCE = 30000 }; /* ms: so long an app waits for a new Ink when the old one has gone */

static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }

/* Ink may be gone at any moment. Then everything said so far is void: the app joins the next Ink and says who it is. */
static void say(ink_app *a, const wire *m) { if (a->sock >= 0 && wire_send(a->sock, m, -1) < 0) close(a->sock), a->sock = -1; }

/* The memory has no name for longer than this function: whoever dies, nothing stays behind in /dev/shm. */
static int memory_open(ink_app *a) {
    char name[64];
    snprintf(name, sizeof name, SHM "/ink-%d", (int)getpid());
    unlink(name);
    if ((a->memory_file = open(name, O_RDWR | O_CREAT | O_EXCL | O_CLOEXEC, 0600)) < 0) return -1;
    unlink(name);
    if (ftruncate(a->memory_file, WIRE_MEMORY)) return -1;
    a->memory = mmap(0, WIRE_MEMORY, PROT_READ | PROT_WRITE, MAP_SHARED, a->memory_file, 0);
    return a->memory == MAP_FAILED ? -1 : 0;
}
static paper page_paper(ink_app *a, int page) { box all = ink_all(a); return (paper){a->memory + (long)page * WIRE_PAGE, all.w, all.h, wire_stride(a->turned), all}; }

/* The one place that decides whether the page lies sideways. Nothing of a page in the other shape can be used again, nor its paper: Ink forgets that with the next FRAME, or
 * takes the new one for it. */
static void shape(ink_app *a) {
    const box none = {0, 0, 0, 0};
    int turned = a->can && a->wish;
    if (turned == a->turned) return;
    a->turned = turned, a->dirty = ink_all(a), a->behind = a->window = none, a->rows = 0;
    if (!box_empty(a->cover)) a->cover = none, a->cover_new = 1;
}
static void say_pinch(ink_app *a) { say(a, &(wire){.what = WIRE_CAN, .kind = WIRE_ZOOM, .value = !box_empty(a->pinch), .at = a->pinch}); }
/* What lies over the paper has the paper around it, so the rows there are painted into the page, too. */
static void rows_under(ink_app *a, const paper *page) {
    box part = box_cut(box_cut(a->cover, a->window), page->clip);
    if (box_empty(part) || !a->on->strip) return;
    paper p = {page->px + (long)a->window.y * page->stride, page->w, a->window.h, page->stride, part};
    p.clip.y -= a->window.y;
    kit_ground(&p, p.clip, a->place);
    a->strip_from = a->place;
    a->under = 1, a->on->strip(a, &p, a->place, a->place + a->window.h);
    a->strip_from = -1, a->under = 0;
}

/* What a tap does to the keyboard is the app's to say, but only here, in one place: Ink gets it when it changes. */
static void say_keys_tap(ink_app *a) { say(a, &(wire){.what = WIRE_CAN, .kind = WIRE_KEYS_TAP, .value = a->keys_told, .at = a->keys_free, .more = a->keys_opens}); }
static void keys_tap(ink_app *a) {
    box free = {0, 0, 0, 0};
    int opens = a->on->tap_keys ? a->on->tap_keys(a, &free) : 0, told = !box_empty(free) || opens;
    free = box_cut(free, (box){0, 0, ink_all(a).w, wire_keys_top(a->turned)});
    if (told == a->keys_told && opens == a->keys_opens && !memcmp(&free, &a->keys_free, sizeof free)) return;
    a->keys_free = free, a->keys_opens = opens, a->keys_told = told, say_keys_tap(a);
}
static void say_over(ink_app *a) { say(a, &(wire){.what = WIRE_OVER, .at = a->cover}); }
static void say_can(ink_app *a) { say(a, &(wire){.what = WIRE_CAN, .kind = WIRE_TURN, .value = a->can}); }

/* The two pages leave when the one he sees is painted: until then Ink shows them. */
static void pair_goes(ink_app *a) { if (a->pair_goes) a->pair_goes = 0, say(a, &(wire){.what = WIRE_PAPER}); }

/* Paints the hidden page and shows it. Only one page is ever on its way: until Ink has taken it, changes are collected. */
static void paint(ink_app *a) {
    keys_tap(a);
    if (!a->visible || a->waiting || a->sock < 0) return;
    if (box_empty(a->dirty)) {
        if (a->fresh) a->fresh = 0, say(a, &(wire){.what = WIRE_READY});
        return;
    }
    box b = a->dirty, old = a->behind;
    paper p = page_paper(a, !a->shown), from = page_paper(a, a->shown);
    if (old.y < b.y || old.y + old.h > b.y + b.h || old.x < b.x || old.x + old.w > b.x + b.w)
        for (int y = old.y; y < old.y + old.h; y++) memcpy(p.px + (long)y * p.stride + old.x, from.px + (long)y * p.stride + old.x, (size_t)old.w);
    p.clip = b;
    kit_marks_none(), kit_ground(&p, b, 0);
    if (a->other_look) say(a, &(wire){.what = WIRE_LOOK, .at = b}); /* back to text, until `draw` says otherwise */
    rows_under(a, &p);
    a->rich = (box){0, 0, 0, 0};
    if (a->on->draw) a->on->draw(a, &p, b);
    if (a->rows && a->window.h) kit_pure(&p, b, 0, a->rich);
    if (a->cover_new) a->cover_new = 0, say_over(a);
    a->dirty = (box){0, 0, 0, 0}, a->behind = b, a->shown = !a->shown, a->waiting = ++a->frame, a->fresh = 0, a->painted = a->turned;
    say(a, &(wire){.what = WIRE_FRAME, .id = a->frame, .kind = a->shown, .value = a->turned, .at = b});
    pair_goes(a);
}
static void strip(ink_app *a, const wire *m) {
    int from = m->at.y, to = from + m->at.h, ring = wire_ring(a->turned), wide = ink_all(a).w, stride = wire_stride(a->turned);
    if (from < 0 || to <= from || from % ring + to - from > ring || !a->on->strip || wire_lies(m->at) != a->turned) return; /* the last: it was asked before the page was turned */
    paper p = {a->memory + 2L * WIRE_PAGE + (long)(from % ring) * stride, wide, to - from, stride, {0, 0, wide, to - from}};
    kit_marks_none(), kit_ground(&p, p.clip, from);
    if (a->other_look) say(a, &(wire){.what = WIRE_LOOK, .value = 1, .at = m->at});
    a->strip_from = from, a->part = 0, a->rich = (box){0, 0, 0, 0};
    a->on->strip(a, &p, from, to);
    kit_pure(&p, p.clip, from, a->rich);
    a->strip_from = -1;
    if (a->part) { say(a, &(wire){.what = WIRE_LATER, .id = m->id, .at = {0, a->part_from, wide, a->part_to - a->part_from}}); return; }
    say(a, &(wire){.what = WIRE_FILLED, .id = m->id, .at = m->at});
}

/* The path lies as open/NAME beside Ink's socket until the app NAME takes it: a path may be longer than a message, and the app may not even run yet. */
static void given_at(const ink_app *a, const char *name, char dir[128], char at[192]) {
    const char *end = strrchr(a->socket, '/');
    snprintf(dir, 128, "%.*s/open", end ? (int)(end - a->socket) : 1, end ? a->socket : "."), snprintf(at, 192, "%s/%s", dir, name);
}
/* He is back: may he see the page as he left it, until the app has painted what is new? Yes, unless he will find another page than this one. That is so
 * after the picture for the sleep, in the other look or shape, when a file waits for the app, when most of it has changed, and when the app says so
 * (ink_leaves(), or `same`). */
static int stays(ink_app *a, const wire *m) {
    char dir[128], at[192];
    given_at(a, a->name, dir, at);
    box all = ink_all(a);
    int ok = m->kind == WIRE_AGAIN && a->frame && !a->leaves && m->more == a->dark && a->turned == a->painted && 2L * a->dirty.w * a->dirty.h < (long)all.w * all.h && access(at, F_OK) && (!a->on->same || a->on->same(a));
    a->leaves = m->kind == WIRE_NIGHT;
    return ok;
}
void ink_leaves(ink_app *a) { a->leaves = 1; }

static void talked(ink_app *a, const wire *m, int fd) { /* a long one lies in a file */
    if (!a->on->talked) return;
    if (fd < 0) { a->on->talked(a, m->kind, m->text, m->value); return; }
    char *t = mmap(0, (size_t)m->value + 1, PROT_READ, MAP_PRIVATE, fd, 0);
    if (t != MAP_FAILED) a->on->talked(a, m->kind, t, m->value), munmap(t, (size_t)m->value + 1);
}
static void goes_back(ink_app *a) { if (!a->on->back || !a->on->back(a)) ink_leave(a); }
static void hear(ink_app *a, const wire *m, int fd) {
    const ink_calls *on = a->on;
    char place[WIRE_TEXT] = "";
    switch (m->what) {
    case WIRE_SHOW:
        a->visible = a->fresh = 1;
        if (m->kind == WIRE_NEW) a->place = m->value;
        a->wish = m->at.w > m->at.h, shape(a);
        if (stays(a, m)) a->fresh = 0, say(a, &(wire){.what = WIRE_READY});
        if (m->kind == WIRE_NIGHT) a->dirty = ink_all(a);
        if (m->more != a->dark) {
            kit_use((a->dark = m->more) ? KIT_DARK : KIT_DAY), a->dirty = ink_all(a);
            if (a->window.h) say(a, &(wire){.what = WIRE_PAPER, .id = a->pair, .kind = 1, .at = a->window, .value = a->rows, .more = INK_STAY});
        }
        if (on->show) on->show(a, m->text, m->kind);
        break;
    case WIRE_HIDE:
        if (on->hide) on->hide(a, place);
        pair_goes(a), a->visible = 0, a->seen = now();
        wire saved = {.what = WIRE_SAVED, .id = m->id, .kind = a->leaves, .value = a->place};
        memcpy(saved.text, place, sizeof place);
        say(a, &saved);
        break;
    case WIRE_SHOWN: if (m->id == a->waiting) a->waiting = 0; break;
    case WIRE_WANT: strip(a, m); break;
    case WIRE_MOVED:
        if (m->kind) { if (on->moves) on->moves(a, m->value, m->more); break; }
        if (wire_lies(m->at) != a->turned) break; /* a row of the paper before the turn */
        a->place = m->value, ink_change(a, a->cover); if (on->moved) on->moved(a, a->place); break;
    case WIRE_TYPED:
        if (m->kind == TYPED_KEY && !strcmp(m->text, "Esc") && !a->own_esc) goes_back(a);
        else if (on->typed) on->typed(a, m->kind, m->value, m->at.x, m->at.y, m->text); break;
    case WIRE_TOUCH:
        if (m->kind == WIRE_DOWN) {
            a->down = m->id;
            box b = on->thing ? on->thing(a, m->at.x, m->at.y, m->value) : (box){0, 0, 0, 0};
            if (!box_empty(b)) say(a, &(wire){.what = WIRE_PRESSED, .id = m->id, .value = m->value >= 0, .at = b});
        } else if (m->kind == WIRE_TAP && on->tapped) on->tapped(a, m->at.x, m->at.y, m->value);
        else if (m->kind == WIRE_HOLD && on->held) on->held(a, m->at.x, m->at.y, m->value);
        else if (m->kind == WIRE_KEYS_ASK) { if (on->keys_asked) on->keys_asked(a, m->value); }
        else if (m->kind == WIRE_BACK) goes_back(a);
        else if (on->other) on->other(a, m);
        break;
    case WIRE_CLIP: if (on->clip && fd >= 0) on->clip(a, fd); break;
    case WIRE_ARRIVED: if (on->arrived) on->arrived(a, m->text); break;
    case WIRE_CANNOT: a->no_power |= m->kind == WIRE_POWER; break;
    case WIRE_SEND: if (on->send) on->send(a, m->id); else ink_send(a, m->id, &(ink_seen){0}); break;
    case WIRE_RANG: if (on->rang) on->rang(a, m->id, (long)(uint32_t)m->value, m->text); break;
    case WIRE_ASKED: if (on->asked) on->asked(a, m); break;
    case WIRE_TALKED: talked(a, m, fd); break;
    case WIRE_CLOCK: if (on->clock) on->clock(a, m->kind, m->value, m->more, m->at); break;
    case WIRE_QUIT: a->over = 1; break;
    case WIRE_PING: say(a, &(wire){.what = WIRE_PONG, .id = m->id}); break;
    default: break; /* a newer Ink says things we do not know yet */
    }
}

static void say_paper(ink_app *a, int all_new, int place) { say(a, &(wire){.what = WIRE_PAPER, .id = a->pair, .kind = all_new, .at = a->window, .value = a->rows, .more = place}); }
static int join(ink_app *a) {
    a->in.n = 0, a->waiting = 0, a->no_power = 0;
    if ((a->sock = wire_socket(a->socket, 0)) < 0) return -1;
    wire m = {.what = WIRE_HELLO, .id = WIRE_VERSION, .kind = a->frame ? 1 + a->visible : 0, .value = a->on->other != 0, .more = a->visible ? 0 : (int)(now() - a->seen)};
    memcpy(m.text, a->name, sizeof a->name);
    if (wire_send(a->sock, &m, a->memory_file)) { close(a->sock), a->sock = -1; return -1; }
    if (a->can) say_can(a);
    if (a->own_edge) ink_own_edge(a, 1);
    if (a->pen) ink_pen(a, 1);
    if (!box_empty(a->pinch)) say_pinch(a);
    if (!box_empty(a->twice[0]) || !box_empty(a->twice[1])) ink_can_double(a, a->twice[0], a->twice[1]);
    if (a->keys_told) say_keys_tap(a);
    if (a->keys) say(a, &a->typed);
    if (a->on->moves) say(a, &(wire){.what = WIRE_CAN, .kind = WIRE_FAR, .value = 1});
    if (!box_empty(a->cover)) say_over(a);
    if (!a->frame) return 0;
    if (a->window.h) say_paper(a, 1, a->place); /* a new Ink: it finds the page as it was, and asks for the paper once more */
    if (a->painted == a->turned) say(a, &(wire){.what = WIRE_FRAME, .id = a->waiting = ++a->frame, .kind = a->shown, .value = a->painted, .at = wire_page(a->painted)}); /* else it has just been turned, and the new page comes at once */
    if (!box_empty(a->film)) ink_film(a, a->film_id, a->film, a->fields);
    if (a->half) ink_talk(a, a->half, 0, ""); /* the new Ink does not know yet whom to tell that the computer is there; then the app says there who it is, as at the start */
    return 0;
}

int ink_run(ink_app *a, const ink_calls *on, void *me) {
    const char *name = getenv("INK_APP"), *path = getenv("INK_SOCKET");
    memset(a, 0, sizeof *a);
    a->on = on, a->me = me, a->sock = a->strip_from = -1, a->dirty = ink_all(a);
    for (int i = 0; i < 4; i++) a->watch[i] = -1;
    snprintf(a->name, sizeof a->name, "%s", name ? name : "?");
    snprintf(a->socket, sizeof a->socket, "%s", path ? path : WIRE_SOCKET);
    signal(SIGPIPE, SIG_IGN);
    kit_open(getenv("INK_FONTS") ? getenv("INK_FONTS") : "/root/chalk/fonts");
    if (memory_open(a) || join(a)) { fprintf(stderr, "%s: no memory or no Ink: %s\n", a->name, strerror(errno)); return 1; }
    for (double lost = 0; !a->over;) {
        paint(a);
        if (a->sock < 0) { /* Ink has gone. The next one is there in a moment */
            if (!lost) lost = now();
            if (now() - lost > PATIENCE) break;
            if (join(a)) poll(0, 0, 100);
            continue;
        }
        lost = 0;
        struct pollfd p[5] = {{a->sock, POLLIN, 0}};
        for (int i = 0; i < 4; i++) p[i + 1] = (struct pollfd){a->watch[i], POLLIN, 0};
        double left = a->alarm ? a->alarm - now() : 1e9;
        poll(p, 5, a->alarm ? left > 0 ? (int)left + 1 : 0 : -1);
        if (a->alarm && now() >= a->alarm) { a->alarm = 0; if (on->timer) on->timer(a); }
        for (int i = 0; i < 4; i++) if (p[i + 1].revents && a->watch[i] == p[i + 1].fd && on->readable) on->readable(a, a->watch[i]);
        wire m;
        for (int fd, got; p[0].revents && a->sock >= 0 && !a->over && (got = wire_take(a->sock, &a->in, &m, &fd, 0));) {
            if (got < 0) close(a->sock), a->sock = -1;
            else hear(a, &m, fd);
            if (fd >= 0) close(fd);
        }
    }
    if (on->quit) on->quit(a);
    if (a->sock >= 0) close(a->sock);
    return a->over ? 0 : 1;
}

void ink_can_turn(ink_app *a, int can) { if (a->can != !!can) a->can = !!can, say_can(a), shape(a); }
void ink_can_pinch(ink_app *a, box part) { a->pinch = box_cut(part, ink_all(a)), say_pinch(a); }
void ink_change(ink_app *a, box part) { a->dirty = box_join(a->dirty, box_cut(part, ink_all(a))); }
static void place_set(ink_app *a, int place) { /* where there are rows */
    int last = a->rows - a->window.h;
    a->place = place > last ? last : place;
    if (a->place < 0) a->place = 0;
}
void ink_paper(ink_app *a, box window, int rows, int place) {
    a->window = box_cut((box){0, window.y, WIRE_H, window.h}, ink_all(a)), a->rows = rows;
    if (place != INK_STAY) a->place = place;
    else if (a->window.h) place_set(a, a->place); /* Ink does the same with the place it has */
    say_paper(a, 1, place), ink_change(a, a->cover); /* to stay is Ink's business: his finger may have moved it meanwhile */
}
void ink_grow(ink_app *a, int rows) { a->rows = rows, say_paper(a, 0, INK_STAY), ink_change(a, a->cover); }
void ink_pair(ink_app *a, int bar, int place) {
    const box all = ink_all(a);
    pair_goes(a);
    a->window = (box){0, bar, all.w, all.h - bar}, a->rows = 2 * a->window.h, a->place = place, a->pair = 1, say_paper(a, 0, place);
}
void ink_pair_go(ink_app *a, int place) { say(a, &(wire){.what = WIRE_PAPER, .kind = 2, .at = a->window, .more = place}); }
void ink_pair_ends(ink_app *a) { a->window = (box){0, 0, 0, 0}, a->rows = a->place = a->pair = 0, a->pair_goes = 1, ink_change(a, ink_all(a)); }
void ink_go(ink_app *a, int place) {
    place_set(a, place);
    say_paper(a, 0, a->place), ink_change(a, a->cover);
}
void ink_over(ink_app *a, box b) {
    box old = a->cover;
    a->cover = box_cut(b, ink_all(a)), a->cover_new = 1;
    ink_change(a, old), ink_change(a, a->cover);
}
void ink_rows(ink_app *a, int from, int to) { say(a, &(wire){.what = WIRE_STALE, .at = {0, from, ink_all(a).w, to - from}}), ink_change(a, a->cover); }
void ink_part(ink_app *a, int from, int to) { if (!a->under) a->part = 1, a->part_from = from, a->part_to = to > from ? to : from; }
void ink_pressed(ink_app *a, box b, int in_rows) { if (!box_empty(b)) say(a, &(wire){.what = WIRE_PRESSED, .id = a->down, .value = in_rows, .at = b}); }
void ink_pen(ink_app *a, int on) { a->pen = !!on, say(a, &(wire){.what = WIRE_CAN, .kind = WIRE_PEN, .value = a->pen}); }
void ink_own_esc(ink_app *a, int own) { a->own_esc = own; }
void ink_own_edge(ink_app *a, int own) { a->own_edge = own, say(a, &(wire){.what = WIRE_CAN, .kind = WIRE_EDGE, .value = own}); }
void ink_look(ink_app *a, int look, box part) {
    if (look != INK_TEXT) a->rich = box_join(a->rich, part);
    a->other_look = 1;
    if (a->strip_from >= 0) part.y += a->strip_from;
    say(a, &(wire){.what = WIRE_LOOK, .kind = look, .value = a->strip_from >= 0, .at = part});
}
void ink_keys(ink_app *a, int kind, const char *before, const char *after) {
    a->keys = kind;
    wire m = {.what = WIRE_KEYS, .kind = kind};
    int b = (int)strlen(before), most = (WIRE_TEXT - 1) / 2; /* what is nearest to the cursor */
    if (b > most) for (before += b - most, b = most; b && (*before & 0xC0) == 0x80; before++) b--;
    m.value = b;
    snprintf(m.text, sizeof m.text, "%s%s", before, after);
    a->typed = m, say(a, &m);
}
/* Longer than a message: it goes along as a file without a name. */
static int hand_over(ink_app *a, wire m, const void *b, int n) {
    char name[64];
    snprintf(name, sizeof name, SHM "/ink-%d-clip", (int)getpid());
    unlink(name);
    int fd = open(name, O_RDWR | O_CREAT | O_EXCL | O_CLOEXEC, 0600), good = fd >= 0 && write(fd, b, (size_t)n) == n && a->sock >= 0 && !wire_send(a->sock, &m, fd);
    if (fd >= 0) close(fd), unlink(name);
    return good;
}
int  ink_copy(ink_app *a, const void *clip, int n) { return hand_over(a, (wire){.what = WIRE_COPY}, clip, n); }
int  ink_share(ink_app *a, const void *clip, int n, int more) { return hand_over(a, (wire){.what = WIRE_SHARE, .more = more}, clip, n); }
int  ink_ask(ink_app *a, const void *clip, int n) { return hand_over(a, (wire){.what = WIRE_ASK}, clip, n); }
int  ink_ask_this(ink_app *a, const void *parts, int n) { return hand_over(a, (wire){.what = WIRE_ASK, .kind = WIRE_ASK_THIS, .id = 1}, parts, n); }
void ink_send(ink_app *a, int id, const ink_seen *s) { /* title, from and missing with a 0 behind each, then the two texts */
    const char *part[] = {s->title ? s->title : "", s->from ? s->from : "", s->missing ? s->missing : "", s->seen, s->text};
    size_t n[] = {strlen(part[0]) + 1, strlen(part[1]) + 1, strlen(part[2]) + 1, (size_t)s->seen_n, (size_t)s->text_n}, all = 0;
    char *b = malloc(n[0] + n[1] + n[2] + n[3] + n[4]);
    for (int i = 0; b && i < 5; all += n[i++]) if (n[i]) memcpy(b + all, part[i], n[i]);
    wire m = {.what = WIRE_SENDS, .id = id, .at = s->secret, .value = s->seen_n, .more = s->text_n};
    if (!b || !hand_over(a, m, b, (int)all)) m.value = m.more = 0, say(a, &m); /* no room: the picture goes alone */
    free(b);
}
void ink_share_file(ink_app *a, const char *path, const char *name, int more) {
    wire m = {.what = WIRE_SHARE, .kind = 1, .more = more};
    snprintf(m.text, sizeof m.text, "%s\n%s", path, name), say(a, &m);
}
void ink_ring(ink_app *a, int id, long when, const char *text) {
    wire m = {.what = WIRE_DUE, .kind = when ? 0 : 1, .id = id, .value = (int32_t)(uint32_t)when};
    snprintf(m.text, sizeof m.text, "%.95s", text ? text : ""), say(a, &m);
}
void ink_set(ink_app *a, int what, int value) { say(a, &(wire){.what = WIRE_SET, .kind = what, .value = value}); }
int  ink_saver(const ink_app *a) { char at[128]; const char *end = strrchr(a->socket, '/'); snprintf(at, sizeof at, "%.*s/saver", end ? (int)(end - a->socket) : 1, end ? a->socket : "."); return !access(at, F_OK); }
void ink_film(ink_app *a, int id, box part, int fields) { a->film = part, a->film_id = id, a->fields = fields, say(a, &(wire){.what = WIRE_FILM, .id = id, .kind = fields, .value = a->turned, .at = part}); }
void ink_film_stands(ink_app *a) { say(a, &(wire){.what = WIRE_FILM, .id = a->film_id}); }
void ink_talk(ink_app *a, int channel, int type, const char *text) { a->half = channel; wire m = {.what = WIRE_TALK, .kind = type, .value = channel}; snprintf(m.text, sizeof m.text, "%s", text), say(a, &m); }
void ink_can_double(ink_app *a, box one, box other) { a->twice[0] = one, a->twice[1] = other; for (int i = 0; i < 2; i++) say(a, &(wire){.what = WIRE_CAN, .kind = WIRE_TWICE, .id = i, .value = !box_empty(a->twice[i]), .at = a->twice[i]}); }
void ink_open_app(ink_app *a, const char *name) { wire m = {.what = WIRE_OPEN}; snprintf(m.text, sizeof m.text, "%s", name), say(a, &m); }
int ink_open_file(ink_app *a, const char *name, const char *path) {
    char dir[128], at[192], part[200];
    given_at(a, name, dir, at), snprintf(part, sizeof part, "%s.part", at), mkdir(dir, 0700);
    int fd = open(part, O_WRONLY | O_CREAT | O_TRUNC | O_NOFOLLOW | O_CLOEXEC, 0600), n = (int)strlen(path), good = fd >= 0 && write(fd, path, (size_t)n) == n;
    if (fd >= 0) good &= !close(fd);
    if (!good || rename(part, at)) return unlink(part), 0;
    return ink_open_app(a, name), 1;
}
int ink_file_given(ink_app *a, char *path, int room) {
    char dir[128], at[192];
    given_at(a, a->name, dir, at);
    int fd = open(at, O_RDONLY | O_NOFOLLOW | O_CLOEXEC), n = fd < 0 ? 0 : (int)read(fd, path, (size_t)room);
    if (fd >= 0) close(fd), unlink(at);
    if (n < 1 || n >= room) return 0; /* longer than the app can take: as if there were none */
    return path[n] = 0, 1;
}
void ink_system(ink_app *a, int what) { say(a, &(wire){.what = WIRE_SYSTEM, .kind = what}); }
void ink_leave(ink_app *a) { say(a, &(wire){.what = WIRE_LEAVE}); }
void ink_timer(ink_app *a, int ms) { a->alarm = ms < 0 ? 0 : now() + ms; }
void ink_watch(ink_app *a, int fd, int on) {
    for (int i = 0; i < 4; i++) if (a->watch[i] == (on ? -1 : fd)) { a->watch[i] = on ? fd : -1; return; }
}
