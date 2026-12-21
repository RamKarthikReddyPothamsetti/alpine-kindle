/* illusions: pictures and two moving toys (more; apps/SPEC-illusions.md).
 *
 * The list is read from /root/apps/illusions.d (INK_ILLUSIONS in the stand-in). Pictures are 1072 x 1448
 * 8-bit grey PGM (P5); "Stripes" needs stripes-1.pgm to stripes-6.pgm at 900 x 700. The toys draw only changed
 * dots with A2, waiting panel_ms(1) between steps, and clean up with a partial GC16 when the finger rests. */
#include "ui.h"
#include "hand.h"
#include "handui.h"
#include "gest.h"
#include <ctype.h>
#include <dirent.h>
#include <limits.h>
#include <stdint.h>
#include <sys/stat.h>

#define ILLUSIONS_DIR "/root/apps/illusions.d"
#define LIST_TOP (HEADER_H + 38)
#define LIST_ROW_H 112
#define PIC_W 1072
#define PIC_H 1448
#define STRIPES_W 900
#define STRIPES_H 700
#define STRIPES_B ((STRIPES_W + 7) / 8)
#define STRIPES_N 6
#define TOY_CLEAN_MS 1000

static double now_ms(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}
static int mod_pos(int v, int m) { v %= m; return v < 0 ? v + m : v; }

/* ---- files and PGM --------------------------------------------------------------------------------------------- */

static const char *image_dir(void) {
    const char *e = getenv("INK_ILLUSIONS");
    return e && *e ? e : ILLUSIONS_DIR;
}
static void path_join(char *out, size_t cap, const char *dir, const char *name) {
    snprintf(out, cap, "%s/%s", dir, name);
}

/* Reads one whitespace/comments separated token; *c is the byte already read after it. */
static int pgm_token(FILE *f, int *c, char *out, int cap) {
    for (;;) {
        if (*c == '#') { do *c = fgetc(f); while (*c != EOF && *c != '\n'); }
        else if (*c != EOF && isspace(*c)) *c = fgetc(f);
        else break;
    }
    if (*c == EOF) return 0;
    int n = 0;
    while (*c != EOF && !isspace(*c) && *c != '#') {
        if (n + 1 < cap) out[n++] = (char)*c;
        *c = fgetc(f);
    }
    out[n] = 0;
    return n > 0;
}
static int pgm_num(FILE *f, int *c, int *out) {
    char tok[32];
    if (!pgm_token(f, c, tok, sizeof tok)) return 0;
    long v = 0;
    for (char *p = tok; *p; p++) {
        if (!isdigit((unsigned char)*p) || v > 1000000) return 0;
        v = v * 10 + (*p - '0');
    }
    *out = (int)v;
    return 1;
}
static int pgm_parse(FILE *f, int *w, int *h, long *off, long *size) {
    int c = fgetc(f), pw = 0, ph = 0, mv = 0;
    char magic[8];
    if (!pgm_token(f, &c, magic, sizeof magic) || strcmp(magic, "P5")) return 0;
    if (!pgm_num(f, &c, &pw) || !pgm_num(f, &c, &ph) || !pgm_num(f, &c, &mv)) return 0;
    if (pw <= 0 || ph <= 0 || pw > 10000 || ph > 10000 || mv != 255) return 0;
    if (c == EOF || !isspace(c)) return 0; /* the byte after maxval is already read */
    if (c == '\r') {
        int d = fgetc(f);
        if (d != '\n' && d != EOF) ungetc(d, f);
    }
    long at = ftell(f);
    if (at < 0 || fseek(f, 0, SEEK_END) != 0) return 0;
    long end = ftell(f);
    if (end < at || end - at < (long)pw * (long)ph) return 0;
    *w = pw, *h = ph, *off = at, *size = end;
    return 1;
}
static int pgm_info(const char *path, int *w, int *h, long *off) {
    FILE *f = fopen(path, "rb");
    if (!f) return 0;
    long size = 0;
    int ok = pgm_parse(f, w, h, off, &size);
    fclose(f);
    return ok;
}
static int pgm_load(const char *path, int w, int h, unsigned char *buf) {
    int pw = 0, ph = 0;
    long off = 0;
    if (!pgm_info(path, &pw, &ph, &off) || pw != w || ph != h) return 0;
    FILE *f = fopen(path, "rb");
    if (!f) return 0;
    int ok = fseek(f, off, SEEK_SET) == 0 && fread(buf, 1, (size_t)w * (size_t)h, f) == (size_t)w * (size_t)h;
    fclose(f);
    return ok;
}

