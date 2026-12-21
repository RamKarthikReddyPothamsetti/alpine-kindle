/* Made by design/inkos/round2/src/house-kit.js: do not edit. The rooms of the house: where a tap means which app (a room with its name under it). */
static const struct { short x, y, w, h; const char *name; } house_rooms[] = {
    {56, 550, 480, 250, "Web"},
    {536, 550, 480, 250, "Sonnet"},
    {56, 800, 320, 250, "Books"},
    {376, 800, 320, 250, "Notes"},
    {696, 800, 320, 250, "Terminal"},
    {56, 1050, 480, 250, "Files"},
    {536, 1050, 480, 250, "Settings"},
    {700, 1300, 372, 148, "more"}};
enum { HOUSE_DATE_Y = 537, HOUSE_DATE_TOP = 505, HOUSE_DATE_ROWS = 46 };
