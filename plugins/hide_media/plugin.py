# SPDX-License-Identifier: GPL-3.0-or-later
# Parts are based on Vencord's HideMedia (index.tsx), GPL-3.0-or-later,
# Copyright (c) 2022 Vendicated and contributors.
# Other parts are based on phoecord's hide_media.rs, GPL-3.0-or-later,
# Copyright (C) 2026 Cheterin Group. Changed for wyzcord, December 2026.
"""A button on messages that hides their attachments, embeds, stickers and components. native.c leaves the stickers
out: Phoenix takes no change to them, so stripped ones couldn't come back."""

import json
import threading

import chat_rows
import message_notes
import wyzcord_native
from wyzcord_api import (
    EDIT_MESSAGE,
    MESSAGE_LISTS,
    Recent,
    api,
    block,
    config,
    fetch_message,
    hooks,
    is_message,
    json_body,
    menu_update,
    message_button,
    message_menu,
    message_note,
    notify,
    save_config,
    send_event,
    set_json_body,
    walk,
)

NAME = "HideMedia"
DESCRIPTION = "Hides the pictures, files and embeds of any message you choose"
CATEGORY = "Chat"
HOW = None
NATIVE = True
PARTLY_NATIVE = True
RESTART_NEEDED = False

STICKERS = "sticker_items"
MEDIA = ("attachments", "embeds", "components")
MAX_HIDDEN = 1000  # past that the oldest is shown again

seen = Recent(2000)  # message id -> untouched copy, to send again
emptied = Recent(5000)  # ids of messages that Phoenix has without their media
whole = Recent(5000)  # and those it surely has with them again, though they are still on the list
lock = threading.Lock()
NOTE = "Media hidden"
ROW_TEXT = "media hidden"  # not LABEL: that would be the plugin's own name
COLOR = "949ba4"  # Discord's muted grey

FILE = chat_rows.ChatFile("hide-media")
FILE.option("color", COLOR)
STICKER_FILE = chat_rows.ChatFile("hide-stickers")
_labels = {"written": None, "notes": set()}
with_media = Recent(5000)  # ids of messages that have something to hide


def hidden():
    return list(config(NAME).get("hidden") or [])


def hides_stickers():
    return wyzcord_native.plugin_active("hide-media")


def write_labels():
    """A note under each, or native-hide-media.txt. Only if the list changed."""
    ids = hidden()
    with lock:
        if ids == _labels["written"]:
            return
        _labels["written"] = ids
        gone = _labels["notes"] - set(ids)
        _labels["notes"] = set(ids)
    # before the notes: they make Phoenix draw the messages again
    STICKER_FILE.clear()
    for mid in ids:
        STICKER_FILE.set(mid, "1")
    STICKER_FILE.write()
    message_note(NAME, gone, None)
    noted = message_note(NAME, ids, NOTE)
    FILE.clear()
    for mid in [] if noted else ids:
        FILE.set(mid, ROW_TEXT)
    FILE.write()


def has_media(msg):
    if any(msg.get(k) for k in MEDIA) or msg.get(STICKERS) and hides_stickers():
        return True
    return any(has_media((s or {}).get("message") or {}) for s in msg.get("message_snapshots") or [])


def strip(msg, forwarded=False):
    changed = False
    for k in (*MEDIA, STICKERS) if forwarded else MEDIA:
        if msg.get(k):
            msg[k] = []
            changed = True
    for s in msg.get("message_snapshots") or []:
        inner = (s or {}).get("message")
        if isinstance(inner, dict):
            changed |= strip(inner, forwarded=True)
    return changed


def empty(msg):
    if not strip(msg):
        return False
    emptied[str(msg["id"])] = True
    whole.pop(str(msg["id"]), None)
    return True


def note(msg):
    """An edit without the lists says nothing new."""
    mid = str(msg["id"])
    if has_media(msg):
        with_media[mid] = True
    elif "attachments" in msg:
        with_media.pop(mid, None)
    menu_update("button", mid)


def can_hide(mid):
    return mid in with_media and mid not in hidden()


def remember(msg):
    with lock:
        seen[str(msg["id"])] = json.loads(json.dumps(msg))


def follow(update):
    """One without its author: what is sent again later must not undo it."""
    mid = str(update.get("id"))
    with lock:
        if mid in seen:
            seen[mid].update(json.loads(json.dumps(update)))
        now = seen.get(mid, update)
    if any(k in update for k in MEDIA):
        note(now)
    return mid in hidden() and empty(update)


def fix(node):
    ids = set(hidden())

    def fn(d):
        if not is_message(d):
            return False
        remember(d)
        note(d)
        if str(d["id"]) in ids:
            return empty(d)
        emptied.pop(str(d["id"]), None)
        return False

    return walk(node, fn)


