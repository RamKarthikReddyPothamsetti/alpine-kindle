/* files: a calm, cautious file manager for Inkwell (apps/SPEC-1B.md sections 0 and 6).
 *
 * First screen: Documents, Notes, Sketches, Screenshots, Saved Web, Whole Kindle, Trash (when
 * non-empty), and free space. Folders open in place with the path in the header. Tapping opens
 * books via Books (execv, never a shell), notes/text files in a built-in reader, and 8-bit BMP
 * or greyscale PNG pictures full screen. Holding a row for 600 ms or tapping "..." opens Rename,
 * Move and Delete inside writable /mnt/us folders. Delete renames into /mnt/us/.trash with an
 * atomic index for Put back; Empty trash is the only code path that unlinks or rmdirs, only
 * inside /mnt/us/.trash and only after "Sure?" within 5 s. Symlinks are never followed when
 * moving, deleting, checking protection or opening. */
#include "ui.h"
#include "gest.h"
#include "list.h"
#include "share.h"
#include "removebox.h"
#include "trash.h"
#include <ctype.h>
#include <dirent.h>
#include <limits.h>
#include <signal.h>
#include <stdint.h>
#include <strings.h>
#include <sys/statvfs.h>
#include <sys/wait.h>

#define MAX_TEXT_BYTES (1024 * 1024)
#define MAX_IMG_DIM 4096
#define MAX_PNG_BYTES (16 * 1024 * 1024)
#define MAX_PNG_RAW (72u * 1024 * 1024) /* a 4096 x 4096 colour picture is 48 MB; the Kindle has 512 MB in all */
#define HOLD_MS 600
#define SURE_MS 5000
#define SURE_MIN 500 /* a double tap is not an answer */

#define DIR_DOCS        "/mnt/us/documents"
#define DIR_NOTES       "/mnt/us/notes"
#define DIR_SKETCHES    "/mnt/us/sketches"
#define DIR_SCREENSHOTS "/mnt/us/screenshots"
#define DIR_WEB         "/mnt/us/saved"

enum { KIND_DIR, KIND_BOOK, KIND_TEXT, KIND_PICTURE, KIND_FILM, KIND_UNKNOWN };

/* ---- clock and basic helpers ---------------------------------------------------------------- */

static long long now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (long long)ts.tv_sec * 1000LL + ts.tv_nsec / 1000000LL;
}

static int has_ext(const char *name, const char *ext) {
    size_t nl = strlen(name), el = strlen(ext);
    return nl > el && strcasecmp(name + nl - el, ext) == 0;
}

static int is_book_name(const char *name) {
    static const char *const exts[] = {".pdf", ".epub", ".mobi", ".fb2", ".cbz", ".xps"};
    for (unsigned i = 0; i < sizeof exts / sizeof *exts; i++)
        if (has_ext(name, exts[i])) return 1;
    return 0;
}

static int is_text_name(const char *name) {
    static const char *const exts[] = {
        ".txt", ".md", ".markdown", ".log", ".json", ".csv", ".tsv", ".xml", ".html", ".htm",
        ".css", ".js", ".c", ".h", ".cpp", ".py", ".sh", ".conf", ".cfg", ".ini", ".yml",
        ".yaml", ".toml", ".rst", ".tex", ".patch", ".diff", ".list", ".url", ".nfo",
    };
    for (unsigned i = 0; i < sizeof exts / sizeof *exts; i++)
        if (has_ext(name, exts[i])) return 1;
    return 0;
}

static int is_picture_name(const char *name) {
    return has_ext(name, ".bmp") || has_ext(name, ".png");
}

static int is_film_name(const char *name) {
    static const char *const exts[] = {".mp4", ".mkv", ".webm", ".avi", ".mov", ".m4v", ".3gp"};
    for (unsigned i = 0; i < sizeof exts / sizeof *exts; i++)
        if (has_ext(name, exts[i])) return 1;
    return 0;
}

static int classify_file(const char *name, int is_dir, int is_link) {
    if (is_dir) return KIND_DIR;
    if (is_link) return KIND_UNKNOWN;
    if (is_book_name(name)) return KIND_BOOK;
    if (is_picture_name(name)) return KIND_PICTURE;
    if (is_film_name(name)) return KIND_FILM;
    if (is_text_name(name)) return KIND_TEXT;
    return KIND_UNKNOWN;
}

/* Copies raw filename bytes into a single-line display buffer (control bytes become spaces). */
static void sanitize_display(const char *in, char *out, size_t outsz) {
    if (!outsz) return;
    size_t j = 0;
    for (size_t i = 0; in[i] && j + 1 < outsz; i++) {
        unsigned char c = (unsigned char)in[i];
        out[j++] = (c < 0x20 || c == 0x7F) ? ' ' : (char)c;
    }
    out[j] = 0;
}

static void fmt_size(unsigned long long bytes, char *out, size_t outsz) {
    if (bytes < 1024ULL) snprintf(out, outsz, "%llu B", bytes);
    else if (bytes < 1024ULL * 1024ULL) snprintf(out, outsz, "%.1f KB", (double)bytes / 1024.0);
    else if (bytes < 1024ULL * 1024ULL * 1024ULL) snprintf(out, outsz, "%.1f MB", (double)bytes / (1024.0 * 1024.0));
    else snprintf(out, outsz, "%.2f GB", (double)bytes / (1024.0 * 1024.0 * 1024.0));
}

static void fmt_date(time_t t, char *out, size_t outsz) {
    struct tm *tm = localtime(&t);
    if (!tm) { out[0] = 0; return; }
    strftime(out, outsz, "%-d %b %Y", tm);
}

/* ---- path and name helpers (the rest, path_is_eq_or_under and the Trash, are in trash.h) ---- */

static int is_locked_entry(const char *full, const char *name) {
    if (is_protected_file_name(name)) return 1;
    size_t ulen = strlen(DIR_US);
    if (strncmp(full, DIR_US, ulen) == 0 && full[ulen] == '/') {
        const char *rest = full + ulen + 1;
        if (!strcasecmp(rest, "linux") || !strcasecmp(rest, "system")) return 1;
    }
    return 0;
}

static void parent_dir(const char *path, char *out, size_t outsz) {
    if (!path || !path[0] || !strcmp(path, "/")) { snprintf(out, outsz, "/"); return; }
    size_t len = strlen(path);
    while (len > 1 && path[len - 1] == '/') len--;
    while (len > 1 && path[len - 1] != '/') len--;
    if (len <= 1) snprintf(out, outsz, "/");
    else snprintf(out, outsz, "%.*s", (int)(len - 1), path);
}

static const char *home_label_for_dir(const char *dir) {
    if (!strcmp(dir, DIR_DOCS)) return "Documents";
    if (!strcmp(dir, DIR_NOTES)) return "Notes";
    if (!strcmp(dir, DIR_SKETCHES)) return "Sketches";
    if (!strcmp(dir, DIR_SCREENSHOTS)) return "Screenshots";
    if (!strcmp(dir, DIR_WEB)) return "Saved Web";
    if (!strcmp(dir, DIR_US)) return "Whole Kindle";
    return 0;
}

/* The title of a folder inside is its name; the path itself goes in small plain letters below it. */
static void folder_title(const char *cur, const char *start, const char *root, char *out, size_t n) {
    const char *bn = base_name(cur);
    if (!*bn) bn = "/";
    if (!strcmp(cur, DIR_US)) snprintf(out, n, "Whole Kindle");
    else if (!strcmp(cur, start) && !strcmp(start, root) && home_label_for_dir(cur)) snprintf(out, n, "%s", home_label_for_dir(cur));
    else snprintf(out, n, "%s", bn);
}

static int is_same_or_descendant(const char *cand, const char *anc) {
    return path_is_eq_or_under(cand, anc);
}

/* ---- icons (line art in the style of icons.h) ----------------------------------------------- */

static void ficon_folder(float cx, float cy, float s) {
    float t = s * 0.06f, w = s * 0.76f, h = s * 0.56f;
    float x = cx - w / 2, y = cy - h / 2 + s * 0.05f;
    float tabw = w * 0.38f, tabh = h * 0.22f;
    line(x, y - tabh, x + tabw - tabh * 0.5f, y - tabh, t, BLACK);
    line(x + tabw - tabh * 0.5f, y - tabh, x + tabw + tabh * 0.4f, y, t, BLACK);
    line(x + tabw + tabh * 0.4f, y, x + w, y, t, BLACK);
    line(x + w, y, x + w, y + h, t, BLACK);
    line(x + w, y + h, x, y + h, t, BLACK);
    line(x, y + h, x, y - tabh, t, BLACK);
    line(x + t, y + h * 0.22f, x + w - t, y + h * 0.22f, t * 0.55f, 0x80);
}

static void ficon_picture(float cx, float cy, float s) {
    float t = s * 0.06f, w = s * 0.74f, h = s * 0.58f;
    float x = cx - w / 2, y = cy - h / 2;
    rrect_line(x, y, w, h, s * 0.06f, t, BLACK);
    ring(x + w * 0.26f, y + h * 0.30f, s * 0.075f, t * 0.8f, BLACK);
    line(x + w * 0.10f, y + h * 0.84f, x + w * 0.40f, y + h * 0.48f, t * 0.85f, BLACK);
    line(x + w * 0.40f, y + h * 0.48f, x + w * 0.58f, y + h * 0.68f, t * 0.85f, BLACK);
    line(x + w * 0.52f, y + h * 0.61f, x + w * 0.70f, y + h * 0.40f, t * 0.85f, BLACK);
    line(x + w * 0.70f, y + h * 0.40f, x + w * 0.90f, y + h * 0.84f, t * 0.85f, BLACK);
}

static void ficon_unknown(float cx, float cy, float s) {
    float t = s * 0.06f, w = s * 0.56f, h = s * 0.74f;
    float x = cx - w / 2, y = cy - h / 2, f = w * 0.28f;
    line(x, y, x + w - f, y, t, BLACK);
    line(x + w - f, y, x + w, y + f, t, BLACK);
    line(x + w, y + f, x + w, y + h, t, BLACK);
    line(x + w, y + h, x, y + h, t, BLACK);
    line(x, y + h, x, y, t, BLACK);
    line(x + w - f, y, x + w - f, y + f, t * 0.7f, BLACK);
    line(x + w - f, y + f, x + w, y + f, t * 0.7f, BLACK);
    /* simple question mark */
    arc(cx, cy + h * 0.02f, s * 0.11f, t * 0.85f, 3.14f, 6.28f + 1.25f, 0x40);
    line(cx, cy + h * 0.16f, cx, cy + h * 0.25f, t * 0.85f, 0x40);
    disc(cx, cy + h * 0.36f, t * 0.65f, 0x40);
}

static void ficon_lock(float cx, float cy, float s) {
    float t = s * 0.075f, bw = s * 0.58f, bh = s * 0.44f;
    float bx = cx - bw / 2, by = cy - bh * 0.15f;
    float sr = bw * 0.28f;
    rrect_line(bx, by, bw, bh, s * 0.07f, t, 0x40);
    arc(cx, by - sr * 0.2f, sr, t, 3.14159f, 6.28318f, 0x40);
    line(cx - sr, by - sr * 0.2f, cx - sr, by, t, 0x40);
    line(cx + sr, by - sr * 0.2f, cx + sr, by, t, 0x40);
    disc(cx, by + bh * 0.48f, t * 0.85f, 0x40);
}

static void ficon_trash(float cx, float cy, float s) {
    float t = s * 0.06f, w = s * 0.54f, h = s * 0.58f;
    float x = cx - w / 2, y = cy - h / 2 + s * 0.06f;
    line(x - w * 0.14f, y, x + w * 1.14f, y, t, BLACK);
    line(cx - w * 0.20f, y - h * 0.18f, cx + w * 0.20f, y - h * 0.18f, t, BLACK);
    line(cx - w * 0.20f, y - h * 0.18f, cx - w * 0.20f, y, t, BLACK);
    line(cx + w * 0.20f, y - h * 0.18f, cx + w * 0.20f, y, t, BLACK);
    line(x + w * 0.06f, y, x + w * 0.14f, y + h, t, BLACK);
    line(x + w * 0.94f, y, x + w * 0.86f, y + h, t, BLACK);
    line(x + w * 0.14f, y + h, x + w * 0.86f, y + h, t, BLACK);
    line(cx - w * 0.14f, y + h * 0.22f, cx - w * 0.11f, y + h * 0.80f, t * 0.65f, 0x60);
    line(cx + w * 0.14f, y + h * 0.22f, cx + w * 0.11f, y + h * 0.80f, t * 0.65f, 0x60);
}

