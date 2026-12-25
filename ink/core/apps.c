/* apps.c: starting apps, listening to them, ending them. An app may crash, hang or talk nonsense at any moment: then it goes, and he is back at Home. */
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdlib.h>
#include <string.h>
#ifdef __linux__
#include <sys/prctl.h>
#endif
#include <sys/resource.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include "ink.h"

static int is_home(const ink *k, int i) { return !strcmp(k->apps[i].name, k->set.home); }
static int find(const ink *k, const char *name) {
    for (int i = 0; i < APPS; i++) if (k->apps[i].state != FREE && !strcmp(k->apps[i].name, name)) return i;
    return -1;
}

/* ---- his place in each app: one small file each, so it outlives the app, Ink and a restart ---- */

static void place_path(const ink *k, const char *name, const char *end, char out[300]) { snprintf(out, 300, "%s/%s%s", k->set.places, name, end); }
static void place_put(ink *k, const app *a, int row, const char *text) { /* the row; then the app's own words */
    const char *name = a->name;
    char at[300], hidden[300];
    place_path(k, name, "", at), place_path(k, name, ".new", hidden);
    FILE *f = fopen(hidden, "w");
    if (!f) { ink_log(k, "his place cannot be kept", name, errno); return; }
    fprintf(f, "%d\n%s", row, text);
    if (fclose(f) || rename(hidden, at)) ink_log(k, "his place cannot be kept", name, errno); /* no fsync: Ink must not wait for the disk here. Before a sleep everything is written through */
}
static int place_get(const ink *k, app *a, wire *m) {
    char at[300], line[32];
    place_path(k, a->name, "", at);
    FILE *f = fopen(at, "r");
    if (!f) return 0;
    int ok = fgets(line, sizeof line, f) && sscanf(line, "%d", &m->value) == 1;
    if (ok) m->text[fread(m->text, 1, WIRE_TEXT - 1, f)] = 0;
    fclose(f);
    return ok;
}

/* ---- the end of an app ---- */

static void out_of_order(ink *k, int i) {
    int n = 0;
    for (int j = 0; j < k->many; j++) if (k->order[j] != i) k->order[n++] = k->order[j];
    k->many = n;
    n = look_cards_on(k->turned);
    if (k->cards_page * n >= k->many) k->cards_page = k->many ? (k->many - 1) / n : 0;
}
static void forget(ink *k, int i) {
    out_of_order(k, i), k->apps[i] = (app){.state = FREE, .sock = -1, .memory = -1};
    for (int j = 0; j < APPS; j++) if (k->apps[j].before == i) k->apps[j].before = -1;
    if (k->old_from == i) k->old_from = -1;
}
static void stop(const app *a) { if (a->pid > 1 && (a->sock >= 0 || a->state == STARTING)) if (kill(-a->pid, SIGKILL)) kill(a->pid, SIGKILL); } /* only while it is surely still this program; with everything it started */
/* It has gone, or it has to go now. */
static void start(ink *k, const char *name, const char *program, int i);
static int listed(ink *k, const char *name, int *old, char program[200]);
static void lost(ink *k, int i, const char *why) {
    app *a = &k->apps[i];
    double now = ink_now(k);
    int home = is_home(k, i), front = k->front == i;
    ink_log(k, why, a->name, (long)(now - a->since));
    stop(a);
    if (a->sock >= 0) close(a->sock);
    if (a->memory >= 0) close(a->memory);
    if (a->state != LEAVING && a->placed && !a->whole) { /* it never got its page done: perhaps the place kills it. The next start is a fresh one */
        char at[300];
        place_path(k, a->name, "", at), unlink(at);
    }
    const int wanted = k->wants == i;
    char name[sizeof a->name];
    memcpy(name, a->name, sizeof name);
    a->sock = a->memory = -1, a->pid = 0;
    if (a->state == LEAVING && a->keep) a->state = KEPT;
    else forget(k, i);
    if (k->back_to == i) k->back_to = -1;
    film_gone(k, i), sight_gone(k, i);
    if (front) k->front = -1;
    if (home) {
        k->home_falls = now - k->home_at < 5000 ? k->home_falls + 1 : 1;
        if (k->home_falls >= 5) k->code = 1; /* without Home there is nothing to stand on: starter.c counts this */
    }
    char program[200];
    int old;
    if (wanted) apps_open(k, name);
    else if (front) apps_home(k);
    else if (home && listed(k, k->set.home, &old, program) && !old) start(k, k->set.home, program, i); /* behind what he is looking at */
    else if (k->cards) k->due = now; /* one card less */
}
void apps_quit(ink *k, int i, int keep) {
    app *a = &k->apps[i];
    if (a->state == KEPT) { if (!keep) forget(k, i); return; }
    if (a->state == STARTING || a->sock < 0) { lost(k, i, "ended before it was ready"); return; }
    if (keep) view_keep(k, i);
    a->state = LEAVING, a->keep = keep, a->since = ink_now(k);
    if (!keep) out_of_order(k, i);
    apps_say(k, i, (wire){.what = WIRE_QUIT});
}

