// SPDX-License-Identifier: GPL-3.0-or-later
// Parts are based on Vencord's CallTimer (index.tsx) and its formatDuration (utils/text.ts),
// GPL-3.0-or-later,
// Copyright (c) 2022 Vendicated and contributors. Changed for wyzcord, December 2026.
// A row in the user panel with how long you've been in the voice call. plugin.py writes
// native-call-timer.txt:
// @since<TAB>Unix ms you joined (empty: not in a call)
// @format<TAB>stopwatch | human   ("1d 02:03:04" / "1d 2h 3m 4s")

#include "../../preload/native/panel.h"
#include "native.addr.h"

static struct cr_table *ct_file;

static void ct_format(char *out, size_t n, long long ms, int human) {
    long long days = ms / 86400000, hours = ms % 86400000 / 3600000;
    long long minutes = ms % 3600000 / 60000, seconds = ms % 60000 / 1000;
    char day[24] = "";
    if (days) snprintf(day, sizeof day, "%lldd ", days);
    if (human) {
        if (days || hours) snprintf(out, n, "%s%lldh %lldm %llds", day, hours, minutes, seconds);
        else if (minutes) snprintf(out, n, "%lldm %llds", minutes, seconds);
        else snprintf(out, n, "%llds", seconds);
    } else if (days || hours) {
        snprintf(out, n, "%s%02lld:%02lld:%02lld", day, hours, minutes, seconds);
    } else {
        snprintf(out, n, "%02lld:%02lld", minutes, seconds);
    }
}

static void ct_fill(struct panel_row *r) {
    cr_reload(ct_file);
    const char *since = cr_opt(ct_file, "since");
    if (!since || !*since) return;
    long long ms = rd_wall_ms() - (long long)strtoull(since, NULL, 10);
    if (ms < 0) ms = 0;
    const char *format = cr_opt(ct_file, "format");
    char t[64];
    ct_format(t, sizeof t, ms, format && !strcmp(format, "human"));
    snprintf(r->text, sizeof r->text, "In voice for %s", t);
    r->rgba = 0x23a55aff;
}

static void ct_install(const struct native_build *b) {
    ct_file = cr_table("native-call-timer.txt");
    if (panel_add(b, "CallTimer", ct_fill, NULL)) fprintf(stderr, "[wyzcord] CallTimer: couldn't get into the user panel, off\n");
    else LOG("CallTimer: in the user panel\n");
}

#if NATIVE_WINDOWS
enum { CTV_VOICE_VEC, CTV_NFN };
static const struct native_build CTV_BUILDS[] = {
    {"2.0.101989",
     .fn = {
        [CTV_VOICE_VEC] = {0x11cf49e7, 0x40, 0x77800974f4894ad2},
     },
     .start = {
        [CTV_VOICE_VEC] = START(0x55, 0x41, 0x57, 0x41, 0x56, 0x41, 0x55, 0x41, 0x54, 0x56, 0x57, 0x53, 0x48, 0x81, 0xec, 0x08, 0x02, 0x00, 0x00),
     }},
    {"2.0.102170",
     .fn = {
        [CTV_VOICE_VEC] = {0x11cfa297, 0x40, 0x77800974f4894ad2},
     },
     .start = {
        [CTV_VOICE_VEC] = START(0x55, 0x41, 0x57, 0x41, 0x56, 0x41, 0x55, 0x41, 0x54, 0x56, 0x57, 0x53, 0x48, 0x81, 0xec, 0x08, 0x02, 0x00, 0x00),
     }},
    {0},
};
static void ctv_install(const struct native_build *b) { panel_voice_hook(b, CTV_VOICE_VEC); }
#endif

NATIVE_PLUGIN(call_timer, "CallTimer", CT_BUILDS, CT_NFN, CT_NDATA, ct_install);
#undef NATIVE_PLUGINS
#define NATIVE_PLUGINS (&call_timer)
#if NATIVE_WINDOWS
NATIVE_PLUGIN(call_timer_voice_pos, "CallTimer", CTV_BUILDS, CTV_NFN, 0, ctv_install);
#undef NATIVE_PLUGINS
#define NATIVE_PLUGINS (&call_timer_voice_pos)
#endif
