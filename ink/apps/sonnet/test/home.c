/* A Home for the tests of Sonnet: a tap above the middle opens Sonnet, one below it opens Notes. */
#include "app.h"
static void draw(ink_app *a, paper *p, box part) { (void)a, (void)part; kit_hand(p, "Home", 56, 200, 80, KIT_LEFT); }
static void tapped(ink_app *a, int x, int y, int r) { (void)x, (void)r; ink_open_app(a, y < WIRE_H / 2 ? "sonnet" : "notes"); }
int main(void) { static ink_app a; return ink_run(&a, &(ink_calls){.draw = draw, .tapped = tapped}, 0); }
