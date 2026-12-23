/* campus.c: see campus.h. */
#include "campus.h"
#include "rules.h"
#include "store.h"
#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <unistd.h>

const char CAMPUS_NO_HOST[] = "fw.example";

/* ---- the file: one flat JSON object. Strings and true/false are read, other values of keys we do not know are skipped; anything else makes the file "broken" ---- */
static const char *skip(const char *p) { return p + strspn(p, " \t\r\n"); }
static int digits(const char *p, unsigned *v) { /* four hex digits */
    *v = 0;
    for (int i = 0; i < 4; i++) {
        const char *d = p[i] ? strchr("0123456789abcdef", p[i] | 0x20) : 0;
        if (!d || !*d) return 0;
        *v = *v << 4 | (unsigned)(d - "0123456789abcdef");
    }
    return 1;
}
static size_t utf8(unsigned cp, char *out) { /* the bytes of one letter */
    if (cp < 0x80) { out[0] = (char)cp; return 1; }
    size_t n = cp < 0x800 ? 2 : cp < 0x10000 ? 3 : 4;
    for (size_t i = n; i-- > 1; cp >>= 6) out[i] = (char)(0x80 | (cp & 0x3f));
    out[0] = (char)(((0xf00 >> n) & 0xff) | cp);
    return n;
}
static const char *text_of(const char *p, char *out, size_t room) { /* a JSON string into out; 0 if it is cut, too long, or holds a lone half of a pair */
    size_t n = 0;
    if (*p++ != '"') return 0;
    for (; *p != '"'; p++) {
        unsigned cp = (unsigned char)*p;
        if (cp < 32 || n + 4 >= room) return 0;
        if (cp != '\\') { out[n++] = *p; continue; } /* what is not an escape is UTF-8 already */
        static const char NAMED[] = "\"\\/bfnrt", MEANS[] = "\"\\/\b\f\n\r\t";
        const char *named = p[1] ? strchr(NAMED, p[1]) : 0;
        unsigned low;
        if (named) cp = (unsigned char)MEANS[named - NAMED], p++;
        else if (p[1] == 'u' && digits(p + 2, &cp) && cp && (cp < 0xdc00 || cp >= 0xe000)) {
            p += 5;
            if (cp >= 0xd800 && cp < 0xdc00) { /* the first half of a pair: the second must follow */
                if (p[1] != '\\' || p[2] != 'u' || !digits(p + 3, &low) || low < 0xdc00 || low >= 0xe000) return 0;
                cp = 0x10000 + ((cp - 0xd800) << 10) + (low - 0xdc00), p += 6;
            }
        } else return 0;
        n += utf8(cp, out + n);
    }
    out[n] = 0;
    return p + 1;
}
static void defaults(campus_conf *c) { memset(c, 0, sizeof *c), strcpy(c->host, CAMPUS_NO_HOST); }
int campus_parse(campus_conf *c, const char *p) {
    static const char *const keys[] = {"ssid", "user", "password", "host", "pin"};
    defaults(c);
    if (*(p = skip(p)) != '{') return 0;
    for (p = skip(p + 1); *p != '}'; p = skip(p)) {
        char key[32], value[256];
        if (!(p = text_of(p, key, sizeof key)) || *(p = skip(p)) != ':') return 0;
        p = skip(p + 1);
        char *to[5] = {c->ssid, c->user, c->pass, c->host, c->pin};
        size_t room[5] = {sizeof c->ssid, sizeof c->user, sizeof c->pass, sizeof c->host, sizeof c->pin};
        int which = -1;
        for (int i = 0; i < 5; i++) if (!strcmp(key, keys[i])) which = i;
        if (*p == '"') {
            if (!(p = text_of(p, value, sizeof value)) || (which >= 0 && strlen(value) >= room[which])) return 0;
            if (which >= 0) strcpy(to[which], value);
        } else if (!strncmp(p, "true", 4) || !strncmp(p, "false", 5)) {
            if (!strcmp(key, "on")) c->on = *p == 't';
            p += *p == 't' ? 4 : 5;
        } else if (!strncmp(p, "null", 4)) p += 4;
        else if (strspn(p, "+-.0123456789eE")) p += strspn(p, "+-.0123456789eE");
        else return 0;
        if (*(p = skip(p)) == ',') { if (*(p = skip(p + 1)) == '}') return 0; }
        else if (*p != '}') return 0;
    }
    return !*skip(p + 1);
}
static char *put(char *o, const char *s) { /* a string, quoted */
    *o++ = '"';
    for (; *s; s++) {
        if (*s == '"' || *s == '\\') *o++ = '\\', *o++ = *s;
        else if ((unsigned char)*s < 32) o += snprintf(o, 7, "\\u%04x", *s);
        else *o++ = *s;
    }
    return *o++ = '"', o;
}
size_t campus_format(const campus_conf *c, char *out, size_t room) {
    char big[4608], *o = stpcpy(big, c->on ? "{\"on\": true, \"ssid\": " : "{\"on\": false, \"ssid\": ");
    const char *name[4] = {", \"user\": ", ", \"password\": ", ", \"host\": ", ", \"pin\": "}, *value[4] = {c->user, c->pass, c->host, c->pin};
    o = put(o, c->ssid);
    for (int i = 0; i < 4; i++) o = put(stpcpy(o, name[i]), value[i]);
    o = stpcpy(o, "}\n");
    size_t n = (size_t)(o - big);
    if (n < room) memcpy(out, big, n + 1);
    wipe(big, sizeof big);
    return n < room ? n : 0;
}
void campus_load(campus_conf *c, const campus_paths *p) {
    char buf[2048];
    defaults(c);
    FILE *f = fopen(p->settings, "r");
    if (!f) { c->bad = errno != ENOENT; return; }
    size_t n = fread(buf, 1, sizeof buf - 1, f);
    int big = fgetc(f) != EOF;
    fclose(f);
    buf[n] = 0;
    if (big || strlen(buf) != n || !campus_parse(c, buf)) defaults(c), c->bad = 1;
    wipe(buf, sizeof buf);
}
static void poke(const campus_paths *p) { /* a datagram to the socket of the service: it looks at the settings and the network now. Nobody listening is no harm */
    struct sockaddr_un to = {.sun_family = AF_UNIX};
    if (snprintf(to.sun_path, sizeof to.sun_path, "%s.wake", p->state) >= (int)sizeof to.sun_path) return;
    int fd = socket(AF_UNIX, SOCK_DGRAM, 0);
    if (fd < 0) return;
    sendto(fd, "x", 1, MSG_DONTWAIT, (struct sockaddr *)&to, sizeof to);
    close(fd);
}
int campus_save(campus_conf *c, const campus_paths *p) {
    char out[4608], bad[260];
    size_t n = campus_format(c, out, sizeof out);
    int good = n > 0;
    if (good && c->bad) { /* the broken file is not lost */
        snprintf(bad, sizeof bad, "%s.bad", p->settings);
        if (!access(bad, F_OK)) snprintf(bad, sizeof bad, "%s.bad.%lld", p->settings, (long long)time(0));
        if (rename(p->settings, bad) && errno != ENOENT) good = 0; else c->bad = 0;
    }
    good = good && store_write(p->settings, out, n, 0600);
    wipe(out, sizeof out);
    if (good) poke(p);
    return good;
}

