# SPDX-License-Identifier: GPL-3.0-or-later
"""Phoenix fills its edit boxes and forms from what it was shown, and saves them whole. So each plugin gets your own
message, profile, member entries, server and channels, and whatever it changed in them is saved back: nothing of that
may reach Discord, with the plugin on and just after it was switched off. Also with all plugins together, with a letter
added to a name, and when you edit your message again and again while wyzcord knows two accounts, or none."""

import copy
import itertools
import json
import os
import signal
import socket
import sys
import warnings

from helpers import FakeApi, message

from parity_common import *  # noqa: F403
from parity_common import ME, P, answer, dispatch, wyzcord, send, sent

import account
import discord_api
import host
import wyzcord_api
import wyzcord_guilds
import wyzcord_native

# (plugin, kind, field): why it may stay changed
ALLOWED = {
    ("NoAvatarDecorations", "nickname", "avatar_decoration_data"): "someone else's frame: no form saves that",
}
NAMES = {"nick", "nickname", "global_name"}
EVERY = "all plugins"
NEVER_SAVED = {"user", "author", "member", "mentions"}  # other people in it, and looked at by themselves where yours


def no_network(*_args, **_kwargs):
    raise OSError("no network in this test")


socket.create_connection = socket.getaddrinfo = no_network
nothing = FakeApi(miss=(0, None))
discord_api._send = lambda *_a, **_k: (0, None)
for module in [wyzcord_api, *P.values()]:
    if hasattr(module, "api"):
        module.api = nothing

SERVER, TEXT, FORUM, MINE, OTHER = (f"9000000000000000{n}0" for n in range(1, 6))
DECORATION = {"asset": "a_0123456789abcdef0123456789abcdef", "sku_id": "1144307957425778779"}
USER = {
    "id": ME,
    "username": "me",
    "global_name": "Me",
    "avatar": "0123456789abcdef0123456789abcdef",
    "discriminator": "0",
    "flags": 0,
    "public_flags": 64,
    "banner": "a_1123456789abcdef0123456789abcdef",
    "accent_color": 1234,
    "bio": "hello",
    "pronouns": "any",
    "avatar_decoration_data": DECORATION,
    "display_name_styles": {"font_id": 3, "effect_id": 2, "colors": [255]},
    "primary_guild": {"identity_guild_id": SERVER, "identity_enabled": True, "tag": "TAG", "badge": "b"},
    "collectibles": {"nameplate": {"sku_id": "5", "asset": "nameplates/x/", "label": "x", "palette": "teal"}},
}
THEM = dict(USER, id="700000000000000007", username="ann", global_name="Ann")


def member(user):
    return {
        "user": copy.deepcopy(user),
        "nick": "Nick",
        "roles": ["900000000000000091"],
        "avatar": None,
        "banner": None,
        "bio": "here",
        "pronouns": "",
        "avatar_decoration_data": DECORATION,
        "joined_at": "2026-01-01T00:00:00+00:00",
        "communication_disabled_until": None,
        "flags": 0,
        "mute": False,
        "deaf": False,
    }


CODE = "```py\n    x = 1\n```"
STICKER = "https://media.discordapp.net/stickers/900000000000005000.png?size=160"
EMOJI = "https://cdn.discordapp.com/emojis/900000000000004000.png?size=48&name=wave"
WORDS = f"hi <@{THEM['id']}> ||secret|| `23:59` https://youtu.be/dQw4w9WgXcQ?si=1 [wave]({EMOJI})\n{STICKER}\n{CODE}"


def my_message(content=WORDS):
    out = message(MINE, FORUM, content, copy.deepcopy(USER), guild_id=SERVER, type=0, flags=0, tts=False, pinned=False)
    m = member(USER)
    del m["user"]
    preview = {"type": "image", "url": EMOJI, "thumbnail": {"url": EMOJI, "width": 48, "height": 48}}
    file = {"id": "81", "filename": "cat_dance.gif", "content_type": "image/gif", "size": 5, "flags": 0}
    file |= {"url": "https://cdn.discordapp.com/attachments/1/2/cat_dance.gif", "width": 9, "height": 9}
    return out | {
        "channel_id": TEXT,
        "member": m,
        "attachments": [file, dict(file, id="82", filename="SPOILER_a.png", content_type="image/png", description="d")],
        "embeds": [preview, {"type": "video", "url": "https://youtu.be/dQw4w9WgXcQ", "title": "SHOCKING!!"}],
        "components": [{"type": 1, "components": [{"type": 2, "style": 5, "label": "x", "url": "https://x.example"}]}],
        "sticker_items": [],
        "mentions": [copy.deepcopy(THEM)],
        "mention_roles": [],
        "mention_everyone": False,
        "timestamp": "2026-01-01T00:00:00+00:00",
        "edited_timestamp": None,
        "nonce": "5",
    }


