/* store_test.c: the files of Sketch without Ink: what a drawing file holds, and that no call that fails, no full drive and no kill leaves anything half.
 *   store_test            the checks; ends with "N checks, M failed"
 *   store_test loop DIR   saves one drawing again and again, each time another one, until it is killed (store_kill.py)  */
#include "store.h"
#include "canvas.h"
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static int checks, failed;
#define CHECK(good, ...) do { checks++; if (!(good)) { failed++; printf("FAILED: " __VA_ARGS__), puts(""); } } while (0)
static const size_t ALL = (size_t)CANVAS_W * CANVAS_H;

/* A watch that fails the n-th call with this name. */
typedef struct { const char *call; int at, count, answer; } fault;
static int watch(void *me, const char *call) { fault *f = me; return !strcmp(call, f->call) && ++f->count == f->at ? f->answer : 0; }

static void picture(uint8_t *d, int seed) { /* something with lines and greys in it */
    memset(d, 255, ALL);
    for (int i = 0; i < 40; i++) for (int x = 50; x < 1000; x++) d[(long)(100 + 30 * i + seed % 17) * CANVAS_W + x] = (uint8_t)(i * 6 + seed);
}
static int files_in(const char *dir, const char *tail) {
    int n = 0;
    DIR *d = opendir(dir);
    for (struct dirent *e; d && (e = readdir(d));) { size_t l = strlen(e->d_name), t = strlen(tail); n += l >= t && !strcmp(e->d_name + l - t, tail); }
    if (d) closedir(d);
    return n;
}
static int same(const char *a, const char *b) {
    uint8_t x[1 << 16], y[1 << 16];
    int fa = open(a, O_RDONLY), fb = open(b, O_RDONLY), good = fa >= 0 && fb >= 0;
    for (ssize_t n, m; good && (n = read(fa, x, sizeof x)) > 0;) good = (m = read(fb, y, sizeof y)) == n && !memcmp(x, y, (size_t)n);
    if (fa >= 0) close(fa);
    if (fb >= 0) close(fb);
    return good;
}

