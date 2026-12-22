/* bench.c: how long does a folder of 2,000 files take to open? Made-up files in a temporary folder (on the Kindle: /tmp, which is memory, so the drive's own
 * reading is not in it), the real list and the first strips of rows. Prints times in ms. Usage: files-bench [FONT_FOLDER] */
#define _DARWIN_C_SOURCE
#include "../fsys.h"
#include "kit.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

static double ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static fs_item items[FS_MOST];
static uint8_t page[1088 * 1448];

int main(int argc, char **argv) {
    char root[] = "/tmp/files-bench-XXXXXX", big[512], at[600];
    if (!mkdtemp(root)) return 2;
    snprintf(big, sizeof big, "%s/big", root), mkdir(big, 0755);
    for (int i = 0; i < 2000; i++) { snprintf(at, sizeof at, "%s/Holiday photo number %04d.txt", big, (i * 7919) % 2000); FILE *f = fopen(at, "w"); if (f) fputs("x", f), fclose(f); }
    kit_open(argc > 1 ? argv[1] : "/usr/share/fonts/inkwell");
    fsys fs;
    fs_open(&fs, root, "/tmp/files-bench-trash");
    double t0 = ms();
    int total, n = fs_list(&fs, big, items, FS_MOST, &total);
    double t1 = ms();
    for (int i = 0; i < 7; i++) fs_info(&fs, big, &items[i]);
    double t2 = ms();
    paper p = {page, 1072, 1448, 1088, {0, 0, 1072, 1448}};
    kit_ground(&p, p.clip, 0);
    for (int i = 0; i < 7; i++) {
        char second[32];
        snprintf(second, sizeof second, "%lld B", items[i].size);
        kit_row_draw(&p, 216 + i * KIT.row_two, 0, &(kit_row){.name = items[i].name, .second = second, .right = "today, 09:30", .sign = SIGN_PAGE});
    }
    double t3 = ms();
    long long stamp = fs_stamp(big);
    double t4 = ms();
    printf("%d files (%d read): list and sort %.1f ms, size and time of 7 rows %.1f ms, 7 rows painted %.1f ms, the look at the folder every 2 s %.1f ms (stamp %lld)\nopening a folder: %.1f ms\n", n, total, t1 - t0, t2 - t1, t3 - t2, t4 - t3, stamp & 0xff, t3 - t0);
    snprintf(at, sizeof at, "rm -rf '%s'", root);
    return system(at) != 0;
}
