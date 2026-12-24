/* The mouse as a finger: the real Ink with a clock of its own and the pretend display of glass/ (it reads late, joins, waits), and an app that writes down what it hears.
 *   mouse_test [RUNS]      so many strokes by chance; prints the times at the end, then "N checks, M failed" */
#include <fcntl.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
#include "../../glass/glass_sim.h"
#include "../ink.h"

enum { W = WIRE_W, H = WIRE_H, HEAD = 120, ROWS = 9000 };
static int checks, failed;
static void check(int good, const char *what, long a, long b) { checks++; if (!good && failed++ < 40) printf("FAILED: %s (%ld, %ld)\n", what, a, b); }
static unsigned seed;
static int rnd(int n) { seed = seed * 1103515245u + 12345u; return (int)((seed >> 8) % (unsigned)n); }
static unsigned tick = 1, turns = 4; /* the longest ms between two; when Ink gets its turns: another chance than that of the strokes */
static int between(int a, int b) { return a + rnd(b - a + 1); }

/* ---- the world ---- */
static glass_sim s;
static ink k;
static char dir[] = "/tmp/mouse-test-XXXXXX";
static int ready[2]; /* there is always something to read here, so poll() never waits: only our clock goes on */
static struct { touch_raw r; } queue[64]; static int queued;
static glass_out display;
static int take(void *me, glass_out *out) { (void)me, *out = display; return 0; }
static void let_go(void *me) { (void)me; }
static int waits(void *me, struct pollfd *p, int most) { (void)me; if (most) p[0] = (struct pollfd){ready[0], POLLIN, 0}; return most > 0; }
static int next(void *me, event *e) {
    (void)me, *e = (event){.what = EVENT_NONE};
    if (!queued) return 0;
    e->what = EVENT_FINGER, e->finger = queue[0].r, memmove(queue, queue + 1, (size_t)--queued * sizeof *queue);
    return 1;
}
static double now(void *me) { (void)me; return s.clock; }
static long room(void *me) { (void)me; return 1 << 20; }
static int degrees(void *me) { (void)me; return 26; }
static int awake(void *me) { (void)me; return 1; }
static void nothing(void *me) { (void)me; }
static void shot(void *me, const paper *p) { (void)me, (void)p; }
/* A sheet with a paper in it. */
static roll in_sheet; static int sheet_taps;
static box sheet_open(void *me, double t, int turn) { (void)me, (void)t, (void)turn, memset(&in_sheet, 0, sizeof in_sheet), roll_paper(&in_sheet, (box){0, 100, W, 500}, 3000, 0, 1), in_sheet.hi = 3000; return (box){0, 0, W, 700}; }
static void sheet_draw(void *me, paper *p, box part) { (void)me, kit_fill(p, part, 170); for (int y = part.y; y < part.y + part.h; y++) if ((y + in_sheet.top) % 50 < 9) kit_fill(p, box_cut(part, (box){0, y, W, 1}), 0); }
static int sheet_touch(void *me, const gesture *g, box *changed) { (void)me, (void)changed; sheet_taps += g->what == TAP; return SHEET_STAYS; }
static int sheet_turn(void *me, double t, box *changed) { int a, b; (void)me; if (roll_step(&in_sheet, t, &a, &b) != ROLL_MOVED) return SHEET_STAYS; *changed = in_sheet.window; return roll_rests(&in_sheet) ? SHEET_STAYS : SHEET_MOVES; }
static double sheet_next(void *me) { (void)me; return roll_next(&in_sheet); }
static roll *sheet_rolls(void *me) { (void)me; return &in_sheet; }

/* ---- the app ---- */
typedef struct { int kind, x, y, w, h, row; } heard;
static struct { int sock, memory, shown, frame, busy, paper, pen, keys, turned, marked, typed, homes, twice; uint8_t *px; wire_in in; heard log[4096]; int n; } a;
static void tell(wire m, int fd) { if (wire_send(a.sock, &m, fd)) printf("FAILED: the app cannot speak\n"), exit(1); }
static void put(uint8_t *px, box b, int grey) { box all = wire_page(a.turned); b = box_cut(b, all); for (int y = b.y; y < b.y + b.h; y++) memset(px + (long)y * wire_stride(a.turned) + b.x, grey, (size_t)b.w); }
static const int GREY[4] = {0, 85, 170, 255};
static void frame(box b) { /* the page he does not see becomes the new one */
    a.shown ^= 1, a.busy = ++a.frame;
    tell((wire){.what = WIRE_FRAME, .kind = a.shown, .at = b, .id = a.frame, .value = a.turned}, -1);
    memcpy(a.px + (a.shown ^ 1) * WIRE_PAGE, a.px + a.shown * WIRE_PAGE, WIRE_PAGE);
}
static void paint(box b, int grey) { put(a.px + (a.shown ^ 1) * WIRE_PAGE, b, grey), frame(b); }
static void page_new(void) {
    uint8_t *px = a.px + (a.shown ^ 1) * WIRE_PAGE;
    box all = wire_page(a.turned);
    put(px, all, 255);
    for (int i = 0; i < 260; i++) put(px, (box){rnd(all.w), rnd(all.h), between(2, 160), between(2, 30)}, GREY[rnd(4)]);
    frame(all);
}
static box thing(int x, int y) { return (x / 90 + y / 90) % 3 ? (box){0, 0, 0, 0} : (box){x / 90 * 90, y / 90 * 90, 90, 90}; }
static void app_hears(void) {
    wire m; int fd;
    while (wire_take(a.sock, &a.in, &m, &fd, 0) == 1) {
        if (fd >= 0) close(fd);
        if (m.what == WIRE_PING) tell((wire){.what = WIRE_PONG, .id = m.id}, -1);
        if (m.what == WIRE_SHOWN && m.id == a.busy) a.busy = 0;
        if (m.what == WIRE_SHOW) a.turned = m.at.w > m.at.h, page_new();
        if (m.what == WIRE_HIDE) a.homes++, tell((wire){.what = WIRE_SAVED, .id = m.id}, -1);
        if (m.what == WIRE_TYPED) a.typed++;
        if (m.what == WIRE_WANT) {
            for (int y = m.at.y; y < m.at.y + m.at.h; y++) memset(a.px + 2L * WIRE_PAGE + (long)(y % WIRE_RING) * WIRE_STRIDE, GREY[y / 7 * 2654435761u >> 30], W);
            tell((wire){.what = WIRE_FILLED, .id = m.id}, -1);
        }
        if (m.what != WIRE_TOUCH) continue;
        if (m.kind == WIRE_DOWN) { box b = thing(m.at.x, m.at.y); if (!box_empty(b) && m.value < 0) tell((wire){.what = WIRE_PRESSED, .id = m.id, .at = b}, -1); }
        heard h = {m.kind, m.at.x, m.at.y, m.at.w, m.at.h, m.value};
        if (h.kind == WIRE_DRAG && a.n && a.log[a.n - 1].kind == WIRE_DRAG) a.n--; /* only the last step of a drag */
        if (a.n < 4096) a.log[a.n++] = h;
    }
    for (; !a.busy && a.marked < a.n; a.marked++) { /* a mark for all that ends something */
        heard h = a.log[a.marked];
        if (h.kind == WIRE_TAP || h.kind == WIRE_HOLD || h.kind == WIRE_DRAG_END || h.kind == WIRE_DOUBLE) paint((box){h.x - 20, h.y - 14, 30 + h.kind * 3, 30}, GREY[h.kind & 3]);
    }
}