int main(int argc, char **argv) {
    static store st;
    uint8_t *a = malloc(ALL), *b = malloc(ALL), *small = malloc(68 * 84);
    st = (store){.work = malloc(STORE_WORK), .room = STORE_WORK};
    kit_open("");
    if (argc > 2 && !strcmp(argv[1], "loop")) { /* until a kill */
        for (int i = 0;; i++) { picture(a, i % 5), st.watch = 0; if (store_save(&st, argv[2], "d.ink", a, 1700000000 + i % 5, 0)) return 1; }
    }
    char dir[] = "/tmp/storeXXXXXX";
    if (!mkdtemp(dir)) return 2;
    char path[400], saved[400];
    snprintf(path, sizeof path, "%s/a.ink", dir), snprintf(saved, sizeof saved, "%s/a.keep", dir);

    picture(a, 1);
    CHECK(!store_save(&st, dir, "a.ink", a, 1700000123, 0), "a drawing is saved");
    store_item it;
    CHECK(!store_load(&st, dir, "a.ink", b, &it) && !memcmp(a, b, ALL) && it.time == 1700000123 && !it.flags && !strcmp(it.file, "a.ink"), "and read again, dot for dot, with its time");
    { /* the picture for the gallery is what one gets from the whole drawing */
        static unsigned dark[68 * 84];
        int good = !store_picture(&st, dir, "a.ink", small, 68, 84), some = 0;
        memset(dark, 0, sizeof dark);
        for (int y = 0; y < CANVAS_H; y++) for (int x = 0; x < CANVAS_W; x++) dark[y * 84 / CANVAS_H * 68 + x * 68 / CANVAS_W] += 255u - a[(long)y * CANVAS_W + x];
        for (int i = 0; i < 68 * 84; i++) { const unsigned v = dark[i] * 2 / ((CANVAS_W / 68) * (CANVAS_H / 84)); good &= small[i] == 255 - (v > 255 ? 255 : v), some += small[i] < 255; }
        CHECK(good && some > 20, "its picture for the gallery: %d dots of it are not white", some);
        CHECK(store_picture(&st, dir, "none.ink", small, 68, 84) == ENOENT && small[0] == 255, "one that is not there: white");
        char cut[400];
        snprintf(cut, sizeof cut, "%s/cut.ink", dir);
        long n = store_get(path, st.work, st.room);
        int fd = open(cut, O_WRONLY | O_CREAT | O_TRUNC, 0644);
        CHECK(n > 900 && write(fd, st.work, (size_t)n / 2) == n / 2 && !close(fd) && store_picture(&st, dir, "cut.ink", small, 68, 84) == EBADMSG && small[68 * 84 - 1] == 255, "half a file: white");
        remove(cut);
    }
    struct stat s;
    CHECK(!stat(path, &s) && s.st_size < 400000, "a drawing of lines is small: %lld bytes", (long long)s.st_size);
    memset(a, 255, ALL);
    store_save(&st, dir, "w.ink", a, 5, STORE_OLD), snprintf(saved, sizeof saved, "%s/w.ink", dir);
    CHECK(!stat(saved, &s) && s.st_size < 40000, "a white page is small: %lld bytes", (long long)s.st_size);
    CHECK(!store_load(&st, dir, "w.ink", b, &it) && it.flags == STORE_OLD, "with its flag");

    /* what is wrong with a file is found, never trusted */
    picture(a, 2), store_save(&st, dir, "c.ink", a, 7, 0);
    char c[400];
    snprintf(c, sizeof c, "%s/c.ink", dir);
    long n = store_get(c, st.work, st.room);
    for (int what = 0; what < 6; what++) {
        uint8_t *w = malloc((size_t)n + 1);
        memcpy(w, st.work, (size_t)n);
        long len = n;
        if (what == 0) len = n - 1;                        /* cut short */
        if (what == 1) len = 20;                           /* header only */
        if (what == 2) w[n / 2] ^= 1;                      /* one bit */
        if (what == 3) w[0] = 'X';                         /* not ours */
        if (what == 4) w[8] = 0;                           /* another size */
        if (what == 5) w[n - 1] ^= 0x80;                   /* the check number */
        char bad[400];
        snprintf(bad, sizeof bad, "%s/bad.ink", dir);
        int fd = open(bad, O_WRONLY | O_CREAT | O_TRUNC, 0644);
        if (write(fd, w, (size_t)len) != len) return 3;
        close(fd), free(w);
        int r = store_load(&st, dir, "bad.ink", b, 0);
        CHECK(r == EBADMSG, "a file that is wrong in way %d is not opened (%d)", what, r);
    }
    CHECK(store_load(&st, dir, "nothing.ink", b, 0) == ENOENT, "a file that is not there says so");

    /* every call that can fail: the old file stays, and nothing is left beside it */
    picture(a, 3);
    static const char *const calls[] = {"open", "write", "fsync", "rename"};
    for (int k = 0; k < 4; k++) {
        picture(a, 3), store_save(&st, dir, "f.ink", a, 1, 0);
        snprintf(path, sizeof path, "%s/f.ink", dir), snprintf(saved, sizeof saved, "%s/f.keep", dir);
        int fd = open(path, O_RDONLY), out = open(saved, O_WRONLY | O_CREAT | O_TRUNC, 0644);
        for (ssize_t m; (m = read(fd, st.work, 1 << 16)) > 0;) if (write(out, st.work, (size_t)m) != m) return 3;
        close(fd), close(out);
        fault f = {calls[k], 1, 0, -ENOSPC};
        st.watch = watch, st.me = &f;
        picture(b, 9);
        int r = store_save(&st, dir, "f.ink", b, 2, 0);
        st.watch = 0;
        CHECK(r == ENOSPC, "when %s fails the answer is why: %d", calls[k], r);
        CHECK(same(path, saved), "when %s fails the old file is as it was", calls[k]);
        CHECK(files_in(dir, ".part") == 0, "and no half file is left (%s)", calls[k]);
    }
    {   /* the drive takes only so much */
        fault f = {"write", 1, 0, 5000};
        st.watch = watch, st.me = &f;
        int r = store_save(&st, dir, "f.ink", b, 2, 0);
        st.watch = 0;
        CHECK(r == ENOSPC && same(path, saved) && files_in(dir, ".part") == 0, "a drive that takes only 5000 bytes: the old file is whole, nothing is left (%d)", r);
    }
    CHECK(store_save(&st, "/dev/null/no", "x.ink", a, 1, 0) != 0, "a folder that is not there: no success");
    char deep[400];
    snprintf(deep, sizeof deep, "%s/ro", dir), mkdir(deep, 0555);
    CHECK(store_save(&st, deep, "x.ink", a, 1, 0) != 0 && files_in(deep, "") == 2, "a folder that takes nothing: no success, nothing in it");

    /* the list */
    char list[400];
    snprintf(list, sizeof list, "%s/list", dir), mkdir(list, 0755);
    static store_item item[8];
    for (int i = 0; i < 5; i++) { char name[40]; snprintf(name, sizeof name, "n%d.ink", i); picture(a, i), store_save(&st, list, name, a, 1000 + (i * 7) % 5, 0); }
    snprintf(c, sizeof c, "%s/skip.txt", list), close(open(c, O_WRONLY | O_CREAT, 0644));
    snprintf(c, sizeof c, "%s/.old.ink.part", list), close(open(c, O_WRONLY | O_CREAT, 0644));
    int count = store_list(list, item, 8);
    int sorted = 1;
    for (int i = 1; i < count; i++) sorted &= item[i - 1].time >= item[i].time;
    CHECK(count == 5 && sorted, "the list has the drawings, newest first (%d)", count);
    CHECK(store_list(list, item, 3) == 3 && item[0].time >= 1004 - 3, "with too many the oldest are missing");
    CHECK(store_list("/nowhere", item, 3) == -1, "a folder that cannot be read says so");

    /* 500 lines: the file stays small, and what it holds is what was drawn */
    {
        canvas *c500 = canvas_open();
        box bx;
        srand(5);
        for (int i = 0; i < 500; i++) {
            float x = 30 + (float)(rand() % 1000), y = 30 + (float)(rand() % 1280);
            canvas_begin(c500, i % 3, x, y, &bx);
            for (int k = 0; k < 40; k++) x += (float)(rand() % 11) - 3, y += (float)(rand() % 11) - 3, canvas_to(c500, x, y, &bx);
            canvas_end(c500, x, y, &bx);
        }
        CHECK(!store_save(&st, dir, "big.ink", canvas_dots(c500), 9, 0) && !store_load(&st, dir, "big.ink", b, 0) && !memcmp(b, canvas_dots(c500), ALL), "500 lines: saved and read, dot for dot");
        snprintf(c, sizeof c, "%s/big.ink", dir);
        CHECK(!stat(c, &s) && s.st_size < 1200000, "and the file is %lld bytes", (long long)s.st_size);
        canvas_close(c500);
    }

    /* the old Sketch */
    char own[400];
    snprintf(own, sizeof own, "%s/own", dir), mkdir(own, 0755);
    CHECK(store_import(&st, list, own, a, saved) == 0, "no pictures: nothing to copy");
    uint8_t bmp[14 + 40 + 1024 + CANVAS_W] = {'B', 'M', [10] = 1078 & 255, [11] = 1078 >> 8, [14] = 40, [18] = CANVAS_W & 255, [19] = CANVAS_W >> 8, [22] = 1, [26] = 1, [28] = 8}; /* one row */
    store_put(&st, list, "canvas.bmp", bmp, sizeof bmp);
    fault f = {"open", 2, 0, -ENOSPC}; /* the first is the drawing, the second the list of what was copied */
    st.watch = watch, st.me = &f;
    int r = store_import(&st, list, own, a, saved);
    st.watch = 0;
    CHECK(r == -1 && files_in(list, ".ink") == 5, "a copy that cannot be noted is taken back, or it would be made again each time (%d, %d drawings)", r, files_in(list, ".ink"));
    CHECK(store_import(&st, list, own, a, saved) == 1 && files_in(list, ".ink") == 6, "and is made when there is room");
    printf("%d checks, %d failed\n", checks, failed);
    char cmd[500];
    snprintf(cmd, sizeof cmd, "chmod -R u+w %s; rm -rf %s", dir, dir);
    if (system(cmd)) return 2;
    (void)argc, (void)argv;
    return failed != 0;
}
