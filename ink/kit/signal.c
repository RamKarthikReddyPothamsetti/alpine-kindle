/* signal.c: how strong a Wi-Fi is. One answer for every sign and every word about it: the bar of Home, the Control Panel, the list of networks. */
#include "kit.h"

enum { FAIR_FROM = -75, STRONG_FROM = -63, HOLD_DB = 3 }; /* dBm, between a good place, a usable one and a bad one with this Kindle; a sign changes only 3 dB beyond a limit, so that it does not flip */

int kit_signal(int was, int dbm) {
    int n = 1 + (dbm >= FAIR_FROM) + (dbm >= STRONG_FROM);
    if (was && n > was && dbm < (was == 1 ? FAIR_FROM : STRONG_FROM) + HOLD_DB) return was;
    if (was && n < was && dbm >= (was == 3 ? STRONG_FROM : FAIR_FROM) - HOLD_DB) return was;
    return n;
}
