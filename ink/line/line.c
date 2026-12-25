/* line.c: the connection itself: who may come in, frames, flow control, heartbeat. PROTOCOL.md says what the numbers mean. */
#define _GNU_SOURCE
#define _DARWIN_C_SOURCE
#include "line.h"
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <net/if.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <sys/wait.h>
#include <unistd.h>
#ifndef MSG_NOSIGNAL
#define MSG_NOSIGNAL 0
#endif

enum { HELLO = 1, REFUSE, SEEN, GIVE, PING, CALM, MORE = 128, HEAD = 4, HELLO_MIN = 88, OLD = 1, TAKEN = 2 };
enum { LINK_MS = 2000 };   /* the old helper touched the file at each beat, too; a reader counts it for 15 s */
enum { FLOOR = 8192, TOP = 1 << 20, FULL_OUT = 16384, PER_TURN = 131072 };
static const int WEIGHT[8] = { 0, 0, 0, 0, 0, 4, 4, 1 };   /* a page and a film share evenly, a file gets a ninth of the way but never nothing */

static int things(int ch) { return ch == LINE_CLIP || ch == LINE_ASK || ch == LINE_FILE; }
static uint32_t credit(int ch) { return ch == LINE_FILM ? LINE_FILM_CREDIT : LINE_CREDIT; }

static int quiet(int fd) { /* never waits, never ends us with a signal, never passed on to a program we start */
    int one = 1;
#ifdef SO_NOSIGPIPE
    setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &one, sizeof one);
#endif
    (void)one;
    return fcntl(fd, F_SETFL, fcntl(fd, F_GETFL) | O_NONBLOCK) | fcntl(fd, F_SETFD, FD_CLOEXEC);
}
static uint8_t *room(line_span *s, uint8_t *b, int size, int n) { /* n free bytes at the end, or 0 */
    if (s->a == s->b) s->a = s->b = 0;
    if (s->b + n > size && s->a) memmove(b, b + s->a, (size_t)(s->b - s->a)), s->b -= s->a, s->a = 0;
    return s->b + n > size ? 0 : b + s->b;
}
static int flush(int fd, line_span *s, const uint8_t *b) { /* -1: broken */
    while (s->a < s->b) {
        ssize_t n = send(fd, b + s->a, (size_t)(s->b - s->a), MSG_NOSIGNAL);
        if (n > 0) { s->a += (int)n; continue; }
        if (n < 0 && errno == EINTR) continue;
        return n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK || errno == ENOBUFS) ? 0 : -1;
    }
    return 0;
}
static void tell(line *l, int what) { line_event e = { .what = what, .name = "", .path = "" }; if (l->r.event) l->r.event(l->r.me, &e); }

