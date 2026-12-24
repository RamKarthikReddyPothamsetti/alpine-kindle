/* room.h: how much memory is free. front.c ends the browser by it, engine.c keeps a page for "back" by it. */
#ifndef ROOM_H
#define ROOM_H
#include <stdio.h>
#include <unistd.h>

enum { ROOM = 96 << 10 };                                  /* KB that stay free, counted as Ink counts them (it ends apps below 60 MB) */
static long room(void) {                                   /* KB, as core/kindle.c counts them */
    FILE *f = fopen("/proc/vmstat", "re");
    char line[128];
    long v, all = 0;
    while (f && fgets(line, sizeof line, f)) if (sscanf(line, "nr_free_pages %ld", &v) == 1 || sscanf(line, "nr_file_pages %ld", &v) == 1) all += v; else if (sscanf(line, "nr_shmem %ld", &v) == 1) all -= v;
    if (f) fclose(f);
    return f ? all * (sysconf(_SC_PAGESIZE) / 1024) : 1L << 30;
}
#endif
