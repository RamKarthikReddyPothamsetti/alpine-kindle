/* video: films from the Mac as moving black-and-white dots (contract: apps/SPEC-video.md). The sound comes from the Mac and is the clock.
 *
 * One dot of the display needs 118 ms, but many refreshes may be under way at once if they change different dots. So the dots are dealt
 * out to four fields that take turns: about 24 refreshes a second instead of 7. Nothing here waits but poll() and, for a moment, the
 * display itself. Films go past refresh() of eink.h: desk/panel.h would follow every dot of them, and that costs more than drawing does. */
#include "ui.h"
#include "hand.h"
#include "handui.h"
static event video_input(int ms);
#define LIST_INPUT video_input
#include "list.h"
#include "removebox.h"
#include "filmhand.h"
#include <arpa/inet.h>
#include <limits.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <signal.h>
#include <stdarg.h>
#include <sys/socket.h>

enum { ROOM = 14 << 20, SLOTS = 1024, TEXT = 65536, RETRY = 3000, LEAD = 60, STEP = 10000, SUBS = 64 };

/* ---- how strong, how fast ------------------------------------------------------------------------------------------------
 * The steps the display has for turning a dot from black to white or back (apps/tests/fps/waveform.py): its frames of 11.8 ms, and how often it pushes the ink. */
static const struct { int wave, told, frames, pushes; } strength[] = {{WF_DU, 35, 15, 14}, {WF_DU, 32, 17, 16}, {WF_DU, 28, 19, 18}, {WF_DU, 26, 22, 21}, {WF_DU, 22, 26, 25}, {WF_A2, 7, 28, 27}};
static int step_now;
/* What the ink wants at this warmth, and the first step that gives it 84 % of that: his pick at 32 degrees (14 of 16). More leaves ghosts, less is pale. In the cold the slowest step has to do. */
static void strength_pick(void) {
    static const int below[] = {3, 6, 9, 12, 15, 18, 21, 24, 27, 30, 33, 38, 43, 99}, wants[] = {72, 64, 56, 50, 42, 36, 30, 25, 21, 18, 16, 14, 12, 11};
    int c = 25, i = 0, n = sizeof strength / sizeof *strength; FILE *f = fopen(PANEL_SENSOR, "r");
    if (f) { if (fscanf(f, "%d", &c) != 1 || c > 60) c = 25; fclose(f); }
    while (c >= below[i] && below[i] < 99) i++;
    for (step_now = 0; step_now < n - 1 && strength[step_now].pushes * 100 < wants[i] * 84; step_now++) {}
}
static int dot_ms(void) { return strength[step_now].frames * 118 / 10 + 11; } /* one refresh, from sent to done */
/* How the film is shown. Clear (his wish of 20 Dec 2026: "just 16 fps but make sure whatever you show is clearer"): each refresh brings one whole picture, and
 * every dot turns that has to, unless an older refresh still works on it (whole_show). Smooth: four groups of dots take turns, 21 a second; moving things blur,
 * because the glass always shows four moments of the film. */
static enum { SMOOTH, CLEAR, LOOKS } looks; /* smooth first: his pick after comparing them ("smoother is the way, the other two are not that great") */
enum { CLEAR_RATE = 16, UNDER_WAY = 4 };
static int turned;                        /* sideways, as large as the screen: Rotate in the Control Panel (his, 21 Dec 2026: no button of its own) */
/* (Three refreshes under way at 16 a second leave no time over: the big picture sideways lost one in ten. At 15 it loses none.) */
static int rate_most(void) { int r = UNDER_WAY * 1000 / dot_ms(), top = looks == SMOOTH ? 24 : turned ? CLEAR_RATE - 1 : CLEAR_RATE; return r > top ? top : r; }

static double now_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static int clampi(int v, int a, int b) { return v < a ? a : v > b ? b : v; }

/* ---- what the app knows ------------------------------------------------------------------------------------------- */

static int fd = -1, joining;              /* the line to the Mac; joining: not there yet */
static double next_try;
typedef struct { char id[40], title[200]; int length, place, seen; } film;
static film films[200];
static int nfilms;
static const char *only;                  /* another app started us with this film: we end with it */
static char say[300];                     /* a line from the Mac, or ours */

static enum { LIST, PLAY } screen;
static film on;                           /* the film that plays */
static int dot = 1, aside;                /* aside: a sheet of the shell lies over the film */
static int ink_paper;                     /* white ink on black is shown as black on white */
static struct { int gen, fields, dot, turned, x, y, w, h, rate, length; } m; /* M */
static int have_m, size, row, rows;       /* bytes of one field, of one of its rows, and how many rows */
static unsigned char *store;               /* the fields that came, one after the other in places of `size` bytes */
static struct { int field; unsigned ms; } slot[SLOTS];
static int cap, head, count;              /* places; the next one to show; how many there are */
static int prime;                         /* after an opening or a jump: so many fields are shown at once, without the clock */
static unsigned char *mem;                /* the picture as the display has it: the frame buffer itself is slow to read */
static int mem_row;
static unsigned sent[4];                  /* each field's last refresh; with whole pictures: the refreshes under way */
/* Whole pictures (m.fields == 1), one bit a dot, 1 = black: */
static unsigned char *glass, *target;     /* what the display has or is turning to; the film's last picture */
static unsigned char *turning;            /* the dots that each of the last refreshes turns, UNDER_WAY - 1 places of `size` bytes */
static int way, turn_no, owed, have_glass;           /* so many refreshes are under way at once; counts them; dots of `target` had to wait */
static double whole_at;                   /* the last refresh */
static int paused = 1;
static double place, place_at, pace = 1;  /* the sound was at `place` at `place_at`, and runs on with `pace` */
static const double speeds[] = {0.5, 0.75, 1, 1.25, 1.5, 2};
static int speed_i = 2;                   /* 1x */
static int muted;                         /* the Mac's sound is off; stays so for the next film */
static double speed = 1;                  /* film time per real time, as picked in the player */
static int have_place;
static struct { unsigned from, to; char text[400]; } subs[SUBS];
static int nsubs, sub_on = -1;
static int shown, left_out; static double told;
static char seen_ids[200][40];            /* films shown as seen in this run, by id */
/* Fingers on the film, the controls, the little boxes over the film, and the play head. */
static film_hand hand;                    /* what a finger on the film means (filmhand.h) */
static int hand_own;                      /* 0 none, 1 filmhand.h follows the finger, 2 a plain finger after FH_MOVED */
static int only_shows;                    /* this finger brought the hidden controls: it presses none of them */
static int controls_on, controls_once;    /* the controls show; they have shown once in this film */
static double controls_at;                /* they go then unless touched */
static int controls_self;                 /* a pause brought them, not his finger: they go when the film goes on */
static int jump_sum, jump_pending;        /* seconds added by quick taps; one seek when they stop */
static double jump_base;                  /* film time when the burst began */
static int fh_was_jump;
static int ov_on;                         /* 0 none, 1 speed, 2 jump: the little box over the film */
static char ov_text[32];
static double ov_until;                   /* it goes then; 0: while the finger is down */
static int ov_raw_x, ov_raw_y, ov_raw_w, ov_raw_h; /* its place on the glass, as the glass lies */
static int ov_cw, ov_ch;                  /* its upright size, as he reads it */
static unsigned char *ov_canvas;
static int head_x, head_valid;            /* where the play head is drawn, a whole dot */
static double head_at;                    /* the film time it belongs to */
static int clock_seen;                    /* a C message came for this film/M */
static int prior_paused, prior_valid;     /* the pause state before an M (which resets it) */
static double prior_at;                   /* and the film's place before it */
static int app_seek;                      /* we asked for a seek: its C may move the head back */
static int nseen_ids;
static int id_seen(const char *id) { for (int i = 0; i < nseen_ids; i++) if (!strcmp(seen_ids[i], id)) return 1; return 0; }
static void note_seen(const char *id) { if (!id_seen(id) && nseen_ids < 200) snprintf(seen_ids[nseen_ids++], sizeof *seen_ids, "%s", id); }
static int film_seen(const film *f) { return f->seen || (f->length > 0 && f->place >= f->length - 60); }
static void mark_seen(const char *id) {
    note_seen(id);
    for (int i = 0; i < nfilms; i++) if (!strcmp(films[i].id, id)) films[i].seen = 1;
    if (!strcmp(on.id, id)) on.seen = 1;
}

/* ---- the line ------------------------------------------------------------------------------------------------------- */

static unsigned char in[5 + TEXT];
static int in_n;                          /* bytes of the present message's head, then of its text */
static int into = -1, into_n;             /* or: this field goes straight to its place; so many bytes are there */
static int skip;                          /* bytes still to come of a field that nobody wants any more */
static unsigned char fhead[13];