/* ---- the service ---- */
int campus_running(const campus_paths *p) {
    char lock[260];
    snprintf(lock, sizeof lock, "%s.lock", p->state);
    int fd = open(lock, O_RDONLY), held = 0;
    if (fd >= 0) held = flock(fd, LOCK_SH | LOCK_NB) < 0 && errno == EWOULDBLOCK, close(fd);
    return held;
}
void campus_start(const campus_paths *p) {
    if (campus_running(p)) { poke(p); return; }
    pid_t pid = fork();
    if (pid == 0) { /* its own session, and no file of ours */
        if (setsid() < 0 || (pid = fork()) < 0) _exit(127);
        if (pid) _exit(0);
        for (int i = 3; i < 256; i++) close(i);
        int null = open("/dev/null", O_RDWR);
        if (null < 0 || dup2(null, 0) < 0 || dup2(null, 1) < 0 || dup2(null, 2) < 0) _exit(127);
        execlp("python3", "python3", p->program, "--config", p->settings, "--state", p->state, "--log", p->log, (char *)0);
        _exit(127);
    }
    if (pid > 0) waitpid(pid, 0, 0);
}
int campus_ask_now(const campus_paths *p) {
    char file[260], dir[260];
    snprintf(file, sizeof file, "%s.now", p->state), snprintf(dir, sizeof dir, "%s", p->state);
    char *slash = strrchr(dir, '/');
    if (slash) *slash = 0, mkdir(dir, 0755);
    int fd = open(file, O_WRONLY | O_CREAT, 0600);
    if (fd < 0) return 0;
    close(fd);
    campus_start(p);
    return 1;
}
int campus_state(const campus_paths *p, char shown[96]) {
    char line[96] = "";
    FILE *f = fopen(p->state, "r");
    if (f) { if (!fgets(line, sizeof line, f)) line[0] = 0; fclose(f); }
    line[strcspn(line, "\r\n")] = 0;
    if (!strcmp(line, shown)) return 0;
    strcpy(shown, line);
    return 1;
}
const char *campus_badcert(const char *s) { return !strncmp(s, "badcert ", 8) && strlen(s + 8) == 64 && strspn(s + 8, "0123456789abcdef") == 64 ? s + 8 : 0; }
const char *campus_words(const campus_conf *c, const campus_paths *p, const char *state, time_t asked, char *out, size_t room) {
    char word[32] = "";
    long long until = 0;
    sscanf(state, "%31s %lld", word, &until);
    if (!c->on) return "Off";
    if (!*word || !strcmp(word, "off")) return time(0) - asked >= 10 && !campus_running(p) ? "The login service did not start." : "Starting...";
    if (!strcmp(word, "away")) return "This is not that network.";
    if (!strcmp(word, "online")) return "Online. The Kindle did not need to log in.";
    if (!strcmp(word, "trying")) return "Logging in...";
    if (!strcmp(word, "refused")) return "The login was refused. Trying again.";
    if (!strcmp(word, "stopped")) return "Stopped. Check the password.";
    if (!strcmp(word, "unclear")) return "The login page was not understood.";
    if (!strcmp(word, "badcert")) return "The page's certificate is not known.";
    if (!strcmp(word, "unsafe")) return "Nothing was sent: the login page is on another server, or is not encrypted.";
    if (!strcmp(word, "noanswer")) return "No answer from the login page.";
    if (strcmp(word, "in")) return "Unknown state.";
    time_t t = (time_t)until;
    struct tm tm;
    if (until <= 0 || !localtime_r(&t, &tm)) return "Logged in.";
    snprintf(out, room, "Logged in until %02d:%02d.", tm.tm_hour, tm.tm_min);
    return out;
}
const char *campus_why_not(const campus_conf *c) {
    return !*c->ssid ? "Join the campus Wi-Fi first, then choose it here." : !*c->user ? "Enter the user name first." : !*c->pass ? "Enter the password first." :
           !*c->host || !strcmp(c->host, CAMPUS_NO_HOST) ? "Enter the login server first." : 0;
}
