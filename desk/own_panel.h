/* own_panel.h: a Control Panel that an app brings instead of the shell's (shell.h, sh_own). Web brings InkOS's: apps/web/inkpanel.c.
 * All places are of a page 1072 wide, as he holds the Kindle; ms of one steady clock. */
#ifndef OWN_PANEL_H
#define OWN_PANEL_H
enum { OWN_STAYS, OWN_CLOSES, OWN_SLEEP, OWN_DARK, OWN_SHOT, OWN_CLEAN, OWN_TURN, OWN_NETWORKS, OWN_RESTART, OWN_OFF };
enum { OWN_GONE = -1, OWN_LIFTS, OWN_MOVES, OWN_LANDS }; /* what the finger did. GONE: it means nothing any more */
typedef struct {
    void   (*open)(double now, int turned, int dark, int box[4]); /* turned: 1 or 0, -1 where the page cannot turn. box: x, y, w, h of where it lies */
    int    (*finger)(double ms, int how, int x, int y);           /* this one and tick() give an OWN_...: what the shell has to do */
    int    (*tick)(double now);
    double (*next)(void);                                         /* when tick() wants to be called; 1e18: never */
    int    (*draw)(void (*under)(unsigned char *to, int x, int y, int w), unsigned char *to, int pitch, int box[4]); /* what changed goes to `to`, the page's first dot; under: what lies below it. 0: nothing changed */
} own_panel;
#endif
