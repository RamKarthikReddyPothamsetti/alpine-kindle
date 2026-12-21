/* The Mac's editing keys for every place where text is typed with the Mac's keyboard (apps/SPEC-mackeys.md 3.3): Option+Backspace, Cmd+Backspace,
 * Option+Left, Ctrl+K and the rest, as in a Mac field or a shell. Plain C11, after realkeys.h (rk_event). No selection (our editors have none): Shift is ignored.
 *   ek_map(ev)        a key line of the Mac -> one of the EK_ operations, or EK_NONE (the place decides: Esc, Tab, the F keys, Cmd+letters)
 *   ek_target(...)    the place in a text that the operation ends at: a move goes there, a delete takes what lies between it and the cursor
 *   ek_edit(...)      the same done on a single-line buffer (a field, the address line)
 *   ek_term_bytes()   what the Terminal's shell gets for these keys (ESC DEL, Ctrl+U, ESC b ...)
 * Words (here and everywhere): letters and digits of any language plus ' and _. Spaces and signs before the word go with it, as on the Mac. */
#ifndef EDITKEYS_H
#define EDITKEYS_H

#include <string.h>

typedef enum {
    EK_NONE = 0,
    EK_ENTER, EK_BACK, EK_FDEL,                      /* Enter; Backspace; the Del key (forward) */
    EK_LEFT, EK_RIGHT, EK_UP, EK_DOWN, EK_PGUP, EK_PGDN,
    EK_WORD_LEFT, EK_WORD_RIGHT,                     /* Option+Left, Option+Right */
    EK_LINE_HOME, EK_LINE_END,                       /* Cmd+Left, Cmd+Right, Ctrl+A, Ctrl+E, Home, End */
    EK_TEXT_HOME, EK_TEXT_END,                       /* Cmd+Up, Cmd+Down */
    EK_DEL_WORD_BACK, EK_DEL_WORD_FWD,               /* Option+Backspace, Option+Del */
    EK_DEL_LINE_BACK, EK_DEL_LINE_FWD,               /* Cmd+Backspace, Ctrl+U; Ctrl+K */
    EK_UNDO, EK_REDO,                                /* Cmd+Z, Cmd+Shift+Z (apps/undo.h) */
    EK_PASTE_ON, EK_PASTE_OFF                        /* the Mac half's marks around a paste: one step for undo */
} ek_op;

static int ek_is_delete(ek_op op) { return op == EK_BACK || op == EK_FDEL || (op >= EK_DEL_WORD_BACK && op <= EK_DEL_LINE_FWD); }

/* A key line of the Mac as an editing operation. Only RK_KEY; text is not an operation. */
static ek_op ek_map(const rk_event *ev) {
    if (!ev || ev->type != RK_KEY) return EK_NONE;
    unsigned m = ev->mods;
    int cmd = (m & RK_MOD_CMD) != 0, alt = (m & RK_MOD_ALT) != 0, ctl = (m & RK_MOD_CTRL) != 0; /* Shift only moves: ignored */
    switch (ev->key) {
    case RK_K_ENTER: return cmd || alt || ctl ? EK_NONE : EK_ENTER;
    case RK_K_BACK: return cmd ? EK_DEL_LINE_BACK : alt ? EK_DEL_WORD_BACK : EK_BACK;
    case RK_K_DEL: return cmd ? EK_DEL_LINE_FWD : alt ? EK_DEL_WORD_FWD : EK_FDEL;
    case RK_K_LEFT: return cmd ? EK_LINE_HOME : alt ? EK_WORD_LEFT : EK_LEFT;
    case RK_K_RIGHT: return cmd ? EK_LINE_END : alt ? EK_WORD_RIGHT : EK_RIGHT;
    case RK_K_UP: return cmd ? EK_TEXT_HOME : alt ? EK_LINE_HOME : EK_UP;
    case RK_K_DOWN: return cmd ? EK_TEXT_END : alt ? EK_LINE_END : EK_DOWN;
    case RK_K_HOME: return cmd || ctl ? EK_TEXT_HOME : EK_LINE_HOME;
    case RK_K_END: return cmd || ctl ? EK_TEXT_END : EK_LINE_END;
    case RK_K_PGUP: return EK_PGUP;
    case RK_K_PGDN: return EK_PGDN;
    default: break;
    }
    if (cmd && !alt && ev->key == RK_K_Z && !ctl) return m & RK_MOD_SHIFT ? EK_REDO : EK_UNDO;
    if (cmd && !alt && ev->key == RK_K_V) return ctl ? EK_PASTE_OFF : EK_PASTE_ON;
    if (cmd || ev->key < RK_K_A || ev->key > RK_K_Z) return EK_NONE;
    if (ctl && !alt) { /* the emacs keys of every Mac field and shell */
        switch (ev->key) {
        case RK_K_A: return EK_LINE_HOME;
        case RK_K_E: return EK_LINE_END;
        case RK_K_B: return EK_LEFT;
        case RK_K_F: return EK_RIGHT;
        case RK_K_D: return EK_FDEL;
        case RK_K_H: return EK_BACK;
        case RK_K_W: return EK_DEL_WORD_BACK;
        case RK_K_U: return EK_DEL_LINE_BACK;
        case RK_K_K: return EK_DEL_LINE_FWD;
        case RK_K_N: return EK_DOWN;
        case RK_K_P: return EK_UP;
        default: return EK_NONE;
        }
    }
    if (alt && !ctl) { /* a shell's word keys */
        if (ev->key == RK_K_B) return EK_WORD_LEFT;
        if (ev->key == RK_K_F) return EK_WORD_RIGHT;
        if (ev->key == RK_K_D) return EK_DEL_WORD_FWD;
    }
    return EK_NONE;
}

