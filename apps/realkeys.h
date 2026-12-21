/* realkeys.h: the Kindle half of "the Mac's keyboard on the Kindle" (apps/SPEC-mackeys.md section 2).
 *
 * The Mac writes plain lines to the pipe /run/alpine/keys:
 *   t TEXT        letters in the owner's layout, UTF-8, no newline
 *   k NAME MODS   other keys and letters with Ctrl, Alt or Cmd; NAME as below, MODS any of c a s m or -
 *   m DX DY       the mouse moved (whole numbers, the Mac's points; right and down positive)
 *   b 1 / b 0     the left button down / up
 *   w DY          the wheel: positive = the content moves up
 *   on            switched over. Only the app that is in front then hears it: for an app that comes later the first t, k, m, b or w line means
 *                 the same (the Mac sends those only between on and off), and rk_next() gives RK_ON before it
 *   off           going back
 *   .             sign of life, every 2 s
 *
 * In an app:
 *   if (rk_open() == 0) ...                    makes the folder (0700) and pipe (0600) if needed
 *   poll(fds, n, timeout) with fds[].fd = rk_fd()
 *   while (rk_next(&ev)) ...                  1 = event, 0 = nothing complete now
 *   rk_here()                                  1 between on and off, and < 5 s since the last line
 *   rk_close()                                 when the app is hidden
 *
 * Bad input never stops the reader: lines over 200 bytes, broken UTF-8 and unknown keys or modifiers are dropped;
 * control characters are taken out of TEXT; half lines wait for their newline. A long line is dropped through its
 * newline. TEXT is cut to 63 bytes at a character boundary. The pipe is opened O_RDWR | O_NONBLOCK, so no writer
 * gives no EOF (a writer may die and a later one may write again).
 *
 * An empty line is the Mac side's own beat (keys.py sends one when it has been quiet: a write that fails there tells it that the
 * app has gone): it is read and dropped, and it does not count as a sign of life for rk_here().
 * The folder is RK_DIR (/run/alpine), or INK_SESSION_DIR when that is set (session.h's folder: the stand-ins and the tests move it).
 * Cmd + a letter makes no bytes in rk_bytes(): on the Mac that is the menu's, not the terminal's.
 *
 * Plain C11, no other header of ours. RK_DIR and RK_TEST_CLOCK exist for the tests.
 */
#ifndef REALKEYS_H
#define REALKEYS_H
#if !defined(_POSIX_C_SOURCE) && !defined(__APPLE__) /* in the shell this comes early in eink.h: on the Mac such a line would hide names that other headers need (INADDR_LOOPBACK) */
#define _POSIX_C_SOURCE 200809L
#endif
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <time.h>
#include <unistd.h>

#ifndef RK_DIR
#define RK_DIR "/run/alpine"
#endif
#ifndef RK_PATH
#define RK_PATH RK_DIR "/keys"
#endif
#define RK_MAX_LINE 200
#define RK_LIFE_MS 5000

#define RK_MOD_CTRL 1u
#define RK_MOD_ALT 2u
#define RK_MOD_SHIFT 4u
#define RK_MOD_CMD 8u

typedef enum { RK_TEXT = 1, RK_KEY, RK_ON, RK_OFF, RK_MOVE, RK_BUTTON, RK_WHEEL } rk_type;

typedef enum {
    RK_K_NONE = 0,
    RK_K_ENTER, RK_K_TAB, RK_K_ESC, RK_K_BACK, RK_K_DEL,
    RK_K_LEFT, RK_K_RIGHT, RK_K_UP, RK_K_DOWN,
    RK_K_HOME, RK_K_END, RK_K_PGUP, RK_K_PGDN,
    RK_K_F1, RK_K_F2, RK_K_F3, RK_K_F4, RK_K_F5, RK_K_F6,
    RK_K_F7, RK_K_F8, RK_K_F9, RK_K_F10, RK_K_F11, RK_K_F12,
    RK_K_A, RK_K_B, RK_K_C, RK_K_D, RK_K_E, RK_K_F, RK_K_G, RK_K_H,
    RK_K_I, RK_K_J, RK_K_K, RK_K_L, RK_K_M, RK_K_N, RK_K_O, RK_K_P,
    RK_K_Q, RK_K_R, RK_K_S, RK_K_T, RK_K_U, RK_K_V, RK_K_W, RK_K_X,
    RK_K_Y, RK_K_Z,
    RK_K_COUNT
} rk_key;

