/* share.h: sends a passage, a note or a file to the Mac (contract: apps/SPEC-share.md).
 * An item is one file in /mnt/us/to-mac: written as a hidden .part, fsync, rename, so the Mac never sees half of one. It stays there until the
 * Mac has it safely. Then the Mac is told ("go") over 127.0.0.1:18085, the Mac end of our link, and the app waits 300 ms at most for "ok".
 *   share_text(app, title, from, text): a text, with the app that sends it ("Books"), a title and where it is from ("page 3"; a web address).
 *   share_file(app, path, title, from): the file itself, a path under /mnt/us.
 * Both give 0 = with the Mac now, 1 = waits for the Mac, -1 = could not be written; share_toast(rc) is the words for the toast.
 * Plain C11 and POSIX. For tests: the environment SHARE_DIR, SHARE_PORT and SHARE_ROOT replace the folder, the port and /mnt/us/. */
#ifndef SHARE_H
#define SHARE_H
#include <arpa/inet.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#define SHARE_MAX_ITEMS 200
#define SHARE_MAX_TEXT 65536
#define SHARE_MAX_LINE 200
#define SHARE_WAIT_MS 300

static int share_why; /* 0 nothing special, 1 the queue is full, 2 too long: for share_toast */

static const char *share_dir(void) { const char *d = getenv("SHARE_DIR"); return d && *d ? d : "/mnt/us/to-mac"; }
static const char *share_root(void) { const char *d = getenv("SHARE_ROOT"); return d && *d ? d : "/mnt/us/"; }
static int share_port(void) { const char *d = getenv("SHARE_PORT"); return d && atoi(d) > 0 ? atoi(d) : 18085; }

static __attribute__((unused)) const char *share_toast(int rc) {
    if (rc == 0) return "Copied"; /* his word, 21 Dec 2026 */
    if (rc > 0) return "Waits for the Mac";
    return share_why == 1 ? "The queue to the Mac is full" : share_why == 2 ? "Too long to send" : "Could not be saved";
}

/* Copies s to out as valid UTF-8: a bad byte becomes U+FFFD, a control character other than \n (when keep_nl) and \t a space.
 * out has room for 3 * strlen(s) + 1 bytes. Gives the length. */
static size_t share_clean(char *out, const char *s, int keep_nl) {
    size_t n = 0;
    for (const unsigned char *p = (const unsigned char *)s; *p;) {
        int len = *p < 0x80 ? 1 : *p >= 0xC2 && *p <= 0xDF ? 2 : *p >= 0xE0 && *p <= 0xEF ? 3 : *p >= 0xF0 && *p <= 0xF4 ? 4 : 0, ok = len > 0;
        for (int i = 1; ok && i < len; i++) ok = (p[i] & 0xC0) == 0x80;
        if (ok && len == 3) { /* no overlong, no surrogates */
            unsigned c = (p[0] & 15) << 12 | (p[1] & 63) << 6 | (p[2] & 63);
            ok = c >= 0x800 && (c < 0xD800 || c > 0xDFFF);
        } else if (ok && len == 4) {
            unsigned c = (p[0] & 7) << 18 | (p[1] & 63) << 12 | (p[2] & 63) << 6 | (p[3] & 63);
            ok = c >= 0x10000 && c <= 0x10FFFF;
        }
        if (!ok) { out[n++] = (char)0xEF; out[n++] = (char)0xBF; out[n++] = (char)0xBD; p++; continue; }
        if (len == 1 && (*p < 32 || *p == 127) && !(*p == '\n' && keep_nl) && *p != '\t') out[n++] = ' ';
        else if (len == 1 && *p == '\t' && !keep_nl) out[n++] = ' ';
        else for (int i = 0; i < len; i++) out[n++] = (char)p[i];
        p += len;
    }
    out[n] = 0;
    return n;
}

/* A one-line field: cleaned, and cut to SHARE_MAX_LINE bytes at a letter's edge. */
static void share_line(char *out, const char *s) {
    char *t = malloc(3 * strlen(s ? s : "") + 1);
    if (!t) { out[0] = 0; return; }
    size_t n = share_clean(t, s ? s : "", 0);
    if (n > SHARE_MAX_LINE) { n = SHARE_MAX_LINE; while (n > 0 && ((unsigned char)t[n] & 0xC0) == 0x80) n--; }
    memcpy(out, t, n);
    out[n] = 0;
    free(t);
}

