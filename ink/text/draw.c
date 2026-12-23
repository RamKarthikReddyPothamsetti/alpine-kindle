#include "draw.h"

static int put_letter(char out[5], uint32_t c) {
    int n = c < 0x80 ? 1 : c < 0x800 ? 2 : c < 0x10000 ? 3 : 4;
    static const uint8_t lead[5] = {0, 0, 0xC0, 0xE0, 0xF0};
    for (int i = n - 1; i > 0; i--, c >>= 6) out[i] = (char)(0x80 | (c & 63));
    out[0] = (char)(lead[n] | c), out[n] = 0;
    return n;
}
int text_letter(int font, int px, uint32_t c) {
    char s[5];
    if (c >= 0x300 && c < 0x370) return 0; /* an accent */
    if (c == '\t') return 4 * text_letter(font, px, ' ');
    if (c < ' ') return 0;
    put_letter(s, c);
    return kit_width(font, px, s);
}
int text_line(paper *p, const text *t, int a, int b, int x, int top, int font, int px, uint8_t ink) {
    char part[512], s[5];
    for (int n; a < b && (!p || x < p->w); a += n) {
        n = text_read(t, a, b, part, sizeof part);
        if (n < 1) break;
        for (const unsigned char *c = (const unsigned char *)part, *end = c + n; c < end;) {
            int k = *c < 0x80 ? 1 : *c >= 0xC2 && *c <= 0xDF ? 2 : (*c & 0xF0) == 0xE0 ? 3 : *c >= 0xF0 && *c <= 0xF4 ? 4 : 0;
            uint32_t v = k == 1 ? *c : k ? *c & (0x7Fu >> k) : 0xFFFD;
            for (int i = 1; i < k; i++) if (c + i >= end || (c[i] & 0xC0) != 0x80) k = 0, v = 0xFFFD; else v = v << 6 | (c[i] & 63);
            if ((k == 3 && (v < 0x800 || (v >= 0xD800 && v < 0xE000))) || (k == 4 && (v < 0x10000 || v > 0x10FFFF))) k = 0, v = 0xFFFD;
            if (p && v > ' ' && v != 0x7F) put_letter(s, v), kit_text(p, font, px, x, top, s, ink);
            x += text_letter(font, px, v), c += k ? k : 1;
        }
    }
    return x;
}
