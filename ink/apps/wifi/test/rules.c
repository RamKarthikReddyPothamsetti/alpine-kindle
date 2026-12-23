/* The rules of Wi-Fi without Ink: names, lists, hash, the files. Ends with "N checks, M failed". */
#include "../rules.h"
#include "../store.h"
#include "../campus.h"
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>

static int checks, failed;
#define CHECK(c, what) do { checks++; if (!(c)) { failed++; printf("FAILED: %s\n", what); } } while (0)

static char *slurp(const char *path, char *out, size_t room) { FILE *f = fopen(path, "r"); size_t n = f ? fread(out, 1, room - 1, f) : 0; if (f) fclose(f); out[n] = 0; return f ? out : 0; }

static void names(void) {
    ssid s, t;
    char e[140], show[100];
    CHECK(ssid_parse("Home", &s) == 4 && !memcmp(s.b, "Home", 4), "a plain name");
    CHECK(ssid_parse("a\\\"b\\\\c", &s) == 5 && !memcmp(s.b, "a\"b\\c", 5), "quote and backslash");
    CHECK(ssid_parse("W\\xc3\\xbct", &s) == 4 && s.b[1] == 0xc3 && s.b[2] == 0xbc, "an umlaut as two bytes");
    CHECK(ssid_parse("", &s) == 0 && ssid_parse("\\x00\\x00\\x00", &s) == 0, "empty and all zero: hidden");
    CHECK(ssid_parse("a\\x0", &s) < 0 && ssid_parse("a\\q", &s) < 0 && ssid_parse("a\\", &s) < 0, "broken escapes");
    CHECK(ssid_parse("123456789012345678901234567890123", &s) < 0 && ssid_parse("12345678901234567890123456789012", &s) == 32, "32 bytes at most");
    const unsigned char odd[] = {'a', '"', '\\', 27, '\n', 0xc3, 0xa4, 1, 0};
    memcpy(s.b, odd, 8), s.n = 8;
    ssid_escape(&s, e);
    CHECK(ssid_parse(e, &t) == 8 && ssid_same(&s, &t), "what is escaped is read back as the same bytes");
    ssid_hex(&s, e);
    CHECK(!strcmp(e, "6122" "5c1b0ac3a401") || !strcmp(e, "61225c1b0ac3a401"), "hex of the bytes");
    memcpy(s.b, "a\xff" "b\x01" "c", 5), s.n = 5, ssid_show(&s, show);
    CHECK(!strcmp(show, "a?b?c"), "broken letters and control characters are shown as ?");
    memcpy(s.b, "W\xc3\xbct", 4), s.n = 4, ssid_show(&s, show);
    CHECK(!strcmp(show, "W\xc3\xbct"), "good UTF-8 is shown as it is");
    ssid_parse("a", &s), ssid_parse("ab", &t);
    CHECK(!ssid_same(&s, &t), "different names differ");
}
static void lists(void) {
    seen n[8];
    known k[8];
    const char *scan = "bssid / frequency / signal level / flags / ssid\n"
        "02:00:00:00:00:01\t2412\t-70\t[WPA2-PSK-CCMP][ESS]\tAlpha\n"
        "02:00:00:00:00:02\t2437\t-40\t[ESS]\tBeta\n"
        "02:00:00:00:00:03\t2462\t-55\t[WPA2-PSK-CCMP][ESS]\tAlpha\n"
        "02:00:00:00:00:04\t2462\t-60\t[WPA2-EAP-CCMP][ESS]\tGamma\n"
        "02:00:00:00:00:05\t2462\t-61\t[WPA2-PSK-CCMP][WPA2-EAP-CCMP][ESS]\tDelta\n"
        "02:00:00:00:00:06\t2462\t-62\t[WPA2-PSK-CCMP][ESS]\t\n"
        "02:00:00:00:00:07\t2462\t-30\t[WPA2-PSK-CCMP][ESS]\t\\x00\\x00\n"
        "02:00:00:00:00:08\t2462\t-20\t[WPA2-PSK-CCMP][ESS]\tCut of";
    int c = seen_parse(scan, n, 8);
    CHECK(c == 4, "each network once, hidden ones and a cut last line left out");
    CHECK(n[0].name.b[0] == 'B' && !n[0].secure && n[1].name.b[0] == 'A' && n[1].level == -55 && n[2].name.b[0] == 'G', "strongest first, the stronger signal of one network counts");
    CHECK(n[2].eap && n[3].secure && !n[3].eap, "a login network is told from a password network; one that takes both is joined with the password");
    CHECK(seen_parse(scan, n, 2) == 2, "no more than there is room for");
    const char *list = "network id / ssid / bssid / flags\n0\tHome\tany\t[CURRENT]\n1\tW\\xc3\\xbct\tany\t[DISABLED]\n2\tOther\tany\t[TEMP-DISABLED]\n3\t\tany\t\n";
    c = known_parse(list, k, 8);
    CHECK(c == 4 && k[0].current && k[1].off && k[2].temp && k[1].name.b[1] == 0xc3, "saved networks with their marks");
    CHECK(known_parse("FAIL\n", k, 8) < 0 && known_parse("network id / ssid / bssid / flags\n0\ta\tany\t\n0\tb\tany\t\n", k, 8) < 0, "not a list, and an id twice, are refused");
    CHECK(known_parse("network id / ssid / bssid / flags\n-1\ta\tany\t\n", k, 8) < 0 && known_parse("network id / ssid / bssid / flags\nx\ta\tany\t\n", k, 8) < 0, "ids are plain numbers");
    link_status st;
    CHECK(status_parse("bssid=02:00:00:00:00:01\nssid=Home\nid=0\nwpa_state=COMPLETED\nip_address=10.0.0.7\n", &st) && !strcmp(st.state, "COMPLETED") && st.id == 0 && st.name.n == 4 && !strcmp(st.ip, "10.0.0.7"), "status of a joined network");
    CHECK(status_parse("wpa_state=SCANNING\n", &st) && st.id == -1 && !st.name.n && !st.ip[0], "status of none");
    CHECK(!status_parse("", &st), "no answer is no status");
    CHECK(status_parse("bssid=aa\nwpa_state=COMPLETED\n", &st) && !st.name.n, "ssid is not found in bssid");
    char v[20];
    CHECK(!value_of("xssid=1\n", "ssid", v, sizeof v) && value_of("a=1\nssid=zz\n", "ssid", v, sizeof v) && !strcmp(v, "zz"), "a key is found only at the start of a line");
    CHECK(strength(-50) == STRONG && strength(-65) == FAIR && strength(-80) == WEAK && strength(-90) == TOO_WEAK && !strcmp(strength_words(-90), "Weak"), "signal words");
}
static void passwords(void) {
    char hex[33];
    CHECK(password_check("1234567") == PASSWORD_SHORT && password_check("12345678") == PASSWORD_OK, "8 bytes at least");
    CHECK(password_check("123456789012345678901234567890123456789012345678901234567890123") == PASSWORD_OK && password_check("123456789012345678901234567890123456789012345678901234567890123z") == PASSWORD_LONG, "63 at most");
    CHECK(password_check("abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789") == PASSWORD_OK, "64 hex digits are a key");
    CHECK(password_check("p\xc3\xa4ssw\xc3\xb6rd") == PASSWORD_OK && password_check("pass\nword") == PASSWORD_BAD, "umlauts are bytes; a line break is refused");
    CHECK(nt_hash("password", hex) && !strcmp(hex, "8846f7eaee8fb117ad06bdd830b7586c"), "the NT hash of a known password");
    CHECK(nt_hash("", hex) && !strcmp(hex, "31d6cfe0d16ae931b73c59d7e0c089c0"), "and of an empty one");
    CHECK(nt_hash("p\xc3\xa4ss", hex) && !nt_hash("\xff\xfe", hex) && !nt_hash("\xc3", hex), "UTF-8 only");
    char big[300];
    memset(big, 'a', 299), big[299] = 0;
    CHECK(!nt_hash(big, hex), "too long is refused");
    char w[8] = "secret";
    wipe(w, sizeof w);
    CHECK(!w[0] && !w[5], "wipe");
}
static void files(const char *dir) {
    char path[300], tmp[300], text[300];
    snprintf(path, sizeof path, "%s/file", dir), snprintf(tmp, sizeof tmp, "%s/file.tmp", dir);
    CHECK(store_write(path, "one\n", 4, 0600) && !strcmp(slurp(path, text, sizeof text), "one\n"), "a file is written");
    struct stat sb;
    CHECK(!stat(path, &sb) && (sb.st_mode & 0777) == 0600 && access(tmp, F_OK), "private, and nothing left beside it");
    mkdir(tmp, 0700); /* the new file cannot be made: a cut in the middle */
    CHECK(!store_write(path, "two\n", 4, 0600) && !strcmp(slurp(path, text, sizeof text), "one\n"), "when the new file cannot be made, the old one stays");
    rmdir(tmp);
    FILE *f = fopen(tmp, "w"); fputs("half of a wri", f); fclose(f); /* what a power cut leaves */
    CHECK(!strcmp(slurp(path, text, sizeof text), "one\n") && store_write(path, "three\n", 6, 0600) && !strcmp(slurp(path, text, sizeof text), "three\n") && access(tmp, F_OK), "a half written file beside it does no harm, and is replaced");
    char nowhere[300];
    snprintf(nowhere, sizeof nowhere, "%s/no/such/file", dir);
    CHECK(!store_write(nowhere, "x", 1, 0600), "no folder, no file");
}
static void campus(const char *dir) {
    campus_conf c, d;
    campus_paths p = {0};
    char text[4608];
    snprintf(p.settings, sizeof p.settings, "%s/campus.conf", dir);
    campus_load(&c, &p);
    CHECK(!c.bad && !c.on && !strcmp(c.host, CAMPUS_NO_HOST), "no file: the defaults");
    snprintf(c.user, sizeof c.user, "st\"ud\\ent \xc3\xbc\t"), snprintf(c.pass, sizeof c.pass, "p\xc3\xa4ss'\"\\"), snprintf(c.ssid, sizeof c.ssid, "Home\\x20net"), snprintf(c.host, sizeof c.host, "login.example"), c.on = 1;
    CHECK(campus_save(&c, &p), "saved");
    struct stat sb;
    CHECK(!stat(p.settings, &sb) && (sb.st_mode & 0777) == 0600, "private");
    campus_load(&d, &p);
    CHECK(!d.bad && d.on && !strcmp(d.user, c.user) && !strcmp(d.pass, c.pass) && !strcmp(d.ssid, c.ssid) && !strcmp(d.host, c.host), "read back exactly: quote marks, backslashes, an umlaut, a tab");
    CHECK(campus_format(&c, text, sizeof text) > 0 && strstr(text, "\"on\": true") && strstr(text, "\"password\": \""), "the keys are those of today's file");
    CHECK(campus_parse(&d, "{\"on\": true, \"future\": [1], \"x\": 1.5e3}") == 0 && campus_parse(&d, "{\"on\": true, \"x\": 1.5e3, \"y\": null, \"ssid\": \"a\\u00e4\\ud83d\\ude00\"}") == 1 && d.on, "keys we do not know are skipped; unicode escapes are read");
    CHECK(!campus_parse(&d, "{\"on\": true,}") && !campus_parse(&d, "{\"on\": true") && !campus_parse(&d, "[]") && !campus_parse(&d, "{\"ssid\": \"\\ud800\"}") && !campus_parse(&d, "{\"on\": true} x"), "broken files are refused");
    FILE *f = fopen(p.settings, "w"); fputs("{broken", f); fclose(f);
    campus_load(&d, &p);
    CHECK(d.bad && !d.on, "a broken file is the default, and noticed");
    d.on = 1;
    CHECK(campus_save(&d, &p), "saving then works");
    char bad[300];
    snprintf(bad, sizeof bad, "%s/campus.conf.bad", dir);
    CHECK(slurp(bad, text, sizeof text) && !strcmp(text, "{broken"), "and keeps the broken file");
    CHECK(!campus_badcert("badcert abc") && campus_badcert("badcert 0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef") && !campus_badcert("badcert 0123456789ABCDEF0123456789abcdef0123456789abcdef0123456789abcdef"), "a certificate is 64 lower-case digits");
    CHECK(campus_why_not(&c) == 0 && campus_why_not(&(campus_conf){0}) != 0, "what is missing before it can be switched on");
    const char *words[] = {"off", "away", "online", "trying", "refused 2", "stopped", "unclear", "unsafe", "noanswer", "badcert x", "in 1800000000"};
    char said[100];
    for (size_t i = 0; i < sizeof words / sizeof *words; i++) {
        snprintf(said, sizeof said, "%s", campus_words(&c, &p, words[i], time(0), text, sizeof text));
        CHECK(said[0] && strcmp(said, "Unknown state."), words[i]);
    }
    CHECK(strstr(campus_words(&c, &p, "unsafe", time(0), text, sizeof text), "Nothing was sent"), "an unsafe login page says that nothing was sent");
    /* a datagram reaches the service's socket when the settings are saved, and a start while it runs */
    snprintf(p.state, sizeof p.state, "%s/state", dir);
    char sock_path[300];
    snprintf(sock_path, sizeof sock_path, "%s.wake", p.state);
    int fd = socket(AF_UNIX, SOCK_DGRAM, 0);
    struct sockaddr_un at = {.sun_family = AF_UNIX};
    snprintf(at.sun_path, sizeof at.sun_path, "%s", sock_path);
    CHECK(fd >= 0 && bind(fd, (struct sockaddr *)&at, sizeof at) == 0, "a socket like the service's");
    char byte;
    CHECK(campus_save(&c, &p) && recv(fd, &byte, 1, MSG_DONTWAIT) == 1, "saving the settings wakes the service");
    CHECK(recv(fd, &byte, 1, MSG_DONTWAIT) < 0, "and only once");
    char lock[300];
    snprintf(lock, sizeof lock, "%s.lock", p.state);
    int held = open(lock, O_RDWR | O_CREAT, 0600);
    CHECK(held >= 0 && flock(held, LOCK_EX | LOCK_NB) == 0, "a service that holds its lock");
    campus_start(&p);
    CHECK(recv(fd, &byte, 1, MSG_DONTWAIT) == 1, "a start while it runs wakes it, and starts no second");
    close(held), close(fd), unlink(sock_path);
    CHECK(campus_save(&c, &p), "and with nobody listening, saving still works");
}
int main(void) {
    char dir[] = "/tmp/wifirulesXXXXXX";
    if (!mkdtemp(dir)) return 1;
    names(), lists(), passwords(), files(dir), campus(dir);
    char cmd[200];
    snprintf(cmd, sizeof cmd, "rm -rf %s", dir);
    if (system(cmd)) failed++;
    printf("%d checks, %d failed\n", checks, failed);
    return failed != 0;
}
