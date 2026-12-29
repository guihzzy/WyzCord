// SPDX-License-Identifier: GPL-3.0-or-later
// The regions of Phoenix's window: which view draws which. One hook for every plugin that asks.

// REGION_RENDER  (out AnyElement, view, window, cx): the render of one region of the window
//                (ChromeView). The u8 at view + 0x1358 says which. cx is the view's own.
#ifndef WYZCORD_REGIONS_H
#define WYZCORD_REGIONS_H

#define REGION_KIND 0x1358
enum region {
    REGION_RAIL,
    REGION_SIDEBAR,
    REGION_HEADER,
    REGION_MAIN,
    REGION_MEMBERS,
    REGION_PANEL,
    REGION_THREAD,
    REGIONS
};

typedef void *(*region_fn)(void *out, const uint8_t *view, void *window, void **cx);
static region_fn region_orig;
static void (*region_sidebar_cb)(void **cx);   // PinDMs: the sidebar is being drawn

// The views by entity id: more than one window can have them. UI thread only.
#define REGION_VIEWS 32
static struct {
    uint64_t view;
    int kind;
} region_views[REGION_VIEWS];
static size_t region_next;

static void region_note(uint64_t view, int kind) {
    for (size_t i = 0; i < REGION_VIEWS; i++)
        if (region_views[i].view == view) {
            region_views[i].kind = kind;
            return;
        }
    region_views[region_next].view = view;
    region_views[region_next].kind = kind;
    region_next = (region_next + 1) % REGION_VIEWS;
}

// -1: not a region's view
static int region_of(uint64_t view) {
    for (size_t i = 0; view && i < REGION_VIEWS; i++)
        if (region_views[i].view == view) return region_views[i].kind;
    return -1;
}

__attribute__((used, visibility("hidden"))) void *wyzcord_region(void *out, const uint8_t *view, void *window, void **cx) {
    if (view && cx && view[REGION_KIND] < REGIONS) {
        uint64_t id;
        memcpy(&id, cx + 1, sizeof id);
        region_note(id, view[REGION_KIND]);
        if (region_sidebar_cb && view[REGION_KIND] == REGION_SIDEBAR) region_sidebar_cb(cx);
    }
    return CALL_OUT(region_orig, out, view, window, cx);
}

#if NATIVE_MAC
// arm64: out comes in x8. The stub makes it the first argument.
__asm__(
    ".text\n"
    ".p2align 2\n"
    ".private_extern _wyzcord_region_thunk\n"
    "_wyzcord_region_thunk:\n"   // region(out: x8, view: x0, window: x1, cx: x2)
    "    mov x3, x2\n"
    "    mov x2, x1\n"
    "    mov x1, x0\n"
    "    mov x0, x8\n"
    "    b _wyzcord_region\n");
void wyzcord_region_thunk(void);
#define REGION_DETOUR ((void *)wyzcord_region_thunk)
#else
#define REGION_DETOUR ((void *)wyzcord_region)
#endif

// 0 when the hook is in
static int region_use(void) {
#ifdef HAVE_REGION_RENDER_START
    static int tried;
    if (!tried++ && fits(B, REGION_RENDER)) region_orig = (region_fn)hook_at(REGION_RENDER, REGION_RENDER_START, REGION_DETOUR);
#endif
    return region_orig ? 0 : -1;
}

#endif
