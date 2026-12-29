// SPDX-License-Identifier: GPL-3.0-or-later
// For when one of Discord's own Nitro themes is on, and wyzcord's colours too. Phoenix paints such
// a theme over each part's background: a box in the theme's first colour, then for every other
// colour one of the same size, from see-through to that colour. The first becomes a box in
// wyzcord's colour for that part, the others aren't painted. The theme itself stays as it is.

#define NITRO_BOX (offsetof(struct quad, widths) - offsetof(struct quad, x))   // a box's place, size and corners
#define NITRO_WIDE 150                                                         // px: a part's box is at least this wide, except the server list's

static int nitro_on;
static struct {   // the last box, if it was painted in wyzcord's colour
    const uint8_t *window;
    uint8_t box[NITRO_BOX];
} nitro;

static uint32_t palette_own(long token);

// 1: *own is wyzcord's colour for the part this box is the background of
static int nitro_colour(const uint8_t *window, const struct quad *q, struct hsla *own) {
    static const char *const names[] = {"background-base-lowest", "background-base-lower", "background-base-low", "chat-background-default"};
    static long tokens[4];
    static int known;
    float size[2];
    memcpy(size, window + WINDOW_SIZE, sizeof size);
    struct quad any = *q;
    any.kind = 1;   // the server list's box, too, is known by its place
    int kind = parts_here(window, &any, (1 << PART_TOKENS) - 1), tall = q->h > size[1] / 2, bar = 0;
    if (kind < 0 || !(q->w > (kind == REGION_RAIL ? 40 : NITRO_WIDE))) return 0;   // a small picture of a theme in Settings, for one
    // A black box can also be a call's or a picture's. The server list has a box only with a Nitro
    // theme on: is that one black?
    static int black;
    int dark = !(q->solid.l > 0);
    if (kind == REGION_RAIL && q->w < size[0]) black = dark;
    if (dark && !black) return 0;
    if (kind == REGION_SIDEBAR && !tall) return 0;
    if ((kind == REGION_MAIN || kind == REGION_MEMBERS || kind == REGION_THREAD) && !tall) {
        if (!(q->y + q->h > size[1] - PARTS_CORNER)) return 0;
        bar = 1;
    }
    if (!bar && parts[kind].set) {
        *own = parts[kind].colour;
        return 1;
    }
    for (int i = 0; !known && i < 4; i++) tokens[i] = palette_token(names[i], strlen(names[i]));
    known = 1;
    uint32_t rgba = palette_own(tokens[bar ? 3 : PART_TOKEN[kind]]);
    if ((rgba & 0xff) != 0xff) return 0;
    *own = gr_hsla(rgba >> 8);
    return 1;
}

// 0: paint q as it is, 1: paint *out in its place, -1: don't paint it
static int nitro_paint(const uint8_t *window, const struct quad *q, struct quad *out) {
    static const struct hsla none;
    const uint8_t *last = nitro.window;
    nitro.window = NULL;
    // any other box has its own colour as the border's, see-through
    if (memcmp(&q->border, &none, sizeof none) || q->widths[0] > 0) return 0;
    if (q->kind == 1) {
        if (last != window || memcmp(nitro.box, &q->x, NITRO_BOX) || q->c0.a > 0 || memcmp(&q->c0, &q->c1, offsetof(struct hsla, a))) return 0;
        nitro.window = window;
        return -1;
    }
    struct hsla own;
    if (q->kind || !(q->solid.a > 0.999f) || !nitro_colour(window, q, &own)) return 0;
    nitro.window = window;
    memcpy(nitro.box, &q->x, NITRO_BOX);
    *out = *q;
    out->solid = own;
    return 1;
}