static void tell(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
static void hang_up(void) { if (fd >= 0) close(fd); fd = -1, joining = 0, in_n = skip = 0, into = -1, next_try = now_ms() + RETRY; }
static void tell(const char *fmt, ...) {
    char b[1000]; va_list ap;
    if (fd < 0 || joining) return;
    va_start(ap, fmt); int n = vsnprintf(b, sizeof b, fmt, ap); va_end(ap);
    if (n > 0 && n < (int)sizeof b && write(fd, b, n) != n) hang_up(); /* a few bytes: either they fit or the Mac is gone */
}
static void call(void) {
    const char *port = getenv("INK_VIDEO_PORT"); /* for the tests on the Mac */
    struct sockaddr_in a = {.sin_family = AF_INET, .sin_port = htons(port && atoi(port) > 0 ? atoi(port) : 18081), .sin_addr.s_addr = htonl(INADDR_LOOPBACK)};
    int one = 1, room = 1 << 20;
    hang_up();
    if ((fd = socket(AF_INET, SOCK_STREAM, 0)) < 0) return;
    fcntl(fd, F_SETFL, O_NONBLOCK), fcntl(fd, F_SETFD, FD_CLOEXEC);
    setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one), setsockopt(fd, SOL_SOCKET, SO_RCVBUF, &room, sizeof room);
    joining = 1;
    if (connect(fd, (struct sockaddr *)&a, sizeof a) && errno != EINPROGRESS) hang_up();
}

/* ---- the little box over the film: speed or jump --------------------------------------------------------------- */

static unsigned char film_under(int x, int y) { /* what the film has in this dot, as the display last got it */
    if (!have_m) return WHITE;
    int x1 = m.x + m.w * m.dot, y1 = m.y + m.h * m.dot;
    if (x < m.x || x >= x1 || y < m.y || y >= y1) return WHITE;
    if (m.fields == 1) {
        if (!glass) return WHITE;
        int dx = (x - m.x) / m.dot, dy = (y - m.y) / m.dot;
        return (glass[(size_t)dy * row + (dx >> 3)] & (0x80 >> (dx & 7))) ? 0 : WHITE;
    }
    if (!mem) return WHITE;
    return mem[(size_t)((y - m.y) / m.dot) * mem_row + (x - m.x)];
}
static void overlay_restore(int send) {
    if (!ov_on) return;
    int x0 = ov_raw_x < 0 ? 0 : ov_raw_x, y0 = ov_raw_y < 0 ? 0 : ov_raw_y;
    int x1 = ov_raw_x + ov_raw_w > W ? W : ov_raw_x + ov_raw_w;
    int y1 = ov_raw_y + ov_raw_h > H ? H : ov_raw_y + ov_raw_h;
    for (int y = y0; y < y1; y++) {
        unsigned char *r = fb + (size_t)y * PITCH;
        for (int x = x0; x < x1; x++) r[x] = film_under(x, y);
    }
    if (send) refresh(x0, y0, x1 - x0, y1 - y0, WF_DU, 0, 0);
    ov_on = 0, ov_until = 0;
}
static void overlay_blit(void) { /* after a film field wrote the screen: put the box back on top */
    if (!ov_on || !ov_canvas) return;
    if (!turned) {
        for (int yy = 0; yy < ov_raw_h; yy++) {
            int sy = ov_raw_y + yy, dx = ov_raw_x;
            if (sy < 0 || sy >= H) continue;
            int from = dx < 0 ? -dx : 0, to = ov_raw_w; if (dx + to > W) to = W - dx;
            if (to > from) memcpy(fb + (size_t)sy * PITCH + dx + from, ov_canvas + (size_t)yy * ov_cw + from, to - from);
        }
    } else {
        for (int ux = 0; ux < ov_cw; ux++) for (int uy = 0; uy < ov_ch; uy++) {
            int sx = ov_raw_x + (ov_ch - 1 - uy), sy = ov_raw_y + ux;
            if (sx >= 0 && sx < W && sy >= 0 && sy < H) fb[(size_t)sy * PITCH + sx] = ov_canvas[(size_t)uy * ov_cw + ux];
        }
    }
}
static void overlay_apply(void) { overlay_blit(); }
static void overlay_show(int kind, const char *txt, int side) {
    if (ov_on == kind && !strcmp(ov_text, txt)) return;
    overlay_restore(1);
    int px = 34, padx = 22, pady = 14;
    int tw = text_width(&f_ui_bold, px, txt);
    int cw = tw + 2 * padx, ch = px + 2 * pady;
    int fbx = m.x, fby = m.y, fbw = m.w * m.dot, fbh = m.h * m.dot;
    int hx = turned ? fby : fbx, hy = turned ? W - fbx - fbw : fby;
    int hw = turned ? fbh : fbw, hh = turned ? fbw : fbh;
    if (hw < 16 || hh < 16) return;
    if (cw > hw - 12) { cw = hw - 12; if (cw < 8) return; }
    if (ch > hh - 12) { ch = hh - 12; if (ch < 8) return; }
    int margin = hh / 10; if (margin < 8) margin = 8;
    int by = hy + margin;
    if (by + ch > hy + hh - 8) by = hy + hh - 8 - ch;
    if (by < hy + 4) by = hy + 4;
    int cx = side < 0 ? hx + hw / 4 : side > 0 ? hx + hw * 3 / 4 : hx + hw / 2;
    int bx = cx - cw / 2;
    if (bx < hx + 6) bx = hx + 6;
    if (bx + cw > hx + hw - 6) bx = hx + hw - 6 - cw;
    if (by + ch > hy + hh - 4) by = hy + hh - 4 - ch;
    if (bx < hx + 2) bx = hx + 2;
    unsigned char *buf = malloc((size_t)cw * ch);
    if (!buf) return;
    unsigned char *s_fb = fb; int s_W = W, s_H = H, s_P = PITCH, s_paper = hand_paper, s_quiet = hand_quiet;
    fb = buf, W = cw, H = ch, PITCH = cw, hand_paper = 0, hand_quiet = 1;
    fill(0, 0, cw, ch, WHITE);
    frame(0, 0, cw, ch, 3, BLACK);
    text(&f_ui_bold, px, (cw - tw) / 2, (ch - px) / 2, txt, BLACK);
    fb = s_fb, W = s_W, H = s_H, PITCH = s_P, hand_paper = s_paper, hand_quiet = s_quiet;
    free(ov_canvas); ov_canvas = buf, ov_cw = cw, ov_ch = ch;
    snprintf(ov_text, sizeof ov_text, "%s", txt);
    if (!turned) ov_raw_x = bx, ov_raw_y = by, ov_raw_w = cw, ov_raw_h = ch;
    else ov_raw_x = W - by - ch, ov_raw_y = bx, ov_raw_w = ch, ov_raw_h = cw;
    ov_on = kind, ov_until = 0;
    overlay_blit();
    refresh(ov_raw_x, ov_raw_y, ov_raw_w, ov_raw_h, WF_DU, 0, 0);
}

/* ---- the film on the screen ---------------------------------------------------------------------------------------- */

static double clock_ms(double now) { double t = paused || !have_place ? place : place + (now - place_at) * pace; return t < 0 ? 0 : t > INT_MAX ? INT_MAX : t; }
static void clock_set(double at, int stop) {
    if (at < 0) at = 0;
    if (at > INT_MAX) at = INT_MAX;
    double now = now_ms(), off = at - clock_ms(now);
    if (!have_place || stop || paused || fabs(off) > 400) place = at, pace = speed;
    else place = clock_ms(now), pace = speed * (1 + (off > 100 ? .05 : off < -100 ? -.05 : off / 2000)); /* gently: nobody sees it */
    place_at = now, have_place = 1, paused = stop;
}

static unsigned raw_refresh(int x, int y, int w, int h, int wf) { /* real rows; past panel.h */
    struct mxcfb_update_data u;
    overlay_apply();
    memset(&u, 0, sizeof u);
    u.region = (struct mxcfb_rect){y, x, w, h}, u.waveform = wf, u.marker = ++marker, u.hist_bw = WF_DU, u.hist_gray = WF_GC16, u.temp = strength[step_now].told;
    if (ioctl(fbfd, MXCFB_SEND_UPDATE, &u) < 0) perror("video: send");
    return marker;
}
static void raw_wait(unsigned *mark) {
    unsigned w[2] = {*mark, 0};
    if (*mark) ioctl(fbfd, MXCFB_WAIT_FOR_UPDATE_COMPLETE, w);
    *mark = 0;
}
static void film_rest(void) { for (int i = 0; i < 4; i++) raw_wait(&sent[i]); if (turning) memset(turning, 0, (size_t)size * (UNDER_WAY - 1)); }

