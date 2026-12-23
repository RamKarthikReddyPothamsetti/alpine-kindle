/* latency.c: from his finger to the display, for the line of Sketch. The real Ink and the real Sketch on a pretend display: a finger draws lines at several speeds and the
 * program writes down, for every place of each line, how long it was from the finger's report to the first refresh that holds the ink of that place.
 *   latency SKETCH_PROGRAM [report_ms]     report_ms: how often the panel reports a finger, 8 by default
 * Built by bench.sh. The time is that of this computer: the Kindle is slower by the factor that `canvas_test time` shows (see bench.sh). */
#include <fcntl.h>
#include <math.h>
#include <poll.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include "ink.h"

enum { EVENTS = 40000, SENDS = 40000, SAMPLES = 40000 };
typedef struct { double t; touch_raw r; } scripted;
typedef struct { double t; box b; int mode; } refresh;
typedef struct { int stroke, x, y; double t, seen; } sample;   /* a place of a line: when the finger reported it; when its ink went to the display (0: never) */
typedef struct { const char *name; int samples_from, samples_to; double speed, down_at; } stroke;

static scripted ev[EVENTS]; static int events, next_event;
static refresh sent[SENDS]; static int sends;
static sample sam[SAMPLES]; static int samples;
static stroke strokes[64]; static int stroked;
static uint8_t shown[WIRE_H][WIRE_W];
static int wake[2], writes, gone;
static volatile int ticking = 1;
static unsigned marker;

static double now_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static double clock_of(void *me) { (void)me; return now_ms(); }
static void row(void *me, int x, int y, int w, const uint8_t *codes) { (void)me; memcpy(&shown[y][x], codes, (size_t)w); }
static unsigned send(void *me, box b, int mode, int full, int told) {
    (void)me, (void)full, (void)told;
    double t = now_ms();
    if (sends < SENDS) sent[sends++] = (refresh){t, b, mode};
    for (int i = 0; i < samples; i++) { /* the line reaches a place when a refresh holds its dots; a place that lies behind it is reached, too (the first dots of a line are laid back to where the finger landed) */
        if (sam[i].seen || t < strokes[sam[i].stroke].down_at || !box_has(b, sam[i].x, sam[i].y)) continue;
        for (int j = i; j >= 0 && sam[j].stroke == sam[i].stroke && !sam[j].seen; j--) sam[j].seen = t;
    }
    return ++marker;
}
static void taken(void *me, unsigned m) { (void)me, (void)m; }
static int take(void *me, glass_out *out) { gone = 0; *out = (glass_out){me, row, send, taken, clock_of, taken}; return 0; }
static void let_go(void *me) { (void)me; gone = 1; }
static int waits(void *me, struct pollfd *p, int most) { (void)me; if (most > 0) p[0] = (struct pollfd){wake[0], POLLIN, 0}; return most > 0; }
static int next(void *me, event *e) {
    (void)me;
    char drain[64];
    *e = (event){.what = EVENT_NONE};
    if (next_event < events && ev[next_event].t <= now_ms()) return e->finger = ev[next_event++].r, e->what = EVENT_FINGER;
    while (read(wake[0], drain, sizeof drain) > 0) {}
    return 0;
}
static long room(void *me) { (void)me; return 1 << 20; }
static int degrees(void *me) { (void)me; return 24; }
static int awake(void *me) { (void)me; return 1; }
static void sleeps(void *me) { (void)me; }
static void shot(void *me, const paper *p) { (void)me, (void)p; }

/* The finger's reports are woken by a thread: Ink sleeps in poll() until then, as it does on the Kindle. */
static void *pacer(void *arg) {
    (void)arg;
    for (int i = 0; i < events; i++) {
        double wait = ev[i].t - now_ms();
        if (wait > 0) { struct timespec t = {(time_t)(wait / 1000), (long)(fmod(wait, 1000) * 1e6)}; nanosleep(&t, 0); }
        writes += write(wake[1], "x", 1) == 1;
    }
    return 0;
}
/* Something to wake Ink now and then, so that it looks at the clock. */
static void *ticker(void *arg) {
    (void)arg;
    while (ticking) { struct timespec t = {0, 20000000}; nanosleep(&t, 0); writes += write(wake[1], "x", 1) == 1; }
    return 0;
}
static void touch_at(double t, int slot, int down, int x, int y) { if (events < EVENTS) ev[events++] = (scripted){t, (touch_raw){t, slot, down, x, y}}; }

