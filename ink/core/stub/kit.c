#include "kit.h"
#include <string.h>
/* Space to _, five rows of three dots each, the top left dot is the highest bit. */
static const uint16_t letters[64] = {
    0x0000, 0x2482, 0x5A00, 0x5F7D, 0x7CFA, 0x52A5, 0x6AAB, 0x2400, 0x1491, 0x4494, 0x1550, 0x0BA0, 0x0014, 0x01C0, 0x0002, 0x12A4,
    0x7B6F, 0x2C97, 0x73E7, 0x73CF, 0x5BC9, 0x79CF, 0x79EF, 0x7249, 0x7BEF, 0x7BCF, 0x0410, 0x0414, 0x1511, 0x0E38, 0x4454, 0x72C2,
    0x7BE7, 0x2BED, 0x6BAE, 0x3923, 0x6B6E, 0x79A7, 0x79A4, 0x396B, 0x5BED, 0x7497, 0x126A, 0x5BAD, 0x4927, 0x5FED, 0x6B6D, 0x2B6A,
    0x6BA4, 0x2B73, 0x6BAD, 0x388E, 0x7492, 0x5B6F, 0x5B6A, 0x5BFD, 0x5AAD, 0x5A92, 0x72A7, 0x6926, 0x4889, 0x64B6, 0x2A00, 0x0007};
void kit_fill(paper *p, box b, uint8_t grey) {
    b = box_cut(b, box_cut(p->clip, (box){0, 0, p->w, p->h}));
    for (int y = b.y; y < b.y + b.h; y++) memset(p->px + (long)y * p->stride + b.x, grey, (size_t)b.w);
}
int kit_width(int font, int px, const char *s) { (void)font; return (int)strlen(s) * 4 * (px / 6 ? px / 6 : 1); }
int kit_text(paper *p, int font, int px, int x, int top, const char *s, uint8_t ink) {
    (void)font;
    for (int d = px / 6 ? px / 6 : 1; *s; s++, x += 4 * d) {
        int c = *s >= 'a' && *s <= 'z' ? *s - 32 : *s;
        for (int i = 0; c >= 32 && c < 96 && i < 15; i++) if (letters[c - 32] >> (14 - i) & 1) kit_fill(p, (box){x + i % 3 * d, top + i / 3 * d, d, d}, ink);
    }
    return x;
}
