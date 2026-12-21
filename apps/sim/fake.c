/* fake.c: the fake Kindle behind fake.h. Included after the app's code, so it sees eink.h's names.
 *
 * The script comes on stdin, one command a line, in real px (apps/SPEC.md section 9). Commands are put on a
 * timeline: "wait MS" moves it on, "tap" and "swipe" take their own time. A command runs when the virtual clock
 * reaches its time; the clock moves when the app waits in poll() (to the next command, or the end of the app's
 * timeout) and by waited refreshes. Input records are stamped with their command's time. "dump", "keys" and the
 * end of the script happen only while the app waits with nothing to read. With SIM_PTY set, each write the app
 * makes to the shell is printed as "pty HEX" (apps/SPEC-space.md section 3).
 * "rk LINE" puts a line into the Mac's pipe (apps/realkeys.h, folder INK_SESSION_DIR) at that time; "rkreopen" has the shell close and open it
 * again; "dumpd FILE" is "dump" of what the display was sent (each refresh copies its box of the frame buffer); SIM_COUNT=1 prints "polls N" at the end.
 * "next" swipes left from the right edge. "ssid NAME" sets the connected network name.
 * "kb 0|1" and "homeswipe 0|1" call the app's hooks ink_set_kb_open() and ink_set_home_swipe() (desk/SPEC-1A.md
 * section 8). A screenshot goes to the folder INK_SHOT_DIR and prints "shot PATH W H", or "shot failed".
 * Two lines beyond the contracts. "slot N" (0..15) sends ABS_MT_SLOT N, as the Kindle's panel does when the next
 * records are about another finger; down, move and up then act on that finger. A script without it uses slot 0 only
 * and gets no ABS_MT_SLOT record, as with one finger on the Kindle. "lost" sends SYN_DROPPED: the kernel's queue
 * overflowed, so the script leaves out what was lost, for example an "up". "jump X Y": as the real panel reports two quick
 * taps, one finger that is suddenly elsewhere. SIM_DRAW_MS stresses that queue:
 * each update takes this many ms to submit, and more than 64 unread touch records cause SYN_DROPPED.
 *
 * The Terminal as front and session (apps/SPEC-session.md; sim-term sets sim_session). The script is read when the app
 * opens the screen, so each start brings its own, which begins at the clock's present time. Once the app has left, the rest of
 * its script goes on until the next start: "out" is what the hidden shell prints, finger lines are another app's (their
 * lifts go to /run/own/touch), "dump" and "keys" do nothing. The script's end ends the session; the front then prints
 * "exit 0" after "end". Any use of a closed device is a fault: the stand-in says so and aborts; a dot drawn while the screen is
 * closed is a use after free. An opened screen is all grey. SIM_LOG=FILE: every line also goes to that file, also those of a hidden
 * session, as "PROCESS MILLISECONDS LINE", with "open" and "close" lines for the devices. SIM_SHELL=PROGRAM: the shell is
 * that program on a real pty, and the clock is the Mac's.
 *
 * Any other app's socket is a real one: what it polls there is asked of the Mac. The other end (a test's program) lives in real time,
 * so before the virtual clock moves on, or a dump is made, it gets SIM_SOCK_MS of real time (default 20) to say something. */
#undef open
#undef close
#undef ioctl
#undef mmap
#undef munmap
#undef poll
#undef read
#undef write
#undef fcntl
#undef forkpty
#undef kill
#undef waitpid
#undef clock_gettime
#undef time
#undef fopen
#undef fclose
#undef sync
#undef exit

/* ---- app harness: undefs ---- */
#undef stat
#undef lstat
#undef access
#undef opendir
#undef mkdir
#undef mkfifo
#undef chmod
#undef rename
#undef unlink
#undef remove
#undef rmdir
#undef statvfs
#undef utime
#undef utimes
#undef fork
#undef execl
#undef execlp
#undef execv
#undef execvp
#undef system
#undef usleep
#undef sleep
/* ---- end app harness ---- */

#define SIM_W 1072
#define SIM_H 1448
#define SIM_PITCH 1088              /* wider than the screen, as a frame buffer's rows can be: catches W used for PITCH */
#define SIM_T0 1797588720000.0      /* 2026-12-18 10:12:00 UTC (3:42 PM in India), ms */
#define SIM_END_T (SIM_T0 + 864e5 * 365) /* a year on: the clock never gets here unless an app runs away */
enum { SIM_FB = 1000, SIM_TOUCH, SIM_KEY, SIM_MASTER };
#ifndef INK_SIM_FONT_DIR
#define INK_SIM_FONT_DIR "fonts" /* build.sh sets Inkwell's font folder; INK_SIM_FONTS overrides */
#endif

const char *__asan_default_options(void);
const char *__asan_default_options(void) { return "detect_leaks=0"; } /* the apps keep their memory to the end, as on the Kindle */

static unsigned char *sim_fb;
static double sim_now = SIM_T0;
static const char *sim_fonts;
static int sim_pty;            /* SIM_PTY is set: each write to the shell is printed as "pty HEX" */
static int sim_draw_ms;
int sim_glide = 1;             /* 0: sim-probe, whose tests list every place */
static void (*sim_keys)(void); /* the "keys" line: prints the keys on screen (sim-term sets it) */

static long sim_npolls;        /* SIM_COUNT=1: the stand-in says at its end how often the app waited (a test of "no extra wake-ups") */
static int sim_session;        /* the app may be front and session: see above */
static const char *sim_shell;  /* SIM_SHELL */
static int sim_real;           /* SIM_REALTIME is set: the clock is the Mac's, so that a real helper process (a test's service) gets its time */
static int sim_real_master = -1; /* its pty */
static double sim_base;        /* the Mac's clock at the virtual clock's start */
static FILE *sim_log;          /* SIM_LOG */
static int sim_isopen[3];      /* the screen, the touch panel, the power button */

