/* keydots.h: the keyboard in black and white only. Its greys (ground, shadows, the special keys) become fine even patterns of black
 * dots; 300 dots an inch make them look grey. So the display's quick full mode (DU) can draw it: its modes for greys took 0.47 s for
 * every change between letters, capitals and signs, this takes 0.2 s (20 Dec 2026). */
#ifndef KEYDOTS_H
#define KEYDOTS_H
static void key_dots(unsigned char *glass, int pitch, int x, int y, int w, int h) {
    static const unsigned char order[4][4] = {{0, 8, 2, 10}, {12, 4, 14, 6}, {3, 11, 1, 9}, {15, 7, 13, 5}};
    static unsigned char many[256]; /* black dots of 16; 16: black, 0: white */
    if (!many[0]) {
        for (int v = 0; v < 256; v++) many[v] = v < 128 ? 16 : 0; /* the edges of letters */
        many[0xE8] = 1, many[0xC8] = 3, many[0xA8] = 5;
    }
    for (int j = y; j < y + h; j++) {
        unsigned char row[2048], *g = glass + (size_t)j * pitch + x; /* the glass is slow to read dot by dot */
        const unsigned char *o = order[j & 3];
        memcpy(row, g, w);
        for (int i = 0; i < w; i++) row[i] = o[(x + i) & 3] < many[row[i]] ? 0 : 255;
        memcpy(g, row, w);
    }
}
#endif