def channel(cid, kind, **fields):
    out = {"id": cid, "type": kind, "guild_id": SERVER, "name": "c", "topic": "t", "position": 1, "nsfw": True}
    out |= {"permission_overwrites": [], "rate_limit_per_user": 5, "parent_id": None, "flags": 0, "version": 1}
    return out | fields


def channels():
    forum = {"default_forum_layout": 2, "default_sort_order": 1, "available_tags": [], "default_reaction_emoji": None}
    return [channel(TEXT, 0), channel(FORUM, 15, **forum)]


def server():
    role = {"id": "900000000000000091", "name": "r", "color": 255, "permissions": "8", "position": 1, "flags": 0}
    role |= {"colors": {"primary_color": 255, "secondary_color": 7, "tertiary_color": None}, "hoist": True}
    props = {"id": SERVER, "name": "s", "owner_id": ME, "features": ["COMMUNITY"], "description": "d", "icon": None}
    props |= {"system_channel_flags": 0, "default_message_notifications": 0, "premium_progress_bar_enabled": True}
    props |= {"verification_level": 1, "afk_timeout": 300, "banner": "b", "incidents_data": None, "nsfw_level": 0}
    return {"id": SERVER, "properties": props, "roles": [role], "emojis": [], "stickers": [], "member_count": 5} | {
        "channels": channels(),
        "threads": [],
        "members": [member(USER)],
        "presences": [],
        "voice_states": [],
        "version": 1,
        "joined_at": "2026-01-01T00:00:00+00:00",
    }


def profile():
    more = {"bio": "hello", "pronouns": "any", "accent_color": 1234, "theme_colors": [1, 2], "banner": USER["banner"]}
    here = {"guild_id": SERVER, "bio": "here", "pronouns": "", "theme_colors": [3, 4], "banner": None}
    m = member(USER)
    return {
        "user": copy.deepcopy(USER),
        "user_profile": more | {"profile_effect": {"id": "6"}},
        "guild_member": m,
        "guild_member_profile": here,
        "connected_accounts": [{"type": "github", "id": "1", "name": "me", "verified": True}],
        "badges": [{"id": "x", "description": "y", "icon": "z"}],
        "mutual_guilds": [{"id": SERVER, "nick": "Nick"}],
        "premium_type": 2,
    }


FRIEND = {"id": THEM["id"], "type": 1, "nickname": "Pal", "user": copy.deepcopy(THEM)}


def ready():
    return {
        "user": copy.deepcopy(USER),
        "guilds": [server()],
        "private_channels": [{"id": "900000000000000095", "type": 1, "recipients": [copy.deepcopy(THEM)], "flags": 0}],
        "relationships": [copy.deepcopy(FRIEND)],
        "users": [copy.deepcopy(THEM)],
        "session_id": "s",
        "sessions": [],
        "user_guild_settings": {"entries": [], "partial": False, "version": 1},
    }


# where each is saved
SAVE = {
    "message": ("PATCH", f"/api/v9/channels/{TEXT}/messages/{MINE}"),
    "account": ("PATCH", "/api/v9/users/@me"),
    "profile": ("PATCH", "/api/v9/users/@me/profile"),
    "server profile": ("PATCH", f"/api/v9/guilds/{SERVER}/profile/@me"),
    "own nickname": ("PATCH", f"/api/v9/guilds/{SERVER}/members/@me"),
    "nickname": ("PATCH", f"/api/v9/guilds/{SERVER}/members/{THEM['id']}"),
    "friend": ("PATCH", f"/api/v9/users/@me/relationships/{THEM['id']}"),
    "server": ("PATCH", f"/api/v9/guilds/{SERVER}"),
    "role": ("PATCH", f"/api/v9/guilds/{SERVER}/roles/900000000000000091"),
    "channel": ("PATCH", f"/api/v9/channels/{TEXT}"),
    "forum": ("PATCH", f"/api/v9/channels/{FORUM}"),
    "new channel": ("POST", f"/api/v9/guilds/{SERVER}/channels"),
}


