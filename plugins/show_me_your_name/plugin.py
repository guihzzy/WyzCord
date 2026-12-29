# SPDX-License-Identifier: GPL-3.0-or-later
# Parts are based on Vencord's ShowMeYourName (index.tsx), GPL-3.0-or-later,
# Copyright (c) 2023 rini.
# Other parts are based on phoecord's show_me_your_name.rs, GPL-3.0-or-later,
# Copyright (C) 2026 Cheterin Group. Changed for wyzcord, December 2026.
"""Shows usernames next to nicknames above messages. Where native.c can't draw them, they are written into the
message's nick. Phoenix copies a nick into its member store and from there into the Change Nickname box, so your own
messages are never changed, and on_save takes our part out of a nickname you save."""

import json
import re
import time

import account
import chat_rows
import wyzcord_native
from files import LineFile, until_written
from logs import log, what
from wyzcord_api import (
    MEMBER_PATH,
    MY_DETAILS,
    Recent,
    ask_if_left,
    data_dir,
    define_settings,
    fits,
    hooks,
    json_body,
    notify,
    set_json_body,
    someone_else,
    top_messages,
)

NAME = "ShowMeYourName"
DESCRIPTION = "Shows other people's usernames next to nicknames or in place of them"
CATEGORY = "Appearance"
NATIVE = True
PARTLY_NATIVE = True

SETTINGS = define_settings(
    NAME,
    {
        "mode": {
            "type": "select",
            "label": "Names",
            "description": "Which names show and in which order",
            "default": "user-nick",
            "options": [
                ("user-nick", "Username + grey nickname"),
                ("nick-user", "Nickname + grey username"),
                ("user", "Username only"),
                ("nick", "Nickname only"),
            ],
        },
        "friendNicknames": {
            "type": "select",
            "label": "Friend nicknames",
            "description": "When the nickname you gave a friend is used",
            "default": "dms",
            "options": [
                ("dms", "Friend nicknames in DMs only"),
                ("always", "Friend nickname wins"),
                ("fallback", "Server nickname wins"),
            ],
        },
        "displayNames": {
            "type": "bool",
            "label": "Use display names",
            "description": "Shows the display name where the username would be",
            "default": False,
        },
        "inReplies": {
            "type": "bool",
            "label": "In replies",
            "description": "Changes the names in reply previews too",
            "default": False,
        },
    },
)

MESSAGE_PATHS = re.compile(r"/messages|/pins")
friend_nicks = {}  # user id -> your nickname for that friend
FILE = chat_rows.ChatFile("show-me-your-name")
SEP = "\x1f"
CONTROL = re.compile(r"[\x00-\x1f\x7f]+")
_drawn = {"asked": -1e9, "on": False, "new": False}
written = Recent(5000)  # user id -> {a name we wrote for them: [what is before their nickname in it, what is after]}
WRITTEN = data_dir() / "written-names.txt"  # the same, as Phoenix keeps them when wyzcord starts again
_file = LineFile()
FRIEND_PATH = re.compile(r"^/users/@me/relationships/(\d+)$")
dm_channels = set()


def note_relationship(r):
    if not isinstance(r, dict):
        return
    uid = r.get("id") or r.get("user_id") or (r.get("user") or {}).get("id")
    if not uid:
        return
    if r.get("nickname") and fits(r, "nickname"):
        friend_nicks[uid] = r["nickname"]
    else:
        friend_nicks.pop(uid, None)


def note_channel(c):
    if isinstance(c, dict) and c.get("id") and c.get("type") in (1, 3):
        dm_channels.add(c["id"])


def in_dm(m):
    return not isinstance(m.get("member"), dict) and not m.get("guild_id") and m.get("channel_id") in dm_channels


