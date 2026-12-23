#include "link.h"
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

void link_close(web_link *l) {
    if (l->fd >= 0 && l->state) close(l->fd);
    memset(l->out, 0, sizeof l->out); /* it may hold something he typed */
    l->fd = -1, l->state = LINK_OFF, l->broken = l->rows_come = l->at = l->n = l->line_n = l->out_n = l->pic.left = 0;
}
void link_flush(web_link *l) {
    while (l->state && l->out_n && !l->broken) {
        ssize_t n = write(l->fd, l->out, (size_t)l->out_n);
        if (n < 0 && errno == EINTR) continue;
        if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) return;
        if (n <= 0) n = l->out_n; /* the other end has gone: link_read() finds out, after what it said last */
        memmove(l->out, l->out + n, (size_t)(l->out_n - n)), memset(l->out + l->out_n - n, 0, (size_t)n), l->out_n -= (int)n;
    }
}
void link_send(web_link *l, const char *fmt, ...) {
    va_list ap;
    if (!l->state || l->broken) return;
    va_start(ap, fmt);
    int room = (int)sizeof l->out - l->out_n, n = vsnprintf(l->out + l->out_n, (size_t)room, fmt, ap);
    va_end(ap);
    if (n < 0 || n >= room) { l->broken = 1; return; } /* a computer that has not read 16 KB of lines has gone */
    l->out_n += n, link_flush(l);
}
void link_open(web_link *l) {
    const char *port = getenv("INK_WEB_PORT"); /* for the tests */
    struct sockaddr_in a = {.sin_family = AF_INET, .sin_port = htons((uint16_t)(port ? atoi(port) : 18080)), .sin_addr.s_addr = htonl(INADDR_LOOPBACK)};
    link_close(l);
    if ((l->fd = socket(AF_INET, SOCK_STREAM, 0)) < 0) return;
    l->state = LINK_CONNECTING;
    fcntl(l->fd, F_SETFL, O_NONBLOCK), fcntl(l->fd, F_SETFD, FD_CLOEXEC);
    setsockopt(l->fd, IPPROTO_TCP, TCP_NODELAY, &(int){1}, sizeof(int)); /* a touch goes out at once, also while an earlier line is on its way */
    if (connect(l->fd, (struct sockaddr *)&a, sizeof a) && errno != EINPROGRESS && errno != EINTR) link_close(l);
}
void link_opened(web_link *l) {
    int err = 0;
    socklen_t n = sizeof err;
    if (getsockopt(l->fd, SOL_SOCKET, SO_ERROR, &err, &n) || err) { l->broken = 1; return; }
    l->state = LINK_HELLO;
    link_send(l, "alpine 1 web %d %d\nahead 1\nrows 1\n", VIEW_W, VIEW_H);
}
int link_read(web_link *l) {
    ssize_t n = read(l->fd, l->in, sizeof l->in);
    l->at = 0, l->n = n > 0 ? (int)n : 0;
    if (!n || (n < 0 && errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR)) l->broken = 1;
    return n > 0;
}
int link_half(const web_link *l) { return l->pic.left || l->line_n; }

