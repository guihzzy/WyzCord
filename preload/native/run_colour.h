// SPDX-License-Identifier: GPL-3.0-or-later
// The colour of a piece of a message's text, asked for each time its row is drawn. The text itself is prepared once and
// kept, also when the theme changes.

// rc_hook(b, i) hooks MLOG_COLOR of message_logger/native.addr.h: color(out Hsla, colours, flags, &normal, &style), the
// colours being the theme's (theme.h). A style's own colour is an Option<u32> 0xRRGGBB: its top byte is free for a mark
// of ours, which says at the draw whose colour it is.
#ifndef WYZCORD_RUN_COLOUR_H
#define WYZCORD_RUN_COLOUR_H

#define RC_STYLE 0x60
#define RC_TAG_AT 0x20
#define RC_RGB_AT 0x24
#define RC_MARK 0xff000000u
#define RC_ROLE 0x5d000000u    // RoleColorEverywhere's; MessageLogger has 0x5a to 0x5c

typedef void *(*rc_fn)(float *out, const void *colours, const void *flags, const float *normal, const uint8_t *style);
static rc_fn rc_orig;
static rc_fn rc_log_cb;                                                                      // MessageLogger
static uint32_t (*rc_role_cb)(uint32_t rgb, const uint32_t *colours, const float *normal);   // RoleColorEverywhere

static void *rc_color(float *out, const void *colours, const void *flags, const float *normal, const uint8_t *style) {
    uint32_t tag, rgb;
    memcpy(&tag, style + RC_TAG_AT, 4);
    memcpy(&rgb, style + RC_RGB_AT, 4);
    if ((tag & 1) && (rgb & RC_MARK) == RC_ROLE && rc_role_cb) {
        _Alignas(16) uint8_t ours[RC_STYLE];
        memcpy(ours, style, sizeof ours);
        rgb = rc_role_cb(rgb & ~RC_MARK, (const uint32_t *)colours, normal);
        memcpy(ours + RC_RGB_AT, &rgb, 4);
        return CALL_OUT(rc_orig, out, colours, flags, normal, ours);
    }
    if (rc_log_cb) return rc_log_cb(out, colours, flags, normal, style);
    return CALL_OUT(rc_orig, out, colours, flags, normal, style);
}

#if NATIVE_MAC
// color(out: x8, colours: x0, flags: x1, normal: x2, style: x3)
__attribute__((used, visibility("hidden"))) void *wyzcord_rc_color(float *out, const void *colours, const void *flags,
    const float *normal, const uint8_t *style) {
    return rc_color(out, colours, flags, normal, style);
}
__asm__(".text\n.p2align 2\n.private_extern _wyzcord_rc_color_stub\n_wyzcord_rc_color_stub:\n"
        "    mov x4, x3\n    mov x3, x2\n    mov x2, x1\n    mov x1, x0\n    mov x0, x8\n    b _wyzcord_rc_color\n");
void wyzcord_rc_color_stub(void);
#define RC_DETOUR ((void *)wyzcord_rc_color_stub)
#else
#define RC_DETOUR ((void *)rc_color)
#endif

static int rc_hook(const struct native_build *b, int i) {
    if (!rc_orig) rc_orig = (rc_fn)native_hook(b, i, RC_DETOUR);
    return rc_orig ? 0 : -1;
}

#endif
