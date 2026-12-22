/* waves: round 2 of the display test (FOUNDATION.md, step 1c): text that moves, in today's fast mode and in our own pulses (tools/wave/own.py), side by side, for
 * his eyes. Tap: every strip scrolls the same way for the same time, each as fast as it can, then it rests. Then two whole pages that follow his finger.
 * Which number is which way is not shown before the end. His picks: one line per page in /root/waves.log. Round 1 (modes of the maker) is in git, 22 Dec 2026.
 * The own pulses are put into the display's memory at the start and taken out at the end; a restart of the Kindle takes them out too. */
#include "ui.h"
#include "gest.h"
#include <math.h>
#include <time.h>
#define WF_OWN 8
#define LOG "/root/waves.log"
enum { N = 4, TOP = 122, BAND = 280, FOOT = TOP + N * BAND, LEFT = 96, KEYS_Y = FOOT + 14, KEYS_H = 92, LINE_Y = KEYS_Y + KEYS_H + 14, TALL = 3400, WAY_LONG = 900, TIME_LONG = 2600 };
/* told: which of our pulses (the display takes them by the degrees we name): moving, and 3 more = settling. ms: one picture */
static const struct { const char *name; int pushes, told, ms; } way[N] = {{"A2, then finished (today)", 9, -1, 145}, {"Ours, 10 pushes", 10, 0, 158}, {"Ours, 13 pushes", 13, 6, 194}, {"Ours, 16 pushes", 16, 12, 229}};
enum { LIGHT, DARK, FINGER, FINGER_DARK, SCENES, SETTLE_MS = 172 };
static const struct { const char *name, *what; unsigned char order[N]; } scene[SCENES] = {
    {"Moving text on white", "Tap the text: it moves, then rests. Do it a few times.", {2, 0, 3, 1}},
    {"Moving text on black", "Tap the text: it moves, then rests. Do it a few times.", {1, 3, 0, 2}},
    {"Your finger moves it", "Push the page up and down. Tap a number to change the way.", {3, 1, 2, 0}},
    {"Your finger, dark page", "Push the page up and down. Tap a number to change the way.", {0, 2, 1, 3}}};
static int at, taps, now, best, ranks[N], ranked;
static unsigned char *tall, *code;       /* the long page in all greys; what each dot of the glass was sent last */
static unsigned char fast[N][16][256], soft_[256], two[256];
static int shown_at[N], dirty[N], target, up, moving;   /* rows from the top of the long page; dirty: it moved and has not settled */
static double due[N], begun;
static int whole(void) { return at >= FINGER; }
static int dark(void) { return at == DARK || at == FINGER_DARK; }
static int used[N][16][16]; /* tests: which changes were asked of our pulses */

static const char *const title[2] = {"The lamp above the sea", "A letter from the north"};
static const char *const words[2][24] = {
    {"Every evening the keeper climbed the ninety steps with a can of oil", "and a cloth. He wiped the glass until the first star stood in it,",
     "then he lit the wick and sat down beside it to wait for the boats.", "Nobody had ever told him how long a night is. He had measured",
     "it himself, in cups of tea and in pages, and it was never the same.", "In winter it had eleven cups. In June it had hardly three, and the",
     "light in the window was pale before the book was finished.", "Once a ship had answered. It put out its lamp and lit it again,",
     "three times, slowly, as one nods to a neighbour across the street.", "He wrote the hour on the wall with a pencil. It is still there.",
     "People ask what he thought about, up there. He thought about the", "cloth, mostly, and whether the oil would last until Friday.",
     "The sea does not need company. But it likes to be looked at,", "and somebody has to do it. That was how he put it, if you asked.",
     "When the electric light came he stayed on for one more year, to", "see whether it knew what it was doing. It did not wipe the glass.",
     "So he went up with his cloth as before, ninety steps, every evening,", "and nobody wrote that down, because nobody was there to see it.",
     "The boats noticed. They said the light looked cleaner than it had to.", 0},
    {"My dear, the snow has reached the window and the dog refuses to go", "out. We have burned the old fence and are now looking at the chairs.",
     "You would laugh. Your uncle reads the almanac aloud, all of it,", "with the voices. Yesterday he was the tides of a harbour none of us",
     "has seen, and we clapped, because he did the ebb so well.", "The post comes on skis when it comes. If this reaches you before",
     "the thaw, send nothing heavy: two needles, and a lemon if there are", "lemons. I would like to smell one. Here everything smells of wood,",
     "wool and dog, which is honest, but one gets tired of honesty.", "At night it is so quiet that I hear the clock in the other house.",
     "I have begun to set ours by it. They are both wrong, your uncle", "says, but at least they agree, and that is more than most people do.",
     "I think of you when the kettle sings, and when it does not.", "Do not worry about the roof. It has decided to stay.",
     "The children have built a bear out of snow. It looks like the mayor.", "He came to see it and stood in front of it for quite a while.",
     "Then he took off his hat. I shall never forget that, the two of them", "with the same round shoulders, being polite to each other.",
     "Write soon, and write small. I have only the one lamp.", 0}};

