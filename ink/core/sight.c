/* sight.c: see sight.h */
#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <signal.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include "../text/text.h"
#include "ink.h"
#define NAME "sight-"

static void path_of(const ink *k, int id, const char *end, char out[300]) { snprintf(out, 300, "%s/" NAME "%d%s", k->set.line, id, end); }

/* ---- the copy ---- */

typedef struct { char *s; int n; } words;
static words cleaned(const char *s, int n, int lines) { /* whatever the app gave: whole letters, nothing left out */
    int most = text_clean(0, INT32_MAX, s, n, lines);
    words w = {malloc((size_t)most + 1), 0};
    if (w.s) w.n = text_clean(w.s, most, s, n, lines), w.s[w.n] = 0;
    return w;
}
static words said(const char *s) { return cleaned(s, (int)strlen(s), 0); }
typedef struct { words title, from, missing, seen, text; box secret; int answered; } answer;
/* What the app says it shows. Nonsense counts as no answer. */
static answer answer_wait(int sock) {
    static wire_in in;
    answer a = {.answered = 0};
    wire m;
    int fd, n = 0, at = 0;
    if (wire_take(sock, &in, &m, &fd, 1) == 1) a.answered = 1, a.secret = m.at;
    char *b = a.answered && fd >= 0 ? share_whole(fd, SIGHT_MOST, &n) : 0;
    words *line[] = {&a.title, &a.from, &a.missing};
    for (int i = 0; b && i < 3; i++) {
        const char *end = memchr(b + at, 0, (size_t)(n - at));
        if (!end) return a;
        *line[i] = cleaned(b + at, (int)(end - b) - at, 0), at = (int)(end - b) + 1;
    }
    if (b && m.value >= 0 && m.more >= 0 && (long long)at + m.value + m.more == n) a.seen = cleaned(b + at, m.value, 1), a.text = cleaned(b + at + m.value, m.more, 1);
    else if (fd >= 0) a.missing = said("The text of this page couldn't be read.");
    return a;
}
static int part(FILE *f, const char *name, const char *all, size_t n) { return fprintf(f, "%s %zu\n", name, n) > 0 && fwrite(all, 1, n, f) == n; }
/* The note in two parts, so that the computer can name the picture between them: under which name the two lie there, only it knows. */
static int note_write(FILE *f, const app *a, const answer *w, time_t when) {
    char stamp[24], few[80], name[128], *head, *body, app_name[sizeof a->name];
    size_t head_n, body_n;
    snprintf(app_name, sizeof app_name, "%s", a->name), app_name[0] = (char)toupper((unsigned char)app_name[0]);
    const char *title = w->title.n ? w->title.s : app_name;
    strftime(stamp, sizeof stamp, "%Y-%m-%d %H:%M", localtime(&when));
    FILE *h = open_memstream(&head, &head_n), *b = open_memstream(&body, &body_n);
    if (!h || !b) return 0;
    fprintf(h, "# %s\n\n- kind: page\n- app: %s\n%s%s%s- time: %s\n", title, app_name, w->from.n ? "- source: " : "", w->from.n ? w->from.s : "", w->from.n ? "\n" : "", stamp);
    int same = w->seen.n == w->text.n && w->text.n && !memcmp(w->seen.s, w->text.s, (size_t)w->text.n);
    if (w->seen.n) fprintf(b, "## On the screen\n\n%s\n", w->seen.s);
    if (w->text.n && !same) fprintf(b, "%s## The whole text\n\n%s\n", w->seen.n ? "\n" : "", w->text.s);
    if (w->missing.n) fprintf(b, "%s(%s)\n", w->seen.n || w->text.n ? "\n" : "", w->missing.s);
    else if (!w->seen.n && !w->text.n) fputs("(There is no text, only the picture.)\n", b);
    int bad = ferror(h) | ferror(b); /* not for the disk: these two lie in memory */
    bad |= fclose(h) | fclose(b);
    share_line(few, sizeof few, title), stamp[13] = '.', snprintf(name, sizeof name, "%s %s", stamp, few);
    return !bad && part(f, "name", name, strlen(name)) && part(f, "head", head, head_n) && part(f, "body", body, body_n);
}
static int picture_add(const ink *k, int id, FILE *f) { /* the rest of the file */
    char path[300], b[1 << 14];
    path_of(k, id, ".png", path);
    int good = !view_write(k, path);
    FILE *p = good ? fopen(path, "r") : 0;
    unlink(path);
    if (!p) return 0;
    fputs("picture *\n", f);
    for (size_t n; (n = fread(b, 1, sizeof b, p)) > 0;) good &= fwrite(b, 1, n, f) == n;
    good &= !ferror(p), fclose(p);
    return good;
}
static int copy_runs(ink *k, int id, int sock) { /* what it ends with: 0, the file is there */
    char path[300], done[300];
    time_t when = time(0);
    view_bare(k);
    for (int fd = 3; fd < 1024; fd++) if (fd != sock) close(fd); /* what is Ink's must not stay open here: an app would not hear that Ink has gone, the next Ink would not get its port */
    const app *a = &k->apps[k->front];
    answer w = answer_wait(sock);
    int blind = !w.answered && a->typed.kind == 4; /* nobody says where the password stands */
    if (blind) w.missing = said("There is no picture, because a password was being typed.");
    paper p = ink_paper(k, k->screen);
    kit_fill(&p, box_cut(w.secret, p.clip), 0);
    path_of(k, id, ".new", path), path_of(k, id, ".parts", done);
    FILE *f = fopen(path, "w");
    if (!f) return 1;
    int good = note_write(f, a, &w, when) && (blind || picture_add(k, id, f));
    good &= !ferror(f), good &= !fclose(f);
    if (good && !rename(path, done)) return 0;
    unlink(path);
    return 1;
}