static void draw_kind_icon(int kind, float cx, float cy, float s) {
    if (kind == KIND_DIR) ficon_folder(cx, cy, s);
    else if (kind == KIND_BOOK) icon_book(cx, cy, s);
    else if (kind == KIND_TEXT) icon_page(cx, cy, s);
    else if (kind == KIND_PICTURE) ficon_picture(cx, cy, s);
    else ficon_unknown(cx, cy, s);
}

/* ---- drawn look helpers (apps/hand.h) ------------------------------------------------------- */

/* Plain letters on squared paper: clear the squares from behind them first, so that they read cleanly and match the tests' finder. */
static int plain_text(font *f, int px, int x, int y, const char *t, unsigned char ink) {
#ifdef HAND_H
    int w = text_width(f, px, t);
    if (w > 0) hand_words(x - 8, y - 8, w + 32, px + 16);
    int hp = hand_paper;
    hand_paper = 0;
    int r = text(f, px, x, y, t, ink);
    hand_paper = hp;
    return r;
#else
    return text(f, px, x, y, t, ink);
#endif
}
static void plain_text_right(font *f, int px, int rx, int y, const char *t, unsigned char ink) {
    plain_text(f, px, rx - text_width(f, px, t), y, t, ink);
}
static void plain_text_center(font *f, int px, int cx, int y, const char *t, unsigned char ink) {
    plain_text(f, px, cx - text_width(f, px, t) / 2, y, t, ink);
}

#ifdef HAND_H
static const hand_pic *hand_kind_pic(int kind) {
    if (kind == KIND_DIR) return &thing_folder;
    if (kind == KIND_BOOK) return &thing_book;
    if (kind == KIND_PICTURE) return &thing_picture;
    if (kind == KIND_FILM) return &thing_film;
    if (kind == KIND_TEXT) return &thing_page;
    return &thing_page;
}

/* The page head inside Files: the name of where we are, the Files porter, and the full path in small plain letters. */
static void file_head(const char *title, const char *sub) {
    fill(0, 0, W, H, WHITE);
    hand_paper = 1, hand_grid(0, 0, W, H);
    hand_back(50, 84);
    char fit[96];
    hand_fit(title, 3.7f, 640, fit, sizeof fit);
    hand_write(fit, 152, 110, 3.7f, 0, 1);
    hand_on(), pen_seed(95);
    pen_lines(PEN_P({0, HEADER_H - 1.f}, {400, HEADER_H - 3.f}, {(float)W, HEADER_H - 1.f}), 5.5f, 1.3f, 1);
    hand_put(&who_Files, 900, HEADER_H - 5);
    if (sub && *sub) {
        char clean[FPATH_MAX], sfit[FPATH_MAX];
        sanitize_display(sub, clean, sizeof clean);
        text_fit(&f_ui, 28, clean, W - 2 * MARGIN, sfit, sizeof sfit);
        plain_text(&f_ui, 28, MARGIN, HEADER_H + 4, sfit, BLACK);
    }
}

static void hand_lock_icon(int cx, int cy) {
    hand_on(), pen_seed(cx * 3 + cy);
    pen_shape(PEN_P({(float)(cx - 16), (float)(cy - 4)}, {(float)(cx + 16), (float)(cy - 5)},
                    {(float)(cx + 15), (float)(cy + 23)}, {(float)(cx - 15), (float)(cy + 24)}), 5, 0);
    pen_line(PEN_P({(float)(cx - 10), (float)(cy - 4)}, {(float)(cx - 11), (float)(cy - 16)},
                   {(float)cx, (float)(cy - 25)}, {(float)(cx + 11), (float)(cy - 16)},
                   {(float)(cx + 10), (float)(cy - 4)}), 5, 1.2f, 1);
    pen_disc(cx, cy + 9, 4, 1);
}

static void hand_row_line(int y) { hand_rule(MARGIN, W - MARGIN, y, 2.6f); }
#else
static void file_head(const char *title, const char *sub) {
    header(title);
    if (sub && *sub) {
        char clean[FPATH_MAX], sfit[FPATH_MAX];
        sanitize_display(sub, clean, sizeof clean);
        text_fit(&f_ui, 28, clean, W - 2 * MARGIN, sfit, sizeof sfit);
        plain_text(&f_ui, 28, MARGIN, HEADER_H + 4, sfit, BLACK);
    }
}
static void hand_lock_icon(int cx, int cy) { ficon_lock((float)cx, (float)cy, 44); }
static void hand_row_line(int y) { fill(MARGIN, y, W - 2 * MARGIN, 1, 0xC0); }
#endif

static void draw_row_label(const char *name, const char *right, int y, int h, int right_x);
static int count_visible_items(const char *dir);

/* ---- toast helper (uses input_wait / poll, never sleep/usleep) ------------------------------ */

static void show_toast(const char *msg) {
    press_off();
    int w = W - 2 * MARGIN - 60, h = 170, x = (W - w) / 2, y = H / 2 - h / 2;
    int sx = x - 18, sy = y - 18, sw = w + 36, sh = h + 36;
    if (sx < 0) sx = 0, sw = x + w + 18;
    if (sy < 0) sy = 0, sh = y + h + 18;
    if (sx + sw > W) sw = W - sx;
    if (sy + sh > H) sh = H - sy;
    snapshot under = snap(sx, sy, sw, sh);
    toast(msg);
    long long end = now_ms() + 1400;
    for (;;) {
        long long rem = end - now_ms();
        if (rem <= 0) break;
        event e = input_wait((int)rem);
        if (e.type == EV_NONE) break;
        if (e.type == EV_POWER) { sleep_now(); break; }
        if (e.type == EV_TAP) break;
    }
    unsnap(&under);
    refresh(sx, sy, sw, sh, WF_GL16, 0, 0);
}

/* ---- picture decoders: BMP (Sketch, 24-bit) and PNG (desk/shot.h and others), shown in grey ---- */

typedef struct { int w, h; unsigned char *px; } grey_img;

static uint16_t rd_le16(const uint8_t *p) { return (uint16_t)p[0] | ((uint16_t)p[1] << 8); }
static uint32_t rd_le32(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}
static uint32_t rd_be32(const uint8_t *p) {
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | (uint32_t)p[3];
}

static uint8_t *read_file_nofollow(const char *path, size_t max_bytes, size_t *out_len, int *too_big) {
    *out_len = 0;
    if (too_big) *too_big = 0;
    /* Reading some files of the kernel waits for ever or changes something. */
    if (path_is_eq_or_under(path, "/proc") || path_is_eq_or_under(path, "/sys") || path_is_eq_or_under(path, "/dev")) return 0;
    int fd = open(path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) return 0;
    struct stat st;
    if (fstat(fd, &st) != 0 || !S_ISREG(st.st_mode)) { close(fd); return 0; }
    if ((unsigned long long)st.st_size > (unsigned long long)max_bytes) {
        if (too_big) *too_big = 1;
        close(fd);
        return 0;
    }
    size_t cap = (size_t)st.st_size + 1;
    uint8_t *buf = malloc(cap + 1);
    if (!buf) { close(fd); return 0; }
    size_t got = 0;
    while (got <= max_bytes) {
        size_t want = cap - got;
        if (want == 0) {
            if (got >= max_bytes) {
                uint8_t extra;
                ssize_t r = read(fd, &extra, 1);
                if (r > 0) { if (too_big) *too_big = 1; free(buf); close(fd); return 0; }
                break;
            }
            cap = cap * 2 < max_bytes + 1 ? cap * 2 : max_bytes + 1;
            uint8_t *nb = realloc(buf, cap + 1);
            if (!nb) { free(buf); close(fd); return 0; }
            buf = nb;
            want = cap - got;
        }
        ssize_t r = read(fd, buf + got, want);
        if (r < 0) {
            if (errno == EINTR) continue;
            free(buf);
            close(fd);
            return 0;
        }
        if (r == 0) break;
        got += (size_t)r;
    }
    close(fd);
    buf[got] = 0;
    *out_len = got;
    return buf;
}

static int load_bmp_file(const char *path, grey_img *im) {
    memset(im, 0, sizeof *im);
    size_t len = 0;
    uint8_t *d = read_file_nofollow(path, MAX_PNG_BYTES, &len, 0);
    if (!d) return -1;
    if (len < 54 || d[0] != 'B' || d[1] != 'M') { free(d); return -1; }
    uint32_t off = rd_le32(d + 10);
    uint32_t hsz = rd_le32(d + 14);
    int32_t w = (int32_t)rd_le32(d + 18);
    int64_t sh = (int32_t)rd_le32(d + 22);
    uint16_t planes = rd_le16(d + 26);
    uint16_t bpp = rd_le16(d + 28);
    uint32_t comp = rd_le32(d + 30);
    int top_down = sh < 0;
    int64_t h64 = top_down ? -sh : sh;
    if (hsz < 40 || w <= 0 || h64 <= 0 || w > MAX_IMG_DIM || h64 > MAX_IMG_DIM || planes != 1 ||
        !((bpp == 8 || bpp == 24 || bpp == 32) && comp == 0)) {
        free(d);
        return -1;
    }
    int h = (int)h64;
    uint8_t pal[256];
    for (int i = 0; i < 256; i++) pal[i] = (uint8_t)i;
    size_t pal_off = 14u + hsz;
    if (bpp == 8 && pal_off < off && pal_off <= len) {
        size_t avail = (off <= len ? off : len) - pal_off;
        size_t entries = avail / 4;
        if (entries > 256) entries = 256;
        for (size_t i = 0; i < entries; i++) {
            const uint8_t *c = d + pal_off + i * 4;
            pal[i] = (uint8_t)((29u * c[0] + 150u * c[1] + 77u * c[2]) >> 8);
        }
    }
    size_t bytes = bpp / 8u, stride = ((size_t)w * bytes + 3u) & ~(size_t)3u;
    if (off > len || (size_t)h > (len - off) / stride) { free(d); return -1; }
    unsigned char *px = malloc((size_t)w * (size_t)h);
    if (!px) { free(d); return -1; }
    for (int y = 0; y < h; y++) {
        int dy = top_down ? y : (h - 1 - y);
        const uint8_t *src = d + off + (size_t)y * stride;
        unsigned char *dst = px + (size_t)dy * (size_t)w;
        if (bpp == 8) for (int x = 0; x < w; x++) dst[x] = pal[src[x]];
        else for (int x = 0; x < w; x++, src += bytes) dst[x] = (uint8_t)((29u * src[0] + 150u * src[1] + 77u * src[2]) >> 8);
    }
    free(d);
    im->w = w;
    im->h = h;
    im->px = px;
    return 0;
}

/* ---- PNG decoder (grey, colour, palette, see-through; not interlaced), everything to grey ------ */

typedef struct {
    const uint8_t *data;
    size_t len, pos;
    uint32_t bitbuf;
    int bitcnt, err;
} bitr;

static uint32_t br_bits(bitr *b, int n) {
    while (b->bitcnt < n) {
        if (b->pos >= b->len) { b->err = 1; return 0; }
        b->bitbuf |= (uint32_t)b->data[b->pos++] << b->bitcnt;
        b->bitcnt += 8;
    }
    uint32_t v = b->bitbuf & ((1u << n) - 1u);
    b->bitbuf >>= n;
    b->bitcnt -= n;
    return v;
}

typedef struct { uint16_t count[16], sym[288]; } huff;

