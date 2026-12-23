/* wpa.c: see wpa.h. A reply that comes late is thrown away before the next question, so an answer is never taken for another one's. */
#include "wpa.h"
#include <errno.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

int wpa_open(wpa *w, const char *server, const char *dir) {
    struct sockaddr_un me = {.sun_family = AF_UNIX}, peer = {.sun_family = AF_UNIX};
    memset(w, 0, sizeof *w), w->fd = -1;
    if (snprintf(peer.sun_path, sizeof peer.sun_path, "%s", server) >= (int)sizeof peer.sun_path) return -1;
    if (snprintf(w->mine, sizeof w->mine, "%s/ink-wpa.%d.%x", dir, (int)getpid(), (unsigned)(uintptr_t)w) >= (int)sizeof me.sun_path) return -1;
    strcpy(me.sun_path, w->mine);
    int fd = socket(AF_UNIX, SOCK_DGRAM, 0);
    if (fd < 0) return -1;
    unlink(w->mine);
    if (bind(fd, (struct sockaddr *)&me, sizeof me) || connect(fd, (struct sockaddr *)&peer, sizeof peer)) { close(fd), unlink(w->mine); return -1; }
    w->fd = fd;
    return 0;
}
void wpa_close(wpa *w) { if (w->fd >= 0) close(w->fd), unlink(w->mine); w->fd = -1; }
int wpa_ask(wpa *w, const char *cmd, char *reply, size_t room, int ms) {
    char junk[64];
    size_t n = strlen(cmd);
    if (w->fd < 0 || !room) return -1;
    while (recv(w->fd, junk, sizeof junk, MSG_DONTWAIT) >= 0) {}
    if (send(w->fd, cmd, n, 0) != (ssize_t)n) return -1;
    struct pollfd p = {w->fd, POLLIN, 0};
    int r;
    while ((r = poll(&p, 1, ms)) < 0 && errno == EINTR) {}
    if (r <= 0) return -1;
    ssize_t got = recv(w->fd, reply, room - 1, 0);
    if (got < 0) return -1;
    reply[got] = 0;
    return (int)got;
}
int wpa_ok(wpa *w, const char *cmd) {
    char r[64];
    return wpa_ask(w, cmd, r, sizeof r, 2000) >= 2 && !strncmp(r, "OK", 2);
}
/* A quoted value is taken literally from the first to the last quote mark: a quote or a backslash inside needs no escape. */
int wpa_set(wpa *w, int id, const char *key, const char *value, int quoted) {
    char cmd[256];
    int n = snprintf(cmd, sizeof cmd, quoted ? "SET_NETWORK %d %s \"%s\"" : "SET_NETWORK %d %s %s", id, key, value), good = 0;
    if (n > 0 && n < (int)sizeof cmd) good = wpa_ok(w, cmd);
    wipe(cmd, sizeof cmd);
    return good;
}