/* ---- time ---- */
static void until(double t) {
    while (s.clock < t) {
        double step = s.clock + 1 + ((tick = tick * 1103515245u + 12345u) >> 16) % turns;
        sim_until(&s, step < t ? step : t);
        if (ink_turn(&k) >= 0) printf("FAILED: Ink ended\n"), exit(1);
        app_hears();
    }
}
static void wait_ms(double ms) { until(s.clock + ms); }
static void begin(int paper, int pen, int keys, int turned) {
    static settings set; static char at[3][300]; static int again;
    if (again) close(a.sock), ink_close(&k), munmap(a.px, WIRE_MEMORY), close(a.memory);
    again = 1;
    snprintf(at[0], 300, "%s/socket", dir), snprintf(at[1], 300, "%s/apps", dir), snprintf(at[2], 300, "%s/places", dir);
    FILE *f = fopen(at[1], "w"); fputs("home new /usr/bin/true\ntester new /usr/bin/true\n", f), fclose(f);
    set = (settings){.socket = at[0], .apps = at[1], .places = at[2], .home = "home", .again = 1, .hw = power_world_pretend(dir), .sheets = {{.opens = PANEL, .open = sheet_open, .draw = sheet_draw, .touch = sheet_touch, .turn = sheet_turn, .next = sheet_next, .rolls = sheet_rolls}}};
    host h = {0, take, let_go, waits, next, now, room, degrees, awake, nothing, shot};
    sim_reset(&s, seed), s.hiccups = 0, queued = 0;
    if (ink_open(&k, &h, &set)) printf("FAILED: Ink does not begin\n"), exit(1);
    k.sideways = turned; /* how the pages lie is Ink's switch, for all apps */
    memset(&a, 0, sizeof a), a.paper = paper, a.pen = pen, a.keys = keys, sheet_taps = 0;
    /* the memory is a file, as with a real app; we paint in it through a map */
    char mem[300]; snprintf(mem, sizeof mem, "%s/memory", dir);
    a.memory = open(mem, O_RDWR | O_CREAT | O_TRUNC, 0600), unlink(mem);
    if (ftruncate(a.memory, WIRE_MEMORY)) exit(1);
    a.px = mmap(0, WIRE_MEMORY, PROT_READ | PROT_WRITE, MAP_SHARED, a.memory, 0);
    a.sock = wire_socket(at[0], 0);
    wire hello = {.what = WIRE_HELLO, .id = WIRE_VERSION, .kind = 2, .value = 1, .at = wire_page(turned)};
    strcpy(hello.text, "tester"), a.turned = turned, tell(hello, a.memory);
    if (pen) tell((wire){.what = WIRE_CAN, .kind = WIRE_PEN, .value = 1}, -1);
    tell((wire){.what = WIRE_CAN, .kind = WIRE_TURN, .value = 1}, -1);
    if (paper) tell((wire){.what = WIRE_PAPER, .kind = 1, .at = {0, HEAD, W, H - HEAD}, .value = ROWS, .more = 3000}, -1);
    if (keys) tell((wire){.what = WIRE_KEYS, .kind = 1 + KEYS_PROSE}, -1);
    wait_ms(2500);
    for (int i = 0; i < APPS; i++) if (k.apps[i].pid == getpid()) k.apps[i].pid = 0; /* nobody shall end us */
}

