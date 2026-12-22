#include <stdint.h>
extern uint8_t *old_page;
int  old_open(const char *dir);
void old_draw(int hour, int minute, int night, const char *date);
void old_pieces(void);
void old_come(int waking);
void old_piece(int what);
int  old_step(int out[24][4]);
int  old_moves(void);