/* ---- what the first page lists -------------------------------------------------------------------------------- */

enum { IK_PIC, IK_STRIPES, IK_RIPPLES, IK_NONE };
typedef struct { char label[300]; char file[PATH_MAX]; int kind, pic; } item;
static item *items;
static int nitems;
static char **pics;
static int npics;

static int is_stripe_name(const char *n) {
    static const char *const s[STRIPES_N] = {"stripes-1.pgm", "stripes-2.pgm", "stripes-3.pgm",
                                             "stripes-4.pgm", "stripes-5.pgm", "stripes-6.pgm"};
    for (int i = 0; i < STRIPES_N; i++) if (!strcmp(n, s[i])) return 1;
    return 0;
}
static void label_from_file(const char *fn, char *out, size_t cap) {
    char tmp[512];
    snprintf(tmp, sizeof tmp, "%s", fn);
    size_t l = strlen(tmp);
    if (l > 4 && !strcasecmp(tmp + l - 4, ".pgm")) tmp[l - 4] = 0;
    char *p = tmp, *q = p;
    while (isdigit((unsigned char)*q)) q++;
    if (q > p && *q == '-') p = q + 1;
    size_t o = 0;
    int space = 0;
    for (; *p && o + 1 < cap; p++) {
        unsigned char ch = (unsigned char)*p;
        if (ch == '-' || ch == '_') ch = ' ';
        if (isspace(ch)) { if (o) space = 1; continue; }
        if (space && o + 1 < cap) out[o++] = ' ';
        space = 0;
        out[o++] = (char)ch;
    }
    out[o] = 0;
    for (char *r = out; *r; r++)
        if (isalpha((unsigned char)*r)) { *r = (char)toupper((unsigned char)*r); break; }
    if (!out[0]) snprintf(out, cap, "%s", fn);
}
static int name_cmp(const void *a, const void *b) {
    return strcmp(*(char *const *)a, *(char *const *)b);
}
static void items_free(void) {
    free(items), items = 0, nitems = 0;
    for (int i = 0; i < npics; i++) free(pics[i]);
    free(pics), pics = 0, npics = 0;
}
static int items_add(const char *label, const char *file, int kind, int pic) {
    item *n = realloc(items, (size_t)(nitems + 1) * sizeof *n);
    if (!n) return 0;
    items = n;
    memset(&items[nitems], 0, sizeof items[nitems]);
    snprintf(items[nitems].label, sizeof items[nitems].label, "%s", label);
    if (file) snprintf(items[nitems].file, sizeof items[nitems].file, "%s", file);
    items[nitems].kind = kind, items[nitems].pic = pic;
    nitems++;
    return 1;
}
/* Reads the folder afresh. Returns 0 only when memory ran out. */
static int scan_items(void) {
    items_free();
    const char *dir = image_dir();
    DIR *d = opendir(dir);
    char **names = 0;
    int nnames = 0, cap = 0;
    if (d) {
        struct dirent *de;
        while ((de = readdir(d)) != 0) {
            const char *n = de->d_name;
            size_t l = strlen(n);
            if (n[0] == '.' || l < 5 || strcasecmp(n + l - 4, ".pgm") || is_stripe_name(n)) continue;
            if (nnames == cap) {
                int nc = cap ? cap * 2 : 16;
                char **p = realloc(names, (size_t)nc * sizeof *p);
                if (!p) break;
                names = p, cap = nc;
            }
            names[nnames] = strdup(n);
            if (!names[nnames]) break;
            nnames++;
        }
        closedir(d);
    }
    if (nnames > 1) qsort(names, (size_t)nnames, sizeof *names, name_cmp);
    for (int i = 0; i < nnames; i++) {
        char path[PATH_MAX];
        int w = 0, h = 0;
        long off = 0;
        path_join(path, sizeof path, dir, names[i]);
        struct stat st;
        if (stat(path, &st) == 0 && S_ISREG(st.st_mode) && pgm_info(path, &w, &h, &off) &&
            w == PIC_W && h == PIC_H) {
            char label[300];
            label_from_file(names[i], label, sizeof label);
            char **np = realloc(pics, (size_t)(npics + 1) * sizeof *pics);
            if (!np) break;
            pics = np;
            pics[npics] = strdup(path);
            if (!pics[npics]) break;
            if (!items_add(label, path, IK_PIC, npics)) break;
            npics++;
        }
        free(names[i]), names[i] = 0;
    }
    free(names);
    if (npics == 0 && !items_add("No pictures yet", 0, IK_NONE, -1)) return 0;

    int have_stripes = 1;
    for (int i = 1; i <= STRIPES_N && have_stripes; i++) {
        char name[32], path[PATH_MAX];
        snprintf(name, sizeof name, "stripes-%d.pgm", i);
        path_join(path, sizeof path, dir, name);
        int w = 0, h = 0;
        long off = 0;
        if (!pgm_info(path, &w, &h, &off) || w != STRIPES_W || h != STRIPES_H) have_stripes = 0;
    }
    if (have_stripes && !items_add("Stripes", 0, IK_STRIPES, -1)) return 0;
    if (!items_add("Ripples", 0, IK_RIPPLES, -1)) return 0;
    return 1;
}
static int list_rows(void) { return (H - LIST_TOP) / LIST_ROW_H; }
static rect list_row_rect(int i) {
    return (rect){MARGIN, LIST_TOP + i * LIST_ROW_H, W - 2 * MARGIN, LIST_ROW_H};
}
static int list_row_at(int y) {
    if (y < LIST_TOP) return -1;
    int i = (y - LIST_TOP) / LIST_ROW_H;
    if (i < 0 || i >= nitems || i >= list_rows()) return -1;
    return y < LIST_TOP + (i + 1) * LIST_ROW_H ? i : -1;
}