/* ---- to and from the front ---- */

enum { HEARD = -1 }; /* the number of the PING behind each MOVED. zoom.c counts its own up from 1, and all others are 0 */
void apps_moved(ink *k, int i) {
    app *a = &k->apps[i];
    const int end = roll_end(&a->paper);
    if (!a->paper.seen || (a->told == end && a->goal < 0)) return;
    a->told = end, a->goal = -1, a->unheard++;
    apps_say(k, i, (wire){.what = WIRE_MOVED, .at = a->paper.window, .value = end}), apps_ask(k, i, (wire){.what = WIRE_PING, .id = HEARD});
}
void apps_behind(ink *k, int i) {
    app *a = &k->apps[i];
    roll *r = &a->paper;
    if (r->run.on || r->finger) roll_to(r, r->top);
    a->used = ink_now(k);
    if (a->state != OPEN) return;
    apps_moved(k, i);
    a->saved = 0, apps_ask(k, i, (wire){.what = WIRE_HIDE});
}
int apps_unsaved(const ink *k) {
    int n = 0;
    for (int i = 0; i < APPS; i++) n |= i != k->front && (k->apps[i].state == OPEN || k->apps[i].state == LEAVING) && !k->apps[i].is_new && !k->apps[i].saved;
    return n;
}
void apps_from(ink *k, int i) {
    const int to = k->front;
    if (i < 0 || to < 0 || i == to) return;
    for (int j = i; j >= 0; j = k->apps[j].before) if (k->apps[j].before == to) { k->apps[j].before = k->apps[to].before; break; } /* the way to it came from there: cut out, or Back would go round for ever */
    k->apps[to].before = i;
}
void apps_leave(ink *k, int i) {
    const int to = k->apps[i].before;
    if (to >= 0 && to != i && k->apps[to].state == OPEN) apps_go(k, to, 1);
    else apps_home(k);
}