static uint32_t wide[256][8], mask[8]; /* 8 bits -> the dots they stand for, with the gaps of the other fields */
static int words;
static void wide_make(void) {
    int step = m.fields == 1 ? 1 : 2;
    unsigned char b[32];
    words = 8 * m.dot * step / 4;
    for (int v = 0; v < 256; v++) {
        memset(b, 0, sizeof b);
        for (int i = 0; i < 8; i++) if (!(v & 0x80 >> i)) memset(b + i * m.dot * step, WHITE, m.dot);
        memcpy(wide[v], b, sizeof wide[v]);
    }
    memset(b, 0, sizeof b);
    for (int i = 0; i < 8; i++) memset(b + i * m.dot * step, 0xFF, m.dot);
    memcpy(mask, b, sizeof mask);
}
static const int FX[4] = {0, 1, 1, 0}, FY[4] = {0, 1, 0, 1};
static void dots_show(const unsigned char *s, int k) {
    unsigned char *glass = fb - ink_off * PITCH;
    int wide_px = m.w * m.dot;
    for (int r = 0; r < rows; r++, s += row) {
        int y = m.fields == 4 ? r * 2 + FY[k] : r, off = m.fields == 1 ? 0 : m.fields == 2 ? (y + k) & 1 : FX[k], by = off * m.dot * 8;
        uint32_t *o = (uint32_t *)(void *)(mem + (size_t)y * mem_row);
        for (int g = 0; g < row; g++, o += words)
            for (int z = 0; z < words; z++) o[z] = (o[z] & ~(mask[z] << by)) | wide[s[g]][z] << by; /* a dot and its gap lie in one word */
        for (int z = 0; z < m.dot; z++) memcpy(glass + (size_t)(m.y + y * m.dot + z) * PITCH + m.x, mem + (size_t)y * mem_row, wide_px);
    }
}
/* Every dot that differs from the picture turns now, but for those that a refresh still under way is turning: two at once on one dot would end wrong. */
static void whole_show(const unsigned char *s) {
    unsigned char *to = fb - ink_off * PITCH; int n = way - 1, late = 0;
    raw_wait(&sent[turn_no % way]);
    uint16_t *c = (uint16_t *)(void *)glass, *t = (uint16_t *)(void *)turning, *now = n ? t + (size_t)(turn_no % n) * (size / 2) : 0; const uint16_t *want = (const uint16_t *)(const void *)s;
    for (int y = 0, i = 0; y < rows; y++) {
        uint32_t *o = (uint32_t *)(void *)(to + (size_t)(m.y + y * m.dot) * PITCH + m.x);
        for (int g = 0; g < row; g += 2, i++) {
            unsigned turn = want[i] ^ c[i], work = 0;
            for (int k = 0; k < n; k++) work |= t[k * (size / 2) + i];
            late |= turn & work, turn &= ~work;
            if (now) now[i] = turn;
            if (!turn) continue;
            c[i] ^= turn;
            for (int b = 0; b < 2; b++) {
                if (!(turn >> b * 8 & 255)) continue;
                const uint32_t *from = wide[glass[i * 2 + b]];
                for (int d = 0; d < m.dot; d++) memcpy(o + d * PITCH / 4 + (g + b) * words, from, words * 4);
            }
        }
    }
    sent[turn_no++ % way] = raw_refresh(m.x, m.y, m.w * m.dot, m.h * m.dot, strength[step_now].wave);
    owed = late != 0, whole_at = now_ms();
}
static double owed_at(void) { return whole_at + 150000.0 / m.rate; } /* no new picture came: the dots that had to wait turn now */
/* The page is white: puts the film's picture back, as the display last had it. Without a film, the glass is white too. */
static void picture_again(void) {
    unsigned char *to = fb - ink_off * PITCH;
    if (!have_m) { if (glass) memset(glass, 0, size); return; }
    for (int y = 0; y < m.h; y++) for (int d = 0; d < m.dot; d++) {
        unsigned char *o = to + (size_t)(m.y + y * m.dot + d) * PITCH + m.x;
        if (m.fields != 1) memcpy(o, mem + (size_t)y * mem_row, m.w * m.dot);
        else for (int g = 0; g < row; g++) memcpy(o + g * words * 4, wide[glass[y * row + g]], words * 4);
    }
}
static int field_due(double now) { /* in how many ms; -1: there is none */
    if (screen != PLAY || !have_m || !count || aside) return -1;
    if (prime > 0) return 0;
    if (paused || !have_place) return -1;
    double t = slot[head].ms - LEAD - clock_ms(now);
    return t <= 0 ? 0 : (int)ceil(t);
}
static void field_next(void) {
    double now = now_ms();
    if (field_due(now) != 0) {
        if (owed && screen == PLAY && have_m && !aside && now >= owed_at()) whole_show(target);
        return;
    }
    while (!prime && count > m.fields && slot[(head + m.fields) % cap].ms - (double)LEAD <= clock_ms(now)) head = (head + m.fields) % cap, count -= m.fields, left_out += m.fields;
    int k = slot[head].field;
    if (m.fields == 1) memcpy(target, store + (size_t)head * size, size), whole_show(target);
    else {
        raw_wait(&sent[k]);
        dots_show(store + (size_t)head * size, k);
        sent[k] = raw_refresh(m.x, m.y, m.w * m.dot, m.h * m.dot, strength[step_now].wave);
    }
    head = (head + 1) % cap, count--, shown++;
    if (prime) prime--;
}

/* ---- pages ------------------------------------------------------------------------------------------------------------ */

enum { ROW_H = 176, TOP = 174, HOLD_MS = 600 };
static int hold_row = -1, hold_x, hold_y;
static double hold_at;
static void list_header(void) {
    header("Video");
    fill(700, 0, W - 700, HEADER_H + 40, WHITE);
    hand_on(), pen_seed(95);
    pen_lines(PEN_P({0, HEADER_H - 1.f}, {400, HEADER_H - 3.f}, {(float)W, HEADER_H - 1.f}), 5.5f, 1.3f, 1);
    hand_put(&who_Video, 670, HEADER_H - 5);
}
static int view_wait; /* the page stays up while the Mac makes the new view */
static void draw_list_row(void *what, int i, int y);
static list folio = {.top = TOP, .row_h = ROW_H, .draw = draw_list_row};
static void clock_text(char *b, size_t n, int ms) { int s = ms / 1000; if (s >= 3600) snprintf(b, n, "%d:%02d:%02d", s / 3600, s / 60 % 60, s % 60); else snprintf(b, n, "%d:%02d", s / 60, s % 60); }
static void length_text(char *b, size_t n, int ms) { int min = (ms + 30000) / 60000; if (min < 1) min = 1; snprintf(b, n, "%d min", min); }
static void paper_text(font *f, int px, int x, int y, const char *t, unsigned char ink) {
    if (hand_paper) {
        int w = text_width(f, px, t), q = hand_quiet;
        hand_quiet = 1;
        fill(x - 7, y + px / 8 - 7, w + 14, px + 14, WHITE);
        hand_quiet = q;
    }
    int hp = hand_paper;
    hand_paper = 0;
    text(f, px, x, y, t, ink);
    hand_paper = hp;
}
static void text_base(font *f, int px, int x, int y, const char *t, unsigned char ink) { paper_text(f, px, x, y - font_ascent(f, px), t, ink); }
static void text_base_right(font *f, int px, int rx, int y, const char *t, unsigned char ink) { paper_text(f, px, rx - text_width(f, px, t), y - font_ascent(f, px), t, ink); }
static void paper_text_center(font *f, int px, int cx, int y, const char *t, unsigned char ink) { paper_text(f, px, cx - text_width(f, px, t) / 2, y, t, ink); }
static rect list_row_rect(int i) { return (rect){MARGIN, list_row(&folio, i), W - 2 * MARGIN, ROW_H}; }
static void draw_list_row(void *what, int i, int y) {
    (void)what;
    const film *f = &films[i];
    char t[200], a[32], sub[80];
    length_text(a, sizeof a, f->length);
    int title_right = 1008 - text_width(&f_ui, 30, a) - 24;
    int avail = title_right - 180;
    if (avail < 120) avail = 120;
    text_fit(&f_ui_bold, 37, f->title, avail, t, sizeof t);
    text_base(&f_ui_bold, 37, 180, y + 82, t, BLACK);
    text_base_right(&f_ui, 30, 1008, y + 98, a, BLACK);
    if (film_seen(f)) snprintf(sub, sizeof sub, "watched");
    else if (f->place > 0) { char p[16]; clock_text(p, sizeof p, f->place); snprintf(sub, sizeof sub, "watched to %s", p); }
    else snprintf(sub, sizeof sub, "new");
    text_fit(&f_ui, 27, sub, avail, t, sizeof t);
    text_base(&f_ui, 27, 180, y + 128, t, BLACK);
    hand_put(&thing_film, 104, y + 86);
    if (i < folio.n - 1) hand_rule(56, W - 56, y + 172, 2.6f);
}

/* The player has the whole glass (no blank bar rows: ink_bar_hide), and EDGE px of white all around the film: without them it ran into the Kindle's frame
 * on one side and stood 40 px away on the other ("the borders are cutting off at the edges", his, 21 Dec 2026). */
