/* sim.h: stands in for the Kindle's screen, touch panel, clock, files and apps, so that all of desk.c
 * runs on the Mac. Time is virtual: nothing waits. A script (DESK_SIM_SCRIPT) says what happens:
 *
 *   clock HH:MM        the time in India when Desk starts (18 Dec 2026)
 *   after MS           move the script's clock forward
 *   tap GX GY          a finger lands, in grid dots (536 x 724), and lifts 50 ms later at the same place
 *   swipe GX1 GY1 GX2 GY2 MS   a finger lands at GX1 GY1, slides in a straight line (a report every 20 ms)
 *                      and lifts at GX2 GY2 after MS
 *   down N X Y, move N X Y, up N   the same by hand, for finger N (0..9), in screen dots (1072 x 1448)
 *                      None of these five moves the script's clock, so several fingers can be down together: three
 *                      "swipe" lines one after another are a three-finger swipe. A report of each finger is handled on
 *                      its own, and each finger has its own slot, the lowest free one, as on the Kindle.
 *   lost               the kernel's queue overflows: the lifts of all fingers now on the glass are lost
 *   power              the power button
 *   app CODE MS        the next app that Desk starts runs MS and ends with CODE (13: its Go Home)
 *   installed PATH     this program is on the Kindle, for example /root/apps/term (from the start, wherever the line is)
 *   jump MS            the wall clock jumps (the network set the time); MS may be negative
 *   wake MS            the next sleep lasts MS (default 60000)
 *   battery PCT [charging], wifi 0|1 (the wlan0 link), mac 0|1 (the Mac link), ssid NAME (initial network), light V (brightness),
 *   rssi DBM (the strength of that link),
 *   wifioff 0|1 (whether /mnt/us/linux/wifi.off exists): that value from this point of the script's clock on.
 *                      Defaults: battery 72, not charging, wifi 1, rssi -50, mac 1, light 3238, wifioff 0.
 *
 * The pictures, the panel, the letters and glance.bit come from Desk's folder (its first argument). glance.bit is read
 * as on the Kindle: at landings (its size) and at every opening. A screenshot goes to the folder INK_SHOT_DIR and prints
 * "shot PATH W H", or "shot failed".
 *
 * Every refresh is printed: "screen" with the picture that is really in the frame buffer (rows 40..1447,
 * below the live top bar), "part" with the rows and what = bar, panel, glance, slider, switch or buttons. With DESK_SIM_DUMP=DIR each refresh also writes the whole
 * frame buffer to DIR/NNNN.bit, packed like the pictures. */
#include <sys/stat.h>
#define SIM_PITCH 1088
#define SIM_A2_MS 213 /* measured on the Kindle, NOTES.md section 20; a partial refresh is counted the same */
#define SIM_GC16_MS 683
#define SIM_EVS 16384
static uint8_t sim_fb[SIM_PITCH * H], *fb = sim_fb;
static int pitch = SIM_PITCH;
static double sim_now, sim_start, sim_off; /* sim_now is the steady clock; the wall clock is sim_now + sim_off */
static struct { double t, ms; } sim_jump[16];
static int sim_jumps, sim_jump_at;
typedef struct { double t; int what, x, y, finger, seq; } sim_event; /* what: as input_next()'s */
static sim_event sim_ev[SIM_EVS];
static int sim_evs, sim_at;
static char sim_text[256][160]; /* the strings of script lines: a pipe line (what RKLINE) or a file name (what DUMPD); x counts into this */
static int sim_texts;
enum { RKLINE = 100, DUMPD, RKREOPEN };
static uint8_t sim_disp[PIC]; /* what the display shows: every refresh copies its dots here, 1 = black */
static int sim_slot[SLOTS]; /* the finger in each slot, counted from 1 over the whole script; 0 = free */
static char sim_installed[8][64];
static int sim_programs;
static struct { int code; double ms; } sim_app[64];
static int sim_apps, sim_app_at;
static double sim_wake[64];
static int sim_wakes, sim_wake_at;
/* The battery, the links, the light and the Wi-Fi switch's file, and the script's changes to them. */
enum { V_BATT, V_CHARGING, V_WIFI, V_MAC, V_LIGHT, V_WIFIOFF, V_RSSI, VALS };
static char sim_ssid[33] = "Home";
static int sim_val[VALS] = {72, 0, 1, 1, 3238, 0, -50};
static struct { double t; int key, v; } sim_set[1024];
static int sim_sets, sim_set_at, sim_dumps;

