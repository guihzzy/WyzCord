# SPDX-License-Identifier: GPL-3.0-or-later
# Parts are based on Vencord's RelationshipNotifier (settings.ts), GPL-3.0-or-later,
# Copyright (c) 2023 Vendicated and contributors.
# Other parts are based on phoecord's relationship_notifier.rs, GPL-3.0-or-later,
# Copyright (C) 2026 Cheterin Group. Changed for wyzcord, December 2026.
"""Tells you when you lose a friend, friend request, server or group. Discord sends the same events for what you
remove yourself, so your own requests are noted. For offlineRemovals the lists are saved per account and compared on
READY."""

import re
import threading
import time

import wyzcord_guilds
from logs import log, what
from wyzcord_api import (
    config,
    connection_data,
    define_settings,
    find_user,
    guild_names,
    keeping,
    lacks,
    my_id,
    notify,
    save_config,
    server_name,
)

NAME = "RelationshipNotifier"
DESCRIPTION = "Tells you when you lose a friend, group or server"
CATEGORY = "Servers & Members"

SETTINGS = define_settings(
    NAME,
    {
        "offlineRemovals": {
            "type": "bool",
            "label": "While Discord was closed",
            "description": "Reports at the start what you lost in the meantime",
            "default": True,
        },
        "friends": {
            "type": "bool",
            "label": "Friends",
            "description": "Reports friends who removed you",
            "default": True,
        },
        "friendRequestCancels": {
            "type": "bool",
            "label": "Friend requests",
            "description": "Reports friend requests that were taken back",
            "default": True,
        },
        "servers": {
            "type": "bool",
            "label": "Servers",
            "description": "Reports servers you were removed from",
            "default": True,
        },
        "groups": {
            "type": "bool",
            "label": "Groups",
            "description": "Reports groups you were removed from",
            "default": True,
        },
    },
)

FRIEND, INCOMING = 1, 3
NAMED_MEMBERS = 4  # people

names = {}  # user id -> unique username (every user we've seen)


class Lists:
    """Of one account: another one can be connected too."""

    def __init__(self):
        self.me = None
        self.rel = {}  # user id -> relationship type (all of them)
        self.friends = {}  # user id -> unique username
        self.requests = {}  # user id -> unique username, of incoming friend requests
        self.guilds = {}  # guild id -> name
        self.unavailable = set()  # guild ids Discord says are in an outage
        self.groups = {}  # group DM id -> name


def lists():
    return connection_data(Lists)


mine = {}  # ids you removed yourself -> time
SELF = [
    re.compile(r"^/users/@me/relationships/(\d+)$"),
    re.compile(r"^/users/@me/guilds/(\d+)$"),
    re.compile(r"^/channels/(\d+)$"),
    re.compile(r"^/guilds/(\d+)/delete$"),
    re.compile(r"^/guilds/(\d+)$"),
]


def learn(user):
    """With the #1234 some accounts still have."""
    if isinstance(user, dict) and user.get("id") and user.get("username"):
        number = user.get("discriminator") or "0"
        names[str(user["id"])] = user["username"] + (f"#{number}" if number != "0" else "")


def group_name(channel):
    """Without a name of its own, who is in it."""
    if channel.get("name"):
        return channel["name"]
    people = [r for r in channel.get("recipients") or [] if isinstance(r, dict)]
    for user in people:
        learn(user)
    ids = [str(i) for i in channel.get("recipient_ids") or [r.get("id") for r in people]]
    shown = [names[i] for i in ids if i in names][:NAMED_MEMBERS]
    if not shown:
        return "without a name"
    more = len(ids) - len(shown)
    return ", ".join(shown) + (f" and {more} more" if more else "")


def guild_name(g):
    return server_name(g) or wyzcord_guilds.guild_name(g.get("id"))


def fill_names():
    here, known = lists(), guild_names()
    found = False
    for gid, name in list(here.guilds.items()):
        if name == gid and known.get(gid) and known[gid] != gid:
            here.guilds[gid] = known[gid]
            found = True
    if found:
        save()


def seed():
    """Start from the servers the shared view has seen."""
    if lists().me is None and not lists().guilds:
        for gid in wyzcord_guilds.guild_ids():
            if not lacks(gid):  # then it's another account's
                lists().guilds[gid] = wyzcord_guilds.guild_name(gid) or gid


def on_request(req):
    if req.method in ("DELETE", "POST"):
        for r in SELF:
            m = r.match(req.wyzcord_path)
            if m and (req.method == "DELETE" or r.pattern.endswith("delete$")):
                mine[m.group(1)] = time.time()


def by_me(i):
    return time.time() - mine.pop(i, 0) < 60


def _account():
    return lists().me or my_id()


def save():
    uid = _account()
    if not uid:
        return
    cfg = config(NAME)
    known = cfg.get("known") if isinstance(cfg.get("known"), dict) else {}
    here = lists()
    snap = {kind: dict(getattr(here, kind)) for kind in ("guilds", "groups", "friends", "requests")}
    if known.get(uid) == snap:
        return
    known[uid] = snap
    cfg["known"] = known
    try:
        save_config(NAME, cfg)
    except OSError as e:
        log.warning("RelationshipNotifier: could not save the lists (%s)", what(e))


def saved():
    uid = _account()
    known = config(NAME).get("known")
    old = known.get(uid) if uid and isinstance(known, dict) else None
    return old if isinstance(old, dict) else None