static double sim_mac_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static double sim_clock(void) { if (sim_shell || sim_real) sim_now = SIM_T0 + sim_mac_ms() - sim_base; return sim_now; }
static int sim_hidden(void) { return sim_session && !sim_isopen[0]; }
static double sim_note_ms;      /* not 0: what is noted now happened then */
static void sim_note(const char *fmt, ...) {
    va_list ap;
    if (!sim_log) return;
    char line[512];
    va_start(ap, fmt);
    vsnprintf(line, sizeof line, fmt, ap);
    va_end(ap);
    fprintf(sim_log, "%d %.0f %s\n", (int)getpid(), sim_note_ms ? sim_note_ms : sim_mac_ms(), line);
}
static void sim_use(int fd, const char *what) {
    if (!sim_session || fd < SIM_FB || fd >= SIM_MASTER || sim_isopen[fd - SIM_FB]) return;
    sim_note("FAULT %s on closed device %d", what, fd - SIM_FB);
    fprintf(stderr, "sim: %s on closed device %d\n", what, fd - SIM_FB);
    abort();
}

/* ---- what goes to stdout -------------------------------------------------------------------------------------- */

/* A refresh is printed once it is known whether the app waits for it: at its wait, or before the next line. */
static struct { int on, top, bottom, left, right, wf, full, finish, inv; unsigned marker; double at; } sim_pend; /* at: when it was sent, for SIM_LOG */
static const char *sim_wf_name(int wf) { return wf == WF_A2 ? "A2" : wf == WF_DU ? "DU" : wf == WF_GC16 ? "GC16" : wf == WF_GL16 ? "GL16" : "?"; }
static double sim_wf_ms(int wf, int temp) { /* frames of 11.8 ms by the maker's table (apps/tests/fps/waveform.py) */
    static const int n[][4] = {{3, 35, 73, 131}, {6, 31, 65, 116}, {9, 28, 57, 102}, {12, 24, 51, 90}, {15, 21, 43, 77}, {18, 17, 37, 66}, {21, 15, 31, 55}, {24, 12, 26, 46}, {0x1000, 10, 22, 38}, {0x1001, 15, 31, 55}};
    int i = 0;
    while (temp >= n[i][0]) i++;
    return n[i][wf == WF_A2 ? 1 : wf == WF_DU ? 2 : 3] * 11.8 + 25;
}
static unsigned sim_sent;   /* the last refresh's marker, and when the panel is done with it */
static double sim_done;
static void sim_flush(int wait) {
    if (!sim_pend.on) return;
    sim_pend.on = 0;
    printf("%s top=%d bottom=%d left=%d right=%d wf=%s full=%d wait=%d", sim_pend.finish ? "finish" : "refresh", sim_pend.top, sim_pend.bottom, sim_pend.left, sim_pend.right, sim_wf_name(sim_pend.wf), sim_pend.full, wait);
    if (sim_pend.inv) printf(" inv=1");
    putchar('\n');
    sim_note_ms = sim_pend.at;
    sim_note("%s top=%d bottom=%d wf=%s full=%d", sim_pend.finish ? "finish" : "refresh", sim_pend.top, sim_pend.bottom, sim_wf_name(sim_pend.wf), sim_pend.full);
    sim_note_ms = 0;
}
static void sim_out(const char *fmt, ...) {
    va_list ap;
    sim_flush(0);
    va_start(ap, fmt);
    vprintf(fmt, ap);
    va_end(ap);
    putchar('\n');
    if (!sim_log) return;
    char line[256];
    va_start(ap, fmt);
    vsnprintf(line, sizeof line, fmt, ap);
    va_end(ap);
    sim_note("%s", line);
}
static void sim_exit(int code) {
    sim_flush(0);
    if (getenv("SIM_COUNT")) printf("polls %ld\n", sim_npolls);
    printf("exit %d\n", code), sim_note("exit %d", code);
    fflush(stdout);
    exit(code);
}

/* ---- the script ----------------------------------------------------------------------------------------------- */

enum { S_DOWN, S_MOVE, S_UP, S_POWER, S_SET, S_WAKE, S_OUT, S_DUMP, S_KEYS, S_END, S_SLOT, S_KB, S_HOMESWIPE, S_LOST, S_JUMP, S_RK, S_DUMPD, S_RKREOPEN, S_SSID };
enum { V_BATT, V_CHARGING, V_WIFI, V_MAC, V_LIGHT, V_WIFIOFF, VALS };
static const char *const sim_val_name[VALS] = {"battery", "charging", "wifi", "mac", "light", "wifioff"};
typedef struct { double t; int kind, a, b; char *s; } sim_item;
static sim_item *sim_items;
static int sim_n, sim_cap, sim_at;
static char sim_ssid[33] = "Home";
static int sim_val[VALS] = {72, 0, 1, 1, 3238, 0};
static double sim_wake_ms = 60000;

