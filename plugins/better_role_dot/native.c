// SPDX-License-Identifier: GPL-3.0-or-later
// A click on a role's dot in a profile copies its colour: the dot goes into a box of ours that
// takes the click, and plugin.py copies it.

#include "../../preload/native/chat_rows.h"
#include "../../preload/native/panel.h"
#include "native.addr.h"

typedef void *(*brd_dot_fn)(void *out, void *id, uint32_t one, uint32_t rgb, void *a, void *b, void *app);
static brd_dot_fn brd_orig;

// A gpui Div: its boxed Interactivity is at +8, its children at +0x40. In the Interactivity: the
// click listeners, a Vec<Rc<dyn Fn(&ClickEvent, &mut Window, &mut App)>>, the element id they need,
// an Option of 0x28 bytes (first byte 0xff: none; 2: a name, a SharedString at +8), and the style.
#define BRD_CLICKS 0x2e8
#define BRD_ID 0x3c8
#define BRD_STYLE 0x448
#define BRD_CURSOR 0x27d   // in the style, u8: 5 a pointing hand

struct brd_listener {
    uint64_t strong, weak, rgb;
};
static void brd_clicked(const uint64_t *rgb, const void *event, void *window, void *app) {
    (void)event, (void)window, (void)app;
    char command[16];
    snprintf(command, sizeof command, "%06x", (unsigned)*rgb);
    if (native_on("BetterRoleDot")) panel_request("BetterRoleDot", command);
}
static const struct {
    void *drop;
    size_t size, align;
    void *call_once, *call_mut, *call;
} BRD_VTABLE = {NULL, sizeof(uint64_t), _Alignof(uint64_t), (void *)brd_clicked, (void *)brd_clicked, (void *)brd_clicked};

static int brd_listen(uint8_t *box, uint32_t rgb) {
    uint8_t *inter = *(uint8_t **)(box + 0x8), *style = inter ? *(uint8_t **)(inter + BRD_STYLE) : NULL;
    uint64_t now[3];
    if (!style) return -1;
    memcpy(now, inter + BRD_CLICKS, sizeof now);
    if (now[0] || now[1] != 8 || now[2] || inter[BRD_ID] != 0xff) return -1;   // not a new element
    struct brd_listener *rc = ((alloc_fn)at(RUST_ALLOC))(sizeof *rc, _Alignof(struct brd_listener));
    const void **entry = ((alloc_fn)at(RUST_ALLOC))(2 * sizeof *entry, _Alignof(void *));
    if (!rc || !entry) return -1;
    *rc = (struct brd_listener){1, 1, rgb};
    entry[0] = rc, entry[1] = &BRD_VTABLE;
    uint64_t one[3] = {1, (uint64_t)(uintptr_t)entry, 1};
    memcpy(inter + BRD_CLICKS, one, sizeof one);
    inter[BRD_ID] = 2;
    smol_static(inter + BRD_ID + 8, intern("wyzcord-role-dot", 15));
    style[BRD_CURSOR] = 5;
    return 0;
}

#if NATIVE_MAC
__attribute__((used, visibility("hidden")))
#else
static
#endif
void *wyzcord_brd_dot(void *out, void *id, uint32_t one, uint32_t rgb, void *a, void *b, void *app) {
    uint8_t dot[32] __attribute__((aligned(16)));   // an AnyElement
    if (!native_on("BetterRoleDot") || rgb == BRD_NO_COLOUR) return CALL_OUT(brd_orig, out, id, one, rgb, a, b, app);
    CALL_OUT(brd_orig, dot, id, one, rgb, a, b, app);
    static uint8_t box[0x100] __attribute__((aligned(16)));
    CALL_OUT((div_new_fn)at(DIV_NEW), box, (void *)(base + B->div_location));
    if (brd_listen(box, rgb)) {
        memcpy(out, dot, sizeof dot);
        return out;
    }
    ((push_fn)at(CHILDREN_PUSH))(box + 0x40, dot);
    CALL_OUT((into_any_fn)at(DIV_INTO_ANY), out, box);
    return out;
}

#if NATIVE_MAC
// out comes in x8; the stub moves it to the first argument
__asm__(
    ".text\n"
    ".p2align 2\n"
    ".private_extern _wyzcord_brd_stub\n"
    "_wyzcord_brd_stub:\n"
    "    mov x6, x5\n"
    "    mov x5, x4\n"
    "    mov x4, x3\n"
    "    mov x3, x2\n"
    "    mov x2, x1\n"
    "    mov x1, x0\n"
    "    mov x0, x8\n"
    "    b _wyzcord_brd_dot\n");
void wyzcord_brd_stub(void);
#define BRD_DETOUR ((void *)wyzcord_brd_stub)
#else
#define BRD_DETOUR ((void *)wyzcord_brd_dot)
#endif

static void brd_install(const struct native_build *b) {
    if (fits(B, DIV_NEW) && fits(B, DIV_INTO_ANY) && fits(B, CHILDREN_PUSH) && fits(B, RUST_ALLOC)) brd_orig = (brd_dot_fn)native_hook(b, BRD_DOT, BRD_DETOUR);
    if (brd_orig) LOG("BetterRoleDot: a click on a role's dot\n");
    else fprintf(stderr, "[wyzcord] BetterRoleDot: couldn't hook the dot, only in the menu\n");
}

