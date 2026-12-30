// SPDX-License-Identifier: GPL-3.0-or-later
// A dialog of ours over the main window: a title, a picture, facts and buttons. How to use it:
// docs/native-plugins.md, "Dialogs".

// Python writes it to native-dialog.txt (core/dialogs.py). It's drawn at the end of the overlay
// list (overlay.h): a dimmed Div that takes the mouse, and the box on top, both with our nodes
// inside (node_host.h).
#ifndef WYZCORD_DIALOG_H
#define WYZCORD_DIALOG_H

#include "chat_pane.h"   // its rows come first in the table
#include "overlay.h"
#include "panel.h"
#include "node_host.h"
#include "boxes.h"

enum {
    DL_OVERLAYS = CP_NFN,
    DL_TO_ANY,
    DL_CALL,
    DL_NOTIFY,
    DL_STYLE,               // node -> &mut StyleRefinement
    DL_DEALLOC,             // __rust_dealloc(ptr, size, align)
    DL_NFN,
    DL_WAIT = DL_NFN        // Linux only: Poller::wait, for redraw.h's tick
};

#include "dialog.addr.h"

#define DL_VIEW 11
#define DL_MSG 0xb000         // our buttons: VIEW_MSG + DL_MSG + button
#define DL_CLOSE 63
#define DL_BESIDE 62
#define DL_ROWS 0x100
#define DL_MAX_PLUGINS 16
#define DL_MAX_FIELDS 24
#define DL_MAX_BUTTONS 4
#define DL_MAX_ROWS 80
#define DL_ROW_CHARS 1000
#define DL_WIDTH 480
#define DL_ROWS_WIDTH 540
#define DL_ROWS_HEIGHT 0.88f
#define DL_PICTURE 400        // px even when zoomed, so the dialog fits in a small window

// In a Div: the boxed Interactivity, there its StyleRefinement and "nothing behind this gets the mouse"
#define DL_DIV_INTER 0x8
#define DL_INTER_STYLE 0x448
#define DL_INTER_BLOCKS 0x4ef
#define DL_DIV_CHILDREN 0x40
// In a StyleRefinement: Option<Length>s are a u32 tag (0 px, 2 a fraction) and an f32
#define DL_S_OPACITY 0x100    // Option<f32>
#define DL_S_BACKGROUND 0x150 // Option<Fill>: 0x48 bytes, tag 0, the Hsla at +8
#define DL_S_INSET 0x1c8      // top, right, bottom, left
#define DL_S_SIZE 0x1e8       // width, height
#define DL_S_MIN_SIZE 0x1f8
#define DL_S_MAX_SIZE 0x208
#define DL_S_OVERFLOW 0x270   // Option<Overflow>, u8: across, down; 2 hidden, 3 scrolls
#define DL_S_POSITION 0x275   // u8: 1 absolute
#define DL_S_JUSTIFY 0x27c    // u8

struct dl_data {
    struct nf_data file;
    const char *serial, *plugin, *title, *sub, *icon, *picture;
    int height;
    int once;     // a question: any button closes it
    int pid;      // 0 = any Discord; non-zero = only this OS PID
    size_t nfields, nbuttons, nrows;
    const char *place;   // the rows keep their scroll position while this stays the same
    struct dl_row {
        const char *picture, *name, *second, *text, *command, *label;
    } row[DL_MAX_ROWS];
    struct {
        const char *label, *value;
    } field[DL_MAX_FIELDS], button[DL_MAX_BUTTONS];
};

static struct nf_data *dl_parse(FILE *f, const struct nf_data *was) {
    (void)was;
    struct dl_data *d = calloc(1, sizeof *d);
    if (!d) return NULL;
    d->serial = d->plugin = d->title = d->sub = d->icon = d->picture = d->place = "";
    char *line = NULL;
    size_t cap = 0;
    ssize_t n;
    while ((n = getline(&line, &cap, f)) > 0) {
        while (n && (line[n - 1] == '\n' || line[n - 1] == '\r')) line[--n] = 0;
        if (!strncmp(line, "row\t", 4) && d->nrows < DL_MAX_ROWS) {
            char *part[6], *p = line + 4;
            for (int i = 0; i < 6; i++) {
                part[i] = p ? p : "";
                if (p && (p = strchr(p, '\t'))) *p++ = 0;
            }
            d->row[d->nrows++] = (struct dl_row){keep(part[0]), keep(part[1]), keep(part[2]), keep(part[3]), keep(part[4]), keep(part[5])};
            continue;
        }
        char *a = strchr(line, '\t'), *b = a ? strchr(a + 1, '\t') : NULL;
        if (!a) continue;
        *a++ = 0;
        if (b) *b++ = 0;
        const char *first = keep(a), *second = b ? keep(b) : "";
        if (!strcmp(line, "dialog")) d->serial = first, d->plugin = second;
        else if (!strcmp(line, "title")) d->title = first, d->sub = second;
        else if (!strcmp(line, "pid")) d->pid = atoi(first);
        else if (!strcmp(line, "icon")) d->icon = first;
        else if (!strcmp(line, "once")) d->once = 1;
        else if (!strcmp(line, "picture")) d->picture = first, d->height = atoi(second);
        else if (!strcmp(line, "place")) d->place = first;
        else if (!strcmp(line, "field") && d->nfields < DL_MAX_FIELDS) {
            d->field[d->nfields].label = first;
            d->field[d->nfields++].value = second;
        } else if (!strcmp(line, "button") && d->nbuttons < DL_MAX_BUTTONS) {
            d->button[d->nbuttons].label = first;
            d->button[d->nbuttons++].value = second;
        }
    }
    free(line);
    return &d->file;
}

static const struct native_build *dl_b;
static char dl_path[512], dl_active[512];
static struct nf_file dl_file = {.parse = dl_parse, .path = dl_path};
static const char *dl_plugins[DL_MAX_PLUGINS];
static size_t dl_n;
static int dl_state;
static const char *dl_seen;
static struct dl_data dl_now;
static int dl_open;

static void dl_close(void) {
    dl_open = 0;
    cp_close_popovers(NULL);
    rd_redraw(DL_VIEW);
}

static void vcl_toast_poll(void);

static void dl_tick(void) {
    vcl_toast_poll();
    nf_enter();
    const struct dl_data *d = (const struct dl_data *)nf_get(&dl_file);
    if (d && d->serial != dl_seen) {
        int known = 0;
        for (size_t i = 0; i < dl_n; i++) known |= !strcmp(dl_plugins[i], d->plugin);
        dl_seen = d->serial;
        if (known && native_on(d->plugin) && (!d->pid || d->pid == (int)getpid())) {
            dl_now = *d;
            dl_open = 1;
            LOG("dialog: %s\n", d->plugin);
        }
    }
    nf_leave();
    if (dl_open && !native_on(dl_now.plugin)) dl_open = 0;
    static int was;
    if (was && !dl_open) cp_close_popovers(NULL);   // not one that something else asked for (profile.h)
    static const char *drawn;
    if (was != dl_open || (dl_open && drawn != dl_now.serial)) rd_redraw(DL_VIEW);
    was = dl_open, drawn = dl_now.serial;
}

