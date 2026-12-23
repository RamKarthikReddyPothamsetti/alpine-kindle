/* dhcp_pretend.c: for the tests on the Mac: writes down what would have been asked. */
#include "wpa.h"
#include <stdio.h>
#include <stdlib.h>

void dhcp_again(int other) {
    const char *path = getenv("INK_WIFI_DHCP");
    FILE *f = path ? fopen(path, "a") : 0;
    if (f) fputs(other ? "other\n" : "same\n", f), fclose(f);
}