static void sim_add(double t, int kind, int a, int b, const char *s) {
    if (sim_n == sim_cap && !(sim_items = realloc(sim_items, (sim_cap = sim_cap ? 2 * sim_cap : 256) * sizeof *sim_items))) abort();
    sim_items[sim_n++] = (sim_item){t, kind, a, b, s ? strdup(s) : 0};
}
/* Reads exactly n whole numbers from s, and nothing else. */
static int sim_nums(const char *s, int *v, int n) {
    for (int i = 0; i < n; i++) {
        char *end;
        long x = strtol(s, &end, 10);
        if (end == s || x < -1000000000 || x > 1000000000) return 0;
        v[i] = (int)x, s = end;
    }
    while (*s == ' ' || *s == '\t') s++;
    return *s == 0;
}
static void sim_trim(char *s) { size_t n = strlen(s); while (n && (s[n - 1] == ' ' || s[n - 1] == '\t')) s[--n] = 0; }
static void sim_script(FILE *in) {
    char line[4096], word[32], arg[4096];
    double t = sim_clock();
    int no = 0, v[5], k;
    while (fgets(line, sizeof line, in)) {
        no++;
        line[strcspn(line, "\r\n")] = 0;
        k = 0;
        if (sscanf(line, " %31s%n", word, &k) < 1 || word[0] == '#') continue;
        const char *rest = line + k;
        if (!strcmp(word, "next") && sim_nums(rest, v, 0)) {
            snprintf(arg, sizeof arg, "%d %d %d %d 150", SIM_W - 40, SIM_H / 2, SIM_W - 340, SIM_H / 2);
            strcpy(word, "swipe"), rest = arg;
        }
        int ok = 1;
        if (!strcmp(word, "down") && (ok = sim_nums(rest, v, 2))) sim_add(t, S_DOWN, v[0], v[1], 0);
        else if (!strcmp(word, "move") && (ok = sim_nums(rest, v, 2))) sim_add(t, S_MOVE, v[0], v[1], 0);
        else if (!strcmp(word, "jump") && (ok = sim_nums(rest, v, 2))) sim_add(t, S_JUMP, v[0], v[1], 0);
        else if (!strcmp(word, "up") && (ok = sim_nums(rest, v, 0))) sim_add(t, S_UP, 0, 0, 0);
        else if (!strcmp(word, "tap") && (ok = sim_nums(rest, v, 2))) sim_add(t, S_DOWN, v[0], v[1], 0), t += 60, sim_add(t, S_UP, 0, 0, 0);
        else if (!strcmp(word, "swipe") && (ok = sim_nums(rest, v, 5) && v[4] > 0)) {
            sim_add(t, S_DOWN, v[0], v[1], 0);
            for (int ms = 10; ms < v[4]; ms += 10) /* the straight line, a report every 10 ms */
                sim_add(t + ms, S_MOVE, (int)floor(v[0] + (v[2] - v[0]) * (double)ms / v[4] + 0.5), (int)floor(v[1] + (v[3] - v[1]) * (double)ms / v[4] + 0.5), 0);
            t += v[4];
            sim_add(t, S_MOVE, v[2], v[3], 0);
            sim_add(t, S_UP, 0, 0, 0);
        } else if (!strcmp(word, "wait") && (ok = sim_nums(rest, v, 1) && v[0] >= 0)) t += v[0];
        else if (!strcmp(word, "power") && (ok = sim_nums(rest, v, 0))) sim_add(t, S_POWER, 0, 0, 0);
        else if (!strcmp(word, "wake") && (ok = sim_nums(rest, v, 1) && v[0] >= 0)) sim_add(t, S_WAKE, v[0], 0, 0);
        else if (!strcmp(word, "ssid")) sim_add(t, S_SSID, 0, 0, *rest ? rest + 1 : rest);
        else if (!strcmp(word, "out")) sim_add(t, S_OUT, 0, 0, *rest == ' ' ? rest + 1 : rest);
        else if (!strcmp(word, "keys") && (ok = sim_nums(rest, v, 0))) sim_add(t, S_KEYS, 0, 0, 0);
        else if (!strcmp(word, "slot") && (ok = sim_nums(rest, v, 1) && v[0] >= 0 && v[0] < 16)) sim_add(t, S_SLOT, v[0], 0, 0);
        else if (!strcmp(word, "kb") && (ok = sim_nums(rest, v, 1))) sim_add(t, S_KB, v[0], 0, 0);
        else if (!strcmp(word, "homeswipe") && (ok = sim_nums(rest, v, 1))) sim_add(t, S_HOMESWIPE, v[0], 0, 0);
        else if (!strcmp(word, "lost") && (ok = sim_nums(rest, v, 0))) sim_add(t, S_LOST, 0, 0, 0);
        else if (!strcmp(word, "dump") && (ok = sscanf(rest, " %4000[^\n]", arg) == 1)) sim_trim(arg), sim_add(t, S_DUMP, 0, 0, arg);
        else if (!strcmp(word, "dumpd") && (ok = sscanf(rest, " %4000[^\n]", arg) == 1)) sim_trim(arg), sim_add(t, S_DUMPD, 0, 0, arg);
        else if (!strcmp(word, "rkreopen") && (ok = sim_nums(rest, v, 0))) sim_add(t, S_RKREOPEN, 0, 0, 0);
        else if (!strcmp(word, "rk")) sim_add(t, S_RK, 0, 0, *rest == ' ' ? rest + 1 : rest);
        else {
            int i = 0;
            while (i < VALS && strcmp(word, sim_val_name[i])) i++;
            if (i < VALS && (ok = sim_nums(rest, v, 1))) sim_add(t, S_SET, i, v[0], 0);
            else ok = 0;
        }
        if (!ok) { fprintf(stderr, "sim: script line %d: cannot read: %s\n", no, line); exit(2); }
    }
    sim_add(t, S_END, 0, 0, 0);
}

/* ---- the kernel's input queues -------------------------------------------------------------------------------- */

typedef struct { struct input_event *ev; int n, r, cap; } sim_queue;
static sim_queue sim_tq, sim_kq; /* touch panel, power button */
static char *sim_oq;             /* the shell's output, not yet read */
static size_t sim_oq_n, sim_oq_r;
static int sim_kx[16], sim_ky[16], sim_id = 100; /* each finger's last place (the panel leaves out what did not change) */
static int sim_slot;                              /* the finger the script's down, move and up are about */
static char sim_touchfile[64] = "0 0\n";

static void sim_push(sim_queue *q, double t, int type, int code, int value) {
    if (q->n == q->cap && !(q->ev = realloc(q->ev, (q->cap = q->cap ? 2 * q->cap : 256) * sizeof *q->ev))) abort();
    struct input_event *e = &q->ev[q->n++];
    memset(e, 0, sizeof *e);
    e->time.tv_sec = (time_t)floor(t / 1000);
    e->time.tv_usec = (suseconds_t)((t - e->time.tv_sec * 1000.0) * 1000);
    e->type = (unsigned short)type, e->code = (unsigned short)code, e->value = value;
}
static double sim_kt; /* since when the finger rests: less than 16 px at a time is rest */
static void sim_place(double t, int x, int y) {
    if (abs(x - sim_kx[sim_slot]) >= 16 || abs(y - sim_ky[sim_slot]) >= 16) sim_kt = t;
    if (x != sim_kx[sim_slot]) sim_push(&sim_tq, t, EV_ABS, ABS_MT_POSITION_X, sim_kx[sim_slot] = x);
    if (y != sim_ky[sim_slot]) sim_push(&sim_tq, t, EV_ABS, ABS_MT_POSITION_Y, sim_ky[sim_slot] = y);
}