static int huff_build(huff *h, const uint8_t *lens, int nsym) {
    memset(h->count, 0, sizeof h->count);
    for (int i = 0; i < nsym; i++) {
        if (lens[i] > 15) return -1;
        h->count[lens[i]]++;
    }
    if (h->count[0] == nsym) return 0;
    int left = 1;
    for (int len = 1; len <= 15; len++) {
        left = (left << 1) - h->count[len];
        if (left < 0) return -1;
    }
    uint16_t offs[16];
    offs[1] = 0;
    for (int len = 1; len < 15; len++) offs[len + 1] = (uint16_t)(offs[len] + h->count[len]);
    for (int i = 0; i < nsym; i++)
        if (lens[i]) h->sym[offs[lens[i]]++] = (uint16_t)i;
    return 0;
}

static int huff_decode(bitr *b, const huff *h) {
    int code = 0, first = 0, idx = 0;
    for (int len = 1; len <= 15; len++) {
        code |= (int)br_bits(b, 1);
        if (b->err) return -1;
        int cnt = h->count[len];
        if (code - cnt < first) return h->sym[idx + (code - first)];
        idx += cnt;
        first = (first + cnt) << 1;
        code <<= 1;
    }
    return -1;
}

static uint32_t png_adler32(const uint8_t *buf, size_t len) {
    uint32_t s1 = 1, s2 = 0;
    while (len > 0) {
        size_t n = len > 5552u ? 5552u : len;
        len -= n;
        while (n--) s1 += *buf++, s2 += s1;
        s1 %= 65521u;
        s2 %= 65521u;
    }
    return (s2 << 16) | s1;
}

static int inflate_zlib(const uint8_t *z, size_t zlen, uint8_t *out, size_t out_expect) {
    if (zlen < 6) return -1;
    uint8_t cmf = z[0], flg = z[1];
    if ((cmf & 0x0Fu) != 8u || (cmf >> 4) > 7u || (((uint32_t)cmf << 8) | flg) % 31u != 0u || (flg & 0x20u))
        return -1;

    static const uint16_t lbase[29] = {
        3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31,
        35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258
    };
    static const uint8_t lext[29] = {
        0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2,
        3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0
    };
    static const uint16_t dbase[30] = {
        1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193,
        257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577
    };
    static const uint8_t dext[30] = {
        0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6,
        7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13
    };
    static const uint8_t clord[19] = {16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15};

    bitr b = {z + 2, zlen - 6, 0, 0, 0, 0};
    size_t opos = 0;
    int bfinal = 0;
    huff ltree, dtree;

    while (!bfinal) {
        bfinal = (int)br_bits(&b, 1);
        int btype = (int)br_bits(&b, 2);
        if (b.err) return -1;
        if (btype == 0) {
            b.bitbuf = 0;
            b.bitcnt = 0;
            if (b.pos + 4 > b.len) return -1;
            uint16_t len = rd_le16(b.data + b.pos);
            uint16_t nlen = rd_le16(b.data + b.pos + 2);
            b.pos += 4;
            if ((uint16_t)(len ^ 0xFFFFu) != nlen) return -1;
            if (b.pos + len > b.len || opos + len > out_expect) return -1;
            memcpy(out + opos, b.data + b.pos, len);
            b.pos += len;
            opos += len;
            continue;
        }
        if (btype == 1) {
            uint8_t ll[288], dl[30];
            for (int i = 0; i < 144; i++) ll[i] = 8;
            for (int i = 144; i < 256; i++) ll[i] = 9;
            for (int i = 256; i < 280; i++) ll[i] = 7;
            for (int i = 280; i < 288; i++) ll[i] = 8;
            for (int i = 0; i < 30; i++) dl[i] = 5;
            if (huff_build(&ltree, ll, 288) || huff_build(&dtree, dl, 30)) return -1;
        } else if (btype == 2) {
            int hlit = (int)br_bits(&b, 5) + 257;
            int hdist = (int)br_bits(&b, 5) + 1;
            int hclen = (int)br_bits(&b, 4) + 4;
            if (b.err || hlit > 286 || hdist > 30) return -1;
            uint8_t cl[19] = {0};
            for (int i = 0; i < hclen; i++) cl[clord[i]] = (uint8_t)br_bits(&b, 3);
            if (b.err) return -1;
            huff ctree;
            if (huff_build(&ctree, cl, 19)) return -1;
            uint8_t lens[286 + 30];
            int total = hlit + hdist, i = 0;
            while (i < total) {
                int sym = huff_decode(&b, &ctree);
                if (sym < 0) return -1;
                if (sym < 16) {
                    lens[i++] = (uint8_t)sym;
                } else {
                    int rep = 0;
                    uint8_t val = 0;
                    if (sym == 16) {
                        if (i == 0) return -1;
                        val = lens[i - 1];
                        rep = 3 + (int)br_bits(&b, 2);
                    } else if (sym == 17) {
                        rep = 3 + (int)br_bits(&b, 3);
                    } else {
                        rep = 11 + (int)br_bits(&b, 7);
                    }
                    if (b.err || i + rep > total) return -1;
                    while (rep--) lens[i++] = val;
                }
            }
            if (huff_build(&ltree, lens, hlit) || huff_build(&dtree, lens + hlit, hdist)) return -1;
        } else {
            return -1;
        }

        for (;;) {
            int sym = huff_decode(&b, &ltree);
            if (sym < 0) return -1;
            if (sym < 256) {
                if (opos >= out_expect) return -1;
                out[opos++] = (uint8_t)sym;
            } else if (sym == 256) {
                break;
            } else {
                int li = sym - 257;
                if (li < 0 || li >= 29) return -1;
                size_t mlen = (size_t)lbase[li] + br_bits(&b, lext[li]);
                int di = huff_decode(&b, &dtree);
                if (b.err || di < 0 || di >= 30) return -1;
                size_t dist = (size_t)dbase[di] + br_bits(&b, dext[di]);
                if (b.err || dist == 0 || dist > opos || opos + mlen > out_expect) return -1;
                for (size_t k = 0; k < mlen; k++) out[opos + k] = out[opos - dist + k];
                opos += mlen;
            }
        }
    }
    if (opos != out_expect) return -1;
    return png_adler32(out, opos) == rd_be32(z + zlen - 4) ? 0 : -1;
}

static uint8_t paeth_pred(int a, int b, int c) {
    int p = a + b - c;
    int pa = abs(p - a), pb = abs(p - b), pc = abs(p - c);
    return (uint8_t)(pa <= pb && pa <= pc ? a : pb <= pc ? b : c);
}

static int load_png_file(const char *path, grey_img *im) {
    memset(im, 0, sizeof *im);
    size_t flen = 0;
    uint8_t *d = read_file_nofollow(path, MAX_PNG_BYTES, &flen, 0);
    if (!d) return -1;
    static const uint8_t sig[8] = {0x89, 'P', 'N', 'G', 0x0D, 0x0A, 0x1A, 0x0A};
    if (flen < 33 || memcmp(d, sig, 8) != 0) { free(d); return -1; }

    int have_ihdr = 0, w = 0, h = 0, depth = 0, type = 0;
    uint8_t pal[256] = {0}, pal_a[256];
    memset(pal_a, 255, sizeof pal_a);
    uint8_t *idat = 0;
    size_t idat_len = 0, idat_cap = 0;
    size_t pos = 8;
    int ok = 0;

    while (pos + 12 <= flen) {
        uint32_t clen = rd_be32(d + pos);
        const uint8_t *tag = d + pos + 4;
        pos += 8;
        if (clen > flen - pos || flen - pos - clen < 4) break;
        const uint8_t *cd = d + pos;
        pos += clen + 4; /* skip CRC */
        if (memcmp(tag, "IHDR", 4) == 0) {
            if (have_ihdr || clen != 13) break;
            uint32_t uw = rd_be32(cd), uh = rd_be32(cd + 4);
            depth = cd[8], type = cd[9];
            if (uw == 0 || uh == 0 || uw > MAX_IMG_DIM || uh > MAX_IMG_DIM) break;
            int small = depth == 1 || depth == 2 || depth == 4, big = depth == 8 || depth == 16;
            if (!(type == 0 ? small || big : type == 3 ? small || depth == 8 : (type == 2 || type == 4 || type == 6) && big) ||
                cd[10] != 0 || cd[11] != 0 || cd[12] != 0)
                break;
            w = (int)uw;
            h = (int)uh;
            have_ihdr = 1;
        } else if (memcmp(tag, "PLTE", 4) == 0) {
            for (uint32_t i = 0; i < 256 && i * 3 + 2 < clen; i++)
                pal[i] = (uint8_t)((77u * cd[i * 3] + 150u * cd[i * 3 + 1] + 29u * cd[i * 3 + 2]) >> 8);
        } else if (memcmp(tag, "tRNS", 4) == 0) {
            if (type == 3) memcpy(pal_a, cd, clen < 256 ? clen : 256);
        } else if (memcmp(tag, "IDAT", 4) == 0) {
            if (!have_ihdr || clen > MAX_PNG_BYTES - idat_len) break;
            if (idat_len + clen > idat_cap) {
                size_t ncap = idat_cap ? idat_cap * 2 : 32768;
                while (ncap < idat_len + clen) ncap *= 2;
                uint8_t *nb = realloc(idat, ncap);
                if (!nb) break;
                idat = nb;
                idat_cap = ncap;
            }
            memcpy(idat + idat_len, cd, clen);
            idat_len += clen;
        } else if (memcmp(tag, "IEND", 4) == 0) {
            ok = have_ihdr && idat_len >= 6;
            break;
        }
    }
    free(d);
    if (!ok) { free(idat); return -1; }

    int chans = type == 2 ? 3 : type == 4 ? 2 : type == 6 ? 4 : 1;
    size_t left = depth < 8 ? 1 : (size_t)(chans * depth / 8); /* bytes from a dot to the one before it */
    size_t row_bytes = ((size_t)w * (size_t)(depth * chans) + 7u) >> 3;
    size_t raw_total = (row_bytes + 1u) * (size_t)h;
    if (raw_total > MAX_PNG_RAW) { free(idat); return -1; }
    uint8_t *raw = malloc(raw_total);
    unsigned char *px = malloc((size_t)w * (size_t)h);
    if (!raw || !px) { free(idat); free(raw); free(px); return -1; }

    if (inflate_zlib(idat, idat_len, raw, raw_total) != 0) {
        free(idat); free(raw); free(px);
        return -1;
    }
    free(idat);

    const uint8_t *prev = 0;
    for (int y = 0; y < h; y++) {
        uint8_t *row = raw + (size_t)y * (row_bytes + 1u);
        uint8_t ftype = row[0];
        uint8_t *cur = row + 1;
        if (ftype == 1) {
            for (size_t x = left; x < row_bytes; x++) cur[x] = (uint8_t)(cur[x] + cur[x - left]);
        } else if (ftype == 2) {
            if (prev) for (size_t x = 0; x < row_bytes; x++) cur[x] = (uint8_t)(cur[x] + prev[x]);
        } else if (ftype == 3) {
            for (size_t x = 0; x < row_bytes; x++) {
                int a = x >= left ? cur[x - left] : 0, b = prev ? prev[x] : 0;
                cur[x] = (uint8_t)(cur[x] + ((a + b) >> 1));
            }
        } else if (ftype == 4) {
            for (size_t x = 0; x < row_bytes; x++) {
                int a = x >= left ? cur[x - left] : 0, b = prev ? prev[x] : 0, c = (x >= left && prev) ? prev[x - left] : 0;
                cur[x] = (uint8_t)(cur[x] + paeth_pred(a, b, c));
            }
        } else if (ftype != 0) {
            free(raw); free(px);
            return -1;
        }
        prev = cur;

        unsigned char *dst = px + (size_t)y * (size_t)w;
        int step = depth / 8; /* 16-bit values: their high byte is enough */
        for (int x = 0; x < w; x++) {
            unsigned v, a = 255;
            if (depth < 8) {
                int per = 8 / depth;
                v = (cur[x / per] >> (8 - depth * (x % per + 1))) & ((1u << depth) - 1u);
                if (type == 0) v = v * 255u / ((1u << depth) - 1u);
            } else {
                const uint8_t *q = cur + (size_t)x * left;
                v = type == 2 || type == 6 ? (77u * q[0] + 150u * q[step] + 29u * q[2 * step]) >> 8 : q[0];
                if (type == 4 || type == 6) a = q[(chans - 1) * step];
            }
            if (type == 3) a = pal_a[v], v = pal[v];
            dst[x] = (uint8_t)((v * a + 255u * (255u - a) + 127u) / 255u); /* on white paper */
        }
    }
    free(raw);
    im->w = w;
    im->h = h;
    im->px = px;
    return 0;
}