/* ---- the keeper ---- */
static int keeper_start(line *l) {
    int s[2];
    if (socketpair(AF_UNIX, SOCK_STREAM, 0, s)) return -1;
    pid_t p = fork();
    if (p == 0) {
        setpriority(PRIO_PROCESS, 0, 0);
        if (fork()) _exit(0);          /* twice: it belongs to init, so nobody in Ink has to wait for its end */
        int top = (int)sysconf(_SC_OPEN_MAX);
        if (top < 0 || top > 1024) top = 1024;
        for (int fd = 3; fd < top; fd++) if (fd != s[1]) close(fd);  /* above all the screen and the fingers: they must be free when Ink dies */
        keeper_run(s[1], l->state, l->files);
    }
    close(s[1]);
    if (p < 0) { close(s[0]); return -1; }
    while (waitpid(p, 0, 0) < 0 && errno == EINTR) {}
    quiet(s[0]);
    l->keeper = s[0]; l->to = l->from = (line_span){ 0, 0 };
    return 0;
}
static uint8_t *to_keeper(line *l, int op, int ch, int type, int n) { /* where its n bytes go; 0: full */
    uint8_t *p = l->keeper < 0 ? 0 : room(&l->to, l->tob, sizeof l->tob, 8 + n);
    if (!p) return 0;
    put32(p, (uint32_t)n); p[4] = (uint8_t)op; p[5] = (uint8_t)ch; p[6] = (uint8_t)type; p[7] = (uint8_t)l->epoch;
    l->to.b += 8 + n;
    return p + 8;
}
static void hang_up(line *l) {
    line_conn *c = &l->c;
    if (c->fd < 0) return;
    close(c->fd); c->fd = -1; l->up_due = 0;
    for (int i = 0; i < 8; i++) l->ring[i] = (line_span){ 0, 0 };
    to_keeper(l, KEEP_DOWN, 0, 0, 0);
}
static void keeper_gone(line *l, double now) {
    close(l->keeper); l->keeper = -1; l->keeper_again = now + 1000;
    hang_up(l);                                                  /* what was half on its way begins again with the new one */
}
static void from_keeper(line *l, const uint8_t *m, int n) {
    int op = m[4], ch = m[5];
    if (op == KEEP_EVENT) {
        const char *name = (const char *)m + 8 + 24;             /* the keeper ends both texts with a 0 */
        line_event e = { m[6], ch, m[7], get64(m + 8), (double)get64(m + 16), (double)get64(m + 24), name, name + strlen(name) + 1 };
        if (l->r.event) l->r.event(l->r.me, &e);
    } else if (m[7] != (uint8_t)l->epoch || l->c.fd < 0) return; /* from the connection before */
    else if (op == KEEP_TOOK) line_took(l, ch, (int)get32(m + 8) - HEAD);
    else if (op == KEEP_FRAME) {
        uint8_t *p = room(&l->ring[ch], l->ringb[ch], LINE_RING, HEAD + n);
        if (!p) return;                                          /* cannot be: it never sends more than KEEP_ROOM_FULL */
        put16(p, (unsigned)n); p[2] = (uint8_t)ch; p[3] = m[6]; memcpy(p + HEAD, m + 8, (size_t)n);
        l->ring[ch].b += HEAD + n;
    }
}
static void keeper_turn(line *l, double now) {
    if (l->up_due && to_keeper(l, KEEP_UP, 0, 0, 0)) l->up_due = 0;
    if (l->keeper < 0) { if (now >= l->keeper_again && keeper_start(l)) l->keeper_again = now + 1000; return; }
    if (flush(l->keeper, &l->to, l->tob)) { keeper_gone(l, now); return; }
    for (int all = 0; all < PER_TURN;) {
        if (!room(&l->from, l->fromb, sizeof l->fromb, 8192)) break;
        ssize_t n = recv(l->keeper, l->fromb + l->from.b, sizeof l->fromb - (size_t)l->from.b, 0);
        if (n == 0 || (n < 0 && errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR)) { keeper_gone(l, now); return; }
        if (n < 0) break;
        l->from.b += (int)n; all += (int)n;
        while (l->from.b - l->from.a >= 8) {
            uint8_t *m = l->fromb + l->from.a; int len = (int)get32(m);
            if (l->from.b - l->from.a < 8 + len) break;
            from_keeper(l, m, len); l->from.a += 8 + len;
        }
    }
}

