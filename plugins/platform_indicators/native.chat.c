// SPDX-License-Identifier: GPL-3.0-or-later
// Icons after names in message headers (the "messages" switch), as chat_rows.h's header labels.

// The author comes from native-platform-authors.txt ("message id<TAB>user id"; none for bots and
// wyzcord). A row keeps the icons of the moment it was built.

#include "../../preload/native/chat_rows.h"

// The same rows as plugins/user_messages_pronouns/native.addr.h (a test checks they match)
enum {
    PIC_NAME,
    PIC_NODE_NEW,
    PIC_NODE_ADD,
    PIC_TEXT_SET,
    PIC_TEXT_HSLA,
    PIC_NODE_STYLE,
    PIC_LINE,
    PIC_LINE2,
    PIC_NFN
};
enum {
    PIC_NDATA
};

static const struct native_build PIC_BUILDS[] = {
#if NATIVE_LINUX
    {"2.0.101989",
        .fn = {
            [PIC_NAME] = {0xe712526, 0x40, 0x2f30bd423b6ce8d7},
            [PIC_NODE_NEW] = {0x14fedf60, 0x40, 0xa73426692cefa81d},
            [PIC_NODE_ADD] = {0x10946cc5, 0x40, 0x6580787bf9793818},
            [PIC_TEXT_SET] = {0x1094708a, 0x40, 0x3f97a8198c2b950d},
            [PIC_TEXT_HSLA] = {0x13f9a722, 0x40, 0x9b075d1c2d9b4743},
            [PIC_NODE_STYLE] = {0xb1079c2, 0x7a, 0x0cbba21df3cd5971},
            [PIC_LINE] = {0xe713324, 0x40, 0xee9db2d12a774f4b},
            [PIC_LINE2] = {0xe71317a, 0x40, 0xb91ee04ba07ba254},
        },
        .start = {
            [PIC_NAME] = START(0x55, 0x41, 0x57, 0x41, 0x56, 0x41, 0x55, 0x41, 0x54, 0x53, 0x48, 0x81, 0xec, 0x98, 0x02, 0x00, 0x00),
            [PIC_LINE] = START(0x55, 0x41, 0x57, 0x41, 0x56, 0x41, 0x55, 0x41, 0x54, 0x53, 0x48, 0x83, 0xec, 0x78),   // push rbp, r15, r14, r13, r12, rbx; sub rsp, 0x78
            [PIC_LINE2] = START(0x55, 0x41, 0x57, 0x41, 0x56, 0x41, 0x55, 0x41, 0x54, 0x53, 0x48, 0x83, 0xec, 0x68),   // push rbp, r15, r14, r13, r12, rbx; sub rsp, 0x68
        }},
    {"2.0.102170", .fn = {
                       [PIC_NAME] = {0xe712866, 0x40, 0x2f30bd423b6ce8d7},
                       [PIC_NODE_NEW] = {0x14fee2a0, 0x40, 0xa73426692cefa81d},
                       [PIC_NODE_ADD] = {0x10947005, 0x40, 0x8632e6e6711bc43f},
                       [PIC_TEXT_SET] = {0x109473ca, 0x40, 0x3f97a8198c2b950d},
                       [PIC_TEXT_HSLA] = {0x13f9aa62, 0x40, 0xede408d6b73a25b8},
                       [PIC_NODE_STYLE] = {0xb107d02, 0x7a, 0xfbdeebf5bc4e650e},
                       [PIC_LINE] = {0xe713664, 0x40, 0x11a53ee0bb1bbff3},
                       [PIC_LINE2] = {0xe7134ba, 0x40, 0xa783932b56879c89},
                   },
        .start = {
            [PIC_NAME] = START(0x55, 0x41, 0x57, 0x41, 0x56, 0x41, 0x55, 0x41, 0x54, 0x53, 0x48, 0x81, 0xec, 0x98, 0x02, 0x00, 0x00),
            [PIC_LINE] = START(0x55, 0x41, 0x57, 0x41, 0x56, 0x41, 0x55, 0x41, 0x54, 0x53, 0x48, 0x83, 0xec, 0x78),   // push rbp, r15, r14, r13, r12, rbx; sub rsp, 0x78
            [PIC_LINE2] = START(0x55, 0x41, 0x57, 0x41, 0x56, 0x41, 0x55, 0x41, 0x54, 0x53, 0x48, 0x83, 0xec, 0x68),   // push rbp, r15, r14, r13, r12, rbx; sub rsp, 0x68
        }},
    {"2.0.102204", .fn = {
                       [PIC_NAME] = {0xe714826, 0x40, 0x2f30bd423b6ce8d7},
                       [PIC_NODE_NEW] = {0x14ff78f0, 0x40, 0xa73426692cefa81d},
                       [PIC_NODE_ADD] = {0x1094d345, 0x40, 0xd2abb22ae3b1ab0c},
                       [PIC_TEXT_SET] = {0x1094d70a, 0x40, 0x3f97a8198c2b950d},
                       [PIC_TEXT_HSLA] = {0x13fa40e2, 0x40, 0x0776c8a466aa7b02},
                       [PIC_NODE_STYLE] = {0xb109cc2, 0x7a, 0x57b2ca4ab89491df},
                       [PIC_LINE] = {0xe715624, 0x40, 0x3c74a03d11e6115e},
                       [PIC_LINE2] = {0xe71547a, 0x40, 0x7f59c3f32dff1974},
                   },
        .start = {
            [PIC_NAME] = START(0x55, 0x41, 0x57, 0x41, 0x56, 0x41, 0x55, 0x41, 0x54, 0x53, 0x48, 0x81, 0xec, 0x98, 0x02, 0x00, 0x00),
            [PIC_LINE] = START(0x55, 0x41, 0x57, 0x41, 0x56, 0x41, 0x55, 0x41, 0x54, 0x53, 0x48, 0x83, 0xec, 0x78),   // push rbp, r15, r14, r13, r12, rbx; sub rsp, 0x78
            [PIC_LINE2] = START(0x55, 0x41, 0x57, 0x41, 0x56, 0x41, 0x55, 0x41, 0x54, 0x53, 0x48, 0x83, 0xec, 0x68),   // push rbp, r15, r14, r13, r12, rbx; sub rsp, 0x68
        }},
#elif NATIVE_WINDOWS
    {"2.0.101989",
        .fn = {
            [PIC_NAME] = {0x5f09d35, 0x40, 0x6319c2d977aa87fa},
            [PIC_NODE_NEW] = {0xaf97d60, 0x40, 0x3bc2fe7ee96c7dc8},
            [PIC_NODE_ADD] = {0x7726ae9, 0x40, 0x5e4bbf6f98442a78},
            [PIC_TEXT_SET] = {0x772706e, 0x40, 0x7ef169944164316e},
            [PIC_TEXT_HSLA] = {0xa0600fb, 0x40, 0xb9f81fb719d00734},
            [PIC_NODE_STYLE] = {0x7947d3f, 0x7d, 0x3ae37d0a47d64b44},
            [PIC_LINE] = {0x5f0b874, 0x40, 0x99595709c8a401a0},
            [PIC_LINE2] = {0x5f0b5aa, 0x40, 0x99595709c8a401a0},
        },
        .start = {
            [PIC_NAME] = START(0x55, 0x41, 0x57, 0x41, 0x56, 0x41, 0x55, 0x41, 0x54, 0x56, 0x57, 0x53, 0x48, 0x81, 0xec, 0xe8, 0x02, 0x00, 0x00),
            [PIC_LINE] = START(0x55, 0x41, 0x57, 0x41, 0x56, 0x56, 0x57, 0x53, 0x48, 0x81, 0xec, 0xb8, 0x00, 0x00, 0x00),   // push rbp, r15, r14, rsi, rdi, rbx; sub rsp, 0xb8
            [PIC_LINE2] = START(0x55, 0x41, 0x57, 0x41, 0x56, 0x56, 0x57, 0x53, 0x48, 0x81, 0xec, 0xb8, 0x00, 0x00, 0x00),   // push rbp, r15, r14, rsi, rdi, rbx; sub rsp, 0xb8
        }},
    {"2.0.102170", .fn = {
                       [PIC_NAME] = {0x5f09d35, 0x40, 0x6319c2d977aa87fa},
                       [PIC_NODE_NEW] = {0xaf97d60, 0x40, 0x3bc2fe7ee96c7dc8},
                       [PIC_NODE_ADD] = {0x7726ae9, 0x40, 0x5e4bbf6f98442a78},
                       [PIC_TEXT_SET] = {0x772706e, 0x40, 0x7ef169944164316e},
                       [PIC_TEXT_HSLA] = {0xa0600fb, 0x40, 0xb9f81fb719d00734},
                       [PIC_NODE_STYLE] = {0x7947d3f, 0x7d, 0xd9200f3f07180cbc},
                       [PIC_LINE] = {0x5f0b874, 0x40, 0x99595709c8a401a0},
                       [PIC_LINE2] = {0x5f0b5aa, 0x40, 0x99595709c8a401a0},
                   },
        .start = {
            [PIC_NAME] = START(0x55, 0x41, 0x57, 0x41, 0x56, 0x41, 0x55, 0x41, 0x54, 0x56, 0x57, 0x53, 0x48, 0x81, 0xec, 0xe8, 0x02, 0x00, 0x00),
            [PIC_LINE] = START(0x55, 0x41, 0x57, 0x41, 0x56, 0x56, 0x57, 0x53, 0x48, 0x81, 0xec, 0xb8, 0x00, 0x00, 0x00),   // push rbp, r15, r14, rsi, rdi, rbx; sub rsp, 0xb8
            [PIC_LINE2] = START(0x55, 0x41, 0x57, 0x41, 0x56, 0x56, 0x57, 0x53, 0x48, 0x81, 0xec, 0xb8, 0x00, 0x00, 0x00),   // push rbp, r15, r14, rsi, rdi, rbx; sub rsp, 0xb8
        }},
#elif NATIVE_MAC
    {"2.0.101989",
        .fn = {
            [PIC_NAME] = {0x103ae4b88, 0x40, 0x898e4f4e5fc2d201},
            [PIC_NODE_NEW] = {0x109cec8a0, 0x40, 0x111ed971e538fa15},
            [PIC_NODE_ADD] = {0x105d39c08, 0x40, 0xc912413243726f0f},
            [PIC_TEXT_SET] = {0x1054f3fe4, 0x40, 0x9f74ed5e191cafef},
            [PIC_TEXT_HSLA] = {0x1091cff18, 0x40, 0xff4fe06110012841},
            [PIC_NODE_STYLE] = {0x105e987a0, 0x9c, 0x8de5ce92f50e181c},
            [PIC_LINE] = {0x103ae5724, 0x40, 0x69e4d206d7ad91bd},
            [PIC_LINE2] = {0x103ae55ac, 0x40, 0x6e47c288e0154dd3},
        },
        .start = {
            [PIC_NAME] = START(A64(0x6db923e9), A64(0xa9016ffc), A64(0xa90267fa), A64(0xa9035ff8)),
            [PIC_LINE] = START(A64(0xd10303ff), A64(0x6d0723e9), A64(0xa9085ff8), A64(0xa90957f6)),   // sub sp, #0xc0; stp d9, d8 / x24, x23 / x22, x21
            [PIC_LINE2] = START(A64(0xd102c3ff), A64(0x6d0623e9), A64(0xa9075ff8), A64(0xa90857f6)),   // sub sp, #0xb0; stp d9, d8 / x24, x23 / x22, x21
        }},
    {"2.0.102170", .fn = {
                       [PIC_NAME] = {0x103ae4b88, 0x40, 0x898e4f4e5fc2d201},
                       [PIC_NODE_NEW] = {0x109cec8a0, 0x40, 0x111ed971e538fa15},
                       [PIC_NODE_ADD] = {0x105d39c08, 0x40, 0xc912413243726f0f},
                       [PIC_TEXT_SET] = {0x1054f3fe4, 0x40, 0x9f74ed5e191cafef},
                       [PIC_TEXT_HSLA] = {0x1091cff18, 0x40, 0xff4fe06110012841},
                       [PIC_NODE_STYLE] = {0x105e987a0, 0x9c, 0xbd1174aff46e6498},
                       [PIC_LINE] = {0x103ae5724, 0x40, 0xcc0f7a1a7dc5de15},
                       [PIC_LINE2] = {0x103ae55ac, 0x40, 0x3c89fd09a1443a03},
                   },
        .start = {
            [PIC_NAME] = START(A64(0x6db923e9), A64(0xa9016ffc), A64(0xa90267fa), A64(0xa9035ff8)),
            [PIC_LINE] = START(A64(0xd10303ff), A64(0x6d0723e9), A64(0xa9085ff8), A64(0xa90957f6)),   // sub sp, #0xc0; stp d9, d8 / x24, x23 / x22, x21
            [PIC_LINE2] = START(A64(0xd102c3ff), A64(0x6d0623e9), A64(0xa9075ff8), A64(0xa90857f6)),   // sub sp, #0xb0; stp d9, d8 / x24, x23 / x22, x21
        }},
#endif
    {0},
};