void apps_give(ink *k, int i, wire m, int fd) {
    if (k->apps[i].sock >= 0 && wire_send(k->apps[i].sock, &m, fd)) k->apps[i].asked = -1e9; /* it has not read hundreds of messages: apps_look() ends it */
}
void apps_say(ink *k, int i, wire m) { apps_give(k, i, m, -1); }
void apps_ask(ink *k, int i, wire m) {
    if (!k->apps[i].asked) k->apps[i].asked = ink_now(k);
    apps_say(k, i, m);
}
void apps_settle(ink *k, int i) {
    if (i < 0 || is_home(k, i) || k->apps[i].state == LEAVING || (k->many && k->order[0] == i)) return;
    out_of_order(k, i);
    memmove(k->order + 1, k->order, (size_t)k->many++ * sizeof *k->order);
    k->order[0] = i;
}
void apps_show(ink *k, int i) {
    app *a = &k->apps[i];
    wire m = {.what = WIRE_SHOW, .kind = k->night ? WIRE_NIGHT : WIRE_AGAIN, .id = WIRE_VERSION, .more = k->dark};
    a->goal = -1;
    if (a->is_new) m.kind = WIRE_NEW, a->is_new = 0, a->placed = place_get(k, a, &m), a->paper.at = a->told = m.value;
    m.at = wire_page(k->sideways);
    a->fresh = 1, apps_ask(k, i, m), share_shows(k, i);
}
/* An old app draws on the glass itself. If Ink is killed, it must not go on drawing over what the next Ink shows. */
static void ends_with_ink(void) {
#ifdef __linux__
    prctl(PR_SET_PDEATHSIG, SIGKILL);
    if (getppid() == 1) _exit(1);
#endif
}
static void start(ink *k, const char *name, const char *program, int i) {
    app *a = &k->apps[i];
    *a = (app){.state = STARTING, .sock = -1, .memory = -1, .page = -1, .is_new = 1, .before = -1, .since = ink_now(k)};
    snprintf(a->name, sizeof a->name, "%s", name);
    a->asked = a->since;
    if (is_home(k, i)) k->home_at = a->since;
    fflush(0);
    if ((a->pid = fork())) return; /* also -1: it never answers, and is ended like that */
    setsid(), setpriority(PRIO_PROCESS, 0, 0);
    signal(SIGCHLD, SIG_DFL), signal(SIGPIPE, SIG_DFL);
    int fd = open("/proc/self/oom_score_adj", O_WRONLY); /* if memory runs out all the same, the kernel takes an app and not Ink */
    if (fd >= 0) { if (write(fd, "500", 3) < 0) {} close(fd); }
    setenv("INK_SOCKET", k->set.socket, 1), setenv("INK_APP", a->name, 1);
    execl(program, program, (char *)0);
    _exit(127);
}
void apps_go(ink *k, int i, int settle) {
    app *a = &k->apps[i];
    int was = k->front;
    double now = ink_now(k);
    k->wants = -1;
    if (a->state == KEPT || a->state == LEAVING) { char name[32]; memcpy(name, a->name, sizeof name), apps_open(k, name); return; }
    if (k->sheet) { if (k->sheet->closed) k->sheet->closed(k->sheet->me); k->sheet = 0; }
    if (was == i && k->due) return; /* on its way already */
    ink_finger_ends(k);
    k->cards = 0, k->front = i, k->went = now;
    if (settle) apps_settle(k, i);
    if (was >= 0 && was != i) apps_behind(k, was);
    if (a->state == OPEN && (was != i || a->is_new)) apps_show(k, i);
    k->due = a->state == OPEN && a->page >= 0 ? now + (a->leaves || a->turned != apps_lies(k, a) ? NAME_MS : SHOW_MS) : a->since + NAME_MS > now ? a->since + NAME_MS : now;
}
void apps_home(ink *k) {
    int there = k->front >= 0 && is_home(k, k->front) && k->apps[k->front].state == OPEN && !k->due;
    k->back_to = -1, apps_open(k, k->set.home);
    if (there) apps_show(k, k->front); /* it has more than one page: it is asked for its first */
}

