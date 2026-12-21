/* Driver for share.h: share_test text APP TITLE FROM TEXTFILE | file APP PATH TITLE FROM. Prints "rc N: toast". Written for test_share_h.py. */
#include "share.h"
#include <signal.h>
int main(int argc, char **argv) {
    signal(SIGXFSZ, SIG_IGN); /* a file-size limit plays the full disk */
    int rc = -1;
    if (argc == 6 && !strcmp(argv[1], "text")) {
        static char buf[300000];
        FILE *f = fopen(argv[5], "rb");
        size_t n = f ? fread(buf, 1, sizeof buf - 1, f) : 0;
        if (f) fclose(f);
        buf[n] = 0;
        rc = share_text(argv[2], argv[3], argv[4], buf);
    } else if (argc == 6) rc = share_file(argv[2], argv[3], argv[4], argv[5]);
    printf("rc %d: %s\n", rc, share_toast(rc));
    return 0;
}