/* ---- drawing: list, picture, toys ------------------------------------------------------------------------------ */

static void draw_list(void) {
    header("Illusions");
    int rows = list_rows();
    for (int i = 0; i < nitems && i < rows; i++) {
        int y = LIST_TOP + i * LIST_ROW_H;
        char fit[300];
        text_fit(&f_ui_bold, 37, items[i].label, W - 2 * MARGIN - 16, fit, sizeof fit);
        text(&f_ui_bold, 37, MARGIN, y + LIST_ROW_H / 2 - 21, fit, BLACK);
        if (i + 1 < nitems && i + 1 < rows) hand_rule(MARGIN, W - MARGIN, y + LIST_ROW_H - 1, 2.6f);
    }
}
static void list_show(void) {
    draw_list();
    refresh(0, 0, W, H, WF_GC16, 0, 0);
}

static int chosen_kind, chosen_pic;
static int list_screen(void) {
    list_show();
    int down = 0, dx = 0, dy = 0, moved = 0;
    for (;;) {
        event e = input_wait(-1);
        if (e.type == EV_POWER) { press_off(); sleep_now(); continue; }
        if (e.type == EV_DOWN) {
            down = 1, dx = e.x, dy = e.y, moved = 0;
            if (hit(back_btn, e.x, e.y)) press_on(back_btn);
            else {
                int r = list_row_at(e.y);
                if (r >= 0 && items[r].kind != IK_NONE && hit(list_row_rect(r), e.x, e.y)) {
                    rect rr = list_row_rect(r);
                    rr.h -= 2;
                    press_on(rr);
                }
            }
            continue;
        }
        if (e.type == EV_MOVE) {
            if (down && (abs(e.x - dx) >= GEST_DEAD || abs(e.y - dy) >= GEST_DEAD)) moved = 1, press_off();
            continue;
        }
        if (e.type != EV_TAP) continue;
        down = 0;
        if (e.x == -1000 && e.y == -1000) { press_off(); continue; }
        if (gest_nav(&e) == 1) { press_forget(); return 0; } /* Back leads out of the app from here (his no. 96) */
        if (moved || gest_moved(&e)) { press_off(); continue; }
        if (hit(back_btn, e.x, e.y)) { press_forget(); return 0; }
        int r = list_row_at(e.y);
        if (r >= 0 && items[r].kind != IK_NONE && hit(list_row_rect(r), e.x, e.y)) {
            press_forget();
            chosen_kind = items[r].kind, chosen_pic = items[r].pic;
            return 1;
        }
        press_off();
    }
}