/* ---- full-screen picture viewer ------------------------------------------------------------- */

static void draw_picture_screen(const grey_img *im) {
    fill(0, 0, W, H, WHITE);
    if (im->w <= W && im->h <= H) {
        int dx = (W - im->w) / 2, dy = (H - im->h) / 2;
        for (int y = 0; y < im->h; y++)
            memcpy(fb + (size_t)(dy + y) * PITCH + dx, im->px + (size_t)y * (size_t)im->w, (size_t)im->w);
    } else {
        float sc = (float)W / (float)im->w;
        float sy = (float)H / (float)im->h;
        if (sy < sc) sc = sy;
        int dw = (int)(im->w * sc + 0.5f), dh = (int)(im->h * sc + 0.5f);
        if (dw < 1) dw = 1;
        if (dw > W) dw = W;
        if (dh < 1) dh = 1;
        if (dh > H) dh = H;
        int dx = (W - dw) / 2, dy = (H - dh) / 2;
        for (int y = 0; y < dh; y++) {
            float fy = ((y + 0.5f) / sc) - 0.5f;
            int y0 = (int)floorf(fy), y1 = y0 + 1;
            float wy = fy - y0;
            if (y0 < 0) { y0 = 0; wy = 0; }
            if (y0 >= im->h) y0 = im->h - 1;
            if (y1 >= im->h) y1 = im->h - 1;
            const unsigned char *r0 = im->px + (size_t)y0 * (size_t)im->w;
            const unsigned char *r1 = im->px + (size_t)y1 * (size_t)im->w;
            unsigned char *dst = fb + (size_t)(dy + y) * PITCH + dx;
            for (int x = 0; x < dw; x++) {
                float fx = ((x + 0.5f) / sc) - 0.5f;
                int x0 = (int)floorf(fx), x1 = x0 + 1;
                float wx = fx - x0;
                if (x0 < 0) { x0 = 0; wx = 0; }
                if (x0 >= im->w) x0 = im->w - 1;
                if (x1 >= im->w) x1 = im->w - 1;
                float a = r0[x0] + (r0[x1] - r0[x0]) * wx;
                float b = r1[x0] + (r1[x1] - r1[x0]) * wx;
                int v = (int)(a + (b - a) * wy + 0.5f);
                dst[x] = (unsigned char)(v < 0 ? 0 : v > 255 ? 255 : v);
            }
        }
    }
    flip();
}

static void view_picture(const char *path, const char *name) {
    grey_img im;
    int rc = has_ext(name, ".bmp") ? load_bmp_file(path, &im) : load_png_file(path, &im);
    if (rc != 0) {
        show_toast(has_ext(name, ".png") ? "Cannot show this PNG" : "Cannot show this BMP");
        return;
    }
    ink_bar_hide();
    ink_dark_off_for_this(1); /* pictures stay as they are in dark mode */
    draw_picture_screen(&im);
    int down = 0, down_x = 0, down_y = 0, moved = 0;
    for (;;) {
        event e = input_wait(-1);
        if (e.type == EV_POWER) { sleep_now(); continue; }
        if (e.type == EV_DOWN) { down = 1; down_x = e.x; down_y = e.y; moved = 0; continue; }
        if (e.type == EV_MOVE) {
            if (down && (abs(e.x - down_x) >= GEST_DEAD || abs(e.y - down_y) >= GEST_DEAD)) moved = 1;
            continue;
        }
        if (e.type != EV_TAP) continue;
        down = 0;
        if (e.x == -1000 && e.y == -1000) continue;
        if (gest_nav(&e) == 1) break;
        if (moved || gest_moved(&e)) continue;
        break; /* calm tap anywhere leaves full-screen picture */
    }
    ink_bar_show();
    ink_dark_off_for_this(0);
    free(im.px);
}

/* ---- built-in text viewer (Notes' reading style for notes .txt, mono for others) ------------ */

typedef struct { int off, len; } text_line;

typedef struct {
    const char *base;
    text_line *lines;
    int nlines, cap;
} wrap_acc;

static void wrap_push(const char *s, int n, void *ctx) {
    wrap_acc *a = ctx;
    if (a->nlines >= 200000) return;
    if (a->nlines >= a->cap) {
        int nc = a->cap ? a->cap * 2 : 128;
        text_line *p = realloc(a->lines, (size_t)nc * sizeof *p);
        if (!p) return;
        a->lines = p;
        a->cap = nc;
    }
    a->lines[a->nlines++] = (text_line){(int)(s - a->base), n};
}

static void draw_header_fitted(const char *raw_title) {
    char clean[512];
    sanitize_display(raw_title, clean, sizeof clean);
#ifdef HAND_H
    file_head(clean, NULL);
#else
    char fit[520];
    int max_w = W - (back_btn.x + 110) - MARGIN;
    int px = 64;
    if (text_width(&f_serif_bold, 76, clean) <= max_w) {
        header(clean);
        return;
    }
    header("");
    if (text_width(&f_serif_bold, 56, clean) <= max_w) px = 56;
    else if (text_width(&f_serif_bold, 44, clean) <= max_w) px = 44;
    else px = 40;

    if (text_width(&f_serif_bold, px, clean) <= max_w) {
        snprintf(fit, sizeof fit, "%s", clean);
    } else {
        /* Keep the rightmost tail of a long path visible so the current folder name shows. */
        const char *p = clean;
        while (*p) {
            snprintf(fit, sizeof fit, "...%s", p);
            if (text_width(&f_serif_bold, px, fit) <= max_w) break;
            p++;
            while ((*p & 0xC0) == 0x80) p++;
        }
    }
    int ty = (HEADER_H - px) / 2 - 4;
    plain_text(&f_serif_bold, px, back_btn.x + 110, ty, fit, BLACK);
#endif
}

typedef struct { font *f; int px; const char *txt; const text_line *lines; } text_page;
static void draw_text_row(void *what, int i, int y) {
    const text_page *p = what;
    char buf[1024];
    int n = p->lines[i].len < (int)sizeof buf - 1 ? p->lines[i].len : (int)sizeof buf - 1;
    memcpy(buf, p->txt + p->lines[i].off, (size_t)n);
    buf[n] = 0;
    plain_text(p->f, p->px, MARGIN, y, buf, BLACK);
}

static void view_text_file(const char *path, const char *name, int notes_style) {
    size_t len = 0;
    int too_big = 0;
    uint8_t *raw = read_file_nofollow(path, MAX_TEXT_BYTES, &len, &too_big);
    if (!raw) {
        show_toast(too_big ? "File is larger than 1 MB" : "Could not open file");
        return;
    }
    for (size_t i = 0; i < len; i++) {
        if (raw[i] == 0) {
            free(raw);
            show_toast("Cannot display binary file");
            return;
        }
    }
    /* Normalize CRLF and tabs into a clean buffer for wrapping. */
    size_t cap = len * 4 + 2;
    char *txt = malloc(cap);
    if (!txt) { free(raw); show_toast("Out of memory"); return; }
    size_t j = 0;
    for (size_t i = 0; i < len; i++) {
        unsigned char c = raw[i];
        if (c == '\r') {
            if (i + 1 < len && raw[i + 1] == '\n') i++;
            txt[j++] = '\n';
        } else if (c == '\t') {
            for (int k = 0; k < 4; k++) txt[j++] = ' ';
        } else if (c < 0x20 && c != '\n') {
            txt[j++] = ' ';
        } else {
            txt[j++] = (char)c;
        }
    }
    txt[j] = 0;
    free(raw);

    font *tf = notes_style ? &f_ui : &f_mono;
    int tpx = notes_style ? 40 : 28;
    int line_h = notes_style ? 54 : 38;
    int top_y = HEADER_H + 24;
    int max_w = W - 2 * MARGIN;

    wrap_acc acc = {txt, 0, 0, 0};
    /* Preserve blank lines explicitly by wrapping paragraph by paragraph. */
    char *p = txt;
    while (*p) {
        char *nl = strchr(p, '\n');
        if (nl == p) {
            wrap_push(p, 0, &acc);
            p = nl + 1;
            continue;
        }
        if (nl) {
            *nl = 0;
            text_wrap(tf, tpx, p, max_w, wrap_push, &acc);
            *nl = '\n';
            p = nl + 1;
        } else {
            text_wrap(tf, tpx, p, max_w, wrap_push, &acc);
            break;
        }
    }

    text_page tp = {tf, tpx, txt, acc.lines};
    list l = {.top = top_y, .bottom = H, .n = acc.nlines, .row_h = line_h, .draw = draw_text_row, .what = &tp};
    int screen = (H - top_y) / line_h * line_h; /* a tap moves on by this much: whole lines */

    for (;;) {
        draw_header_fitted(name);
        if (acc.nlines == 0) {
            plain_text(&f_ui, 36, MARGIN, top_y + 30, "Empty file", 0x60);
        } else {
            list_draw(&l);
        }
        flip();

        int down = 0, down_x = 0, down_y = 0, moved = 0;
        for (;;) {
            event e = list_wait(&l, -1);
            if (e.type == EV_POWER) { sleep_now(); continue; }
            if (e.type == EV_DOWN) {
                down = 1; down_x = e.x; down_y = e.y; moved = 0;
                if (hit(back_btn, e.x, e.y)) press_on(back_btn);
                continue;
            }
            if (e.type == EV_MOVE) {
                if (down && (abs(e.x - down_x) >= GEST_DEAD || abs(e.y - down_y) >= GEST_DEAD)) {
                    moved = 1;
                    press_off();
                }
                continue;
            }
            if (e.type != EV_TAP) continue;
            down = 0;
            if (e.x == -1000 && e.y == -1000) { press_off(); continue; }
            int nav = gest_nav(&e);
            if (nav == 1) { press_forget(); goto done; }
            if (nav == -1 && l.off < list_max(&l)) { press_forget(); list_to(&l, l.off + screen); break; }
            if (moved || gest_moved(&e)) { press_off(); continue; }
            if (hit(back_btn, e.x, e.y)) { press_forget(); goto done; }
            if (e.y >= top_y) {
                if (e.x < W * 3 / 10 && l.off > 0) { press_forget(); list_to(&l, l.off - screen); break; }
                if (e.x >= W * 3 / 10 && l.off < list_max(&l)) { press_forget(); list_to(&l, l.off + screen); break; }
            }
            press_off();
        }
    }
done:
    free(acc.lines);
    free(txt);
}

/* ---- launching Books (execv, never a shell; forward exit codes 10..13) ---------------------- */

static void open_in_books(const char *path) {
    pid_t pid = fork();
    if (pid < 0) { show_toast("Could not start Books"); return; }
    if (pid == 0) {
        char *av1[] = {"/root/apps/books", (char *)path, 0};
        execv("/root/apps/books", av1);
        char *av2[] = {"/usr/local/bin/books", (char *)path, 0};
        execv("/usr/local/bin/books", av2);
        _exit(127);
    }
    int st = 0;
    while (waitpid(pid, &st, 0) < 0 && errno == EINTR) {}
    sh_dark_reload();
    input_drain();
    if (WIFEXITED(st)) {
        int rc = WEXITSTATUS(st);
        if (rc >= 10 && rc <= 13) exit(rc);
        if (rc == 127) show_toast("Books app not found");
    }
    /* Repaint the top bar in case an unpatched /usr/local/bin/books drew over real rows 0..39. */
    if (ink_on) { ink_bar(); ink_send(0, INK_BAR - 1, WF_A2, 0, 0); }
}

/* ---- folder listing & actions --------------------------------------------------------------- */

