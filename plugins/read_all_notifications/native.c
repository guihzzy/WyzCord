// SPDX-License-Identifier: GPL-3.0-or-later
// A server-style squircle button with a checkmark icon under Home in the server list (rail.h).
// Clicking once marks all notifications as read and locks the button for 20 seconds.

#include "../../preload/native/panel.h"
#include "../../preload/native/rail.h"
#include "native.addr.h"

#define RAN_NAME "ReadAllNotifications"
#define RAN_SIZE 40
#define RAN_RADIUS 12
#define RAN_GAP 4
#define RAN_COOLDOWN_MS 20000

static struct cr_table *ran_file;
static long long ran_lock_until;

static int ran_locked(void) {
    if (wyzcord_now_ms() < ran_lock_until) return 1;
    const char *v = cr_opt(ran_file, "locked");
    return v && *v == '1';
}

static float ran_measure(uint64_t *stamp) {
    cr_reload(ran_file);
    if (!native_on(RAN_NAME)) return 0;
    *stamp = (*stamp ^ (uint64_t)(ran_locked() ? 0x5a : 0xa5)) * 0x100000001b3ull;
    return RAN_GAP + RAN_SIZE + RAN_GAP;
}

static void ran_click(void) {
    if (ran_locked()) return;
    ran_lock_until = wyzcord_now_ms() + RAN_COOLDOWN_MS;
    panel_request(RAN_NAME, "click");
}

static int ran_build(void *any, void **cx) {
    if (!native_on(RAN_NAME)) return 0;
    bx_box line, button;
    uint8_t *l = bx_row(line, 0), *s = l ? bx_row(button, 0) : NULL;
    if (!s) return 0;
    int locked = ran_locked();
    l[BX_JUSTIFY] = 4;
    bx_side(l, BX_PADDING, BX_TOP, RAN_GAP);
    bx_side(l, BX_PADDING, BX_BOTTOM, RAN_GAP);
    s[BX_JUSTIFY] = 4;
    s[BX_ALIGN] = 4;
    bx_len(s, BX_SIZE, RAN_SIZE);
    bx_len(s, BX_SIZE + 8, RAN_SIZE);
    bx_sides(s, BX_RADIUS, RAN_RADIUS);
    if (locked) {
        bx_fill(s, 0x1b1b1f88);
        bx_border(s, 1, 0xffffff14);
        bx_icon(button, "CheckmarkLarge", 0x6d6f7877, 5, cx);
    } else {
        bx_fill(s, bx_colour(cx, "background-surface-high", 0x26262bff));
        bx_icon(button, "CheckmarkLarge", bx_colour(cx, "text-default", 0xdbdee1ff), 5, cx);
        bx_click(button, "wyzcord-read-all", ran_click);
    }
    bx_add(line, button);
    bx_done(line, any);
    return 1;
}

static void ran_install(const struct native_build *b) {
    ran_file = cr_table("native-read-all.txt");
    if (rail_add(b, 1, ran_measure, ran_build)) fprintf(stderr, "[wyzcord] ReadAllNotifications: couldn't get into the server list, only in the servers' menus\n");
    else LOG("ReadAllNotifications: under Home\n");
}

NATIVE_PLUGIN(read_all_notifications, "ReadAllNotifications", RAN_BUILDS, RAN_NFN, RAN_NDATA, ran_install);
#undef NATIVE_PLUGINS
#define NATIVE_PLUGINS (&read_all_notifications)
