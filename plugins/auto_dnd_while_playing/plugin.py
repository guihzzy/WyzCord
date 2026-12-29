# SPDX-License-Identifier: GPL-3.0-or-later
"""Sets another status while a game runs, unless you're invisible. It goes by the activities Phoenix sends, and those
have the game's name but not its program file.

Phoenix doesn't know about the other status, and would save it to your account if it did. So with Do Not Disturb, what
would ping you gets the SUPPRESS_NOTIFICATIONS flag on its way in. That draws a bell on a message, so a moment later
Phoenix gets the real flags. Your friends' calls don't ring, as with Discord's own Do Not Disturb."""

import threading
import weakref

import wyzcord_guilds
from logs import log, what
from wyzcord_api import (
    COMPETING,
    LISTENING,
    PLAYING,
    STREAMING,
    SUPPRESS_NOTIFICATIONS,
    WATCHING,
    config,
    connection_data,
    define_settings,
    is_mine,
    my_id,
    presence_of,
    resend_presence,
    save_config,
    send_event,
    this_account,
)

NAME = "AutoDndWhilePlaying"
DESCRIPTION = "Changes your status while a game runs and puts it back afterwards"
HOW = "Choose the games and apps in its settings"
CATEGORY = "Utility"
RESTART_NEEDED = False
RUN_LAST = True  # the other plugins get the message with its own flags

APPS = (PLAYING, STREAMING, LISTENING, WATCHING, COMPETING)  # activity types; a custom status is no app
SEEN_MOST = 15
NOT_TYPED = str.maketrans({"\u2122": "", "\u00ae": "", "\u00a9": "", "\u2019": "'"})  # "Rainbow Six\u00ae Siege"
lock = threading.RLock()


def tidy(name):
    return " ".join(str(name or "").split())


def key_of(name):
    return tidy(name.translate(NOT_TYPED)).casefold().removesuffix(".exe")


def parts(text):
    """A game's name can have a comma too, so both the list and a name are compared in pieces."""
    return [part for part in map(tidy, text.split(",")) if key_of(part)]


def places(name, listed):
    """Where the name's pieces start in the list's."""
    name, listed = [key_of(p) for p in parts(name)], [key_of(p) for p in listed]
    return [i for i in range(len(listed) - len(name) + 1) if name and listed[i : i + len(name)] == name]


def names_of(activities):
    found = [tidy(a.get("name")) for a in activities if isinstance(a, dict) and a.get("type") in APPS]
    return [n for n in dict.fromkeys(found) if key_of(n)]


def seen():
    names = config(NAME).get("seen")
    return [n for n in names if isinstance(n, str)] if isinstance(names, list) else []


def remember(names):
    """What was seen is only kept on this computer."""
    with lock:
        old = seen()
        new = [n for n in names if n not in old]
        if new:
            try:
                save_config(NAME, {**config(NAME), "seen": (new + old)[:SEEN_MOST]})
            except OSError as error:  # the status still changes
                log.warning("AutoDndWhilePlaying: what runs wasn't noted: %s", what(error))


def choose(name, on):
    with lock:
        listed = parts(SETTINGS.store.games)
        for i in reversed(places(name, listed)):
            del listed[i : i + len(parts(name))]
        SETTINGS.set("games", ", ".join(listed + ([name] if on else [])))


def switches():
    names, listed = seen(), parts(SETTINGS.store.games)
    text = (
        "Switch on the ones that should change your status, or none for every game"
        if names
        else "Play something with this plugin on, and it shows up here"
    )
    rows = {"seen": {"type": "info", "label": "Games and apps seen lately", "description": text}}
    for name in names:
        rows[f"app:{name}"] = {
            "type": "bool",
            "label": name,
            "description": "",
            "get": lambda name=name: bool(places(name, listed)),
            "set": lambda on, name=name: choose(name, on),
        }
    return rows


def _changed(_value):
    resend_presence()


SETTINGS = define_settings(
    NAME,
    {
        "statusToSet": {
            "type": "select",
            "label": "Status to set",
            "description": "Your status while a game runs",
            "default": "dnd",
            "options": [
                ("online", "Online"),
                ("idle", "Idle"),
                ("dnd", "DND (no notifications)"),
                ("invisible", "Invisible"),
            ],
            "on_change": _changed,
        },
        "games": {
            "type": "string",
            "label": "Only for these games and apps",
            "description": "Names separated by commas, or empty for every game",
            "default": "",
            "on_change": _changed,
        },
    },
    more=switches,
)


def counts(activities):
    """Without a list every game does. An app that isn't a game, such as Spotify, only does if it's on the list."""
    listed = parts(SETTINGS.store.games)
    if not listed:
        return any(isinstance(a, dict) and a.get("type") == PLAYING for a in activities)
    return any(places(name, listed) for name in names_of(activities))


def on_send(op, d):
    p = presence_of(op, d)
    if not p:
        return False
    acts = p.get("activities")
    if not isinstance(acts, list):
        return False
    remember(names_of(acts))
    target = SETTINGS.store.statusToSet
    change = counts(acts) and p.get("status") not in (target, "invisible")
    here = connection_data(Quiet)
    here.account = this_account() or here.account
    here.switch(change and target == "dnd")  # your own Do Not Disturb is Phoenix's to keep
    if change:
        p["status"] = target
    return change


FLAGS_AFTER = 1.0  # seconds. Phoenix pings at once
ALL_MESSAGES = 0  # message_notifications
_flags = {}  # message id -> the update that brings its own flags back
_all = weakref.WeakSet()
_playing = {}  # account -> is it quiet? As it last said, since a closed Discord's connection stays for a while


