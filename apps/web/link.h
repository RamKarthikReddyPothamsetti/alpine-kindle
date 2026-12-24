/* link.h: Web's connection to the Mac (companion/SPEC.md section 2): a TCP connection to 127.0.0.1:18080, which the Mac's ssh
 * carries to it. Nothing here waits and nothing here draws; web.c polls link_fd and gives every line its meaning.
 *
 * This is the one place where data from outside comes in. Every length is checked before it is used, and whatever breaks the
 * contract ends the connection: a line over 4096 bytes, bytes that are no UTF-8, a frame outside the view or of a wrong size.
 *
 * The caller: link_open(); when poll says link_fd is ready: link_opened() while LINK_CONNECTING, else link_read() and then
 * link_next() until it returns LINK_NOTHING. link_read() may be called again only then. link_flush() when it can write. */
#ifndef LINK_H
#define LINK_H
#include <arpa/inet.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <stdarg.h>
#include <sys/socket.h>

enum { LINK_OFF, LINK_CONNECTING, LINK_HELLO, LINK_ON }; /* HELLO: our first line is out, "ok" has not come yet */
static int link_fd = -1, link_st;
static int link_broken; /* it ended or broke the contract: the caller closes it */
static int link_ahead_on = 1; /* we say `ahead 2`: the Mac may send `place` and rows for later */
static int link_ahead;        /* an `ahead V P` line has come: the next thing must be its frame 0 (and a frame 0 must follow such a line) */

enum { LINK_LINE = 4096 };                 /* the longest line, with its \n */
static unsigned char link_in[32768];       /* what the last read brought; bytes link_at..link_n are not used yet */
static int link_at, link_n;
static char link_line[LINK_LINE];          /* the line so far; after LINK_A_LINE the whole line, with a 0 for its \n */
static int link_line_n;
static char link_out[16384];               /* written, but not taken by the socket yet */
static int link_out_n;

static int link_w, link_h;       /* the view, as told to the Mac */
static unsigned char *link_dots; /* the frame that comes in: one bit a dot, w / 8 bytes a row. It is whole after LINK_A_FRAME */
static struct { int n, x, y, w, h, pb, left, size, got, copy, rep; } link_pic; /* left: bytes still to come; size, got: of link_dots;
                                                                         * copy, rep: what is left of the present PackBits run */

static int link_view(int w, int h) { return (link_dots = malloc((size_t)w / 8 * h)) ? link_w = w, link_h = h, 0 : -1; }

static void link_close(void) {
    if (link_fd >= 0) close(link_fd);
    memset(link_out, 0, sizeof link_out); /* it may hold typed text */
    link_fd = -1, link_st = LINK_OFF, link_broken = 0, link_at = link_n = link_line_n = link_out_n = 0, link_pic.left = 0;
}
static void link_flush(void) {
    while (link_fd >= 0 && link_out_n && !link_broken) {
        ssize_t n = write(link_fd, link_out, link_out_n);
        if (n < 0 && errno == EINTR) continue;
        if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) return; /* poll says when there is room again */
        if (n <= 0) n = link_out_n; /* the other end is gone. link_read finds out, after what it said last */
        memmove(link_out, link_out + n, link_out_n - n);
        memset(link_out + link_out_n - n, 0, n);
        link_out_n -= n;
    }
}
/* Sends a line, with its \n. A Mac that has not read 16 KB of them is gone. */
__attribute__((format(printf, 1, 2))) static void link_send(const char *fmt, ...) {
    va_list ap;
    if (link_fd < 0 || link_broken) return;
    va_start(ap, fmt);
    int room = sizeof link_out - link_out_n, n = vsnprintf(link_out + link_out_n, room, fmt, ap);
    va_end(ap);
    if (n < 0 || n >= room) { link_broken = 1; return; }
    link_out_n += n;
    link_flush();
}

#ifdef SH_STANDIN
/* Where a test may not listen on a port (a locked Mac): SIM_WEB_FD is a socket the test has given us. One end of a new pair goes over it, that is
 * our connect(); the test's accept() takes it (apps/tests/test_web_lock.py). Only in the stand-in. 0: not asked for, -1: refused. */
