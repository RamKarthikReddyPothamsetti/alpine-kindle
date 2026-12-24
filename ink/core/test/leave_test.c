/* He leaves, comes back and sleeps quicker than an app can save: the real Ink with a clock of its own, and three apps at the other end of its lines that write down what they hear.
 * Ink's door is not opened, so this runs where no socket may have a name. Prints "leave: N checks, M failed". */
#include <fcntl.h>
#include <signal.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
#include "../../glass/glass_sim.h"
#include "../ink.h"

enum { HOME_, ONE, TWO, MANY, HEAD = 120, ROWS = 9000 };
static int checks, failed;
static void check(int good, const char *what, long a) { checks++; if (!good) failed++, printf("FAILED: %s (%ld)\n", what, a); }

/* ---- the world ---- */
static glass_sim s;
static glass_out display;
static ink k;
static char dir[300];
static int ready[2], quiet[2]; /* ready: there is always something to read, so poll() never waits; quiet: never, so `cat` starts and stays */
static touch_raw queue[8]; static int queued, button, slept, saved_then, ends;
typedef struct { int sock, shown, place, late, saves, cancels, backs, gone, deaf; double hidden; wire_in in; } other; /* late: so many ms it needs to save; deaf: it is busy, and reads nothing */
static other o[MANY];

static void says(int i, wire m) { if (wire_send(o[i].sock, &m, -1)) o[i].gone = 1; }
static void others(void) {
    for (int i = 0; i < MANY; i++) {
        other *a = &o[i];
        wire m; int fd, got = 0;
        while (!a->gone && !a->deaf && (got = wire_take(a->sock, &a->in, &m, &fd, 0)) == 1) {
            if (fd >= 0) close(fd);
            if (m.what == WIRE_PING) says(i, (wire){.what = WIRE_PONG, .id = m.id});
            if (m.what == WIRE_SHOW) says(i, (wire){.what = WIRE_FRAME, .kind = a->shown ^= 1, .at = wire_page(0), .id = 1});
            if (m.what == WIRE_WANT) says(i, (wire){.what = WIRE_FILLED, .id = m.id});
            if (m.what == WIRE_MOVED && !m.kind) a->place = m.value;
            if (m.what == WIRE_HIDE) a->hidden = s.clock;
            if (m.what == WIRE_TOUCH) a->cancels += m.kind == WIRE_CANCEL, a->backs += m.kind == WIRE_BACK;
        }
        if (got < 0) a->gone = 1;
        if (!a->gone && a->hidden && s.clock >= a->hidden + a->late) a->hidden = 0, a->saves++, says(i, (wire){.what = WIRE_SAVED, .value = a->place});
    }
}
static int take(void *me, glass_out *out) { (void)me, *out = display; return 0; }
static void nothing(void *me) { (void)me; }
static int waits(void *me, struct pollfd *p, int most) { (void)me; if (most) p[0] = (struct pollfd){ready[0], POLLIN, 0}; return most > 0; }
static int next(void *me, event *e) {
    (void)me, *e = (event){.what = EVENT_NONE};
    if (button) { button = 0,e->what = EVENT_POWER; return 1; }
    if (!queued) return 0;
    e->what = EVENT_FINGER, e->finger = queue[0], memmove(queue, queue + 1, (size_t)--queued * sizeof *queue);
    return 1;
}
static double now(void *me) { (void)me; if (ends) sim_until(&s, s.clock + 5), others(); return s.clock; } /* ends: Ink waits for the apps by itself, and nobody else moves the clock */
static long room(void *me) { (void)me; return 1 << 20; }
static int one(void *me) { (void)me; return 1; }
static void sleeps(void *me) { (void)me, slept++, saved_then = o[ONE].saves; }
static void shot(void *me, const paper *p) { (void)me, (void)p; }
static int sheet_heard;
static box sheet_open(void *me, double t, int turn) { (void)me, (void)t, (void)turn, sheet_heard = 0; return (box){0, 0, WIRE_W, 700}; }
static void sheet_draw(void *me, paper *p, box part) { (void)me, kit_fill(p, part, 170); }
static int sheet_touch(void *me, const gesture *g, box *changed) { (void)me, (void)changed, sheet_heard += g->what == DRAG || g->what == DRAG_END; return SHEET_STAYS; }
static sheet late_sheet = {.open = sheet_open, .draw = sheet_draw, .touch = sheet_touch};