class Quiet:
    """One connection's: another Discord can be open with another account, and no game."""

    def __init__(self):
        self.account = None
        self.on = False
        self.levels = {}  # server id -> your user_guild_settings for it
        self.calls = {}  # channel id -> a call that rings you, as Discord sent it
        _all.add(self)

    def switch(self, on):
        with lock:
            _playing[self.account or my_id()] = on
            if self.on == on:
                return
            self.on = on
            calls = list(self.calls.values())
            quiet = {account for account, plays in _playing.items() if plays}
        log.info("AutoDndWhilePlaying: %s", "no pings while a game runs" if on else "pings are back")
        for call in calls:  # every open Discord gets this
            send_event("CALL_UPDATE", dict(call, ringing=[u for u in call["ringing"] if str(u) not in quiet]))


def is_quiet():
    """For OnePingPerDM: in the Discord that the event is for."""
    return connection_data(Quiet).on


def on_switch(on):
    """Switched on, on_send() gets the last presence once more."""
    if not on:
        with lock:
            _playing.clear()
        for quiet in list(_all):
            quiet.switch(False)
            with lock:
                quiet.calls.clear()


def note_levels(entries):
    for e in entries or []:
        if isinstance(e, dict) and e.get("guild_id"):
            connection_data(Quiet).levels[str(e["guild_id"])] = e


def _level(entry):
    """None: as set further up. A mute that ends by itself doesn't count."""
    if entry.get("muted") and not (entry.get("mute_config") or {}).get("end_time"):
        return -1
    level = entry.get("message_notifications")
    return level if level in (0, 1, 2) else None  # 3: the server's default


def may_ping(msg):
    """In doubt yes: it only costs an update. Without this, each message in a busy server would need one."""
    author, me = str((msg.get("author") or {}).get("id")), this_account()
    if author == me or (me is None and is_mine(author)):
        return False
    gid = str(msg.get("guild_id") or "")
    if not gid or msg.get("mention_everyone") or msg.get("mention_roles"):
        return True
    if any(isinstance(u, dict) and is_mine(u.get("id")) for u in msg.get("mentions") or []):
        return True
    cid = str(msg.get("channel_id"))
    channel = wyzcord_guilds.channel(cid)
    entry = connection_data(Quiet).levels.get(gid)
    if channel is None or entry is None or channel["type"] in (None, *wyzcord_guilds.THREAD_TYPES):
        return True
    own = {str(o.get("channel_id")): o for o in entry.get("channel_overrides") or [] if isinstance(o, dict)}
    for place in (own.get(cid), own.get(str(channel["parent_id"])), entry):
        level = _level(place) if place else None
        if level is not None:
            return level == ALL_MESSAGES
    return (wyzcord_guilds.guild(gid) or {}).get("default_notifications") in (ALL_MESSAGES, None)


def make_quiet(msg):
    flags = msg.get("flags") or 0
    if flags & SUPPRESS_NOTIFICATIONS or not msg.get("id") or not may_ping(msg):
        return False
    update = {k: msg[k] for k in ("id", "channel_id", "guild_id") if msg.get(k)}
    with lock:
        if not _flags:
            timer = threading.Timer(FLAGS_AFTER, flags_back)
            timer.daemon = True
            timer.start()
        _flags[str(msg["id"])] = dict(update, flags=flags)
    msg["flags"] = flags | SUPPRESS_NOTIFICATIONS
    return True


def flags_back():
    with lock:
        updates = list(_flags.values())
        _flags.clear()
    for update in updates:
        send_event("MESSAGE_UPDATE", update)


def on_call(event, data):
    cid = str(data.get("channel_id"))
    ringing = data.get("ringing")
    here = connection_data(Quiet)
    with lock:
        if event == "CALL_DELETE" or not isinstance(ringing, list) or not any(map(is_mine, ringing)):
            here.calls.pop(cid, None)
            return False
        here.calls[cid] = {
            k: data[k] for k in ("channel_id", "guild_id", "message_id", "region", "ringing") if k in data
        }
        if here.on:
            data["ringing"] = [uid for uid in ringing if not is_mine(uid)]
        return here.on


EVENTS = (
    "READY",
    "USER_GUILD_SETTINGS_UPDATE",
    "MESSAGE_CREATE",
    "MESSAGE_UPDATE",
    "MESSAGE_DELETE",
    "CALL_CREATE",
    "CALL_UPDATE",
    "CALL_DELETE",
)


def on_dispatch(event, data):
    if not isinstance(data, dict):
        return False
    if event == "READY":
        here = connection_data(Quiet)
        here.levels.clear()
        here.calls.clear()
        settings = data.get("user_guild_settings")
        note_levels(settings.get("entries") if isinstance(settings, dict) else settings)
        for g in data.get("guilds") or []:  # one without an entry has the server's default
            if isinstance(g, dict) and g.get("id"):
                here.levels.setdefault(str(g["id"]), {})
    elif event == "USER_GUILD_SETTINGS_UPDATE":
        note_levels([data])
    elif event[:5] == "CALL_":
        return on_call(event, data)
    elif event == "MESSAGE_CREATE":
        return is_quiet() and make_quiet(data)
    elif event == "MESSAGE_DELETE" or (event == "MESSAGE_UPDATE" and "flags" in data):  # gone, or the newest flags
        with lock:
            _flags.pop(str(data.get("id")), None)
    return False
