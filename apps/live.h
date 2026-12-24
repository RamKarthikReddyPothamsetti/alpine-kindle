/* live.h: a video of the page moves at its own place on the page (contract: apps/SPEC-live.md section 4). Taken out of apps/video/video.c, where it says why:
 * the dots are dealt out to four fields that take turns, about 21 refreshes a second; the sound comes from the Mac and is the clock.
 *
 * For an app with a page of its own (web.c). It says where the video is, and draws nothing inside that box while one runs:
 *   live_open()              the Mac can be asked from now on (the line to it: 127.0.0.1:18083)
 *   live_box(x, y, w, h)     a video plays there (the app's own px; what the Mac's `live X Y W H` says); also again after live_rest(). Sizes of 0: none any more
 *   live_rest()              stops and forgets, at once; before anything else draws on that box. Returns for how many ms the display is still busy with it
 *   live_aside(yes)          something of the Kindle's own lies over the page (a sheet of the shell): the video waits; 0: it goes on
 *   live_fds(p), live_wait(ms)   for the app's poll: adds its line to p (gives 1 or 0), and how long poll may wait at most
 *   live_turn()              after each poll: reads what has come, or draws what is due: one of them, at most one field, under 25 ms
 *   live_close()             the Mac is gone, or the Kindle sleeps
 * Include it after ui.h. Films go past refresh() of eink.h; desk/panel.h is told what stands on that box when the film stops. */
#ifndef LIVE_H
#define LIVE_H
#include <arpa/inet.h>
#include <limits.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <stdarg.h>
#include <sys/socket.h>

enum { LIVE_JUMP = 120, LIVE_TEXT = 1024, LIVE_RETRY = 3000, LIVE_LEAD = 60, LIVE_STORE = 2000, LIVE_TELL = 500, LIVE_FIELDS = 4, LIVE_READ = 10 }; /* TEXT: bytes of a message that is no field; the rest in ms. LEAD: half the time that a dot takes. JUMP: a clock that is off by more is put right at once */
static const int live_waits[] = {LIVE_RETRY, 6000, 15000, 30000}; /* between attempts to connect again: 3, 6, 15, then 30 s for ever */

/* ---- how strong, how fast: his pick (video.c) ---- */
static const struct { int wave, told, frames, pushes; } live_strength[] = {{WF_DU, 35, 15, 14}, {WF_DU, 32, 17, 16}, {WF_DU, 28, 19, 18}, {WF_DU, 26, 22, 21}, {WF_DU, 22, 26, 25}, {WF_A2, 7, 28, 27}};
static int live_step;
static void live_strength_pick(void) { /* the first step that gives the ink 84 % of what it wants at this warmth; in the cold the slowest one has to do */
    static const int below[] = {3, 6, 9, 12, 15, 18, 21, 24, 27, 30, 33, 38, 43, 99}, wants[] = {72, 64, 56, 50, 42, 36, 30, 25, 21, 18, 16, 14, 12, 11};
    int c = 25, i = 0, n = sizeof live_strength / sizeof *live_strength;
    FILE *f = fopen(PANEL_SENSOR, "r");
    if (f) { if (fscanf(f, "%d", &c) != 1 || c > 60) c = 25; fclose(f); }
    while (c >= below[i] && below[i] < 99) i++;
    for (live_step = 0; live_step < n - 1 && live_strength[live_step].pushes * 100 < wants[i] * 84; live_step++) {}
}
static int live_dot_ms(void) { return live_strength[live_step].frames * 118 / 10 + 11; } /* one refresh, from sent to done */
static int live_rate(void) { int r = LIVE_FIELDS * 1000 / live_dot_ms(); return r > 24 ? 24 : r; }

static double live_now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }

/* ---- what it knows ---- */
static int live_fd = -1, live_joining, live_on, live_tries; /* the line to the Mac; not there yet; the app wants one; failed tries in a row */
static double live_try;
static struct { int x, y, w, h; } live_place;   /* the box, in the app's px; w 0: none */
static rect live_hole;                         /* the app's sign, in app px. Keep the film current behind it in live_mem only. */
static int live_rests, live_covered;            /* the app has stopped it; something lies over the page */
static struct { int gen, fields, dot, x, y, w, h, rate; } live_m; /* M, in real rows */
static int live_have, live_size, live_row, live_rows; /* there is an M; bytes of one field, of one of its rows, and how many rows */
static unsigned char *live_store;               /* the fields that came, in places of live_size bytes */
static struct { int field; double ms; } live_slot[64];
static int live_cap, live_head, live_count, live_prime; /* places; the next one to show; how many there are; so many are shown at once, without the clock */
static unsigned char *live_mem;                 /* the picture as the display has it: the frame buffer itself is slow to read */
static int live_mem_row;
static unsigned live_sent[4];                   /* each field's last refresh, and when the display is done with it */
static double live_free[4];
static int live_paused = 1, live_have_place;
static double live_place_ms, live_place_at, live_pace = 1; /* the sound was at place_ms at place_at, and runs on with this pace */
static int live_shown, live_left;               /* fields on the screen, and left out because they were late */
static double live_early = 9999, live_told;     /* how early the fields were before their turn, the worst since the Mac was told */
static int live_drew;                           /* the last turn drew: this one reads first */

