#ifndef INK_WORLD_H
#define INK_WORLD_H
#include "panel.h"
panel_world world_of_kindle(void);
void world_line(const char *path, char *out, int n); /* the first line of a small file, "" if it cannot be read */
#endif
