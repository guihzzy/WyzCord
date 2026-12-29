// SPDX-License-Identifier: GPL-3.0-or-later
// A colour of its own for one part of the window (the "&" lines of native-palette.txt). Phoenix has
// one token for the server and the channel list, and one for the chat, the member list and
// threads. So where a box in such a colour is painted decides which one it gets.

// Most are painted by a region's own view. Three aren't, the window paints them itself and their
// place tells which they are: the box the size of the window, which shows behind the server list
// and in the bar at the top; the one behind the chat, from the channel list down to the bottom; and
// the one around your account, in the bottom corner of the channel list. Settings, posts in a forum
// and cards have the same token as that last one.

#include "../../preload/native/regions.h"
#define PARTS_VIEWS_AT NUMBER(0x2e30, 0x41c8)   // window: the views being drawn, a Vec (capacity, pointer, length)
#define PARTS_DEEP 32                           // views in each other
#define PARTS_CORNER 40                         // px from the window's bottom to your account's box, at most

static const char *const PART_NAMES[REGIONS] = {"rail", "sidebar", "header", "main", "members", "panel", "thread"};
enum {
    PART_LISTS,
    PART_CHAT,
    PART_PANEL,
    PART_TOKENS
};
static const char *const PART_TOKEN_NAMES[PART_TOKENS] = {"background-base-lowest", "background-base-lower", "background-base-low"};
static const uint8_t PART_TOKEN[REGIONS] = {PART_LISTS, PART_LISTS, PART_CHAT, PART_CHAT, PART_CHAT, PART_PANEL, PART_CHAT};

static struct {
    int set;
    struct hsla colour;
} parts[REGIONS];
static int nparts;
static struct {
    uint32_t rgb;
    float light;   // -1: see-through or not known, nothing is replaced
} parts_from[PART_TOKENS];
static float parts_lists_right;   // the channel list's right edge, as last painted

static void parts_clear(void) {
    memset(parts, 0, sizeof parts);
    nparts = 0;
}

static void parts_read(const char *name, size_t n, const char *value) {
    char *end;
    unsigned long long rgba = strtoull(value, &end, 16);
    if (end != value + 8) return;
    for (int i = 0; i < REGIONS; i++)
        if (strlen(PART_NAMES[i]) == n && !memcmp(PART_NAMES[i], name, n)) {
            nparts += !parts[i].set;
            parts[i].set = 1;
            parts[i].colour = gr_hsla((uint32_t)(rgba >> 8));
        }
}

static long palette_token(const char *name, size_t n);

// t: the theme's colours, each time Phoenix asks for them
static void parts_theme(const uint32_t *t) {
    static long places[PART_TOKENS];
    static uint32_t last[PART_TOKENS];
    static int known;
    for (int i = 0; i < PART_TOKENS; i++) {
        if (!known) places[i] = palette_token(PART_TOKEN_NAMES[i], strlen(PART_TOKEN_NAMES[i]));
        uint32_t now = places[i] < 0 ? 0 : t[places[i]];
        if (known && now == last[i]) continue;
        last[i] = now;
        parts_from[i].rgb = now >> 8;
        parts_from[i].light = (now & 0xff) < 0x80 ? -1 : gr_hsla(now >> 8).l;
    }
    known = 1;
}

// Which of the three tokens, one bit each: a theme can have the same colour twice
static int parts_match(struct hsla c) {
    int found = 0;
    for (int i = 0; i < PART_TOKENS; i++)
        if (gr_abs(parts_from[i].light - c.l) <= 0.003f && gr_rgb(c) == parts_from[i].rgb) found |= 1 << i;
    return found;
}

// The innermost region being painted; -1 for none, -2 if it can't be told
static int parts_region(const uint8_t *window) {
    uint64_t v[3], views[PARTS_DEEP];
    if (!mem_read(v, window + PARTS_VIEWS_AT, sizeof v) || v[2] > v[0] || v[0] > 4096) return -2;
    if (!v[2]) return -1;
    size_t n = v[2] < PARTS_DEEP ? v[2] : PARTS_DEEP;
    if (!mem_read(views, (const void *)(uintptr_t)(v[1] + 8 * (v[2] - n)), n * 8)) return -2;
    while (n--) {
        int kind = region_of(views[n]);
        if (kind >= 0) return kind;
    }
    return -1;
}

static int parts_here(const uint8_t *window, const struct quad *q, int tokens) {
    int kind = parts_region(window);
    float size[2];
    memcpy(size, window + WINDOW_SIZE, sizeof size);
    if (kind == REGION_SIDEBAR && tokens & 1 << PART_LISTS && q->h > size[1] / 2) parts_lists_right = q->x + q->w;
    if (kind != -1) return kind;
    // ...or the fade above your account, left of the channel list
    if (tokens & 1 << PART_LISTS && q->x <= 0 && (q->kind || (q->y <= 0 && q->w >= size[0] && q->h >= size[1]))) return REGION_RAIL;
    if (tokens & 1 << PART_CHAT && gr_abs(q->x - parts_lists_right) <= 2 && q->h > size[1] / 2 && q->y + q->h >= size[1] - 2)
        return REGION_MAIN;
    if (tokens & 1 << PART_PANEL && q->x + q->w <= parts_lists_right + 1 && q->y + q->h <= size[1] && q->y + q->h > size[1] - PARTS_CORNER)
        return REGION_PANEL;
    return -1;
}

// 1: *out is q in its part's own colour
static int parts_paint(const uint8_t *window, const struct quad *q, struct quad *out) {
    int solid = !q->kind && q->solid.a > 0 ? parts_match(q->solid) : 0;
    int from = q->kind == 1 ? parts_match(q->c0) : 0, to = q->kind == 1 ? parts_match(q->c1) : 0;
    if (!solid && !from && !to) return 0;
    int kind = parts_here(window, q, solid | from | to);
    if (kind < 0 || !parts[kind].set) return 0;
    int token = 1 << PART_TOKEN[kind];
    struct hsla own = parts[kind].colour;
    *out = *q;
    if (solid & token) own.a = q->solid.a, out->solid = own;
    if (from & token) own.a = q->c0.a, out->c0 = own;
    if (to & token) own.a = q->c1.a, out->c1 = own;
    return 1;
}