static int dl_can_draw(void) {
    static int can = -1;
    static const int need[] = {NODE_NEW, NODE_ADD, NODE_FLEX, NODE_COL, NODE_GAP, BG, PAD, ROUNDED, SIZE, JUSTIFY_CENTER, ITEMS_CENTER,
        FLEX_1, FLEX_NONE, FLEX_WRAP, MIN_W, OVERFLOW_HIDDEN, TEXT_STYLE, TEXT_COLOR, TEXT_SET, NODE_IMAGE, NODE_PUSH, REM,
        BUTTON_NEW, BUTTON_CLICK, BUTTON_RENDER, NODE_ID, THEME, RUST_ALLOC, DIV_NEW, DIV_INTO_ANY, CHILDREN_PUSH};
    if (can < 0) {
        can = cr_node_style != NULL;
        for (size_t i = 0; i < sizeof need / sizeof *need; i++) can &= fits(B, need[i]);
    }
    return can;
}

// The theme's "modal-background". Discord's dark grey if this build's token names aren't the expected ones.
static uint32_t dl_surface(void *style) {
    static long token = -2;
    static const char want[] = "modal-background";
    if (token == -2) {
        token = -1;
        const struct str *names = B->token_names ? (const struct str *)(base + B->token_names) : NULL;
        uint64_t h = 0xcbf29ce484222325ull;
        long found = -1;
        for (uint32_t i = 0; names && i < B->ntokens; i++) {
            if (names[i].n > 128) return 0x242429ff;
            for (size_t k = 0; k <= names[i].n; k++)
                h = (h ^ (k < names[i].n ? (uint8_t)names[i].p[k] : '\n')) * 0x100000001b3ull;
            if (names[i].n == sizeof want - 1 && !memcmp(names[i].p, want, sizeof want - 1)) found = i;
        }
        if (names && h == B->tokens_fnv) token = found;
    }
    return token >= 0 ? ((uint32_t *)style)[token] | 0xff : 0x242429ff;
}

static void *dl_text(const char *s, size_t max, int text_style, uint32_t rgba) {
    static char fit[DL_ROW_CHARS * 4 + 8];
    buf t;
    panel_fit(fit, sizeof fit, s, max);
    text(t, kept(fit));
    void *n = ((text_style_fn)at(TEXT_STYLE))(NEW(), (uint16_t)text_style);
    return ((text_set_fn)at(TEXT_SET))(((text_color_fn)at(TEXT_COLOR))(n, rgba), t);
}

// A picture that isn't square: view_picture's leaf with another height. Phoenix zooms these sizes
// itself.
#define DL_LEAF_HEIGHT 0x8c
static void *dl_picture(const char *address, float width, float height) {
    static uint8_t leaf[0xc0] __attribute__((aligned(16)));
    uint8_t url[24] __attribute__((aligned(8)));
    memset(leaf, 0, sizeof leaf);
    smol_static(url, (struct rstr){address, strlen(address)});
#if NATIVE_MAC
    typedef struct {
        uint8_t b[0xa8];
    } leaf_t;
    *(leaf_t *)leaf = ((leaf_t (*)(void *, float, uint32_t))at(NODE_IMAGE))(url, width, 0);
#else
    ((void *(*)(void *, void *, float, uint32_t))at(NODE_IMAGE))(leaf, url, width, 0);
#endif
    memcpy(leaf + DL_LEAF_HEIGHT, &height, sizeof height);
    leaf[IMAGE_MOVES] = 1;
    return DO(FLEX_NONE, ((void *(*)(void *, void *))at(NODE_PUSH))(NEW(), leaf));
}

static void *dl_button_sized(uint8_t size, unsigned item, const char *id, const char *label, uint8_t variant, uint16_t icon, void *style) {
    buf t, b, c;
    text(t, label);
    CALL_OUT((button_new_fn)at(BUTTON_NEW), b, id, strlen(id), t);
    b[BUTTON_SIZE] = size;
    b[BUTTON_VARIANT] = variant;
    if (icon != 0xffff) *(uint16_t *)(b + BUTTON_ONLY_ICON) = icon;
    uint64_t msg[7] = {VIEW_MSG + DL_MSG + item};
    CALL_OUT((button_click_fn)at(BUTTON_CLICK), c, b, msg);
    return ((node_id_fn)at(NODE_ID))(((button_render_fn)at(BUTTON_RENDER))(c, style), id, strlen(id));
}
static void *dl_button(unsigned item, const char *id, const char *label, uint8_t variant, uint16_t icon, void *style) {
    return dl_button_sized(MEDIUM, item, id, label, variant, icon, style);
}

static void *dl_head(const struct dl_data *d, void *style) {
    uint32_t strong = *(uint32_t *)((uint8_t *)style + STYLE_TITLE), faint = (strong & ~0xffu) | 0xb0;
    void *head = DO(ITEMS_CENTER, GAP(ROW(NEW()), ZOOMED(12)));
    void *icon = d->icon[0] ? view_picture(d->icon, 48, 1) : NULL;
    if (icon) head = ADD_FIXED(head, DO(FLEX_NONE, DO(OVERFLOW_HIDDEN, F(ROUNDED, icon, ZOOMED(12)))));
    void *words = ADD(GAP(COL(NEW()), ZOOMED(2)), dl_text(d->title, 60, 5, strong));
    if (d->sub[0]) words = ADD(words, dl_text(d->sub, 240, 15, faint));
    head = ADD(head, F(MIN_W, DO(OVERFLOW_HIDDEN, DO(FLEX_1, words)), 0));
    return ADD_FIXED(head, DO(FLEX_NONE, dl_button(DL_CLOSE, "wyzcord-dialog-x", "", BARE, icon_named("XSmall", 0xffff), style)));
}

static void *dl_foot(const struct dl_data *d, void *style) {
    static const char *const ids[DL_MAX_BUTTONS] = {"wyzcord-dialog-0", "wyzcord-dialog-1", "wyzcord-dialog-2", "wyzcord-dialog-3"};
    void *row = GAP(DO(FLEX_WRAP, ROW(NEW())), ZOOMED(8));
    for (size_t i = 0; i < d->nbuttons; i++)
        row = ADD_FIXED(row, DO(FLEX_NONE, dl_button((unsigned)i, ids[i], d->button[i].label, i ? GREY : BLUE, 0xffff, style)));
    return row;
}

