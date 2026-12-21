/* sim-fs.c: implementation of SIM_ROOT path mapping, DIR/bin-only child exec, and virtual sleep/usleep.
 * Included at the bottom of fake.c (after all macros are #undef'd, with access to sim_now, sim_val, sim_kindle_path). */
#include <limits.h>

static char sim_root[PATH_MAX];
static char sim_root_real[PATH_MAX];
static pid_t sim_children[64];
static int sim_nchildren;

static const char *const sim_map_prefixes[] = {
    "/mnt/us", "/tmp", "/usr/local/share", "/etc", "/sys", "/proc", "/run",
    "/root", "/usr/local/bin", /* /root: the config of campus.py and our apps. /usr/local/bin only to ask whether a program is there: what runs is DIR/bin/NAME */
};

static int sim_has_prefix(const char *path, const char *pref) {
    size_t n = strlen(pref);
    return n > 0 && !strncmp(path, pref, n) && (path[n] == '\0' || path[n] == '/');
}

static int sim_is_mapped_prefix(const char *path) {
    for (unsigned i = 0; i < sizeof sim_map_prefixes / sizeof *sim_map_prefixes; i++)
        if (sim_has_prefix(path, sim_map_prefixes[i])) return 1;
    return 0;
}

/* Normalizes a slash-separated path into out (always starting with '/' unless empty).
 * Refuses any ".." that would rise above depth 0 (leaving the root directory). */
static int sim_fs_norm(const char *in, char *out, size_t outsz) {
    const char *comp[256];
    size_t clen[256];
    int depth = 0;
    const char *p = in;
    while (*p) {
        while (*p == '/') p++;
        if (!*p) break;
        const char *s = p;
        while (*p && *p != '/') p++;
        size_t len = (size_t)(p - s);
        if (len == 1 && s[0] == '.') continue;
        if (len == 2 && s[0] == '.' && s[1] == '.') {
            if (depth == 0) { errno = EACCES; return 0; }
            depth--;
            continue;
        }
        if (depth >= 256) { errno = ENAMETOOLONG; return 0; }
        comp[depth] = s;
        clen[depth] = len;
        depth++;
    }
    size_t pos = 0;
    for (int i = 0; i < depth; i++) {
        if (pos + 1 + clen[i] >= outsz) { errno = ENAMETOOLONG; return 0; }
        out[pos++] = '/';
        memcpy(out + pos, comp[i], clen[i]);
        pos += clen[i];
    }
    if (pos >= outsz) { errno = ENAMETOOLONG; return 0; }
    out[pos] = '\0';
    return 1;
}

static int sim_fs_join(const char *base, const char *rel, char *out, size_t outsz) {
    char norm[PATH_MAX];
    if (!sim_fs_norm(rel, norm, sizeof norm)) return 0;
    int n = snprintf(out, outsz, "%s%s", base, norm);
    if (n < 0 || (size_t)n >= outsz) { errno = ENAMETOOLONG; return 0; }
    return 1;
}

/* Maps path according to SIM_ROOT. Returns 1 on success (out filled), 0 on refusal (errno set). */
static int sim_fs_map(const char *path, char *out, size_t outsz, int is_write) {
    if (!path || !*path) { errno = ENOENT; return 0; }
    if (!sim_root[0]) {
        if (sim_kindle_path(path)) { errno = ENOENT; return 0; }
        size_t len = strlen(path);
        if (len >= outsz) { errno = ENAMETOOLONG; return 0; }
        memcpy(out, path, len + 1);
        return 1;
    }
    /* Already rooted under SIM_ROOT (or its realpath): verify no ".." leaves SIM_ROOT. */
    if (sim_has_prefix(path, sim_root)) return sim_fs_join(sim_root, path + strlen(sim_root), out, outsz);
    if (sim_root_real[0] && sim_has_prefix(path, sim_root_real))
        return sim_fs_join(sim_root_real, path + strlen(sim_root_real), out, outsz);
    /* One of the mapped Kindle prefixes -> DIR + normalized path. */
    if (sim_is_mapped_prefix(path)) return sim_fs_join(sim_root, path, out, outsz);
    /* Anything outside DIR: never allow writes. */
    if (is_write) { errno = EACCES; return 0; }
    /* Allow read-only access to INK_SHELL_DIR (verifying no ".." escapes it). */
    const char *sdir = getenv("INK_SHELL_DIR");
    if (sdir && *sdir && sim_has_prefix(path, sdir)) return sim_fs_join(sdir, path + strlen(sdir), out, outsz);
    if (sim_kindle_path(path)) { errno = ENOENT; return 0; }
    size_t len = strlen(path);
    if (len >= outsz) { errno = ENAMETOOLONG; return 0; }
    memcpy(out, path, len + 1);
    return 1;
}