/* ---- frames out ---- */
static uint8_t *frame(line_conn *c, int ch, int type, int n) {
    uint8_t *p = room(&c->out, c->outb, sizeof c->outb, HEAD + n);
    if (!p) return 0;
    put16(p, (unsigned)n); p[2] = (uint8_t)ch; p[3] = (uint8_t)type;
    c->out.b += HEAD + n; c->out_all += (uint64_t)(HEAD + n);
    return p + HEAD;
}
static int may_go(const line *l, int ch, int *size) {
    const line_span *s = &l->ring[ch];
    if (s->a == s->b) return 0;
    *size = HEAD + (int)get16(l->ringb[ch] + s->a);
    return l->c.sent[ch] + (uint64_t)*size <= l->c.limit[ch];
}
static int fill(line *l, double now) { /* how many bytes it put in */
    line_conn *c = &l->c;
    uint8_t *p;
    uint64_t was = c->out_all;
    if (c->in_other != c->in_told && (p = frame(c, 0, SEEN, 8))) put64(p, c->in_all), c->in_told = c->in_other;
    int asks = 0;                                                /* something the other side answers with SEEN */
    if (c->ping && (p = frame(c, 0, PING, 4))) put32(p, 0), c->ping = 0, asks = 1;
    for (int ch = 1; ch < LINE_CHANNELS; ch++)
        if (c->taken[ch] + credit(ch) >= c->told[ch] + credit(ch) / 4 && (p = frame(c, 0, GIVE, 9)))
            p[0] = (uint8_t)ch, c->told[ch] = c->taken[ch] + credit(ch), put64(p + 1, c->told[ch]), asks = 1;
    if (c->rest_told != l->rest + 1 && (p = frame(c, 0, CALM, 1))) p[0] = (uint8_t)l->rest, c->rest_told = l->rest + 1;
    int size = 0;
    int clean = 0;
    if (c->limited && !c->probe && now - c->probed > 10000) c->probe = 1;
    while (c->out.b - c->out.a < FULL_OUT) {
        int best = -1;
        for (int ch = 1; ch < 8; ch++) {
            if (!may_go(l, ch, &size)) continue;
            uint64_t way = c->out_all - c->seen;
            if (ch >= LINE_CLIP && (c->probe ? c->probe == 2 || way > 256 : way + (uint64_t)size > c->window)) { c->limited = 1; continue; }
            if (ch < LINE_PAGE) { best = ch; break; }
            if (l->vt[ch] < l->vt_now) l->vt[ch] = l->vt_now;    /* who was silent saves nothing up */
            if (best < 0 || l->vt[ch] < l->vt[best]) best = ch;
        }
        if (best < 0) break;
        may_go(l, best, &size);
        if (c->probe == 1 && best >= LINE_CLIP) c->probe = 2, clean = 1;
        if (!(p = room(&c->out, c->outb, sizeof c->outb, size))) break;
        memcpy(p, l->ringb[best] + l->ring[best].a, (size_t)size);
        l->ring[best].a += size; c->out.b += size; c->out_all += (uint64_t)size; c->sent[best] += (uint64_t)size;
        if (best >= LINE_PAGE) l->vt_now = l->vt[best], l->vt[best] += (uint64_t)(size * 4 / WEIGHT[best]);
        if (things(best) && !(p[3] & 127 & ~15) && (p = to_keeper(l, KEEP_ROOM, best, 0, 4))) put32(p, (uint32_t)size);
        asks = 1;
    }
    if (asks && c->mark_n < 64) {
        int k = (c->mark_a + c->mark_n++) % 64;
        c->mark[k].all = c->out_all; c->mark[k].at = now; c->mark[k].clean = clean;
    }
    return (int)(c->out_all - was);
}
/* How much may be under way: as much as keeps the way full, and no more than 4 to 10 ms of waiting on top, because a key pressed now waits behind it.
 * `base` is the time without waiting. Every 10 s of steady sending the way is let empty once and measured anew with one frame: it may have become
 * longer, and without this a standing queue would count as normal. */
static void seen(line_conn *c, uint64_t all, double now) {
    double r = -1; int clean = 0;
    if (all > c->out_all || all < c->seen) return;
    c->seen = all;
    while (c->mark_n && c->mark[c->mark_a].all <= all) {
        r = now - c->mark[c->mark_a].at; clean |= c->mark[c->mark_a].clean;
        c->mark_a = (c->mark_a + 1) % 64; c->mark_n--;
    }
    if (r < 0) return;
    if (c->base < 0 || r < c->base || clean) c->base = r;
    if (clean) c->probe = 0, c->probed = now;
    c->last[0] = c->last[1]; c->last[1] = c->last[2]; c->last[2] = r;
    for (int i = 0; i < 2; i++) if (c->last[i] < r) r = c->last[i];   /* one late answer is the radio, three are a queue */
    if (r - c->base > 10) {
        if (now - c->cut < r) return;
        c->window = (uint64_t)((double)c->window * (c->base + 6) / r); c->cut = now; c->calm = 1;
        if (c->window < FLOOR) c->window = FLOOR;
    } else if (r - c->base < 4 && c->limited && now - c->grew >= c->base) {
        c->window += c->calm && c->window < 32768 ? 2048 : c->window / (c->calm ? 16 : 4);   /* fast until the way was full once, then carefully */
        c->grew = now; c->limited = 0;
        if (c->window > TOP) c->window = TOP;
    }
}

