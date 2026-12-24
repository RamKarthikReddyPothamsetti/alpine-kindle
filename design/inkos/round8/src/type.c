/* Normal letters for the drafts, for a Mac without Inkwell's fonts: the same lines as ../../round2/src/type.c, "font|size|x|y|align(l,c,r)|text" in, 1072 x 1448 bytes out (1 = black).
   clang -O2 type.c -framework CoreText -framework CoreGraphics -framework CoreFoundation -o ../work/type */
#include <CoreText/CoreText.h>
#include <stdio.h>
#include <string.h>
enum { W = 1072, H = 1448 };
static unsigned char page[W * H];
int main(void) {
    CGColorSpaceRef grey = CGColorSpaceCreateDeviceGray();
    CGContextRef c = CGBitmapContextCreate(page, W, H, 8, W, grey, kCGImageAlphaNone);
    CGContextSetGrayFillColor(c, 1, 1);
    char l[2048];
    while (fgets(l, sizeof l, stdin)) {
        l[strcspn(l, "\n")] = 0;
        char *p = l, *a[6];
        for (int i = 0; i < 6; i++) a[i] = i < 5 ? strsep(&p, "|") : p;
        CFStringRef name = CFStringCreateWithCString(0, a[0], kCFStringEncodingUTF8), text = CFStringCreateWithCString(0, a[5], kCFStringEncodingUTF8);
        CTFontRef f = CTFontCreateWithName(name, atof(a[1]), 0);
        const void *k[] = { kCTFontAttributeName, kCTForegroundColorFromContextAttributeName }, *v[] = { f, kCFBooleanTrue };
        CFDictionaryRef d = CFDictionaryCreate(0, k, v, 2, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
        CFAttributedStringRef s = CFAttributedStringCreate(0, text, d);
        CTLineRef line = CTLineCreateWithAttributedString(s);
        double x = atof(a[2]), w = CTLineGetTypographicBounds(line, 0, 0, 0);
        if (*a[4] == 'r') x -= w;
        if (*a[4] == 'c') x -= w / 2;
        CGContextSetTextPosition(c, x, H - atof(a[3]));
        CTLineDraw(line, c);
        CFRelease(line); CFRelease(s); CFRelease(d); CFRelease(f); CFRelease(name); CFRelease(text);
    }
    for (int i = 0; i < W * H; i++) page[i] = page[i] > 110;
    fwrite(page, 1, sizeof page, stdout);
    return 0;
}