static void *dl_box(const struct dl_data *d, void *style) {
    uint32_t strong = *(uint32_t *)((uint8_t *)style + STYLE_TITLE), faint = (strong & ~0xffu) | 0xb0;
    int side = d->picture[0] ? DL_PICTURE : 0;
    void *box = ADD(GAP(COL(NEW()), ZOOMED(20)), dl_head(d, style));

    if (side) {
        int height = d->height > 0 && d->height <= 100 ? d->height : 100;
        void *p = dl_picture(d->picture, (float)side / ZOOMED(1), (float)(side * height) / 100 / ZOOMED(1));
        box = ADD(box, DO(OVERFLOW_HIDDEN, F(ROUNDED, p, ZOOMED(8))));
    }
    if (d->nfields) {
        void *grid = GAP(COL(NEW()), ZOOMED(16));
        for (size_t i = 0; i < d->nfields; i += 2) {
            void *row = GAP(ROW(NEW()), ZOOMED(16));
            for (size_t k = i; k < i + 2; k++) {
                void *cell = GAP(COL(NEW()), ZOOMED(4));
                if (k < d->nfields)
                    cell = ADD(ADD(cell, dl_text(d->field[k].label, 40, 12, faint)), dl_text(d->field[k].value, 80, 3, strong));
                row = ADD(row, F(MIN_W, DO(FLEX_1, cell), 0));
            }
            grid = ADD(grid, row);
        }
        box = ADD(box, grid);
    }
    if (d->nbuttons) box = ADD(box, dl_foot(d, style));
    box = F(PAD, F(ROUNDED, U(BG, box, dl_surface(style)), ZOOMED(12)), ZOOMED(24));
    cr_put(cr_node_style(&box), DL_S_SIZE, 0, side ? (float)side + ZOOMED(48) : ZOOMED(DL_WIDTH));
    return box;
}

static void dl_clicked(uint32_t button) {
    uint32_t i = button - DL_MSG;
    if (!dl_open || cp_not_real) return;
    if (i == DL_CLOSE || i == DL_BESIDE) dl_close();
    else if (i >= DL_ROWS && i - DL_ROWS < dl_now.nrows) panel_request(dl_now.plugin, dl_now.row[i - DL_ROWS].command);
    else if (i < dl_now.nbuttons) {
        if (dl_now.button[i].value[0]) panel_request(dl_now.plugin, dl_now.button[i].value);
        if (dl_now.once) dl_close();
    }
}

static uint8_t *dl_div(uint8_t *out) {
    CALL_OUT((div_new_fn)at(DIV_NEW), out, (void *)(base + B->div_location));
    uint8_t *inter = *(uint8_t **)(out + DL_DIV_INTER), *s = inter ? *(uint8_t **)(inter + DL_INTER_STYLE) : NULL;
    if (s) inter[DL_INTER_BLOCKS] = 1;
    return s;
}

static void dl_fill(uint8_t *s) {
    s[DL_S_POSITION] = 1;
    for (int k = 0; k < 4; k++) cr_put(s, DL_S_INSET + 8 * (size_t)k, 0, 0);
    for (int k = 0; k < 2; k++) cr_put(s, DL_S_SIZE + 8 * (size_t)k, 2, 1);
}

static int dl_push(uint8_t *div, const char *id, void *node, nh_click_fn click) {
    buf any;
    if (nh_element(any, id, node, click)) return -1;
    ((push_fn)at(CHILDREN_PUSH))(div + DL_DIV_CHILDREN, any);
    return 0;
}

static void *dl_row(const struct dl_row *r, size_t i, void *style) {
    uint32_t strong = *(uint32_t *)((uint8_t *)style + STYLE_TITLE), faint = (strong & ~0xffu) | 0xb0;
    void *line = GAP(ROW(NEW()), ZOOMED(12)), *face = r->picture[0] ? view_picture(r->picture, 32, 0) : NULL;
    if (face) line = ADD_FIXED(line, DO(FLEX_NONE, DO(OVERFLOW_HIDDEN, F(ROUNDED, F(SIZE, face, ZOOMED(32)), ZOOMED(16)))));
    void *name = GAP(DO(ITEMS_CENTER, DO(FLEX_WRAP, ROW(NEW()))), ZOOMED(8));
    name = ADD_FIXED(name, dl_text(r->name, 40, 1, strong));
    if (r->second[0]) name = ADD_FIXED(name, dl_text(r->second, 60, 12, faint));
    void *words = ADD(GAP(COL(NEW()), ZOOMED(4)), name);
    if (r->text[0]) words = ADD(words, dl_text(r->text, DL_ROW_CHARS, 15, strong));
    if (r->command[0]) {
        char id[32];
        snprintf(id, sizeof id, "wyzcord-dialog-row-%zu", i);
        words = ADD(words, ADD_FIXED(ROW(NEW()), dl_button_sized(SMALL, DL_ROWS + (unsigned)i, kept(id), r->label, GREY, 0xffff, style)));
    }
    return ADD(line, F(MIN_W, DO(OVERFLOW_HIDDEN, DO(FLEX_1, words)), 0));
}