static void wait_ms(double ms) {
    for (double t = s.clock + ms; s.clock < t;) {
        sim_until(&s, s.clock + 2);
        if (ink_turn(&k) >= 0) printf("FAILED: Ink ended\n"), exit(1);
        others();
    }
}
static void finger(int down, int x, int y) { queue[queued++] = (touch_raw){s.clock, 0, down, x, y}, wait_ms(12); }
static void drag(void) { finger(1, 500, 1200); for (int y = 1180; y >= 700; y -= 40) finger(1, 500, y); } /* the finger stays down */

/* All three are open; he sees the first one, a paper at row 1000. */
static void begin(void) {
    static char at[3][340];
    static const char *const name[MANY] = {"home", "one", "two"};
    for (int i = 0; i < 3; i++) snprintf(at[i], sizeof at[i], "%s/%s", dir, (const char *const[]){"nowhere/socket", "apps", "places"}[i]);
    mkdir(at[2], 0700);
    FILE *f = fopen(at[1], "w");
    if (f) fputs("home new /bin/cat\none new /bin/cat\ntwo new /bin/cat\nthree old /bin/cat\n", f), fclose(f);
    settings set = {.socket = at[0], .apps = at[1], .places = at[2], .home = "home", .again = 1, .hw = power_world_pretend(dir)};
    host h = {0, take, nothing, waits, next, now, room, one, one, sleeps, shot};
    sim_reset(&s, 1), s.hiccups = 0, queued = button = slept = ends = 0;
    if (ink_open(&k, &h, &set) != -1) printf("FAILED: a door in a folder that is not there\n"), exit(1);
    glass_open(&k.glass, &display, 0), kit_use(KIT_DAY), k.rules = touch_usual(), touch_open(&k.touch, &k.rules), typing_open(&k, 0), sonnet_open(&k); /* what comes after the door */
    k.active = s.clock, k.woke = -1e9;
    for (int i = 0; i < MANY; i++) {
        int two[2]; char mem[340];
        if (socketpair(AF_UNIX, SOCK_STREAM, 0, two)) exit(1);
        for (int j = 0; j < 2; j++) fcntl(two[j], F_SETFL, O_NONBLOCK), fcntl(two[j], F_SETFD, FD_CLOEXEC);
        snprintf(mem, sizeof mem, "%s/memory", dir);
        o[i] = (other){.sock = two[1]};
        k.apps[i] = (app){.state = OPEN, .sock = two[0], .memory = open(mem, O_RDWR | O_CREAT | O_TRUNC | O_CLOEXEC, 0600), .page = -1, .is_new = 1, .before = -1, .since = s.clock, .more = 1};
        unlink(mem), strcpy(k.apps[i].name, name[i]);
        if (ftruncate(k.apps[i].memory, WIRE_MEMORY)) exit(1);
    }
    o[ONE].place = 1000, says(ONE, (wire){.what = WIRE_PAPER, .kind = 1, .at = {0, HEAD, WIRE_W, WIRE_H - HEAD}, .value = ROWS, .more = 1000});
    apps_go(&k, TWO, 1), wait_ms(1500), apps_go(&k, ONE, 1), wait_ms(1500);
}
static void end(void) {
    for (int i = 0; i < APPS; i++) if (k.apps[i].pid > 1) kill(k.apps[i].pid, SIGKILL), waitpid(k.apps[i].pid, 0, 0);
    for (int i = 0; i < APPS; i++) if (k.apps[i].sock >= 0) close(k.apps[i].sock), close(k.apps[i].memory);
    for (int i = 0; i < MANY; i++) close(o[i].sock);
}

