/* inkpanel.h: InkOS's own Control Panel (ink/core/panel.c, drawn by ink/kit, its fingers read by ink/touch) for Web, an app of Inkwell's shell. There is no second
 * panel here: look, places, rules, light and Wi-Fi are InkOS's. Compiled apart from web.c, as inkkeys.h. */
#ifndef INKPANEL_H
#define INKPANEL_H
#include "../../desk/own_panel.h"
extern const own_panel inkpanel;
#ifndef __linux__ /* on the Mac there is no Kindle to ask: the tests' stand-in tells and takes. n: battery, charging, Wi-Fi on, dbm, computer */
void inkpanel_pretend(void (*facts)(char *time, char *date, char *net, int n[5]), int (*light)(int level), void (*wifi)(int on));
#endif
#endif
