/* panel.h: the Control Panel, a sheet for ink.c. What it switches lies outside: kindle.c gives the real things, sim.c pretends. */
#ifndef INK_PANEL_H
#define INK_PANEL_H
#include "ask.h"
typedef struct { char time[16], date[24], net[36]; int battery, charging, wifi_on, dbm, computer; } panel_facts; /* net "": no link. dbm: the Wi-Fi signal, 0: not known. computer: the helper computer is linked, by any way */
typedef struct {
    void *me;
    void (*facts)(void *me, panel_facts *);
    int  (*light)(void *me, int level);                  /* 0 to 10; -1: only tell. Gives the level it has */
    void (*wifi)(void *me, int on);
    int  no_power;                                       /* 1: sleep, restart and shut down belong to somebody else (a trial) */
} panel_world;
typedef struct { panel_world w; panel_facts f; kit_panel shown; ask ask; int holds, turn, level; double again; } panel; /* ask: Restart or Shut down waits for "Yes"; holds: a finger has the light; level: how strong the Wi-Fi is, 1 to 3, 0 none */
sheet panel_sheet(panel *);                              /* set `w` first */
#endif
