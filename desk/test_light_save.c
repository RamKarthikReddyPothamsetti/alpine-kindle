/* Repair 5: sh_file_put_int writes a temp file, checks all writes and renames; a full disk keeps the old file.
 * cc -std=gnu11 -Wall -Wextra -Wno-unused-function -I desk -o test_light_save desk/test_light_save.c && ./test_light_save DIR */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <signal.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <unistd.h>
#include "shell.h"

static void sh_host_refresh_rows(int a, int b, const char *c) { (void)a; (void)b; (void)c; }
static void sh_host_flash(void) {}
static void sh_host_repaint(int a, int b) { (void)a; (void)b; }
static void sh_host_covers(int a, int b) { (void)a; (void)b; }
static void sh_host_uncover(void) {}
static void sh_host_closed(double a, int b, int c) { (void)a; (void)b; (void)c; }
static void sh_host_sleep(int a) { (void)a; }
static void sh_host_leave(int a) { (void)a; }

static int checks, fails;
static void check(const char *name, int ok) {
    checks++;
    if (!ok) fails++, printf("FAIL %s\n", name);
}
static void put(const char *path, const char *s) {
    FILE *f = fopen(path, "w");
    if (f) fputs(s, f), fclose(f);
}
static char *get(const char *path) {
    static char b[64];
    FILE *f = fopen(path, "rb");
    size_t n = f ? fread(b, 1, sizeof b - 1, f) : 0;
    if (f) fclose(f);
    b[n] = 0;
    return b;
}
int main(int argc, char **argv) {
    if (argc != 2) { fprintf(stderr, "usage: test_light_save DIR\n"); return 2; }
    char path[512], tmp[520];
    snprintf(path, sizeof path, "%s/light", argv[1]);
    snprintf(tmp, sizeof tmp, "%s/light.new", argv[1]);
    put(path, "3238\n");
    struct rlimit old;
    getrlimit(RLIMIT_FSIZE, &old);
    signal(SIGXFSZ, SIG_IGN);
    struct rlimit lim = old;
    lim.rlim_cur = 3;
    setrlimit(RLIMIT_FSIZE, &lim);
    sh_file_put_int(path, 4095);
    setrlimit(RLIMIT_FSIZE, &old);
    check("a failed save keeps the old 3238 value", !strcmp(get(path), "3238\n"));
    check("a failed save leaves no light.new", access(tmp, F_OK) != 0);
    sh_file_put_int(path, 2048);
    check("a normal save writes the new value", !strcmp(get(path), "2048\n"));
    check("a normal save leaves no light.new", access(tmp, F_OK) != 0);
    printf("%d checks, %d failed\n", checks, fails);
    return fails != 0;
}
