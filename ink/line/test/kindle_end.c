/* The Kindle's end alone, for the tests: commands on stdin, one line a time; what happens on stdout. Options: PORT STATE FILES [speed of the clock].
 * put CH NAME PATH TEXT ("-": none) | say CH TYPE BYTES | key TEXT | slow N (film: take only N bytes a turn, -1 all) | ping | quit
 * Keys are sent back at once (channel 1), so that the other end can measure how long they took. Film pictures are counted. */
#define _GNU_SOURCE
#include "../line.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <sys/resource.h>

static struct { line l; double speed; long long film, owed; int slow, films; } M;
static const char *EV[] = { "join", "here", "away", "kept", "progress", "sent", "failed", "waits", "got", "other" };
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return ((double)t.tv_sec * 1e3 + (double)t.tv_nsec / 1e6) * M.speed; }
static void event(void *me, const line_event *e) { (void)me; if (e->what != LINE_PROGRESS || getenv("PROGRESS")) printf("%s %016llx %d %d %.0f %.0f |%s|%s\n", EV[e->what], (unsigned long long)e->id, e->channel, e->coming, e->done, e->size, e->name, e->path); }
static int got(void *me, int ch, int type, const uint8_t *d, int n, int more) {
    (void)me;
    if (ch == LINE_FILM) { M.film += n; if (!more) M.films++; if (M.slow >= 0) { M.owed += n + 4; return 0; } return 1; }
    if (ch == LINE_KEYS) line_say(&M.l, LINE_KEYS, type, d, n);
    else if (ch == LINE_ASK) printf("piece %016llx %u |%.*s|\n", (unsigned long long)get64(d), get32(d + 8), n - 12, (const char *)d + 12);
    else printf("live %d %d %d %d\n", ch, type, n, more);
    return 1;
}
int main(int argc, char **argv) {
    if (argc < 4) return 2;
    M.speed = argc > 4 ? atof(argv[4]) : 1; M.slow = -1;
    setvbuf(stdout, 0, _IOLBF, 0);
    line_rules r = { 0, got, event, atoi(argv[1]), argv[2], argv[3], getenv("LINE_LINK") };
    if (line_open(&M.l, &r, now())) { puts("no line"); return 1; }
    puts("open");
    static char in[70000]; int have = 0;
    for (;;) {
        struct pollfd p[5]; int n = line_fds(&M.l, p);
        double w = (line_next(&M.l) - now()) / M.speed; if (M.owed && w > 5) w = 5;
        p[n] = (struct pollfd){ 0, POLLIN, 0 };
        poll(p, (nfds_t)n + 1, w > 1e6 ? -1 : w < 0 ? 0 : (int)w + 1);
        if (p[n].revents) {
            ssize_t k = read(0, in + have, sizeof in - 1 - (size_t)have);
            if (k <= 0) break;
            have += (int)k; in[have] = 0;
            for (char *e; (e = strchr(in, '\n'));) {
                static char a[3][700], text[66000]; int ch, type, size; *e = 0;
                if (sscanf(in, "put %d %699s %699s %65999[^\n]", &ch, a[0], a[1], text) == 4) {
                    for (char *c = a[1]; *c; c++) if (*c == 1) *c = ' ';
                    uint64_t id = line_put(&M.l, ch, a[0], strcmp(text, "-") ? text : 0, strcmp(text, "-") ? (int)strlen(text) : 0, strcmp(a[1], "-") ? a[1] : 0);
                    printf("id %016llx\n", (unsigned long long)id);
                } else if (sscanf(in, "say %d %d %d", &ch, &type, &size) == 3) printf("said %d\n", line_say(&M.l, ch, type, text, size));
                else if (sscanf(in, "slow %d", &M.slow) == 1) {}
                else if (!strcmp(in, "ping")) line_ping(&M.l, now());
                else if (!strncmp(in, "ring ", 5)) printf("said %d\n", line_say(&M.l, LINE_STATE, 3, in + 5, (int)strlen(in + 5))); /* a timer rings */
                else if (!strncmp(in, "rest ", 5)) line_rest(&M.l, atoi(in + 5));
                else if (!strcmp(in, "stat")) { struct rusage u; getrusage(RUSAGE_SELF, &u); printf("stat %lld %d %.0f %.3f %ld\n", M.film, M.films, (double)M.l.c.window, M.l.c.base, (long)u.ru_maxrss); }
                else if (!strcmp(in, "quit")) { line_close(&M.l); return 0; }
                have -= (int)(e + 1 - in); memmove(in, e + 1, (size_t)have + 1);
            }
        }
        if (M.owed && M.slow) { long long k = M.slow < 0 || M.owed < M.slow ? M.owed : M.slow; M.owed -= k; line_took(&M.l, LINE_FILM, (int)k - 4); }
        line_turn(&M.l, now());
    }
    line_close(&M.l);
    return 0;
}
