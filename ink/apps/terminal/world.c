/* world.c: see world.h. The Kindle has /proc, the Mac of the tests asks its system. */
#include "world.h"
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#ifdef __APPLE__
#include <libproc.h>
int  world_program(pid_t g, char *name, size_t room) { return proc_name(g, name, (uint32_t)room) > 0; }
void world_folder(pid_t p, char *path, size_t room) {
    struct proc_vnodepathinfo v;
    *path = 0;
    if (proc_pidinfo(p, PROC_PIDVNODEPATHINFO, 0, &v, sizeof v) == sizeof v) snprintf(path, room, "%s", v.pvi_cdir.vip_path);
}
#else
int world_program(pid_t g, char *name, size_t room) {
    char path[40];
    snprintf(path, sizeof path, "/proc/%d/comm", (int)g);
    FILE *f = fopen(path, "re");
    int good = f && fgets(name, (int)room, f);
    if (f) fclose(f);
    if (good) name[strcspn(name, "\n")] = 0;
    return good;
}
void world_folder(pid_t p, char *path, size_t room) {
    char link[40];
    snprintf(link, sizeof link, "/proc/%d/cwd", (int)p);
    ssize_t n = readlink(link, path, room - 1);
    path[n > 0 ? n : 0] = 0;
}
#endif
