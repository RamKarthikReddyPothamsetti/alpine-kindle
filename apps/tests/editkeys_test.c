/* Tests for apps/editkeys.h (the Mac's editing keys, apps/SPEC-mackeys.md 3.3). Self-written. Last line: "N checks, M failed". */
#include "../realkeys.h"
#include "../editkeys.h"
static int checks, failed;
static void check(int c, const char *what) { checks++; if (!c) { failed++; printf("FAIL: %s\n", what); } }
static ek_op op_of(const char *line) {
    rk_event ev;
    if (!rk_parse_line(line, (int)strlen(line), &ev)) return (ek_op)-1;
    return ek_map(&ev);
}
/* Keys of the Mac as lines, and the operation each must be. */
static void keys(void) {
    static const struct { const char *line; ek_op op; } t[] = {
        {"k back -", EK_BACK}, {"k back a", EK_DEL_WORD_BACK}, {"k back m", EK_DEL_LINE_BACK}, {"k back s", EK_BACK}, {"k back as", EK_DEL_WORD_BACK},
        {"k del -", EK_FDEL}, {"k del a", EK_DEL_WORD_FWD}, {"k del m", EK_DEL_LINE_FWD},
        {"k left -", EK_LEFT}, {"k left a", EK_WORD_LEFT}, {"k left m", EK_LINE_HOME}, {"k left s", EK_LEFT}, {"k left as", EK_WORD_LEFT},
        {"k right -", EK_RIGHT}, {"k right a", EK_WORD_RIGHT}, {"k right m", EK_LINE_END},
        {"k up -", EK_UP}, {"k up m", EK_TEXT_HOME}, {"k down -", EK_DOWN}, {"k down m", EK_TEXT_END},
        {"k home -", EK_LINE_HOME}, {"k end -", EK_LINE_END}, {"k home m", EK_TEXT_HOME}, {"k end c", EK_TEXT_END},
        {"k pgup -", EK_PGUP}, {"k pgdn -", EK_PGDN}, {"k enter -", EK_ENTER}, {"k enter s", EK_ENTER}, {"k enter m", EK_NONE},
        {"k a c", EK_LINE_HOME}, {"k e c", EK_LINE_END}, {"k b c", EK_LEFT}, {"k f c", EK_RIGHT}, {"k d c", EK_FDEL}, {"k h c", EK_BACK},
        {"k w c", EK_DEL_WORD_BACK}, {"k u c", EK_DEL_LINE_BACK}, {"k k c", EK_DEL_LINE_FWD}, {"k n c", EK_DOWN}, {"k p c", EK_UP},
        {"k b a", EK_WORD_LEFT}, {"k f a", EK_WORD_RIGHT}, {"k d a", EK_DEL_WORD_FWD},
        {"k a m", EK_NONE}, {"k k m", EK_NONE}, {"k v m", EK_PASTE_ON}, {"k v cm", EK_PASTE_OFF}, {"k z m", EK_UNDO}, {"k z sm", EK_REDO}, {"k z c", EK_NONE}, {"k z -", EK_NONE}, {"k z am", EK_NONE}, {"k a -", EK_NONE}, {"k x c", EK_NONE}, {"k esc -", EK_NONE}, {"k tab -", EK_NONE}, {"k f5 -", EK_NONE},
    };
    for (unsigned i = 0; i < sizeof t / sizeof *t; i++) {
        char w[80];
        snprintf(w, sizeof w, "map %s", t[i].line);
        check(op_of(t[i].line) == t[i].op, w);
    }
    rk_event ev;
    rk_parse_line("t abc", 5, &ev);
    check(ek_map(&ev) == EK_NONE, "text is not an operation");
}
/* One edit: text and cursor (marked by |) before, the line of the key, text and cursor after. */
static void edit(const char *before, const char *line, const char *after) {
    char s[200], want[200];
    int cur = -1, n = 0;
    for (const char *p = before; *p; p++) { if (*p == '|') cur = n; else s[n++] = *p; }
    s[n] = 0;
    int len = n;
    ek_op op = op_of(line);
    ek_edit(s, &len, &cur, op);
    int k = 0;
    for (int i = 0; i <= len; i++) { if (i == cur) want[k++] = '|'; if (i < len) want[k++] = s[i]; }
    want[k] = 0;
    char w[300];
    snprintf(w, sizeof w, "%s + %s: got %s, want %s", before, line, want, after);
    check(!strcmp(want, after) && len == (int)strlen(s), w);
}
static void edits(void) {
    edit("foo bar|", "k back a", "foo |");
    edit("foo bar  |", "k back a", "foo |");         /* spaces before the word go with it */
    edit("foo bar|", "k back -", "foo ba|");
    edit("foo ba|r baz", "k back a", "foo |r baz");   /* from the middle: up to the cursor only */
    edit("don't stop|", "k back a", "don't |");       /* ' belongs to the word */
    edit("a_b c|", "k back a", "a_b |");             /* _ too */
    edit("x12 y34|", "k back a", "x12 |");
    edit("foo, bar|", "k back a", "foo, |");
    edit("foo, |", "k back a", "|");                  /* signs and spaces first, then the word */
    edit("|foo", "k back a", "|foo");
    edit("caf\xc3\xa9 \xc3\xbc" "ber|", "k back a", "caf\xc3\xa9 |"); /* é, ü are letters */
    edit("\xd0\x9f\xd1\x80\xd0\xb8 \xd0\xbc\xd0\xb8\xd1\x80|", "k back a", "\xd0\x9f\xd1\x80\xd0\xb8 |"); /* Russian */
    edit("\xe0\xa4\xb9\xe0\xa4\xbf\xe0\xa4\xa8\xe0\xa5\x8d\xe0\xa4\xa6\xe0\xa5\x80 x|", "k back a", "\xe0\xa4\xb9\xe0\xa4\xbf\xe0\xa4\xa8\xe0\xa5\x8d\xe0\xa4\xa6\xe0\xa5\x80 |"); /* Hindi */
    edit("hi \xf0\x9f\x98\x80|", "k back a", "|");    /* an emoji is a sign: signs, then the word before: all goes */
    edit("one two|", "k back m", "|");
    edit("one two|", "k u c", "|");
    edit("one |two", "k back m", "|two");
    edit("one |two", "k k c", "one |");
    edit("one |two", "k del m", "one |");
    edit("|one two", "k del a", "| two");
    edit("|  one two", "k del a", "| two");            /* spaces before the word go with it */
    edit("o|ne two", "k d a", "o| two");
    edit("o|ne two", "k del -", "o|e two");
    edit("o|ne two", "k d c", "o|e two");
    edit("one|", "k del -", "one|");
    edit("one|", "k k c", "one|");
    edit("one two|", "k w c", "one |");
    edit("one two|", "k h c", "one tw|");
    edit("one two|", "k left a", "one |two");
    edit("one two|", "k b a", "one |two");
    edit("one| two", "k right a", "one two|");
    edit("one| two", "k f a", "one two|");
    edit("|one two", "k right a", "one| two");
    edit("one two|", "k left m", "|one two");
    edit("one two|", "k a c", "|one two");
    edit("|one two", "k right m", "one two|");
    edit("|one two", "k e c", "one two|");
    edit("on|e two", "k up m", "|one two");
    edit("on|e two", "k down m", "one two|");
    edit("on|e two", "k b c", "o|ne two");
    edit("on|e two", "k f c", "one| two");
    edit("on|e two", "k up -", "|one two");   /* a single-line field: Up goes to the start */
    edit("on|e two", "k down -", "one two|");
    edit("on|e two", "k left s", "o|ne two"); /* Shift only moves */
    edit("|", "k back a", "|");
    edit("|", "k left a", "|");
    /* a text of several lines: the line keys stop at \n */
    edit("ab\ncd ef|", "k back m", "ab\n|");
    edit("ab\n|cd ef", "k back m", "ab|cd ef");        /* at a line's start: the \n goes */
    edit("ab|\ncd", "k del m", "ab|cd");               /* at a line's end: the \n goes */
    edit("ab\ncd|", "k a c", "ab\n|cd");
    edit("ab\n|cd", "k e c", "ab\ncd|");
    edit("ab\n|cd", "k back a", "|cd");                 /* the word before, over the \n */
    /* the cursor at the very end of a very long word */
    char big[200];
    memset(big, 'x', 150);
    big[150] = '|';
    big[151] = 0;
    edit(big, "k back a", "|");
}
static void term(void) {
    static const struct { const char *line; const char *bytes; } t[] = {
        {"k back a", "\x1b\x7f"}, {"k back m", "\x15"}, {"k left m", "\x01"}, {"k right m", "\x05"}, {"k left a", "\x1b" "b"}, {"k right a", "\x1b" "f"},
        {"k del a", "\x1b" "d"}, {"k del m", "\x0b"}, {"k k m", "\x0c"}, {"k k c", "\x0b"}, {"k w c", "\x17"}, {"k u c", "\x15"}, {"k a c", "\x01"}, {"k e c", "\x05"},
        {"k b c", "\x02"}, {"k f c", "\x06"}, {"k d c", "\x04"}, {"k h c", "\x08"}, {"k back -", "\x7f"}, {"k left s", "\x1b[1;2D"}, {"k v m", ""}, {"k a m", ""},
        {"k left as", "\x1b" "b"}, {"k left c", "\x1b[1;5D"},
    };
    for (unsigned i = 0; i < sizeof t / sizeof *t; i++) {
        rk_event ev;
        char b[72], w[80];
        int line_ok = rk_parse_line(t[i].line, (int)strlen(t[i].line), &ev);
        int n = line_ok ? ek_term_bytes(&ev, b, sizeof b) : -1;
        if (n == 0 && line_ok) n = rk_bytes(&ev, b, sizeof b, 0);
        snprintf(w, sizeof w, "term %s", t[i].line);
        check(n == (int)strlen(t[i].bytes) && !memcmp(b, t[i].bytes, (size_t)n), w);
    }
}
static void bounds(void) {
    char b[16] = "abc";
    int len = 3, cur = 99;
    check(ek_target(EK_LEFT, b, 3, 99) == 2, "ek_target clamps cur above len");
    check(ek_target(EK_LEFT, b, 3, -4) == 0, "ek_target clamps cur below zero");
    check(ek_edit(b, &len, &cur, EK_BACK) == 1 && len == 2 && cur == 2 && !strcmp(b, "ab"), "ek_edit clamps cur above len");
    strcpy(b, "abc"); len = 3; cur = -4;
    check(ek_edit(b, &len, &cur, EK_RIGHT) == 2 && cur == 1 && len == 3 && !strcmp(b, "abc"), "ek_edit clamps cur below zero");
}
int main(void) {
    keys();
    edits();
    bounds();
    term();
    check(ek_word_cp('a') && ek_word_cp('Z') && ek_word_cp('5') && ek_word_cp('\'') && ek_word_cp('_'), "ascii word letters");
    check(!ek_word_cp(' ') && !ek_word_cp('-') && !ek_word_cp('.') && !ek_word_cp('\n') && !ek_word_cp(0x2014) && !ek_word_cp(0x1F600), "signs are not");
    printf("%d checks, %d failed\n", checks, failed);
    return failed != 0;
}