/* ---- child tracking & cleanup ---- */

static void sim_child_add(pid_t p) {
    if (p > 0 && sim_nchildren < (int)(sizeof sim_children / sizeof *sim_children)) sim_children[sim_nchildren++] = p;
}
static int sim_child_has(pid_t p) {
    for (int i = 0; i < sim_nchildren; i++) if (sim_children[i] == p) return 1;
    return 0;
}
static void sim_child_del(pid_t p) {
    for (int i = 0; i < sim_nchildren; i++)
        if (sim_children[i] == p) { sim_children[i] = sim_children[--sim_nchildren]; return; }
}
static void sim_fs_cleanup(void) {
    for (int i = 0; i < sim_nchildren; i++) kill(sim_children[i], SIGTERM);
    for (int i = 0; i < sim_nchildren; i++) waitpid(sim_children[i], 0, 0);
    sim_nchildren = 0;
}

static void sim_fs_init(void) {
    static int hooked;
    sim_root[0] = sim_root_real[0] = '\0';
    const char *env = getenv("SIM_ROOT");
    if (env && *env) {
        size_t n = strlen(env);
        while (n > 1 && env[n - 1] == '/') n--;
        if (n < sizeof sim_root) {
            memcpy(sim_root, env, n);
            sim_root[n] = '\0';
        }
        if (realpath(sim_root, sim_root_real)) {
            size_t rn = strlen(sim_root_real);
            while (rn > 1 && sim_root_real[rn - 1] == '/') sim_root_real[--rn] = '\0';
        } else {
            sim_root_real[0] = '\0';
        }
    }
    if (!hooked) { hooked = 1; atexit(sim_fs_cleanup); }
}

/* ---- hooks called from fake.c ---- */

static int sim_fs_open(const char *path, int flags, int mode) {
    char mapped[PATH_MAX];
    int is_write = (flags & (O_WRONLY | O_RDWR | O_CREAT | O_TRUNC | O_APPEND)) != 0;
    if (!sim_fs_map(path, mapped, sizeof mapped, is_write)) return -1;
    return open(mapped, flags, mode);
}

static FILE *sim_fs_fake_sys(const char *path) {
    static char b_cap[32], b_stat[32], b_maxbl[32];
    sim_run(0, 0, 0);
    if (!strcmp(path, "/sys/class/power_supply/max77696-battery/capacity")) {
        snprintf(b_cap, sizeof b_cap, "%d\n", sim_val[V_BATT]);
        return fmemopen(b_cap, strlen(b_cap), "r");
    }
    if (!strcmp(path, "/sys/class/power_supply/max77696-battery/status")) {
        snprintf(b_stat, sizeof b_stat, "%s\n", sim_val[V_CHARGING] ? "Charging" : "Discharging");
        return fmemopen(b_stat, strlen(b_stat), "r");
    }
    if (!strcmp(path, "/sys/class/backlight/max77696-bl/max_brightness")) {
        snprintf(b_maxbl, sizeof b_maxbl, "4095\n");
        return fmemopen(b_maxbl, strlen(b_maxbl), "r");
    }
    return 0;
}

static FILE *sim_fs_fopen(const char *path, const char *mode) {
    char mapped[PATH_MAX];
    int is_write = mode && (strchr(mode, 'w') || strchr(mode, 'a') || strchr(mode, '+'));
    if (!sim_fs_map(path, mapped, sizeof mapped, is_write)) return 0;
    FILE *f = fopen(mapped, mode);
    if (!f && !is_write) {
        FILE *fb_sys = sim_fs_fake_sys(path);
        if (fb_sys) return fb_sys;
    }
    return f;
}

static ssize_t sim_write_all(int fd, const char *buf, size_t len) {
    size_t done = 0;
    while (done < len) {
        ssize_t w = write(fd, buf + done, len - done);
        if (w < 0) {
            if (errno == EINTR) continue;
            return -1;
        }
        done += (size_t)w;
    }
    return (ssize_t)done;
}

/* Rewrites paths in Books' render-helper commands written over a pipe:
 *   open\t<path>\t<w>\t<h>\t<em>\n
 *   render\t<page>\t<scale>\t<outpath>\n */