int main(void) {
    snprintf(dir, sizeof dir, "%s/leave-test-XXXXXX", getenv("TMPDIR") ? getenv("TMPDIR") : "/tmp");
    if (!mkdtemp(dir) || pipe(ready) || pipe(quiet) || write(ready[1], "x", 1) != 1) return 2;
    fcntl(quiet[1], F_SETFD, FD_CLOEXEC), dup2(quiet[0], 0);
    kit_open(getenv("INK_FONTS") ? getenv("INK_FONTS") : "");
    sim_open(&s, 0, 0, 1, &display);

    begin(), o[ONE].late = 1200, apps_home(&k), wait_ms(20), button = 1, wait_ms(8000);
    check(slept == 1 && saved_then == 1, "Home, then the power button at once: it sleeps when the app has saved", saved_then), end();
    begin(), o[ONE].late = 1200, apps_home(&k), wait_ms(20), ends = 1, ink_close(&k), ends = 0;
    check(o[ONE].saves == 1, "Home, then Restart: the app he has just left may save, too", o[ONE].saves);
    for (int i = 0; i < MANY; i++) close(o[i].sock);

    begin(), o[ONE].late = 4000, apps_home(&k), apps_quit(&k, ONE, 0), wait_ms(100), apps_open(&k, "one"), wait_ms(100);
    check(!o[ONE].gone, "closed, and opened again at once: it is not killed while it saves", 0), wait_ms(4200);
    check(o[ONE].saves == 1 && k.front >= 0 && !strcmp(k.apps[k.front].name, "one") && k.apps[k.front].state == STARTING, "then it starts anew, in front of him", k.front), end();
    begin(), o[ONE].late = 4000, apps_home(&k), apps_quit(&k, ONE, 0), apps_open(&k, "one"), wait_ms(100), apps_go(&k, TWO, 1), wait_ms(5000);
    check(k.front == TWO, "he went elsewhere meanwhile: he stays there", k.front), end();

    begin(), drag(), finger(0, 500, 660), wait_ms(60), check(k.apps[ONE].paper.run.on, "the paper runs", 0), apps_home(&k), wait_ms(100);
    check(o[ONE].place == k.apps[ONE].paper.top && o[ONE].place > 1000, "he leaves while the paper runs: the app knows where it stopped", o[ONE].place - k.apps[ONE].paper.top), end();

    begin(), k.apps[TWO].state = STARTING, k.apps[TWO].asked = s.clock, apps_go(&k, TWO, 1), k.apps[TWO].before = ONE, wait_ms(100);
    ink_gesture(&k, &(gesture){.what = BACK, .ms = s.clock}), wait_ms(100);
    check(k.front == ONE, "Back while an app still starts: to the one that opened it", k.front), k.apps[TWO].state = OPEN, end();

    begin(), finger(1, 500, 60), wait_ms(150), button = 1, wait_ms(300);
    check(o[ONE].cancels == 1, "a finger rests on the page when it goes: the app hears that it has ended", o[ONE].cancels), end();

    begin(), drag(), ink_sheet(&k, &late_sheet), finger(1, 500, 600), finger(0, 500, 560), wait_ms(1000);
    check(!k.apps[ONE].paper.finger && !sheet_heard, "a sheet comes while he drags the paper: this finger is not for the sheet, and lets the paper go", sheet_heard), end();

    begin(), o[ONE].deaf = 1, drag(), finger(0, 500, 660), wait_ms(4000);
    o[ONE].place = 100, says(ONE, (wire){.what = WIRE_PAPER, .at = {0, HEAD, WIRE_W, WIRE_H - HEAD}, .value = ROWS, .more = 100}), wait_ms(20), o[ONE].deaf = 0, wait_ms(1500);
    check(k.apps[ONE].paper.top == 100 && o[ONE].place == 100, "it goes to a row while Ink says that the paper rests at another: both mean the same row", o[ONE].place), end();

    begin(), says(ONE, (wire){.what = WIRE_OPEN, .text = "two"}), wait_ms(300), says(TWO, (wire){.what = WIRE_OPEN, .text = "one"}), wait_ms(300);
    says(ONE, (wire){.what = WIRE_LEAVE}), wait_ms(300), check(k.front == TWO, "Back: to the app that opened it", k.front);
    says(TWO, (wire){.what = WIRE_LEAVE}), wait_ms(300), check(k.front == HOME_, "and Back again: Home, not round in a circle", k.front), end();

    struct rlimit most; getrlimit(RLIMIT_NPROC, &most);
    begin(), setrlimit(RLIMIT_NPROC, &(struct rlimit){0, most.rlim_max}), apps_open(&k, "three"), setrlimit(RLIMIT_NPROC, &most), check(k.old < 0, "no process can be started", k.old), wait_ms(100);
    check(!k.old && k.front == HOME_, "an old app that cannot be started: Home, and not a glass that waits for it", k.front), end();

    begin(), apps_go(&k, TWO, 1), wait_ms(1500), o[TWO].deaf = 1, finger(1, 300, 700);
    for (int i = 0; i < 400; i++) finger(1, 300 + i % 40 * 10, 700);
    finger(0, 300, 700), o[TWO].deaf = 0, wait_ms(300);
    check(k.apps[TWO].state == OPEN && !o[TWO].gone, "a long stroke while the app saves: it is not ended", k.apps[TWO].state), end();

    begin(), finger(1, 500, 60), wait_ms(150), k.turned = 1, finger(1, 501, 61);
    check(o[ONE].cancels == 1, "the page turns under a finger: the app hears that it has ended", o[ONE].cancels), end();

    printf("leave: %d checks, %d failed\n", checks, failed);
    char rm[340]; snprintf(rm, sizeof rm, "rm -rf '%s'", dir); if (system(rm)) {}
    return failed > 0;
}
