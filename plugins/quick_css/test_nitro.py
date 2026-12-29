# SPDX-License-Identifier: GPL-3.0-or-later
"""With one of Discord's own Nitro themes on: which of its boxes become wyzcord's colours, and which stay."""

import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from native_c import function, run

PRELOAD = ROOT / "preload" / "native"
GRADIENT = (HERE / "native.gradient.c").read_text(encoding="utf-8")
for include, text in (
    ('#include "../../preload/native/quad.h"\n', (PRELOAD / "quad.h").read_text(encoding="utf-8")),
    ('#include "native.software.c"\n', "static int software(void) { return 0; }\n"),
    ('#include "native.parts.c"\n', (HERE / "native.parts.c").read_text(encoding="utf-8")),
    ('#include "native.nitro.c"\n', (HERE / "native.nitro.c").read_text(encoding="utf-8")),
    ('#include "../../preload/native/regions.h"\n', (PRELOAD / "regions.h").read_text(encoding="utf-8")),
):
    assert include in GRADIENT
    GRADIENT = GRADIENT.replace(include, text)

CODE = (
    r"""
#include <assert.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define HAVE_THEME_START
#define HAVE_PAINT_QUAD_START
#define NATIVE_MAC 0
#define WINDOW_SIZE 8
#define NUMBER(usual, other) (usual)
#define CALL_OUT(f, out, ...) (f)((out), __VA_ARGS__)
enum { PAINT_QUAD, CURRENT_VIEW, REGION_RENDER };
static const uint8_t PAINT_QUAD_START[16];
static struct { const char *version; } build = {"test"}, *B = &build;
static int have = 1;
static void phoenix(uint8_t *window, void *q);
#define fits(b, i) ((i) != CURRENT_VIEW || have)
#define hook_at(fn, usual, with) ((void)(usual), (void)(with), (void *)phoenix)
#define HAVE_REGION_RENDER_START
static const uint8_t REGION_RENDER_START[17];
static int mem_read(void *out, const void *p, size_t n) { return p ? memcpy(out, p, n), 1 : 0; }
static const char *const NAMES[] = {"background-base-lowest", "background-base-lower", "background-base-low", "chat-background-default"};
static uint32_t own[4];
static uint32_t palette_own(long token) { return token < 0 ? 0 : own[token]; }
"""
    + function((PRELOAD / "chat_rows.h").read_text(encoding="utf-8"), "cr_hsla")
    + "\n"
    + GRADIENT
    + r"""
static long palette_token(const char *name, size_t n) {
    for (long i = 0; i < 4; i++)
        if (strlen(NAMES[i]) == n && !memcmp(NAMES[i], name, n)) return i;
    return -1;
}
static struct quad got[16];
static int ngot;
static void phoenix(uint8_t *window, void *q) {
    (void)window;
    assert(ngot < 16);
    memcpy(&got[ngot++], q, sizeof *got);
    memset(q, 0x55, sizeof *got);   // Phoenix uses the box up
}

static uint64_t mem[2][(0x2e30 + 24) / 8 + 1], view;
static uint8_t *window = (uint8_t *)mem[0];
static void in(int region) {   // which region is being painted, -1: the window itself
    view = region < 0 ? 1 : 100 + (uint64_t)region;
    uint64_t v[3] = {1, (uintptr_t)&view, 1};
    for (int i = 0; i < 2; i++) memcpy((uint8_t *)mem[i] + 0x2e30, v, sizeof v);
}
static struct quad at_(float x, float y, float w, float h) { return (struct quad){.x = x, .y = y, .w = w, .h = h}; }
static void paint(struct quad q) { paint_quad_hook(window, &q); }
static struct quad layer(struct quad q, uint32_t rgb) {
    q.kind = 1;
    q.c0 = q.c1 = gr_hsla(rgb);
    q.c0.a = 0;
    q.at1 = 1;
    return q;
}
// a part as Phoenix paints it with a Nitro theme in this many colours. The first box's colour then
static uint32_t part(float x, float y, float w, float h, uint32_t rgb, int colours) {
    struct quad q = at_(x, y, w, h);
    q.round[0] = 8;
    ngot = 0;
    struct quad first = q;
    first.solid = gr_hsla(rgb);
    paint(first);
    for (int i = 1; i < colours; i++) paint(layer(q, 0x202827 + (uint32_t)i));
    assert(ngot == 1 || ngot == colours);
    if (colours > 1 && ngot == colours) assert(got[1].kind == 1 && gr_rgb(got[1].c1) == 0x202828);
    assert(got[0].x == x && got[0].h == h && got[0].round[0] == 8);
    return got[0].kind ? 1 : gr_rgb(got[0].solid);
}
enum { THEIRS = 0x1e241d, LISTS = 0x101112, CHAT = 0x202122, PANEL = 0x303132, BAR = 0x404142 };
// the whole window, each part in the colour it should have
static void window_is(uint32_t rail, uint32_t lists, uint32_t header, uint32_t chat, uint32_t panel, uint32_t bar, uint32_t theirs) {
    for (int colours = 1; colours < 6; colours++) {
        in(-1);
        assert(part(0, 32, 72, 918, theirs, colours) == rail && part(0, 0, 1600, 1000, theirs, colours) == rail && part(0, 934, 72, 16, theirs, colours) == rail);
        in(REGION_SIDEBAR);
        assert(part(73, 70, 302, 930, theirs, colours) == lists);
        in(-1);
        assert(part(375, 69, 1225, 931, theirs, colours) == chat && part(8, 934, 359, 58, theirs, colours) == panel);
        in(REGION_HEADER);
        assert(part(375, 70, 1225, 48, theirs, colours) == header);
        in(REGION_MAIN);
        assert(part(383, 934, 1209, 58, theirs, colours) == bar);
    }
}

int main(void) {
    float size[2] = {1600, 1000};
    for (int i = 0; i < 2; i++) memcpy((uint8_t *)mem[i] + WINDOW_SIZE, size, sizeof size);
    for (int i = 0; i < REGIONS; i++) region_note(100 + (uint64_t)i, i);
    // without the place that tells the parts apart, all stays as it was
    have = 0;
    install_gradients();
    assert(!nitro_on);
    have = 1;
    install_gradients();
    assert(nitro_on);

    window_is(THEIRS, THEIRS, THEIRS, THEIRS, THEIRS, THEIRS, THEIRS);   // no colours of wyzcord's
    static const uint32_t all[4] = {LISTS << 8 | 0xff, CHAT << 8 | 0xff, PANEL << 8 | 0xff, BAR << 8 | 0xff};
    memcpy(own, all, sizeof own);
    window_is(LISTS, LISTS, CHAT, CHAT, PANEL, BAR, THEIRS);
    window_is(LISTS, LISTS, CHAT, CHAT, PANEL, BAR, 0);   // a black theme
    window_is(LISTS, LISTS, CHAT, CHAT, PANEL, BAR, 0xf0fff0);
    own[0] = own[2] = 0;
    own[3] = BAR << 8 | 0x80;   // see-through
    window_is(THEIRS, THEIRS, CHAT, CHAT, THEIRS, THEIRS, THEIRS);
    parts_read("sidebar", 7, "a00002ff");
    window_is(THEIRS, 0xa00002, CHAT, CHAT, THEIRS, THEIRS, THEIRS);
    parts_clear();

    // with a gradient
    memcpy(own, all, sizeof own);
    gr_read("0 10000 000000@0 ffffff@1000", CHAT << 8 | 0xff);
    in(-1);
    assert(part(375, 69, 1225, 931, THEIRS, 3) == 1 && ngot == 1 && gr_rgb(got[0].c1) == 0xffffff);
    ngradients = 0;

    // what isn't a part's background stays: a picture of a theme in Settings, a mention, cards, small boxes in the lists
    assert(part(700, 600, 48, 48, THEIRS, 3) == THEIRS && part(375, 40, 900, 900, 0, 1) == 0);
    in(REGION_MAIN);
    assert(part(534, 235, 48, 21, THEIRS, 1) == THEIRS && part(500, 300, 400, 200, THEIRS, 3) == THEIRS && part(500, 970, 60, 20, THEIRS, 1) == THEIRS);
    assert(part(375, 70, 1225, 930, 0, 1) == 0);   // a call's black
    in(REGION_SIDEBAR);
    assert(part(80, 300, 280, 40, THEIRS, 1) == THEIRS);
    // the dark layer behind dialogs, a picture's black, and a box in a colour of Phoenix's
    in(-1);
    struct quad q = at_(0, 0, 1600, 1000);
    q.solid.a = 0.72f;
    ngot = 0;
    paint(q);
    assert(ngot == 1 && got[0].solid.a == 0.72f && !got[0].kind);
    assert(part(0, 0, 1600, 1000, 0, 1) == 0);
    q.solid = q.border = gr_hsla(THEIRS);
    q.border.a = 0;
    ngot = 0;
    paint(q);
    assert(gr_rgb(got[0].solid) == THEIRS);

    // only the layers right after it, of the same size and in the same window, are left out
    struct quad chat = at_(375, 69, 1225, 931), other = at_(375, 69, 1225, 930), first = chat;
    first.solid = gr_hsla(THEIRS);
    ngot = 0;
    paint(first);
    paint(layer(other, 0x202827));
    paint(layer(chat, 0x202827));
    assert(ngot == 3);
    paint(first);
    window = (uint8_t *)mem[1];
    paint(layer(chat, 0x202827));
    assert(ngot == 5);
    paint(first);
    struct quad two = layer(chat, 0x202827);
    two.c1 = gr_hsla(0xffffff);
    paint(two);
    assert(ngot == 7);
    puts("ok");
    return 0;
}
"""
)


def test_nitro_native():
    for sanitizer in (None, "address"):
        out = run(CODE, sanitizer=sanitizer)
        assert out is None or out.strip() == "ok", out


if __name__ == "__main__":
    test_nitro_native()
    print("a Nitro theme under wyzcord's colours ok")
