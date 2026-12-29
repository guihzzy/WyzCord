# SPDX-License-Identifier: GPL-3.0-or-later
"""A colour for one part of the window: from the CSS to native-palette.txt, and which box gets it."""

import os
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
from native_c import function, run

tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["XDG_CONFIG_HOME"] = os.environ["WYZCORD_DATA_DIR"] = tmp.name
os.environ["WYZCORD_NO_NATIVE_BRIDGE"] = "1"
sys.path.insert(0, str(ROOT / "core"))
import window_parts

import wyzcord  # noqa: F401
import plugin_loader

HERE = pathlib.Path(__file__).parent
GRADIENT = (HERE / "native.gradient.c").read_text(encoding="utf-8")
CODE = (
    r"""
#include <assert.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define HAVE_REGION_RENDER_START
#define WINDOW_SIZE 8
#define NUMBER(usual, other) (usual)
#define CALL_OUT(f, out, ...) (f)((out), __VA_ARGS__)
enum { PAINT_QUAD, CURRENT_VIEW, REGION_RENDER };
static const uint8_t REGION_RENDER_START[17];
static int hooks;
static void *hooked(void *with) { hooks++; return with; }
#define fits(b, i) 1
#define hook_at(fn, usual, with) ((void)(usual), hooked((void *)fake_render), (void)(with), (void *)fake_render)
static void *fake_render(void *out, const uint8_t *view, void *window, void **cx) { (void)view; (void)window; (void)cx; return out; }
static int reads;
static int mem_read(void *out, const void *p, size_t n) { reads++; return p ? memcpy(out, p, n), 1 : 0; }
static const char *const NAMES[] = {"background-base-lowest", "background-base-lower", "background-base-low"};
"""
    + (ROOT / "preload" / "native" / "quad.h").read_text(encoding="utf-8")
    + function((ROOT / "preload" / "native" / "chat_rows.h").read_text(encoding="utf-8"), "cr_hsla")
    + "\n"
    + "\n".join(function(GRADIENT, name) for name in ("gr_abs", "gr_min", "gr_max", "gr_channel", "gr_rgb", "gr_hsla"))
    + "\n"
    + (HERE / "native.parts.c")
    .read_text(encoding="utf-8")
    .replace(
        '#include "../../preload/native/regions.h"\n',
        "#define NATIVE_MAC 0\n" + (ROOT / "preload" / "native" / "regions.h").read_text(encoding="utf-8"),
    )
    + r"""
static long palette_token(const char *name, size_t n) {
    for (long i = 0; i < 3; i++)
        if (strlen(NAMES[i]) == n && !memcmp(NAMES[i], name, n)) return i;
    return -1;
}
static uint64_t mem[(0x2e30 + 24) / 8 + 1];
static uint8_t *window = (uint8_t *)mem;
static uint64_t stack[40];
static void drawing(size_t n, const uint64_t *views) {
    uint64_t v[3] = {40, (uintptr_t)stack, n};
    if (n) memcpy(stack, views, n * 8);
    memcpy(window + 0x2e30, v, sizeof v);
}
#define IN(...) drawing(sizeof((uint64_t[]){__VA_ARGS__}) / 8, (uint64_t[]){__VA_ARGS__})
// what a box of this colour becomes
static uint32_t box(uint32_t rgb, float x, float y, float w, float h) {
    struct quad q = {.x = x, .y = y, .w = w, .h = h, .solid = gr_hsla(rgb)}, was = q, out;
    int other = parts_paint(window, &q, &out);
    assert(!memcmp(&q, &was, sizeof q));
    if (other) assert(out.x == x && out.h == h && out.solid.a == 1);
    return other ? gr_rgb(out.solid) : rgb;
}
enum { LISTS = 0x121214, CHAT = 0x1a1a1e, PANEL = 0x202024 };
enum { RAIL = 100, SIDEBAR, HEADER, MAIN, MEMBERS, ACCOUNT, THREAD, ROOT = 1, INNER = 7 };
int main(void) {
    float size[2] = {1600, 1000};
    memcpy(window + WINDOW_SIZE, size, sizeof size);
    assert(!region_use() && !region_use() && hooks == 1);   // two plugins, one hook
    static uint8_t view[0x1400];
    for (int kind = 0; kind < 9; kind++) {
        void *cx[2] = {NULL, (void *)(uintptr_t)(kind < REGIONS ? RAIL + kind : INNER)};
        view[REGION_KIND] = (uint8_t)kind;
        assert(wyzcord_region(view, view, window, cx) == view);
    }
    assert(region_of(MEMBERS) == REGION_MEMBERS && region_of(INNER) == -1 && region_of(0) == -1);

    static const char *const bad[] = {"", "12", "0102030", "010203ff0", "zz0203ff"};
    for (size_t i = 0; i < sizeof bad / sizeof *bad; i++) parts_read("rail", 4, bad[i]);
    parts_read("nope", 4, "010203ff");
    parts_read("rai", 3, "010203ff");
    assert(!nparts);
    static const char *const lines[] = {"rail", "sidebar", "header", "main", "members", "panel", "thread"};
    for (int i = 0; i < REGIONS; i++) {
        char value[9];
        snprintf(value, sizeof value, "a000%02xff", i + 1);
        parts_read(lines[i], strlen(lines[i]), value);
        parts_read(lines[i], strlen(lines[i]), value);
    }
    assert(nparts == REGIONS);
    uint32_t theme[] = {LISTS << 8 | 0xff, CHAT << 8 | 0xff, PANEL << 8 | 0xff};
    parts_theme(theme);

    // each region's own background, also from a view inside it, and nothing else in it
    IN(ROOT, SIDEBAR);
    assert(box(LISTS, 73, 33, 302, 967) == 0xa00002 && box(CHAT, 73, 33, 302, 967) == CHAT);
    IN(ROOT, SIDEBAR, INNER);
    assert(box(LISTS, 80, 33, 20, 20) == 0xa00002 && box(0x121215, 80, 33, 20, 20) == 0x121215);
    IN(ROOT, HEADER);
    assert(box(CHAT, 400, 33, 20, 20) == 0xa00003);
    IN(ROOT, MAIN);
    assert(box(CHAT, 400, 33, 20, 20) == 0xa00004 && box(PANEL, 400, 33, 20, 20) == PANEL && box(LISTS, 400, 33, 20, 20) == LISTS);
    IN(ROOT, MEMBERS);
    assert(box(CHAT, 1335, 82, 265, 918) == 0xa00005);
    IN(ROOT, THREAD);
    assert(box(CHAT, 1121, 33, 479, 967) == 0xa00007);

    // what the window paints itself, by its place
    IN(ROOT);
    assert(box(LISTS, 0, 0, 1600, 1000) == 0xa00001 && box(LISTS, 375, 32, 1225, 968) == LISTS);
    assert(box(CHAT, 375, 33, 1225, 967) == 0xa00004 && box(CHAT, 375, 33, 736, 967) == 0xa00004);
    assert(box(PANEL, 8, 934, 359, 58) == 0xa00006 && box(PANEL, 8, 700, 359, 292) == 0xa00006);
    // Settings and a notice at the top
    assert(box(CHAT, 100, 40, 1400, 920) == CHAT && box(CHAT, 101, 41, 253, 918) == CHAT && box(PANEL, 354, 41, 1145, 918) == PANEL && box(PANEL, 500, 40, 280, 64) == PANEL);

    // a fade keeps its see-through end
    struct quad q = {.kind = 1, .y = 934, .w = 72, .h = 16, .c0 = gr_hsla(LISTS), .c1 = gr_hsla(LISTS)}, out;
    q.c0.a = 0;
    assert(parts_paint(window, &q, &out) && gr_rgb(out.c0) == 0xa00001 && out.c0.a == 0 && gr_rgb(out.c1) == 0xa00001 && out.c1.a == 1);

    // another colour doesn't even look which view it is
    int before = reads;
    assert(box(0x5865f2, 0, 0, 1600, 1000) == 0x5865f2 && reads == before);

    // the user's own chat colour, the same as the account box's: each still by its place
    theme[1] = theme[2] = 0x334455ff;
    parts_theme(theme);
    assert(box(CHAT, 375, 33, 1225, 967) == CHAT && box(0x334455, 375, 33, 1225, 967) == 0xa00004 && box(0x334455, 8, 934, 359, 58) == 0xa00006);
    theme[1] = 0x33445500;   // see-through
    parts_theme(theme);
    IN(ROOT, MEMBERS);
    assert(box(0x334455, 1335, 82, 265, 918) == 0x334455);

    // a window that isn't as expected, and more views than it looks at
    theme[1] = 0x334455ff;
    parts_theme(theme);
    uint64_t v[3] = {2, (uintptr_t)stack, 3};
    memcpy(window + 0x2e30, v, sizeof v);
    assert(box(LISTS, 0, 0, 1600, 1000) == LISTS);
    v[0] = 4, v[1] = 0;
    memcpy(window + 0x2e30, v, sizeof v);
    assert(box(LISTS, 0, 0, 1600, 1000) == LISTS);
    uint64_t many[40];
    for (int i = 0; i < 40; i++) many[i] = INNER;
    many[39] = MEMBERS;
    drawing(40, many);
    assert(box(0x334455, 1335, 82, 265, 918) == 0xa00005);

    // more windows than there is room for: the newest are known
    for (uint64_t id = 1000; id < 1100; id++) region_note(id, REGION_THREAD);
    assert(region_of(1099) == REGION_THREAD && region_of(1000) == -1);
    parts_clear();
    assert(!nparts && !parts[0].set);
    puts("ok");
    return 0;
}
"""
)


