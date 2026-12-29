# SPDX-License-Identifier: GPL-3.0-or-later
"""Shows which devices people are online on.

    native-platforms.txt          "id<TAB>desktop:online mobile:idle", a person's id or a DM channel's
    native-platform-authors.txt   "message id<TAB>user id", since a name in chat doesn't carry its author's id

native.c can only add icons to a name with a name style, so everyone without one gets Discord's plain style. API answers
need it too: one user without a style in a profile or message loses their icons everywhere. Never you, on any of your
accounts: Phoenix's profile editor starts from your style and could save it.
"""

import threading
import time

import account
import chat_rows
import devices as seen
import wyzcord_guilds
import paths
from files import LineFile
from wyzcord_api import (
    MESSAGE_LISTS,
    define_settings,
    introduce,
    known_user,
    my_id,
    top_messages,
    without_style,
)

NAME = "PlatformIndicators"
DESCRIPTION = "Shows which devices people are online on"
CATEGORY = "Profiles"
RESTART_NEEDED = False


def _changed(_value):
    _all[0] = True
    _flush()


SETTINGS = define_settings(
    NAME,
    {
        "list": {
            "type": "bool",
            "label": "Lists",
            "description": "Adds the icons to the member list, friends and DMs",
            "default": True,
            "on_change": _changed,
        },
        "badges": {
            "type": "bool",
            "label": "Profiles",
            "description": "Adds the icons to profiles",
            "default": True,
            "on_change": _changed,
        },
        "messages": {
            "type": "bool",
            "label": "Messages",
            "description": "Adds the icons to names in chat",
            "default": True,
            "on_change": _changed,
        },
    },
)

DEVICES = ("desktop", "mobile", "web", "embedded")
FILE = paths.config_dir() / "native-platforms.txt"

devices = {}  # user id -> {"desktop": "online", ...}, only the devices they're on
dm_users = {}  # DM channel id -> the other person's user id
bots = set()  # user ids of bots: no icons
_styled = set()  # user ids already sent with a display_name_styles in this session
_new = set()  # user ids whose devices changed since the last write
_all = [False]  # True: the next write is the whole file
_file = LineFile()
_writing = threading.Lock()  # a switch comes from another thread


def _id_of(node):
    user = node.get("user")
    if isinstance(user, dict) and user.get("id"):
        return str(user["id"])
    return str(node["user_id"]) if node.get("user_id") else None


def remember(presence, uid):
    cs = presence.get("client_status")
    if not isinstance(cs, dict) or not uid or uid == my_id():
        return
    on = {d: s for d, s in cs.items() if d in DEVICES and s and s != "offline"}
    if (devices.get(uid) or {}) != on:
        devices[uid] = on
        _new.add(uid)


# font 11 is gg sans (Discord's own), effect 1 a solid colour; without colours the text keeps its own
PLAIN_STYLE = {"font_id": 11, "effect_id": 1, "colors": []}


mine = set()  # your ids from GET /users/@me, which can come before READY


def is_you(user):
    return str(user.get("id")) in account.yours | mine | {my_id()}


def walk(node, uid=None):
    """Read presences and give plain users PLAIN_STYLE; True if that changed anything. uid: whose presence
    it is when it doesn't say, as in {"member": {"user": ..., "presence": {...}}}."""
    changed = False
    if isinstance(node, dict):
        uid = _id_of(node) or uid
        if node.get("bot") and node.get("id") and "username" in node and str(node["id"]) not in bots:
            bots.add(str(node["id"]))
            _all[0] = True
        if "client_status" in node:
            remember(node, uid)
        plain = "username" in node and "id" in node and not node.get("bot") and not node.get("display_name_styles")
        if plain and not is_you(node):
            node["display_name_styles"] = dict(PLAIN_STYLE, colors=[])
            _styled.add(str(node["id"]))
            changed = True
        elif "username" in node and "id" in node and node.get("display_name_styles"):
            _styled.add(str(node["id"]))
        for v in node.values():
            if isinstance(v, (dict, list)):
                changed |= walk(v, uid)
    elif isinstance(node, list):
        for v in node:
            if isinstance(v, (dict, list)):
                changed |= walk(v)
    return changed


def remember_dms(channels):
    for ch in channels or []:
        if not isinstance(ch, dict) or ch.get("type") != 1:  # type 1: a DM with one person
            continue
        ids = ch.get("recipient_ids") or [r.get("id") for r in ch.get("recipients") or [] if isinstance(r, dict)]
        if ids and ids[0]:
            dm_users[str(ch["id"])] = str(ids[0])
            _all[0] = True


BEST_FIRST = ("online", "idle", "dnd")


def remember_sessions(sessions):
    """Several sessions on one device count as one, with the best status among them."""
    uid = my_id()
    if not isinstance(sessions, list) or not uid:
        return
    statuses = {device: set() for device in DEVICES}  # the native side has no icon for other clients
    for session in sessions:
        if isinstance(session, dict) and session.get("status"):
            statuses.get((session.get("client_info") or {}).get("client"), set()).add(session["status"])
    on = {
        device: next((s for s in BEST_FIRST if s in several), min(several))  # min: a lone "invisible"
        for device, several in statuses.items()
        if several
    }
    if devices.get(uid) != on:
        devices[uid] = on
        _new.add(uid)