static void *vcl_modal_row(const struct dl_row *r, void *style) {
    uint32_t strong = *(uint32_t *)((uint8_t *)style + STYLE_TITLE), faint = (strong & ~0xffu) | 0xb0;
    if (!strcmp(r->name, "__EMPTY__")) {
        void *box = DO(ITEMS_CENTER, DO(JUSTIFY_CENTER, ROW(NEW())));
        uint8_t *bs = cr_node_style(&box);
        cr_put(bs, BX_PADDING + 0, 0, ZOOMED(28));
        cr_put(bs, BX_PADDING + 16, 0, ZOOMED(28));
        return ADD_FIXED(box, dl_text(r->text, 120, 15, faint));
    }
    if (!strcmp(r->name, "__DATE__")) {
        void *line1 = U(BG, DO(FLEX_1, NEW()), 0x2e3035ff);
        cr_put(cr_node_style(&line1), DL_S_SIZE + 8, 0, ZOOMED(1));
        void *line2 = U(BG, DO(FLEX_1, NEW()), 0x2e3035ff);
        cr_put(cr_node_style(&line2), DL_S_SIZE + 8, 0, ZOOMED(1));
        void *div = GAP(DO(ITEMS_CENTER, ROW(NEW())), ZOOMED(12));
        uint8_t *ds = cr_node_style(&div);
        cr_put(ds, BX_PADDING + 0, 0, ZOOMED(8));
        cr_put(ds, BX_PADDING + 16, 0, ZOOMED(8));
        div = ADD(div, line1);
        div = ADD_FIXED(div, dl_text(r->text, 80, 12, faint));
        div = ADD(div, line2);
        return div;
    }

    // second = "HH:MM|elapsed|kind"
    char hhmm[16] = "", elapsed[40] = "", kind[24] = "";
    const char *p1 = strchr(r->second, '|');
    const char *p2 = p1 ? strchr(p1 + 1, '|') : NULL;
    if (p1) {
        size_t n1 = (size_t)(p1 - r->second);
        if (n1 >= sizeof hhmm) n1 = sizeof hhmm - 1;
        memcpy(hhmm, r->second, n1);
        if (p2) {
            size_t n2 = (size_t)(p2 - (p1 + 1));
            if (n2 >= sizeof elapsed) n2 = sizeof elapsed - 1;
            memcpy(elapsed, p1 + 1, n2);
            snprintf(kind, sizeof kind, "%s", p2 + 1);
        } else {
            snprintf(elapsed, sizeof elapsed, "%s", p1 + 1);
        }
    } else {
        snprintf(hhmm, sizeof hhmm, "%s", r->second);
    }

    // Col 1: time + elapsed (82px centered)
    void *tcol = GAP(DO(ITEMS_CENTER, COL(NEW())), ZOOMED(2));
    uint8_t *ts = cr_node_style(&tcol);
    cr_put(ts, DL_S_SIZE + 0, 0, ZOOMED(82));
    cr_put(ts, CR_S_SHRINK, 1, 0);
    tcol = ADD_FIXED(tcol, view_styled(ui_str(hhmm), 15, faint));
    if (elapsed[0]) tcol = ADD_FIXED(tcol, view_styled(ui_str(elapsed), 12, 0x72767dff));

    // Col 2: colored indicator (24px centered)
    const char *sym = "•";
    uint32_t scol = faint;
    if (!strcmp(kind, "join")) sym = "→", scol = 0x22c55eff;
    else if (!strcmp(kind, "leave")) sym = "←", scol = 0xef4444ff;
    else if (!strcmp(kind, "move")) sym = "⇄", scol = 0xf59e0bff;
    else if (!strcmp(kind, "mute") || !strcmp(kind, "deaf")) sym = "●", scol = 0xef4444ff;
    else if (!strcmp(kind, "video") || !strcmp(kind, "stream")) sym = "●", scol = 0x5865f2ff;
    else if (!strcmp(kind, "soundboard")) sym = "●", scol = 0xf59e0bff;
    else if (!strcmp(kind, "activity")) sym = "●", scol = 0x3b82f6ff;
    else if (!strcmp(kind, "activity_stop")) sym = "●", scol = 0xef4444ff;

    void *icol = DO(ITEMS_CENTER, DO(JUSTIFY_CENTER, ROW(NEW())));
    uint8_t *is = cr_node_style(&icol);
    cr_put(is, DL_S_SIZE + 0, 0, ZOOMED(24));
    cr_put(is, CR_S_SHRINK, 1, 0);
    icol = ADD_FIXED(icol, view_styled(sym, 3, scol));

    // Col 3: circular 34px avatar
    void *row = GAP(DO(ITEMS_CENTER, ROW(NEW())), ZOOMED(12));
    uint8_t *rs = cr_node_style(&row);
    cr_put(rs, BX_PADDING + 0, 0, ZOOMED(6));
    cr_put(rs, BX_PADDING + 8, 0, ZOOMED(8));
    cr_put(rs, BX_PADDING + 16, 0, ZOOMED(6));
    cr_put(rs, BX_PADDING + 24, 0, ZOOMED(8));
    row = ADD_FIXED(row, tcol);
    row = ADD_FIXED(row, icol);
    if (r->picture[0]) {
        void *face = view_picture(r->picture, 34, 1);
        row = ADD_FIXED(row, DO(FLEX_NONE, DO(OVERFLOW_HIDDEN, F(ROUNDED, F(SIZE, face, ZOOMED(34)), ZOOMED(17)))));
    }

    // Col 4: bold display name + user ID + Portuguese detail
    void *info = GAP(COL(NEW()), ZOOMED(1));
    info = ADD(info, dl_text(r->name, 48, 3, strong));
    if (r->label[0]) info = ADD(info, view_styled(ui_str(r->label), 12, 0x72767dff));
    if (r->text[0]) info = ADD(info, dl_text(r->text, DL_ROW_CHARS, 15, faint));
    return ADD(row, F(MIN_W, DO(OVERFLOW_HIDDEN, DO(FLEX_1, info)), 0));
}

// The rows scroll when they don't fit.
static int dl_rows_box(uint8_t *box, const struct dl_data *d, void *style) {
    int is_vcl = !strcmp(d->plugin, "VoiceChannelLog");
    uint8_t *s = dl_div(box);
    if (!s) return -1;
    s[BX_DISPLAY] = 1, s[BX_DIRECTION] = 1, s[BX_ALIGN] = 6;
    bx_fill(s, dl_surface(style));
    bx_len(s, BX_SIZE, is_vcl ? 620 : DL_ROWS_WIDTH);
    cr_put(s, DL_S_MAX_SIZE, 2, 0.95f);
    cr_put(s, DL_S_MAX_SIZE + 8, 2, DL_ROWS_HEIGHT);
    bx_sides(s, BX_RADIUS, 12);
    bx_sides(s, BX_PADDING, 24);
    bx_len(s, BX_GAP + 8, is_vcl ? 12 : 16);
    void *head = dl_head(d, style);
    cr_put(cr_node_style(&head), CR_S_SHRINK, 1, 0);
    if (dl_push(box, "wyzcord-dialog-head", head, dl_clicked)) return -1;

    static buf list;
    buf any;
    CALL_OUT((div_new_fn)at(DIV_NEW), list, (void *)(base + B->div_location));
    uint8_t *inter = *(uint8_t **)(list + DL_DIV_INTER);
    if (!inter || !(s = *(uint8_t **)(inter + DL_INTER_STYLE)) || inter[BX_ID_AT] != 0xff) return -1;
    inter[BX_ID_AT] = 2;   // ElementId::Name: gpui keeps a scroll position under it
    smol_static(inter + BX_ID_AT + 8, (struct rstr){d->place, strlen(d->place)});
    s[DL_S_OVERFLOW + 1] = 3;
    cr_put(s, CR_S_SHRINK, 1, 1);
    cr_put(s, DL_S_MIN_SIZE + 8, 0, 0);
    void *rows = GAP(COL(NEW()), ZOOMED(is_vcl ? 4 : 16));
    for (size_t i = 0; i < d->nrows; i++)
        rows = ADD(rows, is_vcl ? vcl_modal_row(&d->row[i], style) : dl_row(&d->row[i], i, style));
    if (dl_push(list, "wyzcord-dialog-rows", rows, dl_clicked)) return -1;
    CALL_OUT((into_any_fn)at(DIV_INTO_ANY), any, list);
    ((push_fn)at(CHILDREN_PUSH))(box + DL_DIV_CHILDREN, any);

    void *foot = dl_foot(d, style);
    cr_put(cr_node_style(&foot), CR_S_SHRINK, 1, 0);
    return d->nbuttons ? dl_push(box, "wyzcord-dialog-foot", foot, dl_clicked) : 0;
}

