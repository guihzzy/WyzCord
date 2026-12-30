# SPDX-License-Identifier: GPL-3.0-or-later
"""Shows circular avatars of users currently watching your Discord stream in the voice panel."""

import chat_rows
import logins
from wyzcord_api import connection_data, define_settings, known_user, my_id, notify

NAME = "WhosWatching"
DESCRIPTION = "Shows avatars of spectators watching your stream in the voice panel"
CATEGORY = "Voice"
NATIVE = True
RESTART_NEEDED = False

FILE = chat_rows.ChatFile("whos-watching")
state = {"key": None, "viewers": [], "stamp": 0}
by_pid = {}  # discord pid -> {"key": stream_key, "viewers": [...], "me": user_id}


class Here:
    pid = None
    session = None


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
    state["stamp"] += 1
    FILE.clear()
    if by_pid:
        FILE.option("scoped", "1")
        FILE.option("avatars", "")
        for pid, info in list(by_pid.items()):
            me = str(info.get("me") or "")
            viewers = [str(v) for v in info.get("viewers") or () if str(v) and str(v) != me]
            if info.get("key") and viewers:
                urls = [_avatar_url(v) for v in viewers[:12]]
                FILE.set(str(pid), " ".join(urls))
        FILE.option("stamp", str(state["stamp"]))
        FILE.write()
        return

    me = str(my_id() or "")
    key = state["key"]
    viewers = [str(v) for v in state["viewers"] if str(v) and str(v) != me]
    FILE.option("scoped", "0")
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


def _bucket(here):
    pid = logins.current_pid() or here.pid
    if pid:
        here.pid = pid
        return by_pid.setdefault(pid, {"key": None, "viewers": [], "me": str(my_id() or "")})
    return state


def on_dispatch(event, data):
    if not isinstance(data, dict):
        return False

    here = connection_data(Here)
    b = _bucket(here)
    me = str(my_id() or "")
    if me and "me" in b:
        b["me"] = me

    if event == "READY":
        here.session = data.get("session_id")
        b["key"] = None
        b["viewers"] = []
        _write()
        return False

    if event == "VOICE_STATE_UPDATE":
        if me and str(data.get("user_id")) == me and (not here.session or data.get("session_id") == here.session):
            if not data.get("channel_id") or data.get("self_stream") is False:
                if b["key"] or b["viewers"]:
                    b["key"] = None
                    b["viewers"] = []
                    _write()
        return False

    stream_key = data.get("stream_key")
    if not _is_my_stream(stream_key):
        return False

    if event in ("STREAM_CREATE", "STREAM_UPDATE"):
        old_set = set(b["viewers"])
        raw = data.get("viewer_ids")
        new_viewers = [str(v) for v in raw] if isinstance(raw, list) else b["viewers"]
        b["key"] = stream_key
        b["viewers"] = new_viewers
        if event == "STREAM_UPDATE" and SETTINGS.store.notify_join:
            joined = [v for v in new_viewers if v not in old_set and v != me]
            if joined:
                names = ", ".join(_viewer_name(v) for v in joined)
                notify(f"{names} started watching your stream.")
        _write()
    elif event == "STREAM_DELETE":
        if b["key"] == stream_key:
            b["key"] = None
            b["viewers"] = []
            _write()

    return False