/* ---- a finger and a mouse ---- */
static double px_, py_; /* where the mouse is, reckoned here by itself */
static void message(double ms, int button, int dx, int dy, int wheel) {
    uint8_t m[MOUSE_BYTES];
    put32(m, (uint32_t)(ms + 5000)), m[4] = (uint8_t)button, put16(m + 5, (unsigned)dx & 65535), put16(m + 7, (unsigned)dy & 65535), put16(m + 9, (unsigned)wheel & 65535);
    typing_computer(&k, COMPUTER_MOUSE, m, MOUSE_BYTES, 0);
    if (button == MOUSE_LEFT) return;
    px_ = fmin(fmax(px_ + 1.6 * (k.turned ? -dy : dx), 0), W - 1), py_ = fmin(fmax(py_ + 1.6 * (k.turned ? dx : dy), 0), H - 1);
}
static void mouse_says(int button, int dx, int dy, int wheel) { message(floor(s.clock), button, dx, dy, wheel); }
static void place(int gx, int gy) { /* the nearest place it can reach, in one go; gx, gy: the glass */
    int x = (int)lround((gx - px_) / 1.6), y = (int)lround((gy - py_) / 1.6);
    if (k.turned) mouse_says(MOUSE_UP, y, -x, 0); else mouse_says(MOUSE_UP, x, y, 0);
}
typedef struct { double at; int down, dx, dy; } act; /* down: the button after it */
static int stroke(act *t, int anywhere) { /* a press, what follows, a lift; ends at rest or in movement */
    int n = 0, kind = rnd(5);
    double at = 0;
    t[n++] = (act){0, 1, 0, 0};
    if (kind == 1) at = between(460, 900); /* a long press */
    if (kind != 0) {
        double way = rnd(628) / 100.0, fast = between(1, anywhere ? 60 : 18);
        for (int i = between(2, 26); i-- && n < 60;) {
            way += (rnd(100) - 50) / 160.0, at += between(12, 26);
            t[n++] = (act){at, 1, (int)lround(cos(way) * fast), (int)lround(sin(way) * fast)};
        }
    }
    at += kind == 3 ? between(200, 380) : between(5, 40);
    t[n++] = (act){kind ? at : between(30, 200), 0, 0, 0};
    return n;
}
static void do_it(const act *t, int n, int by_mouse) {
    double begins = ceil(s.clock) + 5, beat = begins + 50;
    for (int i = 0; i < n; i++) {
        for (; by_mouse && i && beat < begins + t[i].at; beat += 50) until(beat), message(beat, MOUSE_HOLDS, 0, 0, 0);
        until(begins + t[i].at), beat = begins + t[i].at + 50;
        int press = !i;
        if (by_mouse) { message(begins + t[i].at, press ? MOUSE_PRESS : t[i].down ? MOUSE_HOLDS : MOUSE_UP, t[i].dx, t[i].dy, 0); continue; }
        px_ = fmin(fmax(px_ + 1.6 * (k.turned ? -t[i].dy : t[i].dx), 0), W - 1), py_ = fmin(fmax(py_ + 1.6 * (k.turned ? t[i].dx : t[i].dy), 0), H - 1);
        queue[queued++].r = (touch_raw){begins + t[i].at, 0, t[i].down, (int)px_, (int)py_};
    }
    wait_ms(1);
}

/* ---- what the glass shows ---- */
static long wrong(void) { /* dots of the glass that are not those of the page, and of the arrow if it is there */
    static uint8_t with[WIRE_PAGE];
    long n = 0;
    int x, y;
    memcpy(with, k.screen, sizeof with);
    paper p = ink_paper(&k, with);
    if (mouse_seen(&k, &x, &y)) kit_arrow(&p, x, y);
    for (int gy = 0; gy < H; gy++) for (int gx = 0; gx < W; gx++) n += (k.turned ? with[(long)(W - 1 - gx) * WIRE_TURNED_STRIDE + gy] : with[(long)gy * WIRE_STRIDE + gx]) >> 4 != s.fb[gy][gx] >> 4;
    return n;
}
/* Dots of the arrow that the frame buffer does not have now. all_of_them 0: without the soft greys of the page below it, for on those it is whole only
 * when it has rested (greys_may_stay in glass.c). */
static long arrow_lost(int all_of_them) {
    static uint8_t mark[KIT_ARROW_W * KIT_ARROW_H];
    paper p = {mark, KIT_ARROW_W, KIT_ARROW_H, KIT_ARROW_W, {0, 0, KIT_ARROW_W, KIT_ARROW_H}};
    int x, y;
    long n = 0;
    if (!mouse_seen(&k, &x, &y)) return -1;
    memset(mark, 128, sizeof mark), kit_arrow(&p, KIT_ARROW_TIP, KIT_ARROW_TIP);
    box all = wire_page(k.turned);
    for (int j = 0; j < KIT_ARROW_H; j++) for (int i = 0; i < KIT_ARROW_W; i++) {
        int X = x - KIT_ARROW_TIP + i, Y = y - KIT_ARROW_TIP + j;
        if (mark[j * KIT_ARROW_W + i] == 128 || !box_has(all, X, Y)) continue;
        const int gx = k.turned ? W - 1 - Y : X, gy = k.turned ? X : Y, soft = k.glass.state[gy][gx] == 10 || k.glass.state[gy][gx] == 20;
        n += s.fb[gy][gx] >> 4 != mark[j * KIT_ARROW_W + i] >> 4 && (all_of_them || !soft);
    }
    return n;
}
static long arrow_missing(void) { return arrow_lost(1); }
static int broken_rules(void) { int n = 0; for (int i = 0; i < SIM_BAD; i++) n += s.bad[i]; return n; }