static unsigned char *load_picture(int *idx) {
    if (npics <= 0) return 0;
    if (*idx < 0 || *idx >= npics) *idx = 0;
    unsigned char *px = malloc((size_t)PIC_W * PIC_H);
    if (!px) return 0;
    if (!pgm_load(pics[*idx], PIC_W, PIC_H, px)) { free(px); return 0; }
    return px;
}
static void draw_picture_buf(const unsigned char *px) {
    for (int y = 0; y < H; y++) memcpy(fb + (size_t)y * PITCH, px + (size_t)y * PIC_W, (size_t)W);
}
static void picture_screen(int pic) {
    int idx = pic;
    unsigned char *px = load_picture(&idx);
    if (!px) return;
    ink_bar_hide();
    ink_dark_off_for_this(1);
    for (;;) {
        draw_picture_buf(px);
        refresh(0, 0, W, H, WF_GC16, 1, 0);
        int act = 0;
        while (!act) {
            event e = input_wait(-1);
            if (e.type == EV_POWER) { sleep_now(); continue; }
            if (e.type != EV_TAP) continue;
            if (e.x == -1000 && e.y == -1000) continue;
            if (gest_nav(&e) == 1) { act = 1; break; }
            if (gest_moved(&e)) continue;
            if (e.x < W / 3) act = 2;
            else if (e.x >= W * 2 / 3) act = 3;
            else act = 1;
        }
        if (act == 1) break;
        int next = act == 3 ? (idx + 1) % npics : (idx + npics - 1) % npics;
        unsigned char *np = load_picture(&next);
        if (!np) break;
        free(px), px = np, idx = next;
    }
    free(px);
    ink_bar_show();
    ink_dark_off_for_this(0);
}

/* 1 bit a dot in memory, expanded to grey bytes with a table. */
static unsigned char expand_tab[256][8];
static void expand_init(void) {
    for (int b = 0; b < 256; b++)
        for (int k = 0; k < 8; k++) expand_tab[b][k] = (b & (0x80 >> k)) ? 0 : 255;
}

/* ---- toy Stripes ---------------------------------------------------------------------------------------------- */

static unsigned char *stripe_img, *stripe_cur, *stripe_prev;
static unsigned char stripe_bar[30][STRIPES_B], stripe_gap[30][STRIPES_B];
static int stripe_ready;

