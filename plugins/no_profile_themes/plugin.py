# SPDX-License-Identifier: GPL-3.0-or-later
"""Removes Nitro profile themes and effects from everyone's profile but yours. Without theme colours Phoenix takes the
banner's, so those profiles get a grey theme instead."""

import re

import looks
from wyzcord_api import never_save_emptied, someone_else

NAME = "NoProfileThemes"
DESCRIPTION = "Hides the colours and effects of other people's profiles"
CATEGORY = "Profiles"

PROFILE = re.compile(r"^/users/(\d+)/profile$")
KEYS = ("theme_colors", "profile_effect", "popout_animation_particle_type", "emoji")
EFFECT = 3  # a type in a profile's collectibles

# Phoenix draws the card about 0.4 times as bright: this gives #27282c, the plain card is #383a40. A lighter grey such
# as #8b909f counts as a light theme.
GREY = 0x61646E


def has_banner(data):
    return any(
        isinstance(data.get(k), dict) and data[k].get("banner")
        for k in ("user", "user_profile", "guild_member", "guild_member_profile")
    )


def clear(p, uid):
    changed = False
    for k in KEYS:
        if isinstance(p, dict) and p.get(k) is not None:
            p[k] = None
            looks.note(uid, k, None)
            changed = True
    items = p.get("collectibles") if isinstance(p, dict) else None
    if isinstance(items, list):
        p["collectibles"] = [c for c in items if not (isinstance(c, dict) and c.get("type") == EFFECT)]
        if len(p["collectibles"]) < len(items):
            looks.note(uid, "collectibles", p["collectibles"])
            changed = True
    return changed


on_save = never_save_emptied


def on_response(req, data):
    m = PROFILE.match(req.wyzcord_path)
    if not m or not someone_else(m.group(1)) or not isinstance(data, dict):
        return False
    uid = m.group(1)
    changed = clear(data.get("user_profile"), uid)
    changed |= clear(data.get("guild_member_profile"), uid)
    if has_banner(data):
        for k in ("user_profile", "guild_member_profile"):
            if isinstance(data.get(k), dict):
                data[k]["theme_colors"] = [GREY, GREY]
                looks.note(uid, "theme_colors", [GREY, GREY])
                changed = True
    return changed