typedef struct {
    rk_type type;
    char text[64];
    rk_key key;
    unsigned mods;
    int dx, dy; /* RK_MOVE: the mouse's way in the Mac's points; RK_WHEEL: dy. RK_BUTTON: down = 1 or 0 (apps/SPEC-mackeys.md section 3.1) */
    int down;
} rk_event;

static int rk_fd_ = -1;
static char rk_buf_[512];
static int rk_buf_len;
static int rk_discard;      /* inside a line that was over 200 bytes, waiting for its newline */
static int rk_on_;          /* between on and off */
static long long rk_line_ms; /* when the last complete line arrived */

#ifdef RK_TEST_CLOCK
long long rk_test_clock(void);
static long long rk_now_ms(void) { return rk_test_clock(); }
#else
static long long rk_now_ms(void) {
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0) return 0;
    return (long long)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}
#endif

static char rk_dir_[160], rk_path_[180];
/* The folder and the pipe in it: RK_DIR, or INK_SESSION_DIR (read once). 0 if that is too long. */
static int rk_where(void) {
    if (rk_path_[0]) return 0;
    const char *e = getenv("INK_SESSION_DIR");
    if (!e || !*e) e = RK_DIR;
    if (snprintf(rk_dir_, sizeof rk_dir_, "%s", e) >= (int)sizeof rk_dir_ ||
        snprintf(rk_path_, sizeof rk_path_, "%s/keys", rk_dir_) >= (int)sizeof rk_path_) {
        rk_dir_[0] = rk_path_[0] = 0;
        errno = ENAMETOOLONG;
        return -1;
    }
    return 0;
}

/* 0 = made or already there and right; -1 = failed (errno kept). */
static int rk_make_pipe(void) {
    struct stat st;
    if (rk_where() != 0) return -1;
    if (mkdir(rk_dir_, 0700) != 0) {
        if (errno != EEXIST) return -1;
        if (lstat(rk_dir_, &st) != 0 || !S_ISDIR(st.st_mode)) { errno = EEXIST; return -1; }
    }
    if (chmod(rk_dir_, 0700) != 0) return -1;
    if (lstat(rk_path_, &st) == 0) {
        if (!S_ISFIFO(st.st_mode)) { errno = EEXIST; return -1; }
    } else {
        if (errno != ENOENT) return -1;
        if (mkfifo(rk_path_, 0600) != 0) {
            if (errno != EEXIST) return -1;
            if (lstat(rk_path_, &st) != 0 || !S_ISFIFO(st.st_mode)) { errno = EEXIST; return -1; }
        }
    }
    if (chmod(rk_path_, 0600) != 0) return -1;
    return 0;
}

static void rk_reply(const char *s, int len);