/* The list of apps: a line for each, "name new|old program". */
/* The computer touches this file every few seconds, also for the old apps and before our own line to it stands: that can take half a minute after Ink has begun. */
static int computer(const ink *k) {
    struct stat st;
    return !stat(k->share.line.r.link ? k->share.line.r.link : "/run/own/mac-link", &st) && labs((long)(time(0) - st.st_mtime)) < 6; /* it comes every 2 s */
}
static int listed(ink *k, const char *name, int *old, char program[200]) {
    FILE *f = fopen(k->set.apps, "r");
    char line[300], word[32], how[8];
    int found = 0;
    if (!f) ink_log(k, "no list of apps", k->set.apps, errno);
    while (f && !found && fgets(line, sizeof line, f)) found = sscanf(line, "%31s %7s %199s", word, how, program) == 3 && !strcmp(word, name) && (strcmp(how, "here") || computer(k));
    if (f) fclose(f);
    *old = found && strcmp(how, "new");
    return found;
}
void apps_open(ink *k, const char *name) {
    int i = find(k, name), old, kept = -1, unused = -1;
    char program[200];
    const int there = listed(k, name, &old, program);
    if (!there || !old) { /* an old one goes first: what is open here under its name is the one for without the computer */
        if (i >= 0 && k->apps[i].state != KEPT && k->apps[i].state != LEAVING) { apps_go(k, i, 1); return; }
        if (i >= 0 && k->apps[i].state == LEAVING) {
            k->wants = k->apps[i].saved ? -1 : i;
            if (k->wants == i) return; /* its last words come with SAVED */
            lost(k, i, "he wants it again before it has gone");
        }
        if (!there) { ink_log(k, "no such app", name, 0); return; }
    }
    if (old) {
        mouse_gone(k);
        if (k->sheet && k->sheet->closed) k->sheet->closed(k->sheet->me);
        k->sheet = 0, k->wants = -1, ink_finger_ends(k);
        if (k->front >= 0) apps_behind(k, k->front);
        k->front = -1, k->due = k->cards = 0, zoom_off(k), k->press.at = (box){0, 0, 0, 0}, k->press.id = 0, k->press.until = 0;
        ink_log(k, "old app", name, 0);
        k->h.let_go(k->h.me);
        if (k->set.old_shown) unlink(k->set.old_shown);
        fflush(0);
        if ((k->old = fork()) == 0) { ends_with_ink(), setpriority(PRIO_PROCESS, 0, 0), setenv("INKOS", "1", 1), signal(SIGCHLD, SIG_DFL), signal(SIGPIPE, SIG_DFL), execl(program, program, (char *)0), _exit(127); }
        return;
    }
    if ((i = find(k, name)) < 0) for (i = 0; i < APPS && k->apps[i].state != FREE; i++) {}
    for (int j = k->many - 1; j >= 0; j--) { /* no room in the table: the one unused the longest makes way */
        if (kept < 0 && k->apps[k->order[j]].state == KEPT) kept = k->order[j];
        if (unused < 0 && k->order[j] != k->front && k->apps[k->order[j]].state == OPEN) unused = k->order[j];
    }
    if (i == APPS && (i = kept >= 0 ? kept : unused) < 0) return;
    if (k->apps[i].state == OPEN) k->apps[i].state = LEAVING, k->apps[i].keep = 0, lost(k, i, "ended for another one");
    start(k, name, program, i);
    apps_go(k, i, 1);
}

/* ---- listening ---- */

