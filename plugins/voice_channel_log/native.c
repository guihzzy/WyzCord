// SPDX-License-Identifier: GPL-3.0-or-later
// VoiceChannelLog: registers the native dialog modal (dl_add); header button and floating
// Equicord-2 style toasts are drawn in dialog.h's overlay list (scoped per Discord PID).

#include "../../preload/native/dialog.h"

#define VCL_NAME "VoiceChannelLog"

static void vcl_install(const struct native_build *b) {
    if (dl_add(b, VCL_NAME))
        fprintf(stderr, "[wyzcord] VoiceChannelLog: couldn't attach dialog/toast/header overlay\n");
    else
        LOG("VoiceChannelLog: ready (header button + toasts + modal)\n");
}

NATIVE_PLUGIN(voice_channel_log, VCL_NAME, DL_BUILDS, DL_NFN, 0, vcl_install);
#undef NATIVE_PLUGINS
#define NATIVE_PLUGINS (&voice_channel_log)