static void sim_sleep_now(void) {
    sim_out("sleep");
    sim_now += sim_wake_ms, sim_base -= sim_wake_ms;
    sim_wake_ms = 60000;
    sim_out("wake");
}

/* Which dots the panel last showed inverted: one bit a dot. */
static uint8_t sim_inv[(SIM_W * SIM_H + 7) / 8];
static void sim_inv_set(int x, int y, int w, int h, int on) {
    if (x < 0) { w += x; x = 0; }
    if (y < 0) { h += y; y = 0; }
    if (x + w > SIM_W) w = SIM_W - x;
    if (y + h > SIM_H) h = SIM_H - y;
    if (w <= 0 || h <= 0) return;
    for (int j = y; j < y + h; j++) {
        size_t base = (size_t)j * SIM_W;
        for (int i = x; i < x + w; i++) {
            size_t k = base + i;
            if (on) sim_inv[k >> 3] |= (uint8_t)(1u << (k & 7));
            else sim_inv[k >> 3] &= (uint8_t)~(1u << (k & 7));
        }
    }
}
static int sim_inv_get(int x, int y) {
    size_t k = (size_t)y * SIM_W + x;
    return (sim_inv[k >> 3] >> (k & 7)) & 1;
}
static unsigned char *sim_disp; /* what the display shows: the frame buffer's rows as each refresh took them (no waveform is modelled) */
static void sim_dump_of(const unsigned char *fb, const char *path) {
    FILE *f = fb ? fopen(path, "wb") : 0;
    if (!f) { fprintf(stderr, "sim: cannot write %s\n", path); return; }
    fprintf(f, "P5\n%d %d\n255\n", SIM_W, SIM_H);
    static unsigned char row[SIM_W];
    for (int y = 0; y < SIM_H; y++) {
        const unsigned char *src = fb + (size_t)y * SIM_PITCH;
        for (int x = 0; x < SIM_W; x++) row[x] = sim_inv_get(x, y) ? (unsigned char)~src[x] : src[x];
        fwrite(row, 1, SIM_W, f);
    }
    fclose(f);
}
static void sim_dump(const char *path) { sim_dump_of(sim_fb, path); }
/* The Mac's keys and mouse, as the Mac half would write them: "rk LINE" puts the line in the app's pipe at that time. */
static int sim_rk_fd = -1;
static int sim_fs_map(const char *path, char *out, size_t outsz, int is_write); /* sim-fs.c, below: the pipe is under SIM_ROOT when that is set */
static void sim_rk_put(const char *line) {
    if (sim_rk_fd < 0) {
        char m[4096];
        if (rk_where() != 0 || !sim_fs_map(rk_path_, m, sizeof m, 1) || (sim_rk_fd = open(m, O_RDWR | O_NONBLOCK | O_CLOEXEC)) < 0) { fprintf(stderr, "sim: rk: no pipe (INK_SESSION_DIR?)\n"); return; }
    }
    size_t n = strlen(line);
    char *b = malloc(n + 1);
    if (!b) abort();
    memcpy(b, line, n), b[n] = '\n';
    if (write(sim_rk_fd, b, n + 1) != (ssize_t)(n + 1)) fprintf(stderr, "sim: rk: write failed\n");
    free(b);
}

static void sim_exec(const sim_item *it) {
    int n = sim_tq.n;
    switch (it->kind) {
    case S_DOWN: sim_push(&sim_tq, it->t, EV_ABS, ABS_MT_TRACKING_ID, sim_id++), sim_place(it->t, it->a, it->b), sim_kt = it->t; break;
    case S_MOVE: { /* a real finger that rested sets out before it is far away: a first report 20 px on its way */
        int dx = it->a - sim_kx[sim_slot], dy = it->b - sim_ky[sim_slot], far = abs(dx) > abs(dy) ? abs(dx) : abs(dy);
        if (far >= 48 && sim_glide && it->t - sim_kt >= 60) sim_place(it->t, sim_kx[sim_slot] + dx * 20 / far, sim_ky[sim_slot] + dy * 20 / far), sim_push(&sim_tq, it->t, EV_SYN, SYN_REPORT, 0);
        sim_place(it->t, it->a, it->b);
        break;
    }
    case S_JUMP: sim_place(it->t, it->a, it->b); break; /* what the panel makes of a lift and a landing elsewhere within one scan */
    case S_UP:
        sim_push(&sim_tq, it->t, EV_ABS, ABS_MT_TRACKING_ID, -1);
        if (sim_hidden()) snprintf(sim_touchfile, sizeof sim_touchfile, "%d %d\n", sim_kx[sim_slot], sim_ky[sim_slot]);
        break;
    case S_POWER:
        sim_push(&sim_kq, it->t, EV_KEY, KEY_POWER, 1), sim_push(&sim_kq, it->t, EV_SYN, SYN_REPORT, 0);
        sim_push(&sim_kq, it->t, EV_KEY, KEY_POWER, 0), sim_push(&sim_kq, it->t, EV_SYN, SYN_REPORT, 0);
        break;
    case S_SSID: snprintf(sim_ssid, sizeof sim_ssid, "%s", it->s); break;
    case S_SET: sim_val[it->a] = it->b; break;
    case S_WAKE: sim_wake_ms = it->a; break;
    case S_OUT: {
        size_t len = strlen(it->s);
        if (!(sim_oq = realloc(sim_oq, sim_oq_n + len + 2))) abort();
        memcpy(sim_oq + sim_oq_n, it->s, len), memcpy(sim_oq + sim_oq_n + len, "\r\n", 2), sim_oq_n += len + 2;
        break;
    }
    case S_DUMP: sim_dump(it->s); break;
    case S_DUMPD: sim_dump_of(sim_disp, it->s); break;
    case S_RK: sim_rk_put(it->s); break;
    case S_RKREOPEN: ink_rk_reopen(); break; /* the shell closes the Mac's pipe and opens it again */
    case S_KEYS:
        if (sim_hidden()) break;
        if (sim_keys) sim_keys();
        sim_out("keys end");
        break;
    case S_END: if (sim_hidden()) break; sim_flush(0), getenv("SIM_COUNT") && printf("polls %ld\n", sim_npolls), printf("end\n"), fflush(stdout), sim_note("end"), exit(0);
    case S_SLOT: sim_push(&sim_tq, it->t, EV_ABS, ABS_MT_SLOT, sim_slot = it->a), n = sim_tq.n; break; /* no report of its own */
    case S_KB: ink_set_kb_open(it->a); break;
    case S_HOMESWIPE: ink_set_home_swipe(it->a); break;
    case S_LOST: sim_push(&sim_tq, it->t, EV_SYN, SYN_DROPPED, 0); break;
    }
    if (sim_tq.n > n) sim_push(&sim_tq, it->t, EV_SYN, SYN_REPORT, 0); /* a report ends with SYN_REPORT */
}