static pid_t other_side(int sock) {
#ifdef __APPLE__
    pid_t p = 0; socklen_t n = sizeof p;
    return getsockopt(sock, 0 /* SOL_LOCAL */, 2 /* LOCAL_PEERPID */, &p, &n) ? 0 : p;
#else
    struct { pid_t pid; uid_t uid; gid_t gid; } who; socklen_t n = sizeof who;
    return getsockopt(sock, SOL_SOCKET, SO_PEERCRED, &who, &n) ? 0 : who.pid;
#endif
}
/* Somebody says who he is: an app we started, one that was open when an earlier Ink crashed, or one started by hand. */
static int welcome(ink *k, int sock, const wire_in *in, const wire *m, int memory) {
    struct stat st;
    int i = find(k, m->text);
    if (m->what != WIRE_HELLO || memory < 0 || fstat(memory, &st) || !S_ISREG(st.st_mode) || st.st_size < WIRE_MEMORY || !m->text[0] || strlen(m->text) >= sizeof k->apps[0].name || strpbrk(m->text, "/. \n")) return 0;
    if (i >= 0 && k->apps[i].state == LEAVING) return 0;
    if (i >= 0 && k->apps[i].state == OPEN) return 0; /* it is open already */
    if (i < 0) for (i = 0; i < APPS && k->apps[i].state != FREE; i++) {}
    if (i == APPS) return 0;
    app *a = &k->apps[i];
    if (a->state != STARTING) {
        *a = (app){.page = -1, .before = -1, .is_new = !m->kind, .since = ink_now(k), .used = ink_now(k) - m->more, .saved = m->kind == 1};
        snprintf(a->name, sizeof a->name, "%s", m->text);
    }
    a->state = OPEN, a->sock = sock, a->memory = memory, a->in = *in, a->asked = 0, a->pid = other_side(sock), a->more = m->value;
    if (k->set.no_power) apps_say(k, i, (wire){.what = WIRE_CANNOT, .kind = WIRE_POWER});
    if (!is_home(k, i)) { /* the order of before */
        int at = 0;
        out_of_order(k, i);
        while (at < k->many && k->apps[k->order[at]].used > a->used && a->used) at++;
        memmove(k->order + at + 1, k->order + at, (size_t)(k->many++ - at) * sizeof *k->order);
        k->order[at] = i;
    }
    ink_log(k, m->kind ? "is here again" : "is open", a->name, (long)(ink_now(k) - a->since));
    if (k->front == i) apps_show(k, i), k->due = a->since + NAME_MS;
    else if (m->kind == 2 || (!m->kind && k->front < 0 && !k->old)) apps_go(k, i, 1);
    return 1;
}

