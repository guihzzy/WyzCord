// SPDX-License-Identifier: GPL-3.0-or-later
// wyzcord's own svgs, served in place of a made-up path or an icon Phoenix rarely uses

static int svg_hooked;
#define PLUG_ICON "ExperimentalPineappleHouse"
#define LOGO_PATH "wyzcord/logo.svg"   // made up: the svg hook serves LOGO_SVG for it
static const char PLUG_SVG[] =
    "<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"24\" height=\"24\" viewBox=\"0 0 24 24\">"
    "<path fill=\"#000\" d=\"M8 2a1 1 0 0 1 1 1v4h6V3a1 1 0 1 1 2 0v4h1.5A1.5 1.5 0 0 1 20 8.5V11a7 7 0 0 1-6 6.93"
    "V20a2 2 0 0 1-2 2h-1a1 1 0 1 1 0-2h1v-2.07A7 7 0 0 1 4 11V8.5A1.5 1.5 0 0 1 5.5 7H7V3a1 1 0 0 1 1-1z\"/></svg>";
#include "logo.h"
struct str {
    const char *p;
    size_t n;
};

// its skip icons are the 10 second ones
#define PREV_ICON "ExperimentalLootbox"
#define NEXT_ICON "ExperimentalCouch"
#define SHUFFLE_ICON "ExperimentalLfg"
#define REPEAT_ICON "ExperimentalLfgLock"
#define REPEAT_ONE_ICON "ExperimentalMythic"
#define KEYBOARD_OFF_ICON "ExperimentalSnowflake"
#define CONTROLLER_OFF_ICON "ExperimentalEpic"
#define MEDIA_SVG(body) "<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"24\" height=\"24\" viewBox=\"0 0 24 24\">" body "</svg>"
#define MEDIA_LINES(d) "<path fill=\"none\" stroke=\"#000\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" d=\"" d "\"/>"
#define REPEAT_LINES "M4 11V9.5A3.5 3.5 0 0 1 7.5 6H19M16 3l3 3-3 3M20 13v1.5a3.5 3.5 0 0 1-3.5 3.5H5M8 15l-3 3 3 3"
static const struct {
    const char *name, *svg;
} MEDIA_ICONS[] = {
    {PREV_ICON, MEDIA_SVG("<path fill=\"#000\" d=\"M5 6a1 1 0 0 1 2 0v4.9l10.4-5.7A1.1 1.1 0 0 1 19 6.1v11.8a1.1 1.1 0 0 1-1.6.9L7 13.1V18a1 1 0 1 1-2 0z\"/>")},
    {NEXT_ICON, MEDIA_SVG("<path fill=\"#000\" d=\"M19 6a1 1 0 0 0-2 0v4.9L6.6 5.2A1.1 1.1 0 0 0 5 6.1v11.8a1.1 1.1 0 0 0 1.6.9L17 13.1V18a1 1 0 1 0 2 0z\"/>")},
    {SHUFFLE_ICON, MEDIA_SVG(MEDIA_LINES("M3 7h2.5C11 7 11 17 16.5 17H20M3 17h2.5c1.7 0 2.9-1 3.8-2.3M12.7 9.3C13.6 8 14.8 7 16.5 7H20M17.5 4l3 3-3 3M17.5 14l3 3-3 3"))},
    {REPEAT_ICON, MEDIA_SVG(MEDIA_LINES(REPEAT_LINES))},
    {REPEAT_ONE_ICON, MEDIA_SVG(MEDIA_LINES(REPEAT_LINES "M11 11l1.5-1v4.5"))},
    // the keys are holes; each half ends beside the line
    {KEYBOARD_OFF_ICON, MEDIA_SVG("<path fill=\"#000\" fill-rule=\"evenodd\" d=\"M4 5h11.6L2 18.6V7a2 2 0 0 1 2-2zM5 8v2h2V8zM9 8v2h1.6l.4-.4V8zM5 12v2h1.6l.4-.4V12z\"/>"
                                  "<path fill=\"#000\" fill-rule=\"evenodd\" d=\"M21.4 5.6c.4.4.6.9.6 1.4v10a2 2 0 0 1-2 2H8zM17 12v2h2v-2zM12 15v1h4v-1z\"/>" MEDIA_LINES("M21 3L3 21"))},
    {CONTROLLER_OFF_ICON, MEDIA_SVG("<mask id=\"m\"><path fill=\"#fff\" d=\"M0 0h24v24H0z\"/><path stroke=\"#000\" stroke-width=\"6\" d=\"M24 0 0 24\"/></mask>"
                                    "<path mask=\"url(#m)\" fill=\"#000\" fill-rule=\"evenodd\" d=\"M7 5h10a5 5 0 0 1 4.9 4.2l1 6.4a2.9 2.9 0 0 1-5 2.4l-2.2-2.5H8.3L6.1 18"
                                    "a2.9 2.9 0 0 1-5-2.4l1-6.4A5 5 0 0 1 7 5zM7 7.6v1.6H5.4v1.7H7v1.6h1.7v-1.6h1.6V9.2H8.7V7.6zM15.2 7.4a1.2 1.2 0 1 0 0 2.4 1.2 1.2 0 0 0 0-2.4z"
                                    "M17.9 10.2a1.2 1.2 0 1 0 0 2.4 1.2 1.2 0 0 0 0-2.4z\"/>" MEDIA_LINES("M21 3 3 21"))},
    // PlatformIndicators SVGs from Equicord-2
    {"Screen", MEDIA_SVG("<path fill=\"#000\" d=\"M4 2.5c-1.103 0-2 .897-2 2v11c0 1.104.897 2 2 2h7v2H7v2h10v-2h-4v-2h7c1.103 0 2-.896 2-2v-11c0-1.103-.897-2-2-2H4Zm16 2v9H4v-9h16Z\"/>")},
    {"MobilePhone", "<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"24\" height=\"24\" viewBox=\"-250 0 1500 1500\"><path fill=\"#000\" d=\"M 187 0 L 813 0 C 916.277 0 1000 83.723 1000 187 L 1000 1313 C 1000 1416.277 916.277 1500 813 1500 L 187 1500 C 83.723 1500 0 1416.277 0 1313 L 0 187 C 0 83.723 83.723 0 187 0 Z M 125 1000 L 875 1000 L 875 250 L 125 250 Z M 500 1125 C 430.964 1125 375 1180.964 375 1250 C 375 1319.036 430.964 1375 500 1375 C 569.036 1375 625 1319.036 625 1250 C 625 1180.964 569.036 1125 500 1125 Z\"/></svg>"},
    {"GlobeEarth", MEDIA_SVG("<path fill=\"#000\" d=\"M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2Zm-1 17.93c-3.95-.49-7-3.85-7-7.93 0-.62.08-1.21.21-1.79L9 15v1c0 1.1.9 2 2 2v1.93Zm6.9-2.54c-.26-.81-1-1.39-1.9-1.39h-1v-3c0-.55-.45-1-1-1H8v-2h2c.55 0 1-.45 1-1V7h2c1.1 0 2-.9 2-2v-.41c2.93 1.19 5 4.06 5 7.41 0 2.08-.8 3.97-2.1 5.39Z\"/>")},
    {"GameController", MEDIA_SVG("<path fill=\"#000\" d=\"M3.06 20.4q-1.53 0-2.37-1.065T.06 16.74l1.26-9q.27-1.8 1.605-2.97T6.06 3.6h11.88q1.8 0 3.135 1.17t1.605 2.97l1.26 9q.21 1.53-.63 2.595T20.94 20.4q-.63 0-1.17-.225T18.78 19.5l-2.7-2.7H7.92l-2.7 2.7q-.45.45-.99.675t-1.17.225Zm14.94-7.2q.51 0 .855-.345T19.2 12q0-.51-.345-.855T18 10.8q-.51 0-.855.345T16.8 12q0 .51.345.855T18 13.2Zm-2.4-3.6q.51 0 .855-.345T16.8 8.4q0-.51-.345-.855T15.6 7.2q-.51 0-.855.345T14.4 8.4q0 .51.345.855T15.6 9.6ZM6.9 13.2h1.8v-2.1h2.1v-1.8h-2.1v-2.1h-1.8v2.1h-2.1v1.8h2.1v2.1Z\"/>")},
};