/* ---- the line ---- */
static unsigned char live_in[5 + LIVE_TEXT];
static int live_in_n, live_into = -1, live_into_n, live_skip, live_field; /* bytes of the message's head and text; or this field goes straight to its place; or so many bytes nobody wants */
static double live_ms;

static void live_forget(void) {
    /* Now panel.h learns what the film left on its box, as finished dots: so the page that A2 draws over it is finished too, without a flash. */
    if (live_have && !live_prime) panel_dark = 0, panel_sent(live_m.x, live_m.y, live_m.w * live_m.dot, live_m.h * live_m.dot, 0, 1, live_now());
    if (live_into >= 0) live_skip = live_size - live_into_n, live_into = -1;
    live_head = live_count = live_have = live_have_place = live_prime = live_drew = 0, live_paused = 1, live_early = 9999;
}
static int live_retry_ms(void) {
    int i = live_tries > 0 ? live_tries - 1 : 0, n = (int)(sizeof live_waits / sizeof *live_waits);
    return live_waits[i < n ? i : n - 1];
}
static void live_hang_up(void) {
    if (live_fd >= 0) close(live_fd);
    live_forget();
    live_fd = -1, live_joining = live_in_n = live_skip = 0;
    if (live_tries < 1000) live_tries++;
    live_try = live_now() + live_retry_ms();
}
static void live_drop_line(void) { /* close and forget, without counting a failed try or setting the next one */
    if (live_fd >= 0) close(live_fd);
    live_forget();
    live_fd = -1, live_joining = live_in_n = live_skip = 0;
}
__attribute__((format(printf, 1, 2))) static void live_say(const char *fmt, ...) {
    char b[200]; va_list ap;
    if (live_fd < 0 || live_joining) return;
    va_start(ap, fmt); int n = vsnprintf(b, sizeof b, fmt, ap); va_end(ap);
#ifdef MSG_NOSIGNAL
    ssize_t w = n > 0 && n < (int)sizeof b ? send(live_fd, b, (size_t)n, MSG_NOSIGNAL) : n;
#else
    ssize_t w = n > 0 && n < (int)sizeof b ? send(live_fd, b, (size_t)n, 0) : n;
#endif
    if (n > 0 && n < (int)sizeof b && w != n) live_hang_up(); /* a few bytes: either they fit or the Mac is gone */
}
static void live_call(void) {
    const char *port = getenv("INK_LIVE_PORT"); /* for the tests on the Mac */
    struct sockaddr_in a = {.sin_family = AF_INET, .sin_port = htons(port && atoi(port) > 0 ? atoi(port) : 18083), .sin_addr.s_addr = htonl(INADDR_LOOPBACK)};
    int one = 1, room = 1 << 20;
    live_drop_line();
    if ((live_fd = socket(AF_INET, SOCK_STREAM, 0)) < 0) { live_hang_up(); return; }
    fcntl(live_fd, F_SETFL, O_NONBLOCK), fcntl(live_fd, F_SETFD, FD_CLOEXEC);
    setsockopt(live_fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one), setsockopt(live_fd, SOL_SOCKET, SO_RCVBUF, &room, sizeof room);
#ifdef SO_NOSIGPIPE
    setsockopt(live_fd, SOL_SOCKET, SO_NOSIGPIPE, &one, sizeof one);
#endif
    live_joining = 1;
    if (connect(live_fd, (struct sockaddr *)&a, sizeof a) && errno != EINPROGRESS) live_hang_up();
}
static void live_view(void) { /* where the video goes; only then the Mac sends anything */
    if (!live_place.w || live_rests) return;
    live_strength_pick();
    live_say("view %d %d %d %d 0 1 %d %d\n", live_place.x, live_place.y + ink_off, live_place.w, live_place.h, live_rate(), LIVE_FIELDS);
    live_told = live_now();
}