static int within(int v, int lo, int hi) { return v < lo ? lo : v > hi ? hi : v; }
static void hear(ink *k, int i, const wire *m, int fd) {
    app *a = &k->apps[i];
    int front = k->front == i;
    double now = ink_now(k);
    box b = {within(m->at.x, 0, WIRE_H), within(m->at.y, 0, 1 << 28), within(m->at.w, 0, WIRE_H), within(m->at.h, 0, 1 << 28)};
    a->asked = a->steps = 0;
    switch (m->what) {
    case WIRE_FRAME:
        if (m->kind != 0 && m->kind != 1) break;
        int first = a->page < 0;
        if (memcmp(&a->cover, &a->cover_next, sizeof a->cover)) b = box_join(b, box_join(a->cover, a->cover_next));
        if (!box_empty(a->calms)) b = box_join(b, box_cut(a->calms, wire_page(m->value == 1))), a->calms = (box){0, 0, 0, 0};
        if (front && a->turned != (m->value == 1)) zoom_off(k); /* what he pinched had the other shape */
        a->page = m->kind, a->turned = m->value == 1, a->cover = a->cover_next, a->fresh = 0;
        if (a->paper.window.h && !apps_scrolls(a)) roll_paper(&a->paper, (box){0, 0, 0, 0}, 0, -1, 1); /* it was one of the page before he turned it */
        apps_say(k, i, (wire){.what = WIRE_SHOWN, .id = m->id}); /* from now on Ink reads only this page */
        if (!front) break;
        if (first) k->due = now + FIRST_MS;
        if (k->due || k->cards || !zoom_page(k)) break;
        b = ink_answered(k, b);
        /* beside a paper that moves it goes in the same fast mode: a clean refresh there would hold up the next step */
        view_show(k, b, a->paper.hand && b.y <= a->paper.window.y + a->paper.window.h && b.y + b.h >= a->paper.window.y ? VIEW_MOVES : VIEW_RESTS);
        break;
    case WIRE_READY: a->fresh = 0; break;
    case WIRE_PAPER:
        if (m->kind == 2) { a->told = -1, roll_run(&a->paper, now, m->more, 0); break; }
        b = box_cut((box){0, b.y, WIRE_H, b.h}, wire_page(wire_lies(b)));
        const box was = a->paper.ends && !b.h ? a->paper.window : b; /* two pages in one: he is on one of them now, and it is painted as a page */
        roll_paper(&a->paper, b, within(m->value, 0, 1 << 28), m->more, m->kind), a->paper.ends = m->id;
        if (was.h && !b.h && front && !k->due && !k->cards) view_show(k, was, now - k->glass.moved < GLASS_REST_A2 ? VIEW_MOVES : VIEW_RESTS);
        if (m->more >= 0) a->told = a->unheard ? -1 : m->more; /* a MOVED on the way to it names another place: then it is told once more */
        if (front && m->kind && a->page >= 0 && !k->due) k->due = now + FIRST_MS; /* header and rows come up together */
        if (front && a->page >= 0 && b.h && !apps_scrolls(a)) k->due = now + NAME_MS; /* the page in this shape is on its way, and the one he sees has lost its rows */
        break;
    case WIRE_STALE: roll_stale(&a->paper, b.y, b.y + b.h); break;
    case WIRE_FILLED: roll_filled(&a->paper, m->id); break;
    case WIRE_LATER: roll_part(&a->paper, m->id, b.y, b.y + b.h); break;
    case WIRE_LOOK:
        if (m->kind < LOOK_TEXT || m->kind > LOOK_FILM || !b.h || b.h > WIRE_RING) break;
        for (int y = b.y; y < b.y + b.h; y++)
            if (m->value) a->paper_look[y % wire_ring(wire_lies(a->paper.window)) / BAND] = (uint8_t)m->kind;
            else if (y < WIRE_H) {
                if (a->look[y / BAND] == LOOK_FILM && m->kind != LOOK_FILM) a->calms = box_join(a->calms, (box){0, y / BAND * BAND, WIRE_H, BAND}); /* the look goes by whole bands */
                a->look[y / BAND] = (uint8_t)m->kind;
            }
        break;
    case WIRE_OVER:
        a->cover_next = box_cut(b, WHOLE);
        if (!box_empty(b) && (a->paper.run.on || a->paper.finger)) roll_to(&a->paper, a->paper.top); /* the paper stands still under it */
        break;
    case WIRE_CAN:
        a->can = m->value ? a->can | m->kind : a->can & ~m->kind;
        if (m->kind == WIRE_ZOOM) a->zooms = m->value ? b : (box){0, 0, 0, 0};
        if (m->kind == WIRE_KEYS_TAP) a->keys_free = m->value ? b : (box){0, 0, 0, 0}, a->keys_opens = m->value && m->more;
        if (m->kind == WIRE_TWICE) a->twice[m->id & 1] = m->value ? b : (box){0, 0, 0, 0};
        break;
    case WIRE_TALK: half_talk(k, i, m); break;
    case WIRE_FILM: film_place(k, i, m); break;
    case WIRE_PONG: if (m->id == HEARD) a->unheard--; else if (front) zoom_hears(k, m->id); break;
    case WIRE_SYSTEM: if (front) ink_asks(k, m->kind); break;
    case WIRE_DUE: ring_hears(k, i, m->kind, m->id, (long)(uint32_t)m->value, m->text); break;
    case WIRE_SET: if (front) power_set(k, m->kind, m->value); break;
    case WIRE_PRESSED: ink_pressed(k, a, m); break;
    case WIRE_SAVED: a->saved = 1, a->leaves = m->kind == 1, k->memory_at = 0, place_put(k, a, m->value, m->text); if (k->wants == i) lost(k, i, "has saved, and he wants it again"); break;
    case WIRE_KEYS:
        if (m->kind < 0 || m->kind > 4) break;
        memcpy(a->typed.text, m->text, sizeof a->typed.text), a->typed.text[WIRE_TEXT - 1] = 0;
        a->typed.kind = m->kind, a->typed.at = m->value < 0 || m->value > (int)strlen(a->typed.text) ? (int)strlen(a->typed.text) : m->value;
        typing_says(k, i);
        break;
    case WIRE_ASK: sonnet_hears(k, i, m, fd); break;
    case WIRE_SENDS: sight_hears(k, i, m, fd); break;
    case WIRE_COPY: case WIRE_SHARE: if (front) share_hears(k, i, m, fd); break;
    case WIRE_OPEN:
        if (!front) break; /* nobody else may take the glass away from him */
        apps_open(k, m->text);
        apps_from(k, i);
        if (k->old) k->old_from = i;
        break;
    case WIRE_LEAVE:
        if (front) apps_leave(k, i);
        break;
    default: break; /* what a newer app says that we do not know yet */
    }
}