static int stripes_prepare(void) {
    if (stripe_ready) return 1;
    memset(stripe_bar, 0, sizeof stripe_bar), memset(stripe_gap, 0, sizeof stripe_gap);
    for (int g = 0; g < 30; g++)
        for (int x = 0; x < STRIPES_W; x++) {
            int in_gap = mod_pos(x - g, 30) < 5;
            int j = x >> 3;
            unsigned char bit = (unsigned char)(0x80u >> (x & 7));
            if (in_gap) stripe_gap[g][j] |= bit; else stripe_bar[g][j] |= bit;
        }
    stripe_img = calloc((size_t)STRIPES_B * STRIPES_H, 1);
    stripe_cur = calloc((size_t)STRIPES_B * STRIPES_H, 1);
    stripe_prev = calloc((size_t)STRIPES_B * STRIPES_H, 1);
    unsigned char *frame = malloc((size_t)STRIPES_W * STRIPES_H);
    if (!stripe_img || !stripe_cur || !stripe_prev || !frame) {
        free(stripe_img), free(stripe_cur), free(stripe_prev), free(frame);
        stripe_img = stripe_cur = stripe_prev = 0;
        return 0;
    }
    const char *dir = image_dir();
    for (int k = 0; k < STRIPES_N; k++) {
        char name[32], path[PATH_MAX];
        snprintf(name, sizeof name, "stripes-%d.pgm", k + 1);
        path_join(path, sizeof path, dir, name);
        if (!pgm_load(path, STRIPES_W, STRIPES_H, frame)) {
            free(frame), free(stripe_img), free(stripe_cur), free(stripe_prev);
            stripe_img = stripe_cur = stripe_prev = 0;
            return 0;
        }
        for (int y = 0; y < STRIPES_H; y++) {
            const unsigned char *src = frame + (size_t)y * STRIPES_W;
            unsigned char *dst = stripe_img + (size_t)y * STRIPES_B;
            for (int j = k; j < STRIPES_W / 5; j += STRIPES_N) {
                int x0 = j * 5;
                for (int d = 0; d < 5; d++) {
                    int x = x0 + d;
                    if (src[x] < 128) dst[x >> 3] |= (unsigned char)(0x80u >> (x & 7));
                }
            }
        }
    }
    free(frame);
    stripe_ready = 1;
    return 1;
}
static void stripe_row_expand(int y) {
    const unsigned char *row = stripe_cur + (size_t)y * STRIPES_B;
    unsigned char *dst = fb + (size_t)((H - STRIPES_H) / 2 + y) * PITCH + (W - STRIPES_W) / 2;
    for (int j = 0; j < STRIPES_B; j++) memcpy(dst + j * 8, expand_tab[row[j]], 8);
}
/* Renders grating offset g. Returns the changed box in toy coords (x,y,w,h); w=0 when nothing changed. */
static int stripes_render(int g, int *bx, int *by, int *bw, int *bh) {
    unsigned char *cur = stripe_cur, *prev = stripe_prev;
    const unsigned char *bar = stripe_bar[g], *gap = stripe_gap[g];
    int minx = STRIPES_W, maxx = -1, miny = STRIPES_H, maxy = -1;
    for (int y = 0; y < STRIPES_H; y++) {
        const unsigned char *src = stripe_img + (size_t)y * STRIPES_B;
        unsigned char *c = cur + (size_t)y * STRIPES_B, *p = prev + (size_t)y * STRIPES_B;
        int row_lo = STRIPES_B, row_hi = -1;
        for (int j = 0; j < STRIPES_B; j++) {
            unsigned char b = (unsigned char)(bar[j] | (src[j] & gap[j]));
            c[j] = b;
            unsigned char d = (unsigned char)(b ^ p[j]);
            if (d) {
                if (row_lo > j) row_lo = j;
                row_hi = j;
            }
        }
        if (row_lo <= row_hi) {
            if (y < miny) miny = y;
            if (y > maxy) maxy = y;
            /* exact first and last dots in the first and last differing bytes */
            unsigned char dlo = (unsigned char)(c[row_lo] ^ p[row_lo]);
            unsigned char dhi = (unsigned char)(c[row_hi] ^ p[row_hi]);
            int lo = row_lo * 8 + (__builtin_clz((unsigned)dlo) - 24);
            int hi = row_hi * 8 + (7 - __builtin_ctz((unsigned)dhi));
            if (lo < minx) minx = lo;
            if (hi > maxx) maxx = hi;
            stripe_row_expand(y);
        }
    }
    stripe_cur = stripe_prev, stripe_prev = cur;
    if (maxx < minx || maxy < miny) { *bw = 0; return 0; }
    *bx = minx, *by = miny, *bw = maxx - minx + 1, *bh = maxy - miny + 1;
    return 1;
}
static void stripes_screen(void) {
    ink_bar_hide();
    ink_dark_off_for_this(1);
    if (!stripes_prepare()) { ink_bar_show(); ink_dark_off_for_this(0); return; }
    memset(stripe_cur, 0, (size_t)STRIPES_B * STRIPES_H);
    memset(stripe_prev, 0, (size_t)STRIPES_B * STRIPES_H);
    fill(0, 0, W, H, WHITE);
    const int ox = (W - STRIPES_W) / 2, oy = (H - STRIPES_H) / 2;
    int bx, by, bw, bh;
    /* draw the first frame into stripe_cur (prev is all white here) */
    for (int y = 0; y < STRIPES_H; y++) {
        const unsigned char *src = stripe_img + (size_t)y * STRIPES_B;
        unsigned char *c = stripe_cur + (size_t)y * STRIPES_B;
        for (int j = 0; j < STRIPES_B; j++) c[j] = (unsigned char)(stripe_bar[0][j] | (src[j] & stripe_gap[0][j]));
    }
    memcpy(stripe_prev, stripe_cur, (size_t)STRIPES_B * STRIPES_H);
    for (int y = 0; y < STRIPES_H; y++) stripe_row_expand(y);
    refresh(0, 0, W, H, WF_GC16, 0, 0);
    double busy_until = now_ms() + panel_ms(0);

    int g_shown = 0, g_target = 0, start_x = 0, start_g = 0;
    int finger = 0, steps = 0;
    double idle_at = 0;
    int need = 0;
    (void)bx, (void)by, (void)bw, (void)bh;
    for (;;) {
        int leave = 0;
        for (; evq_head != evq_tail;) {
            event e = input_wait(0);
            if (e.type == EV_POWER) { finger = 0; idle_at = 0; sleep_now(); continue; }
            if (e.type == EV_DOWN) {
                finger = 1, start_x = e.x, start_g = g_target, idle_at = 0;
                continue;
            }
            if (e.type == EV_MOVE) {
                finger = 1, idle_at = 0;
                int ng = mod_pos(start_g + (e.x - start_x), 30);
                if (ng != g_target) g_target = ng, need = 1;
                continue;
            }
            if (e.type != EV_TAP) continue;
            if (e.x == -1000 && e.y == -1000) { finger = 0; continue; }
            if (gest_nav(&e) == 1) { leave = 1; break; }
            if (!gest_moved(&e) && e.x >= W / 3 && e.x < W * 2 / 3) { leave = 1; break; }
            if (gest_moved(&e)) {
                int ng = mod_pos(start_g + (e.ux - start_x), 30);
                if (ng != g_target) g_target = ng, need = 1;
            }
            finger = 0, idle_at = now_ms() + TOY_CLEAN_MS;
        }
        if (leave) break;
        for (;;) {
            double now = now_ms();
            if (need && now >= busy_until && g_target != g_shown) {
                if (stripes_render(g_target, &bx, &by, &bw, &bh)) {
                    refresh(ox + bx, oy + by, bw, bh, WF_A2, 0, 0);
                    steps++;
                }
                g_shown = g_target, need = 0;
                busy_until = now_ms() + panel_ms(1);
                continue;
            }
            if (need && g_target == g_shown) need = 0;
            if (!need && !finger && idle_at > 0 && now >= idle_at) {
                if (steps > 0) refresh(0, 0, W, H, WF_GC16, 0, 0);
                steps = 0, idle_at = 0, busy_until = now_ms() + panel_ms(0);
                continue;
            }
            double until = 1e18;
            if (need) until = busy_until;
            if (!finger && idle_at > 0 && idle_at < until) until = idle_at;
            int timeout = -1;
            if (until < 1e17) {
                double left = until - now;
                timeout = left <= 0 ? 1 : (int)ceil(left);
            }
            event e = input_wait(timeout);
            if (e.type == EV_NONE) break;
            /* handle this one here, the rest stay queued for the drain above */
            if (e.type == EV_POWER) { finger = 0; idle_at = 0; sleep_now(); }
            else if (e.type == EV_DOWN) { finger = 1, start_x = e.x, start_g = g_target, idle_at = 0; }
            else if (e.type == EV_MOVE) {
                finger = 1, idle_at = 0;
                int ng = mod_pos(start_g + (e.x - start_x), 30);
                if (ng != g_target) g_target = ng, need = 1;
            } else if (e.type == EV_TAP) {
                if (e.x == -1000 && e.y == -1000) { finger = 0; break; }
                if (gest_nav(&e) == 1) { leave = 1; break; }
                if (!gest_moved(&e) && e.x >= W / 3 && e.x < W * 2 / 3) { leave = 1; break; }
                if (gest_moved(&e)) {
                    int ng = mod_pos(start_g + (e.ux - start_x), 30);
                    if (ng != g_target) g_target = ng, need = 1;
                }
                finger = 0, idle_at = now_ms() + TOY_CLEAN_MS;
            }
            break; /* drain the rest of the report before drawing */
        }
        if (leave) break;
    }
    ink_bar_show();
    ink_dark_off_for_this(0);
}