/* ---- the tests ---- */
static void same_as_a_finger(int runs) {
    enum { LEAP = 120 }; /* a running paper is shown in leaps, one with each refresh: caught one turn of Ink later it is a leap further */
    static heard first[4096];
    static uint8_t page[WIRE_PAGE];
    int same = 0;
    for (int r = 0; r < runs; r++) {
        unsigned start = seed + (unsigned)r * 7919;
        int paper = r % 4 == 1, pen = r % 4 == 2, keys = r % 4 == 3, turned = !paper && !keys && r % 8 > 3, n1 = 0, top = 0, typed = 0;
        for (int by_mouse = 0; by_mouse < 2; by_mouse++) {
            turns = paper ? 1 : 4, seed = start, begin(paper, pen, keys, turned);
            px_ = W / 2, py_ = H / 2;
            for (int i = 0; i < 8; i++) {
                act t[64];
                int x = between(150, W - 150), y = between(150, H - 150), n = stroke(t, 0);
                if (by_mouse) place(x, y), wait_ms(30);
                else px_ += 1.6 * lround((x - px_) / 1.6), py_ += 1.6 * lround((y - py_) / 1.6), wait_ms(30);
                roll *rolls = &k.apps[k.front].paper;
                while (rolls->run.on && fabs(coast_speed(&rolls->run, s.clock)) < 2 * rolls->run.slow) wait_ms(1); /* does a finger stop it, or press? By a hair no two would do the same */
                do_it(t, n, by_mouse), wait_ms(between(420, 1100));
            }
            wait_ms(6000);
            if (!by_mouse) { memcpy(first, a.log, sizeof first), n1 = a.n, top = k.apps[k.front].paper.top, typed = a.typed, memcpy(page, k.screen, sizeof page); continue; }
            int bad = -1;
            for (int i = 0; i < n1 && i < a.n && bad < 0; i++) {
                if (abs(first[i].row - a.log[i].row) < LEAP) first[i].row = a.log[i].row;
                if (memcmp(&first[i], &a.log[i], sizeof *first)) bad = i;
            }
            if (bad >= 0) printf("   finger %d %d,%d %d,%d %d   mouse %d %d,%d %d,%d %d\n", first[bad].kind, first[bad].x, first[bad].y, first[bad].w, first[bad].h, first[bad].row, a.log[bad].kind, a.log[bad].x, a.log[bad].y, a.log[bad].w, a.log[bad].h, a.log[bad].row);
            check(n1 == a.n && bad < 0 && n1 + typed > 3, "the app hears the same from the mouse as from a finger", n1, a.n);
            int at = k.apps[k.front].paper.top;
            check(abs(top - at) < LEAP && typed == a.typed, "the paper stands at the same place, the same is typed", top, at);
            if (top == at) same++, check(!memcmp(page, k.screen, sizeof page), "he sees the same page", r, start);
            check(!wrong() && !k.mouse.shown, "and the glass has it dot for dot, without an arrow", wrong(), k.mouse.shown);
        }
    }
    turns = 4, check(same > runs * 4 / 5, "nearly always to the row", same, runs);
}
static void edges(void) {
    int back = 0, sheets = 0;
    for (int by_mouse = 0; by_mouse < 2; by_mouse++) for (int r = 0; r < 24; r++) {
        if (!(r % 12)) begin(0, 0, 0, r / 12);
        int way = r % 4, far = 170, w = k.turned ? H : W, h = k.turned ? W : H, x = way == 0 ? rnd(30) : way == 1 ? w - 1 - rnd(30) : between(200, w - 200), y = way == 2 ? 10 + rnd(20) : way == 3 ? h - 1 - rnd(30) : between(200, h - 200), front = k.front, n = a.n;
        act t[20]; int m = 0;
        px_ = W / 2, py_ = H / 2;
        if (by_mouse) k.mouse.x = px_, k.mouse.y = py_, k.mouse.been = 1, k.turned ? place(W - 1 - y, x) : place(x, y); else if (k.turned) px_ = W - 1 - y, py_ = x; else px_ = x, py_ = y;
        wait_ms(500), t[m++] = (act){0, 1, 0, 0};
        for (int i = 1; i <= 10; i++) t[m++] = (act){i * 14, 1, way == 0 ? far / 6 : way == 1 ? -far / 6 : 0, way == 2 ? far / 6 : way == 3 ? -far / 6 : 0};
        t[m++] = (act){170, 0, 0, 0};
        do_it(t, m, by_mouse), wait_ms(60);
        for (int i = n; i < a.n; i++) back += !by_mouse && (a.log[i].kind == WIRE_BACK || a.log[i].kind == WIRE_FORWARD);
        sheets += !by_mouse && k.sheet;
        if (by_mouse) {
            int ends = 0;
            for (int i = n; i < a.n; i++) ends += a.log[i].kind == WIRE_DRAG_END, check(a.log[i].kind != WIRE_BACK && a.log[i].kind != WIRE_FORWARD, "a drag from an edge is no gesture", way, a.log[i].kind);
            check(ends == 1 && !k.sheet && !k.cards && k.front == front, "it is an ordinary drag", way, ends);
        }
        if (k.sheet || k.cards || k.front != front) begin(0, 0, 0, r / 12);
        wait_ms(300);
    }
    check(back >= 6 && sheets >= 4, "(a finger does Back and opens a sheet there)", back, sheets);
    begin(0, 0, 0, 0), px_ = W / 2, py_ = H / 2, mouse_says(MOUSE_UP, between(-200, 200), -2000, 0), wait_ms(400), mouse_says(MOUSE_PRESS, 0, 0, 0), wait_ms(30), mouse_says(MOUSE_UP, 0, 0, 0), wait_ms(500);
    check(k.sheet != 0, "a click in the first rows opens the Control Panel", (long)k.mouse.y, 0);
    int y = 0;
    mouse_says(MOUSE_UP, 0, 100, 0), wait_ms(200), mouse_seen(&k, &y, &y), check(k.mouse.shown && y == 160 && !arrow_missing(), "the arrow lies over the sheet", y, arrow_missing());
    mouse_says(MOUSE_PRESS, 0, 0, 0), wait_ms(60), mouse_says(MOUSE_UP, 0, 0, 0), wait_ms(100), check(sheet_taps == 1, "a click is for the sheet", sheet_taps, 0);
    typing_computer(&k, COMPUTER_KEY, (const uint8_t *)"Esc", 3, 0), wait_ms(400), check(!k.sheet, "Esc closes it", 0, 0);
    wait_ms(4000), check(!wrong(), "nothing stays of sheet and arrow", wrong(), 0);
}
static double worst[4], sum[4]; static int count[4];
static void took(int what, double ms) { worst[what] = fmax(worst[what], ms), sum[what] += ms, count[what]++; }
/* The second step of a finishing (glass_paint): it always waits, for the first one, over just the same dots. */
static int second_half(int q) {
    for (int i = 0; i < s.n; i++) if (s.q[i].at == 1 && s.q[i].mode == 4 && !memcmp(&s.q[i].b, &s.q[q].b, sizeof(box))) return s.q[q].mode == 1;
    return 0;
}
/* The arrow over a page that lives: it moves by chance, the app paints, the paper runs, light and dark. */
static void arrow(int runs) {
    for (int r = 0; r < runs; r++) {
        int paper = r % 3 == 0, turned = r % 3 == 1, most = 0, wasx = 0, wasy = 0;
        double latest = 0;
        begin(paper, 0, 0, turned), px_ = W / 2, py_ = H / 2;
        if (r % 4 == 3) ink_dark(&k, 1), wait_ms(2500);
        check(!wrong() && k.mouse.shown == 0, "before it", wrong(), 0);
        for (int i = 0; i < 25; i++) {
            int steps = between(1, 30), fast = rnd(4) ? between(1, 20) : between(20, 160), still = rnd(4) == 0;
            double way = rnd(628) / 100.0;
            for (int j = 0; j < steps; j++) {
                double t0 = s.clock;
                long sends = s.sends;
                int free_ = !s.n;
                way += (rnd(100) - 50) / 100.0, mouse_says(MOUSE_UP, (int)(cos(way) * fast), (int)(sin(way) * fast), 0);
                if (!still && !rnd(12)) { if (!a.busy) paint((box){rnd(W), rnd(H), between(4, 300), between(4, 90)}, GREY[rnd(4)]); }
                if (paper && !rnd(15)) mouse_says(MOUSE_UP, 0, 0, between(-150, 150));
                while (s.clock < t0 + 20) { until(s.clock + 1); if (k.mouse.sx != wasx || k.mouse.sy != wasy) { if (latest && still && !paper) took(1, s.clock - latest); latest = s.clock, wasx = k.mouse.sx, wasy = k.mouse.sy; } int waiting = 0; for (int q = 0; q < s.n; q++) waiting += s.q[q].at == 2 && s.q[q].t > s.clock + 15 && !second_half(q); if (still && !paper) most = most > waiting ? most : waiting; if (free_ && s.sends > sends) took(0, s.clock - t0), free_ = 0; }
            }
            latest = 0; if (rnd(3) || !k.mouse.on) continue;
            for (int j = 0; j < 12; j++) wait_ms(700), mouse_says(MOUSE_UP, 0, 0, 0); /* it stands, and gives a sign now and then; what the app does under it must never show without it */
            long sends = s.sends;
            check(k.mouse.shown && k.mouse.sx == (int)px_ && k.mouse.sy == (int)py_, "it is where the mouse is", k.mouse.sx - (int)px_, k.mouse.sy - (int)py_);
            check(!wrong(), "it stands: the page, and the arrow on it", wrong(), r);
            wait_ms(700), mouse_says(MOUSE_UP, 0, 0, 0), wait_ms(700), check(s.sends == sends, "nothing is sent while it stands", s.sends - sends, r);
            int x, y;
            mouse_seen(&k, &x, &y), paint((box){x - 60, y - 60, 160, 160}, GREY[rnd(4)]);
            long gone = 0;
            for (int j = 0; j < 60; j++) until(s.clock + 5), gone += arrow_missing() != 0;
            check(!gone, "the app paints under it: it never flickers", gone, r);
        }
        check(most <= 1, "no refreshes pile up in the display", most, r);
        wait_ms(9000), check(!k.mouse.shown && !wrong(), "it has gone, and the page is there dot for dot", wrong(), k.mouse.shown);
        check(!broken_rules(), "no rule of the display was broken", broken_rules(), r);
        for (int i = 0; i < SIM_BAD; i++) if (s.bad[i]) printf("   %s\n", s.what[i]);
        long sends = s.sends;
        wait_ms(5000), check(s.sends == sends && mouse_next(&k) > 1e17, "after it: no timer, no refresh", s.sends - sends, 0);
    }
}
static int told(int kind, int from) { int n = 0; for (int i = from; i < a.n; i++) n += a.log[i].kind == kind; return n; }
static void line_and_others(int runs) {
    for (int r = 0; r < runs; r++) {
        begin(0, 0, 0, r & 1), px_ = W / 2, py_ = H / 2;
        place(between(200, W - 200), between(200, H - 200)), wait_ms(400);
        /* a slow line: everything 300 ms late, now and then all at once; a short click is a click, a long one a long press */
        for (int i = 0; i < 6; i++) {
            int n = a.n, longer = rnd(2), hold = longer ? between(520, 900) : between(20, 380);
            double t0 = floor(s.clock), late = between(0, 300);
            until(t0 + late), message(t0, MOUSE_PRESS, 0, 0, 0);
            for (double at = t0 + 50; at < t0 + hold; at += 50) if (rnd(3)) until(at + late), message(at, MOUSE_HOLDS, 0, 0, 0); else late = fmin(late + 80, 700);
            until(t0 + hold + between(300, 700)), message(t0 + hold, MOUSE_UP, 0, 0, 0), wait_ms(500);
            if (longer) check(told(WIRE_HOLD, n) == 1 && !told(WIRE_TAP, n), "a long press on a slow line", hold, a.n - n);
            else check(told(WIRE_TAP, n) == 1 && !told(WIRE_HOLD, n), "a lift that comes late is no long press", hold, a.n - n);
        }
        /* 200 steps at once, while the button is down */
        int n = a.n; double t0 = floor(s.clock); long sends;
        message(t0, MOUSE_PRESS, 0, 0, 0), wait_ms(1500), sends = s.sends;
        for (int i = 1; i <= 200; i++) message(t0 + i * 7, MOUSE_HOLDS, i % 40 < 20 ? 9 : -9, i % 60 < 30 ? 5 : -5, 0);
        until(s.clock + 4), check(s.sends - sends <= 3, "200 steps at once: the arrow is drawn once", s.sends - sends, 0);
        wait_ms(300), check(k.mouse.sx == (int)px_ && k.mouse.sy == (int)py_ && told(WIRE_DRAG_BEGIN, n) == 1, "it is at the end of them", k.mouse.sx, (long)px_);
        int lastx = k.turned ? (int)py_ : (int)px_;
        check(a.log[a.n - 1].kind == WIRE_DRAG && a.log[a.n - 1].x == lastx, "and the app has heard the last one", a.log[a.n - 1].x, lastx);
        /* it ends in the middle of the press: nothing is pressed */
        for (int how = 0; how < 5; how++) {
            wait_ms(600), n = a.n, mouse_says(MOUSE_UP, 0, 0, 0), wait_ms(500), n = a.n;
            mouse_says(MOUSE_PRESS, 0, 0, 0), wait_ms(55), mouse_says(MOUSE_HOLDS, 0, 0, 0), wait_ms(10);
            if (how == 0) mouse_says(MOUSE_LEFT, 0, 0, 0);
            if (how == 1) mouse_gone(&k); /* the line broke, or another one came: share.c */
            if (how == 2) wait_ms(5500);
            if (how == 3) queue[queued++].r = (touch_raw){s.clock, 0, 1, 500, 700}, wait_ms(20);
            if (how == 4) mouse_says(MOUSE_PRESS, 0, 0, 0);
            wait_ms(3);
            check(told(WIRE_CANCEL, n) == 1 && !told(WIRE_TAP, n), how == 0 ? "the switch ends: cancelled" : how == 1 ? "the line breaks: cancelled" : how == 2 ? "silence: cancelled" : how == 3 ? "a real finger: cancelled" : "its lift got lost: cancelled", told(WIRE_CANCEL, n), told(WIRE_TAP, n));
            if (how == 4) { mouse_says(MOUSE_UP, 0, 0, 0), wait_ms(100), check(told(WIRE_TAP, n) == 1, "and the new press counts", 0, 0); continue; }
            n = a.n, mouse_says(MOUSE_HOLDS, 20, 20, 0), wait_ms(100), mouse_says(MOUSE_UP, 0, 0, 0), wait_ms(20), check(told(WIRE_DRAG_BEGIN, n) == 0 && told(WIRE_TAP, n) == 0, "the rest of that press means nothing", how, a.n - n);
            if (how == 3) {
                mouse_says(MOUSE_PRESS, 0, 0, 0), wait_ms(60), mouse_says(MOUSE_UP, 0, 0, 0);
                queue[queued++].r = (touch_raw){s.clock, 0, 0, 500, 700}, wait_ms(50), check(told(WIRE_TAP, n) + told(WIRE_CANCEL, n) + told(WIRE_HOLD, n) == 1 && told(WIRE_DOWN, n) == 1, "the finger goes on, and the button beside it means nothing", a.n - n, told(WIRE_TAP, n));
            }
        }
        for (int i = 0; i < 40; i++) { uint8_t junk[20]; for (int j = 0; j < 20; j++) junk[j] = (uint8_t)rnd(256); typing_computer(&k, COMPUTER_MOUSE, junk, rnd(20), rnd(2)); if (!rnd(6)) wait_ms(40); }
        mouse_gone(&k), wait_ms(4000);
        if (!k.sheet && !k.cards) check(!wrong(), "wild numbers do no harm", wrong(), r);
    }
    /* on a key of the keyboard */
    begin(0, 0, 1, 0), px_ = W / 2, py_ = H / 2, place(500, 1100), wait_ms(400);
    mouse_says(MOUSE_PRESS, 0, 0, 0), wait_ms(40), mouse_says(MOUSE_UP, 0, 0, 0), wait_ms(300), check(a.typed == 1, "a click on a key types", a.typed, 0);
    mouse_says(MOUSE_PRESS, 0, 0, 0), wait_ms(80), mouse_says(MOUSE_LEFT, 0, 0, 0), wait_ms(5000), check(a.typed == 1 && !wrong(), "cancelled on a key: nothing is typed", a.typed, wrong());
    place(980, 1240), wait_ms(400);
}
static void wheel(void) {
    for (int r = 0; r < 6; r++) {
        begin(1, 0, 0, 0), px_ = W / 2, py_ = H / 2, wait_ms(3000);
        roll *p = &k.apps[k.front].paper;
        int from = p->top, all = 0, n = a.n;
        double t0 = s.clock; long sends = s.sends; int first = 1;
        for (int i = 0, fast = between(4, 60); i < 40; i++, fast = fast * 95 / 100 + 1) { /* a push, and the run-out of the computer's wheel */
            int d = r & 1 ? -fast : fast;
            mouse_says(MOUSE_UP, 0, 0, d), all += d;
            while (first && s.sends == sends && s.clock < t0 + 100) until(s.clock + 1);
            if (first) took(3, s.clock - t0), first = 0;
            wait_ms(20);
        }
        wait_ms(3500);
        int want = from + (int)(all * 1.6), most = ROWS - (H - HEAD); want = want < 0 ? 0 : want > most ? most : want;
        check(abs(p->top - want) <= 1 && !p->finger && roll_rests(p) && !told(WIRE_DRAG_BEGIN, n) && !told(WIRE_DOWN, n), "the wheel moves the paper as far as it turned, and no further", p->top, want);
        check(!wrong(), "the page is whole", wrong(), 0);
        for (int i = 0; i < 200; i++) mouse_says(MOUSE_UP, 0, 0, 3);
        wait_ms(1500), check(abs(p->top - want - 960) <= 2 || p->top == most, "200 turns at once", p->top, want + 960);
        from = p->top, mouse_says(MOUSE_UP, 0, 0, -60), wait_ms(5), queue[queued++].r = (touch_raw){s.clock, 0, 1, 500, 700}, wait_ms(30);
        for (int i = 1; i < 12; i++) queue[queued++].r = (touch_raw){s.clock, 0, 1, 500, 700 - i * 20}, mouse_says(MOUSE_UP, 0, 0, -90), wait_ms(20);
        wait_ms(400), check(p->finger, "a real finger takes the paper, and keeps it when the wheel is long at rest", p->finger, 0);
        queue[queued++].r = (touch_raw){s.clock, 0, 0, 500, 480}, wait_ms(1500), check(abs(p->top - (from - 96 + 180)) <= 40 || p->top == most, "and the wheel did nothing meanwhile", p->top, from - 96 + 220);
        /* in a sheet; beside it nothing */
        from = p->top, mouse_says(MOUSE_UP, 0, -2000, 0), wait_ms(300), mouse_says(MOUSE_PRESS, 0, 0, 0), wait_ms(30), mouse_says(MOUSE_UP, 0, 0, 0), wait_ms(600), mouse_says(MOUSE_UP, 0, 150, 0), wait_ms(300), mouse_says(MOUSE_UP, 0, 0, 200), wait_ms(900);
        check(k.sheet && in_sheet.top == 320 && p->top == from && !in_sheet.finger, "over a sheet its own paper moves", in_sheet.top, p->top - from);
        mouse_says(MOUSE_UP, 0, 500, 0), wait_ms(300), mouse_says(MOUSE_UP, 0, 0, 200), wait_ms(600), check(in_sheet.top == 320 && p->top == from, "beside it nothing does", in_sheet.top, p->top - from);
    }
    /* no paper: the app scrolls itself. A page he draws on, and the keyboard, do not scroll */
    for (int pen = 0; pen < 2; pen++) {
        begin(0, pen, 1, 0), px_ = W / 2, py_ = H / 2, place(500, 500), wait_ms(300);
        int n = a.n;
        for (int i = 0; i < 300; i++) { mouse_says(MOUSE_UP, 0, 0, 5); if (i % 100 > 90) wait_ms(20); }
        wait_ms(600);
        if (pen) check(a.n == n, "the wheel draws nothing", a.n, n);
        else check(told(WIRE_DRAG_BEGIN, n) == 1 && told(WIRE_DRAG_END, n) == 1 && a.n - n < 20 && a.log[a.n - 1].kind == WIRE_DRAG_END && a.log[a.n - 1].h == -2400 && !a.log[a.n - 1].w, "a page that scrolls itself hears one drag", a.n - n, a.log[a.n - 1].h);
        n = a.n, place(500, 1100), wait_ms(200), mouse_says(MOUSE_UP, 0, 0, 90), wait_ms(400), check(a.n == n, "over the keys it does nothing", a.n, n);
    }
}
static uint8_t field[4][WIRE_W * WIRE_H / 32];
static void film_field(int number, int f, int size, const uint8_t *was, const uint8_t *is) { /* packed as host/film does it, without leaving anything out */
    static uint8_t m[40000];
    int n = 12;
    memset(m, 0, 12), m[0] = 1, m[1] = (uint8_t)f, put32(m + 4, (uint32_t)number), put32(m + 8, (uint32_t)(number * 48));
    for (int at = 0; at < size; at += 128) { int c = size - at < 128 ? size - at : 128; m[n++] = (uint8_t)(c - 1); for (int i = 0; i < c; i++) m[n++] = was[at + i] ^ is[at + i]; }
    film_hears(&k, 2, m, n, 0);
}
static void over_a_film(void) {
    for (int turned = 0; turned < 2; turned++) {
        begin(0, 0, 0, turned), px_ = W / 2, py_ = H / 2;
        const int wide = 640, high = 480, size = wide * high / 32;
        static uint8_t old[4][sizeof field[0]];
        box at = turned ? (box){300, 200, high, wide} : (box){200, 300, wide, high};
        tell((wire){.what = WIRE_FILM, .kind = 4, .id = 5, .at = at, .value = turned}, -1), wait_ms(50);
        uint8_t begins[12] = {1, 4}; put16(begins + 4, (unsigned)wide), put16(begins + 6, (unsigned)high);
        film_hears(&k, 1, begins, 12, 0), memset(old, 0, sizeof old);
        uint8_t clock[8] = {1, 1}; put16(clock + 2, 100);
        int number = 0;
        for (int running = 1; running >= 0; running--) {
            if (running) film_hears(&k, 3, clock, 8, 0);
            box g = turned ? (box){W - at.y - at.h, at.x, at.h, at.w} : at;
            int ended = 0;
            for (int i = 0; i < 40; i++) {
                if (running) { int f = number % 4; for (int b = 0; b < size; b++) field[f][b] = (uint8_t)rnd(256); film_field(number++, f, size, old[f], field[f]), memcpy(old[f], field[f], (size_t)size); }
                if (i == 0) place(g.x + 300, g.y + 200); else mouse_says(MOUSE_UP, between(-50, 50), between(-40, 40), 0);
                if (i % 5 == 4 && !a.busy) paint((box){at.x - between(0, 90), at.y - between(0, 90), between(200, 500), between(200, 500)}, GREY[rnd(4)]); /* the app paints around it, and below it */
                wait_ms(48);
                ended += running && i > 9 && !k.glass.film.on;
            }
            check(!ended, "the app paints below a film: it plays on", ended, turned);
            if (running) clock[1] = 0, film_hears(&k, 3, clock, 8, 0);
            wait_ms(900);
            check(k.film.whole == 15 && !box_empty(film_live(&k)), "the film is there", k.film.whole, number);
            check(k.mouse.shown && !arrow_lost(0), running ? "the arrow is on a film that plays" : "and on one that stands", arrow_missing(), turned);
        }
        wait_ms(5000);
        long bad = 0; /* `on`: the pictures as they came, before anything is laid over them */
        box g = turned ? (box){W - at.y - at.h, at.x, at.h, at.w} : at;
        static const int FX[4] = {0, 1, 1, 0}, FY[4] = {0, 1, 0, 1};
        for (int f = 0; f < 4; f++) for (int y = 0; y < g.h / 2; y++) for (int x = 0; x < g.w / 2; x++) bad += (s.fb[g.y + y * 2 + FY[f]][g.x + x * 2 + FX[f]] < 128) != (k.film.on[f * size + y * (g.w / 16) + x / 8] >> (7 - x % 8) & 1);
        check(!bad && !k.mouse.shown, "gone: the film's own dots are back, all of them", bad, turned);
        uint8_t half[40] = {1, 0}; put32(half + 4, (uint32_t)number);
        film_hears(&k, 2, half, 40, 1), film_line(&k), begins[0] = 2, film_hears(&k, 1, begins, 12, 0);
        check(k.film.stream == 2, "the line broke in the middle of a picture: what comes next is heard from its first message on", k.film.stream, turned);
        uint8_t parts[12 + 40] = {2, 0}; memset(parts + 12, 255, 40); /* a whole picture in two parts: 75 times 128 bytes as they were */
        film_hears(&k, 2, parts, 52, 1), film_gone(&k, k.film.app), film_hears(&k, 2, parts + 12, size / 128 - 40, 0);
        check(!k.film.store && !k.film.many, "he leaves in the middle of a picture: the rest of it is nowhere", k.film.many, turned);
    }
}
static void times(void) { /* from the message to the first refresh, on a page that stands */
    begin(0, 0, 0, 0), px_ = W / 2, py_ = H / 2;
    for (int i = 0; i < 40; i++) {
        place(between(0, 8) * 90 + 45, between(2, 12) * 90 + 45), wait_ms(1500);
        if (box_empty(thing((int)px_, (int)py_))) continue;
        double t0 = s.clock; long sends = s.sends;
        mouse_says(MOUSE_PRESS, 0, 0, 0), wait_ms(49), mouse_says(MOUSE_HOLDS, 0, 0, 0);
        while (s.sends == sends && s.clock < t0 + 400) until(s.clock + 1);
        took(2, s.clock - t0), mouse_says(MOUSE_UP, 0, 0, 0), wait_ms(700);
    }
}