// One more at the end of the Vec, grown as Rust does it
static int dl_vec_push(struct ov_vec *v, const void *any) {
    if (v->len > v->cap || v->cap > 1 << 16 || (v->cap && !v->ptr)) return -1;   // not a Vec we know
    if (v->len == v->cap) {
        size_t cap = v->cap ? v->cap * 2 : 4;
        uint8_t *p = ((alloc_fn)at(RUST_ALLOC))(cap * 32, 8);
        if (!p) return -1;
        if (v->len) memcpy(p, v->ptr, v->len * 32);
        if (v->cap) ((void (*)(void *, size_t, size_t))NATIVE_AT(dl_b, DL_DEALLOC))(v->ptr, v->cap * 32, 8);
        v->ptr = p;
        v->cap = cap;
    }
    memcpy(v->ptr + v->len++ * 32, any, 32);
    return 0;
}

// The box's buttons, the X (DL_CLOSE) and a click beside it (DL_BESIDE) are told to `click`. 0 when
// it's in.
static int dl_show_box(struct ov_vec *v, uint8_t *box, void *style, nh_click_fn click) {
    buf scrim, any;
    uint8_t *s = dl_div(scrim);
    if (!s) return -1;
    dl_fill(s);
    s[CR_S_DISPLAY] = 1;
    s[CR_S_ALIGN_ITEMS] = 4;
    s[DL_S_JUSTIFY] = 4;
    memset(s + DL_S_BACKGROUND, 0, 0x48);
    cr_put(s, DL_S_BACKGROUND + 16, 0, 0.7f);

    void *beside = dl_button(DL_BESIDE, "wyzcord-dialog-beside", " ", BARE, 0xffff, style);
    dl_fill(cr_node_style(&beside));
    cr_put(cr_node_style(&beside), DL_S_OPACITY, 1, 0);
    if (dl_push(scrim, "wyzcord-dialog-beside", beside, click)) return -1;

    CALL_OUT((into_any_fn)at(DIV_INTO_ANY), any, box);
    ((push_fn)at(CHILDREN_PUSH))(scrim + DL_DIV_CHILDREN, any);
    CALL_OUT((into_any_fn)at(DIV_INTO_ANY), any, scrim);
    return dl_vec_push(v, any);
}

static int dl_show(struct ov_vec *v, void *node, void *style, nh_click_fn click) {
    buf box;
    if (!dl_div(box) || dl_push(box, "wyzcord-dialog", node, click)) return -1;
    return dl_show_box(v, box, style, click);
}

// A plugin's own window (dl_show) opens or closes. A dialog waits until it's gone.
static int dl_own;
static void dl_own_window(int open) {
    dl_own = open;
    if (open) cp_close_popovers(NULL);
    rd_redraw(DL_VIEW);
}

static int dl_which(void) {
    return dl_own ? 1 : !dl_open ? 0
        : dl_now.once            ? 3
                                 : 2;
}

static void dl_draw(struct ov_vec *v, void *window, void **cx) {
    void *style = theme_style(cx[0]);
    buf box;
    int bad = dl_now.nrows ? dl_rows_box(box, &dl_now, style) || dl_show_box(v, box, style, dl_clicked)
                           : dl_show(v, dl_box(&dl_now, style), style, dl_clicked);
    if (bad) {
        dl_open = 0;
        return;
    }
    static const char *covered;
    if (covered != dl_now.serial) cp_close_popovers(window);
    covered = dl_now.serial;
}

static char ub_path[512];
static char ub_sha[32], ub_text[256], ub_dismissed[32];
static int ub_visible, ub_updating;
static long long ub_next_poll;
enum { UB_APPLY = 60, UB_CLOSE = 61 };

static void ub_poll(void) {
    long long now = wyzcord_now_ms();
    if (now < ub_next_poll) return;
    ub_next_poll = now + 2000;
    if (!ub_path[0]) path_of(ub_path, sizeof ub_path, "native-update-bar.txt");
    FILE *f = fopen(ub_path, "r");
    if (!f) {
        ub_visible = 0;
        ub_updating = 0;
        return;
    }
    char line[320];
    int ok = fgets(line, sizeof line, f) != NULL;
    fclose(f);
    if (!ok) {
        ub_visible = 0;
        return;
    }
    size_t n = strlen(line);
    while (n && (line[n - 1] == '\n' || line[n - 1] == '\r')) line[--n] = 0;
    char *tab = strchr(line, '\t');
    if (!tab || tab == line) {
        ub_visible = 0;
        return;
    }
    *tab = 0;
    if (!strcmp(line, ub_dismissed)) {
        ub_visible = 0;
        return;
    }
    if (strcmp(ub_sha, line)) {
        snprintf(ub_sha, sizeof ub_sha, "%s", line);
        ub_updating = 0;
    }
    snprintf(ub_text, sizeof ub_text, "%s", tab + 1);
    ub_visible = 1;
}

static void ub_clicked(uint32_t action) {
    uint32_t i = action - DL_MSG;
    if (i == UB_CLOSE) {
        snprintf(ub_dismissed, sizeof ub_dismissed, "%s", ub_sha);
        ub_visible = 0;
        rd_redraw(DL_VIEW);
        return;
    }
    if (i == UB_APPLY && !ub_updating) {
        ub_updating = 1;
        FILE *f = requests_open();
        if (f) {
            fprintf(f, "*apply_update\n");
            fclose(f);
        }
        rd_redraw(DL_VIEW);
    }
}