/* ---- toy Ripples ---------------------------------------------------------------------------------------------- */

static int rip_mw, rip_mb, rip_mh, rip_pb;
static unsigned char *rip_master, *rip_fixed;
static int rip_ready;

/* Master round grating: relative offsets rx in [-(W-1), W-1], ry in [-(H-1), H-1], 1 bit a dot. */
static int ripples_prepare(void) {
    if (rip_ready) return 1;
    rip_pb = (W + 7) / 8;
    rip_mw = 2 * W - 1, rip_mb = (rip_mw + 7) / 8, rip_mh = 2 * H - 1;
    rip_master = calloc((size_t)rip_mb * rip_mh, 1);
    rip_fixed = calloc((size_t)rip_pb * H, 1);
    int *sq = malloc((size_t)W * sizeof *sq);
    if (!rip_master || !rip_fixed || !sq) {
        free(rip_master), free(rip_fixed), free(sq);
        rip_master = rip_fixed = 0;
        return 0;
    }
    for (int x = 0; x < W; x++) sq[x] = x * x;
    for (int ry = -(H - 1); ry <= H - 1; ry++) {
        unsigned char *row = rip_master + (size_t)(ry + H - 1) * rip_mb;
        long ry2 = (long)ry * ry;
        int r = ry < 0 ? -ry : ry;
        long next = (long)(r + 1) * (r + 1);
        for (int rx = 0; rx < W; rx++) {
            long d2 = ry2 + sq[rx];
            while (d2 >= next) { r++; next = (long)(r + 1) * (r + 1); }
            if ((r & 7) < 3) {
                int c1 = (W - 1) + rx, c2 = (W - 1) - rx;
                row[c1 >> 3] |= (unsigned char)(0x80u >> (c1 & 7));
                if (c2 != c1) row[c2 >> 3] |= (unsigned char)(0x80u >> (c2 & 7));
            }
        }
    }
    free(sq);
    /* stationary grating centred on the screen */
    int cx = W / 2, cy = H / 2, bo = W - 1 - cx, q = bo >> 3, sh = bo & 7;
    for (int y = 0; y < H; y++) {
        const unsigned char *m = rip_master + (size_t)(y + (H - 1 - cy)) * rip_mb;
        unsigned char *o = rip_fixed + (size_t)y * rip_pb;
        for (int j = 0; j < rip_pb; j++) {
            unsigned v = ((unsigned)m[q + j] << 8) | m[q + j + 1];
            o[j] = (unsigned char)((v >> (8 - sh)) & 0xFF);
        }
    }
    rip_ready = 1;
    return 1;
}