/* ---- the film on the screen ---- */
static double live_clock(double now) { double t = live_paused || !live_have_place ? live_place_ms : live_place_ms + (now - live_place_at) * live_pace; return t < 0 ? 0 : t > INT_MAX ? INT_MAX : t; }
static void live_clock_set(double at, int stop) {
    double now = live_now(), off = at - live_clock(now);
    if (!live_have_place || stop || live_paused || fabs(off) > LIVE_JUMP) live_place_ms = at, live_pace = 1;
    else live_place_ms = live_clock(now), live_pace = 1 + off / 1000; /* gently: nobody sees it */
    live_place_at = now, live_have_place = 1, live_paused = stop;
}

static uint32_t live_wide[256][8], live_mask[8]; /* 8 bits -> the dots they stand for, with the gaps of the other fields */
static int live_words;
static void live_wide_make(void) {
    int step = live_m.fields == 1 ? 1 : 2, dot = live_m.dot;
    unsigned char b[32];
    live_words = 8 * dot * step / 4;
    for (int v = 0; v < 256; v++) {
        memset(b, 0, sizeof b);
        for (int i = 0; i < 8; i++) if (!(v & 0x80 >> i)) memset(b + i * dot * step, WHITE, dot);
        memcpy(live_wide[v], b, sizeof live_wide[v]);
    }
    memset(b, 0, sizeof b);
    for (int i = 0; i < 8; i++) memset(b + i * dot * step, 0xFF, dot);
    memcpy(live_mask, b, sizeof live_mask);
}
static unsigned char *live_glass(int y) { return fb + ((long)live_m.y + y - ink_off) * PITCH + live_m.x; }
static void live_dots(const unsigned char *s, int k) {
    static const int FX[4] = {0, 1, 1, 0}, FY[4] = {0, 1, 0, 1};
    int dot = live_m.dot;
    int width = live_m.w * dot, left = live_hole.x - live_m.x, right = left + live_hole.w;
    int top = live_hole.y + ink_off - live_m.y;
    if (left < 0) left = 0;
    if (right > width) right = width;
    for (int r = 0; r < live_rows; r++, s += live_row) {
        int y = live_m.fields == 4 ? r * 2 + FY[k] : r, off = live_m.fields == 1 ? 0 : live_m.fields == 2 ? (y + k) & 1 : FX[k], by = off * dot * 8;
        uint32_t *o = (uint32_t *)(void *)(live_mem + (size_t)y * live_mem_row);
        for (int g = 0; g < live_row; g++, o += live_words)
            for (int z = 0; z < live_words; z++) o[z] = (o[z] & ~(live_mask[z] << by)) | live_wide[s[g]][z] << by; /* a dot and its gap lie in one word */
        for (int z = 0; z < dot; z++) {
            int row = y * dot + z;
            unsigned char *to = live_glass(row), *from = live_mem + (size_t)y * live_mem_row;
            if (left >= right || row < top || row >= top + live_hole.h) memcpy(to, from, width);
            else memcpy(to, from, left), memcpy(to + right, from + right, width - right);
        }
    }
}
static void live_refresh(int k) { /* past panel.h, which would follow every dot */
    struct mxcfb_update_data u;
    memset(&u, 0, sizeof u);
    u.region = (struct mxcfb_rect){live_m.y, live_m.x, live_m.w * live_m.dot, live_m.h * live_m.dot}, u.waveform = live_strength[live_step].wave, u.marker = ++marker, u.hist_bw = WF_DU, u.hist_gray = WF_GC16, u.temp = live_strength[live_step].told;
    if (ioctl(fbfd, MXCFB_SEND_UPDATE, &u) < 0) perror("live: send");
    if (live_prime == live_m.fields) ink_note_inv(live_m.x, live_m.y, live_m.w * live_m.dot, live_m.h * live_m.dot, 0); /* raw updates never invert */
    live_sent[k] = marker, live_free[k] = live_now() + live_dot_ms();
}
static int live_due(double now) { /* in how many ms the next field has its turn; -1: there is none */
    if (!live_have || !live_count || (!live_prime && (live_paused || !live_have_place))) return -1;
    double t = live_prime ? 0 : live_slot[live_head].ms - LIVE_LEAD - live_clock(now), busy = live_free[live_slot[live_head].field] - now;
    if (busy > t) t = busy; /* the same dots are still turning */
    return t <= 0 ? 0 : (int)ceil(t);
}
static void live_drop(void) { live_head = (live_head + live_m.fields) % live_cap, live_count -= live_m.fields; } /* a round of fields at once, so that they keep their order */
static void live_show(double now) {
    while (!live_prime && live_count > live_m.fields && live_slot[(live_head + live_m.fields) % live_cap].ms - LIVE_LEAD <= live_clock(now)) live_drop(), live_left += live_m.fields;
    int k = live_slot[live_head].field;
    unsigned w[2] = {live_sent[k], 0};
    if (live_sent[k]) ioctl(fbfd, MXCFB_WAIT_FOR_UPDATE_COMPLETE, w); /* its time is over; this makes sure */
    live_dots(live_store + (size_t)live_head * live_size, k), live_refresh(k);
    live_head = (live_head + 1) % live_cap, live_count--, live_shown++;
    if (live_prime) live_prime--;
}