enum { EDGE = 16, PIC_H = 844, TITLE_Y = 870, SUB_Y = 940, LINE_Y = 1145, KNOB = 14, KEY_ROW = 1216, KEY_TALL = 96 };
enum { B_BACK10, B_PLAY, B_ON10, B_SLOW, B_SPEED, B_FAST, B_MUTE, B_DOTS, B_INK, KEYS, TOP_ACROSS = 6, LOW_ACROSS = 3 };
/* Turned (his, 21 Dec 2026: "move the controls by 90 degrees too"): a strip along the film's lower edge, which is the screen's left one, holds the subtitles, the time
 * line and all keys. They are drawn upright into a picture of their own, side; side_out() turns a part of it onto the screen. Its places: x along the film, y down. */
enum { SIDE = 240, SIDE_SUBS = 100, SIDE_LINE = 120, SIDE_KEYS = 139, SIDE_SMALL = 118, SIDE_WIDE = 215, SIDE_TIME = 150 };
static unsigned char *side, *side_fb;
static int side_w, side_h, side_p;
static int side_in(void) {
    if (!side) { if (!(side = malloc((size_t)H * SIDE))) return 0; memset(side, WHITE, (size_t)H * SIDE); }
    side_fb = fb, side_w = W, side_h = H, side_p = PITCH;
    fb = side, W = side_h, H = SIDE, PITCH = side_h;
    return 1;
}
static rect side_rect(rect r) { return (rect){SIDE - r.y - r.h, r.x, r.h, r.w}; }
static void side_out(rect r, int send) {
    fb = side_fb, W = side_w, H = side_h, PITCH = side_p;
    for (int x = r.x; x < r.x + r.w; x++) for (int y = r.y; y < r.y + r.h; y++) fb[(size_t)x * PITCH + SIDE - 1 - y] = side[(size_t)y * H + x];
    rect t = side_rect(r);
    if (send) refresh(t.x, t.y, t.w, t.h, WF_DU, 0, 0);
}
static rect btn(int i) {
    if (turned) return i <= B_MUTE ? (rect){32 + i * (SIDE_SMALL + 16), SIDE_KEYS, SIDE_SMALL, KEY_TALL}
                                  : (rect){32 + B_DOTS * (SIDE_SMALL + 16) + (i - B_DOTS) * (SIDE_WIDE + 16), SIDE_KEYS, SIDE_WIDE, KEY_TALL};
    if (i < B_MUTE) {
        int w = (W - 2 * 32 - (TOP_ACROSS - 1) * 16) / TOP_ACROSS;
        return (rect){32 + i * (w + 16), KEY_ROW, w, KEY_TALL};
    }
    int j = i - B_MUTE, w = (W - 2 * 32 - (LOW_ACROSS - 1) * 16) / LOW_ACROSS;
    return (rect){32 + j * (w + 16), KEY_ROW + KEY_TALL + 16, w, KEY_TALL};
}
static const char *btn_name(int i) {
    switch (i) {
    case B_SLOW: return "Slower";
    case B_FAST: return "Faster";
    case B_DOTS: return looks == SMOOTH ? "Clearer" : "Smoother";
    case B_INK: return ink_paper ? "As filmed" : "White paper";
    default: return "";
    }
}
/* The standard controls' drawings: a curved arrow around 10, a triangle for play and two bars for pause. */
static void skip_icon(rect r, int ahead) {
    float cx = r.x + r.w / 2.f, cy = r.y + r.h / 2.f - 3.f, rad = 25.f;
    pen_pt p[24];
    hand_on(), pen_seed(410 + ahead * 13 + r.x);
    for (int i = 0; i < 18; i++) {
        float a = (135.f - 270.f * i / 17.f) * (float)M_PI / 180.f;
        p[i] = (pen_pt){cx + rad * cosf(a), cy + rad * sinf(a)};
        if (ahead) p[i].x = 2 * cx - p[i].x;
    }
    pen_line(p, 18, 4.2f, 0.8f, 1);
    float dx = p[17].x - p[16].x, dy = p[17].y - p[16].y, d = sqrtf(dx * dx + dy * dy);
    if (d > 0) dx /= d, dy /= d;
    float nx = -dy, ny = dx, ax = p[17].x, ay = p[17].y;
    pen_pt tip = {ax + dx * 13.f, ay + dy * 13.f}, b1 = {ax - dx * 2.f + nx * 8.f, ay - dy * 2.f + ny * 8.f}, b2 = {ax - dx * 2.f - nx * 8.f, ay - dy * 2.f - ny * 8.f};
    pen_shape((const pen_pt[]){tip, b1, b2}, 3, 3.5f, 1);
    hand_write("10", (int)cx, (int)(cy + 7.f), 1.4f, 1, 1);
}
static void play_icon(rect r) {
    float cx = r.x + r.w / 2.f, cy = r.y + r.h / 2.f;
    hand_on(), pen_seed(520 + paused + r.x);
    if (paused) pen_shape(PEN_P({cx - 15.f, cy - 21.f}, {cx + 21.f, cy}, {cx - 15.f, cy + 21.f}), 5.0f, 1);
    else {
        pen_shape(PEN_P({cx - 18.f, cy - 21.f}, {cx - 5.f, cy - 21.f}, {cx - 5.f, cy + 21.f}, {cx - 18.f, cy + 21.f}), 4.5f, 1);
        pen_shape(PEN_P({cx + 5.f, cy - 21.f}, {cx + 18.f, cy - 21.f}, {cx + 18.f, cy + 21.f}, {cx + 5.f, cy + 21.f}), 4.5f, 1);
    }
}
static void mute_icon(rect r) { /* a plain loudspeaker with one wave; muted: a cross in its place ("just a plain symbol", his, 21 Dec 2026) */
    float cx = r.x + r.w / 2.f - 6, cy = r.y + r.h / 2.f;
    hand_on(), pen_seed(560 + r.x);
    pen_shape(PEN_P({cx - 24, cy - 9}, {cx - 12, cy - 9}, {cx + 2, cy - 22}, {cx + 2, cy + 22}, {cx - 12, cy + 9}, {cx - 24, cy + 9}), 4, 1);
    if (muted) pen_lines(PEN_P({cx + 14, cy - 10}, {cx + 34, cy + 10}), 5, .3f, 1), pen_lines(PEN_P({cx + 34, cy - 10}, {cx + 14, cy + 10}), 5, .3f, 1);
    else pen_line(PEN_P({cx + 16, cy - 13}, {cx + 24, cy}, {cx + 16, cy + 13}), 5, .3f, 1);
}
static void key_draw(int i, int send) {
    rect r = btn(i);
    char b[16];
    if (turned && !side_in()) return;
    if (i == B_PLAY || i == B_BACK10 || i == B_ON10 || i == B_MUTE) {
        hand_button(r, "", 0);
        if (i == B_PLAY) play_icon(r); else if (i == B_MUTE) mute_icon(r); else skip_icon(r, i == B_ON10);
    } else if (i == B_SPEED) {
        fill(r.x, r.y, r.w, r.h, WHITE);
        snprintf(b, sizeof b, "%gx", speed);
        hand_write(b, r.x + r.w / 2, r.y + r.h / 2 + 20, 3.0f, 1, 1);
    } else pill(r, btn_name(i), 0);
    if (turned) side_out(r, send);
    else if (send) refresh(r.x, r.y, r.w, r.h, WF_DU, 0, 0);
}
static void key_show(int i) { if (controls_on && !aside && screen == PLAY) key_draw(i, 1); }
static void speed_set_i(int i, int tell_mac) {
    i = clampi(i, 0, (int)(sizeof speeds / sizeof *speeds) - 1);
    if (i == speed_i) return;
    double now = now_ms(), at = clock_ms(now);
    speed_i = i, speed = speeds[i], pace = speed;
    place = at, place_at = now;
    if (!hand.down) hand.rate = (int)lround(speed * 100);
    if (tell_mac) tell("speed %g\n", speed);
    if (screen == PLAY && !aside && controls_on) key_draw(B_SPEED, 1);
}
static void speed_change(int d) { speed_set_i(speed_i + d, 1); }
/* The play head: its place comes from the film clock, a whole dot at a time, only its own small box refreshed. */
static void track_geom(int *y, int *x0, int *w) { /* inside side_in() when turned */
    if (turned) { *y = SIDE_LINE; *x0 = 32 + SIDE_TIME; *w = W - 2 * (*x0); }
    else { *y = LINE_Y; *x0 = MARGIN + KNOB; *w = W - 2 * (*x0); }
}
static void track_out(int *y, int *x0, int *w) { /* not in side_in(): the screen's own width/height */
    if (turned) { *y = SIDE_LINE; *x0 = 32 + SIDE_TIME; *w = H - 2 * (*x0); }
    else { *y = LINE_Y; *x0 = MARGIN + KNOB; *w = W - 2 * (*x0); }
}
static int head_pos(double at, int x0, int w) {
    if (on.length <= 0 || at < 0) return x0;
    if (at > on.length) at = on.length;
    int off = (int)lround(at * w / on.length);
    return x0 + clampi(off, 0, w);
}
static void progress_draw(int send) {
    if (turned && !side_in()) return;
    int y, x0, w; track_geom(&y, &x0, &w); char a[16], b[16];
    double atd = clock_ms(now_ms());
    int at = clampi((int)atd, 0, on.length);
    rect r = turned ? (rect){0, y - 18, W, 36} : (rect){0, y - 24, W, 82};
    fill(r.x, r.y, r.w, r.h, WHITE);
    fill(x0, y - 2, w, 4, BLACK);
    int x = head_pos(atd, x0, w);
    disc(x, y, KNOB, BLACK);
    clock_text(a, sizeof a, at), clock_text(b, sizeof b, on.length);
    int ty = turned ? y - 18 : y + 20, tx = turned ? 32 : MARGIN;
    text(&f_ui, 30, tx, ty, a, BLACK), text_right(&f_ui, 30, W - tx, ty, b, BLACK);
    if (turned) side_out(r, send);
    else if (send) refresh(r.x, r.y, r.w, r.h, WF_DU, 0, 0);
    head_x = x, head_valid = 1, head_at = atd;
}
static void head_step_draw(int oldx, int newx) { /* the old and new head's small box only */
    if (turned && !side_in()) return;
    int y, x0, w; track_geom(&y, &x0, &w);
    int lo = (oldx < newx ? oldx : newx) - KNOB - 3, hi = (oldx > newx ? oldx : newx) + KNOB + 3;
    if (!turned) { if (lo < 0) lo = 0; if (hi >= W) hi = W - 1; }
    rect r = {lo, y - KNOB - 4, hi - lo + 1, 2 * KNOB + 9};
    fill(r.x, r.y, r.w, r.h, WHITE);
    int l = lo > x0 ? lo : x0, h = hi < x0 + w ? hi : x0 + w;
    if (l <= h) fill(l, y - 2, h - l + 1, 4, BLACK);
    disc(newx, y, KNOB, BLACK);
    if (turned) side_out(r, 1);
    else refresh(r.x, r.y, r.w, r.h, WF_DU, 0, 0);
}
/* Steps: K whole dots of film each, the same K everywhere, K chosen so the time between two steps is at least 150 ms
 * of film time; every step is equally far apart in time, and its place is computed from the film clock (rounded to the
 * nearest step, so never more than K/2 dots behind). */