static int link_pair(void) {
    const char *e = getenv("SIM_WEB_FD");
    int two[2];
    if (!e) return 0;
    if (socketpair(AF_UNIX, SOCK_STREAM, 0, two)) return -1;
    union { struct cmsghdr h; char room[CMSG_SPACE(sizeof(int))]; } c;
    char one = 'c';
    struct iovec v = {&one, 1};
    struct msghdr m = {.msg_iov = &v, .msg_iovlen = 1, .msg_control = c.room, .msg_controllen = sizeof c.room};
    memset(&c, 0, sizeof c);
    c.h.cmsg_level = SOL_SOCKET, c.h.cmsg_type = SCM_RIGHTS, c.h.cmsg_len = CMSG_LEN(sizeof(int));
    memcpy(CMSG_DATA(&c.h), &two[1], sizeof(int));
    int bad = sendmsg(atoi(e), &m, 0) != 1;
    close(two[1]);
    if (bad) { close(two[0]); return -1; }
    fcntl(two[0], F_SETFL, O_NONBLOCK), fcntl(two[0], F_SETFD, FD_CLOEXEC);
    return link_fd = two[0], link_st = LINK_CONNECTING, 1;
}
#endif

/* Starts a connection. LINK_OFF afterwards: refused at once. */
static void link_open(void) {
    const char *port = getenv("INK_WEB_PORT"); /* for the tests on the Mac */
    struct sockaddr_in a = {.sin_family = AF_INET, .sin_port = htons(port && atoi(port) > 0 ? atoi(port) : 18080), .sin_addr.s_addr = htonl(INADDR_LOOPBACK)};
    int one = 1;
    link_close();
#ifdef SH_STANDIN
    if (link_pair()) return;
#endif
    link_fd = socket(AF_INET, SOCK_STREAM, 0);
    if (link_fd < 0 || fcntl(link_fd, F_SETFL, O_NONBLOCK) < 0) { link_close(); return; }
    fcntl(link_fd, F_SETFD, FD_CLOEXEC);
    setsockopt(link_fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one); /* a touch goes out at once, also while an earlier line is under way */
    link_st = LINK_CONNECTING;
    if (connect(link_fd, (struct sockaddr *)&a, sizeof a) && errno != EINPROGRESS && errno != EINTR) link_close();
}
/* poll has news of the connection that is being made: says hello, or closes it. */
static void link_opened(void) {
    int err = 0;
    socklen_t n = sizeof err;
    if (getsockopt(link_fd, SOL_SOCKET, SO_ERROR, &err, &n) || err) { link_close(); return; }
    link_st = LINK_HELLO;
    link_ahead = 0;
    link_send("alpine 1 web %d %d\n", link_w, link_h);
    if (link_ahead_on) link_send("ahead 2\n");
    link_send("live 1\n");
}

/* Reads once. Returns whether anything came. */
static int link_read(void) {
    ssize_t n = read(link_fd, link_in, sizeof link_in);
    link_at = 0, link_n = n > 0 ? n : 0;
    if (n == 0 || (n < 0 && errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR)) link_broken = 1;
    return n > 0;
}

