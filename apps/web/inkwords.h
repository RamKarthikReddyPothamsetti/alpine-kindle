/* inkwords.h: what Web, an app of Inkwell's, takes from InkOS for Copy and Paste: the row of tools beside marked words (ink/kit), and the one clipboard of all apps, a file in memory
 * (ink/core/share.h). Compiled apart from web.c, as inkkeys.c is. Places are dots of the page as it is drawn, x, y, w, h. */
#ifndef INKWORDS_H
#define INKWORDS_H
enum { INKWORDS_TOOLS = 3, INKWORDS_MOST = 60000 }; /* bytes: a longer text is not taken along */
/* The row for this thing, between the rows top and h - 1. where: the x it points at, 0: the middle. all: everything it draws on. */
void inkwords_row(int w, int h, int top, const int thing[4], int where, const char *const *tool, int n, int all[4]);
void inkwords_draw(unsigned char *px, int pitch);         /* onto the page's dots, which lie there already; in the display's four greys */
int  inkwords_hit(int x, int y, int dark[4]);             /* which tool, or -1; dark: what turns dark under his finger */
/* What he copied last, in any app or on his computer. Yours to free; 0: there is nothing. line: 1: for one line, a new line becomes a space. */
char *inkwords_read(int line);
int  inkwords_keep(const char *title, const char *address, const char *text); /* he copies this. 0: InkOS is not there */
#endif
