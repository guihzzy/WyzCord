# SPDX-License-Identifier: GPL-3.0-or-later
"""Emptying how other people look, never an account of yours: the forms in Settings are filled with what Phoenix was
given, and would save it."""

import account
from plugin_tools import Recent

KEEP = 20000  # people

# field -> what the forms call it when they save
SAVED_AS = {
    "avatar_decoration_data": ("avatar_decoration_id", "avatar_decoration_sku_id", "collectibles_sku_ids"),
    "collectibles": ("nameplate", "nameplate_id", "nameplate_sku_id", "collectibles_sku_ids"),
    "display_name_styles": ("display_name_font_id", "display_name_effect_id", "display_name_colors"),
    "primary_guild": ("identity_guild_id", "identity_enabled"),
    "clan": ("identity_guild_id", "identity_enabled"),
    "profile_effect": ("profile_effect_id", "profile_effect_sku_id", "collectibles_sku_ids"),
}

emptied = Recent(KEEP)  # user id -> {field: what Phoenix was given}


def others(node, wanted):
    """[(d, user id)] for every dict in node with wanted(d) that is about someone else. One that doesn't say whose it is
    counts by what it's in, and is left out if that doesn't say either."""
    if account.my_id() is None:
        return []
    hits, stack = [], [node]
    while stack:  # READY has 50,000 dicts, so whose they are is only looked at for those wanted
        n = stack.pop()
        if isinstance(n, dict):
            if wanted(n):
                hits.append(n)
            stack += [v for v in n.values() if v and isinstance(v, (dict, list))]
        elif isinstance(n, list):
            stack += [v for v in n if v and isinstance(v, (dict, list))]
    found, loose = [], {}
    for d in hits:
        uid = (_named_in(d, "user") if "user" in d else None) or d.get("user_id") or d.get("id")
        if uid is None:
            loose[id(d)] = d
        else:
            found.append((d, uid))
    if loose:
        found += _by_parent(node, loose)
    mine = {*account.yours, str(account.my_id())}
    return [(d, uid) for d, uid in ((d, str(uid)) for d, uid in found) if uid not in mine]


def _named_in(d, key):
    user = d.get(key)
    return user.get("id") if isinstance(user, dict) else None


def _by_parent(node, loose):
    found, stack = [], [node]
    while stack:
        n = stack.pop()
        if isinstance(n, dict):
            for key, v in n.items():
                if id(v) in loose:
                    uid = key if key.isdigit() else _named_in(n, "author") or _named_in(n, "user") or n.get("user_id")
                    uid = uid or (n.get("id") if "username" in n else None)
                    if uid is not None:
                        found.append((v, uid))
            stack += [v for v in n.values() if v and isinstance(v, (dict, list))]
        elif isinstance(n, list):
            stack += [v for v in n if v and isinstance(v, (dict, list))]
    return found


def note(uid, field, given):
    """Remembered until wyzcord ends, also when the plugin is switched off: Phoenix still has it."""
    kept = emptied.get(uid)
    if kept is None:
        kept = emptied[uid] = {}
    kept[field] = given


def given_to(uid):
    """[(what a form calls it, the value it was filled with)]. uid None: not certain whose form it is, so anyone's."""
    ours = list(emptied.values()) if uid is None else [emptied.get(uid) or {}]
    return [(name, value) for kept in ours for field, value in kept.items() for name in _names(field)]


def is_empty(value, given):
    return not value or value == given or (isinstance(given, dict) and value in given.values())


def _names(field):
    return (field, *SAVED_AS.get(field, ()))