/* ---- the text (UTF-8) --------------------------------------------------------------------------------------------------- */

static int ek_prev(const char *s, int i) {
    if (i <= 0) return 0;
    i--;
    while (i > 0 && ((unsigned char)s[i] & 0xC0) == 0x80) i--;
    return i;
}
static int ek_next(const char *s, int len, int i) {
    if (i >= len) return len;
    i++;
    while (i < len && ((unsigned char)s[i] & 0xC0) == 0x80) i++;
    return i;
}
static unsigned ek_cp(const char *s, int len, int i) {
    unsigned char c = (unsigned char)s[i];
    int n = c < 0x80 ? 0 : c >= 0xF0 ? 3 : c >= 0xE0 ? 2 : c >= 0xC0 ? 1 : 0;
    unsigned cp = n == 0 ? c : c & (0x3Fu >> n);
    for (int k = 1; k <= n && i + k < len && ((unsigned char)s[i + k] & 0xC0) == 0x80; k++) cp = cp << 6 | ((unsigned char)s[i + k] & 0x3F);
    return cp;
}
/* A letter or digit of any language, ' or _ (also the typographic apostrophe). Signs, spaces and emoji are not. */
static int ek_word_cp(unsigned cp) {
    if (cp < 0x80) return (cp >= '0' && cp <= '9') || ((cp | 32) >= 'a' && (cp | 32) <= 'z') || cp == '\'' || cp == '_';
    if (cp < 0xC0) return cp == 0xAA || cp == 0xB5 || cp == 0xBA;
    if (cp == 0xD7 || cp == 0xF7) return 0;
    if (cp == 0x2019) return 1;
    if (cp >= 0x2000 && cp <= 0x2BFF) return 0;    /* punctuation, symbols, arrows, maths */
    if (cp >= 0x3000 && cp <= 0x303F) return 0;    /* CJK signs */
    if (cp >= 0xFE00 && cp <= 0xFE6F) return 0;
    if (cp >= 0xFF00 && cp <= 0xFF0F) return 0;
    if (cp >= 0x1F000) return 0;                   /* emoji and pictures */
    return 1;
}
static int ek_word_at(const char *s, int len, int i) { return ek_word_cp(ek_cp(s, len, i)); }

/* The start of the word before cur: signs and spaces first, then the letters. */
static int ek_word_back(const char *s, int len, int cur) {
    int i = cur;
    while (i > 0 && !ek_word_at(s, len, ek_prev(s, i))) i = ek_prev(s, i);
    while (i > 0 && ek_word_at(s, len, ek_prev(s, i))) i = ek_prev(s, i);
    return i;
}
/* The end of the word after cur: signs and spaces first, then the letters. */
static int ek_word_fwd(const char *s, int len, int cur) {
    int i = cur;
    while (i < len && !ek_word_at(s, len, i)) i = ek_next(s, len, i);
    while (i < len && ek_word_at(s, len, i)) i = ek_next(s, len, i);
    return i;
}
static int ek_line_start(const char *s, int cur) {
    while (cur > 0 && s[cur - 1] != '\n') cur--;
    return cur;
}
static int ek_line_end(const char *s, int len, int cur) {
    while (cur < len && s[cur] != '\n') cur++;
    return cur;
}

