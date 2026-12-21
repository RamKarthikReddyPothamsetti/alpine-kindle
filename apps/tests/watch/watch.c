/* watch: measures how fast an app answers a finger. It only looks: it reads the touch panel beside the app (nobody grabs it) and
 * samples the screen memory, every 10 ms for 4 s after a touch, else rarely. One line per touch:
 *   t app down X Y hold MS | first change after MS (size, box) ... last change after MS
 * "change" is the moment an app has drawn; the panel needs its own time after it (A2 190 ms, GC16 660 ms). */
#include <dirent.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <linux/input.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>
#define SX 24
#define SY 16
static double now(void) { struct timeval t; gettimeofday(&t, 0); return t.tv_sec * 1e3 + t.tv_usec / 1e3; }
static const char *app(void) { /* the youngest program of Inkwell's or ours */
    static char best[64]; unsigned long long top = 0; DIR *d = opendir("/proc"); struct dirent *e;
    strcpy(best, "?");
    while (d && (e = readdir(d))) {
        char p[64], x[128]; int pid = atoi(e->d_name), n;
        if (pid < 1) continue;
        snprintf(p, sizeof p, "/proc/%d/exe", pid);
        if ((n = readlink(p, x, sizeof x - 1)) < 0) continue;
        x[n] = 0;
        if ((!strncmp(x, "/root/", 6) || !strncmp(x, "/usr/local/bin/", 15)) && !strstr(x, "deleted") && !strstr(x, "watch")) {
            unsigned long long at = 0; char st[512]; FILE *f; /* the one started last: numbers wrap around */
            snprintf(p, sizeof p, "/proc/%d/stat", pid);
            if ((f = fopen(p, "r"))) { if (fgets(st, sizeof st, f) && strrchr(st, ')')) { char *q = strrchr(st, ')') + 1; for (int i = 0; i < 19 && q; i++) q = strchr(q + 1, ' '); if (q) at = strtoull(q, 0, 10); } fclose(f); }
            if (at > top) top = at, snprintf(best, sizeof best, "%s%s", x[1] == 'r' ? "ours/" : "inkwell/", strrchr(x, '/') + 1);
        }
    }
    if (d) closedir(d);
    return best;
}
int main(int argc, char **argv) {
    int secs = argc > 1 ? atoi(argv[1]) : 600, tf = -1, fb = open("/dev/fb0", O_RDONLY);
    struct fb_var_screeninfo v; struct fb_fix_screeninfo f;
    if (fb < 0 || ioctl(fb, FBIOGET_VSCREENINFO, &v) || ioctl(fb, FBIOGET_FSCREENINFO, &f)) return perror("fb0"), 1;
    unsigned char *m = mmap(0, f.smem_len, PROT_READ, MAP_SHARED, fb, 0);
    if (m == MAP_FAILED) return perror("mmap"), 1;
    const volatile unsigned char *px = m + v.yoffset * f.line_length;
    for (int i = 0; i < 8 && tf < 0; i++) {
        char p[32]; struct input_absinfo a; snprintf(p, sizeof p, "/dev/input/event%d", i);
        if ((tf = open(p, O_RDONLY | O_NONBLOCK)) >= 0 && (ioctl(tf, EVIOCGABS(ABS_MT_POSITION_X), &a) || a.maximum <= 0)) close(tf), tf = -1;
    }
    if (tf < 0) return fprintf(stderr, "no touch panel\n"), 1;
    static unsigned char old[200][64];
    int W = v.xres, H = v.yres, x = -1, y = -1, down = 0, open_line = 0, changes = 0;
    double end = now() + secs * 1e3, t0 = -1e9, up = 0, first = 0, last = 0, cost = 0, looks = 0;
    char head[200] = "", what[200] = "";
    setvbuf(stdout, 0, _IOLBF, 0);
    for (int j = 0; j * SY < H; j++) for (int i = 0; i * SX < W; i++) old[j][i] = px[(j * SY + 5) % H * f.line_length + i * SX];
    while (now() < end) {
        struct pollfd p = {tf, POLLIN, 0};
        int busy = now() - t0 < 4000;
        poll(&p, 1, busy ? 10 : 500);
        struct input_event ev[64]; int n, land = 0; double tl = 0;
        while ((n = read(tf, ev, sizeof ev)) > 0)
            for (int i = 0; i < n / (int)sizeof *ev; i++) {
                double t = (unsigned)ev[i].input_event_sec * 1e3 + ev[i].input_event_usec / 1e3;
                if (ev[i].type != EV_ABS) continue;
                if (ev[i].code == ABS_MT_POSITION_X) x = ev[i].value;
                if (ev[i].code == ABS_MT_POSITION_Y) y = ev[i].value;
                if (ev[i].code == ABS_MT_TRACKING_ID) { if (ev[i].value >= 0 && !down) down = 1, land = 1, tl = t; else if (ev[i].value < 0 && down) down = 0, up = t; }
            }
        double t = now();
        if (land || (open_line && t - t0 > 4000)) {
            if (open_line) {
                if (changes) printf("%s hold %.0f | first %.0f%s last %.0f, %d changes\n", head, up > t0 ? up - t0 : -1, first - t0, what, last - t0, changes);
                else printf("%s hold %.0f | nothing\n", head, up > t0 ? up - t0 : -1);
                open_line = 0;
            }
            if (land) { t0 = tl, open_line = 1, changes = 0; snprintf(head, sizeof head, "%.0f %s down %d %d", t0 / 1e3, app(), x, y); }
        }
        int got = 0, grey = 0, x0 = 9999, y0 = 9999, x1 = -1, y1 = -1;
        for (int j = 0; j * SY < H; j++) for (int i = 0; i * SX < W; i++) {
            unsigned char c = px[(j * SY + 5) % H * f.line_length + i * SX];
            if (c == old[j][i]) continue;
            old[j][i] = c, got++, grey += c > 8 && c < 0xF0;
            if (i * SX < x0) x0 = i * SX;
            if (i * SX > x1) x1 = i * SX;
            if (j * SY < y0) y0 = j * SY;
            if (j * SY > y1) y1 = j * SY;
        }
        cost += now() - t, looks++;
        if (got && open_line) { last = t; if (!changes++) first = t, snprintf(what, sizeof what, " (%d dots, %d grey, box %d,%d-%d,%d)", got, grey, x0, y0, x1, y1); }
    }
    printf("end: %.2f ms per look\n", cost / (looks ? looks : 1));
    return 0;
}