enum { HEAD_STEP_MS = 150 };
static int head_step_dots(int w) {
    if (on.length <= 0 || w <= 0) return 1;
    int k = (int)ceil((double)HEAD_STEP_MS * w / on.length);
    if (k < 1) k = 1;
    if (k > w) k = w;
    return k;
}
static double head_dt_ms(int w, int *k) {
    *k = head_step_dots(w);
    return (double)(*k) * on.length / w;
}
static void head_tick(double now) {
    if (screen != PLAY || !have_m || !controls_on || !head_valid || on.length <= 0 || aside) return;
    int y, x0, w; track_out(&y, &x0, &w);
    double at = clock_ms(now); if (at < 0) at = 0; if (at > on.length) at = on.length;
    int nx;
    if (paused) nx = head_pos(at, x0, w);
    else {
        int k; double dt = head_dt_ms(w, &k);
        double n = floor(at / dt + 0.5);
        if (n < 0) n = 0;
        int off = (int)lround(n * k);
        nx = x0 + clampi(off, 0, w);
        if (nx < head_x) nx = head_x; /* never backwards while it plays */
    }
    if (nx != head_x) { head_step_draw(head_x, nx); head_x = nx, head_at = at; }
}
static int head_wait(double now) { /* ms to the next step; -1: none */
    if (screen != PLAY || !have_m || !controls_on || !head_valid || paused || aside || on.length <= 0 || !have_place) return -1;
    int y, x0, w; track_out(&y, &x0, &w);
    if (head_x >= x0 + w) return -1;
    double at = clock_ms(now); if (at < 0) at = 0; if (at > on.length) at = on.length;
    if (at >= on.length) return -1;
    int k; double dt = head_dt_ms(w, &k);
    double n = floor(at / dt + 0.5);
    double boundary = (n + 0.5) * dt;
    while (boundary <= at + 1e-6) boundary += dt;
    if (boundary > on.length) boundary = on.length;
    double p = pace > 0.01 ? pace : 0.01;
    double d = (boundary - at) / p;
    int ms = (int)ceil(d - 0.0005);
    if (ms < 1) ms = 1;
    if (ms > 1000) ms = 1000;
    return ms;
}
static void controls_show(double now) {
    if (screen != PLAY || !have_m || aside) return;
    if (controls_on) { controls_at = now + 4000; return; }
    controls_on = 1, controls_once = 1, controls_at = now + 4000;
    progress_draw(1);
    for (int i = 0; i < KEYS; i++) key_draw(i, 1);
}
static void controls_hide(void) {
    if (!controls_on) return;
    controls_on = 0, controls_at = 0, head_valid = 0;
    if (aside) return;
    if (turned) {
        if (!side_in()) return;
        rect r = {0, SIDE_SUBS, W, SIDE - SIDE_SUBS};
        fill(r.x, r.y, r.w, r.h, WHITE);
        side_out(r, 1);
    } else {
        int y0 = LINE_Y - 30;
        fill(0, y0, W, H - y0, WHITE);
        refresh(0, y0, W, H - y0, WF_DU, 0, 0);
    }
}
static void controls_touch(double now) { if (controls_on) controls_at = now + 4000, controls_self = 0; }
static int wrap_y; /* where the next line of a wrapped text goes */
static int wrap_px, wrap_x;
static void wrap_line(const char *l, int n, void *ctx) {
    char b[400]; (void)ctx;
    if (n >= (int)sizeof b) n = sizeof b - 1;
    memcpy(b, l, n), b[n] = 0;
    paper_text_center(&f_ui_bold, wrap_px, wrap_x, wrap_y, b, BLACK), wrap_y += wrap_px * 5 / 4;
}
static void subs_text(int px, int x, int y, int w) { /* the subtitle that is on, else the Mac's notice */
    const char *t = say[0] ? say : sub_on >= 0 ? subs[sub_on].text : "";
    char b[400]; snprintf(b, sizeof b, "%s", t);
    wrap_px = px, wrap_x = x, wrap_y = y;
    for (char *l = b, *e; l; l = e) { if ((e = strchr(l, '\n'))) *e++ = 0; if (*l) text_wrap(&f_ui_bold, px, l, w, wrap_line, 0); }
}
static void subs_draw(int send) {
    if (!turned) {
        fill(0, SUB_Y, W, LINE_Y - 30 - SUB_Y, WHITE);
        subs_text(42, W / 2, SUB_Y + 10, W - 2 * MARGIN);
        if (send) refresh(0, SUB_Y, W, LINE_Y - 30 - SUB_Y, WF_DU, 0, 0);
        return;
    }
    if (!side_in()) return;
    rect r = {0, 0, W, SIDE_SUBS};
    fill(r.x, r.y, r.w, r.h, WHITE);
    subs_text(40, W / 2, 0, W - 200);
    side_out(r, send);
}
static void subs_turn(void) { /* which one is on now */
    unsigned at = (unsigned)fmax(0, clock_ms(now_ms())); int was = sub_on, n = -1;
    for (int i = 0; i < nsubs; i++) if (subs[i].from <= at && at < subs[i].to) n = i;
    if (n == was) return;
    sub_on = n;
    if (!say[0]) subs_draw(1);
}

