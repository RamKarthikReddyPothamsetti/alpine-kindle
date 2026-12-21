#include "ui.h"
enum { QH = 74 };
static int qtop(void) { return KB_TOP - 22 - QH; }
static void row(const char *const *t, int n) {
    int y = qtop(), gap = 8, sum = 0, w[16], room = W - 44 - (n - 1) * gap, x = 22;
    for (int i = 0; i < n; i++) w[i] = text_width(&f_ui_bold, 32, t[i]) + 36, sum += w[i];
    for (int i = 0; i < n; i++) w[i] += (room - sum) / n;
    fill(0, y, W, QH, 0xE8);
    for (int i = 0; i < n; i++) {
        rrect_fill(x, y + 14, w[i], QH - 16, 12, 0xA8), rrect_fill(x, y + 10, w[i], QH - 16, 12, WHITE);
        text_center(&f_ui_bold, 32, x + w[i] / 2, y + 10 + (QH - 16 - 32) / 2 - 4, t[i], BLACK);
        x += w[i] + gap;
    }
    key_dots(fb, PITCH, 0, y, W, QH);
}
int main(void) {
    static const char *const web[] = {".com", ".in", ".org", "/", "-", "@", "youtube", "claude"}, *const notes[] = {".", ",", "?", "!", "'", "\"", "-", ":", "(", ")"};
    static const char *const page[] = {"Neural networks are a set of algorithms, modelled", "loosely after the human brain, that are designed to", "recognise patterns. They interpret sensory data", "through a kind of machine perception, labelling or", "clustering raw input. The patterns they recognise", "are numerical, contained in vectors, into which all", "real-world data, be it images, sound, text or time", "series, must be translated.", "", "They help us cluster and classify. You can think of", "them as a layer on top of the data you store and", "manage.", "", "Key concepts of deep neural networks"};
    if (fb_open() || fonts_load()) return 1;
    input_open();
    int plain = getenv("PREV_PLAIN") != 0, n = getenv("PREV_NOTES") != 0, top = KB_TOP - 22 - (plain ? 0 : QH) - 92;
    fill(0, 0, W, H, WHITE);
    for (int i = 0; i < 14; i++) if (30 + i * 58 + 50 < top) text(&f_ui, 38, 44, 30 + i * 58, page[i], BLACK);
    fill(0, top, W, 3, BLACK), fill(0, top + 3, W, 89, WHITE);
    fill(22, top + 14, W - 44, 66, BLACK), fill(25, top + 17, W - 50, 60, WHITE), text(&f_ui, 40, 44, top + 24, n ? "Ask about the second lecture" : "youtube", BLACK);
    kb_enter_label = "enter", kb_draw();
    if (!plain) row(n ? notes : web, n ? 10 : 8);
    refresh(0, 0, W, H, WF_GC16, 1, 0);
    for (;;) input_wait(1000);
}