static int fits(font *f, int px, int from, int to, int width) { /* the largest size up to px in which these lines are not too long */
    for (int p = 0; p < 2; p++) for (int i = from; i < to && words[p][i]; i++) while (px > 20 && text_width(f, px, words[p][i]) > width) px--;
    return px;
}

/* What to write for a dot that shall look white or black while it moves, by what it was sent last: own.py, TO_WHITE and to_black */
static void make_tables(void) {
    for (int v = 0; v < 256; v++) soft_[v] = (v + 42) / 85 * 85, two[v] = v < 0x98 ? 0 : 255;
    for (int k = 1; k < N; k++) for (int c = 0; c < 16; c++) for (int v = 0; v < 256; v++) {
        int white = soft_[v] >= 0xAA;
        fast[k][c][v] = white ? (c == 0 || c == 14 ? 0xE0 : 0xFF) : c == 0 || c == 14 || (c == 5 && way[k].pushes >= 11) ? 0x00 : 0x10;
    }
}
static void draw_tall(void) {
    unsigned char *glass = fb, paper = dark() ? BLACK : WHITE, ink = dark() ? WHITE : BLACK;
    int h = H, x = whole() ? 70 : LEFT + 20, y = 10, px = fits(&f_serif, whole() ? 42 : 38, 0, 24, whole() ? W - 140 : W - LEFT - 60);
    fb = tall, H = TALL;
    memset(fb, paper, (size_t)PITCH * TALL);
    for (int k = 0; y < TALL - 200; k++) {
        text(&f_serif_bold, 58, x, y, title[k & 1], ink), y += 90;
        for (int i = 0; words[k & 1][i] && y < TALL - 60; i++, y += 52) text(i % 6 == 5 ? &f_ui : &f_serif, i % 6 == 5 ? 27 : px, x, y, words[k & 1][i], ink);
        y += 60;
    }
    fb = glass, H = h;
}
struct box_ { int x, y, w, h; };
static struct box_ place(int b) { return whole() ? (struct box_){0, TOP, W, FOOT - TOP} : (struct box_){LEFT, TOP + b * BAND, W - LEFT, BAND - 8}; }
/* One strip shows the long page from row o on, moving or at rest. */
static void put(int b, int o, int rest) {
    struct box_ r = place(b);
    int k = scene[at].order[whole() ? now : b];
    unsigned char row[2048];
    static int log = -1;
    if (log < 0) log = getenv("WAVES_USED") != 0;
    for (int j = 0; j < r.h; j++) {
        const unsigned char *s = tall + (size_t)(o + j) * PITCH + r.x;
        unsigned char *c = code + (size_t)(r.y + j) * PITCH + r.x;
        if (log && k) for (int i = 0; i < r.w; i++) used[k][c[i] >> 4][(rest ? soft_[s[i]] : fast[k][c[i] >> 4][s[i]]) >> 4] |= rest ? 2 : 1;
        if (rest) for (int i = 0; i < r.w; i++) row[i] = soft_[s[i]];
        else if (!k) for (int i = 0; i < r.w; i++) row[i] = two[s[i]];
        else for (int i = 0; i < r.w; i++) row[i] = fast[k][c[i] >> 4][s[i]];
        memcpy(c, row, r.w), memcpy(fb + (size_t)(r.y + j) * PITCH + r.x, row, r.w);
    }
    if (!k) refresh(r.x, r.y, r.w, r.h, WF_A2, 0, 0);
    else { /* desk/panel.h shall neither count these nor finish them */
        int off = panel_it.off;
        panel_it.off = 1, panel_force = way[k].told + (rest ? 3 : 0);
        refresh(r.x, r.y, r.w, r.h, WF_OWN, 0, 0);
        panel_it.off = off, panel_force = -1;
        if (rest) { unsigned m = marker; ioctl(fbfd, INK_WAIT_TAKEN, &m); } /* own.py: nothing may be joined with a settling */
    }
    shown_at[b] = o, dirty[b] = !rest && k, due[b] = ink_now() + (rest ? SETTLE_MS : way[k].ms);
}

