# SPDX-License-Identifier: GPL-3.0-or-later
"""Colours for one part of the window alone. Phoenix has one token for the server and the channel list and one for the
chat, the member list and threads, so the native side gives these their colour where it paints them (quick_css's
native.parts.c). In a palette they are "&region": 0xRRGGBBff."""

LISTS, CHAT, PANEL = "background-base-lowest", "background-base-lower", "background-base-low"
# region -> the token it is painted in otherwise
REGIONS = {
    "&rail": LISTS,
    "&sidebar": LISTS,
    "&header": CHAT,
    "&main": CHAT,
    "&members": CHAT,
    "&panel": PANEL,
    "&thread": CHAT,
}
# in a theme file or quickcss.css -> its regions
VARIABLES = {
    "wyzcord-server-list": ("&rail",),
    "wyzcord-channel-list": ("&sidebar",),
    "wyzcord-chat": ("&main", "&header"),
    "wyzcord-member-list": ("&members",),
    "wyzcord-threads": ("&thread",),
    "wyzcord-account-panel": ("&panel",),
}


def solid(rgba):
    """Opaque, or None: nothing lies behind these."""
    return rgba | 0xFF if rgba & 0xFF >= 0x80 else None


def put_over(under, over):
    """Adds a layer of colours to `under`. One that sets the lists' or the chat's colour covers their parts below it."""
    for region, token in REGIONS.items():
        if token in over:
            under.pop(region, None)
    under.update(over)


def lines(palette):
    """native-palette.txt's lines."""
    return "".join(f"{region}\t{palette[region]:08x}\n" for region in REGIONS if region in palette)