static int sim_has(int fd) {
    if (fd == SIM_TOUCH) return sim_tq.r < sim_tq.n;
    if (fd == SIM_KEY) return sim_kq.r < sim_kq.n;
    if (fd == SIM_MASTER) return sim_oq_r < sim_oq_n;
    return 0;
}
/* Of an app without a session (its own sockets are sim_ready_real's). */
static int sim_is_socket(int fd) {
    struct stat st;
    return !sim_session && fd >= 0 && fd < SIM_FB && fstat(fd, &st) == 0 && S_ISSOCK(st.st_mode);
}
/* The shell's pipe of the Mac's keys (realkeys.h) of an app without a session: asked at once, never waited for (the script's "rk" lines fill it). */
static int sim_is_pipe(int fd) {
    struct stat st;
    return !sim_session && fd >= 0 && fd < SIM_FB && fstat(fd, &st) == 0 && S_ISFIFO(st.st_mode);
}
static int sim_ready(struct pollfd *p, nfds_t n) {
    int r = 0;
    for (nfds_t i = 0; i < n; i++)
        if (sim_is_socket(p[i].fd) || sim_is_pipe(p[i].fd)) r += poll(&p[i], 1, 0) > 0;
        else sim_use(p[i].fd, "poll"), r += (p[i].revents = sim_has(p[i].fd) ? POLLIN : 0) != 0;
    return r;
}
/* The same for the Mac's own files among them: sockets, and a real shell's pty. Waits at most ms (-1: for ever). */
static int sim_ready_real(struct pollfd *p, nfds_t n, double ms) {
    struct pollfd q[8];
    int r = 0;
    for (nfds_t i = 0; i < n && i < 8; i++) q[i] = (struct pollfd){p[i].fd < SIM_FB ? p[i].fd : -1, p[i].events, 0};
    if (poll(q, n < 8 ? n : 8, ms < 0 ? -1 : (int)ceil(ms)) <= 0) return 0;
    for (nfds_t i = 0; i < n && i < 8; i++) if (q[i].revents) p[i].revents = q[i].revents, r++;
    return r;
}
/* Gives the other end of a polled socket its real time. Returns whether something came. */
static int sim_sock_wait(struct pollfd *p, nfds_t n) {
    const char *ms = getenv("SIM_SOCK_MS");
    for (nfds_t i = 0; i < n; i++) if (sim_is_socket(p[i].fd)) return poll(&p[i], 1, ms ? atoi(ms) : 20) > 0; /* one socket is all an app has */
    return 0;
}
/* Runs the commands whose time has come. A dump, a keys line and the end wait until the app waits (a poll with a
 * timeout) with nothing to read among what it polls. */
static void sim_run(struct pollfd *p, nfds_t n, int waiting) {
    while (sim_at < sim_n && sim_items[sim_at].t <= sim_clock()) {
        const sim_item *it = &sim_items[sim_at];
        if ((it->kind == S_DUMP || it->kind == S_DUMPD || it->kind == S_KEYS || it->kind == S_END) && (!waiting || sim_ready(p, n) || sim_sock_wait(p, n))) return;
        sim_at++;
        sim_exec(it);
    }
}

/* ---- the system calls ----------------------------------------------------------------------------------------- */