static struct cr_table *pic_authors;

static void *pic_label(void *line, uint64_t message) {
    if (!platforms_on() || !place_on(PLACE_MESSAGES)) return line;
    const char *author = cr_get(pic_authors, message);
    if (!author || !*author) return line;
    struct devices d = devices_for(strtoull(author, NULL, 10));
    static const char *const PATH[NDEVICES] = {"icons/Screen.svg", "icons/MobilePhone.svg", "icons/GlobeEarth.svg",
        "icons/GameController.svg"};
    for (int k = 0; k < NDEVICES; k++)
        if (d.rgba[k]) line = cr_after_name(line, cr_icon(PATH[k], d.rgba[k]));
    return line;
}

// Phoenix's lists keep finished rows until its theme gets a new number (as in QuickCSS). Switched on or
// off, the names in them are drawn again, and again on the next two ticks: the devices may come after the switch.
#define NAMES_AGAIN 3
static void *names_app;
static void names_tick(void) {
    static int was = -1, left;
    int on = platforms_on() && place_on(PLACE_LIST);
    if (was >= 0 && on != was) left = NAMES_AGAIN;
    was = on;
    if (!left) return;
    left--;
    friend_rows_sync(on);
    ((uint32_t (*)(void *, void *))at(SYNC_THEMES))(NULL, names_app);
    ((void (*)(void *))at(REFRESH))(names_app);
    for (int i = 0; i < RD_MAX_VIEWS; i++) rd_redraw(i);   // wakes Phoenix
}
static void platforms_sync_tick(void) {
    static const struct nf_data *last_cur, *last_uv;
    static struct timespec last_mtime, last_uv_mtime;
    if (!names_app) return;
    int redraw = 0;
    if (platforms_on()) {
        nf_enter();
        const struct nf_data *cur = nf_get(&platforms_file);
        struct timespec mtime = cur ? cur->mtime : (struct timespec){0, 0};
        nf_leave();
        if (cur && (cur != last_cur || mtime.tv_sec != last_mtime.tv_sec || mtime.tv_nsec != last_mtime.tv_nsec)) {
            last_cur = cur;
            last_mtime = mtime;
            if (place_on(PLACE_LIST) || place_on(PLACE_MESSAGES)) redraw = 1;
        }
    }
    if (uv_marks_watch && plugin_on("UserVoiceShow")) {
        nf_enter();
        const struct nf_data *cur = nf_get(&uv_marks_watch->file);
        struct timespec mtime = cur ? cur->mtime : (struct timespec){0, 0};
        nf_leave();
        if (cur && (cur != last_uv || mtime.tv_sec != last_uv_mtime.tv_sec || mtime.tv_nsec != last_uv_mtime.tv_nsec)) {
            last_uv = cur;
            last_uv_mtime = mtime;
            redraw = 1;
        }
    }
    if (!redraw) return;
    friend_rows_sync((platforms_on() && place_on(PLACE_LIST)) || plugin_on("UserVoiceShow"));
    ((uint32_t (*)(void *, void *))at(SYNC_THEMES))(NULL, names_app);
    ((void (*)(void *))at(REFRESH))(names_app);
    for (int i = 0; i < RD_MAX_VIEWS; i++) rd_redraw(i);
}
static void names_watch(void *app) {
    static int state;
    names_app = app;
    if (state) return;
    state = 1;
    if (!fits(B, SYNC_THEMES) || !fits(B, REFRESH) || !fits(B, APP_NOTIFY)) return;
    rd_set_notify(at(APP_NOTIFY));
    rd_start();
    rd_on_tick(names_tick);
    rd_on_tick(platforms_sync_tick);
}

