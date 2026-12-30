// SPDX-License-Identifier: GPL-3.0-or-later
// Who is in voice: in the member list, DMs, friends, chat messages, popout & full profile,
// plus a rich floating hover card ("In Voice Chat") with server/channel badge and participant avatars.

#include "../../preload/native/dialog.h"
#include "../../preload/native/profile.h"
#include "native.addr.h"
#include "native.list.c"

static struct cr_table *uvc_authors;
static struct cr_table *uvc_marks;

static void uv_ear_box(bx_box box, int which) {
    uint8_t *s = bx_new(box);
    if (!s) return;
    cr_put(s, BX_SIZE, 2, 1);
    cr_put(s, BX_SIZE + 8, 2, 1);
    s[BX_CURSOR] = MS_HAND;
    ms_listen(box, uv_icon_heard, which);
}

static void *uv_chat_ear(uint64_t uid) {
    if (!ms_is_over || !ms_node_data || !ms_node_rare || !cr_node_style || !uid) return NULL;
    void *ear = NEW();
    if (!ear) return NULL;
    uint8_t *s = cr_node_style(&ear);
    if (!s) return NULL;
    s[DL_S_POSITION] = 1;
    for (int k = 0; k < 4; k++) cr_put(s, DL_S_INSET + 8 * (size_t)k, 0, 0);
    if (!ms_node(ear, uv_ear_box, uv_slot_of(uid))) return NULL;
    return ear;
}

static void *uvc_label(void *line, uint64_t message) {
    if (!native_on("UserVoiceShow")) return line;
    const char *author = cr_get(uvc_authors, message);
    if (!author || !*author) return line;
    uint64_t uid = strtoull(author, NULL, 10);
    const char *kind = cr_get(uvc_marks, uid);
    if (!kind || !*kind) return line;
    const char *icon = *kind == 'd' ? "icons/HeadphonesSlash.svg" : (*kind == 'm' ? "icons/MicrophoneSlash.svg" : "icons/VoiceNormal.svg");
    void *n = cr_icon(icon, 0xb5bac1ff);
    void *ear = uv_chat_ear(uid);
    if (ear) n = cr_add(n, ear);
    return cr_after_name(line, n);
}

static void uv_noop_click(uint32_t action) { (void)action; }

static void uv_tip_tick(void) {
    static const struct nf_data *last_cur;
    static struct timespec last_mtime;
    if (!uv_hover_id || !uv_cards) return;
    if (!native_on("UserVoiceShow")) {
        uv_hover_id = 0;
        rd_redraw(DL_VIEW);
        return;
    }
    nf_enter();
    const struct nf_data *cur = nf_get(&uv_cards->file);
    struct timespec mtime = cur ? cur->mtime : (struct timespec){0, 0};
    nf_leave();
    if (cur && (cur != last_cur || mtime.tv_sec != last_mtime.tv_sec || mtime.tv_nsec != last_mtime.tv_nsec)) {
        last_cur = cur;
        last_mtime = mtime;
        rd_redraw(DL_VIEW);
    }
}