int apps_wait(ink *k, struct pollfd *p, int most) {
    int n = 0;
    if (n < most) p[n++] = (struct pollfd){k->door, POLLIN, 0};
    for (int i = 0; i < GUESTS && n < most; i++) if (k->guests[i].sock >= 0) p[n++] = (struct pollfd){k->guests[i].sock, POLLIN, 0};
    for (int i = 0; i < APPS && n < most; i++) if (k->apps[i].sock >= 0) p[n++] = (struct pollfd){k->apps[i].sock, POLLIN, 0};
    return n;
}
void apps_hear(ink *k, const struct pollfd *p, int n) {
    wire m;
    double now = ink_now(k);
    for (int j = 0; j < n; j++) {
        if (!p[j].revents) continue;
        for (int g = 0; g < GUESTS; g++) if (k->guests[g].sock == p[j].fd) {
            int fd, got = wire_take(k->guests[g].sock, &k->guests[g].in, &m, &fd, 0);
            if (!got) { if (fd >= 0) close(fd); break; }
            if (got < 0 || !welcome(k, k->guests[g].sock, &k->guests[g].in, &m, fd)) { close(k->guests[g].sock); if (fd >= 0) close(fd); }
            k->guests[g].sock = -1;
            break;
        }
        for (int i = 0; i < APPS; i++) {
            app *a = &k->apps[i];
            if (a->sock != p[j].fd || p[j].fd < 0) continue;
            for (int turn = 0, got = 1, fd; (turn < 32 || a->in.n >= 4) && a->sock == p[j].fd; turn++) { /* then the others have their turn, and his finger; what lies in our own buffer already nobody would wake us for */
                if ((got = wire_take(a->sock, &a->in, &m, &fd, 0)) == 0) break;
                if (now - a->second > 1000) a->second = now, a->heard = 0;
                if (got < 0) lost(k, i, a->state == LEAVING ? "has ended" : "has gone");
                else if (++a->heard > FLOOD) lost(k, i, "talks without end");
                else hear(k, i, &m, fd);
                if (fd >= 0) close(fd);
            }
            break;
        }
        if (p[j].fd == k->door) {
            int s = accept(k->door, 0, 0), g = 0;
            while (g < GUESTS && k->guests[g].sock >= 0) g++;
            if (s >= 0 && g == GUESTS) close(s), s = -1;
            if (s < 0) continue;
            fcntl(s, F_SETFD, FD_CLOEXEC), fcntl(s, F_SETFL, O_NONBLOCK);
            setsockopt(s, SOL_SOCKET, SO_SNDBUF, &(int){128 << 10}, sizeof(int));
#ifdef __APPLE__
            setsockopt(s, SOL_SOCKET, SO_NOSIGPIPE, &(int){1}, sizeof(int));
#endif
            k->guests[g].sock = s, k->guests[g].in.n = 0, k->guests[g].since = now;
        }
    }
}
static void old_ends(ink *k, int code) { /* -1: it crashed, or could not be started */
    k->old = 0;
    ink_log(k, "old app has ended", "", code);
    if ((code >= 10 && code <= 12) || code == 14) { k->code = code; return; } /* stock Kindle, restart, off, Inkwell's Home: own-init knows these */
    if (k->h.take(k->h.me, &k->out)) { k->code = 1; return; }
    const int was_dark = k->dark;
    /* he may have used the same two switches in its Control Panel */
    if (k->set.old_turned) ink_sideways(k, !access(k->set.old_turned, F_OK));
    if (k->set.old_dark && k->dark != !access(k->set.old_dark, F_OK)) k->dark = !k->dark, kit_use(k->dark ? KIT_DARK : KIT_DAY);
    glass_open(&k->glass, &k->out, k->set.pulses), glass_dark(&k->glass, k->dark), glass_warm(&k->glass, k->h.degrees(k->h.me));
    /* It ended in good order, so what it left is known, and the next page comes like any other. In the dark the display itself turns what those apps draw: there the memory says what is on the glass only when the app has seen to it. */
    const int seen_to = k->set.old_shown && !unlink(k->set.old_shown);
    const int known = (code == 0 || code == 13 || code == 15) && (seen_to || (!k->dark && !was_dark)) && glass_found(&k->glass);
    int from = k->old_from;
    k->old_from = -1;
    if (code == 0 && from >= 0) { /* "back": to the page that opened it. 13 is "home"; anything else is a crash */
        char name[sizeof k->apps[from].name];
        memcpy(name, k->apps[from].name, sizeof name), apps_open(k, name);
    } else if (code == 15) apps_open(k, "wifi"); /* he held Wi-Fi in its Control Panel */
    else apps_home(k);
    if (!known) glass_flash(&k->glass);
}
void apps_reap(ink *k) {
    int status;
    if (k->old < 0) old_ends(k, -1); /* fork() failed: nobody else would ever say that it has ended */
    for (pid_t p; (p = waitpid(-1, &status, WNOHANG)) > 0;) {
        for (int i = 0; i < APPS; i++) if (k->apps[i].pid == p && k->apps[i].state == STARTING) lost(k, i, "ended before it said a word");
        sonnet_reaped(k, p), sight_reaped(k, p);
        if (p == k->old) old_ends(k, WIFEXITED(status) ? WEXITSTATUS(status) : -1);
        if (k->code >= 0) return;
    }
}