typedef struct {
    char name[260];
    int is_dir;
    int is_link;
    int kind;
    int locked;
    unsigned long long size;
    time_t mtime;
} dir_item;

static dir_item *ditems;
static int nditems, dcap;

static void dir_push(const dir_item *it) {
    if (nditems >= 10000) return;
    if (nditems >= dcap) {
        int nc = dcap ? dcap * 2 : 64;
        dir_item *p = realloc(ditems, (size_t)nc * sizeof *ditems);
        if (!p) return;
        ditems = p;
        dcap = nc;
    }
    ditems[nditems++] = *it;
}

static int dir_cmp(const void *a, const void *b) {
    const dir_item *x = a, *y = b;
    if (x->is_dir != y->is_dir) return x->is_dir ? -1 : 1;
    int c = strcasecmp(x->name, y->name);
    return c ? c : strcmp(x->name, y->name);
}

static int load_dir(const char *dir, int dirs_only, const char *exclude_path, int *open_err) {
    nditems = 0;
    if (open_err) *open_err = 0;
    DIR *d = opendir(dir);
    if (!d) {
        if (open_err) *open_err = errno;
        return -1;
    }
    int under_us = is_under_mnt_us(dir);
    struct dirent *de;
    while ((de = readdir(d)) != 0) {
        const char *name = de->d_name;
        if (!strcmp(name, ".") || !strcmp(name, "..")) continue;
        if (under_us && name[0] == '.') continue; /* hidden names hidden under /mnt/us */
        char full[FPATH_MAX];
        if (join_path(full, sizeof full, dir, name) != 0) continue;
        if (exclude_path && !strcmp(full, exclude_path)) continue;
        struct stat st;
        if (lstat(full, &st) != 0) continue;
        int is_link = S_ISLNK(st.st_mode);
        int is_dir = !is_link && S_ISDIR(st.st_mode);
        if (under_us && is_dir && has_ext(name, ".sdr")) continue;
        if (dirs_only && !is_dir) continue;
        dir_item it;
        memset(&it, 0, sizeof it);
        snprintf(it.name, sizeof it.name, "%s", name);
        it.is_dir = is_dir;
        it.is_link = is_link;
        it.kind = classify_file(name, is_dir, is_link);
        it.locked = is_locked_entry(full, name);
        it.size = (!is_dir && !is_link && S_ISREG(st.st_mode)) ? (unsigned long long)st.st_size : 0;
        it.mtime = st.st_mtime;
        dir_push(&it);
    }
    closedir(d);
    if (nditems > 1) qsort(ditems, (size_t)nditems, sizeof *ditems, dir_cmp);
    return 0;
}

/* ---- action menu popup (Rename / Move / Delete / Send to Mac / Cancel) ---------------------- */

enum { ACT_CANCEL, ACT_RENAME, ACT_MOVE, ACT_DELETE, ACT_SEND };

/* ignore_lift = 1 when opened from a 600 ms hold while the finger is still down, so lifting that
 * finger cannot accidentally press a menu button. */
static int show_action_menu(const dir_item *it, rect thing, int ignore_lift) {
    (void)thing;
    press_off();
    const char *tools[4];
    int acts[4], n = 0;
    if (!it->is_dir && !it->is_link) { tools[n] = "Send to Mac"; acts[n++] = ACT_SEND; }
    tools[n] = "Rename"; acts[n++] = ACT_RENAME;
    tools[n] = "Move"; acts[n++] = ACT_MOVE;
    tools[n] = "Delete"; acts[n++] = ACT_DELETE;
#ifdef HAND_H
    rect b = hand_menu_box(thing, n, 480, 760);
    int ux0 = thing.x < b.x ? thing.x : b.x, uy0 = thing.y < b.y ? thing.y : b.y;
    int ux1 = thing.x + thing.w > b.x + b.w ? thing.x + thing.w : b.x + b.w;
    int uy1 = thing.y + thing.h > b.y + b.h ? thing.y + thing.h : b.y + b.h;
    ux0 -= 18, uy0 -= 18, ux1 += 18, uy1 += 18;
    if (ux0 < 0) ux0 = 0;
    if (uy0 < 0) uy0 = 0;
    if (ux1 > W) ux1 = W;
    if (uy1 > H) uy1 = H;
    snapshot under = snap(ux0, uy0, ux1 - ux0, uy1 - uy0);
    rect box = hand_menu(thing, tools, n, 480, 760);
    refresh(ux0, uy0, ux1 - ux0, uy1 - uy0, WF_GC16, 0, 0);
    int res = ACT_CANCEL, down = 0, dx = 0, dy = 0, moved = 0;
    for (;;) {
        event e = input_wait(-1);
        if (e.type == EV_POWER) { sleep_now(); continue; }
        if (e.type == EV_DOWN) {
            ignore_lift = 0;
            down = 1, dx = e.x, dy = e.y, moved = 0;
            continue;
        }
        if (e.type == EV_MOVE) {
            if (ignore_lift) continue;
            if (down && (abs(e.x - dx) >= GEST_DEAD || abs(e.y - dy) >= GEST_DEAD)) moved = 1;
            continue;
        }
        if (e.type != EV_TAP) continue;
        if (ignore_lift) { ignore_lift = 0; continue; }
        down = 0;
        if (e.x == -1000 && e.y == -1000) continue;
        if (gest_nav(&e) == 1 || hit(back_btn, e.x, e.y)) { res = ACT_CANCEL; break; }
        if (moved || gest_moved(&e)) { moved = 0; continue; }
        if (hit(box, e.x, e.y)) {
            int i = hand_menu_at(box, n, e.x, e.y);
            res = acts[i < 0 ? 0 : i];
        } else res = ACT_CANCEL;
        break;
    }
    unsnap(&under);
    refresh(ux0, uy0, ux1 - ux0, uy1 - uy0, WF_GL16, 0, 0);
    return res;
#else
    int cw = W - 2 * MARGIN - 120, ch = 584 + 106;
    int cx = (W - cw) / 2, cy = (H - 584) / 2;
    snapshot under = snap(cx, cy, cw + 12, ch + 14);
    rrect_fill(cx + 8, cy + 10, cw, ch, 28, 0x80);
    rrect_fill(cx, cy, cw, ch, 28, WHITE);
    rrect_line(cx + 2, cy + 2, cw - 4, ch - 4, 26, 4, BLACK);
    char clean[260], fit[280], sub[96];
    sanitize_display(it->name, clean, sizeof clean);
    text_fit(&f_serif_bold, 44, clean, cw - 80, fit, sizeof fit);
    plain_text(&f_serif_bold, 44, cx + 40, cy + 26, fit, BLACK);
    if (it->is_dir) snprintf(sub, sizeof sub, "Folder");
    else if (it->is_link) snprintf(sub, sizeof sub, "Symbolic link");
    else fmt_size(it->size, sub, sizeof sub);
    plain_text(&f_ui, 26, cx + 40, cy + 84, sub, 0x60);
    fill(cx + 36, cy + 124, cw - 72, 2, 0xC0);
    int bx = cx + 48, bw = cw - 96, bh = 88, gap = 18;
    rect r_ren = {bx, cy + 148, bw, bh};
    rect r_mov = {bx, cy + 148 + (bh + gap), bw, bh};
    rect r_del = {bx, cy + 148 + 2 * (bh + gap), bw, bh};
    rect r_snd = {bx, cy + 148 + 3 * (bh + gap), bw, bh};
    rect r_can = {bx, cy + 148 + 4 * (bh + gap), bw, bh};
    rect card = {cx, cy, cw, ch};
    pill(r_ren, "Rename", 0);
    pill(r_mov, "Move", 0);
    pill(r_del, "Delete", 0);
    if (tools[0] && acts[0] == ACT_SEND) pill(r_snd, "Send to Mac", 0);
    pill(r_can, "Cancel", 0);
    refresh(cx, cy, cw + 12, ch + 14, WF_GC16, 0, 0);
    int res = ACT_CANCEL, down = 0, dx = 0, dy = 0, moved = 0;
    for (;;) {
        event e = input_wait(-1);
        if (e.type == EV_POWER) { sleep_now(); continue; }
        if (e.type == EV_DOWN) {
            ignore_lift = 0;
            down = 1, dx = e.x, dy = e.y, moved = 0;
            if (hit(r_ren, e.x, e.y)) press_on(r_ren);
            else if (hit(r_mov, e.x, e.y)) press_on(r_mov);
            else if (hit(r_del, e.x, e.y)) press_on(r_del);
            else if (hit(r_snd, e.x, e.y) && acts[0] == ACT_SEND) press_on(r_snd);
            else if (hit(r_can, e.x, e.y)) press_on(r_can);
            continue;
        }
        if (e.type == EV_MOVE) {
            if (ignore_lift) continue;
            if (down && (abs(e.x - dx) >= GEST_DEAD || abs(e.y - dy) >= GEST_DEAD)) { moved = 1; press_off(); }
            continue;
        }
        if (e.type != EV_TAP) continue;
        if (ignore_lift) { ignore_lift = 0; continue; }
        down = 0;
        if (e.x == -1000 && e.y == -1000) { press_off(); continue; }
        if (gest_nav(&e) == 1) { press_off(); res = ACT_CANCEL; break; }
        if (moved || gest_moved(&e)) { press_off(); continue; }
        if (hit(r_ren, e.x, e.y)) { press_off(); res = ACT_RENAME; break; }
        if (hit(r_mov, e.x, e.y)) { press_off(); res = ACT_MOVE; break; }
        if (hit(r_del, e.x, e.y)) { press_off(); res = ACT_DELETE; break; }
        if (hit(r_snd, e.x, e.y) && acts[0] == ACT_SEND) { press_off(); res = ACT_SEND; break; }
        if (hit(r_can, e.x, e.y) || !hit(card, e.x, e.y)) { press_off(); res = ACT_CANCEL; break; }
        press_off();
    }
    unsnap(&under);
    refresh(cx, cy, cw + 12, ch + 14, WF_GL16, 0, 0);
    return res;
#endif
}

/* ---- send to the Mac (share.h): the file itself, one regular file at a time; the Mac refuses paths outside /mnt/us ----------- */

static void do_send(const char *dir, const dir_item *it) {
    char src[FPATH_MAX];
    if (it->is_dir || it->is_link || it->locked || is_in_trash(dir) || is_protected_file_name(it->name)) { show_toast(it->is_dir ? "Folders cannot be sent" : "This cannot be sent"); return; }
    if (join_path(src, sizeof src, dir, it->name) != 0) { show_toast("Path is too long"); return; }
    char clean[260];
    sanitize_display(it->name, clean, sizeof clean);
    show_toast(share_toast(share_file("Files", src, clean, "")));
}

/* ---- rename action (uses ui.h's text_entry) ------------------------------------------------- */

static int do_rename(const char *dir, const char *old_name) {
    char src[FPATH_MAX];
    if (is_dir_look_only(dir) || is_in_trash(dir) || join_path(src, sizeof src, dir, old_name) != 0) {
        show_toast("Cannot rename here");
        return 0;
    }
    if (is_protected_tree(src, 0)) {
        show_toast("Protected item cannot be renamed");
        return 0;
    }

    char buf[256];
    snprintf(buf, sizeof buf, "%s", old_name);
    kb_enter_label = "Rename";
    ink_set_kb_open(1);
    int ok = text_entry("Rename", "Enter a new name", buf, sizeof buf, 0);
    ink_set_kb_open(0);
    if (!ok) return 0;
    if (!strcmp(buf, old_name)) return 0;

    /* A dot in front hides it from this app; FAT drops spaces and dots at the end, and has no such signs. */
    size_t blen = strlen(buf);
    if (!is_valid_component(buf) || buf[0] == '.' || buf[0] == ' ' || buf[blen - 1] == ' ' || buf[blen - 1] == '.' || strpbrk(buf, "\"*:<>?\\|")) {
        show_toast(buf[0] == '.' ? "A name cannot start with a dot" : "That name is not allowed");
        return 0;
    }
    if (is_reserved_name(dir, buf)) {
        show_toast("That name is protected");
        return 0;
    }

    char dst[FPATH_MAX];
    if (join_path(dst, sizeof dst, dir, buf) != 0) {
        show_toast("Path is too long");
        return 0;
    }
    struct stat src_st, dst_st;
    if (lstat(src, &src_st) != 0) { show_toast("Item no longer exists"); return 0; }
    if (lstat(dst, &dst_st) == 0) {
        if (src_st.st_dev != dst_st.st_dev || src_st.st_ino != dst_st.st_ino) {
            show_toast("That name already exists");
            return 0;
        }
    } else if (errno != ENOENT) {
        show_toast("Cannot check destination name");
        return 0;
    }
    if (is_protected_tree(src, 0)) {
        show_toast("Protected item cannot be renamed");
        return 0;
    }
    if (rename(src, dst) != 0) {
        char msg[128];
        if (errno == EINVAL) snprintf(msg, sizeof msg, "Name not allowed on this disk");
        else snprintf(msg, sizeof msg, "Could not rename (%s)", strerror(errno));
        show_toast(msg);
        return 0;
    }
    return 1;
}

