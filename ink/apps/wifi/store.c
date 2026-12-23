#include "store.h"
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

int store_write(const char *path, const void *data, size_t n, int mode) {
    char tmp[300], dir[300];
    if (snprintf(tmp, sizeof tmp, "%s.tmp", path) >= (int)sizeof tmp) return 0;
    snprintf(dir, sizeof dir, "%s", path);
    char *slash = strrchr(dir, '/');
    if (!slash) strcpy(dir, "."); else if (slash == dir) dir[1] = 0; else *slash = 0;
    int fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC, mode), good = fd >= 0 && fchmod(fd, (mode_t)mode) == 0;
    for (const char *w = data; good && n;) {
        ssize_t k = write(fd, w, n);
        if (k > 0) w += k, n -= (size_t)k;
        else if (k < 0 && errno == EINTR) continue;
        else good = 0;
    }
    good = good && fsync(fd) == 0;
    if (fd >= 0 && close(fd)) good = 0;
    if (good && rename(tmp, path)) good = 0;
    if (!good) { unlink(tmp); return 0; }
    int d = open(dir, O_RDONLY);
    if (d >= 0) fsync(d), close(d); /* the rename is done; a folder that cannot be synced does not undo it */
    return 1;
}
