/* store.c: see store.h. */
#define _DARWIN_C_SOURCE
#include "store.h"
#include "canvas.h"
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

static const char magic[] = "INKSKT1\n";
enum { INDEX_MOST = 1 << 16, BMP_ROWS = 4000 };

static int call(const store *s, const char *what) { return s->watch ? s->watch(s->me, what) : 0; }
static void put32(uint8_t *p, uint32_t v) { for (int i = 0; i < 4; i++) p[i] = (uint8_t)(v >> 8 * i); }
static uint32_t get32(const uint8_t *p) { return p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24; }
static uint32_t check(const uint8_t *p, size_t n) { uint32_t h = 2166136261u; while (n--) h = (h ^ *p++) * 16777619u; return h; }

/* ---- a file, carefully ---- */
static int through(const store *s, const char *dir) {
    int fd = open(dir, O_RDONLY | O_CLOEXEC), bad = fd < 0 || (fsync(fd) && errno != EINVAL);
    if (fd >= 0) close(fd);
    return call(s, "fsync dir") < 0 ? 1 : bad;
}
int store_put(const store *s, const char *dir, const char *file, const void *data, size_t n) {
    char tmp[STORE_PATH], path[STORE_PATH];
    snprintf(tmp, sizeof tmp, "%s/.%s.part", dir, file), snprintf(path, sizeof path, "%s/%s", dir, file);
    int why = call(s, "open");
    int fd = why < 0 ? -1 : open(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_NOFOLLOW | O_CLOEXEC, 0644);
    if (fd < 0) return why < 0 ? -why : errno;
    for (size_t done = 0; !why && done < n;) {
        size_t part = n - done > 1 << 16 ? 1 << 16 : n - done;
        int w = call(s, "write");
        ssize_t got = w < 0 ? -1 : write(fd, (const char *)data + done, w > 0 && (size_t)w < part ? (size_t)w : part);
        if (w > 0 && (size_t)w < part && got > 0) { why = ENOSPC; break; } /* the drive took so much and no more */
        if (got < 0) { why = w < 0 ? -w : errno; break; }
        done += (size_t)got;
    }
    int fault = call(s, "fsync");
    if (!why && (fault < 0 || (fsync(fd) && errno != EINVAL))) why = fault < 0 ? -fault : errno;
    if (close(fd) && !why) why = errno;
    fault = call(s, "rename");
    if (!why && (fault < 0 || rename(tmp, path))) why = fault < 0 ? -fault : errno;
    if (why) { unlink(tmp); return why; }
    through(s, dir);
    return 0;
}
long store_get(const char *path, void *data, size_t room) {
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return -1;
    size_t n = 0;
    for (ssize_t got; n < room && (got = read(fd, (char *)data + n, room - n)) > 0;) n += (size_t)got;
    close(fd);
    if (n < room) ((char *)data)[n] = 0;
    return (long)n;
}

/* ---- the picture for the list ---- */
static void thumb_make(const uint8_t *dots, uint8_t *to) {
    for (int j = 0; j < THUMB_H; j++) {
        int y0 = j * CANVAS_H / THUMB_H, y1 = (j + 1) * CANVAS_H / THUMB_H;
        for (int i = 0; i < THUMB_W; i++) {
            int x0 = i * CANVAS_W / THUMB_W, x1 = (i + 1) * CANVAS_W / THUMB_W;
            unsigned sum = 0;
            for (int y = y0; y < y1; y++) for (int x = x0; x < x1; x++) sum += dots[(long)y * CANVAS_W + x];
            unsigned ink = 255 - sum / (unsigned)((x1 - x0) * (y1 - y0)); /* a line of two dots is a tenth of a dot of this picture: it must still show */
            to[j * THUMB_W + i] = (uint8_t)(255 - (ink * 4 > 255 ? 255 : ink * 4));
        }
    }
}