/* ---- move mode (browse writable /mnt/us folders, never overwrite: adds " 2", " 3") ---------- */

#define ROW_H 112
#define SUBBAR_Y 164
#define SUBBAR_H 92

static void draw_move_row(void *what, int i, int y) {
    const char *cur = what;
    (void)cur;
    const dir_item *it = &ditems[i];
    char cname[260];
    sanitize_display(it->name, cname, sizeof cname);
#ifdef HAND_H
    hand_put(&thing_folder, 104, y + ROW_H / 2);
    if (it->locked) {
        draw_row_label(cname, "", y, ROW_H, 936);
        hand_lock_icon(984, y + ROW_H / 2);
        hand_words(898, y + ROW_H / 2 - 12, 164, 64);
    } else {
        char full[FPATH_MAX], right[96] = "";
        int c = cur && join_path(full, sizeof full, cur, it->name) == 0 ? count_visible_items(full) : -1;
        if (c > 0) snprintf(right, sizeof right, "%d item%s", c, c == 1 ? "" : "s");
        else if (c == 0) snprintf(right, sizeof right, "Empty");
        draw_row_label(cname, right, y, ROW_H, 1008);
    }
    if (i < nditems - 1) hand_row_line(y + ROW_H - 1);
#else
    char fname[280];
    ficon_folder(MARGIN + 32, y + ROW_H / 2.0f, 54);
    text_fit(&f_ui_bold, 36, cname, 1008 - 180, fname, sizeof fname);
    plain_text(&f_ui_bold, 36, 180, y + 20, fname, it->locked ? 0x70 : BLACK);
    plain_text(&f_ui, 26, 180, y + 66, it->locked ? "Protected folder" : "Folder", 0x60);
    if (it->locked) ficon_lock(W - MARGIN - 48, y + ROW_H / 2.0f, 44);
    hand_row_line(y + ROW_H - 2);
#endif
}

static int move_picker(const char *src_dir, const char *src_name, char *moved_to_dir, size_t msz) {
    char src_path[FPATH_MAX];
    if (is_dir_look_only(src_dir) || is_in_trash(src_dir) ||
        join_path(src_path, sizeof src_path, src_dir, src_name) != 0) {
        show_toast("Cannot move from this folder");
        return 0;
    }
    if (is_protected_tree(src_path, 0)) {
        show_toast("Protected item cannot be moved");
        return 0;
    }
    struct stat src_st;
    if (lstat(src_path, &src_st) != 0) { show_toast("Item no longer exists"); return 0; }
    int src_is_dir = S_ISDIR(src_st.st_mode);

    char cur[FPATH_MAX];
    snprintf(cur, sizeof cur, "%s", src_dir);
    int list_y = SUBBAR_Y + SUBBAR_H + 14;
    list l = {.top = list_y, .bottom = H, .row_h = ROW_H, .draw = draw_move_row, .what = cur};
    const rect cancel_b = {W - MARGIN - 456, SUBBAR_Y + 6, 200, 80};
    const rect here_b = {W - MARGIN - 240, SUBBAR_Y + 6, 240, 80};

    for (;;) {
        int oerr = 0;
        load_dir(cur, 1, src_is_dir ? src_path : 0, &oerr);
        l.n = nditems;

        char title[600];
        folder_title(cur, src_dir, src_dir, title, sizeof title);
        file_head(title, "");
        {
            char cleanp[FPATH_MAX], pfit[FPATH_MAX];
            sanitize_display(cur, cleanp, sizeof cleanp);
            text_fit(&f_ui, 28, cleanp, cancel_b.x - MARGIN - 20, pfit, sizeof pfit);
            plain_text(&f_ui, 28, MARGIN, HEADER_H + 4, pfit, BLACK);
        }
        char clean[260], label[300], fit[300];
        sanitize_display(src_name, clean, sizeof clean);
        snprintf(label, sizeof label, "Move: %s", clean);
        text_fit(&f_ui_bold, 32, label, cancel_b.x - MARGIN - 20, fit, sizeof fit);
        plain_text(&f_ui_bold, 32, MARGIN, SUBBAR_Y + 26, fit, BLACK);
        pill(cancel_b, "Cancel", 0);
        pill(here_b, "Move here", 1);
        hand_row_line(SUBBAR_Y + SUBBAR_H);

        if (nditems == 0) {
            plain_text(&f_ui, 34, MARGIN, list_y + 40, "No subfolders here. Tap Move here.", BLACK);
        }
        list_draw(&l);
        flip();

        int down = 0, dx = 0, dy = 0, moved = 0;
        for (;;) {
            event e = list_wait(&l, -1);
            if (e.type == EV_POWER) { sleep_now(); continue; }
            if (e.type == EV_DOWN) {
                down = 1; dx = e.x; dy = e.y; moved = 0;
                if (hit(back_btn, e.x, e.y)) press_on(back_btn);
                else if (hit(cancel_b, e.x, e.y)) press_on(cancel_b);
                else if (hit(here_b, e.x, e.y)) press_on(here_b);
                else if (list_at(&l, e.y) >= 0)
                    press_on(list_clip(&l, (rect){MARGIN, list_row(&l, list_at(&l, e.y)), W - 2 * MARGIN, ROW_H - 2}));
                continue;
            }
            if (e.type == EV_MOVE) {
                if (down && (abs(e.x - dx) >= GEST_DEAD || abs(e.y - dy) >= GEST_DEAD)) {
                    moved = 1;
                    press_off();
                }
                continue;
            }
            if (e.type != EV_TAP) continue;
            down = 0;
            if (e.x == -1000 && e.y == -1000) { press_off(); continue; }
            if (gest_nav(&e) == 1) {
                press_forget();
                if (!strcmp(cur, DIR_US)) return 0;
                parent_dir(cur, cur, sizeof cur);
                l.off = 0;
                break;
            }
            if (moved || gest_moved(&e)) { press_off(); continue; }
            if (hit(cancel_b, e.x, e.y)) { press_forget(); return 0; }
            if (hit(back_btn, e.x, e.y)) {
                press_forget();
                if (!strcmp(cur, DIR_US)) return 0;
                parent_dir(cur, cur, sizeof cur);
                l.off = 0;
                break;
            }
            if (hit(here_b, e.x, e.y)) {
                press_off();
                if (!strcmp(cur, src_dir)) { show_toast("Already in this folder"); return 0; }
                if (!is_under_mnt_us(cur) || is_dir_look_only(cur) || is_in_trash(cur)) {
                    show_toast("Cannot move into a protected folder");
                    continue;
                }
                if (src_is_dir && is_same_or_descendant(cur, src_path)) {
                    show_toast("Cannot move a folder into itself");
                    continue;
                }
                if (is_protected_tree(src_path, 0)) {
                    show_toast("Protected item cannot be moved");
                    return 0;
                }
                struct stat dst_dir_st;
                if (lstat(cur, &dst_dir_st) != 0 || !S_ISDIR(dst_dir_st.st_mode)) {
                    show_toast("Destination folder is not available");
                    continue;
                }
                char final_name[260], dst_path[FPATH_MAX];
                if (unique_dest(cur, src_name, src_is_dir, final_name, sizeof final_name, dst_path, sizeof dst_path) != 0) {
                    show_toast("Could not choose destination name");
                    continue;
                }
                if (is_reserved_name(cur, final_name)) { show_toast("That name is protected"); continue; }
                if (rename(src_path, dst_path) != 0) {
                    char msg[128];
                    if (errno == EINVAL) snprintf(msg, sizeof msg, "Name not allowed on this disk");
                    else snprintf(msg, sizeof msg, "Could not move (%s)", strerror(errno));
                    show_toast(msg);
                    return 0;
                }
                if (moved_to_dir && msz) snprintf(moved_to_dir, msz, "%s", cur);
                return 1;
            }
            {
                int row = list_at(&l, e.y);
                if (row >= 0) {
                    const dir_item *it = &ditems[row];
                    if (it->locked) { show_toast("Protected folder"); continue; }
                    char next[FPATH_MAX];
                    if (join_path(next, sizeof next, cur, it->name) == 0) {
                        press_forget();
                        snprintf(cur, sizeof cur, "%s", next);
                        l.off = 0;
                        break;
                    }
                }
            }
            press_off();
        }
    }
}

/* ---- Trash view (Put back, Empty trash behind 5-second "Sure?") ----------------------------- */

static void draw_trash_row(void *what, int i, int y) {
    (void)what;
    const trash_item *it = &titems[i];
    int kind = classify_file(it->orig_name, it->is_dir, 0);
#ifdef HAND_H
    hand_put(hand_kind_pic(kind), 104, y + ROW_H / 2);
#else
    draw_kind_icon(kind, MARGIN + 32, y + ROW_H / 2.0f, 54);
#endif
    rect pb = {W - MARGIN - 190, y + 16, 190, 80};
    pill(pb, "Put back", 0);
    char cname[260], fname[280], cdir[300], fsub[340];
    sanitize_display(it->orig_name, cname, sizeof cname);
    text_fit(&f_ui_bold, 37, cname, pb.x - 180 - 20, fname, sizeof fname);
    plain_text(&f_ui_bold, 37, 180, y + 8, fname, BLACK);
    sanitize_display(it->orig_dir, cdir, sizeof cdir);
    snprintf(fsub, sizeof fsub, "From %s", cdir);
    char subfit[340];
    text_fit(&f_ui, 28, fsub, pb.x - 180 - 20, subfit, sizeof subfit);
    plain_text(&f_ui, 28, 180, y + 60, subfit, BLACK);
    if (i < ntitems - 1) hand_row_line(y + ROW_H - 1);
}