def forms(real, shown):
    """(where it's saved, as Discord sent it, as Phoenix got it) for everything of yours in both."""
    pairs = []

    def look(kinds, a, b):
        if isinstance(a, dict) and isinstance(b, dict):
            pairs.extend((kind, a, b) for kind in kinds)

    def people(a, b):
        look(["account"], a.get("user"), b.get("user"))
        look(["own nickname", "server profile"], a, b)

    def walk(a, b):
        if isinstance(a, list) and isinstance(b, list):
            for x, y in same_things(a, b):
                walk(x, y)
        if not isinstance(a, dict) or not isinstance(b, dict):
            return
        uid = str((a.get("user") or {}).get("id")) if isinstance(a.get("user"), dict) else None
        if a.get("id") == MINE:
            look(["message"], a, b)
            look(["account"], a["author"], b.get("author"))
            look(["own nickname", "server profile"], a["member"], b.get("member"))
            return
        if a.get("id") == ME and "username" in a:
            look(["account"], a, b)
        elif "nickname" in a:
            look(["friend"], a, b)
        elif a.get("id") in (TEXT, FORUM) and "type" in a:
            look(["channel" if a["id"] == TEXT else "forum", "new channel"], a, b)
        elif "properties" in a:
            look(["server"], a["properties"], b.get("properties"))
            for x, y in same_things(a["roles"], b.get("roles") or []):
                look(["role"], x, y)
        elif "user_profile" in a:
            look(["account", "profile"], a["user_profile"], b.get("user_profile"))
            look(["server profile"], a["guild_member_profile"], b.get("guild_member_profile"))
        elif "nick" in a and uid == ME:
            people(a, b)
        elif "nick" in a and uid:
            look(["nickname"], a, b)
        for key in a:
            walk(a[key], b.get(key))

    walk(real, shown)
    return pairs


def same_things(a, b):
    """Two lists, matched by id, as a plugin may take some out or change the order."""

    def key(x, i):
        if not isinstance(x, dict):
            return i
        return x.get("id") or (x.get("user") or {}).get("id") or i

    there = {key(y, i): y for i, y in enumerate(b)}
    return [(x, there[key(x, i)]) for i, x in enumerate(a) if key(x, i) in there]


def everything():
    """[(as Discord sent it, as Phoenix got it)]"""
    out = []
    del sent[:]

    def event(name, data):
        out.append((copy.deepcopy(data), dispatch(name, data)))

    def get(path, data):
        out.append((data, answer("/api/v9" + path, copy.deepcopy(data))))

    event("READY", ready())
    event("GUILD_CREATE", server())
    event("GUILD_UPDATE", server()["properties"] | {"guild_id": SERVER})
    for c in channels():
        event("CHANNEL_UPDATE", c)
    event("USER_UPDATE", copy.deepcopy(USER))
    for user in (USER, THEM):
        event("GUILD_MEMBER_UPDATE", {"guild_id": SERVER, **member(user)})
    event("GUILD_MEMBERS_CHUNK", {"guild_id": SERVER, "members": [member(USER), member(THEM)]})
    event("RELATIONSHIP_UPDATE", copy.deepcopy(FRIEND))
    # someone else's message too: Phoenix copies the names in it to where it keeps members
    theirs = dict(my_message(), id=OTHER, author=copy.deepcopy(THEM))
    their_member = copy.deepcopy(theirs["member"])
    shown = dispatch("MESSAGE_CREATE", theirs)
    if shown is not wyzcord_api.DROP:
        out.append(
            ({"user": THEM, **their_member}, {**(shown.get("member") or {}), "user": shown["author"]}),
        )
    event("MESSAGE_CREATE", my_message())
    event("MESSAGE_UPDATE", my_message("before an edit") | {"edited_timestamp": "2026-01-01T00:01:00+00:00"})
    event("MESSAGE_UPDATE", my_message() | {"edited_timestamp": "2026-01-01T00:02:00+00:00"})
    get(f"/channels/{TEXT}/messages?limit=50", [my_message()])
    get(f"/channels/{TEXT}/messages/{MINE}", my_message())
    get(f"/users/{ME}/profile?guild_id={SERVER}", profile())
    get("/users/@me", copy.deepcopy(USER))
    get(f"/guilds/{SERVER}/channels", channels())
    get(f"/channels/{FORUM}", channels()[1])
    get(f"/guilds/{SERVER}/members/{ME}", member(USER))
    get("/users/@me/relationships", [copy.deepcopy(FRIEND)])
    # what plugins send by themselves
    real = [my_message(), copy.deepcopy(USER), *channels(), member(USER), member(THEM), copy.deepcopy(FRIEND)]
    for _event, data in list(sent):
        out += [(r, data) for r in real if isinstance(data, dict) and same_things([r], [data])]
    return [(a, b) for a, b in out if b is not wyzcord_api.DROP]