/* ---- frames in ---- */
static int take(line *l, int ch, int type, const uint8_t *d, int n, double now) { /* 0: the other side broke the rules */
    line_conn *c = &l->c;
    int more = type & MORE; type &= 127;
    if (ch == LINE_CONTROL) {
        if (type == SEEN && n >= 8) seen(c, get64(d), now);
        else if (type == GIVE && n >= 9 && d[0] < LINE_CHANNELS) { if (get64(d + 1) > c->limit[d[0]]) c->limit[d[0]] = get64(d + 1); }
        else if (type == PING && n >= 4) { if (get32(d)) c->beat = get32(d) < 60000 ? get32(d) : 60000; }
        return 1;
    }
    if (ch >= LINE_CHANNELS) return 1;
    c->mid[ch] = more;
    if (things(ch) && type < 16) {
        uint8_t *p = to_keeper(l, KEEP_FRAME, ch, type, n);
        if (!p) return 0;
        memcpy(p, d, (size_t)n);
        return 1;
    }
    if (ch >= 8 || !l->r.got || l->r.got(l->r.me, ch, type, d, n, !!more)) line_took(l, ch, n);
    return 1;
}
static int hear(line *l, double now) { /* 0: hang up */
    line_conn *c = &l->c;
    for (int all = 0; all < PER_TURN;) {
        room(&c->in, c->inb, sizeof c->inb, 8192);
        ssize_t n = recv(c->fd, c->inb + c->in.b, sizeof c->inb - (size_t)c->in.b, 0);
        if (n == 0) return 0;
        if (n < 0) return errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR;
        c->in.b += (int)n; all += (int)n; c->heard = l->heard = now;
        for (;;) {
            int have = c->in.b - c->in.a;
            if (c->skip) {                                       /* a frame longer than any we know: let it pass without keeping it */
                int s = have < c->skip ? have : c->skip;
                c->in.a += s; c->skip -= s; c->in_all += (uint64_t)s; c->in_other += (uint64_t)s;
                if (c->skip_ch > 0) c->taken[c->skip_ch] += (uint64_t)s;
                if (c->skip || !s) break;
                continue;
            }
            if (have < HEAD) break;
            uint8_t *m = c->inb + c->in.a; int len = (int)get16(m), ch = m[2], type = m[3];
            if (len > LINE_CHUNK + 64) {
                c->skip = len; c->skip_ch = ch < LINE_CHANNELS ? ch : 0;
                c->in.a += HEAD; c->in_all += HEAD; c->in_other += HEAD;
                if (c->skip_ch) c->taken[ch] += HEAD;
                continue;
            }
            if (have < HEAD + len) break;
            c->in.a += HEAD + len; c->in_all += (uint64_t)(HEAD + len);
            if (ch || type != SEEN) c->in_other += (uint64_t)(HEAD + len);   /* a SEEN is not answered, or two idle ends would talk for ever */
            if (!take(l, ch, type, m + HEAD, len, now) || c->fd < 0) return 0;
        }
    }
    return 1;
}