static void pic_install(void) {
    static const int need[] = {NODE_NEW, SVG_NEW_STR, SVG_CHILD};
    for (size_t i = 0; i < sizeof need / sizeof *need; i++)
        if (!fits(B, need[i])) {
            LOG("platforms: no icons in chat (function %d isn't there on this build)\n", need[i]);
            return;
        }
    static struct native_plugin pic = {"PlatformIndicators", PIC_BUILDS, PIC_NFN, PIC_NDATA, NULL, NULL, NULL, NULL};
    const struct native_build *b = native_entry(PIC_BUILDS);
    if (!b || native_misfit(&pic, b) >= 0) {
        LOG("platforms: no icons in chat (the header's name producer isn't the one known)\n");
        return;
    }
    pic_authors = cr_table("native-platform-authors.txt");
    cr_nodes(b, PIC_NODE_NEW, PIC_NODE_ADD, PIC_TEXT_SET, PIC_TEXT_HSLA);
    cr_styles(b, PIC_NODE_STYLE);
    if (!pic_authors || cr_hook_icons(b, PIC_NAME, PIC_LINE, PIC_LINE2, pic_label)) fprintf(stderr, "[wyzcord] platforms: couldn't hook chat names\n");
    else LOG("platforms: icons after names in chat\n");
}