static int is_utf8(const uint8_t *s, int n) { /* only whole letters in their shortest form, up to U+10FFFF, no surrogates */
    for (int i = 0; i < n;) {
        int c = s[i++], more = c < 0x80 ? 0 : c >= 0xC2 && c < 0xE0 ? 1 : c >= 0xE0 && c < 0xF0 ? 2 : c >= 0xF0 && c < 0xF5 ? 3 : -1;
        if (more < 0 || more > n - i) return 0;
        if (more > 1 && ((c == 0xE0 && s[i] < 0xA0) || (c == 0xED && s[i] > 0x9F) || (c == 0xF0 && s[i] < 0x90) || (c == 0xF4 && s[i] > 0x8F))) return 0;
        while (more--) if ((s[i++] & 0xC0) != 0x80) return 0;
    }
    return 1;
}
int link_number(const char **s) { /* at most 9 digits */
    int v = 0, n = 0;
    for (; **s >= '0' && **s <= '9' && n < 10; ++*s, n++) v = n < 9 ? v * 10 + **s - '0' : v;
    if (n < 1 || n > 9 || (**s && **s != ' ')) return -1;
    if (**s) ++*s;
    return v;
}
static int frame_begins(web_link *l, const char *s) { /* what follows "frame ". 0: it breaks the contract */
    int v[5], pb = 0;
    for (int i = 0; i < 5; i++) if ((v[i] = link_number(&s)) < 0) return 0;
    if (!strncmp(s, "raw ", 4)) s += 4; else if (!strncmp(s, "pb ", 3)) pb = 1, s += 3; else return 0;
    int bytes = link_number(&s), x = v[1], y = v[2], w = v[3], h = v[4], size = w / 8 * h;
    if (v[0] ? l->rows_come : !l->rows_come || x || y || w != VIEW_W) return 0;
    if (bytes < 1 || *s || x % 8 || w % 8 || w < 1 || h < 1 || w > VIEW_W || x > VIEW_W - w || h > VIEW_H || y > VIEW_H - h) return 0;
    if (pb ? bytes > 2 * size + 1024 : bytes != size) return 0; /* PackBits at its worst doubles the data, and a few bytes 128 may be in it */
    l->pic.n = v[0], l->pic.x = x, l->pic.y = y, l->pic.w = w, l->pic.h = h, l->pic.pb = pb, l->pic.left = bytes, l->pic.size = size;
    l->pic.got = l->pic.copy = l->pic.repeat = l->rows_come = 0;
    return 1;
}
static int frame_goes_on(web_link *l, const uint8_t *p, int k) { /* 0: more than the picture holds */
    l->pic.left -= k;
    if (!l->pic.pb) l->pic.copy = k; /* as it is: one long run */
    while (k > 0) {
        int run = l->pic.copy ? l->pic.copy : l->pic.repeat;
        if (!run) {
            int c = *p++;
            k--;
            if (c < 128) l->pic.copy = c + 1; else if (c > 128) l->pic.repeat = 257 - c;
            continue;
        }
        if (l->pic.copy && run > k) run = k;
        if (run > l->pic.size - l->pic.got) return 0;
        if (l->pic.copy) memcpy(l->dots + l->pic.got, p, (size_t)run), p += run, k -= run, l->pic.copy -= run;
        else memset(l->dots + l->pic.got, *p++, (size_t)run), k--, l->pic.repeat = 0;
        l->pic.got += run;
    }
    return 1;
}
static int bad(web_link *l) { l->broken = 1; return LINK_NOTHING; }
int link_next(web_link *l) {
    while (l->at < l->n && !l->broken) {
        uint8_t *p = l->in + l->at;
        int k = l->n - l->at;
        if (l->pic.left) {
            if (k > l->pic.left) k = l->pic.left;
            l->at += k;
            if (!frame_goes_on(l, p, k)) return bad(l);
            if (l->pic.left) continue;
            return l->pic.got == l->pic.size && !l->pic.copy && !l->pic.repeat ? LINK_A_FRAME : bad(l);
        }
        uint8_t *end = memchr(p, '\n', (size_t)k);
        if (end) k = (int)(end - p) + 1;
        if (l->line_n + k > LINK_LINE || (!end && l->line_n + k == LINK_LINE)) return bad(l);
        memcpy(l->line + l->line_n, p, (size_t)k), l->line_n += k, l->at += k;
        if (!end) continue;
        int n = l->line_n - 1;
        l->line_n = 0;
        if (!is_utf8((uint8_t *)l->line, n)) return bad(l);
        for (int i = 0; i < n; i++) if ((uint8_t)l->line[i] < 32 || l->line[i] == 127) l->line[i] = ' ';
        l->line[n] = 0;
        if (strncmp(l->line, "frame ", 6)) return l->rows_come ? bad(l) : LINK_A_LINE;
        if (l->state != LINK_ON || !frame_begins(l, l->line + 6)) return bad(l);
    }
    return LINK_NOTHING;
}