static void sim_tick(void) {
    for (; sim_jump_at < sim_jumps && sim_jump[sim_jump_at].t <= sim_now; sim_jump_at++) sim_off += sim_jump[sim_jump_at].ms;
    for (; sim_set_at < sim_sets && sim_set[sim_set_at].t <= sim_now; sim_set_at++) sim_val[sim_set[sim_set_at].key] = sim_set[sim_set_at].v;
}
/* shell.h's device part: the clocks */
static double sh_dev_steady_ms(void) { return sim_now; }
static double sh_dev_wall_ms(void) { sim_tick(); return sim_now + sim_off; }
static long long sh_dev_seconds(void) { return (long long)(sh_dev_wall_ms() / 1000); }
/* apps/realkeys.h runs on the stand-in's clock (RK_TEST_CLOCK in desk.c) */
long long rk_test_clock(void) { return (long long)(sim_now - sim_start); }
static void stop_setup(void) {}
static double sim_end; /* the script is over: so is the test */
static int stop_asked(void) { return sim_now - sim_start > sim_end; }
static FILE *log_open(void) { return stdout; }
static void touch_state_read(void) {}
static void touch_state_write(void) { printf("[%7.0f] touch state saved: %d %d\n", sim_now - sim_start, tx, ty); }

static void sim_add(double t, int what, int x, int y, int finger) {
    if (sim_evs >= SIM_EVS) return;
    sim_ev[sim_evs] = (sim_event){t, what, x, y, finger, sim_evs};
    sim_evs++;
}
static int sim_order(const void *a, const void *b) { /* by time; in script order at the same time */
    const sim_event *p = a, *q = b;
    return p->t < q->t ? -1 : p->t > q->t ? 1 : p->seq - q->seq;
}
static void sim_change(double t, int key, int v) {
    if (sim_sets < 1024) sim_set[sim_sets].t = t, sim_set[sim_sets].key = key, sim_set[sim_sets++].v = v;
}