/* The question before emptying the Trash: a box by hand in the middle, and two answers by hand. */
static int ask_empty_trash(void) {
    const rect box = {156, 524, 760, 356};
    const rect r_no = {216, 750, 300, 88};
    const rect r_yes = {556, 750, 300, 88};
    int rx = box.x - 18, ry = box.y - 18, rw = box.w + 36, rh = box.h + 36;
    press_off();
    snapshot under = snap(rx, ry, rw, rh);
#ifdef HAND_H
    hand_quiet++, fill(box.x - 14, box.y - 14, box.w + 28, box.h + 28, WHITE), hand_quiet--;
    hand_box(box.x, box.y, box.w, box.h, 6, 0);
#else
    rrect_fill(box.x + 8, box.y + 10, box.w, box.h, 28, 0x80);
    rrect_fill(box.x, box.y, box.w, box.h, 28, WHITE);
    rrect_line(box.x + 2, box.y + 2, box.w - 4, box.h - 4, 26, 4, BLACK);
#endif
    plain_text_center(&f_ui_bold, 38, W / 2, box.y + 64, "Empty the Trash?", BLACK);
    pill(r_no, "Cancel", 0);
    pill(r_yes, "Sure?", 1);
    refresh(rx, ry, rw, rh, WF_GC16, 0, 0);
    long long t0 = now_ms();
    int res = 0, down = 0, dx = 0, dy = 0, moved = 0;
    for (;;) {
        long long rem = SURE_MS - (now_ms() - t0);
        if (rem <= 0) break;
        event e = input_wait((int)rem);
        if (e.type == EV_NONE) continue;
        if (e.type == EV_POWER) {
            press_forget();
            unsnap(&under);
            refresh(rx, ry, rw, rh, WF_GL16, 0, 0);
            sleep_now();
            return 0;
        }
        if (e.type == EV_DOWN) {
            down = 1, dx = e.x, dy = e.y, moved = 0;
            if (hit(r_no, e.x, e.y)) press_on(r_no);
            else if (hit(r_yes, e.x, e.y)) press_on(r_yes);
            continue;
        }
        if (e.type == EV_MOVE) {
            if (down && (abs(e.x - dx) >= GEST_DEAD || abs(e.y - dy) >= GEST_DEAD)) { moved = 1; press_off(); }
            continue;
        }
        if (e.type != EV_TAP) continue;
        down = 0;
        if (e.x == -1000 && e.y == -1000) { press_off(); continue; }
        if (gest_nav(&e) == 1 || hit(back_btn, e.x, e.y)) { res = -1; break; }
        if (moved || gest_moved(&e)) { moved = 0; press_off(); continue; }
        if (hit(r_no, e.x, e.y)) { res = 0; break; }
        if (hit(r_yes, e.x, e.y)) {
            if (now_ms() - t0 < SURE_MIN) { press_off(); continue; }
            res = 1;
            break;
        }
        if (!hit(box, e.x, e.y)) { res = 0; break; }
        press_off();
    }
    press_forget();
    unsnap(&under);
    refresh(rx, ry, rw, rh, WF_GL16, 0, 0);
    return res;
}

static void browse_trash(void) {
    int list_y = SUBBAR_Y + SUBBAR_H + 14;
    list l = {.top = list_y, .bottom = H, .row_h = ROW_H, .draw = draw_trash_row};
    const rect empty_b = {W - MARGIN - 270, SUBBAR_Y + 6, 270, 80};

    for (;;) {
        trash_load();
        l.n = ntitems;

        file_head("Trash", NULL);
        char cnt[64];
        snprintf(cnt, sizeof cnt, "%d item%s", ntitems, ntitems == 1 ? "" : "s");
        plain_text(&f_ui_bold, 32, MARGIN, SUBBAR_Y + 26, cnt, BLACK);
        if (ntitems > 0) pill(empty_b, "Empty trash", 0);
        hand_row_line(SUBBAR_Y + SUBBAR_H);

        list_draw(&l);
        if (ntitems == 0) {
#ifdef HAND_H
            hand_put(&thing_bin, W / 2, 620);
#else
            ficon_trash(W / 2.0f, 620, 200);
#endif
            plain_text_center(&f_ui_bold, 46, W / 2, 760, "Trash is empty", BLACK);
        }
        flip();

        int down = 0, dx = 0, dy = 0, moved = 0;
        for (;;) {
            event e = list_wait(&l, -1);
            if (e.type == EV_NONE) continue;
            if (e.type == EV_POWER) { sleep_now(); break; }
            if (e.type == EV_DOWN) {
                down = 1; dx = e.x; dy = e.y; moved = 0;
                if (hit(back_btn, e.x, e.y)) press_on(back_btn);
                else if (ntitems > 0 && hit(empty_b, e.x, e.y)) press_on(empty_b);
                else if (list_at(&l, e.y) >= 0) {
                    rect pb = {W - MARGIN - 190, list_row(&l, list_at(&l, e.y)) + 16, 190, 80};
                    if (hit(pb, e.x, e.y)) press_on(list_clip(&l, pb));
                }
                continue;
            }
            if (e.type == EV_MOVE) {
                if (down && (abs(e.x - dx) >= GEST_DEAD || abs(e.y - dy) >= GEST_DEAD)) {
                    moved = 1;
                    press_off();
                }
                continue;
            }
            if (e.type != EV_TAP) continue;
            down = 0;
            if (e.x == -1000 && e.y == -1000) { press_off(); continue; }
            if (gest_nav(&e) == 1) { press_forget(); return; }
            if (moved || gest_moved(&e)) { press_off(); continue; }
            if (hit(back_btn, e.x, e.y)) { press_forget(); return; }
            if (ntitems > 0 && hit(empty_b, e.x, e.y)) {
                press_off();
                int asked = ask_empty_trash();
                if (asked < 0) { press_forget(); return; }
                if (asked > 0) {
                    if (empty_trash() != 0) show_toast("Some Trash items could not be removed");
                    l.off = 0;
                    break;
                }
                continue;
            }
            {
                int row = list_at(&l, e.y);
                if (row >= 0) {
                    rect pb = {W - MARGIN - 190, list_row(&l, row) + 16, 190, 80};
                    if (hit(pb, e.x, e.y)) {
                        press_off();
                        char err[128] = "";
                        if (trash_put_back(row, err, sizeof err) != 0) show_toast(err);
                        break;
                    }
                }
            }
            press_off();
        }
    }
}

/* ---- main folder browser -------------------------------------------------------------------- */

typedef struct { int look_only; char cur[FPATH_MAX]; } folder_view;

static int count_visible_items(const char *dir);

static void draw_row_label(const char *name, const char *right, int y, int h, int right_x) {
    char cname[260], fname[280];
    sanitize_display(name, cname, sizeof cname);
    int rw = (right && *right) ? text_width(&f_ui, 30, right) : 0;
    int maxw = right_x - rw - (rw ? 24 : 0) - 180;
    if (maxw < 80) maxw = 80;
    text_fit(&f_ui_bold, 37, cname, maxw, fname, sizeof fname);
    int ty = y + h / 2 - 21;
    plain_text(&f_ui_bold, 37, 180, ty, fname, BLACK);
    if (rw) plain_text_right(&f_ui, 30, right_x, y + h / 2 - 17, right, BLACK);
}

static void draw_folder_row(void *what, int i, int y) {
    const folder_view *fv = what;
    const dir_item *it = &ditems[i];
    int actionable = !fv->look_only && !it->locked;
    (void)actionable;
#ifdef HAND_H
    hand_put(hand_kind_pic(it->kind), 104, y + ROW_H / 2);
    char cname[260], cpath[FPATH_MAX], right[96];
    sanitize_display(it->name, cname, sizeof cname);
    right[0] = 0;
    if (it->locked) {
        draw_row_label(cname, "", y, ROW_H, 936);
        hand_lock_icon(984, y + ROW_H / 2);
        hand_words(898, y + ROW_H / 2 - 12, 164, 64);
    } else {
        if (it->is_dir) {
            int c = join_path(cpath, sizeof cpath, fv->cur, it->name) == 0 ? count_visible_items(cpath) : -1;
            if (c > 0) snprintf(right, sizeof right, "%d item%s", c, c == 1 ? "" : "s");
            else if (c == 0) snprintf(right, sizeof right, "Empty");
        } else if (it->is_link) {
            snprintf(right, sizeof right, "Link");
        } else {
            fmt_size(it->size, right, sizeof right);
        }
        draw_row_label(cname, right, y, ROW_H, 1008);
    }
    if (i < nditems - 1) hand_row_line(y + ROW_H - 1);
#else
    draw_kind_icon(it->kind, MARGIN + 32, y + ROW_H / 2.0f, 54);
    char cname[260], fname[280], meta[128], sz[32], dt[32];
    sanitize_display(it->name, cname, sizeof cname);
    text_fit(&f_ui_bold, 36, cname, 1008 - 180, fname, sizeof fname);
    plain_text(&f_ui_bold, 36, 180, y + 18, fname, BLACK);
    fmt_date(it->mtime, dt, sizeof dt);
    if (it->is_dir) {
        if (it->locked) snprintf(meta, sizeof meta, "Protected  \xC2\xB7  %s", dt);
        else snprintf(meta, sizeof meta, "Folder  \xC2\xB7  %s", dt);
    } else if (it->is_link) {
        snprintf(meta, sizeof meta, "Link  \xC2\xB7  %s", dt);
    } else {
        fmt_size(it->size, sz, sizeof sz);
        if (it->locked) snprintf(meta, sizeof meta, "Protected  \xC2\xB7  %s", sz);
        else snprintf(meta, sizeof meta, "%s  \xC2\xB7  %s", sz, dt);
    }
    plain_text(&f_ui, 26, 180, y + 66, meta, 0x60);
    if (it->locked) ficon_lock(W - MARGIN - 48, y + ROW_H / 2.0f, 44);
    hand_row_line(y + ROW_H - 2);
#endif
}

/* Shows start_dir and what is below it; Back goes up as far as top, then leaves. */
static void browse_folder(const char *start_dir, const char *top) {
    char cur[FPATH_MAX], root_dir[FPATH_MAX];
    snprintf(cur, sizeof cur, "%s", start_dir);
    snprintf(root_dir, sizeof root_dir, "%s", top);
    int list_y = HEADER_H + 38, look_only = 0;
    folder_view fv;
    fv.look_only = 0;
    fv.cur[0] = 0;
    list l = {.top = list_y, .bottom = H, .row_h = ROW_H, .draw = draw_folder_row, .what = &fv};

    for (;;) {
        int oerr = 0;
        load_dir(cur, 0, 0, &oerr);
        look_only = is_dir_look_only(cur) || is_in_trash(cur);
        fv.look_only = look_only;
        snprintf(fv.cur, sizeof fv.cur, "%s", cur);
        l.n = nditems;
        l.top = list_y;

        char title[600];
        folder_title(cur, start_dir, root_dir, title, sizeof title);
        file_head(title, cur);
        if (nditems == 0) {
            const char *empty_msg = (oerr && oerr != ENOENT) ? "Cannot open this folder" : "Empty folder";
            plain_text(&f_ui, 36, MARGIN, list_y + 40, empty_msg, BLACK);
        }
        list_draw(&l);
        flip();

        int down = 0, dx = 0, dy = 0, moved = 0, hold_row = -1, hold_armed = 0, long_fired = 0;
        long long down_t = 0;

        for (;;) {
            int timeout = -1;
            if (down && hold_armed && !moved && !long_fired) {
                long long rem = HOLD_MS - (now_ms() - down_t);
                if (rem <= 0) {
                    long_fired = 1;
                    hold_armed = 0;
                    int idx = hold_row;
                    if (idx >= 0 && idx < nditems) {
                        dir_item chosen = ditems[idx];
                        if (look_only || chosen.locked) {
                            press_off();
                            continue;
                        }
                        rect thing = {MARGIN, list_row(&l, idx), W - 2 * MARGIN, ROW_H};
                        int act = show_action_menu(&chosen, thing, 1);
                        down = 0;
                        long_fired = 0;
                        hold_row = -1;
                        if (act == ACT_RENAME) { do_rename(cur, chosen.name); break; }
                        if (act == ACT_SEND) { do_send(cur, &chosen); break; }
                        if (act == ACT_MOVE) {
                            char moved_dir[FPATH_MAX] = "";
                            if (move_picker(cur, chosen.name, moved_dir, sizeof moved_dir) && moved_dir[0]) {
                                snprintf(cur, sizeof cur, "%s", moved_dir);
                                if (!is_same_or_descendant(cur, root_dir)) snprintf(root_dir, sizeof root_dir, "%s", DIR_US);
                                l.off = 0;
                            }
                            break;
                        }
                        if (act == ACT_DELETE) {
                            if (remove_box(thing, 0)) {
                                char err[128] = "";
                                if (trash_delete_item(cur, chosen.name, err, sizeof err) != 0) show_toast(err);
                            }
                            break;
                        }
                    }
                    continue;
                }
                timeout = (int)rem;
            }

            event e = list_wait(&l, timeout);
            if (e.type == EV_NONE) continue;
            if (e.type == EV_POWER) { down = 0; hold_armed = 0; sleep_now(); continue; }
            if (e.type == EV_DOWN) {
                down = 1, dx = e.x, dy = e.y, moved = 0, hold_row = -1, hold_armed = 0, long_fired = 0;
                down_t = now_ms();
                if (hit(back_btn, e.x, e.y)) press_on(back_btn);
                else {
                    int row = list_at(&l, e.y);
                    if (row >= 0 && hit((rect){MARGIN, list_row(&l, row), W - 2 * MARGIN, ROW_H}, e.x, e.y)) {
                        press_on(list_clip(&l, (rect){MARGIN, list_row(&l, row), W - 2 * MARGIN, ROW_H - 2}));
                        hold_row = row;
                        hold_armed = 1;
                    }
                }
                continue;
            }
            if (e.type == EV_MOVE) {
                if (down && (abs(e.x - dx) >= GEST_DEAD || abs(e.y - dy) >= GEST_DEAD)) {
                    moved = 1;
                    hold_armed = 0;
                    press_off();
                }
                continue;
            }
            if (e.type != EV_TAP) continue;
            down = 0;
            hold_armed = 0;
            if (long_fired) { long_fired = 0; continue; }
            if (e.x == -1000 && e.y == -1000) { press_off(); continue; }

            if (gest_nav(&e) == 1) {
                press_forget();
                if (!strcmp(cur, root_dir) || !strcmp(cur, "/")) return;
                parent_dir(cur, cur, sizeof cur);
                l.off = 0;
                break;
            }
            if (moved || gest_moved(&e)) { press_off(); continue; }
            if (hit(back_btn, e.x, e.y)) {
                press_forget();
                if (!strcmp(cur, root_dir) || !strcmp(cur, "/")) return;
                parent_dir(cur, cur, sizeof cur);
                l.off = 0;
                break;
            }
            {
                int row = list_at(&l, e.y);
                if (row >= 0 && hit((rect){MARGIN, list_row(&l, row), W - 2 * MARGIN, ROW_H}, e.x, e.y)) {
                    dir_item chosen = ditems[row];
                    char full[FPATH_MAX];
                    if (join_path(full, sizeof full, cur, chosen.name) != 0) { show_toast("Path is too long"); continue; }
                    if (is_protected_file_name(chosen.name)) {
                        show_toast("Protected file");
                        continue;
                    }
                    if (chosen.is_link) {
                        show_toast("Cannot open symbolic link");
                        continue;
                    }
                    if (chosen.is_dir) {
                        press_forget();
                        snprintf(cur, sizeof cur, "%s", full);
                        l.off = 0;
                        break;
                    }
                    if (chosen.kind == KIND_BOOK) {
                        press_forget();
                        open_in_books(full);
                        break;
                    }
                    if (chosen.kind == KIND_PICTURE) {
                        press_forget();
                        view_picture(full, chosen.name);
                        break;
                    }
                    if (chosen.kind == KIND_TEXT) {
                        press_forget();
                        int notes_style = path_is_eq_or_under(cur, DIR_NOTES) && has_ext(chosen.name, ".txt");
                        view_text_file(full, chosen.name, notes_style);
                        break;
                    }
                    show_toast("Unknown file type");
                    continue;
                }
            }
            press_off();
        }
    }
}

