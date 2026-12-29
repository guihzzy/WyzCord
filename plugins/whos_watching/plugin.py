# SPDX-License-Identifier: GPL-3.0-or-later
"""Shows who is currently watching your Discord stream in the voice panel."""

import chat_rows
from wyzcord_api import define_settings, known_user, my_id, notify

NAME = "WhosWatching"
DESCRIPTION = "Mostra no painel de voz quem esta assistindo a sua transmissao"
CATEGORY = "Voice"
NATIVE = True
RESTART_NEEDED = False

FILE = chat_rows.ChatFile("whos-watching")
state = {"key": None, "viewers": []}


def _viewer_name(uid):
    u = known_user(str(uid)) or {}
    return u.get("global_name") or u.get("username") or str(uid)


def _write(_value=None):
    key = state["key"]
    viewers = [v for v in state["viewers"] if str(v) != str(my_id() or "")]
    if not key or (not viewers and not SETTINGS.store.show_empty):
        FILE.option("streaming", "")
        FILE.option("text", "")
        FILE.write()
        return

    if not viewers:
        text = "Transmitindo · 0 espectadores"
    else:
        names = [_viewer_name(v) for v in viewers]
        shown = ", ".join(names[:4])
        extra = f" +{len(names) - 4}" if len(names) > 4 else ""
        text = f"Assistindo ({len(names)}): {shown}{extra}"

    FILE.option("streaming", "1")
    FILE.option("text", text)
    FILE.write()


SETTINGS = define_settings(
    NAME,
    {
        "show_empty": {
            "type": "bool",
            "label": "Mostrar com 0 espectadores",
            "description": "Exibe a linha mesmo quando ninguem estiver assistindo ainda",
            "default": True,
            "on_change": _write,
        },
        "notify_join": {
            "type": "bool",
            "label": "Notificar novos espectadores",
            "description": "Envia uma notificacao quando alguem comecar a assistir sua live",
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
        if me and str(data.get("user_id")) == str(me) and not data.get("channel_id"):
            if state["key"]:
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
                notify(f"{names} comecou a assistir sua transmissao.")
        _write()
    elif event == "STREAM_DELETE":
        if state["key"] == stream_key:
            state["key"] = None
            state["viewers"] = []
            _write()

    return False
