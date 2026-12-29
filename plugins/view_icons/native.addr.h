// SPDX-License-Identifier: GPL-3.0-or-later
// ViewIcons: wyzcord's dialog, whose table several plugins share, and the banner in the full profile.
#include "../../preload/native/dialog.addr.h"

// VIB_BANNER  (&args) -> node: the picture on top of the full profile, called right after "profile-banner-Modal" is
//             made. The two functions with that text are one Rust function twice, and each calls its own.
// The rest: boxes.h and mouse.h, as AccountPanelServerProfile has them.
enum {
    VIB_BANNER,
    VIB_BANNER_2,
    VIB_TEXT_NEW,
    VIB_TEXT_INTO_ANY,
    VIB_STYLE_DEBUG,
    VIB_NODE_STYLE,
    VIB_NODE_DATA,
    VIB_NODE_RARE,
    VIB_IS_OVER,
    VIB_VIEWER,     // ContextMenuAPI's CM_VIEWER and CM_VIEWER_MAP, for viewer.h
    VIB_VIEWER_MAP,
    VIB_NFN
};
enum { VIB_NDATA };

static const struct native_build VIB_BUILDS[] = {
#if NATIVE_LINUX
    {"2.0.101989",
     .fn = {
        [VIB_BANNER] = {0x11fd8f4a, 0x3b, 0x9bbdfb4a122d1a5e},
        [VIB_BANNER_2] = {0x11fd901c, 0x3b, 0x9bbdfb4a122d1a5e},
        [VIB_TEXT_NEW] = {0x152490c0, 0x180, 0x55590f5f35e99e17},
        [VIB_TEXT_INTO_ANY] = {0x1571af90, 0x40, 0x087550e31632ce8c},
        [VIB_STYLE_DEBUG] = {0x167487b0, 0xab0, 0xa264eeeee4e02ccc},
        [VIB_NODE_STYLE] = {0xb1079c2, 0x7a, 0x0cbba21df3cd5971},
        [VIB_NODE_DATA] = {0x15068460, 0x40, 0x33afc03823e16081},
        [VIB_NODE_RARE] = {0x14dab5d0, 0x40, 0xde1602eca8817402},
        [VIB_IS_OVER] = {0x166b1a90, 0x40, 0xd34c5ec2bf8393e8},
        [VIB_VIEWER] = {0xf8a6098, 0x55d, 0xe557a5eb3e837604},
        [VIB_VIEWER_MAP] = {0xf8b82b7, 0x92, 0x24993ed6dbe18004},
     },
     .start = {
        [VIB_BANNER] = START(0x55, 0x41, 0x57, 0x41, 0x56, 0x53, 0x48, 0x83, 0xec, 0x18, 0x48, 0x89, 0xfb, 0x4c, 0x8b, 0x77, 0x30),   // push rbp, r15, r14, rbx; sub rsp, 0x18; mov rbx, rdi; mov r14, qword ptr [rdi + 0x30]
        [VIB_BANNER_2] = START(0x55, 0x41, 0x57, 0x41, 0x56, 0x53, 0x48, 0x83, 0xec, 0x18, 0x48, 0x89, 0xfb, 0x4c, 0x8b, 0x77, 0x30),   // push rbp, r15, r14, rbx; sub rsp, 0x18; mov rbx, rdi; mov r14, qword ptr [rdi + 0x30]
     }},
    {"2.0.102170",
     .fn = {
        [VIB_BANNER] = {0x11fd928a, 0x3b, 0x9bbdfb4a122d1a5e},
        [VIB_BANNER_2] = {0x11fd935c, 0x3b, 0x9bbdfb4a122d1a5e},
        [VIB_TEXT_NEW] = {0x15249400, 0x180, 0xcb8e6179f3f22366},
        [VIB_TEXT_INTO_ANY] = {0x1571b2d0, 0x40, 0x1d5fb18c6034bbfe},
        [VIB_STYLE_DEBUG] = {0x16748af0, 0xab0, 0xd058a45804870bfa},
        [VIB_NODE_STYLE] = {0xb107d02, 0x7a, 0xfbdeebf5bc4e650e},
        [VIB_NODE_DATA] = {0x150687a0, 0x40, 0x33afc03823e16081},
        [VIB_NODE_RARE] = {0x14dab910, 0x40, 0x4e2a82aae7484be3},
        [VIB_IS_OVER] = {0x166b1dd0, 0x40, 0xd34c5ec2bf8393e8},
        [VIB_VIEWER] = {0xf8a63d8, 0x55d, 0x3db30fbe4ad2c85b},
        [VIB_VIEWER_MAP] = {0xf8b85f7, 0x92, 0x776aee6af843ac45},
     },
     .start = {
        [VIB_BANNER] = START(0x55, 0x41, 0x57, 0x41, 0x56, 0x53, 0x48, 0x83, 0xec, 0x18, 0x48, 0x89, 0xfb, 0x4c, 0x8b, 0x77, 0x30),   // push rbp, r15, r14, rbx; sub rsp, 0x18; mov rbx, rdi; mov r14, qword ptr [rdi + 0x30]
        [VIB_BANNER_2] = START(0x55, 0x41, 0x57, 0x41, 0x56, 0x53, 0x48, 0x83, 0xec, 0x18, 0x48, 0x89, 0xfb, 0x4c, 0x8b, 0x77, 0x30),   // push rbp, r15, r14, rbx; sub rsp, 0x18; mov rbx, rdi; mov r14, qword ptr [rdi + 0x30]
     }},
    {"2.0.102204",
     .fn = {
        [VIB_BANNER] = {0x11fdf5ca, 0x3b, 0x9bbdfb4a122d1a5e},
        [VIB_BANNER_2] = {0x11fdf69c, 0x3b, 0x9bbdfb4a122d1a5e},
        [VIB_TEXT_NEW] = {0x15252a50, 0x180, 0x959ed3a7258fce61},
        [VIB_TEXT_INTO_ANY] = {0x15724920, 0x40, 0xbda7488934f47106},
        [VIB_STYLE_DEBUG] = {0x16752130, 0xab0, 0xa5b7d1799c82c9d4},
        [VIB_NODE_STYLE] = {0xb109cc2, 0x7a, 0x57b2ca4ab89491df},
        [VIB_NODE_DATA] = {0x15071df0, 0x40, 0x33afc03823e16081},
        [VIB_NODE_RARE] = {0x14db4f60, 0x40, 0x6994e8f0d1f35922},
        [VIB_IS_OVER] = {0x166bb410, 0x40, 0xd34c5ec2bf8393e8},
        [VIB_VIEWER] = {0xf8a8398, 0x55d, 0xafa8cea004b3aed7},
        [VIB_VIEWER_MAP] = {0xf8ba5b7, 0x92, 0xa1510e13a67362e9},
     },
     .start = {
        [VIB_BANNER] = START(0x55, 0x41, 0x57, 0x41, 0x56, 0x53, 0x48, 0x83, 0xec, 0x18, 0x48, 0x89, 0xfb, 0x4c, 0x8b, 0x77, 0x30),   // push rbp, r15, r14, rbx; sub rsp, 0x18; mov rbx, rdi; mov r14, qword ptr [rdi + 0x30]
        [VIB_BANNER_2] = START(0x55, 0x41, 0x57, 0x41, 0x56, 0x53, 0x48, 0x83, 0xec, 0x18, 0x48, 0x89, 0xfb, 0x4c, 0x8b, 0x77, 0x30),   // push rbp, r15, r14, rbx; sub rsp, 0x18; mov rbx, rdi; mov r14, qword ptr [rdi + 0x30]
     }},
#elif NATIVE_WINDOWS
    {"2.0.101989",
     .fn = {
        [VIB_BANNER] = {0x8e52755, 0xea, 0x11450a09e80186fe},
        [VIB_BANNER_2] = {0x8e528ae, 0xea, 0xb9dae8abeaa56a34},
        [VIB_TEXT_NEW] = {0xb0ee790, 0x159, 0xef9df3ffb8fcd472},
        [VIB_TEXT_INTO_ANY] = {0xb4b53a0, 0x40, 0x9aae3d5c6560257d},
        [VIB_STYLE_DEBUG] = {0xcfefa00, 0xb69, 0xe6d2a37fdbc22747},
        [VIB_NODE_STYLE] = {0x7947d3f, 0x7d, 0x3ae37d0a47d64b44},
        [VIB_NODE_DATA] = {0xafbaa30, 0x40, 0x6a435449877aef0d},
        [VIB_NODE_RARE] = {0xae2d9a0, 0x40, 0x7d005ac9156639bb},
        [VIB_IS_OVER] = {0xb92d100, 0x40, 0x87ed6db97624f657},
        [VIB_VIEWER] = {0x54f033c, 0x5ac, 0xf2eb70cfb70f5682},
        [VIB_VIEWER_MAP] = {0x549b0f6, 0x86, 0x1ead553afce58796},
     },
     .start = {
        [VIB_BANNER] = START(0x55, 0x56, 0x57, 0x53, 0x48, 0x83, 0xec, 0x68, 0x48, 0x8d, 0x6c, 0x24, 0x60, 0x48, 0xc7, 0x45, 0x00, 0xfe, 0xff, 0xff, 0xff),   // push rbp, rsi, rdi, rbx; sub rsp, 0x68; lea rbp, [rsp + 0x60]; mov qword ptr [rbp], -2
        [VIB_BANNER_2] = START(0x55, 0x56, 0x57, 0x53, 0x48, 0x83, 0xec, 0x68, 0x48, 0x8d, 0x6c, 0x24, 0x60, 0x48, 0xc7, 0x45, 0x00, 0xfe, 0xff, 0xff, 0xff),   // push rbp, rsi, rdi, rbx; sub rsp, 0x68; lea rbp, [rsp + 0x60]; mov qword ptr [rbp], -2
     }},
    {"2.0.102170",
     .fn = {
        [VIB_BANNER] = {0x8e52755, 0xea, 0x11450a09e80186fe},
        [VIB_BANNER_2] = {0x8e528ae, 0xea, 0xb9dae8abeaa56a34},
        [VIB_TEXT_NEW] = {0xb0ee790, 0x159, 0x617700eb9decff53},
        [VIB_TEXT_INTO_ANY] = {0xb4b53a0, 0x40, 0xb79bd9113c04f9b5},
        [VIB_STYLE_DEBUG] = {0xcff1770, 0xb69, 0xd468e4f7265dcfe5},
        [VIB_NODE_STYLE] = {0x7947d3f, 0x7d, 0xd9200f3f07180cbc},
        [VIB_NODE_DATA] = {0xafbaa30, 0x40, 0x6a435449877aef0d},
        [VIB_NODE_RARE] = {0xae2d9a0, 0x40, 0x7d005ac9156639bb},
        [VIB_IS_OVER] = {0xb92d100, 0x40, 0x87ed6db97624f657},
        [VIB_VIEWER] = {0x54f033c, 0x5ac, 0x4369d49fda9efa25},
        [VIB_VIEWER_MAP] = {0x549b0f6, 0x86, 0x0beb4c2dfbae3b9c},
     },
     .start = {
        [VIB_BANNER] = START(0x55, 0x56, 0x57, 0x53, 0x48, 0x83, 0xec, 0x68, 0x48, 0x8d, 0x6c, 0x24, 0x60, 0x48, 0xc7, 0x45, 0x00, 0xfe, 0xff, 0xff, 0xff),   // push rbp, rsi, rdi, rbx; sub rsp, 0x68; lea rbp, [rsp + 0x60]; mov qword ptr [rbp], -2
        [VIB_BANNER_2] = START(0x55, 0x56, 0x57, 0x53, 0x48, 0x83, 0xec, 0x68, 0x48, 0x8d, 0x6c, 0x24, 0x60, 0x48, 0xc7, 0x45, 0x00, 0xfe, 0xff, 0xff, 0xff),   // push rbp, rsi, rdi, rbx; sub rsp, 0x68; lea rbp, [rsp + 0x60]; mov qword ptr [rbp], -2
     }},
#elif NATIVE_MAC
    {"2.0.101989",
     .fn = {
        [VIB_BANNER] = {0x10749b5f4, 0xc8, 0x2c1cf14b6366c159},
        [VIB_BANNER_2] = {0x10749b6bc, 0xc8, 0xb51a779e26a0d547},
        [VIB_TEXT_NEW] = {0x109fafbf8, 0x134, 0x544e16941d994b9b},
        [VIB_TEXT_INTO_ANY] = {0x10a2536a4, 0x40, 0x3788fdf466798796},
        [VIB_STYLE_DEBUG] = {0x10aa3e2fc, 0xa20, 0x775777af65181cea},
        [VIB_NODE_STYLE] = {0x105e987a0, 0x9c, 0x8de5ce92f50e181c},
        [VIB_NODE_DATA] = {0x109d01204, 0x40, 0x14510e49a4391367},
        [VIB_NODE_RARE] = {0x109c4594c, 0x40, 0xd6c5853129e155e2},
        [VIB_IS_OVER] = {0x10a9edc3c, 0x40, 0x209a5d65c397bf9a},
        [VIB_VIEWER] = {0x1049da968, 0x49c, 0xc664281bc69bc86d},
        [VIB_VIEWER_MAP] = {0x104a358ac, 0x84, 0x50d61d4292dd51ce},
     },
     .start = {
        [VIB_BANNER] = START(A64(0xd10143ff), A64(0xa90257f6), A64(0xa9034ff4), A64(0xa9047bfd)),   // sub sp, sp, #0x50; stp x22, x21, [sp, #0x20] / x20, x19 / x29, x30
        [VIB_BANNER_2] = START(A64(0xd10143ff), A64(0xa90257f6), A64(0xa9034ff4), A64(0xa9047bfd)),   // sub sp, sp, #0x50; stp x22, x21, [sp, #0x20] / x20, x19 / x29, x30
     }},
    {"2.0.102170",
     .fn = {
        [VIB_BANNER] = {0x10749b5f4, 0xc8, 0x39195553356bc02d},
        [VIB_BANNER_2] = {0x10749b6bc, 0xc8, 0x8977132c773e204e},
        [VIB_TEXT_NEW] = {0x109fafbf8, 0x134, 0xfe081d1243915a08},
        [VIB_TEXT_INTO_ANY] = {0x10a2536a4, 0x40, 0xb03a143ae556de33},
        [VIB_STYLE_DEBUG] = {0x10aa3e2fc, 0xa20, 0xf579aacef6e596c8},
        [VIB_NODE_STYLE] = {0x105e987a0, 0x9c, 0xbd1174aff46e6498},
        [VIB_NODE_DATA] = {0x109d01204, 0x40, 0x14510e49a4391367},
        [VIB_NODE_RARE] = {0x109c4594c, 0x40, 0xd6c5853129e155e2},
        [VIB_IS_OVER] = {0x10a9edc3c, 0x40, 0x209a5d65c397bf9a},
        [VIB_VIEWER] = {0x1049da968, 0x49c, 0x11b3f4d3d933c553},
        [VIB_VIEWER_MAP] = {0x104a358ac, 0x84, 0x3ba06f5c567a7f9b},
     },
     .start = {
        [VIB_BANNER] = START(A64(0xd10143ff), A64(0xa90257f6), A64(0xa9034ff4), A64(0xa9047bfd)),   // sub sp, sp, #0x50; stp x22, x21, [sp, #0x20] / x20, x19 / x29, x30
        [VIB_BANNER_2] = START(A64(0xd10143ff), A64(0xa90257f6), A64(0xa9034ff4), A64(0xa9047bfd)),   // sub sp, sp, #0x50; stp x22, x21, [sp, #0x20] / x20, x19 / x29, x30
     }},
#endif
};
