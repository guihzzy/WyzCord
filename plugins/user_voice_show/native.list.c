// SPDX-License-Identifier: GPL-3.0-or-later
// Parts are based on Vencord's UserVoiceShow (index.tsx), GPL-3.0-or-later,
// Copyright (c) 2023 Vendicated and contributors.
// Other parts are based on phoecord's user_voice_show.rs, GPL-3.0-or-later,
// Copyright (C) 2026 Cheterin Group. Changed for wyzcord, December 2026.
// plugin.py writes native-voice-marks.txt: "user id<TAB>on", "muted" or "deaf".

#include "../../preload/native/member_list.h"
#include "../../preload/native/panel.h"

static struct cr_table *uvl_file;

static const char *uv_name_icon(uint64_t id, int place) {
    if (!native_on("UserVoiceShow") || !uvl_file || !id) return NULL;
    if (place == PLACE_MESSAGES) return NULL;   // chat uses uvc_label (cr_hook_icons)
    const char *kind = cr_get(uvl_file, id);
    if (!kind || !*kind) return NULL;
    if (*kind == 'd') return "HeadphonesSlash";
    return *kind == 'm' ? "MicrophoneSlash" : "VoiceNormal";
}

static uint64_t uvl_value(uint64_t server, uint64_t user) {
    static int was_on;
    int on = native_on("UserVoiceShow");
    (void)server;
    if (on && !was_on) panel_request("UserVoiceShow", "marks");   // the file is as old as the switch
    was_on = on;
    if (orig_name_render && platforms_on()) return 0;   // already drawn beside DisplayName
    const char *kind = on ? cr_get(uvl_file, user) : NULL;
    if (!kind) return 0;
    if (*kind == 'd') return 3;
    return *kind == 'm' ? 2 : 1;
}

static void *uvl_draw(uint64_t value, void **cx) {
    static const char *const ICON[] = {"icons/VoiceNormal.svg", "icons/MicrophoneSlash.svg", "icons/HeadphonesSlash.svg"};
    return ml_icon(ICON[value - 1], bx_colour(cx, "icon-subtle", 0xb5bac1ff), 16);
}

static void uvl_install(const struct native_build *b) {
    uvl_file = cr_table("native-voice-marks.txt");
    uv_marks_watch = uvl_file;
    name_voice_icon = uv_name_icon;
    if (ml_after_names(b, 2, uvl_value, uvl_draw)) fprintf(stderr, "[wyzcord] UserVoiceShow: couldn't mark names in the member list\n");
    else LOG("UserVoiceShow: in the member list, DMs and profiles\n");
}