static int share_write_all(int fd, const char *p, size_t n) {
    while (n) {
        ssize_t w = write(fd, p, n);
        if (w < 0 && errno == EINTR) continue;
        if (w <= 0) return -1;
        p += w; n -= (size_t)w;
    }
    return 0;
}

static int share_count(const char *dir) {
    DIR *d = opendir(dir);
    int n = 0;
    if (!d) return 0;
    for (struct dirent *e; (e = readdir(d));) {
        size_t l = strlen(e->d_name);
        if (e->d_name[0] != '.' && l > 5 && !strcmp(e->d_name + l - 5, ".item")) n++;
    }
    closedir(d);
    return n;
}

/* Tells the Mac there is something and waits up to SHARE_WAIT_MS in all for "ok". 1 when it did not come. */
static int share_go(void) {
    struct timespec t0, t1;
    clock_gettime(CLOCK_MONOTONIC, &t0);
    int s = socket(AF_INET, SOCK_STREAM, 0), rc = 1;
    if (s < 0) return 1;
    fcntl(s, F_SETFL, fcntl(s, F_GETFL) | O_NONBLOCK);
#ifdef SO_NOSIGPIPE
    setsockopt(s, SOL_SOCKET, SO_NOSIGPIPE, &(int){1}, sizeof(int));
#endif
    struct sockaddr_in a = {.sin_family = AF_INET, .sin_port = htons((unsigned short)share_port()), .sin_addr.s_addr = htonl(0x7F000001u)};
    int c = connect(s, (struct sockaddr *)&a, sizeof a);
    char buf[8];
    size_t got = 0, sent = 0;
    const char *go = "go\n";
    if (c < 0 && errno != EINPROGRESS) { close(s); return 1; }
    for (;;) {
        clock_gettime(CLOCK_MONOTONIC, &t1);
        long left = SHARE_WAIT_MS - ((t1.tv_sec - t0.tv_sec) * 1000 + (t1.tv_nsec - t0.tv_nsec) / 1000000);
        if (left <= 0) break;
        struct pollfd p = {s, sent < 3 ? POLLOUT : POLLIN, 0};
        if (poll(&p, 1, (int)left) <= 0) break;
        if (sent < 3) {
            int err = 0; socklen_t el = sizeof err;
            getsockopt(s, SOL_SOCKET, SO_ERROR, &err, &el);
            if (err) break;
#ifdef MSG_NOSIGNAL
            ssize_t w = send(s, go + sent, 3 - sent, MSG_NOSIGNAL);
#else
            ssize_t w = send(s, go + sent, 3 - sent, 0);
#endif
            if (w < 0 && (errno == EAGAIN || errno == EINTR)) continue;
            if (w <= 0) break;
            sent += (size_t)w;
        } else {
            ssize_t r = read(s, buf + got, sizeof buf - got);
            if (r < 0 && (errno == EAGAIN || errno == EINTR)) continue;
            if (r <= 0) break;
            got += (size_t)r;
            if (got >= 3 && !memcmp(buf, "ok\n", 3)) { rc = 0; break; }
            if (got >= 5 && !memcmp(buf, "here\n", 5)) { rc = 0; break; } /* linked, and fetching it now: with the Mac in a second or two */
            if (got >= sizeof buf) break;
        }
    }
    close(s);
    return rc;
}

