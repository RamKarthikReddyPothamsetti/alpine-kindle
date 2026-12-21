/* sim-fs.h: SIM_ROOT path mapping, restricted child exec (DIR/bin only), and virtual sleep/usleep.
 * Included at the bottom of fake.h; implemented in sim-fs.c (included at the bottom of fake.c). */
#include <dirent.h>
#include <sys/statvfs.h>
#include <utime.h>

static void sim_fs_init(void);
static int sim_fs_open(const char *path, int flags, int mode);
static FILE *sim_fs_fopen(const char *path, const char *mode);
static ssize_t sim_fs_write(int fd, const void *buf, size_t n);
static int sim_fs_kill(pid_t p, int s);
static pid_t sim_fs_waitpid(pid_t p, int *st, int o);

static int sim_stat(const char *path, struct stat *st);
static int sim_lstat(const char *path, struct stat *st);
static int sim_access(const char *path, int mode);
static DIR *sim_opendir(const char *path);
static int sim_mkdir(const char *path, mode_t mode);
static int sim_mkfifo(const char *path, mode_t mode);
static int sim_chmod(const char *path, mode_t mode);
static int sim_rename(const char *oldpath, const char *newpath);
static int sim_unlink(const char *path);
static int sim_remove(const char *path);
static int sim_rmdir(const char *path);
static int sim_statvfs(const char *path, struct statvfs *vs);
static int sim_utime(const char *path, const struct utimbuf *times);
static int sim_utimes(const char *path, const struct timeval times[2]);
static pid_t sim_fork(void);
static int sim_execl(const char *path, const char *arg0, ...) __attribute__((sentinel));
static int sim_execlp(const char *file, const char *arg0, ...) __attribute__((sentinel));
static int sim_execv(const char *path, char *const argv[]);
static int sim_execvp(const char *file, char *const argv[]);
static int sim_system(const char *cmd);
static int sim_usleep(useconds_t us);
static unsigned int sim_sleep(unsigned int sec);

#define stat(p, b) sim_stat((p), (b))
#define lstat(p, b) sim_lstat((p), (b))
#define access(p, m) sim_access((p), (m))
#define opendir(p) sim_opendir((p))
#define mkdir(p, m) sim_mkdir((p), (m))
#define mkfifo(p, m) sim_mkfifo((p), (m))
#define chmod(p, m) sim_chmod((p), (m))
#define rename(a, b) sim_rename((a), (b))
#define unlink(p) sim_unlink((p))
#define remove(p) sim_remove((p))
#define rmdir(p) sim_rmdir((p))
#define statvfs(p, b) sim_statvfs((p), (b))
#define utime(p, t) sim_utime((p), (t))
#define utimes(p, t) sim_utimes((p), (t))
#define fork() sim_fork()
#define execl sim_execl
#define execlp sim_execlp
#define execv sim_execv
#define execvp sim_execvp
#define system(c) sim_system((c))
#define usleep(u) sim_usleep((u))
#define sleep(s) sim_sleep((s))
