# SPDX-License-Identifier: GPL-3.0-or-later
"""Your own account, from READY."""

me = {"id": "0", "username": "you", "discriminator": "0", "avatar": None}
yours = set()  # ids of all accounts that logged in through wyzcord: `me` is only the last one
profiles = {}  # id of one of them -> the same as in `me`


def on_ready(d):
    if isinstance(d, dict) and isinstance(d.get("user"), dict):
        yours.add(str(d["user"].get("id")))
        me.update({k: d["user"].get(k) for k in ("id", "username", "global_name", "discriminator", "avatar")})
        profiles[str(me["id"])] = dict(me)


def my_id():
    """Of the account that what runs now is about, else the one on the screen, else the last one that logged in."""
    import logins  # circular

    here = logins.whose()
    return here if here in yours else _last()


def my_profile():
    return dict(profiles.get(my_id()) or me)


def _last():
    return me["id"] if me["id"] != "0" else None


def is_mine(uid):
    """Is it any account of yours?"""
    return uid is not None and (str(uid) in yours or str(uid) == str(my_id()))
