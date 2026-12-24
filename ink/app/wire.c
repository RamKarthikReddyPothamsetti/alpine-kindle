#include "wire.h"
#include <errno.h>
#include <fcntl.h>
#include <stddef.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/uio.h>
#include <sys/un.h>
#include <unistd.h>

#ifdef __APPLE__ /* no SOCK_SEQPACKET here: a stream, cut into messages by their lengths */
#define KIND SOCK_STREAM
#define MSG_CMSG_CLOEXEC 0
#else
#define KIND SOCK_SEQPACKET
#endif

int wire_socket(const char *path, int listening) {
    struct sockaddr_un at = {.sun_family = AF_UNIX};
    int s = strlen(path) < sizeof at.sun_path ? socket(AF_UNIX, KIND, 0) : -1, room = 128 << 10;
    if (s < 0) return -1;
    strcpy(at.sun_path, path);
    fcntl(s, F_SETFD, FD_CLOEXEC);
    setsockopt(s, SOL_SOCKET, SO_SNDBUF, &room, sizeof room);
#ifdef __APPLE__
    setsockopt(s, SOL_SOCKET, SO_NOSIGPIPE, &(int){1}, sizeof(int));
#endif
    if (listening) unlink(path);
    if (listening ? bind(s, (struct sockaddr *)&at, sizeof at) || listen(s, 16) : connect(s, (struct sockaddr *)&at, sizeof at)) { close(s); return -1; }
    return s;
}

typedef union { struct cmsghdr h; char room[CMSG_SPACE(sizeof(int))]; } passenger;

int wire_send(int sock, const wire *m, int fd) {
    wire out = *m;
    size_t text = m->what == WIRE_TALKED && fd < 0 && m->value > 0 && m->value < WIRE_TEXT ? (size_t)m->value : strnlen(m->text, WIRE_TEXT - 1); /* what the computer's half says is bytes, and a 0 is one of them */
    out.len = (uint16_t)(WIRE_LEAST + (text ? text + 1 : 0)), out.text[text] = 0;
    passenger p = {.room = {0}};
    struct iovec v = {&out, out.len};
    struct msghdr h = {.msg_iov = &v, .msg_iovlen = 1};
    if (fd >= 0) {
        h.msg_control = &p, h.msg_controllen = sizeof p.room;
        p.h.cmsg_len = CMSG_LEN(sizeof fd), p.h.cmsg_level = SOL_SOCKET, p.h.cmsg_type = SCM_RIGHTS;
        memcpy(CMSG_DATA(&p.h), &fd, sizeof fd);
    }
    ssize_t n;
    while ((n = sendmsg(sock, &h, MSG_NOSIGNAL)) < 0 && errno == EINTR) {}
    return n == out.len ? 0 : n < 0 && (errno == EAGAIN || errno == ENOBUFS) ? 1 : -1; /* half a message (only a stream can do that): the line is spoilt */
}

int wire_take(int sock, wire_in *in, wire *m, int *fd, int wait) {
    *fd = -1;
    for (;;) {
        uint16_t len = 0;
        if (in->n >= 4) {
            memcpy(&len, in->bytes, sizeof len);
            if (len < 4 || len > WIRE_MOST || (KIND != SOCK_STREAM && in->n != len)) return -1;
            if (in->n >= len) {
                memset(m, 0, sizeof *m);
                memcpy(m, in->bytes, len < sizeof *m ? len : sizeof *m), m->text[WIRE_TEXT - 1] = 0;
                memmove(in->bytes, in->bytes + len, (size_t)(in->n -= len));
                return 1;
            }
        } else if (KIND != SOCK_STREAM && in->n) return -1;
        passenger p;
        struct iovec v = {in->bytes + in->n, sizeof in->bytes - (size_t)in->n};
        struct msghdr h = {.msg_iov = &v, .msg_iovlen = 1, .msg_control = &p, .msg_controllen = sizeof p.room};
        ssize_t n = recvmsg(sock, &h, MSG_CMSG_CLOEXEC | (wait ? 0 : MSG_DONTWAIT));
        if (n < 0 && errno == EINTR) continue;
        if (n < 0 && errno == EAGAIN) return 0;
        if (n <= 0) return -1;
        in->n += (int)n;
        struct cmsghdr *c = CMSG_FIRSTHDR(&h);
        if (c && c->cmsg_type == SCM_RIGHTS && c->cmsg_len >= CMSG_LEN(sizeof(int))) {
            if (*fd >= 0) close(*fd);
            memcpy(fd, CMSG_DATA(c), sizeof *fd);
            fcntl(*fd, F_SETFD, FD_CLOEXEC);
        }
    }
}