int main(int argc, char **argv) {
    int runs = argc > 1 ? atoi(argv[1]) : 24;
    setvbuf(stdout, 0, _IOLBF, 0);
    if (!mkdtemp(dir) || pipe(ready) || write(ready[1], "x", 1) != 1) return 2;
    kit_open(getenv("INK_FONTS") ? getenv("INK_FONTS") : "");
    sim_open(&s, 0, 0, 1, &display);
    unsigned first = argc > 2 ? (unsigned)atoi(argv[2]) : 20261223;
#define PART(name, call) if (argc < 4 || !strcmp(argv[3], name)) seed = first, call
    PART("finger", same_as_a_finger(runs)); PART("edges", edges()); PART("arrow", arrow(runs / 2)); PART("line", line_and_others(runs / 6)); PART("wheel", wheel()); PART("film", over_a_film()); PART("times", times());
    static const char *const what[] = {"movement to refresh", "from arrow to arrow, on greys", "press to dark thing", "wheel to page"};
    for (int i = 0; i < 4; i++) if (count[i]) printf("%-32s %5.1f ms, worst %5.1f, of %d\n", what[i], sum[i] / count[i], worst[i], count[i]);
    printf("mouse: %d checks, %d failed\n", checks, failed);
    char rm[340]; snprintf(rm, sizeof rm, "rm -rf %s", dir); if (system(rm)) {}
    return failed > 0;
}