static int sim_poll(struct pollfd *p, nfds_t n, int timeout) {
    if (timeout != 0) sim_npolls++;
    double end = timeout < 0 ? SIM_END_T : sim_clock() + timeout;
    for (;;) {
        sim_run(p, n, timeout != 0); /* a poll that does not wait is not the app waiting: no dump, no end */
        int r = sim_ready(p, n);
        if (sim_session && (sim_shell || !sim_hidden() || sim_at == sim_n)) r += sim_ready_real(p, n, 0); /* a hidden app's script ends before the next start is seen */
        if (r || timeout == 0) return r; /* a poll that does not wait never moves the clock (a dump or the end may be due now) */
        if (sim_sock_wait(p, n)) continue;
        double next = sim_at < sim_n ? sim_items[sim_at].t : SIM_END_T;
        if (sim_shell || sim_real || (sim_hidden() && sim_at == sim_n)) { /* real time passes */
            double until = next < end ? next : end;
            if (end <= sim_clock()) return 0;
            sim_ready_real(p, n, until >= SIM_END_T ? -1 : until > sim_now ? until - sim_now : 1);
            continue;
        }
        if (next > end) { sim_now = end; return 0; }
        if (next > sim_now) sim_now = next;
        if (sim_now >= SIM_END_T) { fprintf(stderr, "sim: the app waits for ever\n"); exit(3); }
    }
}
static ssize_t sim_read_queue(sim_queue *q, void *buf, size_t n) {
    int k = q->n - q->r, room = (int)(n / sizeof *q->ev);
    if (k > room) k = room;
    if (k <= 0) { errno = EAGAIN; return -1; }
    memcpy(buf, q->ev + q->r, k * sizeof *q->ev);
    q->r += k;
    return k * (ssize_t)sizeof *q->ev;
}
static ssize_t sim_read(int fd, void *buf, size_t n) {
    if (fd < SIM_FB) return read(fd, buf, n);
    sim_use(fd, "read");
    sim_run(0, 0, 0); /* the records of everything that has happened by now */
    if (fd == SIM_TOUCH) {
        if (sim_draw_ms && sim_tq.n - sim_tq.r > 64) {
            sim_out("SYN_DROPPED %d", sim_tq.n - sim_tq.r);
            sim_tq.r = sim_tq.n;
            sim_push(&sim_tq, sim_now, EV_SYN, SYN_DROPPED, 0);
            sim_push(&sim_tq, sim_now, EV_SYN, SYN_REPORT, 0);
        }
        return sim_read_queue(&sim_tq, buf, n);
    }
    if (fd == SIM_KEY) return sim_read_queue(&sim_kq, buf, n);
    if (fd == SIM_MASTER && sim_oq_r < sim_oq_n) {
        size_t k = sim_oq_n - sim_oq_r < n ? sim_oq_n - sim_oq_r : n;
        memcpy(buf, sim_oq + sim_oq_r, k);
        sim_oq_r += k;
        if (sim_oq_r == sim_oq_n) sim_oq_r = sim_oq_n = 0;
        return (ssize_t)k;
    }
    errno = EAGAIN;
    return -1;
}
static ssize_t sim_write(int fd, const void *buf, size_t n) {
    int shell = fd == SIM_MASTER || (fd >= 0 && fd == sim_real_master);
    if (fd < SIM_FB && !shell) return sim_fs_write(fd, buf, n); /* app harness */
    if (shell) { /* what the terminal typed: on stderr, so stdout keeps the contract's lines only */
        fprintf(stderr, "sim: typed \"");
        for (size_t i = 0; i < n; i++) {
            unsigned char c = ((const unsigned char *)buf)[i];
            if (c >= 32 && c < 127 && c != '"' && c != '\\') fputc(c, stderr);
            else fprintf(stderr, "\\x%02x", c);
        }
        fprintf(stderr, "\"\n");
        if (sim_pty) { /* SIM_PTY: the bytes of this one write, on stdout in order with the refreshes */
            char *hex = malloc(2 * n + 1);
            if (!hex) abort();
            for (size_t i = 0; i < n; i++) snprintf(hex + 2 * i, 3, "%02x", ((const unsigned char *)buf)[i]);
            hex[2 * n] = 0;
            sim_out("pty %s", hex);
            free(hex);
        }
    }
    return fd < SIM_FB ? write(fd, buf, n) : (ssize_t)n;
}
/* The Kindle's own places: never the Mac's (a missing file there, as on a Kindle without it). */
static int sim_kindle_path(const char *path) {
    static const char *const kindle[] = {"/sys/", "/run/", "/mnt/", "/dev/", "/proc/", "/etc/", "/root/", "/usr/", "/var/"};
    static const char *const ours[] = {"INK_SHELL_DIR", "INK_SHOT_DIR", "INK_SESSION_DIR"}; /* these folders are the Mac's, also in a temporary folder under /var/ */
    for (int i = 0; i < 3; i++) {
        const char *dir = getenv(ours[i]);
        if (dir && *dir && !strncmp(path, dir, strlen(dir))) return 0;
    }
    for (unsigned i = 0; i < sizeof kindle / sizeof *kindle; i++) if (!strncmp(path, kindle[i], strlen(kindle[i]))) return 1;
    return 0;
}
/* A device opens. The screen is the first: it brings the start's script, and what the queues held was for another app. */
static int sim_device(int fd) {
    sim_isopen[fd - SIM_FB] = 1;
    sim_note("open %s", fd == SIM_FB ? "screen" : fd == SIM_TOUCH ? "touch" : "power");
    if (!sim_session || fd != SIM_FB) return fd;
    for (int i = 0; i < sim_n; i++) free(sim_items[i].s);
    sim_n = sim_at = sim_slot = sim_tq.n = sim_tq.r = sim_kq.n = sim_kq.r = 0;
    clearerr(stdin), sim_script(stdin);
    return fd;
}
static int sim_open(const char *path, int flags, ...) {
    if (!strcmp(path, "/dev/fb0")) return sim_device(SIM_FB);
    if (!strcmp(path, "/dev/input/event0")) return sim_device(SIM_TOUCH);
    if (!strcmp(path, "/dev/input/event1")) return sim_device(SIM_KEY);
    if (!strcmp(path, "/dev/null")) return open("/dev/null", flags); /* app harness */
    if (!strncmp(path, "/dev/", 5)) { errno = ENOENT; return -1; }
    if (!strncmp(path, FONT_DIR, strlen(FONT_DIR))) {
        if (flags & (O_WRONLY | O_RDWR | O_CREAT | O_TRUNC | O_APPEND)) { errno = EACCES; return -1; } /* app harness */
        char p[1024];
        snprintf(p, sizeof p, "%s/%s", sim_fonts, path + strlen(FONT_DIR));
        return open(p, flags);
    }
    va_list ap;
    va_start(ap, flags);
    int mode = flags & O_CREAT ? va_arg(ap, int) : 0;
    va_end(ap);
    return sim_fs_open(path, flags, mode); /* app harness */
}
static int sim_close(int fd) {
    if (fd >= 0 && fd == sim_real_master) sim_real_master = -1;
    if (fd < SIM_FB) return close(fd);
    sim_use(fd, "close");
    if (fd == SIM_FB) sim_flush(0);
    if (fd < SIM_MASTER) sim_isopen[fd - SIM_FB] = 0, sim_note("close %s", fd == SIM_FB ? "screen" : fd == SIM_TOUCH ? "touch" : "power");
    return 0;
}
static int sim_fcntl(int fd, int cmd, ...) {
    va_list ap;
    va_start(ap, cmd);
    int v = va_arg(ap, int);
    va_end(ap);
    return (fd >= 0 && fd == sim_real_master) || sim_is_socket(fd) ? fcntl(fd, cmd, v) : 0;
}
static void sim_fb_new(void) {
    if (!(sim_fb = malloc((size_t)SIM_PITCH * SIM_H)) || !(sim_disp = malloc((size_t)SIM_PITCH * SIM_H))) abort();
    memset(sim_fb, 0x80, (size_t)SIM_PITCH * SIM_H); /* grey: whatever nobody drew shows */
    memset(sim_disp, 0x80, (size_t)SIM_PITCH * SIM_H);
}
static void *sim_mmap(void *a, size_t len, int prot, int flags, int fd, off_t off) {
    if (fd != SIM_FB) return mmap(a, len, prot, flags, fd, off);
    if (!sim_fb) sim_fb_new();
    return sim_fb;
}
static int sim_munmap(void *a, size_t len) {
    if (a != sim_fb) return munmap(a, len);
    free(sim_fb), sim_fb = 0, free(sim_disp), sim_disp = 0;
    return 0;
}
static int sim_ioctl(int fd, unsigned long req, void *arg) {
    if (fd >= 0 && fd == sim_real_master) return ioctl(fd, req, arg);
    sim_use(fd, "ioctl");
    if (fd == SIM_FB) {
        if (req == FBIOGET_VSCREENINFO) {
            struct fb_var_screeninfo *v = arg;
            memset(v, 0, sizeof *v);
            v->xres = v->xres_virtual = SIM_W, v->yres = v->yres_virtual = SIM_H, v->bits_per_pixel = 8;
            return 0;
        }
        if (req == FBIOGET_FSCREENINFO) {
            struct fb_fix_screeninfo *f = arg;
            memset(f, 0, sizeof *f);
            f->smem_len = SIM_PITCH * SIM_H, f->line_length = SIM_PITCH;
            return 0;
        }
        if (req == MXCFB_SEND_UPDATE) {
            const struct mxcfb_update_data *u = arg;
            sim_now += sim_draw_ms;
            sim_flush(0);
            sim_sent = u->marker, sim_done = sim_now + sim_wf_ms((int)u->waveform, u->temp);
            sim_pend.on = 1, sim_pend.at = sim_mac_ms(), sim_pend.finish = 0, sim_pend.marker = u->marker, sim_pend.wf = (int)u->waveform, sim_pend.full = (int)u->mode;
            sim_pend.inv = (u->flags & 1u) != 0;
            sim_pend.top = (int)u->region.top, sim_pend.bottom = (int)(u->region.top + u->region.height) - 1;
            sim_pend.left = (int)u->region.left, sim_pend.right = (int)(u->region.left + u->region.width) - 1;
            sim_inv_set(sim_pend.left, sim_pend.top, (int)u->region.width, (int)u->region.height, sim_pend.inv);
            if (sim_disp && sim_pend.top >= 0 && sim_pend.bottom < SIM_H && sim_pend.left >= 0 && sim_pend.right < SIM_W)
                for (int j = sim_pend.top; j <= sim_pend.bottom; j++)
                    memcpy(sim_disp + (size_t)j * SIM_PITCH + sim_pend.left, sim_fb + (size_t)j * SIM_PITCH + sim_pend.left, (size_t)(sim_pend.right - sim_pend.left + 1));
            if (sim_pend.top < 0 || sim_pend.bottom >= SIM_H || sim_pend.left < 0 || sim_pend.right >= SIM_W) fprintf(stderr, "sim: a refresh outside the screen\n");
            return 0;
        }
        if (req == 0x40044637u) { sim_pend.finish = 1, sim_now += 17; return 0; } /* only desk/panel.h waits until the driver has the dots */
        if (req == MXCFB_WAIT_FOR_UPDATE_COMPLETE) {
            const unsigned *m = arg;
            if (sim_pend.on && sim_pend.marker == m[0]) sim_flush(1);
            if (m[0] == sim_sent && sim_done > sim_now) { if (sim_shell || sim_real) usleep((useconds_t)((sim_done - sim_now) * 1000)); sim_now = sim_done; }
            return 0;
        }
    } else if (fd == SIM_TOUCH) {
        if (req == EVIOCGABS(ABS_MT_POSITION_X) || req == EVIOCGABS(ABS_MT_POSITION_Y)) {
            struct input_absinfo *a = arg;
            memset(a, 0, sizeof *a);
            a->maximum = req == EVIOCGABS(ABS_MT_POSITION_X) ? SIM_W - 1 : SIM_H - 1; /* one unit is one px */
            return 0;
        }
        if (req == EVIOCGNAME(64)) { strcpy(arg, "cyttsp4_mt"); return 0; }
    } else if (fd == SIM_KEY) {
        if (req == EVIOCGNAME(64)) { strcpy(arg, "max77696-onkey"); return 0; }
        if ((req & 0xff00ffffu) == (EVIOCGKEY(0) & 0xff00ffffu)) return 0; /* app harness */
    } else if (fd == SIM_MASTER) {
        return 0;
    }
    errno = ENOTTY;
    return -1;
}
static pid_t sim_forkpty(int *m, char *name, void *t, void *ws) {
    if (!sim_shell) { *m = SIM_MASTER; return 4242; }
    pid_t p = forkpty(m, name, t, ws);
    if (p > 0) sim_real_master = *m;
    return p;
}
static int sim_kill(pid_t p, int s) { return sim_session && p != 4242 ? kill(p, s) : sim_fs_kill(p, s); } /* app harness */
static pid_t sim_waitpid(pid_t p, int *st, int o) { return sim_fs_waitpid(p, st, o); } /* app harness */
static int sim_clock_gettime(clockid_t c, struct timespec *ts) {
    (void)c; /* one clock: the wall clock never jumps here */
    sim_clock();
    ts->tv_sec = (time_t)floor(sim_now / 1000);
    ts->tv_nsec = (long)((sim_now - ts->tv_sec * 1000.0) * 1e6);
    return 0;
}
static time_t sim_time(time_t *t) {
    time_t v = (time_t)floor(sim_clock() / 1000);
    if (t) *t = v;
    return v;
}
static void sim_sync(void) {}

