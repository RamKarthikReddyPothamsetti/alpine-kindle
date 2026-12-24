# Ink: the contract all parts are built to (22 Dec 2026)

Read first: this file, then FOUNDATION.md (parts 2 to 7), then only the files your job names. Ink is the one system program of the Kindle; apps only draw.
Nothing here is installed or shown on the Kindle by a worker. The version he uses today (apps/, desk/, companion/) is FROZEN: read it, never change it.

## Rules for every worker
1. Write only in your own folder. Need something from another part: use its header below; if it is not there yet, write a small stand-in in your own `stub/`.
2. No line of Inkwell (third_party/inkwell-1.2.0, and what apps/*.patch change). Our own files (desk/panel.h, desk/pen.h, apps/hand.h, apps/suggest.h, apps/words.h, ...) may be moved over: take the measured rules and
   the reasons written beside them, drop the globals. A small repair that came from his real use (joined double taps, thumbs that land low, lost touches) must not get lost: list each one you carried over.
3. C11, compiled with `-Wall -Wextra` without a warning. All state in a struct, no globals, no malloc after opening. Compact code; a comment says why, not what. English anyone can read. No site names, no app names in shared parts.
4. Tests: `test.sh` in your folder builds with -fsanitize=address,undefined on the Mac, needs no Kindle, ends in under 60 s, prints "N checks, M failed". Test the rule, not the picture of today. Prove that your test can fail.
5. Kindle: only programs that compute and print, in /tmp, over `ssh kindle-usb`, for timing (one slow core, 1 GHz, NEON, 512 MB). Never draw, never read the fingers, never install, never stop a program of his. Compiler: see `apps/build.sh` (zig cc -target arm-linux-musleabihf -mcpu=cortex_a9 -O2 -static).
6. Private: no names, addresses, Wi-Fi names or keys in code or tests. Never open web/profile, web/claude-app, wifi.conf.
7. Nothing may open a window or take the focus on this Mac. No git commit. Delete nothing you did not make.
8. Report at the end, at most 25 lines: what works (with the last line of the test run), measured times, what you did NOT check, what you guessed, decisions he should see.

## Shapes
Screen 1072 x 1448, 300 dots an inch, rows 1088 bytes apart. A picture is one byte a dot: 0 black, 255 white. `typedef struct { int x, y, w, h; } box;` lives in ink/box.h. Times are double milliseconds of a steady clock.

## glass/ : the only part that knows the display
Modes by what is on it (his eyes, FOUNDATION.md part 7): resting text = DU4 (mode 7, greys 00 55 AA FF only); resting pictures = GL16 (mode 5, full); moving = our own pulses (mode 8, tools/wave/own.py) or A2 (mode 4) when ours are not loaded; full flash = GC16, seldom.
```c
enum look { LOOK_TEXT, LOOK_PICTURE, LOOK_FILM, LOOK_PRESS };
typedef struct { void *me; void (*row)(void *me, int x, int y, int w, const uint8_t *codes); unsigned (*send)(void *me, box b, int mode, int full, int told_degrees); void (*taken)(void *me, unsigned marker); double (*now)(void *me); } glass_out;
int    glass_open(glass *, const glass_out *, int own_pulses);     /* own_pulses: 0, or how many (10 to 17) */
void   glass_show(glass *, const uint8_t *page, int stride, box changed, enum look, int moving);
void   glass_show_parts(glass *, const uint8_t *page, int stride, const glass_part *, int n, int moving);   /* a page with different looks: one refresh */
double glass_next(const glass *);   /* when it wants glass_turn(), 1e18 = never */
void   glass_turn(glass *);         /* settles what rested, cleans what is due */
void   glass_flash(glass *);  void glass_warm(glass *, int degrees);  void glass_dark(glass *, int on);
```
## touch/ : fingers to gestures (the list in FOUNDATION.md 6b)
```c
typedef struct { double ms; int slot, down, x, y; } touch_raw;       /* one change of one finger; down 0 = lifted */
typedef struct { int what; double ms; int x0, y0, x, y; float vx, vy, scale; } gesture; /* where it began, where it is, how fast (dots per ms) */
void touch_open(touch *, const touch_rules *);  int touch_feed(touch *, touch_raw, gesture out[8]);  int touch_time(touch *, double now, gesture out[8]);  double touch_next(const touch *);
```
what: DOWN TAP DOUBLE HOLD DRAG_BEGIN DRAG DRAG_END BACK FORWARD HOME SWITCHER APP_BEFORE APP_AFTER PANEL GLANCE TOP SEND SHOT CLEAN PINCH_BEGIN PINCH PINCH_END CANCEL. Those that follow the finger have a BEGIN, a stream and an END or CANCEL.
## keys/ : the one keyboard
```c
enum { KEYS_PROSE, KEYS_TERMINAL, KEYS_ADDRESS, KEYS_PASSWORD };
typedef struct { int what; int n, dx, dy; char text[96]; } key_out;  /* K_TEXT put in; K_DELETE n letters; K_REPLACE n letters by text; K_ENTER; K_MOVE dx dy; K_KEY (Esc, Tab, Ctrl+x); K_CLOSE */
int  keys_open(keys *, const char *word_dir);  void keys_show(keys *, int kind, const char *before, const char *after); /* the text around the cursor, given again after every change */
int  keys_touch(keys *, touch_raw, key_out out[8]);  int keys_time(keys *, double now, key_out out[8]);  double keys_next(const keys *);
int  keys_top(const keys *);  box keys_draw(keys *, paper *);       /* returns what changed */
```
## kit/ : drawing for Ink and for apps
```c
typedef struct { uint8_t *px; int w, h, stride; box clip; } paper;
int  kit_open(const char *font_dir);  void kit_fill(paper *, box, uint8_t grey);
int  kit_text(paper *, int font, int px, int x, int top, const char *utf8, uint8_t ink);  int kit_width(int font, int px, const char *utf8);   /* returns where the text ends */
void kit_hand(paper *, const char *utf8, float x, float baseline, float size, int align);  float kit_hand_width(const char *utf8, float size);  /* letters written by hand */
void kit_stroke(paper *, const float *xy, int points, float width, unsigned seed);
```
kit has the one exception to "no globals": its fonts and glyph store.
## text/ : a text somebody edits or selects in (cursor, selection, undo, lines, clipboard format). Used by apps and by Ink's typing lines.
## core/ : Ink itself (apps, shared pages, sheets, open apps, scrolling, old mode, sleep) and app/ : the small library an app is linked with. Its protocol is written down in app/PROTOCOL.md by its worker.
## line/ : the one connection to the helper, on the Kindle in C, on the other side in Python 3 without anything that only a Mac has.
