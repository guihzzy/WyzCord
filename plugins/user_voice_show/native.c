// SPDX-License-Identifier: GPL-3.0-or-later
// Who is in voice: in the member list (native.list.c), in chat messages (cr_hook_icons), and
// the channel the person is in, in both the small popout and full profile.

#include "../../preload/native/profile.h"
#include "native.addr.h"
#include "native.list.c"

static struct cr_table *uvc_authors;
static struct cr_table *uvc_marks;

static void *uvc_label(void *line, uint64_t message) {
    if (!native_on("UserVoiceShow")) return line;
    const char *author = cr_get(uvc_authors, message);
    if (!author || !*author) return line;
    const char *kind = cr_get(uvc_marks, strtoull(author, NULL, 10));
    if (!kind || !*kind) return line;
    const char *icon = *kind == 'd' ? "icons/HeadphonesSlash.svg" : (*kind == 'm' ? "icons/MicrophoneSlash.svg" : "icons/VoiceNormal.svg");
    return cr_after_name(line, cr_icon(icon, 0xb5bac1ff));
}

static void uvc_install(const struct native_build *b) {
    static const int need[] = {NODE_NEW, SVG_NEW_STR, SVG_CHILD};
    for (size_t i = 0; i < sizeof need / sizeof *need; i++)
        if (!fits(B, need[i])) return;
    uvc_authors = cr_table("native-voice-authors.txt");
    uvc_marks = cr_table("native-voice-chat-marks.txt");
    cr_nodes(b, UMP_NODE_NEW, UMP_NODE_ADD, UMP_TEXT_SET, UMP_TEXT_HSLA);
    cr_styles(b, UMP_NODE_STYLE);
    if (!uvc_authors || !uvc_marks || cr_hook_icons(b, UMP_NAME, UMP_LINE, UMP_LINE2, uvc_label))
        fprintf(stderr, "[wyzcord] UserVoiceShow: couldn't hook chat names\n");
    else
        LOG("UserVoiceShow: in chat messages\n");
}

static void uvs_install(const struct native_build *b) {
    if (pf_add(b, "UserVoiceShow", "native-profile-voice.txt", PF_SMALL | PF_FULL, 0))
        fprintf(stderr, "[wyzcord] UserVoiceShow: couldn't get into the profile\n");
}

// Separate tables so one still works where another doesn't fit.
NATIVE_PLUGIN(user_voice_show, "UserVoiceShow", UVS_BUILDS, UVS_NFN, UVS_NDATA, uvl_install);
#undef NATIVE_PLUGINS
#define NATIVE_PLUGINS (&user_voice_show)
NATIVE_PLUGIN(user_voice_profile, "UserVoiceShow", PF_BUILDS, PF_NFN, PF_NDATA, uvs_install);
#undef NATIVE_PLUGINS
#define NATIVE_PLUGINS (&user_voice_profile)
NATIVE_PLUGIN(user_voice_chat, "UserVoiceShow", UMP_BUILDS, UMP_NFN, UMP_NDATA, uvc_install);
#undef NATIVE_PLUGINS
#define NATIVE_PLUGINS (&user_voice_chat)