/* ---- packing, the same as in canvas.c but of the whole page: (dot, how many) ---- */
static long pack(const uint8_t *src, size_t n, uint8_t *out, size_t room) {
    size_t at = 0;
    for (size_t i = 0; i < n;) {
        size_t run = 1;
        while (i + run < n && src[i + run] == src[i] && run < 255) run++;
        if (at + 2 > room) return -1;
        out[at++] = src[i], out[at++] = (uint8_t)run, i += run;
    }
    return (long)at;
}
static int unpack(const uint8_t *in, size_t n, uint8_t *dst, size_t want) {
    size_t at = 0;
    for (size_t i = 0; i + 1 < n; i += 2) {
        if (!in[i + 1] || at + in[i + 1] > want) return 0;
        memset(dst + at, in[i], in[i + 1]), at += in[i + 1];
    }
    return at == want;
}

/* ---- a drawing ---- */
int store_save(const store *s, const char *dir, const char *file, const uint8_t *dots, long long time, unsigned flags) {
    size_t all = (size_t)CANVAS_W * CANVAS_H, thumb = THUMB_W * THUMB_H, from = STORE_HEAD + thumb;
    uint8_t *w = s->work;
    long n = pack(dots, all, w + from, s->room - from - 4);
    if (n < 0) return ENOMEM;
    memcpy(w, magic, 8);
    w[8] = CANVAS_W & 255, w[9] = CANVAS_W >> 8, w[10] = CANVAS_H & 255, w[11] = CANVAS_H >> 8;
    put32(w + 12, (uint32_t)time), put32(w + 16, 0), put32(w + 20, flags);
    w[24] = THUMB_W & 255, w[25] = THUMB_W >> 8, w[26] = THUMB_H & 255, w[27] = THUMB_H >> 8, put32(w + 28, (uint32_t)n);
    thumb_make(dots, w + STORE_HEAD);
    size_t end = from + (size_t)n;
    put32(w + end, check(w, end));
    return store_put(s, dir, file, w, end + 4);
}
static int header(const uint8_t *h, store_item *it, uint32_t *length) {
    if (memcmp(h, magic, 8) || h[8] + (h[9] << 8) != CANVAS_W || h[10] + (h[11] << 8) != CANVAS_H || h[24] + (h[25] << 8) != THUMB_W || h[26] + (h[27] << 8) != THUMB_H) return 0;
    it->time = get32(h + 12), it->flags = get32(h + 20), *length = get32(h + 28);
    return 1;
}
int store_load(const store *s, const char *dir, const char *file, uint8_t *dots, store_item *it) {
    char path[STORE_PATH];
    snprintf(path, sizeof path, "%s/%s", dir, file);
    if (call(s, "read") < 0) return EIO;
    long n = store_get(path, s->work, s->room);
    if (n < 0) return errno == ENOENT ? ENOENT : EIO;
    uint32_t length;
    store_item got = {{0}, 0, 0};
    size_t from = STORE_HEAD + THUMB_W * THUMB_H;
    if (n < (long)from + 4 || n >= (long)s->room || !header(s->work, &got, &length) || from + length + 4 != (size_t)n || check(s->work, from + length) != get32(s->work + from + length)) return EBADMSG;
    if (!unpack(s->work + from, length, dots, (size_t)CANVAS_W * CANVAS_H)) return EBADMSG;
    snprintf(got.file, sizeof got.file, "%s", file);
    if (it) *it = got;
    return 0;
}
int store_picture(const store *s, const char *dir, const char *file, uint8_t *dots, int w, int h) {
    char path[STORE_PATH];
    uint32_t length, *ink = calloc((size_t)w * (size_t)h, sizeof *ink);
    store_item it;
    const size_t from = STORE_HEAD + THUMB_W * THUMB_H, all = (size_t)CANVAS_W * CANVAS_H;
    memset(dots, 255, (size_t)w * (size_t)h);
    snprintf(path, sizeof path, "%s/%s", dir, file);
    const long n = ink ? store_get(path, s->work, s->room) : -1;
    int bad = !ink ? ENOMEM : n < 0 ? (errno == ENOENT ? ENOENT : EIO) : n < (long)from + 4 || n >= (long)s->room || !header(s->work, &it, &length) || from + length + 4 != (size_t)n ? EBADMSG : 0;
    for (size_t i = 0, at = 0; !bad && i + 1 < length; i += 2) { /* (dot, how many), as pack() wrote them */
        const uint8_t v = s->work[from + i], run = s->work[from + i + 1];
        if (!run || at + run > all) { bad = EBADMSG; break; }
        for (size_t k = at; v < 255 && k < at + run; k++) ink[k / CANVAS_W * (size_t)h / CANVAS_H * (size_t)w + k % CANVAS_W * (size_t)w / CANVAS_W] += 255u - v;
        at += run;
    }
    const uint32_t area = (uint32_t)(CANVAS_W / w) * (uint32_t)(CANVAS_H / h);
    for (size_t i = 0; !bad && i < (size_t)w * (size_t)h; i++) { const uint32_t dark = ink[i] * 2 / (area ? area : 1); dots[i] = (uint8_t)(255 - (dark > 255 ? 255 : dark)); } /* twice as dark: a thin line must still show */
    free(ink);
    return bad;
}
static int newer(const void *a, const void *b) {
    const store_item *x = a, *y = b;
    return x->time != y->time ? (x->time < y->time) - (x->time > y->time) : strcmp(y->file, x->file);
}
int store_list(const char *dir, store_item *out, int most) {
    DIR *d = opendir(dir);
    if (!d) return -1;
    int n = 0;
    for (struct dirent *e; (e = readdir(d));) {
        size_t len = strlen(e->d_name);
        char path[STORE_PATH];
        if (e->d_name[0] == '.' && len > 6 && !strcmp(e->d_name + len - 5, ".part")) { /* what a kill left in the middle of a save: nobody writes it any more after a minute */
            struct stat st;
            snprintf(path, sizeof path, "%s/%s", dir, e->d_name);
            if (!stat(path, &st) && st.st_mtime < time(0) - 60) unlink(path);
            continue;
        }
        if (e->d_name[0] == '.' || len < 5 || len >= STORE_NAME || strcmp(e->d_name + len - 4, ".ink")) continue;
        uint8_t h[STORE_HEAD];
        uint32_t length;
        store_item it = {{0}, 0, 0};
        snprintf(path, sizeof path, "%s/%s", dir, e->d_name);
        int fd = open(path, O_RDONLY | O_CLOEXEC), good = fd >= 0 && pread(fd, h, sizeof h, 0) == sizeof h && header(h, &it, &length);
        if (fd >= 0) close(fd);
        if (!good) { struct stat st; if (stat(path, &st)) continue; it.time = st.st_mtime; } /* a file that is not whole is in the list, so that he sees it and it is never written over */
        snprintf(it.file, sizeof it.file, "%s", e->d_name);
        if (n < most) out[n++] = it;
        else { qsort(out, (size_t)n, sizeof *out, newer); if (newer(&it, &out[n - 1]) < 0) out[n - 1] = it; }
    }
    closedir(d);
    qsort(out, (size_t)n, sizeof *out, newer);
    return n;
}

