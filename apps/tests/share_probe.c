/* Small C probe for apps/share.h, used by apps/tests/test_share_contract.py.
 *
 * share.h reads SHARE_DIR, SHARE_PORT and SHARE_ROOT from the environment;
 * the test sets them for the probe before it runs.
 *
 * stdin is a sequence of calls: five fields, each a 4-byte big-endian length
 * and that many bytes: op, a, b, c, d.
 *   op = "text": share_text(a, b, c, d) = (app, title, from, text)
 *   op = "file": share_file(a, b, c, d) = (app, path, title, from)
 * Each call prints one line: rc INT ms MILLISECONDS pid PID toast TEXT
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include "share.h"

static int read_exact(void *buf, size_t n)
{
    unsigned char *p = (unsigned char *)buf;
    size_t off = 0;
    while (off < n) {
        size_t r = fread(p + off, 1, n - off, stdin);
        if (r == 0)
            return off == 0 ? 0 : -1;
        off += r;
    }
    return 1;
}

static char *read_field(void)
{
    unsigned char hdr[4];
    int r = read_exact(hdr, sizeof hdr);
    if (r <= 0)
        return NULL;
    uint32_t n = ((uint32_t)hdr[0] << 24) | ((uint32_t)hdr[1] << 16) |
                 ((uint32_t)hdr[2] << 8) | (uint32_t)hdr[3];
    if (n > (1u << 26))
        return NULL;
    char *s = (char *)malloc((size_t)n + 1);
    if (!s) {
        fputs("probe: out of memory\n", stderr);
        exit(2);
    }
    if (n && read_exact(s, n) != 1) {
        free(s);
        return NULL;
    }
    s[n] = '\0';
    return s;
}

static double now_ms(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec * 1000.0 + (double)ts.tv_nsec / 1000000.0;
}

int main(void)
{
    for (;;) {
        char *op = read_field();
        if (!op)
            break;
        char *a = read_field();
        char *b = read_field();
        char *c = read_field();
        char *d = read_field();
        if (!a || !b || !c || !d) {
            free(op); free(a); free(b); free(c); free(d);
            break;
        }
        int rc;
        double t0 = now_ms();
        if (strcmp(op, "text") == 0)
            rc = share_text(a, b, c, d);
        else if (strcmp(op, "file") == 0)
            rc = share_file(a, b, c, d);
        else
            rc = -99;
        double t1 = now_ms();
        printf("rc %d ms %.3f pid %ld toast %s\n", rc, t1 - t0, (long)getpid(), share_toast(rc));
        fflush(stdout);
        free(op); free(a); free(b); free(c); free(d);
    }
    return 0;
}