/* One step: stationary | moving centred at cx,cy. Returns the changed box; w=0 when none. */
static int ripples_render(int cx, int cy, int *bx, int *by, int *bw, int *bh,
                          unsigned char **curp, unsigned char **prevp) {
    unsigned char *cur = *curp, *prev = *prevp;
    int bo = W - 1 - cx, q = bo >> 3, sh = bo & 7;
    int minx = W, maxx = -1, miny = H, maxy = -1;
    for (int y = 0; y < H; y++) {
        const unsigned char *m = rip_master + (size_t)(y + (H - 1 - cy)) * rip_mb;
        const unsigned char *fx = rip_fixed + (size_t)y * rip_pb;
        unsigned char *c = cur + (size_t)y * rip_pb, *p = prev + (size_t)y * rip_pb;
        int row_lo = rip_pb, row_hi = -1;
        for (int j = 0; j < rip_pb; j++) {
            unsigned v = ((unsigned)m[q + j] << 8) | m[q + j + 1];
            unsigned char mb = (unsigned char)((v >> (8 - sh)) & 0xFF);
            unsigned char b = (unsigned char)(fx[j] | mb);
            c[j] = b;
            if (b != p[j]) {
                if (row_lo > j) row_lo = j;
                row_hi = j;
            }
        }
        if (row_lo <= row_hi) {
            if (y < miny) miny = y;
            if (y > maxy) maxy = y;
            unsigned char dlo = (unsigned char)(c[row_lo] ^ p[row_lo]);
            unsigned char dhi = (unsigned char)(c[row_hi] ^ p[row_hi]);
            int lo = row_lo * 8 + (__builtin_clz((unsigned)dlo) - 24);
            int hi = row_hi * 8 + (7 - __builtin_ctz((unsigned)dhi));
            if (lo < minx) minx = lo;
            if (hi > maxx) maxx = hi;
            unsigned char *dst = fb + (size_t)y * PITCH;
            for (int j = 0; j < rip_pb; j++) memcpy(dst + j * 8, expand_tab[c[j]], 8);
        }
    }
    *curp = prev, *prevp = cur;
    if (maxx < minx || maxy < miny) { *bw = 0; return 0; }
    *bx = minx, *by = miny, *bw = maxx - minx + 1, *bh = maxy - miny + 1;
    return 1;
}
static int rip_initial_cx(void) { return W / 2 + 120; }
static int rip_initial_cy(void) { return H / 2 + 80; }