/* ---- the frame around them ---------------------------------------------------------------------------------------- */
static rect number(int i) { return (rect){36 + i * 253, KEYS_Y, 241, KEYS_H}; }
static const rect next_btn = {736, LINE_Y, 300, 76}, best_btn = {36, LINE_Y, 440, 76};
static void button(rect r, const char *t, int on) {
    fill(r.x, r.y, r.w, r.h, on ? BLACK : WHITE), frame(r.x, r.y, r.w, r.h, 3, BLACK);
    text_center(&f_ui_bold, 32, r.x + r.w / 2, r.y + (r.h - 40) / 2, t, on ? WHITE : BLACK);
}
static void draw_foot(void) {
    static const char *const place[N] = {"best", "2nd", "3rd", "last"};
    fill(0, FOOT, W, H - FOOT, WHITE);
    for (int i = 0; i < N; i++) {
        char t[24];
        int k = -1;
        for (int j = 0; j < ranked; j++) if (ranks[j] == i) k = j;
        if (!whole() && k >= 0) snprintf(t, sizeof t, "%d  %s", i + 1, place[k]); else snprintf(t, sizeof t, "%d", i + 1);
        button(number(i), t, whole() ? now == i : k >= 0);
    }
    if (whole()) {
        char t[40];
        if (best < 0) snprintf(t, sizeof t, "This one is best"); else snprintf(t, sizeof t, "Best: %d", best + 1);
        button(best_btn, t, best == now);
    } else text(&f_ui, 28, 36, LINE_Y + 20, ranked ? "Tap the next best, or Next." : "Then tap the best number first.", BLACK);
    button(next_btn, at == SCENES - 1 ? "Done" : "Next", 0);
}
static void show_foot(void) { draw_foot(), refresh(0, FOOT, W, H - FOOT, WF_GC16, 0, 0); }
static void show_all(void) { /* the whole screen, clean and at rest */
    char t[80];
    hand_paper = 0, hand_quiet = 1;
    fill(0, 0, W, H, WHITE);
    snprintf(t, sizeof t, "%d of %d: %s", at + 1, SCENES, scene[at].name);
    text(&f_ui_bold, 38, 36, 14, t, BLACK), text(&f_ui, 28, 36, 68, scene[at].what, BLACK);
    if (!whole()) for (int b = 0; b < N; b++) { snprintf(t, sizeof t, "%d", b + 1); text_center(&f_ui_bold, 48, LEFT / 2, TOP + b * BAND + 104, t, BLACK); }
    for (int b = 0; b < (whole() ? 1 : N); b++) {
        struct box_ r = place(b);
        int k = scene[at].order[whole() ? now : b];
        for (int j = 0; j < r.h; j++) {
            unsigned char *c = code + (size_t)(r.y + j) * PITCH + r.x;
            for (int i = 0; i < r.w; i++) c[i] = (k ? soft_ : two)[tall[(size_t)(target + j) * PITCH + r.x + i]];
            memcpy(fb + (size_t)(r.y + j) * PITCH + r.x, c, r.w);
        }
        shown_at[b] = target, dirty[b] = 0, due[b] = ink_now() + 520;
    }
    draw_foot(), refresh(0, 0, W, H, WF_GC16, 1, 0);
}
static void begin(int s) {
    at = s, taps = now = ranked = target = up = moving = 0, best = -1;
    draw_tall(), show_all();
}
static void note(void) {
    FILE *f = fopen(LOG, "a");
    time_t t = time(0);
    char when[32];
    if (!f) return;
    strftime(when, sizeof when, "%m-%d %H:%M", gmtime(&t));
    fprintf(f, "%s UTC, round 2, told %d degrees, %s, %d taps:", when, panel_temp(), scene[at].name, taps);
    if (whole()) fprintf(f, " best: %s", best < 0 ? "none" : way[scene[at].order[best]].name);
    else for (int i = 0; i < ranked; i++) fprintf(f, "%s %d. %s", i ? ";" : "", i + 1, way[scene[at].order[ranks[i]]].name);
    fprintf(f, "%s\n", !whole() && !ranked ? " none" : ""), fclose(f);
}
static int picked[SCENES];
static void results(void) {
    hand_paper = 0, hand_quiet = 1;
    fill(0, 0, W, H, WHITE);
    text(&f_ui_bold, 44, 60, 60, "Your picks", BLACK);
    for (int s = 0; s < SCENES; s++) {
        text(&f_ui, 30, 60, 170 + s * 120, scene[s].name, BLACK);
        text(&f_ui_bold, 34, 60, 210 + s * 120, picked[s] < 0 ? "none" : way[picked[s]].name, BLACK);
    }
    text(&f_ui, 28, 60, 700, "How many pictures a second each way can show:", BLACK);
    for (int i = 0; i < N; i++) { char t[90]; snprintf(t, sizeof t, "%.1f   %s", 1000. / way[i].ms, way[i].name); text(&f_ui, 28, 60, 750 + i * 44, t, BLACK); }
    text(&f_ui, 28, 60, 1000, "Saved. Tap to start again, or swipe from the left edge to leave.", BLACK);
    refresh(0, 0, W, H, WF_GC16, 1, 0);
}
/* Our pulses go into the display's memory (they are read back and checked there), or come out again. */
static int pulses(int in) {
    if (getenv("WAVES_NO_LOAD")) return 0;
    return system(in ? "cd /root/wave && python3 wave.py own 10 13 16 > /tmp/waves.load 2>&1" : "cd /root/wave && python3 wave.py maker >> /tmp/waves.load 2>&1");
}
static double ease(double x) { return x <= 0 ? 0 : x >= 1 ? 1 : x * x * (3 - 2 * x); }
/* Sends what is due. Returns when the next thing is due, 1e18 if everything rests. */
static double turn(void) {
    double t = ink_now(), next = 1e18;
    int n = whole() ? 1 : N;
    if (moving && !whole()) { /* tapped: all strips go the same way in the same time */
        double x = ease((t - begun) / TIME_LONG);
        target = (int)(WAY_LONG * (up ? 1 - x : x));
        if (t - begun >= TIME_LONG) moving = 0, up = !up;
    }
    for (int b = 0; b < n; b++) {
        int go = shown_at[b] != target, settle = !go && dirty[b] && !moving;
        if (t >= due[b] + (settle ? 25 : 0)) { /* 25: the picture before must really be done */
            if (go) put(b, target, 0); else if (settle) put(b, target, 1);
            go = shown_at[b] != target, settle = !go && dirty[b] && !moving;
        }
        double when = go || settle ? due[b] + (settle ? 25 : 0) : moving && !whole() ? fmax(due[b], t + 10) : 1e18; /* it moves, but not by a whole row yet: look again soon */
        if (when < next) next = when;
    }
    return next;
}

