# SPDX-License-Identifier: GPL-3.0-or-later
# Parts are based on phoecord's override_forum_defaults.rs, GPL-3.0-or-later,
# Copyright (C) 2026 Cheterin Group.
# Other parts are based on Vencord's OverrideForumDefaults (index.tsx), GPL-3.0-or-later,
# Copyright (c) 2024 Vendicated and contributors. Changed for wyzcord, December 2026.
"""Sets the layout and order forums open with. Phoenix saves our values: forum-defaults.json says which are ours, to
give the real ones back when the plugin goes off, and to keep ours out of a saved Edit Channel."""

import json
import re
import threading
import time

import wyzcord_api
import wyzcord_guilds
from files import until_written, write_atomic
from wyzcord_api import (
    Lookups,
    api,
    block,
    data_dir,
    define_settings,
    drop_ours,
    json_body,
    notify,
    send_event,
    user_action,
    walk,
)

NAME = "OverrideForumDefaults"
DESCRIPTION = "Opens forum channels with the layout and order you prefer"
LABEL = "Forum Defaults"
CATEGORY = "Servers & Members"
RESTART_NEEDED = False


def _changed(_value):
    if wyzcord_api.hooks["plugin_enabled"](NAME):
        show_all()


SETTINGS = define_settings(
    NAME,
    {
        "defaultLayout": {
            "type": "select",
            "label": "Layout",
            "description": "How posts are laid out",
            "default": 1,
            "options": [(1, "List"), (2, "Gallery")],
            "on_change": _changed,
        },
        "defaultSortOrder": {
            "type": "select",
            "label": "Order",
            "description": "Which posts come first",
            "default": 0,
            "options": [(0, "Recently Active"), (1, "Date Posted")],
            "on_change": _changed,
        },
    },
)

FORUM, MEDIA = 15, 16
PER_MINUTE = 10
CHANNEL = re.compile(r"^/channels/(\d+)$")
NEW_CHANNEL = re.compile(r"^/guilds/(\d+)/channels$")
CHANNELS = re.compile(r"^/guilds/\d+/channels$|^/channels/\d+$")
OPENED = re.compile(r"^/channels/(\d+)/(?:threads/search|post-data)$")  # what Phoenix asks when you open a forum
FILE = data_dir() / "forum-defaults.json"

lock = threading.RLock()
lookups = Lookups(lock, per_minute=PER_MINUTE)
forums = {}  # channel id -> the whole channel as Discord last sent it
asked = set()  # since the proxy started


def load():
    try:
        kept = json.loads(FILE.read_text(encoding="utf-8"))
        return {str(cid): dict(values) for cid, values in kept.items()}
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


ours = load()  # channel id -> {field: the value Phoenix has from us}
earlier = {}  # the same for values it had before: {field: {values}}. An open form may still have them


def _save():
    with lock:
        text = json.dumps(ours)
    write_atomic(FILE, text)


def save():
    until_written(FILE, _save)


def wanted(c):
    """{}: it isn't a forum."""
    if c.get("type") not in (FORUM, MEDIA):
        return {}
    want = {"default_sort_order": SETTINGS.store.defaultSortOrder}
    if c["type"] == FORUM:
        want["default_forum_layout"] = SETTINGS.store.defaultLayout
    return want


def note(c, want):
    """Keeps the real channel. True if the values that aren't in it changed."""
    cid = str(c["id"])
    with lock:
        if "name" in c:  # READY also has pieces
            forums[cid] = dict(c)
        put = {k: v for k, v in want.items() if c.get(k) != v}
        before = ours.get(cid)
        for k, v in (before or {}).items():
            if put.get(k) != v and c.get(k) != v:
                earlier.setdefault(cid, {}).setdefault(k, set()).add(v)
        if put:
            ours[cid] = put
        else:
            ours.pop(cid, None)
        return before != (put or None)


def override(c):
    want = wanted(c)
    if not want or "id" not in c:
        return False
    if note(c, want):
        changes.append(c["id"])
    hit = any(c.get(k) != v for k, v in want.items())
    c.update(want)
    return hit


changes = []  # what one event or answer changed in `ours`: saved once at its end


def override_all(data):
    changes.clear()
    hit = walk(data, override)
    if changes:
        save()
    return hit


def server_of(cid):
    gid = (forums.get(cid) or {}).get("guild_id") or (wyzcord_guilds.channel(cid) or {}).get("guild_id")
    return str(gid) if gid else None