static int screen_open(void) {
    const char *path = getenv("DESK_SIM_SCRIPT");
    FILE *f = path ? fopen(path, "r") : 0;
    char line[256], word[32], extra[32];
    double t = 0;
    int a, b, c, d, e, fingers = 1, hand[10] = {0}; /* hand: the script's fingers N */
    sim_start = 1797532200e3 + 15 * 3600e3 + 42 * 60e3; /* 18 Dec 2026, 15:42 in India */
    if (!f) { fprintf(stderr, "sim: no script\n"); return -1; }
    while (fgets(line, sizeof line, f)) {
        a = b = 0;
        if (sscanf(line, "%31s %d%*[: ]%d", word, &a, &b) < 1 || word[0] == '#') continue;
        if (!strcmp(word, "clock")) sim_start = 1797532200e3 + a * 3600e3 + b * 60e3;
        else if (!strcmp(word, "after")) t += a;
        else if (!strcmp(word, "tap")) { sim_add(t, DOWN, a * 2, b * 2, fingers); sim_add(t + 50, UP, a * 2, b * 2, fingers++); }
        else if (!strcmp(word, "swipe") && sscanf(line, "%31s %d %d %d %d %d", word, &a, &b, &c, &d, &e) == 6 && e > 0) {
            sim_add(t, DOWN, a * 2, b * 2, fingers);
            for (int k = 20; k < e; k += 20) /* the straight line between the two places, in screen dots */
                sim_add(t + k, MOVE, (int)floor(2 * (a + (c - a) * (double)k / e) + 0.5), (int)floor(2 * (b + (d - b) * (double)k / e) + 0.5), fingers);
            sim_add(t + e, MOVE, c * 2, d * 2, fingers);
            sim_add(t + e, UP, c * 2, d * 2, fingers++);
        }
        else if (!strcmp(word, "down") && sscanf(line, "%31s %d %d %d", word, &a, &b, &c) == 4 && a >= 0 && a < 10) sim_add(t, DOWN, b, c, hand[a] = fingers++);
        else if (!strcmp(word, "move") && sscanf(line, "%31s %d %d %d", word, &a, &b, &c) == 4 && a >= 0 && a < 10) sim_add(t, MOVE, b, c, hand[a]);
        else if (!strcmp(word, "up") && a >= 0 && a < 10) sim_add(t, UP, -1, 0, hand[a]); /* where it was last */
        else if (!strcmp(word, "lost")) sim_add(t, LOST, 0, 0, -1);
        else if (!strcmp(word, "rk") && sim_texts < 256) { /* "rk LINE": the Mac writes this line into the pipe now (apps/realkeys.h) */
            const char *p = strchr(line, ' ');
            snprintf(sim_text[sim_texts], sizeof sim_text[0], "%s", p ? p + 1 : "");
            sim_text[sim_texts][strcspn(sim_text[sim_texts], "\n")] = 0;
            sim_add(t, RKLINE, sim_texts++, 0, -1);
        }
        else if (!strcmp(word, "dumpd") && sim_texts < 256 && sscanf(line, "%*s %159s", sim_text[sim_texts]) == 1) sim_add(t, DUMPD, sim_texts++, 0, -1); /* what the display shows, packed, to this file */
        else if (!strcmp(word, "rkreopen")) sim_add(t, RKREOPEN, 0, 0, -1);
        else if (!strcmp(word, "installed") && sim_programs < 8 && sscanf(line, "%*s %63s", sim_installed[sim_programs]) == 1) sim_programs++;
        else if (!strcmp(word, "power")) sim_add(t, POWER, 0, 0, -1);
        else if (!strcmp(word, "jump") && sim_jumps < 16) { sim_jump[sim_jumps].t = t; sim_jump[sim_jumps++].ms = a; }
        else if (!strcmp(word, "app") && sim_apps < 64) { sim_app[sim_apps].code = a; sim_app[sim_apps++].ms = b; }
        else if (!strcmp(word, "wake") && sim_wakes < 64) sim_wake[sim_wakes++] = a;
        else if (!strcmp(word, "battery")) {
            extra[0] = 0;
            sscanf(line, "%31s %d %31s", word, &a, extra);
            sim_change(t, V_BATT, a), sim_change(t, V_CHARGING, !strcmp(extra, "charging"));
        }
        else if (!strcmp(word, "ssid")) sscanf(line, "%*s %32[^\n]", sim_ssid);
        else if (!strcmp(word, "wifi")) sim_change(t, V_WIFI, a);
        else if (!strcmp(word, "rssi")) sim_change(t, V_RSSI, a);
        else if (!strcmp(word, "mac")) sim_change(t, V_MAC, a);
        else if (!strcmp(word, "light")) sim_change(t, V_LIGHT, a);
        else if (!strcmp(word, "wifioff")) sim_change(t, V_WIFIOFF, a);
        else { fprintf(stderr, "sim: cannot read: %s", line); return -1; }
    }
    fclose(f);
    sim_end = t + 1000;
    qsort(sim_ev, sim_evs, sizeof *sim_ev, sim_order);
    for (int i = 0; i < sim_evs; i++) sim_ev[i].t += sim_start;
    for (int i = 0; i < sim_jumps; i++) sim_jump[i].t += sim_start;
    for (int i = 0; i < sim_sets; i++) sim_set[i].t += sim_start;
    sim_now = sim_start;
    sim_tick();
    memset(sim_fb, 0x80, sizeof sim_fb); /* grey: no picture yet */
    return 0;
}

/* ---- the screen -------------------------------------------------------------- */

