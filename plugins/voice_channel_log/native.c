// SPDX-License-Identifier: GPL-3.0-or-later
// VoiceChannelLog: registers the native dialog modal (dl_add) and adds a clickable "Logs de Voz"
// button in the voice panel while in a call (scoped per Discord PID).

#include "../../preload/native/dialog.h"
#include "../../preload/native/panel.h"

#define VCL_NAME "VoiceChannelLog"

static struct cr_table *vcl_panel_file;
static char vcl_channel[32];

static void vcl_open_click(int button) {
    (void)button;
    char cmd[64];
    snprintf(cmd, sizeof cmd, "open %d %s", (int)getpid(), vcl_channel);
    panel_request(VCL_NAME, cmd);
}

static void vcl_fill(struct panel_row *r) {
    cr_reload(vcl_panel_file);
    const char *cid = cr_get(vcl_panel_file, (uint64_t)getpid());
    if (!cid || !*cid) {
        vcl_channel[0] = 0;
        return;
    }
    snprintf(vcl_channel, sizeof vcl_channel, "%s", cid);
    snprintf(r->text, sizeof r->text, "Logs de Voz");
    r->rgba = 0xb5bac1ff;
    r->nbuttons = 1;
    r->icon[0] = "Clock";
    r->label[0] = "Abrir";
}

static void vcl_install(const struct native_build *b) {
    vcl_panel_file = cr_table("native-voice-channel-log.txt");
    if (dl_add(b, VCL_NAME))
        fprintf(stderr, "[wyzcord] VoiceChannelLog: couldn't attach dialog/toast overlay\n");
    if (panel_add(b, VCL_NAME, vcl_fill, vcl_open_click))
        fprintf(stderr, "[wyzcord] VoiceChannelLog: couldn't attach voice panel button\n");
    else
        LOG("VoiceChannelLog: ready (toasts + modal + voice panel)\n");
}

NATIVE_PLUGIN(voice_channel_log, VCL_NAME, DL_BUILDS, DL_NFN, 0, vcl_install);
#undef NATIVE_PLUGINS
#define NATIVE_PLUGINS (&voice_channel_log)
