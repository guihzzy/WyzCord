// SPDX-License-Identifier: GPL-3.0-or-later
// WhosWatching: shows who is watching your stream in the voice user panel.
// plugin.py writes native-whos-watching.txt:
// @streaming<TAB>1 (empty when not streaming)
// @text<TAB>Assistindo (2): fulano, ciclano

#include "../../preload/native/panel.h"

static struct cr_table *ww_file;

static void ww_fill(struct panel_row *r) {
    cr_reload(ww_file);
    const char *on = cr_opt(ww_file, "streaming");
    if (!on || !*on) return;
    const char *txt = cr_opt(ww_file, "text");
    if (!txt || !*txt) return;
    snprintf(r->text, sizeof r->text, "%s", txt);
    r->rgba = 0xff5c97ff;   // WyzCord pink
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