/* Writes the item (header lines and text) into the queue. 0 when it is there, -1 when not; nothing half-written stays under its final name. */
static int share_put(const char *head, const char *text, size_t tn) {
    static unsigned long counter;
    const char *dir = share_dir();
    share_why = 0;
    mkdir(dir, 0755);
    if (share_count(dir) >= SHARE_MAX_ITEMS) { share_why = 1; return -1; }
    char part[600], fin[600];
    time_t t = time(NULL);
    if (t < 0) t = 0;
    struct timespec ts = {0, 0};
    clock_gettime(CLOCK_MONOTONIC, &ts);
    for (int tries = 0; tries < 1000; tries++) {
        char name[64];
        if (!counter) counter = (unsigned long)(ts.tv_nsec % 500000) + 1;
        else if (++counter >= 1000000UL) counter = 1;
        int n = snprintf(name, sizeof name, "%010ld-%07d-%06lu", (long)t, (int)(getpid() % 10000000), counter);
        if (n < 0 || (size_t)n >= sizeof name) return -1;
        n = snprintf(fin, sizeof fin, "%s/%s.item", dir, name);
        if (n < 0 || (size_t)n >= sizeof fin) return -1;
        n = snprintf(part, sizeof part, "%s/.%s.part", dir, name);
        if (n < 0 || (size_t)n >= sizeof part) return -1;
        int fd = open(part, O_WRONLY | O_CREAT | O_EXCL, 0644);
        if (fd < 0) { if (errno == EEXIST) continue; return -1; }
        int bad = share_write_all(fd, head, strlen(head)) || share_write_all(fd, "\n", 1) || (tn && share_write_all(fd, text, tn)) || fsync(fd);
        if (close(fd)) bad = 1;
        if (bad) { unlink(part); return -1; }
        struct stat st;
        if (link(part, fin) == 0) { unlink(part); }
        else if (errno == EEXIST) { unlink(part); continue; }
        else {
            if (lstat(fin, &st) == 0) { unlink(part); continue; } /* the name is taken: never over another item */
            if (rename(part, fin)) { unlink(part); return -1; }
        }
        int dfd = open(dir, O_RDONLY);
        if (dfd >= 0) { fsync(dfd); close(dfd); }
        return 0;
    }
    return -1;
}

static __attribute__((unused)) int share_text(const char *app, const char *title, const char *from, const char *text) {
    if (!text) { share_why = 0; return -1; }
    char *t = malloc(3 * strlen(text) + 1);
    if (!t) { share_why = 0; return -1; }
    size_t tn = share_clean(t, text, 1);
    int rc = -1;
    if (tn == 0 || tn > SHARE_MAX_TEXT) share_why = tn ? 2 : 0;
    else {
        char ti[3 * SHARE_MAX_LINE + 1], fr[3 * SHARE_MAX_LINE + 1], ap[3 * SHARE_MAX_LINE + 1], head[1400];
        share_line(ti, title); share_line(fr, from); share_line(ap, app);
        snprintf(head, sizeof head, "kind text\napp %s\ntitle %s\nfrom %s\n", ap, ti, fr);
        rc = share_put(head, t, tn);
        if (rc == 0) rc = share_go();
    }
    free(t);
    return rc;
}

static int share_file_queued(const char *app, const char *path, const char *title, const char *from) { /* only into the queue; share_go() tells the Mac afterwards */
    share_why = 0;
    const char *root = share_root();
    struct stat st;
    if (!path || path[0] != '/' || strncmp(path, root, strlen(root)) || strlen(path) > 400 || strpbrk(path, "\n\r") || strstr(path, "/../") || (strlen(path) > 3 && !strcmp(path + strlen(path) - 3, "/.."))
        || strstr(path, "//") || strstr(path, "/./") || (strlen(path) > 2 && !strcmp(path + strlen(path) - 2, "/."))
        || stat(path, &st) || !S_ISREG(st.st_mode)) return -1;
    char ti[3 * SHARE_MAX_LINE + 1], fr[3 * SHARE_MAX_LINE + 1], ap[3 * SHARE_MAX_LINE + 1], head[1800], pc[1300];
    if (share_clean(pc, path, 0) != strlen(path) || strcmp(pc, path)) return -1; /* a path that is not clean UTF-8 is not sent */
    share_line(ti, title); share_line(fr, from); share_line(ap, app);
    snprintf(head, sizeof head, "kind file\napp %s\ntitle %s\nfrom %s\npath %s\n", ap, ti, fr, pc);
    return share_put(head, "", 0);
}
static __attribute__((unused)) int share_file(const char *app, const char *path, const char *title, const char *from) {
    int rc = share_file_queued(app, path, title, from);
    return rc == 0 ? share_go() : rc;
}

#endif