def set_relationship(uid, rtype, user=None):
    here, uid = lists(), str(uid)
    learn(user)
    here.rel[uid] = rtype
    here.friends.pop(uid, None)
    here.requests.pop(uid, None)
    name = names.get(uid) or uid
    if rtype == FRIEND:
        here.friends[uid] = name
    elif rtype == INCOMING:
        here.requests[uid] = name


def on_ready(data):
    here = lists()
    user = data.get("user")
    here.me = str(user["id"]) if isinstance(user, dict) and user.get("id") else None
    old = saved()
    users = {str(u.get("id")): u for u in data.get("users") or [] if isinstance(u, dict)}
    for u in users.values():
        learn(u)
    here.rel.clear()
    here.friends.clear()
    here.requests.clear()
    for r in data.get("relationships") or []:
        if isinstance(r, dict) and (r.get("user_id") or r.get("id")):
            uid = str(r.get("user_id") or r.get("id"))
            set_relationship(uid, r.get("type"), r.get("user") or users.get(uid))
    here.guilds.clear()
    here.unavailable.clear()
    for g in data.get("guilds") or []:
        if not isinstance(g, dict) or not g.get("id"):
            continue
        gid = str(g["id"])
        if g.get("unavailable"):
            here.unavailable.add(gid)
        here.guilds[gid] = guild_name(g) or ((old or {}).get("guilds") or {}).get(gid) or gid
    if any(name == gid for gid, name in here.guilds.items()):
        threading.Thread(target=keeping(fill_names), daemon=True, name="wyzcord-relationshipnotifier").start()
    here.groups.clear()
    for c in data.get("private_channels") or []:
        if isinstance(c, dict) and c.get("type") == 3 and c.get("id"):
            here.groups[str(c["id"])] = group_name(c)

    if old and SETTINGS.store.offlineRemovals:
        for text in lost_since(old):
            notify(text)
    save()


# saved list -> (its setting, what still has the entry now, the notice). A request counts as answered, not taken back,
# once there is any relationship with that person.
AWAY = {
    "friends": ("friends", "friends", "{} stopped being your friend."),
    "requests": ("friendRequestCancels", "rel", "{} took back their friend request."),
    "guilds": ("servers", "guilds", "you left or lost the server {}."),
    "groups": ("groups", "groups", "the group DM {} dropped you."),
}


def lost_since(old):
    """A notice for each entry of the saved lists that is gone now."""
    for kind, (setting, now, text) in AWAY.items():
        if not SETTINGS.get(setting):
            continue
        for i, name in (old.get(kind) or {}).items():
            if i not in getattr(lists(), now):
                yield "While you were away, " + text.format(names.get(i) or name)


def removed_relationship(uid, rtype):
    if by_me(uid):
        return
    if rtype == FRIEND and SETTINGS.store.friends:
        text = "{} unfriended you."
    elif rtype == INCOMING and SETTINGS.store.friendRequestCancels:
        text = "{} took back their friend request."
    else:
        return

    def ask_name():
        user, _status, _ = find_user(uid)
        learn(user)
        if uid in names:
            notify(text.format(names[uid]))

    if uid in names:
        notify(text.format(names[uid]))
    else:
        threading.Thread(target=keeping(ask_name), daemon=True, name="wyzcord-relationshipnotifier").start()


def on_dispatch(event, data):
    if event == "READY" and isinstance(data, dict):
        on_ready(data)
        return False
    if not isinstance(data, dict):
        return False
    seed()
    here = lists()
    if event in ("RELATIONSHIP_ADD", "RELATIONSHIP_UPDATE"):
        uid = data.get("user_id") or data.get("id") or (data.get("user") or {}).get("id")
        if uid:
            set_relationship(uid, data.get("type", here.rel.get(str(uid))), data.get("user"))
            save()
    elif event == "RELATIONSHIP_REMOVE":
        uid = str(data.get("user_id") or data.get("id") or "")
        if uid:
            removed_relationship(uid, data.get("type", here.rel.get(uid)))
            here.rel.pop(uid, None)
            here.friends.pop(uid, None)
            here.requests.pop(uid, None)
            save()
    elif event == "GUILD_UPDATE" and data.get("id") and str(data["id"]) in here.guilds:
        here.guilds[str(data["id"])] = guild_name(data) or here.guilds[str(data["id"])]
        save()
    elif event == "GUILD_CREATE" and data.get("id"):
        gid = str(data["id"])
        here.unavailable.discard(gid)
        here.guilds[gid] = guild_name(data) or here.guilds.get(gid) or gid
        save()
    elif event == "GUILD_DELETE" and data.get("id"):
        gid = str(data["id"])
        if data.get("unavailable"):
            here.unavailable.add(gid)  # an outage, not a removal
            return False
        name = here.guilds.pop(gid, None)
        if name == gid:
            name = guild_names(ask=False).get(gid) or name
        mine_too = by_me(gid)
        save()
        if name and not mine_too and SETTINGS.store.servers:
            notify(f"You're out of the server {name} (kicked, banned or it was deleted).")
    elif event in ("CHANNEL_CREATE", "CHANNEL_UPDATE") and data.get("type") == 3 and data.get("id"):
        here.groups[str(data["id"])] = group_name(data)
        save()
    elif event == "CHANNEL_DELETE" and data.get("type") == 3 and data.get("id"):
        cid = str(data["id"])
        name = here.groups.pop(cid, None)
        mine_too = by_me(cid)
        save()
        if name is not None and not mine_too and SETTINGS.store.groups:
            notify(f"Someone took you out of the group DM {name}.")
    return False