/* ---- who comes in ---- */
static int hello(const line *l, uint8_t *m) {
    memset(m, 0, HEAD + HELLO_MIN);
    put16(m, HELLO_MIN); m[3] = HELLO;
    uint8_t *p = m + HEAD;
    memcpy(p, "CHLK", 4); put16(p + 4, LINE_VERSION); put16(p + 6, LINE_OLDEST);
    for (int i = 0; i < LINE_CHANNELS; i++) put32(p + 20 + 4 * i, credit(i));
    struct ifreq q; memset(&q, 0, sizeof q); strcpy(q.ifr_name, "wlan0");   /* the router changes it: the computer keeps the last one it was told */
    if (!ioctl(l->listen, SIOCGIFADDR, &q)) memcpy(p + 84, &((struct sockaddr_in *)(void *)&q.ifr_addr)->sin_addr, 4);
    return HEAD + HELLO_MIN;
}
static double silent_from(const line_conn *c) { /* when we stop believing that somebody is there */
    return c->asked > c->heard ? c->asked + 3000 : c->heard + (c->beat * 2.5 > 5000 ? c->beat * 2.5 : 5000);
}
static void no_more_waiting(line *l) { if (l->wait_fd >= 0) close(l->wait_fd); l->wait_fd = -1; }
static void visitor(line *l, double now) {
    uint8_t m[512]; int no = 0;
    ssize_t n = recv(l->wait_fd, m, sizeof m, MSG_PEEK);
    if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR)) return;
    if (n <= 0) { no_more_waiting(l); return; }
    int len = n >= HEAD ? (int)get16(m) : 0;
    if (n < HEAD || (n < HEAD + len && n < (int)sizeof m)) return;           /* the rest is still coming */
    const uint8_t *p = m + HEAD;
    if (len < HELLO_MIN || len > (int)sizeof m - HEAD || m[2] || m[3] != HELLO || memcmp(p, "CHLK", 4)) { no_more_waiting(l); return; }
    (void)!recv(l->wait_fd, m, (size_t)(HEAD + len), 0);
    uint64_t who = get64(p + 8);
    if (get16(p + 4) < LINE_OLDEST || get16(p + 6) > LINE_VERSION) no = OLD;
    else if (l->c.fd >= 0 && who != l->computer && !(get32(p + 16) & 1) && now < silent_from(&l->c)) no = TAKEN;
    uint8_t a[HEAD + HELLO_MIN];
    if (no) {
        put16(a, 2); a[2] = 0; a[3] = REFUSE; put16(a + HEAD, (unsigned)no);
        (void)!send(l->wait_fd, a, HEAD + 2, MSG_NOSIGNAL);
        no_more_waiting(l);
        if (no == OLD) tell(l, LINE_OTHER);
        return;
    }
    hang_up(l);                                                  /* the same computer over a better way, or after a break we have not noticed yet */
    line_conn *c = &l->c;
    memset(c, 0, offsetof(line_conn, inb));
    c->fd = l->wait_fd; l->wait_fd = -1;
    c->beat = 2000; c->base = -1; c->window = 4 * FLOOR; c->grew = c->cut = -1e9; c->heard = l->heard = c->probed = now;
    c->last[0] = c->last[1] = c->last[2] = 1e9;
    for (int i = 0; i < LINE_CHANNELS; i++) c->limit[i] = get32(p + 20 + 4 * i), c->told[i] = credit(i);
    l->computer = who; l->epoch = (l->epoch + 1) & 255;
    memset(l->vt, 0, sizeof l->vt); l->vt_now = 0;
    int k = hello(l, a);
    memcpy(c->outb, a, (size_t)k); c->out.b = k;                 /* neither HELLO is counted in out_all and in_all */
    l->up_due = 1;
    tell(l, LINE_JOIN);
    if (!l->here) l->here = 1, tell(l, LINE_HERE);
}