/* A line of this shape at this speed (dots a millisecond); the panel reports every `every` ms. Gives when it ended. */
static double finger_line(double t, const char *name, int circle, double speed, double every, int cx, int cy) {
    double length = circle ? 2 * M_PI * 160 : 520, most = speed * 3000;
    if (length > most) length = most;
    stroke *s = &strokes[stroked++];
    *s = (stroke){name, samples, 0, speed, t};
    double px, py;
    for (double d = 0, at = t; d <= length + speed * every; d += speed * every, at += every) {
        double a = d / 160, along = d > length ? length : d;
        px = circle ? cx + 160 * cos(a - M_PI / 2) : cx + along, py = circle ? cy + 160 * sin(a - M_PI / 2) : cy;
        if (d == 0) touch_at(at, 0, 1, (int)px, (int)py);
        else {
            touch_at(at, 0, 1, (int)px, (int)py);
            double qa = (d - speed * every / 2) / 160; /* the ink is laid up to the middle between this report and the one before */
            double qx = circle ? cx + 160 * cos(qa - M_PI / 2) : cx + d - speed * every / 2, qy = circle ? cy + 160 * sin(qa - M_PI / 2) : cy;
            if (samples < SAMPLES && d <= length) sam[samples++] = (sample){stroked - 1, (int)qx, (int)qy, at, 0};
        }
        if (d >= length) { touch_at(at + every, 0, 0, (int)px, (int)py); s->samples_to = samples; return at + every; }
    }
    s->samples_to = samples;
    return t;
}
static int by_time(const void *a, const void *b) { double x = *(const double *)a, y = *(const double *)b; return (x > y) - (x < y); }
typedef struct { const char *name; double first, median, p95, worst; int n, missed, refreshes; double area; } row_out;
static int worse(const void *a, const void *b) { const row_out *x = a, *y = b; return (y->p95 > x->p95) - (y->p95 < x->p95); }