static void title_draw(int send) {
    if (turned) return;
    char t[200]; text_fit(&f_serif_bold, 48, on.title, W - 2 * MARGIN, t, sizeof t);
    fill(0, TITLE_Y - 10, W, SUB_Y - TITLE_Y, WHITE), text_center(&f_serif_bold, 48, W / 2, TITLE_Y, t, BLACK);
    if (send) refresh(0, TITLE_Y - 10, W, SUB_Y - TITLE_Y, WF_DU, 0, 0);
}
static void hand_box_setup(void) { /* the film's box as the glass lies, for filmhand.h */
    if (!have_m) { fh_box(&hand, 0, 0, 0, 0, turned); return; }
    fh_box(&hand, m.x, m.y, m.w * m.dot, m.h * m.dot, turned);
    if (!hand.down) hand.rate = (int)lround(speed * 100);
}
static void film_fingers_forget(int restore_ov) {
    fh_forget(&hand);
    hand_own = 0, fh_was_jump = 0;
    jump_pending = 0, jump_sum = 0;
    if (ov_on) { if (restore_ov) overlay_restore(1); else ov_on = 0, ov_until = 0; }
    controls_on = 0, controls_once = 0, controls_at = 0;
    head_valid = 0, clock_seen = 0, app_seek = 0;
}
static void page_draw(void) { /* whole page, with a flash: what the film left is gone */
    film_rest(), press_forget();
    view_wait = 0;
    if (screen == LIST) {
        list_header();
        hold_row = -1;
        folio.top = TOP, folio.bottom = H, folio.row_h = ROW_H, folio.n = nfilms;
        if (nfilms > 0) list_draw(&folio);
        const char *t = fd < 0 || joining ? "The Mac is not there. I keep trying." : say[0] ? say : !nfilms ? "No films yet. On the Mac: alpine video ADDRESS" : "";
        if (*t && (!nfilms || say[0])) wrap_px = 40, wrap_x = W / 2, wrap_y = H / 2 - 60, text_wrap(&f_ui_bold, 40, t, W - 4 * MARGIN, wrap_line, 0);
    } else {
        if (ov_on) ov_on = 0, ov_until = 0;
        fill(0, 0, W, H, WHITE);
        picture_again();
        title_draw(0); /* upright only */
        if (turned && side) memset(side, WHITE, (size_t)H * SIDE);
        if (controls_on) {
            progress_draw(0);
            for (int i = 0; i < KEYS; i++) key_draw(i, 0);
        }
        subs_draw(0);
    }
    flip_flash();
}
static void view_tell(void) {
    strength_pick();
    tell("view %d %d %d %d %d %d %d %d\n", turned ? SIDE : EDGE, ink_off + EDGE, turned ? W - SIDE - EDGE : W - 2 * EDGE, turned ? H - 2 * EDGE : PIC_H - 2 * EDGE, turned, dot, rate_most(), looks == SMOOTH ? 4 : 1);
}
static void film_forget(void) { owed = 0; if (into >= 0) skip = size - into_n, into = -1; head = count = nsubs = 0, sub_on = -1, have_m = 0, have_place = 0, paused = 1, place = 0; }
static void film_open(const film *f) {
    ink_bar_hide(), turned = ink_turned(), ink_side(turned);
    on = *f, screen = PLAY, say[0] = 0, film_forget(), place = f->place, shown = left_out = 0, told = now_ms();
    film_fingers_forget(0);
    hand_box_setup();
    hold_row = -1;
    view_tell(), tell("open %s\n", f->id);
    page_draw();
}
static void film_close(void) { film_fingers_forget(0), ink_side(0), tell("close\n"); if (only) exit(0); tell("list\n"), ink_bar_show(), screen = LIST, say[0] = 0, film_forget(), page_draw(); }
static void view_new(void) {
    film_fingers_forget(1);
    film_forget(), place = clampi((int)place, 0, on.length), view_tell();
    hand_box_setup();
    if (turned) view_wait = 1; /* keep the old page up until the Mac's new M comes */
    else page_draw();
}
static void play_turn(void) {
    tell(paused ? "play\n" : "pause\n");
}
static void jump(int to) { app_seek = 1; tell("seek %d\n", clampi(to, 0, on.length)); }
static void jump_by(int by) { double t = clock_ms(now_ms()) + by; jump((int)(t < 0 ? 0 : t > INT_MAX ? INT_MAX : t)); }

/* ---- what the Mac says -------------------------------------------------------------------------------------------------- */

static unsigned u16_(const unsigned char *p) { return p[0] | p[1] << 8; }
static unsigned u32_(const unsigned char *p) { return p[0] | p[1] << 8 | p[2] << 16 | (unsigned)p[3] << 24; }

static void list_take(char *t) { /* film_open is above */
    nfilms = 0;
    for (char *l = t, *e; l && *l && nfilms < (int)(sizeof films / sizeof *films); l = e) {
        if ((e = strchr(l, '\n'))) *e++ = 0;
        char *a = strchr(l, '\t'), *b = a ? strchr(a + 1, '\t') : 0, *c = b ? strchr(b + 1, '\t') : 0;
        if (!c) continue;
        *a = *b = *c = 0;
        film *f = &films[nfilms];
        if (strlen(l) >= sizeof f->id || strchr(l, ' ')) continue;
        snprintf(f->id, sizeof f->id, "%s", l), snprintf(f->title, sizeof f->title, "%s", a + 1), f->length = atoi(b + 1), f->place = atoi(c + 1);
        f->seen = (f->length > 0 && f->place >= f->length - 60) || id_seen(f->id);
        if (f->seen) note_seen(f->id);
        nfilms++;
    }
    hold_row = -1;
    if (screen == LIST) page_draw();
    static int begun;
    if (only && !begun) for (int i = 0; i < nfilms; i++) if (!strcmp(films[i].id, only)) { begun = 1, film_open(&films[i]); return; }
}
static int film_bad(void) { /* no buffers: a half-made film would read past them */
    film_forget();
    free(mem), mem = NULL, free(glass), glass = NULL, free(target), target = NULL, free(turning), turning = NULL;
    have_glass = 0, size = 0;
    return -1;
}
static int film_take(const unsigned char *p, int n) { /* M; -1: it makes no sense */
    if (n < 20) return -1;
    int new_w = u16_(p + 8), new_h = u16_(p + 10), fields = p[1], d = p[2], x = u16_(p + 4), y = u16_(p + 6);
    if ((fields != 1 && fields != 2 && fields != 4) || (d != 1 && d != 2) || !new_w || !new_h || new_w % 16 || new_h % 2 || x % 8 || x + new_w * d > W || y < ink_off || y + new_h * d > H + ink_off) return -1;
    film_rest();
    int same = have_glass && m.fields == 1 && fields == 1 && m.x == x && m.y == y && m.w == new_w && m.h == new_h && m.dot == d;
    m.gen = p[0], m.fields = fields, m.dot = d, m.turned = p[3], m.x = x, m.y = y, m.w = new_w, m.h = new_h, ink_paper = u16_(p + 14) & 1, m.rate = u16_(p + 12);
    m.length = u32_(p + 16) > INT_MAX ? INT_MAX : (int)u32_(p + 16);
    if (m.rate < 100) m.rate = 100;
    if (n > 20 && strncmp(on.title, (const char *)p + 20, sizeof on.title - 1)) snprintf(on.title, sizeof on.title, "%s", (const char *)p + 20), title_draw(!turned && !aside);
    row = m.w / (fields == 1 ? 1 : 2) / 8, rows = fields == 4 ? m.h / 2 : m.h, size = row * rows;
    cap = ROOM / size > SLOTS ? SLOTS : ROOM / size, head = count = 0, nsubs = 0, prime = fields;
    if (sub_on >= 0) sub_on = -1, subs_draw(1);
    mem_row = (m.w * m.dot + 31) / 32 * 32;
    free(mem), mem = malloc((size_t)mem_row * m.h);
    if (!mem) return film_bad();
    memset(mem, WHITE, (size_t)mem_row * m.h), wide_make();
    if (!same) free(glass), glass = calloc(1, size); /* the page is white there; after a jump the old picture is still on the glass */
    free(target), free(turning), target = calloc(1, size), turning = calloc(UNDER_WAY - 1, size);
    if (!glass || !target || !turning) return film_bad();
    way = clampi((dot_ms() * m.rate - 5000 + 99999) / 100000, 1, UNDER_WAY), turn_no = 0, owed = 0, have_glass = 1;
    if (m.length > 0) on.length = m.length;
    have_m = 1, have_place = 0, paused = 1;
    if (!aside) key_show(B_INK);
    if (view_wait) page_draw(); /* the new view came: replace the old page now */
    return 0;
}
static int message(int type, unsigned char *p, int n) { /* a whole one, with a 0 behind it; -1: hang up */
    p[n] = 0;
    switch (type) {
    case 'L': list_take((char *)p); break;
    case 'M':
        if (screen != PLAY) return 0;
        { int op = paused; double oat = clock_ms(now_ms()); int r = film_take(p, n); if (!r) { prior_paused = op, prior_at = oat, prior_valid = 1; hand_box_setup(); } return r; }
    case 'C':
        if (n < 8) return -1;
        if (screen != PLAY || !have_m || p[0] != m.gen) break;
        {
            int was = prior_valid ? prior_paused : paused, from_m = prior_valid, sought = app_seek;
            prior_valid = 0, app_seek = 0;
            double now = now_ms(), before = from_m ? prior_at : clock_ms(now);
            clock_set(u32_(p + 4), p[1]);
            double after = clock_ms(now);
            if (paused) {
                if (!was || !clock_seen) {
                    if (controls_on) controls_at = now + 4000, key_show(B_PLAY);
                    else controls_show(now), controls_self = controls_on;
                } else if (controls_on && !aside && (sought || fabs(after - before) > 50)) progress_draw(1);
            } else {
                if (was && controls_on && controls_self) controls_hide();
                else if (was) key_show(B_PLAY); /* he brought them: they stay until 4 s after the last touch */
                if (controls_on && !aside && (was || (sought && fabs(after - before) > 50))) progress_draw(1);
            }
            clock_seen = 1;
        }
        break;
    case 'S':
        if (n < 12) return -1;
        if (screen != PLAY || !have_m || p[0] != m.gen) break;
        if (nsubs == SUBS) memmove(subs, subs + 1, sizeof subs - sizeof *subs), nsubs--, sub_on = sub_on >= 0 ? sub_on - 1 : -1;
        subs[nsubs].from = u32_(p + 4), subs[nsubs].to = u32_(p + 8), snprintf(subs[nsubs].text, sizeof subs->text, "%s", (char *)p + 12), nsubs++;
        break;
    case 'E': screen = LIST, film_fingers_forget(0), film_forget(), snprintf(say, sizeof say, "%s", (char *)p), page_draw(); break;
    case 'I': snprintf(say, sizeof say, "%s", (char *)p); if (screen == PLAY) subs_draw(1); else page_draw(); break;
    default: return -1;
    }
    return 0;
}
/* Reads what is there, but not for long: the next field may be due. Fields go straight to their places. */
static void listen_mac(void) {
    for (double end = now_ms() + 12; fd >= 0 && now_ms() < end;) {
        static unsigned char waste[16384]; ssize_t r;
        if (skip) { if ((r = read(fd, waste, skip < (int)sizeof waste ? skip : (int)sizeof waste)) > 0) { skip -= r; continue; } }
        else if (into >= 0) {
            if ((r = read(fd, store + (size_t)into * size + into_n, size - into_n)) > 0) {
                if ((into_n += r) == size) slot[into].field = fhead[6], slot[into].ms = u32_(fhead + 9) > INT_MAX ? INT_MAX : u32_(fhead + 9), count++, into = -1;
                continue;
            }
        } else {
            int field = in_n >= 5 && in[0] == 'F', n = in_n < 5 ? 0 : (int)u32_(in + 1), want = in_n < 5 ? 5 : field ? 13 : 5 + n;
            if ((r = read(fd, in + in_n, want - in_n)) > 0) {
                in_n += r;
                if (in_n == 5) { field = in[0] == 'F', n = u32_(in + 1); if (n < 0 || (!field && n >= TEXT) || (field && (n < 8 || n > 400000))) { hang_up(); return; } }
                if (in_n < 5 || in_n < (field ? 13 : 5 + n)) continue;
                int type = in[0]; in_n = 0;
                if (!field) { if (message(type, in + 5, n)) { hang_up(); return; } continue; }
                memcpy(fhead, in, 13);
                int ok = screen == PLAY && have_m && in[5] == m.gen;
                if (ok && (n - 8 != size || in[6] >= m.fields)) {
                    hang_up(); film_forget(), snprintf(say, sizeof say, "The Mac is gone. I keep trying."), subs_draw(1);
                    return;
                }
                if (!ok) skip = n - 8;
                else if (count >= cap) skip = n - 8;   /* full: drop the field, not over the head */
                else into = (head + count) % cap, into_n = 0;
                continue;
            }
        }
        if (r == 0 || (errno != EAGAIN && errno != EINTR)) { hang_up(); if (screen == PLAY) film_forget(), snprintf(say, sizeof say, "The Mac is gone. I keep trying."), subs_draw(1); else page_draw(); }
        return;
    }
}