// The coloured name too, where Discord shows the dot next to it: in chat and the member list. Its rows have the dot's
// colour, so nothing is looked up.

// A dot: u64 -2 for none, -1 for one colour, else a gradient; at +0x30 the (first) colour, an Hsla
#define BDB_NO_DOT (-2)
#define BDB_COLOUR 0x30
#define BDB_ROW_DOT 0x88   // in the props of a member's row

static int bdb_dot_colour(const uint8_t *dot, float hsla[4]) {
    int64_t kind;
    memcpy(&kind, dot, sizeof kind);
    if (kind == BDB_NO_DOT) return 0;
    memcpy(hsla, dot + BDB_COLOUR, 4 * sizeof *hsla);
    for (int i = 0; i < 4; i++)
        if (!(hsla[i] >= 0 && hsla[i] <= 1)) return 0;
    return 1;
}

static int bdb_member(const uint8_t *props, float hsla[4]) {
    return native_on("BetterRoleDot") && bdb_dot_colour(props + BDB_ROW_DOT, hsla);
}
static uint64_t bdb_same(uint64_t server, uint64_t user) { return (void)server, (void)user, 0; }

// A header makes its dot first, then its name.
struct bdb_seen {
    uint64_t message;
    uint32_t rgba;
};
THREAD_VAR(struct bdb_seen, bdb_last)

static uint32_t bdb_rgba(const float c[4]) {
    uint32_t rgba = 0xff;
    float a = c[1] * (c[2] < 0.5f ? c[2] : 1 - c[2]);
    for (int i = 0; i < 3; i++) {   // red, green, blue
        float k = (float)(i == 0 ? 0 : i == 1 ? 8
                                              : 4) +
            c[0] * 12;
        while (k >= 12) k -= 12;
        float d = k - 3 < 9 - k ? k - 3 : 9 - k;
        float v = c[2] - a * (d < -1 ? -1 : d > 1 ? 1
                                                  : d);
        rgba |= (uint32_t)(v * 255 + 0.5f) << (24 - 8 * i);
    }
    return rgba;
}

static void bdb_note(const uint8_t *id, const uint8_t *dot) {
    // the id is a Rust String: its capacity, text and length
    const char *text;
    size_t n;
    float hsla[4];
    memcpy(&text, id + 8, sizeof text);
    memcpy(&n, id + 16, sizeof n);
    if (n < 10 || n > 29 || memcmp(text, "role-dot-", 9)) return;   // a reply's or a command's
    uint64_t message = 0;
    for (size_t i = 9; i < n; i++) {
        if (text[i] < '0' || text[i] > '9') return;
        message = message * 10 + (uint64_t)(text[i] - '0');
    }
    if (bdb_dot_colour(dot, hsla)) *bdb_last() = (struct bdb_seen){message, bdb_rgba(hsla)};
}

#if NATIVE_WINDOWS
typedef void *(*bdb_dot_fn)(const uint8_t *id, const uint8_t *dot, float size, uint32_t flag, void *ctx);
static bdb_dot_fn bdb_orig;
static void *bdb_dot(const uint8_t *id, const uint8_t *dot, float size, uint32_t flag, void *ctx) {
    bdb_note(id, dot);
    return bdb_orig(id, dot, size, flag, ctx);
}
#else
typedef void *(*bdb_dot_fn)(const uint8_t *id, const uint8_t *dot, uint32_t flag, void *ctx, float size);
static bdb_dot_fn bdb_orig;
static void *bdb_dot(const uint8_t *id, const uint8_t *dot, uint32_t flag, void *ctx, float size) {
    bdb_note(id, dot);
    return bdb_orig(id, dot, flag, ctx, size);
}
#endif

static int bdb_name(uint64_t message, int coloured, uint32_t *rgba) {
    struct bdb_seen *seen = bdb_last();
    if (coloured || seen->message != message || !native_on("BetterRoleDot")) return 0;
    *rgba = seen->rgba;
    return 1;
}

static void bdb_install(const struct native_build *b) {
    if (!cr_hook_names(b, BDB_NAME, bdb_name)) bdb_orig = (bdb_dot_fn)native_hook(b, BDB_DOT, (void *)bdb_dot);
    int listed = !ml_after_names(b, 2, bdb_same, NULL);
    if (listed) ml_dot_colour = bdb_member;
    LOG("BetterRoleDot: names %s, member list %s\n", bdb_orig ? "hooked" : "not hooked", listed ? "hooked" : "not hooked");
}

NATIVE_PLUGIN_IF(better_role_dot_both, "BetterRoleDot", "bothStyles", BDB_BUILDS, BDB_NFN, BDB_NDATA, bdb_install);
#undef NATIVE_PLUGINS
#define NATIVE_PLUGINS (&better_role_dot_both)
NATIVE_PLUGIN(better_role_dot, "BetterRoleDot", BRD_BUILDS, BRD_NFN, BRD_NDATA, brd_install);
#undef NATIVE_PLUGINS
#define NATIVE_PLUGINS (&better_role_dot)