/* Files: /run/own/touch, the light, and suspend (upstream's own sleep uses them) are kept here. */
enum { F_TOUCH = 1, F_LIGHT, F_POWER };
static struct { FILE *f; int kind; char *buf; size_t len; } sim_files[8];
static FILE *sim_fopen(const char *path, const char *mode) {
    static char rbuf[64];
    if (strstr(path, "/display_temp_c") && getenv("SIM_TEMP")) return fmemopen(getenv("SIM_TEMP"), strlen(getenv("SIM_TEMP")), "r"); /* the display's sensor; without it there is none */
    int kind = !strcmp(path, TOUCH_STATE) ? F_TOUCH : !strcmp(path, SLEEP_LIGHT) ? F_LIGHT : !strcmp(path, "/sys/power/state") ? F_POWER : 0;
    if (!kind) return sim_fs_fopen(path, mode); /* app harness */
    if (mode[0] == 'r') {
        if (kind == F_TOUCH) snprintf(rbuf, sizeof rbuf, "%s", sim_touchfile);
        else if (kind == F_LIGHT) snprintf(rbuf, sizeof rbuf, "%d\n", sim_val[V_LIGHT]);
        else { errno = EACCES; return 0; }
        return rbuf[0] ? fmemopen(rbuf, strlen(rbuf), "r") : 0;
    }
    for (int i = 0; i < 8; i++)
        if (!sim_files[i].f) {
            sim_files[i].kind = kind;
            return sim_files[i].f = open_memstream(&sim_files[i].buf, &sim_files[i].len);
        }
    errno = EMFILE;
    return 0;
}
static int sim_fclose(FILE *f) {
    int i = 0, v, x, y;
    while (i < 8 && sim_files[i].f != f) i++;
    if (i == 8) return fclose(f);
    fclose(f);
    char *s = sim_files[i].buf;
    if (sim_files[i].kind == F_TOUCH && sscanf(s, "%d %d", &x, &y) == 2) snprintf(sim_touchfile, sizeof sim_touchfile, "%d %d\n", x, y), sim_out("touchfile %d %d", x, y);
    else if (sim_files[i].kind == F_LIGHT && sscanf(s, "%d", &v) == 1) sim_val[V_LIGHT] = v, sim_out("light %d", v);
    else if (sim_files[i].kind == F_POWER && !strncmp(s, "mem", 3)) sim_sleep_now();
    free(s);
    sim_files[i].f = 0, sim_files[i].buf = 0;
    return 0;
}

