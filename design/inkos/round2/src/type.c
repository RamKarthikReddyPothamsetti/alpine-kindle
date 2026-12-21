/* Normal letters for the drafts: lines "font|size|x|y|align(l,c,r)|text" in, 1072x1448 bytes out (1 = black). y is the line the letters stand on. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define STB_TRUETYPE_IMPLEMENTATION
#include "stb_truetype.h"
enum { W = 1072, H = 1448 };
static unsigned char out[W * H];
static const unsigned char *u8(const unsigned char *s, int *c) { int n = *s < 0x80 ? 0 : *s < 0xE0 ? 1 : *s < 0xF0 ? 2 : 3; *c = n ? *s & (0x3F >> n) : *s; for (s++; n-- && *s; s++) *c = *c << 6 | (*s & 63); return s; }
int main(void) {
    char l[2048], at[512] = ""; static unsigned char *d; stbtt_fontinfo f;
    while (fgets(l, sizeof l, stdin)) {
        l[strcspn(l, "\n")] = 0; char *p = l, *a[6]; for (int i = 0; i < 6; i++) a[i] = i < 5 ? strsep(&p, "|") : p;
        if (strcmp(at, a[0])) { FILE *q = fopen(a[0], "rb"); if (!q) return 2; fseek(q, 0, SEEK_END); long n = ftell(q); rewind(q); free(d); d = malloc(n); if (fread(d, 1, n, q) != (size_t)n) return 3; fclose(q); stbtt_InitFont(&f, d, 0); strcpy(at, a[0]); }
        float s = stbtt_ScaleForMappingEmToPixels(&f, atof(a[1])), x = atof(a[2]), w = 0; int c, adv, y = atoi(a[3]);
        for (const unsigned char *t = (void *)a[5]; *t;) { t = u8(t, &c); stbtt_GetCodepointHMetrics(&f, c, &adv, 0); w += adv * s; }
        if (*a[4] == 'r') x -= w; if (*a[4] == 'c') x -= w / 2;
        for (const unsigned char *t = (void *)a[5]; *t;) { t = u8(t, &c); int bw, bh, ox, oy; unsigned char *b = stbtt_GetCodepointBitmapSubpixel(&f, s, s, x - (int)x, 0, c, &bw, &bh, &ox, &oy); stbtt_GetCodepointHMetrics(&f, c, &adv, 0);
            for (int j = 0; j < bh; j++) for (int i = 0; i < bw; i++) { int X = (int)x + ox + i, Y = y + oy + j; if (b[j * bw + i] > 110 && X >= 0 && Y >= 0 && X < W && Y < H) out[Y * W + X] = 1; } stbtt_FreeBitmap(b, 0); x += adv * s; }
    }
    fwrite(out, 1, sizeof out, stdout); return 0;
}