/* Only whole, shortest-form characters up to U+10FFFF, no surrogates. */
static int link_utf8(const unsigned char *s, int n) {
    for (int i = 0; i < n;) {
        int c = s[i++], more = c < 0x80 ? 0 : c >= 0xC2 && c < 0xE0 ? 1 : c >= 0xE0 && c < 0xF0 ? 2 : c >= 0xF0 && c < 0xF5 ? 3 : -1;
        if (more < 0 || more > n - i) return 0;
        if (more > 1 && ((c == 0xE0 && s[i] < 0xA0) || (c == 0xED && s[i] > 0x9F) || (c == 0xF0 && s[i] < 0x90) || (c == 0xF4 && s[i] > 0x8F))) return 0;
        while (more--) if ((s[i++] & 0xC0) != 0x80) return 0;
    }
    return 1;
}
/* A whole number of at most 9 digits, up to the next space or the line's end; -1 if it is anything else. */
static int link_num(const char **s) {
    int v = 0, n = 0;
    for (; **s >= '0' && **s <= '9' && n < 10; ++*s, n++) v = n < 9 ? v * 10 + **s - '0' : v;
    if (n < 1 || n > 9 || (**s && **s != ' ')) return -1;
    if (**s) ++*s;
    return v;
}
/* The rest of "frame N X Y W H CODE BYTES". -1: it breaks the contract. */
static int link_frame(const char *s) {
    int v[5], pb;
    for (int i = 0; i < 5; i++) if ((v[i] = link_num(&s)) < 0) return -1;
    if (!strncmp(s, "raw ", 4)) pb = 0, s += 4;
    else if (!strncmp(s, "pb ", 3)) pb = 1, s += 3;
    else return -1;
    int bytes = link_num(&s), x = v[1], y = v[2], w = v[3], h = v[4];
    if (v[0] ? link_ahead : !link_ahead || x || y || w != link_w) return -1; /* frame 0 holds rows for later: only after `ahead V P`, as wide as the view, y = 0 */
    if (bytes < 1 || *s || x % 8 || w % 8 || w < 1 || h < 1 || w > link_w || x > link_w - w || h > link_h || y > link_h - h) return -1;
    int size = w / 8 * h;
    if (pb ? bytes > 2 * size + 1024 : bytes != size) return -1; /* PackBits at its worst doubles the data; a few bytes 128 may be in it */
    link_pic.n = v[0], link_pic.x = x, link_pic.y = y, link_pic.w = w, link_pic.h = h, link_pic.pb = pb, link_pic.left = bytes;
    link_pic.size = size, link_pic.got = link_pic.copy = link_pic.rep = 0;
    link_ahead = 0;
    return 0;
}
/* The next k bytes of the frame. -1: they give more than the frame holds. */
static int link_data(const unsigned char *p, int k) {
    link_pic.left -= k;
    if (!link_pic.pb) link_pic.copy = k; /* raw: one long run of literal bytes; its length was checked */
    while (k > 0) {
        int run = link_pic.copy ? link_pic.copy : link_pic.rep;
        if (!run) {
            int c = *p++;
            k--;
            if (c < 128) link_pic.copy = c + 1;
            else if (c > 128) link_pic.rep = 257 - c;
            continue;
        }
        if (link_pic.copy && run > k) run = k;
        if (run > link_pic.size - link_pic.got) return -1;
        if (link_pic.copy) memcpy(link_dots + link_pic.got, p, run), p += run, k -= run, link_pic.copy -= run;
        else memset(link_dots + link_pic.got, *p++, run), k--, link_pic.rep = 0;
        link_pic.got += run;
    }
    return 0;
}

enum { LINK_NOTHING, LINK_A_LINE, LINK_A_FRAME }; /* nothing: all that was read is used up, or link_broken is set */
static int link_bad(void) { link_broken = 1; return LINK_NOTHING; }
static int link_next(void) {
    while (link_at < link_n && !link_broken) {
        unsigned char *p = link_in + link_at;
        int k = link_n - link_at;
        if (link_pic.left) {
            if (k > link_pic.left) k = link_pic.left;
            link_at += k;
            if (link_data(p, k)) return link_bad();
            if (link_pic.left) continue;
            return link_pic.got == link_pic.size && !link_pic.copy && !link_pic.rep ? LINK_A_FRAME : link_bad();
        }
        unsigned char *end = memchr(p, '\n', k);
        if (end) k = end - p + 1;
        if (link_line_n + k > LINK_LINE || (!end && link_line_n + k == LINK_LINE)) return link_bad();
        memcpy(link_line + link_line_n, p, k), link_line_n += k, link_at += k;
        if (!end) continue;
        int n = link_line_n - 1;
        link_line_n = 0;
        if (!link_utf8((unsigned char *)link_line, n)) return link_bad();
        for (int i = 0; i < n; i++) if ((unsigned char)link_line[i] < 32 || link_line[i] == 127) link_line[i] = ' '; /* a text never holds control characters */
        link_line[n] = 0;
        if (strncmp(link_line, "frame", 5) || (link_line[5] && link_line[5] != ' ')) return link_ahead ? link_bad() : LINK_A_LINE;
        if (link_st != LINK_ON || !link_line[5] || link_frame(link_line + 6)) return link_bad();
    }
    return LINK_NOTHING;
}
#endif