/* ---- what the Mac says ---- */
static unsigned live_u16(const unsigned char *p) { return p[0] | p[1] << 8; }
static unsigned live_u32(const unsigned char *p) { return p[0] | p[1] << 8 | p[2] << 16 | (unsigned)p[3] << 24; }
static int live_take(const unsigned char *p, int n) { /* M; -1: it makes no sense */
    if (n < 20) return -1;
    int fields = p[1], dot = p[2], x = live_u16(p + 4), y = live_u16(p + 6), w = live_u16(p + 8), h = live_u16(p + 10), rate = live_u16(p + 12);
    if ((fields != 1 && fields != 2 && fields != 4) || (dot != 1 && dot != 2) || !w || !h || w % 16 || h % 2 || x % 8 || x + w * dot > W || y < ink_off || y + h * dot > H + ink_off || !rate) return -1;
    live_forget();
    /* For a box that was here before: not wrong, only old. */
    if (!live_place.w || live_rests || x < live_place.x || x + w * dot > live_place.x + live_place.w || y < live_place.y + ink_off || y + h * dot > live_place.y + live_place.h + ink_off) return 0;
    live_m.gen = p[0], live_m.fields = fields, live_m.dot = dot, live_m.x = x, live_m.y = y, live_m.w = w, live_m.h = h, live_m.rate = rate;
    live_row = w / (fields == 1 ? 1 : 2) / 8, live_rows = fields == 4 ? h / 2 : h, live_size = live_row * live_rows;
    live_cap = LIVE_STORE * rate / 100000 / fields * fields;
    if (live_cap < 2 * fields) live_cap = 2 * fields;
    if (live_cap > (int)(sizeof live_slot / sizeof *live_slot)) live_cap = sizeof live_slot / sizeof *live_slot;
    live_mem_row = (w * dot + 31) / 32 * 32;
    free(live_mem), free(live_store), live_mem = malloc((size_t)live_mem_row * h), live_store = malloc((size_t)live_size * live_cap);
    if (!live_mem || !live_store) return -1;
    /* What stands there now, the page or the film before a jump: so that each field turns only its own dots, and the box does not go white first. */
    for (int i = 0; i < h; i++) memcpy(live_mem + (size_t)i * live_mem_row, live_glass(i * dot), w * dot);
    live_wide_make(), live_prime = fields, live_have = 1;
    return 0;
}
static int live_message(int type, unsigned char *p, int n) { /* a whole one; -1: hang up */
    if (type == 'M') return live_take(p, n);
    if (type == 'C') { if (n < 8) return -1; if (live_have && p[0] == live_m.gen) live_clock_set(live_u32(p + 4) > INT_MAX ? INT_MAX : live_u32(p + 4), p[1]); return 0; }
    return type == 'S' || type == 'E' || type == 'I' ? 0 : -1; /* the Video app's: here Web's own line speaks to him */
}
static void live_listen(void) { /* reads what is there, but not for long */
    for (double end = live_now() + LIVE_READ; live_fd >= 0 && live_now() < end;) {
        static unsigned char waste[16384]; ssize_t r;
        if (live_skip) { if ((r = read(live_fd, waste, live_skip < (int)sizeof waste ? live_skip : (int)sizeof waste)) > 0) { live_skip -= r; continue; } }
        else if (live_into >= 0) {
            if ((r = read(live_fd, live_store + (size_t)live_into * live_size + live_into_n, live_size - live_into_n)) > 0) {
                if ((live_into_n += r) < live_size) continue;
                live_slot[live_into].field = live_field, live_slot[live_into].ms = live_ms, live_count++, live_into = -1;
                double early = live_ms - LIVE_LEAD - live_clock(live_now());
                if (!live_paused && live_have_place && !live_prime && early < live_early) live_early = early;
                continue;
            }
        } else {
            int n = live_in_n < 5 ? 0 : (int)live_u32(live_in + 1), field = live_in_n >= 5 && live_in[0] == 'F', want = live_in_n < 5 ? 5 : field ? 13 : 5 + n;
            if ((r = read(live_fd, live_in + live_in_n, want - live_in_n)) > 0) {
                live_in_n += r;
                if (live_in_n == 5) { field = live_in[0] == 'F', n = live_u32(live_in + 1); if (n < 0 || (!field && n > LIVE_TEXT) || (field && (n < 8 || n > 400000))) { live_hang_up(); return; } }
                if (live_in_n < 5 || live_in_n < (field ? 13 : 5 + n)) continue;
                live_in_n = 0;
                if (!field) { if (live_message(live_in[0], live_in + 5, n)) { live_hang_up(); return; } continue; }
                if (!live_have || live_in[5] != live_m.gen) { live_skip = n - 8; continue; }
                if (n - 8 != live_size || live_in[6] >= live_m.fields || live_in[7] || live_in[8]) { live_hang_up(); return; }
                if (live_count >= live_cap) live_drop(), live_left += live_m.fields; /* a film that nobody could show: the newest counts */
                live_into = (live_head + live_count) % live_cap, live_into_n = 0, live_field = live_in[6], live_ms = live_u32(live_in + 9) > INT_MAX ? INT_MAX : live_u32(live_in + 9);
                continue;
            }
        }
        if (r == 0 || (errno != EAGAIN && errno != EINTR)) live_hang_up();
        return;
    }
}