static void ub_draw(struct ov_vec *v, void *style) {
    buf bar, any;
    uint8_t *s = dl_div(bar);
    if (!s) return;
    s[DL_S_POSITION] = 1;   // absolute, right below Discord's 32px titlebar
    cr_put(s, DL_S_INSET + 0, 0, ZOOMED(32));
    cr_put(s, DL_S_INSET + 8, 0, 0);
    cr_put(s, DL_S_INSET + 24, 0, 0);
    cr_put(s, DL_S_SIZE + 0, 2, 1.0f);   // width: 100%

    const char *msg = ub_updating ? "Atualizando WyzCord... o Discord vai reiniciar em instantes." : ub_text;
    void *label = view_styled(ui_str(msg), 15, 0xe8fff1ff);
    void *mid = GAP(DO(ITEMS_CENTER, ROW(NEW())), ZOOMED(12));
    mid = ADD_FIXED(mid, label);
    if (!ub_updating) {
        void *btn = dl_button_sized(SMALL, UB_APPLY, "wyzcord-upd-btn", "Atualizar", GREY, 0xffff, style);
        mid = ADD_FIXED(mid, btn);
    }
    void *close_btn = dl_button_sized(SMALL, UB_CLOSE, "wyzcord-upd-x", "", BARE, icon_named("XSmall", 0xffff), style);
    void *row = DO(ITEMS_CENTER, ROW(NEW()));
    row = ADD(row, DO(FLEX_1, NEW()));
    row = ADD_FIXED(row, mid);
    row = ADD(row, DO(FLEX_1, NEW()));
    row = ADD_FIXED(row, close_btn);
    row = F(PAD, U(BG, row, 0x0d3321ff), ZOOMED(6));
    uint8_t *rs = cr_node_style(&row);
    cr_put(rs, DL_S_SIZE + 0, 2, 1.0f);
    U(BORDER_COLOR, DO(BORDER_1, row), 0x23a55a99);

    if (dl_push(bar, "wyzcord-update-bar", row, ub_clicked)) return;
    CALL_OUT((into_any_fn)at(DIV_INTO_ANY), any, bar);
    dl_vec_push(v, any);
}

// Floating VoiceChannelLog toast notifications (PID-scoped, exact Equicord-2 voice_log_frame + 60fps animation)
#define VCL_MAX_TOASTS 5
#define VCL_TOAST_MS 5000
#define VCL_MSG_BASE 50   // DL_MSG + 50..54
#define VCL_HEADER_BTN 58 // DL_MSG + 58: open Logs de Voz modal from top header bar

struct vcl_toast {
    uint64_t seq;
    long long created;
    long long expires;
    uint32_t color;
    char pos[16];
    char status[48];
    char user[64];
    char body[160];
    char avatar[224];
    char time_lbl[16];
};

static char vcl_toast_path[512];
static long long vcl_toast_polled;
static uint64_t vcl_last_seq;
static struct vcl_toast vcl_toasts[VCL_MAX_TOASTS];
static int vcl_ntoasts;
static int vcl_anim_scheduled;

static uint32_t vcl_parse_hex(const char *s) {
    if (!s) return 0x22c55eff;
    if (*s == '#') s++;
    unsigned long long v = strtoull(s, NULL, 16);
    if (strlen(s) <= 6) return (uint32_t)((v << 8) | 0xff);
    return (uint32_t)v;
}

static void vcl_toast_prune(long long now) {
    int out = 0;
    for (int i = 0; i < vcl_ntoasts; i++) {
        if (vcl_toasts[i].expires > now) {
            if (out != i) vcl_toasts[out] = vcl_toasts[i];
            out++;
        }
    }
    if (out != vcl_ntoasts) {
        vcl_ntoasts = out;
        rd_redraw(DL_VIEW);
    }
}

static void vcl_anim_tick(void) {
    vcl_anim_scheduled = 0;
    long long now = wyzcord_now_ms();
    vcl_toast_prune(now);
    if (vcl_ntoasts > 0) {
        rd_redraw(DL_VIEW);
        if (!rd_after(16, vcl_anim_tick)) vcl_anim_scheduled = 1;
    }
}

static void vcl_ensure_anim(void) {
    if (vcl_ntoasts > 0 && !vcl_anim_scheduled) {
        if (!rd_after(16, vcl_anim_tick)) vcl_anim_scheduled = 1;
    }
}

static void vcl_toast_poll(void) {
    long long now = wyzcord_now_ms();
    vcl_toast_prune(now);
    if (now - vcl_toast_polled < 100) return;
    vcl_toast_polled = now;
    if (!native_on("VoiceChannelLog")) {
        if (vcl_ntoasts) {
            vcl_ntoasts = 0;
            rd_redraw(DL_VIEW);
        }
        return;
    }
    if (!vcl_toast_path[0]) path_of(vcl_toast_path, sizeof vcl_toast_path, "native-voice-log-toasts.txt");
    FILE *f = fopen(vcl_toast_path, "r");
    if (!f) return;
    int my_pid = (int)getpid();
    int added = 0;
    char line[768];
    while (fgets(line, sizeof line, f)) {
        size_t n = strlen(line);
        while (n && (line[n - 1] == '\n' || line[n - 1] == '\r')) line[--n] = 0;
        if (!n) continue;
        char *part[9], *p = line;
        for (int i = 0; i < 9; i++) {
            part[i] = p ? p : "";
            if (p && (p = strchr(p, '\t'))) *p++ = 0;
        }
        uint64_t seq = (uint64_t)strtoull(part[0], NULL, 10);
        int pid = atoi(part[1]);
        if (seq <= vcl_last_seq) continue;
        vcl_last_seq = seq;
        if (pid && pid != my_pid) continue;
        if (vcl_ntoasts >= VCL_MAX_TOASTS) {
            memmove(&vcl_toasts[0], &vcl_toasts[1], (VCL_MAX_TOASTS - 1) * sizeof vcl_toasts[0]);
            vcl_ntoasts = VCL_MAX_TOASTS - 1;
        }
        struct vcl_toast *t = &vcl_toasts[vcl_ntoasts++];
        memset(t, 0, sizeof *t);
        t->seq = seq;
        t->created = now;
        t->expires = now + VCL_TOAST_MS;
        t->color = vcl_parse_hex(part[3]);
        snprintf(t->pos, sizeof t->pos, "%s", part[2][0] ? part[2] : "top-right");
        snprintf(t->status, sizeof t->status, "%s", part[4]);
        snprintf(t->user, sizeof t->user, "%s", part[5]);
        snprintf(t->body, sizeof t->body, "%s", part[6]);
        snprintf(t->avatar, sizeof t->avatar, "%s", part[7]);
        snprintf(t->time_lbl, sizeof t->time_lbl, "%s", part[8][0] ? part[8] : "agora");
        added = 1;
    }
    fclose(f);
    if (added) {
        rd_redraw(DL_VIEW);
        vcl_ensure_anim();
    }
}

static void vcl_toast_clicked(uint32_t action) {
    uint32_t idx = action - DL_MSG - VCL_MSG_BASE;
    if ((int)idx >= 0 && (int)idx < vcl_ntoasts) {
        memmove(&vcl_toasts[idx], &vcl_toasts[idx + 1], (size_t)(vcl_ntoasts - 1 - (int)idx) * sizeof vcl_toasts[0]);
        vcl_ntoasts--;
        rd_redraw(DL_VIEW);
    }
}