static void ripples_screen(void) {
    ink_bar_hide();
    ink_dark_off_for_this(1);
    if (!ripples_prepare()) { ink_bar_show(); ink_dark_off_for_this(0); return; }
    fill(0, 0, W, H, WHITE);
    unsigned char *cur = calloc((size_t)rip_pb * H, 1), *prev = calloc((size_t)rip_pb * H, 1);
    if (!cur || !prev) { free(cur), free(prev), ink_bar_show(), ink_dark_off_for_this(0); return; }
    int cx_shown = rip_initial_cx(), cy_shown = rip_initial_cy();
    int cx_target = cx_shown, cy_target = cy_shown;
    int bx, by, bw, bh;
    /* first picture: prev is all white, cur takes the pattern */
    {
        int bo = W - 1 - cx_shown, q = bo >> 3, sh = bo & 7;
        for (int y = 0; y < H; y++) {
            const unsigned char *m = rip_master + (size_t)(y + (H - 1 - cy_shown)) * rip_mb;
            const unsigned char *fx = rip_fixed + (size_t)y * rip_pb;
            unsigned char *c = cur + (size_t)y * rip_pb;
            unsigned char *dst = fb + (size_t)y * PITCH;
            for (int j = 0; j < rip_pb; j++) {
                unsigned v = ((unsigned)m[q + j] << 8) | m[q + j + 1];
                c[j] = (unsigned char)(fx[j] | ((v >> (8 - sh)) & 0xFF));
                memcpy(dst + j * 8, expand_tab[c[j]], 8);
            }
        }
        memcpy(prev, cur, (size_t)rip_pb * H);
    }
    refresh(0, 0, W, H, WF_GC16, 0, 0);
    double busy_until = now_ms() + panel_ms(0);
    int finger = 0, steps = 0, need = 0;
    double idle_at = 0;
    for (;;) {
        int leave = 0;
        for (; evq_head != evq_tail;) {
            event e = input_wait(0);
            if (e.type == EV_POWER) { finger = 0; idle_at = 0; sleep_now(); continue; }
            if (e.type == EV_DOWN || e.type == EV_MOVE) {
                finger = 1, idle_at = 0;
                if (e.x != cx_target || e.y != cy_target) cx_target = e.x, cy_target = e.y, need = 1;
                continue;
            }
            if (e.type != EV_TAP) continue;
            if (e.x == -1000 && e.y == -1000) { finger = 0; continue; }
            if (gest_nav(&e) == 1) { leave = 1; break; }
            if (!gest_moved(&e) && e.x >= W / 3 && e.x < W * 2 / 3) { leave = 1; break; }
            if (gest_moved(&e) && (e.ux != cx_target || e.uy != cy_target)) cx_target = e.ux, cy_target = e.uy, need = 1;
            finger = 0, idle_at = now_ms() + TOY_CLEAN_MS;
        }
        if (leave) break;
        for (;;) {
            double now = now_ms();
            if (need && now >= busy_until && (cx_target != cx_shown || cy_target != cy_shown)) {
                if (ripples_render(cx_target, cy_target, &bx, &by, &bw, &bh, &cur, &prev)) {
                    refresh(bx, by, bw, bh, WF_A2, 0, 0);
                    steps++;
                }
                cx_shown = cx_target, cy_shown = cy_target, need = 0;
                busy_until = now_ms() + panel_ms(1);
                continue;
            }
            if (need && cx_target == cx_shown && cy_target == cy_shown) need = 0;
            if (!need && !finger && idle_at > 0 && now >= idle_at) {
                if (steps > 0) refresh(0, 0, W, H, WF_GC16, 0, 0);
                steps = 0, idle_at = 0, busy_until = now_ms() + panel_ms(0);
                continue;
            }
            double until = 1e18;
            if (need) until = busy_until;
            if (!finger && idle_at > 0 && idle_at < until) until = idle_at;
            int timeout = -1;
            if (until < 1e17) {
                double left = until - now;
                timeout = left <= 0 ? 1 : (int)ceil(left);
            }
            event e = input_wait(timeout);
            if (e.type == EV_NONE) break;
            if (e.type == EV_POWER) { finger = 0; idle_at = 0; sleep_now(); }
            else if (e.type == EV_DOWN || e.type == EV_MOVE) {
                finger = 1, idle_at = 0;
                if (e.x != cx_target || e.y != cy_target) cx_target = e.x, cy_target = e.y, need = 1;
            } else if (e.type == EV_TAP) {
                if (e.x == -1000 && e.y == -1000) { finger = 0; break; }
                if (gest_nav(&e) == 1) { leave = 1; break; }
                if (!gest_moved(&e) && e.x >= W / 3 && e.x < W * 2 / 3) { leave = 1; break; }
                if (gest_moved(&e) && (e.ux != cx_target || e.uy != cy_target)) cx_target = e.ux, cy_target = e.uy, need = 1;
                finger = 0, idle_at = now_ms() + TOY_CLEAN_MS;
            }
            break; /* drain the rest of the report before drawing */
        }
        if (leave) break;
    }
    free(cur), free(prev);
    ink_bar_show();
    ink_dark_off_for_this(0);
}

int main(void) {
    if (fb_open() || fonts_load()) return 1;
    input_open();
    want_moves = 1;
    expand_init();
    scan_items();
    for (;;) {
        if (list_screen() == 0) break;
        if (chosen_kind == IK_PIC) picture_screen(chosen_pic);
        else if (chosen_kind == IK_STRIPES) stripes_screen();
        else if (chosen_kind == IK_RIPPLES) ripples_screen();
        scan_items();
    }
    items_free();
    return 0;
}