EVENTS = ("READY", "MESSAGE_CREATE", "MESSAGE_UPDATE")


def on_dispatch(event, data):
    if event == "READY":
        write_labels()  # once settings are loaded
    if event in ("MESSAGE_CREATE", "MESSAGE_UPDATE") and isinstance(data, dict):
        changed = fix(data)
        return changed if is_message(data) else follow(data) or changed
    return False


def on_resend(event, data):
    return str(data.get("id")) in hidden() and empty(data)


def on_response(req, data):
    if req.method == "GET" and MESSAGE_LISTS.match(req.wyzcord_path):
        return fix(data)
    return False


SHOW_FIRST = "HideMedia hides this message's files, so nothing was changed. Click Show Media on it, then edit it again."
ONCE_MORE = "HideMedia had hidden this message's files, so nothing was changed. To remove them, try once more."


def on_save(req):
    """An edit with an emptied list would delete your files."""
    m = EDIT_MESSAGE.match(req.wyzcord_path) if req.method == "PATCH" else None
    if not m or m[2] not in emptied and (m[2] in whole or m[2] not in hidden()):
        return None
    body = json_body(req)
    if not isinstance(body, dict) or not any(k in body for k in MEDIA):
        return None
    if m[2] not in emptied and not hooks["plugin_enabled"](NAME):  # wyzcord restarted: nobody knows what Phoenix has
        whole[m[2]] = True
        notify(ONCE_MORE)
        return block(400, {"message": ONCE_MORE, "code": 50035})
    for k in MEDIA:
        if not body.get(k):
            body.pop(k, None)
    added = body.get("attachments")
    if added and m[2] in emptied:
        with lock:
            real = seen.get(m[2])
        if real is None:
            notify(SHOW_FIRST)
            return block(400, {"message": SHOW_FIRST, "code": 50035})
        there = {str(a.get("id")) for a in added}
        body["attachments"] = [a for a in real.get("attachments") or [] if str(a.get("id")) not in there] + added
    set_json_body(req, body)
    return None


def on_switch(on):
    """Off: Phoenix gets the media back."""
    if on:
        for mid in hidden():
            with lock:
                msg = {k: seen[mid].get(k) for k in ("id", "channel_id", *MEDIA)} if mid in seen else None
            if msg and empty(msg):
                send_event("MESSAGE_UPDATE", msg)
        write_labels()
        return
    for mid in list(emptied):
        with lock:
            msg = json.loads(json.dumps(seen[mid])) if mid in seen else None
        if msg:
            del emptied[mid]
            whole[mid] = True
            msg.pop("reactions", None)
            send_event("MESSAGE_UPDATE", msg)
    message_notes.remove_plugin(NAME)
    _labels.update(written=None, notes=set())


def fetch(cid, mid):
    with lock:
        if mid in seen:
            return json.loads(json.dumps(seen[mid]))
    msg, _problem = fetch_message(cid, mid)
    if msg:
        remember(msg)
    return msg


def guild_of(cid, msg):
    if msg.get("guild_id"):
        return str(msg["guild_id"])
    status, channel = api("GET", f"/channels/{cid}")
    return channel.get("guild_id") if status == 200 and isinstance(channel, dict) else None


def toggle(cid, mid):
    """Returns what went wrong, or None."""
    ids = hidden()
    msg = fetch(cid, mid)
    hide = mid not in ids
    if hide:
        if msg and not has_media(msg):
            if msg.get(STICKERS):
                return "This version of Discord doesn't let wyzcord hide stickers."
            return "That message has no attachments, embeds or stickers."
        ids.append(mid)
    else:
        ids.remove(mid)
    cfg = config(NAME)
    cfg["hidden"] = ids[-MAX_HIDDEN:]
    save_config(NAME, cfg)
    write_labels()
    menu_update("button", mid)
    if not msg:
        done = "Media hidden." if hide else "Media shown."
        return done + " (Couldn't load the message: it changes when the channel is opened again.)"
    gid = guild_of(cid, msg)
    if gid:
        msg["guild_id"] = gid  # Phoenix ignores a server message's update without it
    msg.pop("reactions", None)  # Phoenix keeps its own
    if hide:
        empty(msg)
    else:
        emptied.pop(mid, None)
    send_event("MESSAGE_UPDATE", msg)
    return None


message_button(NAME, "hide", "Hide Media", toggle, icon="EyeSlash", when=can_hide)
message_button(NAME, "show", "Show Media", toggle, icon="Eye", when=lambda mid: mid in hidden())
message_menu(NAME, "toggle", "Hide / Show Media", toggle, icon="EyeSlash")