static void uv_tip_overlay(struct ov_vec *v, void *window, void **cx) {
    if (!cx || !uv_hover_id || !uv_cards || !native_on("UserVoiceShow") || !dl_can_draw()) return;
    rd_view(DL_VIEW, cx);
    struct uv_card c;
    if (!uv_parse_card(cr_get(uv_cards, uv_hover_id), &c)) {
        uv_hover_id = 0;
        return;
    }

    // 1. Heading: "In Voice Chat"
    void *card = GAP(COL(NEW()), ZOOMED(7));
    card = ADD_FIXED(card, view_styled("In Voice Chat", 19, 0xffffffff));

    // 2. Pill: [Server Icon] Server Name  ›  [Speaker] Channel Name
    void *pill = GAP(DO(ITEMS_CENTER, ROW(NEW())), ZOOMED(5));
    if (c.srv_icon[0]) {
        void *simg = view_picture(ui_str(c.srv_icon), 16, 1);
        void *sround = DO(FLEX_NONE, F(ROUNDED, DO(OVERFLOW_HIDDEN, simg), ZOOMED(8)));
        pill = ADD_FIXED(pill, sround);
    }
    if (c.srv_name[0]) {
        pill = ADD_FIXED(pill, view_styled(ui_str(c.srv_name), 15, 0xdfe3f0ff));
        pill = ADD_FIXED(pill, view_styled("\xe2\x80\xba", 15, 0x7c8299ff));
    }
    if (fits(B, SVG_NEW_STR) && fits(B, SVG_CHILD))
        pill = ADD_FIXED(pill, cr_icon("icons/VoiceNormal.svg", 0x9aa4e8ff));
    pill = ADD_FIXED(pill, view_styled(ui_str(c.ch_name[0] ? c.ch_name : "Voice Channel"), 15, 0xc9d1f0ff));
    pill = F(ROUNDED, U(BG, pill, 0x262b42ff), ZOOMED(5));
    uint8_t *ps = cr_node_style ? cr_node_style(&pill) : NULL;
    if (ps) {
        cr_put(ps, BX_PADDING + 0, 0, ZOOMED(3));
        cr_put(ps, BX_PADDING + 8, 0, ZOOMED(8));
        cr_put(ps, BX_PADDING + 16, 0, ZOOMED(3));
        cr_put(ps, BX_PADDING + 24, 0, ZOOMED(6));
    }
    card = ADD_FIXED(card, pill);

    // 3. Participants row: [Speaker] (Avatar1)(Avatar2)... [+N]
    if (c.avatars[0]) {
        void *who = GAP(DO(ITEMS_CENTER, ROW(NEW())), ZOOMED(6));
        if (fits(B, SVG_NEW_STR) && fits(B, SVG_CHILD))
            who = ADD_FIXED(who, cr_icon("icons/VoiceNormal.svg", 0xb5bac1ff));
        void *faces = DO(FLEX_NONE, DO(ITEMS_CENTER, ROW(NEW())));
        const char *p = c.avatars;
        int k = 0;
        while (*p && k < 10) {
            while (*p == ' ') p++;
            if (!*p) break;
            const char *q = p;
            while (*q && *q != ' ') q++;
            size_t len = (size_t)(q - p);
            if (len > 0 && len < 220) {
                char url[224];
                memcpy(url, p, len);
                url[len] = 0;
                void *pic = view_picture(ui_str(url), 24, 1);
                void *round = DO(FLEX_NONE, F(ROUNDED, DO(OVERFLOW_HIDDEN, pic), ZOOMED(12)));
                round = U(BORDER_COLOR, DO(BORDER_1, round), 0x18191cff);
                if (k > 0) round = F(NODE_MARGIN_LEFT, round, -ZOOMED(6));
                faces = ADD_FIXED(faces, round);
                k++;
            }
            p = q;
        }
        who = ADD_FIXED(who, faces);
        if (c.overflow > 0) {
            char more[16];
            snprintf(more, sizeof more, "+%d", c.overflow);
            who = ADD_FIXED(who, view_styled(ui_str(more), 15, 0xb5bac1ff));
        }
        card = ADD_FIXED(card, who);
    }

    card = F(PAD, card, ZOOMED(10));
    card = U(BG, card, 0x18191cff);
    card = F(ROUNDED, card, ZOOMED(8));
    card = U(BORDER_COLOR, DO(BORDER_1, card), 0x2e3035ff);

    // Floating non-blocking overlay positioned right above (or below) the hovered voice icon
    buf wrap, any;
    uint8_t *s = bx_new(wrap);
    if (!s) return;
    s[DL_S_POSITION] = 1;
    float win[4] = {0};
    float win_w = 0, win_h = 0;
    if (window && mem_read(win, (const uint8_t *)window + RD_BOUNDS_AT, sizeof win)) {
        if (win[2] > 200 && win[2] < 20000) win_w = win[2];
        if (win[3] > 200 && win[3] < 20000) win_h = win[3];
    }
    if (win_h > 0 && uv_hover_y >= ZOOMED(115)) {
        cr_put(s, DL_S_INSET + 16, 0, win_h - uv_hover_y + ZOOMED(8));
    } else {
        float h = uv_hover_h > 0 ? uv_hover_h : ZOOMED(16);
        cr_put(s, DL_S_INSET + 0, 0, uv_hover_y + h + ZOOMED(8));
    }
    float left = uv_hover_x - ZOOMED(16);
    if (win_w > ZOOMED(300) && left > win_w - ZOOMED(280)) left = win_w - ZOOMED(280);
    if (left < ZOOMED(8)) left = ZOOMED(8);
    cr_put(s, DL_S_INSET + 24, 0, left);

    if (dl_push(wrap, "wyzcord-uv-tip", card, uv_noop_click)) return;
    CALL_OUT((into_any_fn)at(DIV_INTO_ANY), any, wrap);
    dl_vec_push(v, any);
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

static void *uv_place_pic(const char *url, float sz, float px, float py) {
    void *pic = view_picture(ui_str(url), sz, 1);
    void *round = DO(FLEX_NONE, F(ROUNDED, DO(OVERFLOW_HIDDEN, pic), ZOOMED(sz / 2.0f)));
    round = U(BORDER_COLOR, DO(BORDER_1, round), 0x222327ff);
    uint8_t *s = cr_node_style ? cr_node_style(&round) : NULL;
    if (s) {
        s[CR_S_POSITION] = 1;
        cr_put(s, CR_S_INSET + 0, 0, ZOOMED(py));
        cr_put(s, CR_S_INSET + 24, 0, ZOOMED(px));
    }
    return round;
}

// Styled "Em voz" card for the full profile, matching Phoenix's native voice popout card.
static void *uv_profile_card(size_t i, uint64_t user, const struct pf_item *it, uint32_t strong, uint32_t faint) {
    void *card = GAP(COL(NEW()), ZOOMED(10));
    card = ADD_FIXED(card, pf_text("Em voz", 32, PF_NAME_STYLE, strong));

    // Left 56x56 rounded square with participant avatars collage (up to 3)
    void *tile = DO(FLEX_NONE, DO(OVERFLOW_HIDDEN, F(ROUNDED, F(SIZE, U(BG, NEW(), 0x222327ff), ZOOMED(56)), ZOOMED(10))));
    tile = U(BORDER_COLOR, DO(BORDER_1, tile), 0x2e3036ff);
    char urls[3][224];
    int nav = 0;
    struct uv_card vc;
    if (uv_cards && uv_parse_card(cr_get(uv_cards, user), &vc) && vc.avatars[0]) {
        const char *p = vc.avatars;
        while (*p && nav < 3) {
            while (*p == ' ') p++;
            if (!*p) break;
            const char *q = p;
            while (*q && *q != ' ') q++;
            size_t len = (size_t)(q - p);
            if (len > 0 && len < sizeof urls[0]) {
                memcpy(urls[nav], p, len);
                urls[nav][len] = 0;
                nav++;
            }
            p = q;
        }
    }
    if (nav == 1) {
        tile = ADD_FIXED(tile, uv_place_pic(urls[0], 34, 11, 11));
    } else if (nav == 2) {
        tile = ADD_FIXED(tile, uv_place_pic(urls[0], 26, 6, 6));
        tile = ADD_FIXED(tile, uv_place_pic(urls[1], 26, 24, 24));
    } else if (nav >= 3) {
        tile = ADD_FIXED(tile, uv_place_pic(urls[0], 22, 8, 4));
        tile = ADD_FIXED(tile, uv_place_pic(urls[1], 22, 29, 16));
        tile = ADD_FIXED(tile, uv_place_pic(urls[2], 22, 5, 29));
    } else if (it->image[0]) {
        tile = ADD_FIXED(tile, uv_place_pic(it->image, 36, 10, 10));
    }

    // Right info: [Speaker icon] Channel name / "em Server"
    void *ch_row = GAP(DO(ITEMS_CENTER, ROW(NEW())), ZOOMED(5));
    if (fits(B, SVG_NEW_STR) && fits(B, SVG_CHILD))
        ch_row = ADD_FIXED(ch_row, cr_icon("icons/VoiceNormal.svg", strong));
    ch_row = ADD(ch_row, DO(OVERFLOW_HIDDEN, pf_text(it->text, 48, PF_NAME_STYLE, strong)));
    void *words = GAP(COL(NEW()), ZOOMED(2));
    words = ADD(words, ch_row);
    if (it->sub[0]) {
        char sub[160];
        if (!strcmp(it->sub, "Direct Messages")) snprintf(sub, sizeof sub, "Mensagens Diretas");
        else snprintf(sub, sizeof sub, "em %s", it->sub);
        words = ADD(words, pf_text(sub, 60, PF_TEXT_STYLE, faint));
    }
    void *mid = GAP(DO(ITEMS_CENTER, ROW(NEW())), ZOOMED(12));
    mid = ADD_FIXED(mid, tile);
    mid = ADD(mid, DO(OVERFLOW_HIDDEN, DO(FLEX_1, words)));
    card = ADD(card, mid);

    // Bottom full-width button to open the voice channel without joining
    if (it->command[0] && (strncmp(it->command, "channel ", 8) || pc_opens_channels())) {
        void *btn = DO(ITEMS_CENTER, ROW(NEW()));
        btn = ADD(btn, DO(FLEX_1, NEW()));
        btn = ADD_FIXED(btn, pf_text("Ir para o canal de voz", 40, PF_NAME_STYLE, strong));
        btn = ADD(btn, DO(FLEX_1, NEW()));
        btn = F(PAD, F(ROUNDED, U(BG, btn, 0x242529ff), ZOOMED(8)), ZOOMED(9));
        btn = pf_clickable(btn, i, 0);
        card = ADD(card, btn);
    }

    card = F(PAD, card, ZOOMED(12));
    card = U(BG, card, 0x161618ff);
    card = F(ROUNDED, card, ZOOMED(12));
    return U(BORDER_COLOR, DO(BORDER_1, card), 0x28292eff);
}

static void uvs_install(const struct native_build *b) {
    pf_voice_card = uv_profile_card;
    if (pf_add(b, "UserVoiceShow", "native-profile-voice.txt", PF_FULL, 0))
        fprintf(stderr, "[wyzcord] UserVoiceShow: couldn't get into the profile\n");
}

static uint64_t uv_click_id;
static float uv_click_x, uv_click_y, uv_click_w, uv_click_h;

// Intercepts left-clicks on the voice icon before the underlying DM/member/profile row sees them,
// and navigates to the voice channel with join=0 (never joins the call).
static int uv_click_event(void *window, uint8_t *event, void *app) {
    uint32_t tag;
    memcpy(&tag, event, sizeof tag);
    if ((tag != CP_TAG_MOUSE_DOWN && tag != CP_TAG_MOUSE_UP) || event[CP_MOUSE_BUTTON] != CP_LEFT) return 0;
    float at[2];
    memcpy(at, event + CP_MOUSE_AT, sizeof at);
    if (tag == CP_TAG_MOUSE_DOWN) {
        if (!uv_hover_id || !native_on("UserVoiceShow") || !uv_cards) return 0;
        float m = 4.0f;
        int inside = at[0] >= uv_hover_x - m && at[0] <= uv_hover_x + uv_hover_w + m &&
                     at[1] >= uv_hover_y - m && at[1] <= uv_hover_y + uv_hover_h + m;
        if (!inside) return 0;
        uv_click_id = uv_hover_id;
        uv_click_x = uv_hover_x;
        uv_click_y = uv_hover_y;
        uv_click_w = uv_hover_w;
        uv_click_h = uv_hover_h;
        return CP_TAKE;
    }
    if (!uv_click_id) return 0;
    uint64_t target = uv_click_id;
    uv_click_id = 0;
    float m = 10.0f;
    int inside = at[0] >= uv_click_x - m && at[0] <= uv_click_x + uv_click_w + m &&
                 at[1] >= uv_click_y - m && at[1] <= uv_click_y + uv_click_h + m;
    if (inside && uv_cards && native_on("UserVoiceShow")) {
        struct uv_card c;
        if (uv_parse_card(cr_get(uv_cards, target), &c) && c.cid && window && pc_opens_channels()) {
            uv_hover_id = 0;
            rd_redraw(DL_VIEW);
            struct pc_click go = {.window = window, .channel = c.cid};
            pc_run(&go, app);
        }
    }
    return CP_TAKE;
}

static void uvt_install(const struct native_build *b) {
    if (dl_add(b, "UserVoiceShow") || ov_on_list(b, DL_OVERLAYS, uv_tip_overlay) || cp_install(b, uv_click_event))
        fprintf(stderr, "[wyzcord] UserVoiceShow: hover tooltip card unavailable\n");
    else {
        rd_on_tick(uv_tip_tick);
        LOG("UserVoiceShow: hover tooltip card & channel jump ready\n");
    }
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
NATIVE_PLUGIN(user_voice_tip, "UserVoiceShow", DL_BUILDS, DL_NFN, CP_NDATA, uvt_install);
#undef NATIVE_PLUGINS
#define NATIVE_PLUGINS (&user_voice_tip)
