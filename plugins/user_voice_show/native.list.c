// SPDX-License-Identifier: GPL-3.0-or-later
// Parts are based on Vencord's UserVoiceShow (index.tsx), GPL-3.0-or-later,
// Copyright (c) 2023 Vendicated and contributors.
// Other parts are based on phoecord's user_voice_show.rs, GPL-3.0-or-later,
// Copyright (C) 2026 Cheterin Group. Changed for wyzcord, December 2026.
// plugin.py writes native-voice-marks.txt ("user id<TAB>on|muted|deaf") and
// native-voice-cards.txt ("id<TAB>srv_icon\x1fsrv_name\x1fch_name\x1fcid\x1favatars\x1foverflow").

#include "../../preload/native/member_list.h"
#include "../../preload/native/panel.h"

#define UV_SLOTS 1024
static struct cr_table *uvl_file;
static struct cr_table *uv_cards;
static uint64_t uv_slots[UV_SLOTS];
static int uv_nslots;

static uint64_t uv_hover_id;
static float uv_hover_x, uv_hover_y, uv_hover_w, uv_hover_h;
static int uv_hover_pressed = -1;
static uint64_t uv_asked_id;
static long long uv_asked_at;

static int uv_slot_of(uint64_t id) {
    for (int i = 0; i < uv_nslots; i++)
        if (uv_slots[i] == id) return i;
    static int next;
    int slot = uv_nslots < UV_SLOTS ? uv_nslots++ : (next++ % UV_SLOTS);
    uv_slots[slot] = id;
    return slot;
}

static uint64_t uv_slot_id(int which) {
    return which >= 0 && which < uv_nslots ? uv_slots[which] : 0;
}

struct uv_card {
    char srv_icon[256];
    char srv_name[128];
    char ch_name[128];
    uint64_t cid;
    char avatars[2400];
    int overflow;
};

static int uv_parse_card(const char *raw, struct uv_card *c) {
    if (!raw || !*raw) return 0;
    memset(c, 0, sizeof *c);
    const char *p = raw;
    char cid_s[32] = "", ov_s[16] = "";
    char *dst[] = {c->srv_icon, c->srv_name, c->ch_name, cid_s, c->avatars, ov_s};
    size_t cap[] = {sizeof c->srv_icon, sizeof c->srv_name, sizeof c->ch_name, sizeof cid_s, sizeof c->avatars, sizeof ov_s};
    for (int k = 0; k < 6 && *p; k++) {
        size_t n = strcspn(p, "\x1f");
        size_t copy = n < cap[k] - 1 ? n : cap[k] - 1;
        memcpy(dst[k], p, copy);
        dst[k][copy] = 0;
        p += n + (p[n] == '\x1f');
    }
    c->cid = strtoull(cid_s, NULL, 10);
    c->overflow = (int)strtoull(ov_s, NULL, 10);
    return c->cid != 0 || c->ch_name[0] != 0;
}

static void uv_maybe_ask_hover(uint64_t id) {
    if (!uv_cards || !id) return;
    struct uv_card c;
    const char *raw = cr_get(uv_cards, id);
    if (!uv_parse_card(raw, &c)) return;
    if (c.srv_name[0] && strcmp(c.ch_name, "Voice Channel")) return;
    long long now = wyzcord_now_ms();
    if (uv_asked_id == id && now - uv_asked_at < 30000) return;
    uv_asked_id = id;
    uv_asked_at = now;
    char cmd[48];
    snprintf(cmd, sizeof cmd, "hover %llu", (unsigned long long)id);
    panel_request("UserVoiceShow", cmd);
}

static void uv_icon_heard(int which, const struct ms_event *e) {
    uint64_t id = uv_slot_id(which);
    if (e->kind == MS_MOVE) {
        if (e->over && id) {
            int moved = (e->x - uv_hover_x > 2 || uv_hover_x - e->x > 2 || e->y - uv_hover_y > 2 || uv_hover_y - e->y > 2);
            if (uv_hover_id != id || moved) {
                uv_hover_id = id;
                uv_hover_x = e->x;
                uv_hover_y = e->y;
                uv_hover_w = e->w;
                uv_hover_h = e->h;
                uv_maybe_ask_hover(id);
                rd_redraw(DL_VIEW);
            }
        } else if (!e->over && uv_hover_id) {
            float m = 4.0f;
            int in_rect = e->mx >= uv_hover_x - m && e->mx <= uv_hover_x + uv_hover_w + m &&
                          e->my >= uv_hover_y - m && e->my <= uv_hover_y + uv_hover_h + m;
            if (!in_rect) {
                uv_hover_id = 0;
                rd_redraw(DL_VIEW);
            }
        }
        return;
    }
    if (e->kind == MS_DOWN) {
        if (e->over) uv_hover_pressed = which;
        return;
    }
    if (e->kind != MS_UP || uv_hover_pressed != which) return;
    uv_hover_pressed = -1;
    if (!e->over || !id || !uv_cards) return;
    struct uv_card c;
    if (uv_parse_card(cr_get(uv_cards, id), &c) && c.cid && e->window && pc_opens_channels()) {
        uv_hover_id = 0;
        rd_redraw(DL_VIEW);
        struct pc_click go = {.window = e->window, .channel = c.cid};
        pc_run(&go, e->app);
    }
}

static void uv_attach_icon(uint8_t *wrap_div, uint64_t id) {
    if (!wrap_div || !id) return;
    uint8_t *inter = *(uint8_t **)(wrap_div + 0x8);
    uint8_t *s = inter ? *(uint8_t **)(inter + 0x448) : NULL;
    if (s) {
        s[BX_DISPLAY] = 1;
        s[BX_ALIGN] = 4;
        s[BX_CURSOR] = MS_HAND;
    }
    if (ms_is_over) ms_listen(wrap_div, uv_icon_heard, uv_slot_of(id));
}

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
    uv_cards = cr_table("native-voice-cards.txt");
    uv_marks_watch = uvl_file;
    name_voice_icon = uv_name_icon;
    name_voice_attach = uv_attach_icon;
    if (ml_after_names(b, 2, uvl_value, uvl_draw)) fprintf(stderr, "[wyzcord] UserVoiceShow: couldn't mark names in the member list\n");
    else LOG("UserVoiceShow: in the member list, DMs and profiles\n");
}