/* ---- for the app ---- */
static void live_open(void) { live_on = 1; if (live_fd < 0) live_tries = 0, live_call(); }
static void live_close(void) { live_on = 0, live_place.w = 0, live_rests = live_covered = 0, live_hang_up(); }
static double live_rest(void) {
    double now = live_now(), busy = 0;
    if (live_place.w && !live_rests) live_say("view 0 0 0 0 0 1\n");
    live_rests = 1, live_forget();
    for (int i = 0; i < 4; i++) if (live_free[i] - now > busy) busy = live_free[i] - now;
    return busy;
}
static void live_box(int x, int y, int w, int h) {
    if (w <= 0 || h <= 0) { live_place.w = 0, live_forget(); return; }
    live_place.x = x, live_place.y = y, live_place.w = w, live_place.h = h, live_rests = 0, live_forget();
    if (live_on && live_fd < 0) live_tries = 0, live_call(); else live_view();
}
static void live_aside(int yes) { /* the Mac pauses the page's player, and says `live 0 0 0 0`; after "play" it says the box again */
    if (yes == live_covered) return;
    live_covered = yes, live_say(yes ? "pause\n" : "play\n");
    if (yes) live_rests = 1, live_forget();
}
static int live_fds(struct pollfd *p) { if (live_fd < 0) return 0; *p = (struct pollfd){live_fd, live_joining ? POLLOUT : POLLIN, 0}; return 1; }
static int live_wait(int ms) {
    double now = live_now(); int due = live_due(now), next = -1;
    if (live_on && live_fd < 0 && live_place.w) next = live_try > now ? (int)ceil(live_try - now) : 0;
    if (live_have && live_told + LIVE_TELL - now < (next < 0 ? 1e9 : next)) next = live_told + LIVE_TELL > now ? (int)ceil(live_told + LIVE_TELL - now) : 0;
    if (due >= 0 && (next < 0 || due < next)) next = due;
    return next >= 0 && (ms < 0 || next < ms) ? next : ms;
}
static void live_turn(void) {
    double now = live_now();
    if (live_fd < 0) { if (live_on && live_place.w && now >= live_try) live_call(); return; }
    if (live_joining) {
        struct pollfd p = {live_fd, POLLOUT, 0}; int err = 0; socklen_t n = sizeof err;
        if (poll(&p, 1, 0) <= 0) return;
        if (getsockopt(live_fd, SOL_SOCKET, SO_ERROR, &err, &n) || err) { live_hang_up(); return; }
        live_joining = 0, live_tries = 0, live_say("live 1\n"), live_view();
        return;
    }
    if (live_have && now - live_told >= LIVE_TELL) {
        if (!live_paused) idle_touch(); /* he watches: no sleep */
        live_say("state %d %d %d\n", live_shown, live_left, (int)live_early), live_told = now, live_early = 9999;
    }
    if (live_due(now) == 0 && !live_drew) live_show(now), live_drew = 1;
    else live_drew = 0, live_listen();
}
#endif