def changed(name):
    """{(kind, field): [(real, shown)]}"""
    out = {}
    for real, shown in everything():
        for kind, a, b in forms(real, shown):
            for field in {*a, *b}:
                if field in b and a.get(field) != b[field] and field not in NEVER_SAVED:
                    values = out.setdefault((kind, field), [])
                    if (a.get(field), b[field]) not in values:
                        values.append((a.get(field), b[field]))
    return out


def saved(kind, field, value):
    """What Discord gets, NOTHING if it was taken out or refused."""
    method, path = SAVE[kind]
    flow, body = send(method, path, {field: copy.deepcopy(value), "name" if field != "name" else "topic": "typed"})
    return NOTHING if flow.response is not None else body.get(field, NOTHING)


NOTHING = object()


def goes_out(kind, field, real, shown):
    """The value, or NOTHING if none of ours does. Some plugins change what you send on purpose, also the real one."""
    if field in NAMES and shown:
        wyzcord_api._asked.clear()
        typed = shown + "x"
        out = saved(kind, field, typed)
        if out is NOTHING:
            assert saved(kind, field, typed) == typed, "the second time it is saved"
        elif out != (real or "") + "x":
            return out
    out = saved(kind, field, shown)
    return NOTHING if out is NOTHING or out in (real, saved(kind, field, real)) else out


def choices(plugin):
    """Its settings: as they come, every switch turned over, and each choice of each list."""
    defs = getattr(getattr(plugin, "SETTINGS", None), "defs", {})
    yield {}
    switches = {k: not d.get("default") for k, d in defs.items() if d["type"] == "bool"}
    if switches:
        yield switches
    for k, d in defs.items():
        if d["type"] == "select":
            options = d["options"]() if callable(d["options"]) else d["options"]
            yield from ({k: option[0]} for option in options if option[0] != d.get("default"))


# what a plugin needs before it changes anything
NEEDS = {
    "EditUsers": {"users": {uid: {"username": "Renamed"} for uid in (ME, THEM["id"])}},
    "HideMedia": {"hidden": [MINE]},
}
P["Decor"].known.update({uid: ["asset", 2**40] for uid in (ME, THEM["id"])})
P["USRBG"].data.update(list={"users": {ME: "e"}, "endpoint": "https://x.example", "bucket": "b"}, at=2**40)

real_active = wyzcord_native.plugin_active


def leaks(name):
    found = {}
    on_now = list(P) if name == EVERY else [name]
    for settings, native in itertools.product(choices(P.get(name)), (False, True)):
        own = NEEDS if name == EVERY else {name: {**NEEDS.get(name, {}), **settings}}
        config = {"plugins": dict.fromkeys(on_now, True), "config": own}
        wyzcord.CONFIG.write_text(json.dumps(config))
        wyzcord_guilds.reset()
        wyzcord_native.plugin_active = lambda _n, native=native: native
        try:
            fields = changed(name)
            for on in (True, False):
                wyzcord.CONFIG.write_text(json.dumps(config | {"plugins": dict.fromkeys(on_now, on)}))
                for (kind, field), values in fields.items():
                    for real, shown in values:
                        out = goes_out(kind, field, real, shown)
                        if out is not NOTHING:
                            when = f"{'on' if on else 'off'}, {settings}, native {native}"
                            found.setdefault((name, kind, field), (when, real, out))
        finally:
            wyzcord_native.plugin_active = real_active
    return found


