# SPDX-License-Identifier: GPL-3.0-or-later
"""Shows circular avatars of users currently watching your Discord stream in the voice panel."""

import chat_rows
from wyzcord_api import define_settings, known_user, my_id, notify

NAME = "WhosWatching"
DESCRIPTION = "Shows avatars of spectators watching your stream in the voice panel"
CATEGORY = "Voice"
NATIVE = True
RESTART_NEEDED = False

FILE = chat_rows.ChatFile("whos-watching")
state = {"key": None, "viewers": [], "stamp": 0}


def _viewer_name(uid):
    u = known_user(str(uid)) or {}
    return u.get("global_name") or u.get("username") or str(uid)


def _avatar_url(uid):
    s = str(uid)
    u = known_user(s) or {}
    av = u.get("avatar")
    if av:
        ext = "gif" if str(av).startswith("a_") else "webp"
        return f"https://cdn.discordapp.com/avatars/{s}/{av}.{ext}?size=64"
    try:
        idx = (int(s) >> 22) % 6
    except ValueError:
        idx = 0
    return f"https://cdn.discordapp.com/embed/avatars/{idx}.png"


def _write(_value=None):
    me = str(my_id() or "")
    key = state["key"]
    viewers = [str(v) for v in state["viewers"] if str(v) and str(v) != me]
    state["stamp"] += 1
    if not key or not viewers:
        FILE.option("avatars", "")
        FILE.option("stamp", str(state["stamp"]))
        FILE.write()
        return

    urls = [_avatar_url(v) for v in viewers[:12]]
    FILE.option("avatars", " ".join(urls))
    FILE.option("stamp", str(state["stamp"]))
    FILE.write()


SETTINGS = define_settings(
    NAME,
    {
        "notify_join": {
            "type": "bool",
            "label": "Notify when someone watches",
            "description": "Send a notification when someone starts watching your stream",
            "default": False,
        },
    },
)


def _is_my_stream(stream_key):
    me = my_id()
    if not me or not isinstance(stream_key, str):
        return False
    return stream_key.rsplit(":", 1)[-1] == str(me)


EVENTS = ("READY", "STREAM_CREATE", "STREAM_UPDATE", "STREAM_DELETE", "VOICE_STATE_UPDATE")


def on_dispatch(event, data):
    if not isinstance(data, dict):
        return False

    if event == "READY":
        state["key"] = None
        state["viewers"] = []
        _write()
        return False

    if event == "VOICE_STATE_UPDATE":
        me = my_id()
        if me and str(data.get("user_id")) == str(me):
            if not data.get("channel_id") or data.get("self_stream") is False:
                if state["key"] or state["viewers"]:
                    state["key"] = None
                    state["viewers"] = []
                    _write()
        return False

    stream_key = data.get("stream_key")
    if not _is_my_stream(stream_key):
        return False

    if event in ("STREAM_CREATE", "STREAM_UPDATE"):
        old_set = set(state["viewers"])
        raw = data.get("viewer_ids")
        new_viewers = [str(v) for v in raw] if isinstance(raw, list) else state["viewers"]
        state["key"] = stream_key
        state["viewers"] = new_viewers
        if event == "STREAM_UPDATE" and SETTINGS.store.notify_join:
            joined = [v for v in new_viewers if v not in old_set and v != str(my_id() or "")]
            if joined:
                names = ", ".join(_viewer_name(v) for v in joined)
                notify(f"{names} started watching your stream.")
        _write()
    elif event == "STREAM_DELETE":
        if state["key"] == stream_key:
            state["key"] = None
            state["viewers"] = []
            _write()

    return False