/* ---- first screen (Documents, Notes, Sketches, Screenshots, Saved Web, Whole Kindle, Trash) - */

enum { H_DOCS, H_NOTES, H_SKETCHES, H_SHOTS, H_WEB, H_WHOLE, H_TRASH };

typedef struct {
    const char *label;
    const char *path;
    const char *sub;
    int tag;
    rect r;
} home_row;

static int count_visible_items(const char *dir) {
    DIR *d = opendir(dir);
    if (!d) return -1;
    int under_us = is_under_mnt_us(dir);
    int n = 0;
    struct dirent *de;
    while ((de = readdir(d)) != 0) {
        if (under_us && de->d_name[0] == '.') continue;
        char full[FPATH_MAX];
        if (join_path(full, sizeof full, dir, de->d_name) != 0) continue;
        struct stat st;
        if (lstat(full, &st) != 0) continue;
        if (under_us && !S_ISLNK(st.st_mode) && S_ISDIR(st.st_mode) && has_ext(de->d_name, ".sdr")) continue;
        n++;
    }
    closedir(d);
    return n;
}

static void draw_home_icon(int tag, float cx, float cy, float s) {
    if (tag == H_DOCS) icon_book(cx, cy, s);
    else if (tag == H_NOTES) icon_page(cx, cy, s);
    else if (tag == H_SKETCHES) icon_pencil(cx, cy, s);
    else if (tag == H_SHOTS) ficon_picture(cx, cy, s);
    else if (tag == H_WEB) icon_globe(cx, cy, s);
    else if (tag == H_TRASH) ficon_trash(cx, cy, s);
    else ficon_folder(cx, cy, s);
}

#define HOME_Y0 (HEADER_H + 12)
#define HOME_RH 144

static int build_home_rows(home_row rows[8]) {
    int n = 0;
    rows[n++] = (home_row){"Documents",   DIR_DOCS,        "/documents",   H_DOCS,     {0, 0, 0, 0}};
    rows[n++] = (home_row){"Notes",       DIR_NOTES,       "/notes",       H_NOTES,    {0, 0, 0, 0}};
    rows[n++] = (home_row){"Sketches",    DIR_SKETCHES,    "/sketches",    H_SKETCHES, {0, 0, 0, 0}};
    rows[n++] = (home_row){"Screenshots", DIR_SCREENSHOTS, "/screenshots", H_SHOTS,    {0, 0, 0, 0}};
    rows[n++] = (home_row){"Saved Web",   DIR_WEB,         "/saved",       H_WEB,      {0, 0, 0, 0}};
    rows[n++] = (home_row){"Whole Kindle", DIR_US,         "/mnt/us",      H_WHOLE,    {0, 0, 0, 0}};
    if (trash_count() > 0)
        rows[n++] = (home_row){"Trash",   DIR_TRASH,       "",             H_TRASH,    {0, 0, 0, 0}};

    for (int i = 0; i < n; i++)
        rows[i].r = (rect){MARGIN, HOME_Y0 + i * HOME_RH, W - 2 * MARGIN, HOME_RH};
    return n;
}

static void draw_home_screen(home_row rows[8], int nrows) {
    header("Files");
    for (int i = 0; i < nrows; i++) {
        rect r = rows[i].r;
        char right[64] = "";
        if (rows[i].tag == H_TRASH) {
            int tc = trash_count();
            if (tc > 0) snprintf(right, sizeof right, "%d item%s", tc, tc == 1 ? "" : "s");
        } else {
            int c = count_visible_items(rows[i].path);
            if (c > 0) snprintf(right, sizeof right, "%d item%s", c, c == 1 ? "" : "s");
            else if (c == 0) snprintf(right, sizeof right, "Empty");
        }
#ifdef HAND_H
        if (rows[i].tag == H_TRASH) hand_put(&thing_bin, 104, r.y + r.h / 2);
        else hand_put(&thing_folder, 104, r.y + r.h / 2);
        draw_row_label(rows[i].label, right, r.y, r.h, 1008);
        if (i < nrows - 1) hand_row_line(r.y + r.h - 1);
#else
        draw_home_icon(rows[i].tag, r.x + 36, r.y + r.h / 2.0f, 60);
        plain_text(&f_serif_bold, 48, r.x + 96, r.y + 30, rows[i].label, BLACK);
        if (right[0]) plain_text_right(&f_ui, 28, r.x + r.w - 36, r.y + 44, right, 0x40);
        fill(r.x, r.y + r.h - 2, r.w, 1, 0xC0);
#endif
    }

    /* Free space line at the bottom of the page */
    int fy = H - 88;
    hand_row_line(fy);
    struct statvfs vs;
    if (statvfs(DIR_US, &vs) == 0 && vs.f_blocks > 0) {
        unsigned long long free_b = (unsigned long long)vs.f_bavail * (unsigned long long)vs.f_frsize;
        unsigned long long total_b = (unsigned long long)vs.f_blocks * (unsigned long long)vs.f_frsize;
        unsigned long long used_b = total_b > free_b ? total_b - free_b : 0;
        char fstr[32], tstr[32], linebuf[96];
        fmt_size(free_b, fstr, sizeof fstr);
        fmt_size(total_b, tstr, sizeof tstr);
        snprintf(linebuf, sizeof linebuf, "%s free of %s", fstr, tstr);
        plain_text(&f_ui_bold, 30, MARGIN, fy + 14, "Storage", BLACK);
        plain_text_right(&f_ui, 30, W - MARGIN, fy + 14, linebuf, BLACK);
        int bw = W - 2 * MARGIN, bh = 16, by = fy + 54;
        int uw = (int)((double)bw * (double)used_b / (double)total_b + 0.5);
        if (uw > bw) uw = bw;
#ifdef HAND_H
        hand_on(), pen_seed(511);
        pen_shape(PEN_P({(float)MARGIN, (float)(by + 2)}, {MARGIN + bw / 2.f, (float)by},
                        {(float)(MARGIN + bw), (float)(by + 2)}, {MARGIN + bw - 2.f, (float)(by + bh)},
                        {MARGIN + bw / 2.f, (float)(by + bh - 2)}, {(float)MARGIN, (float)(by + bh - 1)}), 3.5f, 0);
        if (uw > 4) {
            int x0 = MARGIN + 3, x1 = MARGIN + uw;
            if (x1 > MARGIN + bw - 4) x1 = MARGIN + bw - 4;
            if (x1 > x0 + 2) {
                pen_seed(513);
                pen_shape(PEN_P({(float)x0, (float)(by + 5)}, {(x0 + x1) / 2.f, (float)(by + 4)}, {(float)x1, (float)(by + 5)},
                                {(float)x1, (float)(by + bh - 5)}, {(x0 + x1) / 2.f, (float)(by + bh - 6)},
                                {(float)x0, (float)(by + bh - 5)}), 3.0f, 1);
            }
        }
#else
        rrect_fill(MARGIN, by, bw, bh, 6, 0xD8);
        if (uw > 0) rrect_fill(MARGIN, by, uw, bh, 6, 0x40);
#endif
    } else {
        plain_text(&f_ui, 28, MARGIN, fy + 24, "Storage unavailable", BLACK);
    }
    flip();
}

int main(int argc, char **argv) {
    signal(SIGCHLD, SIG_DFL);
    atexit(on_exit_save);
    if (fb_open() || fonts_load()) return 1;
    input_open();
    want_moves = 1;

    if (argc > 1 && argv[1][0] == '/') {
        char start[FPATH_MAX];
        if (normalize_abs_path(argv[1], start, sizeof start) == 0) {
            browse_folder(start, start);
            return 0;
        }
    }

    home_row rows[8];
    for (;;) {
        int nrows = build_home_rows(rows);
        draw_home_screen(rows, nrows);
        int down = 0, dx = 0, dy = 0, moved = 0;
        for (;;) {
            event e = input_wait(-1);
            if (e.type == EV_POWER) { sleep_now(); continue; }
            if (e.type == EV_DOWN) {
                down = 1; dx = e.x; dy = e.y; moved = 0;
                if (hit(back_btn, e.x, e.y)) press_on(back_btn);
                else {
                    for (int i = 0; i < nrows; i++)
                        if (hit(rows[i].r, e.x, e.y)) { press_on(rows[i].r); break; }
                }
                continue;
            }
            if (e.type == EV_MOVE) {
                if (down && (abs(e.x - dx) >= GEST_DEAD || abs(e.y - dy) >= GEST_DEAD)) {
                    moved = 1;
                    press_off();
                }
                continue;
            }
            if (e.type != EV_TAP) continue;
            down = 0;
            if (e.x == -1000 && e.y == -1000) { press_off(); continue; }
            /* Swipe right does nothing on the first screen (SPEC-1B section 0). */
            if (moved || gest_moved(&e)) { press_off(); continue; }
            if (hit(back_btn, e.x, e.y)) { press_forget(); return 0; }
            int opened = 0;
            for (int i = 0; i < nrows; i++) {
                if (!hit(rows[i].r, e.x, e.y)) continue;
                press_forget();
                if (rows[i].tag == H_TRASH) browse_trash();
                else browse_folder(rows[i].path, rows[i].tag == H_WHOLE ? "/" : rows[i].path);
                opened = 1;
                break;
            }
            if (opened) break;
            press_off();
        }
    }
}