def nickname_of(m):
    """The first name there is, best one first."""
    author, member = m["author"], m.get("member")
    server = member.get("nick") if isinstance(member, dict) else None
    friend = friend_nicks.get(author.get("id"))
    best = {
        "always": (friend, server),
        "fallback": (server, friend),
        "dms": (friend if in_dm(m) else None, server),
    }[SETTINGS.store.friendNicknames]
    return next(filter(None, (*best, author.get("global_name"), author["username"])))


def names_for(m):
    """(the name to show, a second one or None). The mode's id says which names, in order."""
    author = m["author"]
    username = SETTINGS.store.displayNames and author.get("global_name") or author["username"]
    names = {"user": username, "nick": nickname_of(m)}
    first, *second = (names[part] for part in SETTINGS.store.mode.split("-"))
    if not second:
        return first, None
    if first.casefold() == second[0].casefold():
        return names["nick"], None
    return first, second[0]


def can_draw():
    """Asked every few seconds at most."""
    now = time.monotonic()
    if now - _drawn["asked"] > 5:
        _drawn.update(asked=now, on=wyzcord_native.plugin_active("show-me-your-name"))
    return _drawn["on"]


def theirs(m):
    author = m.get("author") if isinstance(m, dict) else None
    return isinstance(author, dict) and bool(author.get("username")) and someone_else(author.get("id"))


def parts(m):
    """As native.c wants them; all empty for you."""
    if not theirs(m):
        return ["", "", "", ""]
    author = m["author"]
    names = (author["username"], author.get("global_name"), friend_nicks.get(author.get("id")), in_dm(m) and "1")
    return [CONTROL.sub(" ", str(x or "")) for x in names]


def note(m):
    """Writes down the names of the author and of the one they reply to."""
    if not m.get("id") or not isinstance(m.get("author"), dict):
        return  # an update without its author: the line stays
    ref = m.get("referenced_message")
    if isinstance(ref, dict):
        ref = parts({"channel_id": m.get("channel_id"), "guild_id": m.get("guild_id"), **ref})
    names = [*parts(m), *(ref or [])]
    _drawn["new"] |= FILE.set(m["id"], SEP.join(names) if any(names) else None)


def load():
    try:
        for line in WRITTEN.read_text(encoding="utf-8").splitlines():
            uid, _, names = line.partition("\t")
            written[uid] = {str(name): [str(a), str(b)] for name, (a, b) in json.loads(names).items()}
    except FileNotFoundError:
        pass
    except (OSError, ValueError, TypeError, AttributeError) as e:
        log.warning("ShowMeYourName: could not read %s: %s", WRITTEN.name, what(e))


load()


def keep(uid):
    def line(u):
        return f"{u}\t{json.dumps(written.get(u, {}))}\n"

    if not _file.add(WRITTEN, [line(uid)]):
        until_written(WRITTEN, lambda: _file.write(WRITTEN, [line(u) for u in written]))


def note_written(uid, name, around):
    if written.get(uid, {}).get(name) != around:
        written[uid] = {**written.get(uid, {}), name: around}
        keep(uid)


def rename(m):
    if not theirs(m):
        return False
    uid = str(m["author"]["id"])
    member = m.get("member")
    now = member.get("nick") if isinstance(member, dict) else m["author"].get("global_name")
    if now and now in written.get(uid, ()):
        return False  # already ours: a copy sent again
    name, second = names_for(m)
    around = ["", ""]
    if second:
        around = [f"{name} (", ")"] if SETTINGS.store.mode == "user-nick" else ["", f" ({second})"]
        name = f"{name} ({second})"
    if isinstance(member, dict):  # a server message shows the member's nick
        if (member.get("nick") or m["author"].get("global_name") or m["author"]["username"]) == name:
            return False
        member["nick"] = name
        note_written(uid, name, around)
        return True
    if (m["author"].get("global_name") or m["author"]["username"]) == name:
        return False
    m["author"]["global_name"] = name
    note_written(uid, name, around)
    return True


def fix_message(m):
    if can_draw():
        note(m)
        return False
    changed = rename(m)
    ref = m.get("referenced_message")
    if isinstance(ref, dict) and SETTINGS.store.inReplies:
        changed |= rename(ref)
    return changed