static ssize_t sim_fs_write(int fd, const void *buf, size_t n) {
    if (!sim_root[0] || n == 0 || n >= 4096) return write(fd, buf, n);
    struct stat st;
    if (fstat(fd, &st) != 0 || !S_ISFIFO(st.st_mode)) return write(fd, buf, n);
    const char *s = buf;
    if (s[n - 1] != '\n') return write(fd, buf, n);
    if (n > 5 && !strncmp(s, "open\t", 5)) {
        const char *p0 = s + 5;
        const char *p1 = memchr(p0, '\t', n - 5);
        if (!p1) p1 = s + n - 1;
        size_t plen = (size_t)(p1 - p0);
        if (plen > 0 && plen < PATH_MAX) {
            char orig[PATH_MAX], mapped[PATH_MAX], out[PATH_MAX + 512];
            memcpy(orig, p0, plen);
            orig[plen] = '\0';
            if (!sim_fs_map(orig, mapped, sizeof mapped, 0)) return -1;
            size_t tail = (size_t)((s + n) - p1);
            int total = snprintf(out, sizeof out, "open\t%s%.*s", mapped, (int)tail, p1);
            if (total < 0 || (size_t)total >= sizeof out) { errno = ENAMETOOLONG; return -1; }
            return sim_write_all(fd, out, (size_t)total) < 0 ? -1 : (ssize_t)n;
        }
    } else if (n > 7 && !strncmp(s, "render\t", 7)) {
        const char *t1 = memchr(s + 7, '\t', n - 7);
        const char *t2 = t1 ? memchr(t1 + 1, '\t', (size_t)((s + n) - (t1 + 1))) : 0;
        if (t2) {
            const char *p0 = t2 + 1;
            const char *p1 = s + n - 1;
            size_t plen = (size_t)(p1 - p0);
            if (plen > 0 && plen < PATH_MAX) {
                char orig[PATH_MAX], mapped[PATH_MAX], out[PATH_MAX + 512];
                memcpy(orig, p0, plen);
                orig[plen] = '\0';
                if (!sim_fs_map(orig, mapped, sizeof mapped, 1)) return -1;
                size_t head = (size_t)(p0 - s);
                int total = snprintf(out, sizeof out, "%.*s%s\n", (int)head, s, mapped);
                if (total < 0 || (size_t)total >= sizeof out) { errno = ENAMETOOLONG; return -1; }
                return sim_write_all(fd, out, (size_t)total) < 0 ? -1 : (ssize_t)n;
            }
        }
    }
    return write(fd, buf, n);
}

static int sim_fs_kill(pid_t p, int s) {
    if (sim_child_has(p)) return kill(p, s);
    return 0;
}

static pid_t sim_fs_waitpid(pid_t p, int *st, int o) {
    if (p == 4242) {
        if (st) *st = 0;
        return p;
    }
    pid_t r = waitpid(p, st, o);
    if (r > 0) sim_child_del(r);
    return r;
}

/* ---- mapped filesystem syscalls ---- */

static int sim_stat(const char *path, struct stat *st) {
    char m[PATH_MAX];
    return sim_fs_map(path, m, sizeof m, 0) ? stat(m, st) : -1;
}
static int sim_lstat(const char *path, struct stat *st) {
    char m[PATH_MAX];
    return sim_fs_map(path, m, sizeof m, 0) ? lstat(m, st) : -1;
}
static int sim_access(const char *path, int mode) {
    char m[PATH_MAX];
    return sim_fs_map(path, m, sizeof m, (mode & W_OK) != 0) ? access(m, mode) : -1;
}
static DIR *sim_opendir(const char *path) {
    char m[PATH_MAX];
    return sim_fs_map(path, m, sizeof m, 0) ? opendir(m) : 0;
}
/* The Mac's pipe (apps/realkeys.h) is made in the stand-in only when SIM_PIPE is set: the suites that count what an app makes see nothing new. */
static int sim_pipe_off(const char *path) {
    if (strncmp(path, "/run/alpine", 11) || getenv("SIM_PIPE")) return 0;
    errno = EACCES;
    return 1;
}
static int sim_mkdir(const char *path, mode_t mode) {
    char m[PATH_MAX];
    if (sim_pipe_off(path)) return -1;
    return sim_fs_map(path, m, sizeof m, 1) ? mkdir(m, mode) : -1;
}
static int sim_mkfifo(const char *path, mode_t mode) { /* the Mac's pipe (apps/realkeys.h) */
    char m[PATH_MAX];
    if (sim_pipe_off(path)) return -1;
    return sim_fs_map(path, m, sizeof m, 1) ? mkfifo(m, mode) : -1;
}
static int sim_chmod(const char *path, mode_t mode) {
    char m[PATH_MAX];
    if (sim_pipe_off(path)) return -1;
    return sim_fs_map(path, m, sizeof m, 1) ? chmod(m, mode) : -1;
}
static int sim_rename(const char *oldpath, const char *newpath) {
    char a[PATH_MAX], b[PATH_MAX];
    if (!sim_fs_map(oldpath, a, sizeof a, 1) || !sim_fs_map(newpath, b, sizeof b, 1)) return -1;
    return rename(a, b);
}
static int sim_unlink(const char *path) {
    char m[PATH_MAX];
    return sim_fs_map(path, m, sizeof m, 1) ? unlink(m) : -1;
}
static int sim_remove(const char *path) {
    char m[PATH_MAX];
    return sim_fs_map(path, m, sizeof m, 1) ? remove(m) : -1;
}
static int sim_rmdir(const char *path) {
    char m[PATH_MAX];
    return sim_fs_map(path, m, sizeof m, 1) ? rmdir(m) : -1;
}
static int sim_statvfs(const char *path, struct statvfs *vs) {
    char m[PATH_MAX];
    return sim_fs_map(path, m, sizeof m, 0) ? statvfs(m, vs) : -1;
}
static int sim_utime(const char *path, const struct utimbuf *times) {
    char m[PATH_MAX];
    return sim_fs_map(path, m, sizeof m, 1) ? utime(m, times) : -1;
}
static int sim_utimes(const char *path, const struct timeval times[2]) {
    char m[PATH_MAX];
    return sim_fs_map(path, m, sizeof m, 1) ? utimes(m, times) : -1;
}