static const struct str *our_svg(const char *p, size_t n) {
    static const char plug[] = "icons/" PLUG_ICON ".svg";
    static const struct str PLUG = {PLUG_SVG, sizeof PLUG_SVG - 1}, LOGO = {LOGO_SVG, sizeof LOGO_SVG - 1};
    if (n == sizeof plug - 1 && !memcmp(p, plug, n)) return &PLUG;
    if (n == sizeof LOGO_PATH - 1 && !memcmp(p, LOGO_PATH, n)) return &LOGO;
    static struct str media;   // UI thread only
    for (size_t i = 0; i < sizeof MEDIA_ICONS / sizeof *MEDIA_ICONS; i++) {
        size_t k = strlen(MEDIA_ICONS[i].name);
        if (n != k + 10 || memcmp(p, "icons/", 6) || memcmp(p + 6, MEDIA_ICONS[i].name, k) || memcmp(p + 6 + k, ".svg", 4)) continue;
        media = (struct str){MEDIA_ICONS[i].svg, strlen(MEDIA_ICONS[i].svg)};
        return &media;
    }
    return NULL;
}
#ifdef _WIN32
#include "../../windows/native_win.h"   // gpui's arguments differ there
#else
typedef struct str (*str_of_fn)(const void *shared);
#ifndef __APPLE__   // macOS: its render takes the svg bytes in registers, see macos/native_mac.c
typedef void *(*svg_render_fn)(void *out, void **args);
static svg_render_fn orig_svg_render;

static void *svg_render_hook(void *out, void **args) {
    struct str path = ((str_of_fn)at(STR_OF))(args[1]);
    const struct str *bytes = our_svg(path.p, path.n);
    if (!bytes) return orig_svg_render(out, args);
    void *saved = args[2];
    args[2] = (void *)bytes;   // Some(&[u8]): render these, load nothing
    void *r = orig_svg_render(out, args);
    args[2] = saved;
    return r;
}

static const uint8_t SVG_RENDER_START[16] = {
    0x41,
    0x57,
    0x41,
    0x56,
    0x41,
    0x55,
    0x41,
    0x54,
    0x53,
    0x48,
    0x83,
    0xec,
    0x50,
    0x48,
    0x89,
    0xfb,
};
#define SVG_DETOUR svg_render_hook
#endif
#endif