def write():
    if _drawn["new"]:
        _drawn["new"] = False
        FILE.write()


EVENTS = (
    "READY",
    "RELATIONSHIP_ADD",
    "RELATIONSHIP_UPDATE",
    "RELATIONSHIP_REMOVE",
    "CHANNEL_CREATE",
    "MESSAGE_CREATE",
    "MESSAGE_UPDATE",
)


def on_dispatch(event, data):
    if not isinstance(data, dict):
        return False
    if event == "READY":
        for r in data.get("relationships") or ():
            note_relationship(r)
        for c in data.get("private_channels") or ():
            note_channel(c)
        return False
    if event in ("RELATIONSHIP_ADD", "RELATIONSHIP_UPDATE"):
        note_relationship(data)
        return False
    if event == "RELATIONSHIP_REMOVE":
        friend_nicks.pop(data.get("id"), None)
        return False
    if event == "CHANNEL_CREATE":
        note_channel(data)
        return False
    if event in ("MESSAGE_CREATE", "MESSAGE_UPDATE"):
        if not data.get("guild_id") and data.get("channel_id"):
            dm_channels.add(data["channel_id"])  # no guild_id on a gateway message: a DM
        changed = fix_message(data)
        write()
        return changed
    return False


def on_resend(event, data):
    changed = fix_message(data)
    write()
    return changed


LEFT_OUT = "What ShowMeYourName adds was left out of this nickname. If you want it in there, save it once more."
LEFT = (
    "This still has what ShowMeYourName adds to a name in it, so it wasn't saved. "
    "If you want it in there, save it once more."
)


def without_ours(uid, nick):
    """None if nothing in it was typed."""
    names = written.get(uid, {})
    if nick in names:
        return None
    for before, after in names.values():
        if (before or after) and nick.startswith(before) and nick.endswith(after) and len(nick) > len(before + after):
            return nick[len(before) : len(nick) - len(after)]
    return nick


def has_ours(uid, nick):
    """Something was typed next to it, or part of it is gone."""
    return any(
        name in nick or (before and before in nick) or (len(after) > 1 and after in nick)
        for name, (before, after) in written.get(uid, {}).items()
    )


def on_save(req):
    """The box may have been filled with our name. Another account of yours may have one too, from before it
    signed in."""
    path = req.wyzcord_path
    member, friend = MEMBER_PATH.match(path), FRIEND_PATH.match(path)
    if req.method != "PATCH" or not (member or friend or MY_DETAILS.match(path)):
        return
    keys = ("nickname",) if friend else ("nick",) if member else ("nick", "global_name")
    for uid in [(member or friend)[1]] if member or friend else list(account.yours):
        for key in keys:
            take_out(req, uid, key)


def take_out(req, uid, key):
    body = json_body(req)
    if uid not in written or not isinstance(body, dict) or not isinstance(body.get(key), str):
        return
    ask_if_left(req, key, lambda name: has_ours(uid, name), LEFT)
    nick = without_ours(uid, body[key])
    if nick == body[key]:
        return
    if nick is None:
        del body[key]
    else:
        body[key] = nick
    set_json_body(req, body)
    if not hooks["plugin_enabled"](NAME):  # Phoenix may have forgotten our names long ago, so only this once
        written.pop(uid, None)
        keep(uid)
        notify(LEFT_OUT)


def on_response(req, data):
    path = req.wyzcord_path
    if path == "/users/@me/relationships" and isinstance(data, list):
        for r in data:
            note_relationship(r)
        return False
    if path in ("/users/@me/channels", "/users/@me/private-channels") and isinstance(data, list):
        for c in data:
            note_channel(c)
        return False
    if not MESSAGE_PATHS.search(path):
        return False
    changed = False
    for m in top_messages(data):
        changed |= fix_message(m)
    write()
    return changed