/* ---- for Ink ---- */
int line_open(line *l, const line_rules *r, double now) {
    memset(l, 0, sizeof *l);
    l->r = *r; l->listen = l->keeper = l->c.fd = l->wait_fd = -1; l->heard = now; l->linked = -1e9;
    snprintf(l->state, sizeof l->state, "%s", r->state); snprintf(l->files, sizeof l->files, "%s", r->files);
    if (keeper_start(l)) return -1;
    struct sockaddr_in a; memset(&a, 0, sizeof a);
    a.sin_family = AF_INET; a.sin_port = htons((uint16_t)(r->port ? r->port : LINE_PORT)); a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    int one = 1;
    l->listen = socket(AF_INET, SOCK_STREAM, 0);
    if (l->listen < 0) { line_close(l); return -1; }
    setsockopt(l->listen, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
    quiet(l->listen);
    if (bind(l->listen, (struct sockaddr *)&a, sizeof a) || listen(l->listen, 4)) { line_close(l); return -1; }
    return 0;
}
/* What was put on its way a moment ago still reaches the disk: the keeper takes it all, then it ends. */
static void keeper_ends(line *l) {
    enum { MOST = 1000 };
    struct timeval t = { 0, 100000 };
    setsockopt(l->keeper, SOL_SOCKET, SO_SNDTIMEO, &t, sizeof t), setsockopt(l->keeper, SOL_SOCKET, SO_RCVTIMEO, &t, sizeof t);
    fcntl(l->keeper, F_SETFL, fcntl(l->keeper, F_GETFL) & ~O_NONBLOCK);
    struct timeval now, first; gettimeofday(&first, 0);
    for (int told = 0; ; ) {
        gettimeofday(&now, 0);
        if ((now.tv_sec - first.tv_sec) * 1000 + (now.tv_usec - first.tv_usec) / 1000 > MOST) return;
        if (!told && flush(l->keeper, &l->to, l->tob)) return;
        if (!told && l->to.a == l->to.b) told = 1, shutdown(l->keeper, SHUT_WR);
        ssize_t n = recv(l->keeper, l->fromb, sizeof l->fromb, 0);
        if (n == 0 || (n < 0 && errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR)) return;
    }
}
void line_close(line *l) {
    if (l->keeper >= 0) keeper_ends(l);
    int *f[4] = { &l->listen, &l->keeper, &l->c.fd, &l->wait_fd };
    for (int i = 0; i < 4; i++) if (*f[i] >= 0) close(*f[i]), *f[i] = -1;
}
int line_fds(const line *l, struct pollfd p[4]) {
    int n = 0;
    p[n++] = (struct pollfd){ l->listen, POLLIN, 0 };
    if (l->keeper >= 0) p[n++] = (struct pollfd){ l->keeper, (short)(POLLIN | (l->to.a < l->to.b ? POLLOUT : 0)), 0 };
    if (l->wait_fd >= 0) p[n++] = (struct pollfd){ l->wait_fd, POLLIN, 0 };
    if (l->c.fd >= 0) p[n++] = (struct pollfd){ l->c.fd, (short)(POLLIN | (l->c.out.a < l->c.out.b ? POLLOUT : 0)), 0 };
    return n;
}
void line_turn(line *l, double now) {
    line_conn *c = &l->c;
    int fd = accept(l->listen, 0, 0);
    if (fd >= 0) {
        int one = 1;
        no_more_waiting(l);
        quiet(fd); setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
        l->wait_fd = fd; l->wait_since = now;
    }
    keeper_turn(l, now);
    if (l->wait_fd >= 0) visitor(l, now);
    if (l->wait_fd >= 0 && now - l->wait_since > 5000) no_more_waiting(l);
    if (c->fd >= 0 && !hear(l, now)) hang_up(l);
    if (c->fd >= 0 && now > silent_from(c) + 7000) hang_up(l);       /* a weak Wi-Fi was silent for 8 s and came back */
    if (c->fd >= 0) {
for (int i = 0; i < 8 && c->fd >= 0 && fill(l, now); i++) {
            if (flush(c->fd, &c->out, c->outb)) hang_up(l);
            else if (c->out.a < c->out.b) break;
        }
        if (c->fd >= 0 && flush(c->fd, &c->out, c->outb)) hang_up(l);
    }
    if (l->up_due && to_keeper(l, KEEP_UP, 0, 0, 0)) l->up_due = 0;
    int here = l->computer && now <= (c->fd >= 0 ? silent_from(c) : l->heard + 5000);
    if (here != l->here) {
        l->here = here;
        if (!here) unlink(l->r.link ? l->r.link : "/run/own/mac-link"); /* who only looks at the file knows it at once, too */
        tell(l, here ? LINE_HERE : LINE_AWAY);
    }
    if (l->here && now - l->linked >= LINK_MS) { /* RAM only, so it does not wait for a disk */
        int fd = open(l->r.link ? l->r.link : "/run/own/mac-link", O_WRONLY | O_CREAT | O_CLOEXEC, 0644);
        l->linked = now;
        if (fd >= 0) futimens(fd, 0), close(fd);
    }
    if (l->keeper >= 0 && flush(l->keeper, &l->to, l->tob)) keeper_gone(l, now);
}
double line_next(const line *l) {
    double t = 1e18, p = l->c.fd >= 0 ? silent_from(&l->c) : l->heard + 5000;
#define SOONER(x) do { double y = (x); if (y < t) t = y; } while (0)
    if (l->here) { SOONER(p + 1); SOONER(l->linked + LINK_MS); }
    if (l->c.fd >= 0) SOONER(p + 7001);
    if (l->wait_fd >= 0) SOONER(l->wait_since + 5001);
    if (l->keeper < 0) SOONER(l->keeper_again);
    return t;
}
int line_say(line *l, int ch, int type, const void *data, int n) {
    if (l->c.fd < 0 || ch < 1 || ch >= 8 || (things(ch) && type < 16) || type > 127 || n < 0) return 0;
    int frames = n ? (n + LINE_CHUNK - 1) / LINE_CHUNK : 1, need = n + frames * HEAD, keep = things(ch) ? KEEP_ROOM_FULL + 1024 : 0;   /* 1024: the keeper's short answers always fit */
    if (need > LINE_RING - keep || l->ring[ch].b - l->ring[ch].a + need > LINE_RING - keep) return 0;
    uint8_t *p = room(&l->ring[ch], l->ringb[ch], LINE_RING, need);
    if (!p) return 0;
    for (int at = 0; frames--; at += LINE_CHUNK) {
        int k = n - at < LINE_CHUNK ? n - at : LINE_CHUNK;
        put16(p, (unsigned)k); p[2] = (uint8_t)ch; p[3] = (uint8_t)(type | (frames ? MORE : 0));
        if (k) memcpy(p + HEAD, (const uint8_t *)data + at, (size_t)k);
        p += HEAD + k;
    }
    l->ring[ch].b += need;
    return 1;
}
void line_took(line *l, int ch, int n) { if (l->c.fd >= 0 && ch > 0 && ch < LINE_CHANNELS) l->c.taken[ch] += (uint64_t)(n + HEAD); }
uint64_t line_put(line *l, int ch, const char *name, const void *data, int n, const char *path) {
    if (!things(ch) || n < 0 || n > LINE_SMALL || l->to.b - l->to.a > 4096) return 0;   /* the rest of the way to the keeper belongs to what comes in */
    struct timeval t; gettimeofday(&t, 0);
    unsigned salt = 0;
    int fd = open("/dev/urandom", O_RDONLY | O_CLOEXEC);
    if (fd < 0 || read(fd, &salt, sizeof salt) != sizeof salt) { if (fd >= 0) close(fd); return 0; }
    close(fd);
    uint64_t id = ((uint64_t)t.tv_sec * 1000 + (uint64_t)t.tv_usec / 1000) << 20 | (salt & 0xfffff);   /* in the order they were made */
    if (!name) name = "";
    if (!path) path = "";
    size_t a = strlen(name) + 1, b = strlen(path) + 1;
    if (a > LINE_NAME || b > LINE_PATH || strchr(name, '\n') || strchr(path, '\n')) return 0;
    uint8_t *p = to_keeper(l, KEEP_PUT, ch, 0, (int)(8 + a + b) + n);
    if (!p) return 0;
    put64(p, id); memcpy(p + 8, name, a); memcpy(p + 8 + a, path, b);
    if (n) memcpy(p + 8 + a + b, data, (size_t)n);
    return id;
}
void line_rest(line *l, int on) { l->rest = on != 0; }
void line_ping(line *l, double now) { if (l->c.fd >= 0 && l->c.asked <= l->c.heard) l->c.ping = 1, l->c.asked = now; }
int line_part(uint8_t *to, int size, const char *name, const void *data, int n) {
    int h = data ? snprintf((char *)to, (size_t)size, "%s %d\n", name, n) : snprintf((char *)to, (size_t)size, "%s *\n", name);
    if (h >= size || (data && h + n > size)) return -1;
    if (data && n) memcpy(to + h, data, (size_t)n);
    return data ? h + n : h;
}