/* ---- children (DIR/bin only) & virtual sleep ---- */

static pid_t sim_fork(void) {
    fflush(stdout);
    fflush(stderr);
    pid_t p = fork();
    if (p == 0) sim_nchildren = 0;
    else if (p > 0) sim_child_add(p);
    return p;
}

static int sim_exec_common(const char *file, char *const argv[]) {
    if (sim_shell && file && !strcmp(file, "/bin/sh")) return execv(sim_shell, argv);
    if (!file || !*file || !sim_root[0]) { errno = ENOENT; return -1; }
    const char *base = strrchr(file, '/');
    base = base ? base + 1 : file;
    if (!*base || !strcmp(base, ".") || !strcmp(base, "..")) { errno = ENOENT; return -1; }
    char prog[PATH_MAX];
    int pn = snprintf(prog, sizeof prog, "%s/bin/%s", sim_root, base);
    if (pn < 0 || (size_t)pn >= sizeof prog) { errno = ENAMETOOLONG; return -1; }
    struct stat st;
    if (stat(prog, &st) != 0 || !S_ISREG(st.st_mode) || access(prog, X_OK) != 0) { errno = ENOENT; return -1; }

    static char mapped[64][PATH_MAX];
    char *nargv[65];
    int argc = 0;
    while (argv && argv[argc] && argc < 64) {
        const char *a = argv[argc];
        if (argc >= 1 && (sim_is_mapped_prefix(a) || sim_has_prefix(a, sim_root) ||
                          (sim_root_real[0] && sim_has_prefix(a, sim_root_real)))) {
            if (!sim_fs_map(a, mapped[argc], sizeof mapped[argc], 0)) return -1;
            nargv[argc] = mapped[argc];
        } else {
            nargv[argc] = argv[argc];
        }
        argc++;
    }
    nargv[argc] = 0;
    execv(prog, nargv);
    return -1;
}

static int sim_execv(const char *path, char *const argv[]) { return sim_exec_common(path, argv); }
static int sim_execvp(const char *file, char *const argv[]) { return sim_exec_common(file, argv); }

static int sim_execl_va(const char *file, const char *arg0, va_list ap) {
    char *argv[65];
    int n = 0;
    argv[n++] = (char *)arg0;
    while (n < 64) {
        char *a = va_arg(ap, char *);
        argv[n++] = a;
        if (!a) break;
    }
    argv[64] = 0;
    return sim_exec_common(file, argv);
}
static int sim_execl(const char *path, const char *arg0, ...) {
    va_list ap;
    va_start(ap, arg0);
    int r = sim_execl_va(path, arg0, ap);
    va_end(ap);
    return r;
}
static int sim_execlp(const char *file, const char *arg0, ...) {
    va_list ap;
    va_start(ap, arg0);
    int r = sim_execl_va(file, arg0, ap);
    va_end(ap);
    return r;
}

static int sim_system(const char *cmd) {
    if (!cmd) return 0;
    if (!sim_root[0]) return 127 << 8;
    char prog[PATH_MAX];
    int pn = snprintf(prog, sizeof prog, "%s/bin/sh", sim_root);
    struct stat st;
    if (pn < 0 || (size_t)pn >= sizeof prog || stat(prog, &st) != 0 || !S_ISREG(st.st_mode) || access(prog, X_OK) != 0)
        return 127 << 8;
    pid_t pid = sim_fork();
    if (pid < 0) return -1;
    if (pid == 0) {
        char *argv[] = {"sh", "-c", (char *)cmd, 0};
        execv(prog, argv);
        _exit(127);
    }
    int status = 0;
    if (sim_fs_waitpid(pid, &status, 0) < 0) return -1;
    return status;
}

static int sim_usleep(useconds_t us) {
    sim_now += (double)us / 1000.0;
    return 0;
}

static unsigned int sim_sleep(unsigned int sec) {
    sim_now += (double)sec * 1000.0;
    return 0;
}