/* ---- patience and memory ---- */

static int last_words(const app *a) { return a->saved ? QUIT_MS : PATIENCE; } /* what he did is not on the disk yet: then it has as long as for any answer */
void apps_look(ink *k, double now) {
    int leaving = 0, victim = -1;
    for (int g = 0; g < GUESTS; g++) if (k->guests[g].sock >= 0 && now - k->guests[g].since > QUIT_MS) close(k->guests[g].sock), k->guests[g].sock = -1;
    for (int i = 0; i < APPS; i++) {
        app *a = &k->apps[i];
        if (a->state == LEAVING && now - a->since > last_words(a)) lost(k, i, "did not end by itself");
        else if ((a->state == OPEN || a->state == STARTING) && a->asked && now - a->asked > PATIENCE) lost(k, i, "does not answer");
        leaving |= a->state == LEAVING;
    }
    if (leaving && k->memory_at < now + SHOW_MS) k->memory_at = now + SHOW_MS; /* one at a time */
    if (now < k->memory_at || leaving) return;
    k->memory_at = 1e18;
    for (int j = k->many - 1; j >= 0; j--) if (k->apps[k->order[j]].state == OPEN && k->order[j] != k->front && k->apps[k->order[j]].saved) {
        k->memory_at = now + MEMORY_MS; /* only then is there a reason to wake up for it */
        if (victim < 0 || k->apps[k->order[j]].used < k->apps[victim].used) victim = k->order[j];
    }
    if (victim < 0 || k->h.room(k->h.me) >= LOW_KB) return;
    ink_log(k, "makes room", k->apps[victim].name, k->h.room(k->h.me));
    apps_quit(k, victim, 1);
    k->memory_at = now + SHOW_MS; /* and look again when it has gone */
}
double apps_next(ink *k) {
    double next = k->memory_at;
    for (int g = 0; g < GUESTS; g++) if (k->guests[g].sock >= 0) next = fmin(next, k->guests[g].since + QUIT_MS);
    for (int i = 0; i < APPS; i++) {
        const app *a = &k->apps[i];
        if (a->state == LEAVING) next = fmin(next, a->since + last_words(a));
        else if (a->state != FREE && a->state != KEPT && a->asked) next = fmin(next, a->asked + PATIENCE);
    }
    return next;
}