/* ---- the line goes on in the list --------------------------------------------------------------------------------------- */

static void net_ready(void) {
    if (fd < 0) return;
    if (joining) {
        int err = 0; socklen_t n = sizeof err;
        if (getsockopt(fd, SOL_SOCKET, SO_ERROR, &err, &n) || err) hang_up();
        else {
            joining = 0, tell("video 1\n");
            if (speed_i != 2) tell("speed %g\n", speed);
            if (muted) tell("mute 1\n");
            tell("list\n");
            if (screen == PLAY) say[0] = 0, film_forget(), view_tell(), tell("open %s\n", on.id), page_draw();
        }
    } else listen_mac();
}

/* input_wait for the list: the Mac's line is served too, so notices and L come in without a touch. It looks in at input_wait() five
 * times a second: the shell draws its bar there, and makes the dots strong that a scroll left pale. */
static event video_input(int ms) {
    double end = now_ms() + ms;
    for (;;) {
        if (screen != LIST) return (event){EV_TAP, -1000, -1000, -1000, -1000}; /* a film began by itself */
        event e = input_wait(0);
        double now = now_ms(); int wait = 200;
        if (e.type != EV_NONE || (ms >= 0 && now >= end)) return e;
        if (fd < 0 && now >= next_try) call();
        if (fd < 0 && next_try - now < wait) wait = clampi((int)(next_try - now), 0, wait);
        if (ms >= 0 && end - now < wait) wait = (int)ceil(end - now);
        struct pollfd p[3] = {{touchfd, POLLIN, 0}, {keyfd, POLLIN, 0}, {fd, joining ? POLLOUT : POLLIN, 0}};
        if (poll(p, fd >= 0 ? 3 : 2, wait) > 0 && fd >= 0 && p[2].revents) net_ready();
    }
}

/* ---- touch ---------------------------------------------------------------------------------------------------------------- */

static void fire_hold(int ignore_lift) {
    if (hold_row < 0) return;
    int i = hold_row;
    hold_row = -1;
    if (i < 0 || i >= nfilms) return;
    press_off();
    folio.on = folio.dragging = 0;
    if (remove_box(list_row_rect(i), ignore_lift) && i < nfilms) tell("forget %s\n", films[i].id);
}
static void list_touch(const event *e) {
    if (e->type == EV_DOWN) {
        hold_row = -1;
        if (hit(back_btn, e->x, e->y)) { press_on(back_btn); return; }
        int row = list_at(&folio, e->y);
        if (row >= 0 && row < nfilms && hit(list_row_rect(row), e->x, e->y)) {
            press_on(list_clip(&folio, list_row_rect(row)));
            hold_row = row, hold_x = e->x, hold_y = e->y, hold_at = now_ms() + HOLD_MS;
        }
        return;
    }
    if (e->type == EV_MOVE) {
        if (hold_row >= 0 && (abs(e->x - hold_x) >= GEST_DEAD || abs(e->y - hold_y) >= GEST_DEAD))
            hold_row = -1, press_off();
        return;
    }
    if (e->type != EV_TAP) return;
    if (e->x == -1000 && e->y == -1000) { hold_row = -1; press_forget(); return; }
    if (hold_row >= 0 && now_ms() >= hold_at) { fire_hold(0); return; } /* the lift of a hold is no tap */
    hold_row = -1;
    int nav = gest_nav(e), moved = gest_moved(e);
    if (nav > 0 || (!moved && hit(back_btn, e->x, e->y))) { press_forget(); exit(0); }
    if (moved) { press_off(); return; }
    int row = list_at(&folio, e->y);
    if (row >= 0 && row < nfilms && hit(list_row_rect(row), e->x, e->y)) { press_forget(); film_open(&films[row]); }
    else press_off();
}

