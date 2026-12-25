#ifndef INK_WORLD_H
#define INK_WORLD_H
#include "panel.h"
panel_world world_of_kindle(void);
int  world_wifi_on(void);
void world_wifi(int on);                             /* the switch, as in the Control Panel; it outlives a restart */
void world_line(const char *path, char *out, int n); /* the first line of a small file, "" if it cannot be read */
#endif
