// SPDX-License-Identifier: GPL-3.0-or-later
// Pictures in wyzcord's dialog and, with "Click a banner" on, a click on the banner of a full
// profile. Phoenix opens the avatar there itself.

#include "../../preload/native/dialog.h"
#include "../../preload/native/profile.h"
#include "../../preload/native/viewer.h"
#include "native.addr.h"

static void vic_install(const struct native_build *b) {
    if (dl_add(b, "ViewIcons")) fprintf(stderr, "[wyzcord] ViewIcons: no dialog, pictures open in the browser\n");
}

typedef void *(*vib_banner_fn)(void *args);
static const struct native_build *vib_b;
static vib_banner_fn vib_orig[2];
static struct cr_table *vib_banners;   // native-view-icons.txt: the people whose profile came with a banner
static uint64_t vib_user;      // of the banner that was drawn last
static int vib_pressed;

static void vib_heard(int which, const struct ms_event *e) {
    (void)which;
    if (e->kind == MS_DOWN) vib_pressed = 1;
    if (e->kind != MS_UP || !vib_pressed) return;
    vib_pressed = 0;
    if (!e->over || !native_on("ViewIcons")) return;
    static unsigned count;   // in the address, as in menu_entries.h: core/menus.py answers it
    char url[128];
    snprintf(url, sizeof url, "https://cdn.discordapp.com/wyzcord/user/ViewIcons/banner-click/%llu/0/%u.png",
        (unsigned long long)vib_user, ++count);
    viewer_open((viewer_open_fn)NATIVE_AT(vib_b, VIB_VIEWER), (viewer_map_fn)NATIVE_AT(vib_b, VIB_VIEWER_MAP),
        kept(url), "picture.png", 1024, 410, e->window, e->app);
}

static void vib_box(bx_box box, int which) {
    uint8_t *s = bx_new(box);
    if (!s) return;
    cr_put(s, BX_SIZE, 2, 1);
    cr_put(s, BX_SIZE + 8, 2, 1);
    s[BX_CURSOR] = MS_HAND;
    ms_listen(box, vib_heard, which);
}

static void *vib_banner(int which, void *args) {
    void *banner = vib_orig[which](args);
    if (!banner || !pf_full_user || !native_on("ViewIcons") || !cr_get(vib_banners, pf_full_user)) return banner;
    void *ear = NEW();
    uint8_t *s = cr_node_style(&ear);
    if (!s) return banner;
    vib_user = pf_full_user;
    s[CR_S_POSITION] = 1;
    for (int k = 0; k < 4; k++) cr_put(s, CR_S_INSET + 8 * (size_t)k, 0, 0);
    ms_node(ear, vib_box, 0);
    return ADD(banner, ear);
}
static void *vib_banner_1(void *args) { return vib_banner(0, args); }
static void *vib_banner_2(void *args) { return vib_banner(1, args); }

static void vib_install(const struct native_build *b) { vib_b = b; }

static void vib_profile_install(const struct native_build *b) {
    if (!vib_b) return;
    vib_banners = cr_table("native-view-icons.txt");
    cr_styles(vib_b, VIB_NODE_STYLE);
    if (!bx_use(vib_b, VIB_TEXT_NEW, VIB_TEXT_INTO_ANY, VIB_STYLE_DEBUG) && !ms_use(vib_b, VIB_NODE_DATA, VIB_NODE_RARE, VIB_IS_OVER) &&
        !pf_watch(b)) {
        vib_orig[0] = (vib_banner_fn)native_hook(vib_b, VIB_BANNER, (void *)vib_banner_1);
        vib_orig[1] = (vib_banner_fn)native_hook(vib_b, VIB_BANNER_2, (void *)vib_banner_2);
    }
    LOG("ViewIcons: banner %s\n", vib_orig[0] && vib_orig[1] ? "hooked" : "not hooked");
}

// The three tables work without each other: the menus need none of the profile's. The last one is
// installed first.
NATIVE_PLUGIN(view_icons, "ViewIcons", DL_BUILDS, DL_NFN, CP_NDATA, vic_install);
#undef NATIVE_PLUGINS
#define NATIVE_PLUGINS (&view_icons)
NATIVE_PLUGIN_IF(view_icons_profile, "ViewIcons", "bannerClick", PF_BUILDS, PF_NFN, PF_NDATA, vib_profile_install);
#undef NATIVE_PLUGINS
#define NATIVE_PLUGINS (&view_icons_profile)
NATIVE_PLUGIN_IF(view_icons_banner, "ViewIcons", "bannerClick", VIB_BUILDS, VIB_NFN, VIB_NDATA, vib_install);
#undef NATIVE_PLUGINS
#define NATIVE_PLUGINS (&view_icons_banner)
