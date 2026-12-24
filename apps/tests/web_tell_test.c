/* tell() of web.c with the real link.h, compiled alone: no stand-in, no port. Reload sends the page's own address, and that can be nearly as long as a line may be.
 * Cut off, it has no end, and runs into the line after it. From apps/:
 *   sed -n '/ static void tell(const char \*fmt, \.\.\.) {$/,/^}/p' web/web.c > /tmp/claude/tell.inc
 *   cc -std=gnu11 -Wall -Wextra -Wno-unused-function -fsanitize=address,undefined -I. -I/tmp/claude -o /tmp/claude/web_tell_test tests/web_tell_test.c && /tmp/claude/web_tell_test */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "web/link.h"
static char typed[1024];
static int swiped;
static double asked;
static double now_ms(void) { return 1; }
#include "tell.inc"

int main(void) {
    int two[2];
    static char url[LINK_LINE - 4], got[3 * LINK_LINE];
    if (pipe(two)) return 2;
    link_fd = two[1], link_st = LINK_ON;
    memset(url, 'a', sizeof url - 1); /* `url TEXT` with its end is a whole line of 4096 */
    tell("go %s\n", url), tell("touch 5 5\n");
    int n = read(two[0], got, sizeof got - 1);
    char *end = n > 0 ? memchr(got, '\n', n) : 0;
    int good = end && end - got == 3 + (int)sizeof url - 1 && !strcmp(end + 1, "touch 5 5\n") && !link_broken && !swiped && asked && !typed[0];
    puts(good ? "all ok" : "FAILED a long address runs into the next line");
    return !good;
}