/* Packs the frame buffer like the pictures. Returns 0 if a dot is neither black nor white. */
static int sim_pack(uint8_t *packed) {
    int clean = 1;
    memset(packed, 0, PIC);
    for (int y = 0; y < H; y++)
        for (int x = 0; x < W; x++) {
            uint8_t v = fb[y * pitch + x];
            if (v == 0x00) packed[y * ROW + x / 8] |= 0x80 >> (x & 7);
            else if (v != 0xFF) clean = 0;
        }
    return clean;
}
/* Rows 40..1447 equal the page house.h has drawn; with panel, everywhere but the Control Panel's window. */
static int drawn;
static int sim_same(int panel) {
    for (int y = 40; y < H; y++) {
        const uint8_t *a = fb + (size_t)y * pitch, *b = house_page + (size_t)y * W;
        if (!panel || y < SH_PANEL_TOP || y > SH_PANEL_BOTTOM) { if (memcmp(a, b, W)) return 0; }
        else if (memcmp(a, b, 24) || memcmp(a + 1048, b + 1048, W - 1048)) return 0;
    }
    return 1;
}
/* With DESK_SIM_DUMP=DIR: writes what the panel would show to DIR/NNNN.bit and ends the line with its number. */
static void sim_dump(const uint8_t *packed) {
    const char *dir = getenv("DESK_SIM_DUMP");
    char path[512];
    static uint8_t shown[PIC];
    if (!dir) return;
    mkdir(dir, 0755);
    snprintf(path, sizeof path, "%s/%04d.bit", dir, ++sim_dumps);
    memcpy(shown, packed, PIC);
    if (sh_inv_any())
        for (int y = 0; y < H; y++)
            for (int x = 0; x < W; x++)
                if (sh_inv_get(x, y)) shown[(size_t)y * ROW + x / 8] ^= (uint8_t)(0x80 >> (x & 7));
    FILE *f = fopen(path, "wb");
    if (!f || fwrite(shown, 1, PIC, f) != PIC) fprintf(stderr, "sim: cannot write %s\n", path);
    if (f) fclose(f);
    printf(" dump=%04d", sim_dumps);
}
/* Copies a box of the frame buffer into what the display shows. */
static void sim_shadow(int x, int y, int w, int h) {
    for (int j = y; j < y + h && j < H; j++)
        for (int i = x; i < x + w && i < W; i++) {
            uint8_t bit = (uint8_t)(0x80 >> (i & 7));
            if (fb[j * pitch + i] == 0x00) sim_disp[j * ROW + i / 8] |= bit;
            else sim_disp[j * ROW + i / 8] &= (uint8_t)~bit;
        }
}
static void refresh(int wave, int full) {
    static uint8_t packed[PIC];
    const char *name = "NOT A PICTURE";
    char with_panel[64];
    int clean = sim_pack(packed);
    int inv = sh_dark_flags() != 0;
    sh_inv_note(0, 0, W, H, inv);
    sim_shadow(0, 0, W, H);
    if (clean && sim_same(0)) name = pic_name[drawn];
    else if (clean && sim_same(1)) snprintf(with_panel, sizeof with_panel, "%s+panel", pic_name[drawn]), name = with_panel;
    printf("[%7.0f] screen %s full=%d picture=%s", sim_now - sim_start, wave == A2 ? "A2" : wave == GC16 ? "GC16" : "?", full, name);
    sim_dump(packed);
    if (inv) printf(" inv=1");
    printf("\n");
    sim_now += wave == A2 ? SIM_A2_MS : SIM_GC16_MS;
}
static void refresh_part(int top, int bottom, const char *what) {
    static uint8_t packed[PIC];
    int inv = sh_dark_flags() != 0;
    sh_inv_note(0, top, W, bottom - top + 1, inv);
    sim_shadow(0, top, W, bottom - top + 1);
    printf("[%7.0f] part A2 rows=%d-%d what=%s", sim_now - sim_start, top, bottom, what);
    if (getenv("DESK_SIM_DUMP")) sim_pack(packed), sim_dump(packed);
    if (inv) printf(" inv=1");
    printf("\n");
    sim_now += SIM_A2_MS;
}

/* A box in the fast mode (the Mac's arrow, desk.c): its dots as they are in the frame buffer now. */
static void update_box(int x, int y, int w, int h, int wave) {
    sh_inv_note(x, y, w, h, sh_dark_flags() != 0);
    sim_shadow(x, y, w, h);
    printf("[%7.0f] box %s x=%d y=%d w=%d h=%d\n", sim_now - sim_start, wave == A2 ? "A2" : "GC16", x, y, w, h);
    sim_now += 20;
}

/* A piece of the house. */
static void update_piece(int x, int y, int w, int h) {
    sh_inv_note(x, y, w, h, sh_dark_flags() != 0);
    sim_shadow(x, y, w, h);
    printf("[%7.0f] piece x=%d y=%d w=%d h=%d\n", sim_now - sim_start, x, y, w, h);
    sim_now += 5;
}
static void pause_ms(double ms) { if (ms > 0) sim_now += ms; }

/* ---- touch ------------------------------------------------------------------- */