def show(cid, values):
    """{}: the real values. A CHANNEL_UPDATE is the whole channel, and needs a server and a version newer than
    Phoenix's: without one (Discord's API has none) Phoenix hangs up."""
    with lock:
        c = forums.get(cid)
        gid = c and server_of(cid)
        if not gid:
            return False
        c["version"] = max(int(time.time() * 1000), int(c.get("version") or 0) + 1)
        note(c, values)
        out = dict(c, guild_id=gid, **values)
    save()
    send_event("CHANNEL_UPDATE", out)
    return True


def show_all():
    for cid, c in list(forums.items()):
        show(cid, wanted(c))


def ask(cid):
    with lock:
        if cid in asked:
            return
        asked.add(cid)
        lookups.add(cid)
        lookups.start(look_up, "wyzcord-forumdefaults", pause=0)


def fetch(cid):
    """True if it's a forum, None if it can't be seen or isn't one, False: no answer."""
    status, c = api("GET", f"/channels/{cid}")
    if status == 200 and isinstance(c, dict):
        if not wanted(c):
            return None
        with lock:
            forums[cid] = dict(c)
        return True
    return None if status in (403, 404) else False


def look_up(cid):
    got = fetch(cid)
    if got and wyzcord_api.hooks["plugin_enabled"](NAME):
        show(cid, wanted(forums[cid]))
    elif got is False:
        with lock:
            asked.discard(cid)  # again the next time you open it


def give_back():
    """One that Discord doesn't answer for stays in the file, for the next time."""
    for cid in list(ours):
        while not wyzcord_api.hooks["connected"]():
            time.sleep(2)  # Phoenix isn't there to be told
        if wyzcord_api.hooks["plugin_enabled"](NAME):
            return  # on again already
        if show(cid, {}):
            continue
        got = fetch(cid)
        if got:
            show(cid, {})
        elif got is None:  # gone, or not yours to see any more
            with lock:
                ours.pop(cid, None)
            save()
    if not wyzcord_api.hooks["plugin_enabled"](NAME):
        with lock:
            forums.clear()  # nobody keeps these up to date while it's off


def on_switch(on):
    with lock:
        asked.clear()
    if on:
        show_all()  # the rest when you open them
    else:
        threading.Thread(target=user_action(give_back), daemon=True, name="wyzcord-forumdefaults-off").start()


SAME = (
    "Forum Defaults already shows you this layout or order, so nothing was saved. "
    "To set it for everyone, switch Forum Defaults off first."
)
LATE = "The layout and order from Forum Defaults weren't saved. If you picked them yourself, save once more."


def on_save(req):
    """Edit Channel, or a new forum, which can be a copy of one that has our values."""
    m = CHANNEL.match(req.wyzcord_path) if req.method == "PATCH" else None
    if m:
        cids = [m[1]]
    else:
        m = NEW_CHANNEL.match(req.wyzcord_path) if req.method == "POST" else None
        cids = [cid for cid in {*ours, *earlier} if server_of(cid) in (m[1], None)] if m else []
    if not cids:
        return None
    gone = late = False
    with lock:
        for cid in cids:
            gone |= bool(drop_ours(req, {k: (v,) for k, v in ours.get(cid, {}).items()}))
            if drop_ours(req, earlier.get(cid, {})):
                late = True
                del earlier[cid]
    nothing_left = (gone or late) and json_body(req) == {}
    if late or nothing_left:
        notify(LATE if late else SAME)
    return block(400, {"message": LATE if late else SAME, "code": 50035}) if nothing_left else None


def on_request(req):
    m = OPENED.match(req.wyzcord_path)
    if m:
        ask(m.group(1))


EVENTS = ("READY", "GUILD_CREATE", "CHANNEL_CREATE", "CHANNEL_UPDATE", "CHANNEL_DELETE")


def on_dispatch(event, data):
    if event in ("READY", "GUILD_CREATE", "CHANNEL_CREATE", "CHANNEL_UPDATE") and isinstance(data, dict):
        return override_all(data)
    if event == "CHANNEL_DELETE" and isinstance(data, dict):
        with lock:
            forums.pop(str(data.get("id")), None)
            earlier.pop(str(data.get("id")), None)
            known = ours.pop(str(data.get("id")), None)
        if known:
            save()
    return False


def on_response(req, data):
    if req.method == "GET" and CHANNELS.match(req.wyzcord_path):
        return override_all(data)
    return False
