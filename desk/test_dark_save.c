/* Repair 6: sh_dark_put_file treats fsync/write/close/rename failures as failure, keeps the old file.
 * cc -std=gnu11 -Wall -Wextra -Wno-unused-function -I desk -o test_dark_save desk/test_dark_save.c && ./test_dark_save DIR */
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
static int fsync_ok;
static int test_fsync(int fd) { (void)fd; if (fsync_ok) return 0; errno = EIO; return -1; }
#define fsync test_fsync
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
    if (argc != 2) { fprintf(stderr, "usage: test_dark_save DIR\n"); return 2; }
    char path[512], tmp[520];
    snprintf(path, sizeof path, "%s/dark", argv[1]);
    snprintf(tmp, sizeof tmp, "%s/dark.new", argv[1]);
    put(path, "old\n");
    fsync_ok = 0;
    sh_dark_put_file(path, 1);
    check("a failed fsync keeps the old saved file", !strcmp(get(path), "old\n"));
    check("a failed fsync leaves no dark.new", access(tmp, F_OK) != 0);
    fsync_ok = 1;
    sh_dark_put_file(path, 1);
    check("a normal save writes 1", !strcmp(get(path), "1\n"));
    check("a normal save leaves no dark.new", access(tmp, F_OK) != 0);
    printf("%d checks, %d failed\n", checks, fails);
    return fails != 0;
}
