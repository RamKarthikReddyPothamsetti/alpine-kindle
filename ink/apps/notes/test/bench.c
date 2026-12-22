/* For the Kindle, in /tmp: only computes and prints; no Ink, no screen. Made-up notes in a folder of its own. The times are Notes' own part, without the socket. */
#define NOTES_NO_MAIN
#include "../notes.c"
#include <unistd.h>
static double sum, worst; static int times;
#define TIME(what, count, ...) do { sum = worst = 0, times = count; for (int i = 0; i < times; i++) { double t = now_ms(); __VA_ARGS__; t = now_ms() - t; sum += t; if (t > worst) worst = t; } printf("%-58s %7.2f ms, slowest %7.2f\n", what, sum / times, worst); } while (0)
static uint8_t px[WIRE_STRIDE * WIRE_H];
static paper sheet(int h) { return (paper){px, WIRE_W, h, WIRE_STRIDE, {0, 0, WIRE_W, h}}; }
static void rows_paint(ink_app *a, int from, int to) { paper p = sheet(to - from); kit_ground(&p, p.clip, from), notes_strip(a, &p, from, to); }
int main(void) {
    static ink_app a; static notes n;
    char dir[] = "/tmp/notes-XXXXXX", path[200], own[200], line[64];
    if (!mkdtemp(dir)) return 1;
    snprintf(own, sizeof own, "%s-own", dir), setenv("INK_NOTES", dir, 1), setenv("INK_TRASH", own, 1), setenv("INK_NOTES_OWN", own, 1);
    for (int i = 0; i < 500; i++) { snprintf(path, sizeof path, "%s/n%03d.txt", dir, i); FILE *f = fopen(path, "w"); fprintf(f, "Note number %d\nand its first line of words\n", i); for (int k = 0; i == 499 && k < 400; k++) fprintf(f, "Row %d with some words that go nearly to the end of the line\n", k); fclose(f); }
    kit_open(from_env("INK_FONTS", "/usr/share/fonts/inkwell"));
    if (!notes_start(&n, &a)) return 1;
    a.me = &n, a.sock = a.strip_from = -1, a.on = &notes_calls;
    TIME("start: a list of 500 notes read (files in memory)", 1, show(&a, "", WIRE_NEW));
    TIME("the list read again", 5, list_show(&n, 0));
    TIME("one screen of the list painted, first time", 1, rows_paint(&a, 0, WIRE_H - TOP));
    TIME("one screen of the list painted", 10, rows_paint(&a, 0, WIRE_H - TOP));
    paper page = sheet(WIRE_H);
    TIME("the header painted", 10, page.clip = (box){0, 0, WIRE_W, TOP}, notes_draw(&a, &page, page.clip));
    note_open(&n, "n499.txt");
    TIME("one screen of a note painted, first time", 1, rows_paint(&a, 0, WIRE_H - TOP));
    TIME("one screen of a note painted", 10, rows_paint(&a, 0, WIRE_H - TOP));
    text_place(&n.body, 3000), keys_set(&n, 1), page_new(&n, in_view(&n));
    TIME("a typed letter: text, rows, keyboard, its row painted", 300, snprintf(line, sizeof line, "%c", i % 6 ? 'a' + i % 26 : ' '); typed(&a, TYPED_TEXT, 1, 0, 0, line); box c = cursor_box(&n); rows_paint(&a, c.y - 4, c.y + 50));
    TIME("Enter: all rows below painted", 20, typed(&a, TYPED_ENTER, 0, 0, 0, ""); box c = cursor_box(&n); rows_paint(&a, c.y - 58, a.place + WIRE_KEYS_TOP - TOP > c.y ? a.place + WIRE_KEYS_TOP - TOP : c.y + 50));
    TIME("the signs for undo and redo", 20, page.clip = signs_box(), kit_ground(&page, page.clip, 0), notes_draw(&a, &page, page.clip));
    held(&a, 300, 400, a.place + 200), text_lift(n.on), menu_open(&n, a.place + 200);
    TIME("the menu beside marked words", 20, box b = menu_all(&n); rows_paint(&a, b.y, b.y + b.h));
    n.menu_n = 0, text_unmark(n.on);
    TIME("a note of 24 KB saved (in memory, not on the flash)", 10, text_put(&n.body, 0, "x", 1), changed(&n), save(&n));
    TIME("500 notes to the trash (in memory)", 1, list_show(&n, 0); for (int k = 0; k < n.many; k++) n.gone[k] = n.item[k].file; if (trash_put(n.trash, n.dir, n.gone, n.many) != 500) puts("not all"));
    snprintf(path, sizeof path, "rm -rf %s %s", dir, own);
    return system(path);
}