/* ---- the old Sketch ---- */
/* One 8 bit BMP of today's Sketch as dots of the canvas, from its top left corner: a taller picture is cut, a shorter one is white below. 0, or the errno. */
static int bmp_read(const char *path, uint8_t *dots, long long *time) {
    FILE *f = fopen(path, "rb");
    struct stat st;
    if (!f) return errno;
    uint8_t fh[14], dib[40], pal[1024], grey[256], row[(CANVAS_W + 3) & ~3];
    int why = EBADMSG;
    if (fstat(fileno(f), &st) || !S_ISREG(st.st_mode) || fread(fh, 1, 14, f) != 14 || fh[0] != 'B' || fh[1] != 'M' || fread(dib, 1, 40, f) != 40) goto done;
    uint32_t off = get32(fh + 10), size = get32(dib), used = get32(dib + 32);
    int32_t w = (int32_t)get32(dib + 4), h = (int32_t)get32(dib + 8);
    int up = h > 0, rows = h < 0 ? -h : h;
    if (size < 40 || size > 124 || w != CANVAS_W || !rows || rows > BMP_ROWS || get32(dib + 12) != (1u | 8u << 16) || get32(dib + 16) || off < 14 + size) goto done;
    int stride = (w + 3) & ~3;
    if ((long long)st.st_size < (long long)off + (long long)rows * stride) goto done;
    uint32_t colours = used && used < 256 ? used : 256;
    if (fseeko(f, (off_t)(14 + size), SEEK_SET) || (off - 14 - size) / 4 < colours || fread(pal, 4, colours, f) != colours) goto done;
    for (int i = 0; i < 256; i++) grey[i] = (uint32_t)i < colours ? (uint8_t)((29 * pal[4 * i] + 150 * pal[4 * i + 1] + 77 * pal[4 * i + 2]) >> 8) : 255; /* blue, green, red */
    memset(dots, 255, (size_t)CANVAS_W * CANVAS_H);
    for (int i = 0; i < rows; i++) {
        int y = up ? rows - 1 - i : i; /* the row that lies in the file as the i-th is the y-th from the top */
        if (fseeko(f, (off_t)off + (off_t)i * stride, SEEK_SET) || fread(row, 1, (size_t)stride, f) != (size_t)stride) goto done;
        if (y < CANVAS_H) for (int x = 0; x < CANVAS_W; x++) dots[(long)y * CANVAS_W + x] = grey[row[x]];
    }
    *time = st.st_mtime, why = 0;
done:
    fclose(f);
    return why;
}
static int listed(const char *list, const char *key) {
    for (const char *at = list; (at = strstr(at, key)); at++) if (at == list || at[-1] == '\n') return 1;
    return 0;
}
int store_import(const store *s, const char *dir, const char *own, uint8_t *dots, char made[STORE_NAME]) {
    char index[STORE_PATH], list[INDEX_MOST];
    snprintf(index, sizeof index, "%s/imported", own);
    long n = store_get(index, list, sizeof list - 1);
    list[n < 0 ? 0 : n] = 0;
    DIR *d = opendir(dir);
    if (!d) return 0;
    int result = 0;
    for (struct dirent *e; result == 0 && (e = readdir(d));) {
        size_t len = strlen(e->d_name);
        char path[STORE_PATH], key[160];
        struct stat st;
        if (e->d_name[0] == '.' || len < 5 || len > 80 || strcasecmp(e->d_name + len - 4, ".bmp") || strpbrk(e->d_name, "\t\n")) continue;
        snprintf(path, sizeof path, "%s/%s", dir, e->d_name);
        if (stat(path, &st) || !S_ISREG(st.st_mode)) continue;
        snprintf(key, sizeof key, "%s\t%lld\t%lld\t", e->d_name, (long long)st.st_size, (long long)st.st_mtime);
        if (listed(list, key)) continue;
        long long time = 0;
        int bad = bmp_read(path, dots, &time), file_made = 0;
        for (int k = 0; !bad && k < 1000; k++) {
            char at[STORE_PATH];
            snprintf(made, STORE_NAME, k ? "sketch-%lld-%d.ink" : "sketch-%lld.ink", (long long)st.st_mtime, k);
            snprintf(at, sizeof at, "%s/%s", dir, made);
            if (!access(at, F_OK)) continue;
            if (store_save(s, dir, made, dots, time, STORE_OLD)) result = -1;
            else file_made = 1;
            break;
        }
        size_t at = strlen(list);
        if (!result && at + strlen(key) + STORE_NAME + 2 < sizeof list) {
            snprintf(list + at, sizeof list - at, "%s%s\n", key, file_made ? made : "-"); /* a picture that is no drawing of today's Sketch is noted, too, and left alone */
            if (!store_put(s, own, "imported", list, strlen(list))) { result = file_made; continue; }
        }
        if (file_made) snprintf(path, sizeof path, "%s/%s", dir, made), unlink(path); /* not noted, it would be copied again each time */
        result = -1;
    }
    closedir(d);
    return result;
}
