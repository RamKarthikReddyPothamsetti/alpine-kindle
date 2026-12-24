/* near.c: the half of Web that runs on the Kindle itself (native/front.c), for when no computer is there. The app does not know which of the two answers it.
 * It is started when the app says something and nobody else would hear it. What they say to each other goes through as it is, in records: length (4 bytes), channel (1), type (1), message. On channel 0
 * it hears from us whether a computer is there: type 1 or 0. It ends by itself when the computer can take over without him losing the page he reads (at his next address, or when it has no page);
 * then the app hears that its half is there, tells it again what it wants, and that goes to the computer. */
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <unistd.h>
#include "ink.h"

enum { HEAD = 6, AGAIN = 3000, HERE = 16, MUTE = 10000 };  /* HERE: the one message that it always answers, and at once (ALONE). MUTE: ms without a word after it */

static int here(const ink *k) { return k->share.up && k->share.line.here; }
void near_open(ink *k) { k->near.fd = -1; }
static void cut(ink *k) { if (k->near.fd >= 0) close(k->near.fd); k->near.fd = -1, k->near.n = 0; }
void near_close(ink *k) { if (k->near.fd >= 0) kill(k->near.pid, SIGTERM); cut(k); }

/* It has ended, or we have enough of it (hard: it does not read or talks nonsense, so it will not go by itself; the browser it started ends when nobody listens). The computer goes on, or nobody. */
static void gone(ink *k, int hard) {
    if (hard) kill(k->near.pid, SIGKILL), ink_log(k, "Web's half on the Kindle did not answer as it should", "near", 0);
    cut(k), k->near.again = here(k) ? 0 : ink_now(k) + AGAIN;
    half_tell(k, LINE_PAGE, (wire){.what = WIRE_TALKED, .kind = here(k)}, -1);
}
static void gives(ink *k, int channel, int type, const char *text) {
    const size_t n = strlen(text);
    uint8_t r[HEAD + WIRE_TEXT] = {(uint8_t)n, (uint8_t)(n >> 8), 0, 0, (uint8_t)channel, (uint8_t)type};
    if (k->near.fd < 0 || n > WIRE_TEXT) return;
    memcpy(r + HEAD, text, n);
    if (send(k->near.fd, r, HEAD + n, MSG_DONTWAIT) != (ssize_t)(HEAD + n)) gone(k, 1); /* hundreds of messages lie there unread */
}
int near_can(ink *k, int channel) { return channel == LINE_PAGE && k->set.near[0] && ink_now(k) >= k->near.again && !access(k->set.near[0], X_OK) && !access(k->set.near[1], R_OK); }
static void starts(ink *k) {
    int s[2];
    if (socketpair(AF_UNIX, SOCK_STREAM, 0, s)) return;
    for (int i = 0; i < 2; i++) fcntl(s[i], F_SETFD, FD_CLOEXEC);
    fflush(0);
    const pid_t p = fork();
    if (!p) { dup2(s[1], 0), setsid(), setpriority(PRIO_PROCESS, 0, 5), signal(SIGCHLD, SIG_DFL), signal(SIGPIPE, SIG_DFL), execl(k->set.near[0], k->set.near[0], k->set.near[1], k->set.near[2], (char *)0), _exit(127); }
    close(s[1]);
    if (p < 0) { close(s[0]); return; }
    k->near.fd = s[0], k->near.pid = p, k->near.n = k->near.told = 0, k->near.asked = 0;
    half_close(k); /* what the computer had begun to say never gets its end */
}
int near_holds(const ink *k, int channel) { return channel == LINE_PAGE && k->near.fd >= 0; }
int near_takes(ink *k, int channel) {
    if (k->near.fd < 0 && !here(k) && near_can(k, channel)) starts(k);
    return near_holds(k, channel);
}
void near_says(ink *k, int type, const char *text) { if (type == HERE && !k->near.asked) k->near.asked = ink_now(k); gives(k, LINE_PAGE, type, text); }
void near_line(ink *k) { k->near.told = here(k), gives(k, LINE_CONTROL, k->near.told, ""); }

int near_fds(const ink *k, struct pollfd p[1]) { if (k->near.fd < 0) return 0; p[0] = (struct pollfd){.fd = k->near.fd, .events = POLLIN}; return 1; }
void near_turn(ink *k) { /* as much as fits at once, and then it is the turn of the others */
    near *w = &k->near;
    int at = 0, there = 0;
    if (w->fd < 0) return;
    for (int i = 0; i < APPS; i++) there |= k->apps[i].state == OPEN && k->apps[i].half == LINE_PAGE;
    if (!there) { near_close(k); return; } /* the app has been closed, or fell */
    if (w->told != here(k)) near_line(k);                  /* however that has changed */
    if (w->fd < 0) return;
    const ssize_t n = recv(w->fd, w->b + w->n, sizeof w->b - (size_t)w->n, MSG_DONTWAIT);
    if (n < 0 && (errno == EAGAIN || errno == EINTR)) { if (w->asked && ink_now(k) > w->asked + MUTE) gone(k, 1); return; } /* it would keep the app from the computer, too */
    if (n <= 0) { gone(k, 0); return; } /* the half of a message that may lie here goes with it */
    w->asked = 0;
    for (w->n += (int)n; w->n - at >= HEAD;) {
        const uint8_t *r = w->b + at;
        const uint32_t size = get32(r);
        if (size > sizeof w->b - HEAD) { gone(k, 1); return; }
        if ((uint32_t)(w->n - at - HEAD) < size) break;
        half_hears(k, LINE_PAGE, r[5], r + HEAD, (int)size, 0), at += HEAD + (int)size;
    }
    memmove(w->b, w->b + at, (size_t)(w->n - at)), w->n -= at;
}