static int input_open(void) { (void)touch_init, (void)touch_set, (void)touch_feed; return 0; } /* the record reader is tested in test_logic.c */
static int can_run(const char *path) {
    for (int i = 0; i < sim_programs; i++) if (!strcmp(path, sim_installed[i])) return 1;
    return 0;
}
/* As on the Kindle: what happened by now, one thing after the other, but the power button first. */
/* A line into the Mac's pipe; the display's dots to a file; the pipe closed and opened again. */
static int sim_rk_fd = -1;
static void sim_special(const sim_event *e) {
    if (e->what == RKLINE) {
        if (sim_rk_fd < 0 && rk_where() == 0) sim_rk_fd = open(rk_path_, O_RDWR | O_NONBLOCK);
        char b[200];
        int n = snprintf(b, sizeof b, "%s\n", sim_text[e->x]);
        if (sim_rk_fd < 0 || write(sim_rk_fd, b, (size_t)n) != n) fprintf(stderr, "sim: rk: no pipe (INK_SESSION_DIR?)\n");
    } else if (e->what == DUMPD) {
        FILE *f = fopen(sim_text[e->x], "wb");
        if (!f || fwrite(sim_disp, 1, PIC, f) != PIC) fprintf(stderr, "sim: cannot write %s\n", sim_text[e->x]);
        if (f) fclose(f);
    } else if (e->what == RKREOPEN) rk_close(), rk_open();
}
static int input_next(report *r) {
    static int lx[SLOTS], ly[SLOTS]; /* each slot's last place */
    sim_tick();
    *r = (report){0};
    for (int i = sim_at; i < sim_evs && sim_ev[i].t <= sim_now; i++)
        if (sim_ev[i].what == POWER) { sim_ev[i].what = NOTHING; return r->what = POWER; }
    while (sim_at < sim_evs && sim_ev[sim_at].t <= sim_now) {
        const sim_event *e = &sim_ev[sim_at++];
        int s = 0, who = e->what == DOWN ? 0 : e->finger;
        if (e->what == NOTHING) continue;
        if (e->what == RKLINE || e->what == DUMPD || e->what == RKREOPEN) { sim_special(e); continue; }
        if (e->what == LOST) { memset(sim_slot, 0, sizeof sim_slot); return r->what = LOST; }
        while (s < SLOTS && sim_slot[s] != who) s++;
        if (s == SLOTS) continue; /* no such finger is down */
        sim_slot[s] = e->what == UP ? 0 : e->finger;
        if (e->x >= 0) lx[s] = e->x, ly[s] = e->y;
        *r = (report){e->what, s, lx[s], ly[s], e->t + sim_off}; /* the kernel stamps touches with the wall clock */
        return r->what;
    }
    return NOTHING;
}
static void input_wait(int ms) {
    if (sim_at < sim_evs && sim_ev[sim_at].t <= sim_now) return;
    sim_now = sim_at < sim_evs && sim_ev[sim_at].t < sim_now + ms ? sim_ev[sim_at].t : sim_now + ms;
}

/* ---- apps; and shell.h's device part: the battery, the links, the light, Wi-Fi and sleep -- */

static int run_child(const char *cmd) {
    int code = sim_app_at < sim_apps ? sim_app[sim_app_at].code : 0;
    double ms = sim_app_at < sim_apps ? sim_app[sim_app_at].ms : 5000;
    sim_app_at++;
    printf("[%7.0f] start %s\n", sim_now - sim_start, cmd);
    sim_now += ms;
    return code;
}
static int sim_strength;
static void sh_dev_status(sh_status *s) {
    sim_tick();
    s->batt = sim_val[V_BATT], s->charging = sim_val[V_CHARGING], s->wifi = sim_strength = sim_val[V_WIFI] ? sh_wifi_level(sim_strength, sim_val[V_RSSI]) : 0, s->mac = sim_val[V_MAC];
    const char *beat = getenv("SIM_MAC_LINK");
    if (beat) s->mac = sh_mac_link(beat);
    if (s->wifi) snprintf(s->ssid, sizeof s->ssid, "%s", sim_ssid);
}
static int sh_dev_light_get(void) { sim_tick(); return sim_val[V_LIGHT]; }
static void sh_dev_light_set(int v) { sim_val[V_LIGHT] = v; printf("[%7.0f] light %d\n", sim_now - sim_start, v); }
static void sh_dev_light_save(int v) { printf("[%7.0f] save light %d\n", sim_now - sim_start, v); }
static int sh_dev_wifi_off_marked(void) { sim_tick(); return sim_val[V_WIFIOFF]; }
static void sh_dev_wifi_switch(int on) { sim_val[V_WIFIOFF] = !on; printf("[%7.0f] wifi %s\n", sim_now - sim_start, on ? "on" : "off"); }
static void sh_dev_sleep(void) {
    printf("[%7.0f] sleep\n", sim_now - sim_start);
    sim_now += sim_wake_at < sim_wakes ? sim_wake[sim_wake_at++] : 60000;
    printf("[%7.0f] wake\n", sim_now - sim_start);
}
static int sh_dev_shot(const uint8_t *dots, int p, int w, int h, const char *path) {
    int r = shot_png(dots, p, w, h, path);
    if (r) printf("[%7.0f] shot failed\n", sim_now - sim_start);
    else printf("[%7.0f] shot %s %d %d\n", sim_now - sim_start, path, w, h);
    return r;
}