/* 0 = open, -1 = failed. Calling it twice keeps the open reader. */
static int rk_open(void) {
    if (rk_fd_ >= 0) return 0;
    if (rk_make_pipe() != 0) return -1;
    int fd = open(rk_path_, O_RDWR | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return -1;
    /* Drop old lines, but answer the Mac's pending liveness probes (keys.py times out without them). */
    char drain[512];
    int have = 0;
    for (int i = 0; i < 32; i++) {
        ssize_t n = read(fd, drain + have, sizeof drain - (size_t)have);
        if (n <= 0) break;
        have += (int)n;
        int start = 0;
        for (int k = 0; k < have; k++) if (drain[k] == '\n') {
            int len = k - start;
            if (len > 0 && drain[start] == '?') rk_reply(drain + start, len);
            start = k + 1;
        }
        if (start) { memmove(drain, drain + start, (size_t)(have - start)); have -= start; }
        if (have == (int)sizeof drain) have = 0;
    }
    rk_fd_ = fd;
    rk_buf_len = 0;
    rk_discard = 0;
    rk_on_ = 0;
    rk_line_ms = 0;
    return 0;
}

static int rk_fd(void) { return rk_fd_; }

static void rk_close(void) {
    if (rk_fd_ >= 0) close(rk_fd_);
    rk_fd_ = -1;
    rk_buf_len = 0;
    rk_discard = 0;
    rk_on_ = 0;
    rk_line_ms = 0;
}

/* 1 between on and off, and still less than 5 s since the last complete line. */
static int rk_here(void) {
    if (rk_fd_ < 0 || !rk_on_) return 0;
    long long d = rk_now_ms() - rk_line_ms;
    return d >= 0 && d < RK_LIFE_MS;
}

/* ---- parsing -------------------------------------------------------------------------------------------------- */

/* One code point from len bytes; 0 if the bytes are not valid, short or a surrogate / overlong / too large. */
static int rk_utf8(const unsigned char *s, int len, unsigned *cp) {
    if (len <= 0) return 0;
    unsigned b = s[0], v, low;
    int need;
    if (b < 0x80) { *cp = b; return 1; }
    if (b >= 0xC2 && b <= 0xDF) { need = 2; v = b & 0x1Fu; low = 0x80u; }
    else if (b >= 0xE0 && b <= 0xEF) { need = 3; v = b & 0x0Fu; low = 0x800u; }
    else if (b >= 0xF0 && b <= 0xF4) { need = 4; v = b & 0x07u; low = 0x10000u; }
    else return 0;
    if (len < need) return 0;
    for (int i = 1; i < need; i++) {
        if ((s[i] & 0xC0) != 0x80) return 0;
        v = (v << 6) | (s[i] & 0x3Fu);
    }
    if (v < low || v > 0x10FFFFu || (v >= 0xD800u && v <= 0xDFFFu)) return 0;
    *cp = v;
    return need;
}

static int rk_control(unsigned cp) {
    return cp < 0x20u || cp == 0x7Fu || (cp >= 0x80u && cp <= 0x9Fu);
}

/* t TEXT: validate all of TEXT, leave controls out, cut to 63 bytes on a character boundary. 0 if empty or bad. */
static int rk_parse_text(const char *s, int len, rk_event *ev) {
    unsigned cp;
    const unsigned char *u = (const unsigned char *)s;
    for (int i = 0; i < len;) {
        int n = rk_utf8(u + i, len - i, &cp);
        if (!n) return 0;
        i += n;
    }
    int out = 0;
    for (int i = 0; i < len;) {
        int n = rk_utf8(u + i, len - i, &cp);
        if (!rk_control(cp) && out + n <= 63) {
            memcpy(ev->text + out, s + i, (size_t)n);
            out += n;
        }
        i += n;
    }
    if (out == 0) return 0;
    ev->text[out] = 0;
    ev->type = RK_TEXT;
    ev->key = RK_K_NONE;
    ev->mods = 0;
    return 1;
}

static int rk_key_name(const char *s, int len, rk_key *key, unsigned *extra_mods) {
    static const struct { const char *name; int len; rk_key key; } names[] = {
        { "enter", 5, RK_K_ENTER }, { "tab", 3, RK_K_TAB }, { "esc", 3, RK_K_ESC },
        { "back", 4, RK_K_BACK }, { "del", 3, RK_K_DEL }, { "left", 4, RK_K_LEFT },
        { "right", 5, RK_K_RIGHT }, { "up", 2, RK_K_UP }, { "down", 4, RK_K_DOWN },
        { "home", 4, RK_K_HOME }, { "end", 3, RK_K_END }, { "pgup", 4, RK_K_PGUP },
        { "pgdn", 4, RK_K_PGDN }, { "f1", 2, RK_K_F1 }, { "f2", 2, RK_K_F2 },
        { "f3", 2, RK_K_F3 }, { "f4", 2, RK_K_F4 }, { "f5", 2, RK_K_F5 },
        { "f6", 2, RK_K_F6 }, { "f7", 2, RK_K_F7 }, { "f8", 2, RK_K_F8 },
        { "f9", 2, RK_K_F9 }, { "f10", 3, RK_K_F10 }, { "f11", 3, RK_K_F11 },
        { "f12", 3, RK_K_F12 },
    };
    *extra_mods = 0;
    for (size_t i = 0; i < sizeof names / sizeof names[0]; i++)
        if (names[i].len == len && memcmp(names[i].name, s, (size_t)len) == 0) {
            *key = names[i].key;
            return 1;
        }
    if (len == 1) {
        unsigned char c = (unsigned char)s[0];
        if (c >= 'a' && c <= 'z') { *key = (rk_key)(RK_K_A + (c - 'a')); return 1; }
        if (c >= 'A' && c <= 'Z') {
            *key = (rk_key)(RK_K_A + (c - 'A'));
            *extra_mods = RK_MOD_SHIFT;
            return 1;
        }
    }
    return 0;
}

static int rk_mods(const char *s, int len, unsigned *mods) {
    if (len == 1 && s[0] == '-') { *mods = 0; return 1; }
    if (len < 1 || len > 4) return 0;
    unsigned m = 0;
    for (int i = 0; i < len; i++) {
        unsigned b;
        switch (s[i]) {
        case 'c': b = RK_MOD_CTRL; break;
        case 'a': b = RK_MOD_ALT; break;
        case 's': b = RK_MOD_SHIFT; break;
        case 'm': b = RK_MOD_CMD; break;
        default: return 0;
        }
        if (m & b) return 0;
        m |= b;
    }
    *mods = m;
    return 1;
}

/* k NAME MODS */
static int rk_parse_key(const char *s, int len, rk_event *ev) {
    int sp = -1;
    for (int i = 0; i < len; i++) {
        if (s[i] == ' ') {
            if (sp >= 0) return 0;
            sp = i;
        }
    }
    if (sp <= 0 || sp == len - 1) return 0;
    rk_key key;
    unsigned mods, extra;
    if (!rk_key_name(s, sp, &key, &extra)) return 0;
    if (!rk_mods(s + sp + 1, len - sp - 1, &mods)) return 0;
    ev->type = RK_KEY;
    ev->key = key;
    ev->mods = mods | extra;
    ev->text[0] = 0;
    return 1;
}

/* A whole number of at most 6 digits, optional minus. Returns the length used, 0 if s does not start with one. */
static int rk_int(const char *s, int len, int *v) {
    int i = 0, neg = 0, n = 0, x = 0;
    if (i < len && s[i] == '-') neg = 1, i++;
    for (; i < len && s[i] >= '0' && s[i] <= '9'; i++, n++) {
        if (n >= 6) return 0;
        x = x * 10 + (s[i] - '0');
    }
    if (!n) return 0;
    *v = neg ? -x : x;
    return i;
}

/* m DX DY, b 1 / b 0, w DY: s is what follows the letter and its space. Nothing else may be in the line. */
static int rk_parse_mouse(char kind, const char *s, int len, rk_event *ev) {
    int a = 0, b = 0, n = rk_int(s, len, &a);
    if (!n) return 0;
    if (kind == 'm') {
        if (n >= len || s[n] != ' ') return 0;
        int n2 = rk_int(s + n + 1, len - n - 1, &b);
        if (!n2 || n + 1 + n2 != len) return 0;
        ev->type = RK_MOVE, ev->dx = a, ev->dy = b;
        return 1;
    }
    if (n != len) return 0;
    if (kind == 'b') {
        if (len != 1 || (a != 0 && a != 1)) return 0;
        ev->type = RK_BUTTON, ev->down = a;
        return 1;
    }
    ev->type = RK_WHEEL, ev->dy = a;
    return 1;
}

/* One complete line without its newline. 1 = event in ev, 0 = ignored line. State for on/off is set here. */
static int rk_parse_line(const char *s, int len, rk_event *ev) {
    memset(ev, 0, sizeof *ev);
    if (len < 0 || len > RK_MAX_LINE) return 0;
    if (len == 2 && memcmp(s, "on", 2) == 0) {
        rk_on_ = 1;
        ev->type = RK_ON;
        ev->key = RK_K_NONE;
        return 1;
    }
    if (len == 3 && memcmp(s, "off", 3) == 0) {
        rk_on_ = 0;
        ev->type = RK_OFF;
        ev->key = RK_K_NONE;
        return 1;
    }
    if (len == 1 && s[0] == '.') return 0;
    if (len >= 2 && s[0] == 't' && s[1] == ' ') return rk_parse_text(s + 2, len - 2, ev);
    if (len >= 2 && s[0] == 'k' && s[1] == ' ') return rk_parse_key(s + 2, len - 2, ev);
    if (len >= 3 && (s[0] == 'm' || s[0] == 'b' || s[0] == 'w') && s[1] == ' ') return rk_parse_mouse(s[0], s + 2, len - 2, ev);
    return 0;
}

/* Drop n bytes from the front of the read buffer. */
static void rk_take(int n) {
    if (n >= rk_buf_len) { rk_buf_len = 0; return; }
    memmove(rk_buf_, rk_buf_ + n, (size_t)(rk_buf_len - n));
    rk_buf_len -= n;
}

/* Answer only after the app has consumed everything ahead of this probe.
 * O_RDWR prevents SIGPIPE if ssh disappears; a full or missing pipe means no reply. */
static void rk_reply(const char *s, int len) {
    if (len != 18 || s[1] != ' ') return;
    for (int i = 2; i < len; i++)
        if (!((s[i] >= '0' && s[i] <= '9') || (s[i] >= 'a' && s[i] <= 'f'))) return;
    char path[192];
    snprintf(path, sizeof path, "%s.ack", rk_path_);
    struct stat st;
    if (lstat(path, &st) != 0 || !S_ISFIFO(st.st_mode)) return;
    int fd = open(path, O_RDWR | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return;
    if (fstat(fd, &st) == 0 && S_ISFIFO(st.st_mode))
        (void)write(fd, s, (size_t)len + 1); /* include the newline */
    close(fd);
}

/* 1 = event, 0 = none complete or readable now. */
static int rk_next(rk_event *ev) {
    if (rk_fd_ < 0 || !ev) return 0;
    for (;;) {
        int nl = -1;
        for (int i = 0; i < rk_buf_len; i++)
            if (rk_buf_[i] == '\n') { nl = i; break; }
        if (nl >= 0) {
            int was_discard = rk_discard;
            int len = nl;
            if (!was_discard && len > 0 && rk_buf_[0] == '?') {
                rk_reply(rk_buf_, len);
                rk_take(nl + 1);
                continue;
            }
            if (len > 0) rk_line_ms = rk_now_ms(); /* probes and empty lines never renew "on" */
            if (!was_discard && len <= RK_MAX_LINE) {
                rk_event one;
                int got = rk_parse_line(rk_buf_, len, &one);
                if (got && !rk_on_ && one.type != RK_OFF) { /* this app opened after "on": the line itself stays for the next call */
                    memset(ev, 0, sizeof *ev);
                    ev->type = RK_ON, rk_on_ = 1;
                    return 1;
                }
                rk_take(nl + 1);
                rk_discard = 0;
                if (got) { *ev = one; return 1; }
            } else {
                rk_take(nl + 1);
                rk_discard = 0;
            }
            continue;
        }
        if (!rk_discard && rk_buf_len > RK_MAX_LINE) {
            rk_buf_len = 0;
            rk_discard = 1;
        }
        if (rk_buf_len == (int)sizeof rk_buf_) rk_buf_len = 0; /* only a discarding line can fill it */
        ssize_t r = read(rk_fd_, rk_buf_ + rk_buf_len, sizeof rk_buf_ - (size_t)rk_buf_len);
        if (r > 0) { rk_buf_len += (int)r; continue; }
        if (r == 0) return 0;
        if (errno == EINTR) continue;
        return 0; /* EAGAIN: nothing more now */
    }
}

/* ---- rk_bytes: what xterm sends for a key event --------------------------------------------------------------- */

/* Puts len bytes if they fit in n (no NUL is added); returns len, or 0 if n is too small. */
static int rk_put(const char *seq, int len, char *out, int n) {
    if (len <= 0 || n < len) return 0;
    memcpy(out, seq, (size_t)len);
    return len;
}

static int rk_num(char *b, int v) {
    if (v >= 10) { b[0] = (char)('0' + v / 10); b[1] = (char)('0' + v % 10); return 2; }
    b[0] = (char)('0' + v);
    return 1;
}

/* xterm modifier parameter: 1 + Shift(1) + Alt(2) + Ctrl(4). Cmd has no terminal meaning and is ignored (on a letter it cancels the key). */
static int rk_mod_param(unsigned mods) {
    int m = 1;
    if (mods & RK_MOD_SHIFT) m += 1;
    if (mods & RK_MOD_ALT) m += 2;
    if (mods & RK_MOD_CTRL) m += 4;
    return m;
}

/* CSI code ; mod ~ */
static int rk_tilde(char *b, int code, int param) {
    int n = 0;
    b[n++] = 27;
    b[n++] = '[';
    n += rk_num(b + n, code);
    if (param > 1) { b[n++] = ';'; n += rk_num(b + n, param); }
    b[n++] = '~';
    return n;
}

/* CSI 1 ; mod <final> for arrows / Home / End when a modifier is down. */
static int rk_csi_mod(char *b, int param, char final) {
    int n = 0;
    b[n++] = 27;
    b[n++] = '[';
    b[n++] = '1';
    b[n++] = ';';
    n += rk_num(b + n, param);
    b[n++] = final;
    return n;
}

/* F1..F4: SS3 P..S with no modifier; CSI 1 ; mod P..S with one. */
static int rk_fkey(char *b, char final, int param) {
    if (param > 1) return rk_csi_mod(b, param, final);
    b[0] = 27;
    b[1] = 'O';
    b[2] = final;
    return 3;
}

/* Arrow or Home/End: normal uses app_cursor (SS3), a modifier always gives CSI 1 ; mod <final>. */
static int rk_cursor(char *b, char final, int param, int app_cursor) {
    if (param > 1) return rk_csi_mod(b, param, final);
    int n = 0;
    b[n++] = 27;
    b[n++] = app_cursor ? 'O' : '[';
    b[n++] = final;
    return n;
}

static int rk_bytes(const rk_event *ev, char *out, int n, int app_cursor) {
    if (!ev || !out || n <= 0) return 0;
    char b[32];
    int len = 0;
    int param = rk_mod_param(ev->mods);
    if (ev->type == RK_TEXT) {
        size_t l = 0;
        while (l < sizeof ev->text && ev->text[l]) l++;
        if (l > (size_t)n) return 0;
        if (l) memcpy(out, ev->text, l);
        return (int)l;
    }
    if (ev->type != RK_KEY) return 0;
    if (ev->key >= RK_K_A && ev->key <= RK_K_Z) {
        if (ev->mods & RK_MOD_CMD) return 0; /* Cmd+C and the like are the Mac's menu, not a terminal's key */
        int letter = ev->key - RK_K_A;
        char c;
        if (ev->mods & RK_MOD_CTRL) c = (char)(1 + letter);
        else if (ev->mods & RK_MOD_SHIFT) c = (char)('A' + letter);
        else c = (char)('a' + letter);
        if (ev->mods & RK_MOD_ALT) b[len++] = 27;
        b[len++] = c;
        return rk_put(b, len, out, n);
    }
    switch (ev->key) {
    case RK_K_ENTER:
        if (ev->mods & RK_MOD_ALT) b[len++] = 27;
        b[len++] = '\r';
        return rk_put(b, len, out, n);
    case RK_K_ESC:
        if (ev->mods & RK_MOD_ALT) b[len++] = 27;
        b[len++] = 27;
        return rk_put(b, len, out, n);
    case RK_K_TAB:
        if (ev->mods & RK_MOD_ALT) b[len++] = 27;
        if (ev->mods & RK_MOD_SHIFT) {
            b[len++] = 27; b[len++] = '['; b[len++] = 'Z';
        } else {
            b[len++] = '\t';
        }
        return rk_put(b, len, out, n);
    case RK_K_BACK:
        if (ev->mods & RK_MOD_ALT) b[len++] = 27;
        b[len++] = (ev->mods & RK_MOD_CTRL) ? '\b' : 127;
        return rk_put(b, len, out, n);
    case RK_K_LEFT: case RK_K_RIGHT: case RK_K_UP: case RK_K_DOWN: case RK_K_HOME: case RK_K_END: {
        char final = 'A';
        switch (ev->key) {
        case RK_K_LEFT: final = 'D'; break;
        case RK_K_RIGHT: final = 'C'; break;
        case RK_K_UP: final = 'A'; break;
        case RK_K_DOWN: final = 'B'; break;
        case RK_K_HOME: final = 'H'; break;
        default: final = 'F'; break;
        }
        len = rk_cursor(b, final, param, app_cursor);
        return rk_put(b, len, out, n);
    }
    case RK_K_DEL: len = rk_tilde(b, 3, param); return rk_put(b, len, out, n);
    case RK_K_PGUP: len = rk_tilde(b, 5, param); return rk_put(b, len, out, n);
    case RK_K_PGDN: len = rk_tilde(b, 6, param); return rk_put(b, len, out, n);
    case RK_K_F1: len = rk_fkey(b, 'P', param); return rk_put(b, len, out, n);
    case RK_K_F2: len = rk_fkey(b, 'Q', param); return rk_put(b, len, out, n);
    case RK_K_F3: len = rk_fkey(b, 'R', param); return rk_put(b, len, out, n);
    case RK_K_F4: len = rk_fkey(b, 'S', param); return rk_put(b, len, out, n);
    case RK_K_F5: len = rk_tilde(b, 15, param); return rk_put(b, len, out, n);
    case RK_K_F6: len = rk_tilde(b, 17, param); return rk_put(b, len, out, n);
    case RK_K_F7: len = rk_tilde(b, 18, param); return rk_put(b, len, out, n);
    case RK_K_F8: len = rk_tilde(b, 19, param); return rk_put(b, len, out, n);
    case RK_K_F9: len = rk_tilde(b, 20, param); return rk_put(b, len, out, n);
    case RK_K_F10: len = rk_tilde(b, 21, param); return rk_put(b, len, out, n);
    case RK_K_F11: len = rk_tilde(b, 23, param); return rk_put(b, len, out, n);
    case RK_K_F12: len = rk_tilde(b, 24, param); return rk_put(b, len, out, n);
    default: return 0;
    }
}

#endif