int main(void) {
    if (fb_open() || fonts_load()) return 1;
    input_open();
    want_moves = 1;
    ink_bar_hide(), ink_dark_off_for_this(1); /* the page is higher from here on */
    if (!(tall = malloc((size_t)PITCH * TALL)) || !(code = calloc(H, PITCH))) return 1;
    hand_paper = 0, hand_quiet = 1;
    fill(0, 0, W, H, WHITE), text(&f_ui, 34, 60, 600, "One moment, the new pulses go in...", BLACK), refresh(0, 0, W, H, WF_GC16, 1, 0);
    if (pulses(1)) {
        fill(0, 560, W, 200, WHITE), text(&f_ui, 34, 60, 600, "The new pulses did not go in. Tap to leave, and tell me.", BLACK), refresh(0, 560, W, 200, WF_GC16, 0, 0);
        while (input_wait(-1).type != EV_TAP) {}
        pulses(0), ink_bar_show(), ink_dark_off_for_this(0);
        return 0;
    }
    make_tables(), begin(0);
    int hold = 0, y0 = 0, from = 0;
    for (;;) {
        double next = at < SCENES ? turn() : 1e18, left = next - ink_now();
        event e = input_wait(next > 1e17 ? -1 : left <= 0 ? 0 : (int)ceil(left));
        if (e.type == EV_NONE) continue;
        if (e.type == EV_POWER) { sleep_now(); hold = 0; if (at < SCENES) moving = 0, show_all(); else results(); continue; }
        if (e.type == EV_DOWN) { if (at < SCENES && whole() && e.y >= TOP && e.y < FOOT && e.x >= GEST_EDGE) hold = moving = 1, y0 = e.y, from = target, taps++; continue; }
        if (e.type == EV_MOVE) { if (hold) { int o = from + y0 - e.y; target = o < 0 ? 0 : o > TALL - (FOOT - TOP) ? TALL - (FOOT - TOP) : o; } continue; }
        if (e.type != EV_TAP) continue;
        if (hold) { hold = moving = 0; continue; }
        if (gest_nav(&e) == 1) break;
        if (gest_moved(&e)) continue;
        if (at == SCENES) { begin(0); continue; }
        if (e.y >= TOP && e.y < FOOT) { if (!whole() && !moving) moving = 1, begun = ink_now(), taps++; continue; }
        if (hit(next_btn, e.x, e.y)) {
            note();
            picked[at] = whole() ? best < 0 ? -1 : scene[at].order[best] : ranked ? scene[at].order[ranks[0]] : -1;
            if (at + 1 < SCENES) begin(at + 1); else at = SCENES, results();
            continue;
        }
        if (whole() && hit(best_btn, e.x, e.y)) { best = best == now ? -1 : now, show_foot(); continue; }
        for (int i = 0; i < N; i++) if (hit(number(i), e.x, e.y)) {
            if (whole()) { now = i, show_all(); break; } /* each way begins on a clean page */
            int k = 0;
            while (k < ranked && ranks[k] != i) k++;
            if (k < ranked) ranked = k; else ranks[ranked++] = i; /* tapped again: this one and the later ones are open again */
            show_foot();
            break;
        }
    }
    pulses(0);
    if (getenv("WAVES_USED")) {
        FILE *f = fopen(getenv("WAVES_USED"), "w");
        for (int k = 1; f && k < N; k++) for (int a = 0; a < 16; a++) for (int b = 0; b < 16; b++) if (used[k][a][b]) fprintf(f, "%d %d %d %d\n", way[k].pushes, a * 2, b * 2, used[k][a][b]);
        if (f) fclose(f);
    }
    ink_bar_show(), ink_dark_off_for_this(0);
    return 0;
}