SECOND = "43"  # another account of yours
LOGINS = {  # who signed in, last one last
    "one account": [ME],
    "two accounts": [ME, SECOND],
    "two accounts, the first one again": [ME, SECOND, ME],
    "two accounts, and wyzcord started again": [ME, SECOND, None],
    "nobody known": [],
}
LIMIT = 15  # seconds for one of them


def sign_in(accounts):
    account.yours.clear()
    account.me["id"] = "0"
    for uid in accounts:
        if uid is None:
            account.yours.clear()
        else:
            hello = ready() | {"user": dict(copy.deepcopy(USER), id=uid)}
            account.on_ready(hello)
            dispatch("READY", hello)


def edit_again(accounts, on_now, number):
    """Your message as Phoenix has it, edited there three times and once in a browser. What went wrong, or None."""
    wyzcord.CONFIG.write_text(json.dumps({"plugins": dict.fromkeys(on_now, True), "config": NEEDS}))
    wyzcord_guilds.reset()
    sign_in(accounts)
    mid = str(int(OTHER) + number)
    real, box = "v1", None
    for step in ("sent", "edit", "edit", "browser", "edit"):
        if step == "edit":
            _flow, body = send("PATCH", f"/api/v9/channels/{TEXT}/messages/{mid}", {"content": box + "+"})
            if body != {"content": real + "+"}:
                return f"after {real!r} an edit posts {body}"
            real += "+"
        elif step == "browser":
            real = "browser"
        message_now = my_message(real) | {"id": mid, "attachments": [], "embeds": []}
        if step == "edit":  # Discord doesn't always say whose it is
            message_now = {k: message_now[k] for k in ("id", "channel_id", "guild_id", "content")}
        del sent[:]
        box = dispatch("MESSAGE_CREATE" if step == "sent" else "MESSAGE_UPDATE", message_now)["content"]
        for box_now in [box, *(d["content"] for _e, d in sent if d.get("id") == mid and "content" in d)]:
            if box_now != real:
                return f"{real!r} is shown as {box_now!r}"
    return None


def edits(accounts):
    out = []
    for number, name in enumerate([EVERY, *P]):
        wrong = edit_again(accounts, list(P) if name == EVERY else [name], number)
        if wrong:
            out.append(f"{name}: {wrong}")
    return out


def apart(work, *args):
    """In a process of its own with a time limit: a copy of one with threads can get stuck, so it gets two tries."""
    if not hasattr(os, "fork"):  # Windows
        return work(*args)
    for _ in range(2):
        r, w = os.pipe()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)  # about the threads
            child = os.fork()
        if not child:
            signal.alarm(LIMIT)
            os.close(r)
            try:
                out = work(*args)
            except BaseException as error:
                out = [f"crashed: {error!r}"]
            with os.fdopen(w, "w") as f:
                json.dump(out, f)
            os._exit(0)
        os.close(w)
        with os.fdopen(r) as f:
            answer_text = f.read()
        os.waitpid(child, 0)
        if answer_text:
            return json.loads(answer_text)
    return [f"no answer in {LIMIT} seconds"]


assert host.api_hooks["plugin_enabled"] and account.me["id"] == ME
names = sys.argv[1:] or [*P, EVERY]
wrong_edits = {} if sys.argv[1:] else {who: apart(edits, accounts) for who, accounts in LOGINS.items()}
for who, lines in wrong_edits.items():
    for line in lines:
        print(f"your own message, {who}: {line}")
all_found = {}
for name in names:
    all_found |= leaks(name)
allowed = {*ALLOWED, *((EVERY, *k[1:]) for k in ALLOWED)}
bad = {k: v for k, v in all_found.items() if k not in allowed}
for (name, kind, field), (when, real, shown) in bad.items():
    print(f"{name}: {field} of your {kind} ({when}): {str(real)[:90]!r} would be saved as {str(shown)[:120]!r}")
# NoAvatarDecorations changes nothing there on Windows, so its line isn't used
unused = set() if sys.argv[1:] or os.name == "nt" else set(ALLOWED) - set(all_found)
for name, kind, field in sorted(unused):
    print(f"no longer needed in ALLOWED: {name}, {kind}, {field}")
print(
    f"saved back: {len(names)} plugins, {len(bad) + sum(map(len, wrong_edits.values()))} faults, {len(ALLOWED)} allowed"
)
sys.stdout.flush()
os._exit(1 if bad or unused or any(wrong_edits.values()) else 0)  # plugins leave threads behind