static void jump_flush(double now) {
    (void)now;
    if (!jump_pending) return;
    int to = (int)lround(jump_base + jump_sum * 1000.0);
    jump_pending = 0, jump_sum = 0;
    if (on.length > 0) jump(clampi(to, 0, on.length));
}
static int nearest_speed_i(int pct) {
    static const int sp[] = {50, 75, 100, 125, 150, 200};
    int best = 0, bd = 100000;
    for (int i = 0; i < (int)(sizeof sp / sizeof *sp); i++) { int d = abs(sp[i] - pct); if (d < bd) bd = d, best = i; }
    return best;
}
static void apply_fh_action(fh_act a, double now) {
    switch (a.what) {
    case FH_JUMP: {
        if (!jump_pending) jump_base = clock_ms(now), jump_sum = 0;
        jump_sum += a.value, jump_pending = 1, fh_was_jump = 1;
        char b[32]; snprintf(b, sizeof b, "%+d s", jump_sum);
        overlay_show(2, b, jump_sum > 0 ? 1 : -1);
        ov_until = 0;
        break;
    }
    case FH_PRESS:
        jump_flush(now);
        play_turn();
        break;
    case FH_RATE: {
        int i = nearest_speed_i(a.value);
        if (i != speed_i) speed_set_i(i, 1);
        char b[32]; snprintf(b, sizeof b, "%gx", speeds[i]);
        overlay_show(1, b, 0);
        ov_until = 0;
        break;
    }
    case FH_RATE_END:
        hand.rate = (int)lround(speeds[speed_i] * 100);
        if (ov_on == 1) ov_until = now + 995;
        break;
    case FH_CONTROLS:
        controls_show(now), controls_self = 0;
        break;
    case FH_MOVED:
        hand_own = 2;
        fh_forget(&hand);
        break;
    default: break;
    }
}
static void on_event(const event *e) {
    if (e->type == EV_POWER) { if (screen == PLAY && !paused) tell("pause\n"); film_rest(), sleep_now(), hang_up(), next_try = 0; return; }
    if (screen == LIST) { if (e->type == EV_DOWN || e->type == EV_MOVE || e->type == EV_TAP) list_touch(e); return; }
    double now = now_ms();
    if (e->type == EV_MOVE) {
        if (hand_own == 1) {
            fh_act a = fh_move(&hand, e->x, e->y, now);
            if (a.what != FH_NONE) apply_fh_action(a, now);
        }
        if (controls_on) {
            int fx = turned ? e->y : e->x, fy = turned ? SIDE - 1 - e->x : e->y;
            int on_line = turned ? fy >= SIDE_SUBS - 10 && fy < SIDE_KEYS : fy > LINE_Y - 50 && fy < LINE_Y + 50;
            int at = -1;
            for (int i = 0; i < KEYS; i++) if (hit(btn(i), fx, fy)) at = i;
            if (at >= 0 || on_line) controls_touch(now);
        }
        return;
    }
    if (e->type != EV_DOWN && e->type != EV_TAP) return;

    if (e->type == EV_DOWN) {
        if (have_m && screen == PLAY && !aside && fh_in(&hand, e->x, e->y)) {
            hand_own = 1, fh_was_jump = 0;
            hand.rate = (int)lround(speed * 100);
            fh_act a = fh_down(&hand, e->x, e->y, now);
            if (a.what != FH_NONE) apply_fh_action(a, now);
            return;
        }
        hand_own = only_shows = 0; /* a plain finger outside the film */
    }

    if (e->type == EV_TAP && hand_own == 1) {
        fh_act a = fh_move(&hand, e->ux, e->uy, now); /* a quick swipe may come without a move */
        if (a.what != FH_NONE) apply_fh_action(a, now);
        if (hand_own == 1) {
            hand_own = 0;
            a = fh_up(&hand, ink_on && ink_held > 0 ? hand.t0 + ink_held : now); /* the panel's clock: it joins two quick taps into one longer touch */
            if (a.what != FH_NONE) apply_fh_action(a, now);
            if (fh_was_jump && ov_on == 2) ov_until = now + 695;
            fh_was_jump = 0;
            return;
        }
    }

    int nav = e->type == EV_TAP ? gest_nav(e) : 0, moved = e->type == EV_TAP && gest_moved(e);
    /* Turned: the finger's place as he holds it, in the strip's own places (fy below 0: on the film). */
    int fx = turned ? e->y : e->x, fy = turned ? SIDE - 1 - e->x : e->y, ux = turned ? e->uy : e->ux;
    int on_line = turned ? fy >= SIDE_SUBS - 10 && fy < SIDE_KEYS : fy > LINE_Y - 50 && fy < LINE_Y + 50;
    int line_hit = on_line || (!turned && fy > LINE_Y - 50 && fy < LINE_Y + 70);
    int at = -1;
    for (int i = 0; i < KEYS; i++) if (hit(btn(i), fx, fy)) at = i;
    if (e->type == EV_DOWN) {
        if ((at >= 0 || line_hit) && screen == PLAY) {
            if (!controls_on && !aside) controls_show(now), only_shows = 1;
            if (controls_on) controls_touch(now);
            if (controls_on && !only_shows && at >= 0 && at != B_SPEED) press_on(turned ? side_rect(btn(at)) : btn(at));
        } else if (at >= 0 && at != B_SPEED && controls_on) press_on(turned ? side_rect(btn(at)) : btn(at));
        return;
    }
    if (hand_own == 2) hand_own = 0;
    press_off();
    if (nav > 0) { film_close(); return; }
    if (moved && !on_line) return;
    if (!controls_on || only_shows) { only_shows = 0; return; }
    if (controls_on && (at >= 0 || line_hit)) controls_touch(now);
    if (at == B_BACK10) jump_by(-STEP);
    else if (at == B_PLAY || (!turned && fy < PIC_H)) play_turn();
    else if (at == B_ON10) jump_by(STEP);
    else if (at == B_SLOW) speed_change(-1);
    else if (at == B_FAST) speed_change(1);
    else if (at == B_MUTE) muted = !muted, tell("mute %d\n", muted), key_show(B_MUTE);
    else if (at == B_DOTS) looks = (looks + 1) % LOOKS, dot = 1, view_new();
    else if (at == B_INK) tell("ink %s\n", ink_paper ? "film" : "paper");
    else if (line_hit) {
        int x0 = turned ? 32 + SIDE_TIME : MARGIN, x1 = (turned ? H : W) - x0;
        jump((int)((double)(clampi(ux, x0, x1) - x0) / (x1 - x0) * on.length));
    } else if (turned && fy < 0) { if (fx < H / 3) jump_by(-STEP); else if (fx > H * 2 / 3) jump_by(STEP); else play_turn(); }
}

/* ---- the loop ---------------------------------------------------------------------------------------------------------------- */

static void list_turn(void) {
    if (hold_row >= 0 && now_ms() >= hold_at) fire_hold(1);
    int timeout = -1;
    if (hold_row >= 0) {
        double left = hold_at - now_ms();
        if (left <= 0) { fire_hold(1); return; }
        timeout = left > 1000 ? 1000 : (int)ceil(left);
    }
    event e = list_wait(&folio, timeout);
    if (screen != LIST) return;
    if (e.type == EV_NONE) {
        if (hold_row >= 0 && now_ms() >= hold_at) fire_hold(1);
        return;
    }
    on_event(&e);
}
static void turn(void) {
    if (screen == LIST) { list_turn(); return; }
    double now = now_ms(); int wait = 1000;
    if (screen == PLAY && have_m && have_place && on.length > 0 && !on.seen && clock_ms(now) >= on.length - 60) mark_seen(on.id);
    if (ink_on && sh_sheet_up() != aside) { /* the shell's sheet takes the screen: the film waits for it */
        aside = !aside;
        if (screen == PLAY) {
            static int ran;
            if (aside) {
                fh_forget(&hand), jump_flush(now);
                hand_own = 0, fh_was_jump = 0;
                if (ov_on) ov_on = 0, ov_until = 0;
                controls_on = 0, controls_at = 0, head_valid = 0;
                if ((ran = !paused)) tell("pause\n");
            } else {
                if (ink_turned() != turned) turned = !turned, ink_side(turned), view_new();
                else page_draw();
                if (ran) tell("play\n");
            }
        }
    }
    if (screen == PLAY && !aside) {
        int burst = hand.waits && hand.mode == 4;
        fh_act a = fh_turn(&hand, now);
        if (a.what != FH_NONE) apply_fh_action(a, now);
        if (burst && !hand.waits && !hand.mode && a.what == FH_NONE) jump_flush(now);
    }
    if (!aside && controls_on && controls_at > 0 && now >= controls_at) controls_hide();
    if (ov_on && ov_until > 0 && now >= ov_until) overlay_restore(1);
    if (screen == PLAY && !aside) head_tick(now);
    int due = field_due(now);
    if (due >= 0 && due < wait) wait = due;
    if (owed && have_m && !aside && owed_at() - now < wait) wait = clampi((int)ceil(owed_at() - now), 0, wait);
    if (screen == PLAY && !aside) {
        int fw = fh_wait(&hand, now);
        if (fw >= 0 && fw < wait) wait = fw;
        int hw = head_wait(now);
        if (hw >= 0 && hw < wait) wait = hw;
        if (controls_on && controls_at > 0) { int cw = (int)ceil(controls_at - now); if (cw < 0) cw = 0; if (cw < wait) wait = cw; }
        if (ov_on && ov_until > 0) { int ow = (int)ceil(ov_until - now); if (ow < 0) ow = 0; if (ow < wait) wait = ow; }
    }
    if (fd < 0) { if (now >= next_try) call(); if (next_try - now < wait) wait = clampi((int)(next_try - now), 0, 1000); }
    if (screen == PLAY && !paused) {
        idle_touch();
        if (now - told >= 2000) tell("state %d %d %d\n", shown, left_out, count && m.rate ? (int)(slot[(head + count - 1) % cap].ms - clock_ms(now)) : 0), told = now;
        double sd = told + 2000 - now;
        int sw = sd <= 0 ? 0 : (int)ceil(sd - 0.0005);
        if (sw < wait) wait = sw;
        if (nsubs > 0 && wait > 100) wait = 100; /* subtitles that are here */
    }
    if (screen == PLAY && have_m && !aside) subs_turn();
    int full = have_m && into < 0 && count >= cap; /* no room: the Mac waits */
    if (evq_head != evq_tail) wait = 0;
    struct pollfd p[3] = {{touchfd, POLLIN, 0}, {keyfd, POLLIN, 0}, {fd, joining ? POLLOUT : POLLIN, 0}};
    int old = fd;
    if (poll(p, fd >= 0 && !full ? 3 : 2, wait) <= 0) p[2].revents = 0;
    field_next();
    event e;
    while ((e = input_wait(0)).type != EV_NONE) on_event(&e);
    if (fd >= 0 && fd == old && !full && p[2].revents) {
        net_ready();
    }
}
static void leave(void) { film_rest(); }

int main(int argc, char **argv) {
    if (argc > 1) only = argv[1];
    ink_dark_off_for_this(1); /* before fb_open(), which draws the bar: a film is shown as filmed (its own 'White paper' switch is the choice); raw_refresh() has no inversion bit, so nothing else may have it */
    if (fb_open() || fonts_load()) return 1;
    if (!(store = malloc(ROOM))) return 1;
    input_open();
    ink_can_turn(1);
    want_moves = 1;
    signal(SIGPIPE, SIG_IGN), atexit(leave);
    folio.top = TOP, folio.bottom = H, folio.n = nfilms;
    page_draw(), next_try = 0;
    for (;;) turn();
}
