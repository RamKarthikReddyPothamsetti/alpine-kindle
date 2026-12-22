/* show.c: writes pages as pictures, to be looked at.   show FOLDER_WITH_house.bin OUT.pgm HOUR MINUTE [night|more APPS.TXT] */
#include "../words.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
int main(int argc, char **argv) {
    static house h;
    char bin[300];
    if (argc < 5) return 2;
    snprintf(bin, sizeof bin, "%s/house.bin", argv[1]);
    int night = argc == 6, plain = night;
    if (house_open(&h, bin)) return 1;
    house_time(&h, atoi(argv[3]), atoi(argv[4])), house_draw(&h, night ? HOUSE_NIGHT : HOUSE_RESTS), words_date(h.page, "Tuesday 22 December", night);
    if (!night) words_bar(h.page, &(bar_facts){72, 0, 3, 1});
    if (argc > 6) { more m; more_find(&m, argv[6]), more_draw(h.page, &m, 1), plain = 1; }
    house_out(&h, (box){0, 0, HOUSE_W, HOUSE_H}, !plain);
    FILE *f = fopen(argv[2], "wb");
    if (!f) return 1;
    fprintf(f, "P5 %d %d 255\n", HOUSE_W, HOUSE_H), fwrite(h.out, 1, sizeof h.out, f);
    return fclose(f) != 0;
}