def _line(key, on):
    return f"{key}\t" + " ".join(f"{d}:{on[d]}" for d in DEVICES if d in on)


def lines():
    if not (SETTINGS.store.list or SETTINGS.store.badges or SETTINGS.store.messages):
        return []
    out = [_line(uid, on) for uid, on in list(devices.items()) if on and uid not in bots]
    out += [_line(cid, devices[uid]) for cid, uid in list(dm_users.items()) if devices.get(uid) and uid not in bots]
    return out


def new_lines():
    """The lines of those in _new, empty for someone who went offline."""
    if not (SETTINGS.store.list or SETTINGS.store.badges or SETTINGS.store.messages):
        return []
    who = {uid: uid for uid in list(_new) if uid not in bots}
    who.update((cid, uid) for cid, uid in list(dm_users.items()) if uid in who)
    return [_line(key, devices[uid]) for key, uid in who.items()]


def write():
    """The native side reads the last line of an id."""
    new = [] if _all[0] else [line + "\n" for line in new_lines()]
    if _all[0] or (new and not _file.add(FILE, new)):
        _file.write(FILE, [line + "\n" for line in lines()])
    _all[0] = False
    _new.clear()


# The file isn't rewritten between READY and READY_SUPPLEMENTAL, which brings most presences: the icons would
# vanish for a moment. After this many seconds the next event writes it anyway.
HOLD_S = 10
_hold_until = [0.0]


def _flush():
    if _hold_until[0] and time.monotonic() < _hold_until[0]:
        return
    if _new or _all[0]:
        try:
            with _writing:
                write()
        except OSError:
            _all[0] = True


AUTHORS = chat_rows.ChatFile("platform-authors")  # message id -> author id, for chat names


def note_authors(node):
    """Note who wrote each message (none for bots, wyzcord's own included)."""
    changed = False
    for msg in top_messages(node):
        author = msg["author"]
        uid = str(author.get("id") or "")
        changed |= AUTHORS.set(msg["id"], None if author.get("bot") or not uid or uid in bots else uid)
    if changed:
        AUTHORS.write()


def on_response(req, data):
    if req.method == "GET" and MESSAGE_LISTS.match(req.wyzcord_path):
        note_authors(data)
    if req.wyzcord_path.partition("?")[0] == "/users/@me" and isinstance(data, dict) and data.get("id"):
        mine.add(str(data["id"]))
    changed = walk(data)
    _flush()
    return changed


INTRODUCE = 1000  # people at once, as many as Discord sends


def on_switch(on):
    """Catches up on what Discord said while the plugin was off. Phoenix gets the people without a name style once more:
    walk() gives them one on the way, and their names are drawn again."""
    if not on:
        return
    online = dict(seen.online)
    for uid in set(devices) - set(online):
        devices[uid] = {}
    for uid, status in online.items():
        remember({"client_status": status}, uid)
    remember_sessions(list(seen.sessions))
    remember_dms(wyzcord_guilds.private_channels())
    people = {*online, *list(seen.friends), *list(dm_users.values())} - account.yours - {my_id()}
    bots.update(uid for uid in people if (known_user(uid) or {}).get("bot"))
    _hold_until[0] = 0.0
    _all[0] = True
    _flush()
    plain = without_style(people - bots)
    for i in range(0, len(plain), INTRODUCE):
        introduce(plain[i : i + INTRODUCE])


def on_resend(event, data):
    """A message another plugin sends again: its names need the style too."""
    return walk(data)


def on_dispatch(event, data):
    if event in ("MESSAGE_CREATE", "MESSAGE_UPDATE"):
        note_authors(data)
    if event == "READY":
        _styled.clear()
        _hold_until[0] = time.monotonic() + HOLD_S
    elif event == "READY_SUPPLEMENTAL":
        _hold_until[0] = 0.0
    if event == "READY" and isinstance(data, dict):
        remember_dms(data.get("private_channels"))
        remember_sessions(data.get("sessions"))
    elif event == "SESSIONS_REPLACE":
        remember_sessions(data)
    elif event == "CHANNEL_CREATE" and isinstance(data, dict):
        remember_dms([data])
    changed = walk(data) if isinstance(data, (dict, list)) else False
    # before Phoenix gets the event: it redraws those names once, then keeps the drawing
    _flush()
    if event == "READY_SUPPLEMENTAL":
        need = (set(devices) | set(dm_users.values())) - _styled - bots - account.yours - {my_id()}
        plain = without_style(need)
        for i in range(0, len(plain), INTRODUCE):
            introduce(plain[i : i + INTRODUCE])
    elif event == "PRESENCE_UPDATE" and isinstance(data, dict):
        uid = _id_of(data)
        if uid and uid in devices and devices[uid] and uid not in _styled and uid not in bots and not is_you({"id": uid}):
            plain = without_style([uid])
            if plain:
                introduce(plain)
    return changed