static void vcl_header_clicked(uint32_t action) {
    if (action - DL_MSG != VCL_HEADER_BTN) return;
    char cmd[48];
    snprintf(cmd, sizeof cmd, "open %d", (int)getpid());
    panel_request("VoiceChannelLog", cmd);
}

static void vcl_header_draw(struct ov_vec *v, void *style) {
    buf box, any;
    uint8_t *s = dl_div(box);
    if (!s) return;
    s[DL_S_POSITION] = 1;
    s[CR_S_DISPLAY] = 1;
    s[CR_S_ALIGN_ITEMS] = 4;
    s[DL_S_JUSTIFY] = 4;
    cr_put(s, DL_S_INSET + 0, 0, ZOOMED(2));
    cr_put(s, DL_S_INSET + 8, 0, ZOOMED(204));
    cr_put(s, DL_S_SIZE + 0, 0, ZOOMED(28));
    cr_put(s, DL_S_SIZE + 8, 0, ZOOMED(28));

    uint16_t icon = icon_named("Transcript", icon_named("Clock", 0xffff));
    void *btn = dl_button_sized(SMALL, VCL_HEADER_BTN, "wyzcord-vcl-hdr", "", BARE, icon, style);
    if (dl_push(box, "wyzcord-vcl-hdr-box", btn, vcl_header_clicked)) return;
    CALL_OUT((into_any_fn)at(DIV_INTO_ANY), any, box);
    dl_vec_push(v, any);
}

static void vcl_toast_draw(struct ov_vec *v, void *style) {
    if (!vcl_ntoasts) return;
    long long now = wyzcord_now_ms();
    const char *pos = vcl_toasts[vcl_ntoasts - 1].pos;
    int is_bottom = !strncmp(pos, "bottom", 6);
    int is_left = !strcmp(pos, "top-left") || !strcmp(pos, "bottom-left");

    buf holder, any;
    uint8_t *s = dl_div(holder);
    if (!s) return;
    s[DL_S_POSITION] = 1;
    s[CR_S_DISPLAY] = 1;
    s[CR_S_DIRECTION] = 1;
    cr_put(s, DL_S_SIZE + 0, 0, ZOOMED(440));
    if (is_bottom) cr_put(s, DL_S_INSET + 16, 0, ZOOMED(18));
    else cr_put(s, DL_S_INSET + 0, 0, ZOOMED(44));
    if (is_left) cr_put(s, DL_S_INSET + 24, 0, ZOOMED(18));
    else cr_put(s, DL_S_INSET + 8, 0, ZOOMED(18));

    void *stack = GAP(COL(NEW()), ZOOMED(10));
    uint8_t *sts = cr_node_style(&stack);
    cr_put(sts, DL_S_SIZE + 0, 2, 1.0f);
    for (int i = 0; i < vcl_ntoasts; i++) {
        const struct vcl_toast *t = &vcl_toasts[i];
        float total = (float)VCL_TOAST_MS / 1000.0f;
        float secs = (float)(now - t->created) / 1000.0f;
        if (secs < 0.0f) secs = 0.0f;

        // Cubic ease-out slide-in (350ms) and slide-out (250ms), matching Equicord-2 voice_log_frame
        float enter_t = secs / 0.35f;
        if (enter_t > 1.0f) enter_t = 1.0f;
        float inv_en = 1.0f - enter_t;
        float enter_ease = 1.0f - inv_en * inv_en * inv_en;

        float exit_start = total - 0.25f;
        float exit_t = (secs - exit_start) / 0.25f;
        if (exit_t < 0.0f) exit_t = 0.0f;
        if (exit_t > 1.0f) exit_t = 1.0f;
        float inv_ex = 1.0f - exit_t;
        float exit_ease = 1.0f - inv_ex * inv_ex * inv_ex;

        float anim = enter_ease * (1.0f - exit_ease);
        if (anim < 0.08f && secs < 0.35f) anim = 0.08f;
        if (anim < 0.0f) anim = 0.0f;
        if (anim > 1.0f) anim = 1.0f;
        float slide = 45.0f * (1.0f - anim);
        float left = 1.0f - (secs / total);
        if (left < 0.0f) left = 0.0f;
        if (left > 1.0f) left = 1.0f;

        // Glowing accent dot (14px outer glow @ 28% alpha + 8px solid inner dot)
        uint32_t glow_col = (t->color & 0xffffff00) | 0x47;
        void *dot = F(ROUNDED, U(BG, F(SIZE, NEW(), ZOOMED(8)), t->color), ZOOMED(4));
        void *dot_glow = DO(ITEMS_CENTER, DO(JUSTIFY_CENTER, F(ROUNDED, U(BG, F(SIZE, ROW(NEW()), ZOOMED(14)), glow_col), ZOOMED(7))));
        dot_glow = ADD_FIXED(dot_glow, dot);

        // Header left: [voice icon] LOGS DE VOZ • [glow dot] [status]
        void *hleft = GAP(DO(ITEMS_CENTER, ROW(NEW())), ZOOMED(8));
        uint16_t vicon = icon_named("VoiceNormal", 0xffff);
        if (vicon != 0xffff) {
            char ic_id[32];
            snprintf(ic_id, sizeof ic_id, "wyzcord-vcl-ic%d", i);
            void *ic = dl_button_sized(SMALL, (uint32_t)(VCL_MSG_BASE + i), ui_str(ic_id), "", BARE, vicon, style);
            hleft = ADD_FIXED(hleft, ic);
        }
        hleft = ADD_FIXED(hleft, view_styled("LOGS DE VOZ", 3, 0xf2f2f2ff));
        hleft = ADD_FIXED(hleft, view_styled("•", 15, 0xffffff40));
        void *status_wrap = GAP(DO(ITEMS_CENTER, ROW(NEW())), ZOOMED(5));
        status_wrap = ADD_FIXED(status_wrap, dot_glow);
        status_wrap = ADD_FIXED(status_wrap, view_styled(ui_str(t->status), 15, 0xffffffb8));
        hleft = ADD_FIXED(hleft, status_wrap);

        // Header right: agora + X close button
        void *hright = GAP(DO(ITEMS_CENTER, ROW(NEW())), ZOOMED(8));
        hright = ADD_FIXED(hright, view_styled(ui_str(t->time_lbl), 15, 0xffffff73));
        char id[32];
        snprintf(id, sizeof id, "wyzcord-vcl-t%d", i);
        void *xbtn = dl_button_sized(SMALL, (uint32_t)(VCL_MSG_BASE + i), ui_str(id), "", BARE, icon_named("XSmall", 0xffff), style);
        hright = ADD_FIXED(hright, xbtn);

        void *hdr = DO(ITEMS_CENTER, ROW(NEW()));
        hdr = ADD_FIXED(hdr, hleft);
        hdr = ADD(hdr, DO(FLEX_1, NEW()));
        hdr = ADD_FIXED(hdr, hright);
        uint8_t *hs = cr_node_style(&hdr);
        cr_put(hs, BX_PADDING + 0, 0, ZOOMED(14));
        cr_put(hs, BX_PADDING + 8, 0, ZOOMED(18));
        cr_put(hs, BX_PADDING + 16, 0, ZOOMED(8));
        cr_put(hs, BX_PADDING + 24, 0, ZOOMED(18));

        // Body row: 44x44 circular avatar + bold user name + action text
        void *texts = GAP(COL(NEW()), ZOOMED(3));
        texts = ADD(texts, view_styled(ui_str(t->user), 3, 0xffffffff));
        texts = ADD(texts, view_styled(ui_str(t->body), 15, 0xffffffbf));

        void *body = GAP(DO(ITEMS_CENTER, ROW(NEW())), ZOOMED(14));
        if (t->avatar[0]) {
            void *pic = view_picture(ui_str(t->avatar), 44, 1);
            void *av = DO(FLEX_NONE, F(ROUNDED, DO(OVERFLOW_HIDDEN, pic), ZOOMED(22)));
            body = ADD_FIXED(body, av);
        }
        body = ADD(body, DO(FLEX_1, texts));
        uint8_t *bs = cr_node_style(&body);
        cr_put(bs, BX_PADDING + 0, 0, 0);
        cr_put(bs, BX_PADDING + 8, 0, ZOOMED(18));
        cr_put(bs, BX_PADDING + 16, 0, ZOOMED(16));
        cr_put(bs, BX_PADDING + 24, 0, ZOOMED(18));

        // Animated 4px bottom countdown progress bar
        void *pfill = U(BG, NEW(), t->color);
        uint8_t *fs = cr_node_style(&pfill);
        cr_put(fs, DL_S_SIZE + 0, 2, left);
        cr_put(fs, DL_S_SIZE + 8, 0, ZOOMED(4));

        void *ptrack = U(BG, ROW(NEW()), 0xffffff0f);
        uint8_t *ts = cr_node_style(&ptrack);
        cr_put(ts, DL_S_SIZE + 0, 2, 1.0f);
        cr_put(ts, DL_S_SIZE + 8, 0, ZOOMED(4));
        ptrack = ADD(ptrack, pfill);

        void *card = COL(NEW());
        card = ADD(card, hdr);
        card = ADD(card, body);
        card = ADD(card, ptrack);
        card = F(ROUNDED, U(BG, card, 0x121216f5), ZOOMED(14));
        U(BORDER_COLOR, DO(BORDER_1, card), 0xffffff1a);
        uint8_t *cs = cr_node_style(&card);
        cr_put(cs, DL_S_SIZE + 0, 0, ZOOMED(390));
        cs[DL_S_OVERFLOW] = 2;
        cs[DL_S_OVERFLOW + 1] = 2;
        cr_put(cs, DL_S_OPACITY, 1, anim);

        void *wrap = ROW(NEW());
        uint8_t *ws = cr_node_style(&wrap);
        cr_put(ws, DL_S_SIZE + 0, 2, 1.0f);
        if (is_left) {
            if (slide > 0.5f) cr_put(ws, BX_PADDING + 8, 0, ZOOMED(slide));
            wrap = ADD_FIXED(wrap, card);
            wrap = ADD(wrap, DO(FLEX_1, NEW()));
        } else {
            wrap = ADD(wrap, DO(FLEX_1, NEW()));
            if (slide > 0.5f) cr_put(ws, BX_PADDING + 24, 0, ZOOMED(slide));
            wrap = ADD_FIXED(wrap, card);
        }
        stack = ADD_FIXED(stack, wrap);
    }

    vcl_ensure_anim();
    if (dl_push(holder, "wyzcord-vcl-toasts", stack, vcl_toast_clicked)) return;
    CALL_OUT((into_any_fn)at(DIV_INTO_ANY), any, holder);
    dl_vec_push(v, any);
}