/* Where the operation ends, from the cursor `cur` in s[0..len). A move goes there, a delete takes what lies between there and cur.
 * "Line" is the line between two \n (an app with wrapped lines of its own may use its own for the line keys). When there is nothing
 * to take (the cursor stands at the line's start) a line delete takes the \n beside it, as on the Mac. -1: not a text operation. */
static int ek_target(ek_op op, const char *s, int len, int cur) {
    int t;
    if (len < 0) len = 0;
    if (cur < 0) cur = 0;
    if (cur > len) cur = len;
    switch (op) {
    case EK_LEFT: case EK_BACK: return ek_prev(s, cur);
    case EK_RIGHT: case EK_FDEL: return ek_next(s, len, cur);
    case EK_WORD_LEFT: case EK_DEL_WORD_BACK: return ek_word_back(s, len, cur);
    case EK_WORD_RIGHT: case EK_DEL_WORD_FWD: return ek_word_fwd(s, len, cur);
    case EK_LINE_HOME: return ek_line_start(s, cur);
    case EK_LINE_END: return ek_line_end(s, len, cur);
    case EK_TEXT_HOME: return 0;
    case EK_TEXT_END: return len;
    case EK_DEL_LINE_BACK: t = ek_line_start(s, cur); return t == cur ? ek_prev(s, cur) : t;
    case EK_DEL_LINE_FWD: t = ek_line_end(s, len, cur); return t == cur ? ek_next(s, len, cur) : t;
    default: return -1;
    }
}

/* Does op on a single-line buffer (s, *len, *cur; a line of text without \n is what a field holds). Up and Down go to the start and the end.
 * Returns 1 when the text changed, 2 when only the cursor moved, 0 when nothing happened. Other operations (Enter, Page) do nothing here. */
static int ek_edit(char *s, int *len, int *cur, ek_op op) {
    if (*len < 0) *len = 0;
    if (*cur < 0) *cur = 0;
    if (*cur > *len) *cur = *len;
    if (op == EK_UP || op == EK_PGUP) op = EK_TEXT_HOME;
    else if (op == EK_DOWN || op == EK_PGDN) op = EK_TEXT_END;
    int t = ek_target(op, s, *len, *cur);
    if (t < 0) return 0;
    if (!ek_is_delete(op)) {
        if (t == *cur) return 0;
        *cur = t;
        return 2;
    }
    int a = t < *cur ? t : *cur, b = t < *cur ? *cur : t;
    if (a == b) return 0;
    memmove(s + a, s + b, (size_t)(*len - b) + 1);
    *len -= b - a;
    *cur = a;
    return 1;
}

/* ---- the Terminal ------------------------------------------------------------------------------------------------------- */

/* The shell's bytes for the Mac's editing keys, as a Mac Terminal sends them: Option+Backspace ESC DEL, Cmd+Backspace Ctrl+U, Cmd+Left Ctrl+A,
 * Cmd+Right Ctrl+E, Option+Left ESC b, Option+Right ESC f, Option+Del ESC d, Cmd+Del Ctrl+K, Cmd+K Ctrl+L (clear). Returns the byte count, or 0 when
 * the key is not one of these (then rk_bytes decides). Cmd+V is the Mac half's: it sends the text. */
static int ek_term_bytes(const rk_event *ev, char *out, int n) {
    if (!ev || ev->type != RK_KEY || n < 2) return 0;
    unsigned m = ev->mods;
    int cmd = (m & RK_MOD_CMD) != 0, alt = (m & RK_MOD_ALT) != 0, ctl = (m & RK_MOD_CTRL) != 0;
    if (cmd && !alt && !ctl) {
        switch (ev->key) {
        case RK_K_BACK: out[0] = 0x15; return 1;
        case RK_K_LEFT: out[0] = 0x01; return 1;
        case RK_K_RIGHT: out[0] = 0x05; return 1;
        case RK_K_DEL: out[0] = 0x0B; return 1;
        case RK_K_K: out[0] = 0x0C; return 1;
        default: return 0;
        }
    }
    if (alt && !cmd && !ctl) {
        char c = ev->key == RK_K_LEFT ? 'b' : ev->key == RK_K_RIGHT ? 'f' : ev->key == RK_K_DEL ? 'd' : 0;
        if (c) { out[0] = 27; out[1] = c; return 2; }
    }
    return 0;
}

#endif