int main(int argc, char **argv) {
    static ink k;
    if (argc < 2) return fprintf(stderr, "usage: latency SKETCH_PROGRAM [report_ms]\n"), 2;
    double every = argc > 2 ? atof(argv[2]) : 8;
    char dir[] = "/tmp/latencyXXXXXX", path[400], tmp[400];
    if (!mkdtemp(dir) || pipe(wake) || chdir(dir)) return 2;
    fcntl(wake[0], F_SETFL, O_NONBLOCK), fcntl(wake[1], F_SETFL, O_NONBLOCK);
    mkdir("sk", 0755), mkdir("own", 0755), mkdir("trash", 0755), mkdir("places", 0700);
    setenv("INK_SKETCHES", "sk", 1), setenv("INK_SKETCH_OWN", "own", 1), setenv("INK_TRASH", "trash", 1);
    char here[300];
    if (!getcwd(here, sizeof here)) return 2;
    snprintf(path, sizeof path, "%s/sk", here), setenv("INK_SKETCHES", path, 1), snprintf(path, sizeof path, "%s/own", here), setenv("INK_SKETCH_OWN", path, 1), snprintf(path, sizeof path, "%s/trash", here), setenv("INK_TRASH", path, 1);
    snprintf(path, sizeof path, "%s", argv[1]);
    FILE *f = fopen("apps.txt", "w");
    fprintf(f, "home new %s\n", path), fclose(f);
    kit_open(getenv("INK_FONTS") ? getenv("INK_FONTS") : "");
    snprintf(tmp, sizeof tmp, "%s/socket", here);
    settings set = {.socket = tmp, .apps = "apps.txt", .places = "places", .home = "home", .ring_file = "ring", .power_file = "power", .hw = power_world_pretend("."), .log = fopen("ink.log", "a")};
    setvbuf(set.log, 0, _IOLBF, 0);
    host h = {0, take, let_go, waits, next, clock_of, room, degrees, awake, sleeps, shot};
    if (ink_open(&k, &h, &set)) return fprintf(stderr, "no socket\n"), 1;

    /* the list is up; a tap on "+ New drawing"; then the lines */
    pthread_t tick;
    pthread_create(&tick, 0, ticker, 0);
    double start = now_ms();
    while (!(k.front >= 0 && k.apps[k.front].page >= 0 && !k.due && now_ms() > start + 1200) && now_ms() < start + 20000 && ink_turn(&k) < 0) {}
    double t = now_ms() + 400;
    touch_at(t, 0, 1, 880, 119), touch_at(t + 60, 0, 0, 880, 119);
    t += 1600;
    static const struct { const char *name; int circle; double speed; int x, y; } plan[] = { /* each in a place of its own: what is new on the display is then the ink of that line */
        {"line, 0.05 dots/ms (4 mm/s)", 0, .05, 270, 250}, {"line, 0.25 dots/ms (20 mm/s)", 0, .25, 270, 370}, {"line, 1 dot/ms (85 mm/s)", 0, 1, 270, 490}, {"line, 3.5 dots/ms (300 mm/s)", 0, 3.5, 270, 610},
        {"circle, 0.25 dots/ms", 1, .25, 300, 940}, {"circle, 1 dot/ms", 1, 1, 770, 940}, {"circle, 3.5 dots/ms", 1, 3.5, 536, 1190}};
    for (size_t i = 0; i < sizeof plan / sizeof *plan; i++) t = finger_line(t, plan[i].name, plan[i].circle, plan[i].speed, every, plan[i].x, plan[i].y) + 1400; /* a pause: the display settles, the next line starts clean */
    pthread_t th;
    pthread_create(&th, 0, pacer, 0);
    while (ink_turn(&k) < 0 && now_ms() < t + 800) {}
    pthread_join(th, 0), ticking = 0, pthread_join(tick, 0);
    printf("Sketch line latency, the finger reports every %.0f ms. Times in ms from a report to the first refresh with that ink; the worst row first.\n", every);
    row_out out[64];
    int rows = 0;
    for (int s = 0; s < stroked; s++) {
        double lat[SAMPLES];
        int n = 0, missed = 0, refreshes = 0;
        double area = 0, last = strokes[s].down_at;
        for (int i = strokes[s].samples_from; i < strokes[s].samples_to; i++) { if (sam[i].seen) lat[n++] = fmax(0, sam[i].seen - sam[i].t); else missed++; if (sam[i].t > last) last = sam[i].t; }
        for (int i = 0; i < sends; i++) if (sent[i].t >= strokes[s].down_at && sent[i].t <= last + 400 && sent[i].b.y > 120 && sent[i].b.y < 1400) refreshes++, area += sent[i].b.w * (double)sent[i].b.h;
        qsort(lat, (size_t)n, sizeof *lat, by_time);
        double first = 0;
        for (int i = strokes[s].samples_from; i < strokes[s].samples_to; i++) if (sam[i].seen) { first = sam[i].seen - strokes[s].down_at; break; }
        out[rows++] = (row_out){strokes[s].name, first, n ? lat[n / 2] : 0, n ? lat[(int)(n * .95)] : 0, n ? lat[n - 1] : 0, n + missed, missed, refreshes, refreshes ? area / refreshes : 0};
    }
    qsort(out, (size_t)rows, sizeof *out, worse);
    printf("%-32s %8s %8s %8s %8s %6s %7s %9s %10s\n", "", "1st ink", "median", "p95", "worst", "places", "missing", "refreshes", "box dots");
    for (int i = 0; i < rows; i++) printf("%-32s %8.0f %8.0f %8.0f %8.0f %6d %7d %9d %10.0f\n", out[i].name, out[i].first, out[i].median, out[i].p95, out[i].worst, out[i].n, out[i].missed, out[i].refreshes, out[i].area);
    ink_close(&k);
    (void)writes, (void)gone;
    return 0;
}