static void dl_list(struct ov_vec *v, void *window, void **cx) {
    static int started;
    if (!cx) return;
    rd_view(DL_VIEW, cx);
    rd_start();
    if (!started && dl_can_draw()) {   // tells the proxy that this Phoenix shows dialogs
        FILE *f = fopen(dl_active, "w");
        if (f) {
            fprintf(f, "%d\n", (int)getpid());
            fclose(f);
        }
        started = 1;
    }
    ub_poll();
    vcl_toast_poll();
    void *style = theme_style(cx[0]);
    if (native_on("VoiceChannelLog") && !dl_open && !dl_own && dl_can_draw()) vcl_header_draw(v, style);
    if (ub_visible && !dl_open && !dl_own && dl_can_draw()) ub_draw(v, style);
    if (vcl_ntoasts && !dl_own && dl_can_draw()) vcl_toast_draw(v, style);
    if (dl_open && !dl_own && dl_can_draw()) dl_draw(v, window, cx);
}

// Other keys than Escape don't reach what's behind.
static int dl_event(void *window, uint8_t *event, void *app) {
    (void)window;
    (void)app;
    if (!dl_open || dl_own || *(uint32_t *)event != CP_TAG_KEY_DOWN) return 0;
    const char *key = *(const char **)(event + CP_KEY_PTR);
    if (*(size_t *)(event + CP_KEY_LEN) == 6 && !memcmp(key, "escape", 6)) dl_close();
    return CP_SWALLOW;
}

static int dl_add(const struct native_build *b, const char *name) {
    if (!dl_state) {
        dl_state = -1;
        dl_b = b;
        path_of(dl_path, sizeof dl_path, "native-dialog.txt");
        path_of(dl_active, sizeof dl_active, "native-dialog-active");
        nf_enter();
        const struct dl_data *d = (const struct dl_data *)nf_get(&dl_file);
        dl_seen = d ? d->serial : NULL;
        nf_leave();
        cr_styles(b, DL_STYLE);
        rd_set_notify(NATIVE_AT(b, DL_NOTIFY));
#if NATIVE_LINUX
        rd_set_wait(b, DL_WAIT);
#endif
        if (nh_install(b, DL_TO_ANY, DL_CALL) || cp_install(b, dl_event) || ov_on_list(b, DL_OVERLAYS, dl_list)) return -1;
        rd_on_tick(dl_tick);
        cp_window = dl_which;
        dl_state = 1;
    }
    if (dl_state < 0 || dl_n == DL_MAX_PLUGINS) return -1;
    dl_plugins[dl_n++] = name;
    return 0;
}

#endif