def test_native():
    for sanitizer in (None, "address"):
        out = run(CODE, sanitizer=sanitizer)
        assert out is None or out.strip() == "ok", out


def test_css():
    Q = plugin_loader.find("QuickCSS")
    assert {r for regions in window_parts.VARIABLES.values() for r in regions} == set(window_parts.REGIONS)
    assert set(window_parts.REGIONS.values()) <= Q.TOKEN_SET and not set(window_parts.VARIABLES) & Q.TOKEN_SET
    names = [line for line in (HERE / "README.md").read_text(encoding="utf-8").split() if line.startswith("--wyzcord-")]
    for name in window_parts.VARIABLES:
        assert any(n.startswith(f"--{name}:") for n in names), f"{name} isn't in the README"

    made = Q.compile_css("--a: #0a0b0c; --wyzcord-server-list: var(--a); --wyzcord-chat: #ffffffcc;")["colors"]
    assert made == {"&rail": 0x0A0B0CFF, "&main": 0xFFFFFFFF, "&header": 0xFFFFFFFF}, made
    assert Q.palette_text(made) == "&rail\t0a0b0cff\n&header\tffffffff\n&main\tffffffff\n"
    assert Q.compile_css("--wyzcord-threads: transparent; --wyzcord-member-list: 10px;")["colors"] == {}
    both = Q.compile_css("--wyzcord-gradient: linear-gradient(#000, #333); --wyzcord-chat: red; --wyzcord-threads: red;")
    assert both["colors"] and not set(window_parts.REGIONS) & both["colors"].keys()


def test_layers():
    under = {"&rail": 1, "&members": 2, "&thread": 3, "background-base-lowest": 4, "text-default": 5}
    window_parts.put_over(under, {"background-base-lower": 6, "&thread": 7})
    assert under == {
        "&rail": 1, "&thread": 7, "background-base-lowest": 4, "background-base-lower": 6, "text-default": 5,
    }  # fmt: skip


if __name__ == "__main__":
    test_native()
    test_css()
    test_layers()
    print("the window's parts ok")
