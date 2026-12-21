/* Repair 7: kbd_line shows the text around the cursor even past 4088 bytes.
 * cc -std=gnu11 -Wall -Wextra -Wno-unused-function -I apps -I apps/tests -o test_kbd_line apps/tests/test_kbd_line.c && ./test_kbd_line */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>

typedef struct { int x, y, w, h; } rect;
typedef struct { int dummy; } font;
typedef struct { int w, h, ox, oy, adv; unsigned char *bm; } glyph;
typedef struct { int type, x, y, ux, uy; } event;

static font f_ui;
static glyph one = {0, 0, 0, 0, 10, 0};
static glyph zero = {0, 0, 0, 0, 0, 0};
static int in_ink, drawn_n, cursor_x;
static char drawn[20000];

static int font_ascent(font *f, int px) { (void)f; in_ink = 1; return px * 3 / 4; }
static const glyph *glyph_get(font *f, int px, int c) { (void)f; (void)px; return c == 0x200b ? &zero : &one; }
static int utf8_next(const char **sp) {
    const unsigned char *s = (const unsigned char *)*sp;
    int n = s[0] >= 0xF0 ? 4 : s[0] >= 0xE0 ? 3 : s[0] >= 0xC0 ? 2 : 1, cp = s[0];
    if (s[0] == 0xE2 && s[1] == 0x80 && s[2] == 0x8B) cp = 0x200b;
    if (in_ink) for (int i = 0; i < n; i++) if (drawn_n < (int)sizeof drawn - 1) drawn[drawn_n++] = (char)s[i];
    *sp += n;
    return cp;
}
static int text_width(font *f, int px, const char *t) {
    (void)f; (void)px; in_ink = 0; int n = 0;
    while (*t) { const unsigned char *s = (const unsigned char *)t; t += s[0] >= 0xF0 ? 4 : s[0] >= 0xE0 ? 3 : s[0] >= 0xC0 ? 2 : 1; n++; }
    return n * 10;
}
#define H 1448
#define W 1072
#define PITCH 1088
#define BLACK 0
#define WHITE 255
static unsigned char fb[16];
static void fill(int x, int y, int w, int h, int c) { (void)y; (void)c; if (w == 4 && h == 60) cursor_x = x; }
static void frame(int x, int y, int w, int h, int t, int c) { (void)x; (void)y; (void)w; (void)h; (void)t; (void)c; }

enum { EV_NONE, EV_TAP, EV_POWER, EV_DOWN, EV_MOVE };
static event evq[256];
static int evq_head, evq_tail, ink_late_move;
#define SH_SLOTS 16
static unsigned ink_epoch;
static int sh_hand_state(const void *f) { (void)f; return 0; }
static struct { int done; struct { int down, counts; } f[SH_SLOTS]; } sh_fingers;
static int sh_sheet_up(void) { return 0; }
typedef struct { rect r; int code; char label[12]; } key;
static key kb_keys[1];
static int kb_nkeys;
#define K_NONE 0
#define K_BACK (-1)
#define K_ENTER (-2)
#define K_SPACE (-5)
static int hit(rect r, int x, int y) { return x >= r.x && x < r.x + r.w && y >= r.y && y < r.y + r.h; }
static void kb_down(int x, int y) { (void)x; (void)y; }
static int kb_tap(int x, int y) { (void)x; (void)y; return 0; }
static void press_off(void) {}

#include "kbd.h"

static int checks, fails;
static void check(const char *name, int ok) {
    checks++;
    if (!ok) fails++, printf("FAIL %s\n", name);
}
int main(void) {
    char s[6001], want[64];
    for (int i = 0; i < 6000; i++) s[i] = (char)('a' + (i * 7 + 3) % 26);
    s[6000] = 0;
    rect r = {0, 0, 500, 80};

    kbd_finger held;
    kb_nkeys = 1;
    kb_keys[0] = (key){.r = {10, 10, 80, 80}, .code = K_BACK};
    event down = {.type = EV_DOWN, .x = 15, .y = 20};
    kbd_down(&held, &down, 0);
    ink_epoch++;
    check("a wake cancels a held delete", !kbd_due(&held, 450) && !held.due);
    kbd_down(&held, &down, 0);
    check("a late repeat leaves a full interval", kbd_due(&held, 479) && !kbd_due(&held, 480) && kbd_due(&held, 559));

    char small[8] = "ab";
    int badcur = 5;
    check("cur past the end is refused", kbd_put(small, sizeof small, &badcur, 'x') == 0);
    check("cur past the end: text and cursor untouched", !strcmp(small, "ab") && badcur == 5);

    char zeros[1000];
    int zn = 0;
    for (int i = 0; i < 100; i++) { zeros[zn++] = 'a'; zeros[zn++] = (char)0xE2; zeros[zn++] = (char)0x80; zeros[zn++] = (char)0x8B; }
    zeros[zn] = 0;
    drawn_n = 0, cursor_x = -1;
    kbd_line((rect){0, 0, 300, 80}, zeros, zn, 0, -1);
    check("zero-advance glyph: the line is drawn", cursor_x >= 0);

    char bad[401];
    memset(bad, 0x80, 400);
    bad[400] = 0;
    drawn_n = 0, cursor_x = -1;
    kbd_line((rect){0, 0, 500, 80}, bad, 0, 0, -1);
    check("continuation-only text: no read below the buffer", cursor_x >= 0);

    drawn_n = 0, cursor_x = -1;
    kbd_line(r, s, 6000, 0, -1);
    drawn[drawn_n] = 0;
    memcpy(want, s + 5955, 45), want[45] = 0;
    check("cursor at 6000: the drawn text has the last 45 characters", strstr(drawn, want) != 0);
    check("cursor at 6000: cursor drawn in the box", cursor_x > 100);

    drawn_n = 0, cursor_x = -1;
    kbd_line(r, s, 4500, 0, -1);
    drawn[drawn_n] = 0;
    memcpy(want, s + 4490, 20), want[20] = 0;
    check("cursor at 4500: the drawn text has characters around the cursor", strstr(drawn, want) != 0);
    check("cursor at 4500: the drawn text does not start at the beginning of the string", strncmp(drawn, s, 20) != 0);
    check("cursor at 4500: cursor drawn away from the left edge", cursor_x > 100);
    printf("%d checks, %d failed\n", checks, fails);
    return fails != 0;
}