/* ---- desk/shell.h's device functions -------------------------------------------------------------------------- */

static double sh_dev_wall_ms(void) { return sim_clock(); }
static double sh_dev_steady_ms(void) { return sim_clock(); }
static long long sh_dev_seconds(void) { return (long long)floor(sim_clock() / 1000); }
static void sh_dev_status(sh_status *s) {
    sim_run(0, 0, 0); /* a value the script changed by now */
    s->batt = sim_val[V_BATT], s->charging = sim_val[V_CHARGING], s->wifi = sim_val[V_WIFI], s->mac = sim_val[V_MAC];
    const char *beat = getenv("SIM_MAC_LINK");
    if (beat) s->mac = sh_mac_link(beat);
    if (s->wifi) snprintf(s->ssid, sizeof s->ssid, "%s", sim_ssid);
}
static int sh_dev_light_get(void) { sim_run(0, 0, 0); return sim_val[V_LIGHT]; }
static void sh_dev_light_set(int v) { sim_use(SIM_FB, "light"), sim_val[V_LIGHT] = v, sim_out("light %d", v); }
static void sh_dev_light_save(int v) { sim_out("save light %d", v); }
static int sh_dev_wifi_off_marked(void) { sim_run(0, 0, 0); return sim_val[V_WIFIOFF]; }
static void sh_dev_wifi_switch(int on) { sim_val[V_WIFIOFF] = !on, sim_out("wifi %s", on ? "on" : "off"); }
static void sh_dev_sleep(void) { sim_use(SIM_FB, "sleep"), sim_sleep_now(); }
static int sh_dev_shot(const uint8_t *dots, int pitch, int w, int h, const char *path) {
    int r = shot_png(dots, pitch, w, h, path);
    if (r) sim_out("shot failed");
    else sim_out("shot %s %d %d", path, w, h);
    return r;
}

/* ---- start ---------------------------------------------------------------------------------------------------- */

/* Reads the script and sets the fake Kindle up. Call before the app's main. */
static void sim_start(void) {
    const char *touch = getenv("SIM_TOUCH");
    int x = 0, y = 0;
    setvbuf(stdout, 0, _IOLBF, 0);
    sim_fonts = getenv("INK_SIM_FONTS") ? getenv("INK_SIM_FONTS") : INK_SIM_FONT_DIR;
    sim_pty = getenv("SIM_PTY") && *getenv("SIM_PTY") && strcmp(getenv("SIM_PTY"), "0");
    if (getenv("SIM_DRAW_MS")) sim_draw_ms = atoi(getenv("SIM_DRAW_MS"));
    if (touch && sscanf(touch, "%d %d", &x, &y) != 2) { fprintf(stderr, "sim: SIM_TOUCH must be \"X Y\"\n"); exit(2); }
    snprintf(sim_touchfile, sizeof sim_touchfile, "%d %d\n", x, y);
    for (int i = 1; i < 16; i++) sim_kx[i] = sim_ky[i] = -1; /* another finger's first report always has its place */
    sim_kx[0] = x, sim_ky[0] = y; /* the touch panel's last place is where the file says the last finger was */
    sim_fb_new();
    if (getenv("SIM_LOG") && (sim_log = fopen(getenv("SIM_LOG"), "a"))) setvbuf(sim_log, 0, _IOLBF, 0);
    if (sim_session && getenv("SIM_SHELL") && *getenv("SIM_SHELL")) sim_shell = getenv("SIM_SHELL");
    sim_real = getenv("SIM_REALTIME") && *getenv("SIM_REALTIME") && strcmp(getenv("SIM_REALTIME"), "0");
    sim_base = sim_mac_ms();
    sim_fs_init(); /* app harness */
    if (!sim_session) sim_script(stdin); /* else when the screen opens */
}

/* ---- app harness: path mapping, children, virtual sleep (sim-fs.c) ---- */
#include "sim-fs.c"
/* ---- end app harness ---- */
