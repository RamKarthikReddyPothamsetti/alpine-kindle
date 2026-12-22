/* old.c: today's house (desk/house.h, untouched) beside ours in one test program. */
#pragma STDC FP_CONTRACT OFF
#include <stdio.h>
#include <stdlib.h>
#include "../../../../desk/house.h"
#include "old.h"
uint8_t *old_page = house_page;
int  old_open(const char *dir) { return house_load(dir); }
void old_draw(int hour, int minute, int night, const char *date) { house_time(hour, minute), house_draw(night, date); }
void old_pieces(void) { house_box b[HOUSE_MOST]; int n = 0; house_clock(0, -1, -1, HP_PILE_BOTH, b, &n); }
void old_come(int waking) { house_home(waking); }
void old_piece(int what) { house_begin(), house_plan(what, 0); }
int  old_step(int out[24][4]) { house_box b[HOUSE_MOST]; int n = house_step(b); for (int i = 0; i < n; i++) out[i][0] = b[i].x, out[i][1] = b[i].y, out[i][2] = b[i].w, out[i][3] = b[i].h; return n; }
int  old_moves(void) { return house_moves(); }