/* ---- Ink ---- */

static void enough(ink *k, int i) { if (k->sight.one[i].sock >= 0) close(k->sight.one[i].sock), k->sight.one[i].sock = -1; } /* no answer comes any more */
void sight_begins(ink *k, int x, int y) {
    int i = 0, two[2];
    app *a = &k->apps[k->front];
    if (a->state != OPEN || a->page < 0) return; /* there is nothing to see yet */
    while (i < SIGHTS && k->sight.one[i].pid) i++;
    if (!k->share.up || i == SIGHTS || socketpair(AF_UNIX, SOCK_STREAM, 0, two)) { share_goes(k, k->front, 0, x, y); return; }
    int id = ++k->sight.last;
    share_goes(k, k->front, (uint64_t)id, x, y); /* a number of ours is never one of the line's: those are times */
    fflush(0);
    pid_t pid = fork();
    if (!pid) setpriority(PRIO_PROCESS, 0, 5), signal(SIGCHLD, SIG_DFL), _exit(copy_runs(k, id, two[1]));
    close(two[1]);
    if (pid < 0) { close(two[0]), share_went(k, (uint64_t)id, 0); return; }
    fcntl(two[0], F_SETFD, FD_CLOEXEC);
    k->sight.one[i].pid = pid, k->sight.one[i].id = id, k->sight.one[i].app = k->front, k->sight.one[i].sock = two[0], k->sight.one[i].until = ink_now(k) + SIGHT_MS;
    apps_say(k, k->front, (wire){.what = WIRE_SEND, .id = id}), apps_ask(k, k->front, (wire){.what = WIRE_PING}); /* one that hangs is noticed */
    ink_log(k, "is sent to the computer", a->name, id);
}
void sight_hears(ink *k, int app, const wire *m, int fd) {
    for (int i = 0; i < SIGHTS; i++) if (k->sight.one[i].pid && k->sight.one[i].id == m->id && k->sight.one[i].app == app && k->sight.one[i].sock >= 0) wire_send(k->sight.one[i].sock, m, fd), enough(k, i);
}
void sight_gone(ink *k, int app) { for (int i = 0; i < SIGHTS; i++) if (k->sight.one[i].pid && k->sight.one[i].app == app) enough(k, i); }
void sight_turn(ink *k, double now) { for (int i = 0; i < SIGHTS; i++) if (k->sight.one[i].pid && now >= k->sight.one[i].until) enough(k, i); }
double sight_next(const ink *k) {
    double t = 1e18;
    for (int i = 0; i < SIGHTS; i++) if (k->sight.one[i].pid && k->sight.one[i].sock >= 0) t = fmin(t, k->sight.one[i].until);
    return t;
}
void sight_reaped(ink *k, pid_t pid) {
    char path[300];
    for (int i = 0; i < SIGHTS; i++) {
        if (!pid || k->sight.one[i].pid != pid) continue;
        enough(k, i), k->sight.one[i].pid = 0;
        path_of(k, k->sight.one[i].id, ".parts", path);
        uint64_t id = access(path, R_OK) ? 0 : line_put(&k->share.line, LINE_FILE, "page.parts", 0, 0, path);
        if (id) line_ping(&k->share.line, ink_now(k)); else unlink(path);
        share_went(k, (uint64_t)k->sight.one[i].id, id);
    }
}
static int ours(const ink *k, const char *path) { size_t n = strlen(k->set.line); return !strncmp(path, k->set.line, n) && !strncmp(path + n, "/" NAME, sizeof NAME); }
void sight_event(ink *k, const line_event *e) { if ((e->what == LINE_SENT || e->what == LINE_FAILED) && e->channel == LINE_FILE && e->path && ours(k, e->path)) unlink(e->path); }
void sight_open(ink *k) { /* numbers go on after those that still wait for the computer. What an Ink that crashed had half done is thrown away */
    for (int i = 0; i < SIGHTS; i++) k->sight.one[i].sock = -1;
    DIR *d = k->set.line ? opendir(k->set.line) : 0;
    for (struct dirent *e; d && (e = readdir(d));) {
        char path[600];
        if (strncmp(e->d_name, NAME, sizeof NAME - 1)) continue;
        int id = atoi(e->d_name + sizeof NAME - 1);
        if (id > k->sight.last) k->sight.last = id;
        snprintf(path, sizeof path, "%s/%s", k->set.line, e->d_name);
        if (!strstr(e->d_name, ".parts")) unlink(path);
    }
    if (d) closedir(d);
}
void sight_close(ink *k) {
    for (int i = 0; i < SIGHTS; i++) {
        if (!k->sight.one[i].pid) continue;
        enough(k, i);
        while (waitpid(k->sight.one[i].pid, 0, 0) < 0 && errno == EINTR) {} /* an app that ends now interrupts it */
        sight_reaped(k, k->sight.one[i].pid);
    }
}
