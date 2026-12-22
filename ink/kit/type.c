/* type.c: text from TrueType files. Letters are made once and kept in a store of fixed size; the oldest go when it is full. Four greys, no grain. */
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#include "inside.h"

/* stb asks for memory while it makes a letter: it gets a piece of the store's workbench, which is swept before the next letter. No malloc after opening. */
static void *bench(size_t n, void *me);
#define STBTT_malloc(n, me) bench(n, me)
#define STBTT_free(p, me) ((void)(p), (void)(me))
#define STBTT_assert(x) ((void)sizeof(x)) /* its only use for us would be to end the program for a letter: without memory it draws nothing */
#define STBTT_STATIC
#define STB_TRUETYPE_IMPLEMENTATION
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-function"
#pragma GCC diagnostic ignored "-Wsign-compare"
#include "third/stb_truetype.h"
#pragma GCC diagnostic pop

enum { SPARE = KIT_FONTS, FACES = KIT_FONTS + 2, BENCH = 256 << 10, LETTERS = 2048, FIRSTS = 4096, PAIRS = 2048, BIG = 400, NONE = -1 };
static const char *const files[FACES] = {"Inter-Regular.ttf", "Inter-SemiBold.ttf", "JetBrainsMono-Regular.ttf", "Cormorant-Bold.ttf", "Fallback.ttf", "DejaVuSans-Chess.ttf"};
typedef struct { uint64_t key; int at, next; short w, h, x, y, wide; uint8_t face; int glyph; } letter; /* at: its dots in the store, one byte each, 0 to 3 */
typedef struct { uint64_t key; int by; } pair;
static struct {
    stbtt_fontinfo face[FACES]; void *map[FACES]; size_t len[FACES];
    uint8_t *bench; size_t used;
    uint8_t *dots; int put;                             /* a ring: where the next letter's dots go */
    letter *l; int oldest, many, *first; size_t bytes;  /* a ring too, in the same order; first: the chains by key */
    pair *pairs;
} it;

static void *bench(size_t n, void *me) {
    (void)me;
    n = (n + 15) & ~(size_t)15;
    if (n > BENCH - it.used) return 0;
    it.used += n;
    return it.bench + it.used - n;
}
static int face_open(int i, const char *dir) {
    char path[512];
    struct stat st;
    snprintf(path, sizeof path, "%s/%s", dir, files[i]);
    int fd = open(path, O_RDONLY);
    if (fd < 0) return -1;
    void *m = fstat(fd, &st) || st.st_size < 64 ? MAP_FAILED : mmap(0, (size_t)st.st_size, PROT_READ, MAP_PRIVATE, fd, 0);
    close(fd);
    if (m == MAP_FAILED) return -1;
    if (!stbtt_InitFont(&it.face[i], m, 0)) { munmap(m, (size_t)st.st_size); return -1; }
    it.map[i] = m, it.len[i] = (size_t)st.st_size;
    return 0;
}
void kit_close(void) {
    for (int i = 0; i < FACES; i++) if (it.map[i]) munmap(it.map[i], it.len[i]);
    free(it.bench), free(it.dots), free(it.l), free(it.first), free(it.pairs), memset(&it, 0, sizeof it);
}
int kit_open(const char *dir) {
    if (it.map[KIT_PLAIN]) return 0;
    for (int i = 0; i < FACES; i++) face_open(i, dir);
    it.bench = malloc(BENCH), it.dots = malloc(KIT_STORE), it.l = calloc(LETTERS, sizeof *it.l), it.first = malloc(FIRSTS * sizeof *it.first), it.pairs = calloc(PAIRS, sizeof *it.pairs);
    if (!it.map[KIT_PLAIN] || !it.bench || !it.dots || !it.l || !it.first || !it.pairs) { kit_close(); return -1; }
    for (int i = 0; i < FIRSTS; i++) it.first[i] = NONE;
    return 0;
}
size_t kit_kept(int *letters) { if (letters) *letters = it.many; return it.bytes; }

