// SPDX-License-Identifier: GPL-3.0-or-later
// WhosWatching: shows "Spectators:" in white with circular user avatars below it in the voice panel.
// plugin.py writes native-whos-watching.txt:
// @avatars<TAB>space-separated CDN avatar URLs (empty when not streaming or 0 spectators)
// @stamp<TAB>monotonic counter that changes whenever the spectator list changes

#include "../../preload/native/panel.h"

#define WW_MAX 12
static struct cr_table *ww_file;
static char ww_urls[WW_MAX][192];
static int ww_count;

static void *ww_draw(size_t row, const struct panel_row *r, void *style) {
    (void)row;
    (void)r;
    (void)style;
    if (!ww_count) return NULL;
    void *box = GAP(COL(NEW()), ZOOMED(6));
    void *lbl = view_styled("Spectators:", 19, 0xffffffff);
    box = ADD_FIXED(box, lbl);
    void *pics = DO(FLEX_WRAP, GAP(ROW(NEW()), ZOOMED(6)));
    for (int i = 0; i < ww_count; i++) {
        void *pic = view_picture(ui_str(ww_urls[i]), 24, 1);
        void *round = DO(FLEX_NONE, F(ROUNDED, DO(OVERFLOW_HIDDEN, pic), ZOOMED(12)));
        pics = ADD_FIXED(pics, round);
    }
    box = ADD_FIXED(box, pics);
    return F(NODE_MARGIN_LEFT, F(PAD, box, ZOOMED(4)), ZOOMED(8));
}

static void ww_fill(struct panel_row *r) {
    cr_reload(ww_file);
    const char *scoped = cr_opt(ww_file, "scoped");
    const char *raw = cr_get(ww_file, (uint64_t)getpid());
    if ((!raw || !*raw) && (!scoped || *scoped != '1')) raw = cr_opt(ww_file, "avatars");
    if (!raw || !*raw) {
        ww_count = 0;
        return;
    }
    int n = 0;
    const char *p = raw;
    while (*p && n < WW_MAX) {
        while (*p == ' ') p++;
        if (!*p) break;
        const char *q = p;
        while (*q && *q != ' ') q++;
        size_t len = (size_t)(q - p);
        if (len > 0 && len < sizeof ww_urls[0]) {
            memcpy(ww_urls[n], p, len);
            ww_urls[n][len] = 0;
            n++;
        }
        p = q;
    }
    ww_count = n;
    if (!ww_count) return;
    snprintf(r->text, sizeof r->text, "Spectators:");
    r->rgba = 0xffffffff;
    r->draw = ww_draw;
    const char *st = cr_opt(ww_file, "stamp");
    r->stamp = st ? (uint64_t)strtoull(st, NULL, 10) : (uint64_t)ww_count;
}

static void ww_install(const struct native_build *b) {
    ww_file = cr_table("native-whos-watching.txt");
    if (panel_add(b, "WhosWatching", ww_fill, NULL))
        fprintf(stderr, "[wyzcord] WhosWatching: couldn't get into the user panel, off\n");
    else
        LOG("WhosWatching: in the user panel\n");
}

NATIVE_PLUGIN(whos_watching, "WhosWatching", CT_BUILDS, CT_NFN, CT_NDATA, ww_install);
#undef NATIVE_PLUGINS
#define NATIVE_PLUGINS (&whos_watching)
