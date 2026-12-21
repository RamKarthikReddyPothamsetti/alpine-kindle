/* fake.h: a Kindle on the Mac, for the stand-ins (apps/SPEC.md section 9). Include this before the app's code and
 * fake.c after it. The app's system calls are sent to the fake Kindle by #define, as term-small/test/test.c does:
 * a frame buffer in memory, a touch panel and a power button that send the Kindle's input records from a script,
 * a scripted shell on the pty, the shell's device functions (SH_STANDIN), and a virtual clock. */
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <poll.h>
#include <signal.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <sys/wait.h>
#include <pty.h>
#include <linux/fb.h>
#include <linux/input.h>

#define SH_STANDIN /* desk/shell.h: the clocks, battery, links, light, Wi-Fi and sleep come from fake.c */
#define WIFI_NAME_FILE /* settings: no wpa_supplicant here, the name comes from the fake wifi.conf */

static int sim_open(const char *path, int flags, ...);
static int sim_close(int fd);
static int sim_ioctl(int fd, unsigned long req, void *arg);
static void *sim_mmap(void *a, size_t len, int prot, int flags, int fd, off_t off);
static int sim_munmap(void *a, size_t len);
static int sim_poll(struct pollfd *p, nfds_t n, int timeout);
static ssize_t sim_read(int fd, void *buf, size_t n);
static ssize_t sim_write(int fd, const void *buf, size_t n);
static int sim_fcntl(int fd, int cmd, ...);
static pid_t sim_forkpty(int *m, char *name, void *t, void *ws);
static int sim_kill(pid_t p, int s);
static pid_t sim_waitpid(pid_t p, int *st, int o);
static int sim_clock_gettime(clockid_t c, struct timespec *ts);
static time_t sim_time(time_t *t);
static FILE *sim_fopen(const char *path, const char *mode);
static int sim_fclose(FILE *f);
static void sim_sync(void);
static void sim_exit(int code) __attribute__((noreturn));
static void sim_out(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
#define open sim_open
#define close sim_close
#define ioctl sim_ioctl
#define mmap sim_mmap
#define munmap sim_munmap
#define poll sim_poll
#define read sim_read
#define write sim_write
#define fcntl sim_fcntl
#define forkpty sim_forkpty
#define kill sim_kill
#define waitpid sim_waitpid
#define clock_gettime sim_clock_gettime
#define time(t) sim_time(t) /* function-like, so struct input_event's member "time" is left alone */
#define fopen sim_fopen
#define fclose sim_fclose
#define sync sim_sync
#define exit sim_exit

/* ---- app harness: path mapping, children, virtual sleep (sim-fs.h) ---- */
#include "sim-fs.h"
/* ---- end app harness ---- */
extern int sim_glide; /* 1: far moves set out with a short one */