static int chain(uint64_t key) { return (int)(key * 0x9E3779B97F4A7C15u >> 52); }
static void drop_oldest(void) {
    letter *l = &it.l[it.oldest];
    int *p = &it.first[chain(l->key)];
    while (*p != it.oldest) p = &it.l[*p].next;
    *p = l->next, it.bytes -= (size_t)(l->w * l->h), it.oldest = (it.oldest + 1) % LETTERS, it.many--;
}
/* Room for n bytes at one piece. What lies there is always the oldest. */
static int room(int n) {
    int at = it.put;
    if (at + n > KIT_STORE) { /* the rest of the ring stays empty this round */
        while (it.many && it.l[it.oldest].at >= at) drop_oldest();
        at = 0;
    }
    while (it.many && it.l[it.oldest].at >= at && it.l[it.oldest].at < at + n) drop_oldest(); /* none begins before `at` and reaches over it: the last round has seen to that */
    it.put = at + n;
    return at;
}
static const letter *letter_of(int font, int px, int c) {
    uint64_t key = (uint64_t)font << 40 | (uint64_t)px << 24 | (uint64_t)c;
    for (int i = it.first[chain(key)]; i != NONE; i = it.l[i].next) if (it.l[i].key == key) return &it.l[i];
    int face = it.map[font] ? font : KIT_PLAIN, glyph = stbtt_FindGlyphIndex(&it.face[face], c), try[] = {KIT_PLAIN, SPARE, SPARE + 1};
    for (int i = 0; i < 3 && !glyph; i++) if (it.map[try[i]] && (glyph = stbtt_FindGlyphIndex(&it.face[try[i]], c))) face = try[i];
    letter n = {.key = key, .face = (uint8_t)face, .glyph = glyph};
    /* Small pictures nobody has here are left out with the signs that join them, as in v1.0; another letter nobody has gets the face's empty box. */
    int left_out = !glyph && (c < 32 || (c >= 0x1F000 && c <= 0x1FAFF) || (c >= 0x2600 && c <= 0x27BF) || (c >= 0xFE00 && c <= 0xFE0F) || c == 0x200D || c == 0x200B || c == 0xFEFF);
    if (!left_out) {
        float s = stbtt_ScaleForPixelHeight(&it.face[face], (float)px);
        int wide, side, x0, y0, x1, y1;
        stbtt_GetGlyphHMetrics(&it.face[face], glyph, &wide, &side), n.wide = (short)(wide * s + .5f); /* whole dots, as in v1.0: a text keeps its width */
        it.used = 0, stbtt_GetGlyphBitmapBox(&it.face[face], glyph, s, s, &x0, &y0, &x1, &y1);
        if (x1 > x0 && y1 > y0 && x1 - x0 <= 2 * BIG && y1 - y0 <= 2 * BIG) n.x = (short)x0, n.y = (short)y0, n.w = (short)(x1 - x0), n.h = (short)(y1 - y0);
        n.at = room(n.w * n.h);
        if (n.w) {
            uint8_t *d = it.dots + n.at;
            memset(d, 0, (size_t)(n.w * n.h)), it.used = 0;
            stbtt_MakeGlyphBitmap(&it.face[face], d, n.w, n.h, n.w, s, s, glyph);
            for (int i = 0; i < n.w * n.h; i++) d[i] = (uint8_t)((d[i] * 3 + 127) / 255);
        }
    } else n.at = it.put;
    if (it.many == LETTERS) drop_oldest();
    int slot = (it.oldest + it.many++) % LETTERS, *f = &it.first[chain(key)];
    n.next = *f, *f = slot, it.l[slot] = n, it.bytes += (size_t)(n.w * n.h);
    return &it.l[slot];
}
/* By how much two letters move together, in whole dots. The face's table is slow to search, so what was found is kept. */
static int nearer(int px, int face_a, int a, const letter *b) {
    if (face_a != b->face || face_a == KIT_MONO || !a || !b->glyph) return 0;
    uint64_t key = (uint64_t)(face_a + 1) << 56 | (uint64_t)px << 40 | (uint64_t)a << 20 | (uint64_t)b->glyph;
    pair *p = &it.pairs[key * 0x9E3779B97F4A7C15u >> 53];
    if (p->key != key) {
        float by = stbtt_GetGlyphKernAdvance(&it.face[face_a], a, b->glyph) * stbtt_ScaleForPixelHeight(&it.face[face_a], (float)px);
        p->key = key, p->by = (int)(by < 0 ? by - .5f : by + .5f);
    }
    return p->by;
}
static int asked(int *font, int *px) {
    if (*font < 0 || *font >= KIT_FONTS) *font = KIT_PLAIN;
    if (*px > BIG) *px = BIG;
    return it.map[KIT_PLAIN] && *px > 0;
}
int kit_above(int font, int px) {
    int up, down, gap;
    if (!asked(&font, &px)) return 0;
    const stbtt_fontinfo *f = &it.face[it.map[font] ? font : KIT_PLAIN];
    stbtt_GetFontVMetrics(f, &up, &down, &gap);
    return (int)(up * stbtt_ScaleForPixelHeight(f, (float)px) + .5f);
}
/* One walk for measuring, counting and drawing, so that they never disagree. Ends after the letter that would leave the room. */
static int walk(paper *p, int font, int px, int x, int base, const char *t, uint8_t ink, int room_, int *bytes) {
    const char *start = t;
    int from = x, face = 0, last = 0;
    box c = {0, 0, 0, 0};
    uint8_t to[3][4]; /* for each step of a letter's edge: what it makes of 00 55 AA FF */
    if (p) {
        c = kit_clip(p);
        for (int s = 1; s < 4; s++) for (int g = 0; g < 4; g++) to[s - 1][g] = s == 3 ? ink : (uint8_t)((g * 85 * (3 - s) + ink * s + 127) / 255 * 85);
    }
    while (*t) {
        const char *next = t;
        const letter *l = letter_of(font, px, kit_letter(&next));
        int by = last ? nearer(px, face, last, l) : 0;
        if (x + by + l->wide - from > room_) break;
        x += by, t = next, face = l->face, last = l->glyph;
        int X = x + l->x, Y = base + l->y, x0 = X > c.x ? X : c.x, x1 = X + l->w < c.x + c.w ? X + l->w : c.x + c.w;
        for (int y = Y > c.y ? Y : c.y; p && y < Y + l->h && y < c.y + c.h; y++) {
            const uint8_t *s = it.dots + l->at + (y - Y) * l->w - X;
            uint8_t *q = kit_at(p, y);
            for (int i = x0; i < x1; i++) if (s[i]) q[i] = to[s[i] - 1][q[i] >> 6];
        }
        x += l->wide;
    }
    if (bytes) *bytes = (int)(t - start);
    return x;
}
enum { ENDLESS = 1 << 28 };
int kit_text(paper *p, int font, int px, int x, int top, const char *t, uint8_t ink) { return asked(&font, &px) ? walk(p, font, px, x, top + kit_above(font, px), t, ink, ENDLESS, 0) : x; }
int kit_width(int font, int px, const char *t) { return asked(&font, &px) ? walk(0, font, px, 0, 0, t, 0, ENDLESS, 0) : 0; }
int kit_count(int font, int px, const char *t, int room_) { int n = 0; if (asked(&font, &px)) walk(0, font, px, 0, 0, t, 0, room_ < 0 ? 0 : room_, &n); return n; }
void kit_fit(int font, int px, const char *t, int room_, char *out, size_t cap) {
    if (!cap) return;
    int n = kit_count(font, px, t, room_);
    if (!t[n] && (size_t)n < cap) { memcpy(out, t, (size_t)n + 1); return; }
    int dots = kit_width(font, px, "...");
    n = kit_count(font, px, t, room_ - dots);
    if ((size_t)n + 4 > cap) n = cap > 4 ? (int)cap - 4 : 0;
    for (;; n--) { /* not through the middle of a letter, no blank before the dots, and what the last letter and a dot do to each other counts too */
        while (n > 0 && (((unsigned char)t[n] & 0xC0) == 0x80 || t[n - 1] == ' ')) n--;
        snprintf(out, cap, "%.*s...", n, t);
        if (n <= 0 || kit_width(font, px, out) <= room_) break;
    }
    if (n <= 0 && dots > room_) out[0] = 0;
}
