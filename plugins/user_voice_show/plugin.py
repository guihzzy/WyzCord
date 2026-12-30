# SPDX-License-Identifier: GPL-3.0-or-later
"""Marks who is in voice in the member list, and shows the channel in their full profile and menu. READY is partial:
in some servers nobody is seen in voice until someone joins or leaves, so the answer says "that wyzcord has seen"."""

import threading
import time

import chat_rows
import wyzcord_guilds
import profile_lines
from wyzcord_api import CDN, MESSAGE_LISTS, define_settings, known_user, top_messages, user_menu, users_in

NAME = "UserVoiceShow"
DESCRIPTION = "Shows who is in voice, and in which channel"
CATEGORY = "Voice"
NATIVE = True
PARTLY_NATIVE = True
HOW = None
RESTART_NEEDED = False

sections = profile_lines.Sections("voice")
watched = {}  # user id -> True: whose profile was opened

MARKS = chat_rows.ChatFile("voice-marks")
CHAT_MARKS = chat_rows.ChatFile("voice-chat-marks")
AUTHORS = chat_rows.ChatFile("voice-authors")
CARDS = chat_rows.ChatFile("voice-cards")
EVERY = 0.25  # seconds between two writes: a big server has many voice events


SETTINGS = define_settings(
    NAME,
    {
        "memberList": {
            "type": "bool",
            "label": "Member list",
            "description": "Marks people who are in voice",
            "default": True,
            "on_change": lambda _value: write_marks(),
        },
        "profile": {
            "type": "bool",
            "label": "Profiles",
            "description": "Shows the voice channel in profiles and popouts",
            "default": True,
            "on_change": lambda _value: [show(uid) for uid in list(watched)],
        },
        "messages": {
            "type": "bool",
            "label": "Messages",
            "description": "Marks people who are in voice in chat messages",
            "default": True,
            "on_change": lambda _value: write_marks(),
        },
    },
)

marks_lock = threading.Lock()
marks = {"was": None, "was_chat": None, "was_cards": None, "at": 0.0, "timer": None}


def _clean(text):
    return str(text or "").replace("\t", " ").replace("\n", " ").replace("\r", " ").replace("\x1f", " ").strip()


def _avatar_url(uid):
    s = str(uid)
    u = known_user(s) or {}
    av = u.get("avatar")
    if av:
        ext = "gif" if str(av).startswith("a_") else "webp"
        return f"{CDN}/avatars/{s}/{av}.{ext}?size=64"
    try:
        idx = (int(s) >> 22) % 6
    except ValueError:
        idx = 0
    return f"{CDN}/embed/avatars/{idx}.png"


def _dm_maps():
    by_user = {}
    by_cid = {}
    for ch in wyzcord_guilds.private_channels():
        if not isinstance(ch, dict) or ch.get("type") != 1:
            continue
        recs = ch.get("recipients") or []
        uid = str(recs[0].get("id")) if recs and isinstance(recs[0], dict) and recs[0].get("id") else None
        cid = str(ch.get("id") or "")
        if uid and cid:
            by_user.setdefault(uid, []).append(cid)
            by_cid[cid] = uid
    return by_user, by_cid


def write_marks(force=False):
    """Now, or once a write is allowed again."""
    with marks_lock:
        if not force:
            wait = marks["at"] + EVERY - time.monotonic()
            if wait > 0:
                if marks["timer"] is None:
                    marks["timer"] = threading.Timer(wait, _late)
                    marks["timer"].daemon = True
                    marks["timer"].start()
                return
        all_now = wyzcord_guilds.voice_marks()
        dm_by_user, _ = _dm_maps()
        now = dict(all_now) if SETTINGS.store.memberList else {}
        if now:
            for uid, cids in dm_by_user.items():
                if uid in now:
                    for cid in cids:
                        now[cid] = now[uid]
        now_chat = all_now if SETTINGS.store.messages else {}

        snap = wyzcord_guilds.voice_snapshot()
        by_ch = {}
        for uid, (_gid, cid) in snap.items():
            by_ch.setdefault(cid, []).append(uid)
        cards_now = {}
        for uid, (gid, cid) in snap.items():
            srv_icon = icon(gid) if gid else ""
            srv_name = _clean((wyzcord_guilds.guild_name(gid) or "") if gid else "Direct Messages")
            ch_name = _clean(wyzcord_guilds.channel_name(cid) or ("In a call" if gid is None else "Voice Channel"))
            members = [uid] + [u for u in by_ch.get(cid, ()) if u != uid]
            avatars = " ".join(_avatar_url(u) for u in members[:10])
            overflow = max(0, len(members) - 10)
            val = f"{srv_icon}\x1f{srv_name}\x1f{ch_name}\x1f{cid}\x1f{avatars}\x1f{overflow}"
            cards_now[uid] = val
            for dm_cid in dm_by_user.get(uid, ()):
                cards_now[dm_cid] = val

        same_marks = now == marks["was"] and now_chat == marks["was_chat"]
        same_cards = cards_now == marks["was_cards"]
        if same_marks and same_cards:
            return
        marks.update(was=now, was_chat=now_chat, was_cards=cards_now, at=time.monotonic())
        if not same_marks:
            MARKS.clear()
            for uid, kind in now.items():
                MARKS.set(uid, kind)
            MARKS.write()
            CHAT_MARKS.clear()
            for uid, kind in now_chat.items():
                CHAT_MARKS.set(uid, kind)
            CHAT_MARKS.write()
        if not same_cards:
            CARDS.clear()
            for key, val in cards_now.items():
                CARDS.set(key, val)
            CARDS.write()


def _late():
    with marks_lock:
        marks["timer"] = None
    write_marks()


VOICE_EVENTS = {
    "READY", "READY_SUPPLEMENTAL", "GUILD_CREATE", "GUILD_UPDATE", "GUILD_DELETE", "CHANNEL_UPDATE",
    "VOICE_STATE_UPDATE", "PASSIVE_UPDATE_V1", "PASSIVE_UPDATE_V2", "CALL_CREATE", "CALL_UPDATE", "CALL_DELETE",
}  # fmt: skip
users = {}  # user id -> {"username", "global_name"}


def remember_users(data):
    for u in users_in(data):
        users[str(u["id"])] = {"username": u.get("username") or "", "global_name": u.get("global_name")}


def icon(gid):
    picture = (wyzcord_guilds.guild(gid) or {}).get("icon")
    return f"{CDN}/icons/{gid}/{picture}.webp?size=100&quality=lossless" if picture else ""


def show(uid):
    place = wyzcord_guilds.voice_of(uid) if SETTINGS.store.profile else None
    rows = []
    if place:
        server, cid = place
        if server is None:
            rows = [profile_lines.item("In a call", command=f"channel {cid}", second="Direct Messages")]
        else:
            channel = wyzcord_guilds.channel_name(cid)
            rows = [
                profile_lines.item(
                    channel or "A voice channel",
                    picture=icon(server),
                    command=f"channel {cid}",
                    second=wyzcord_guilds.guild_name(server) or "",
                )
            ]
    sections.set(uid, None, profile_lines.ROWS, "In Voice", rows)


def note_authors(node):
    changed = False
    for msg in top_messages(node):
        author = msg["author"]
        uid = str(author.get("id") or "")
        changed |= AUTHORS.set(msg["id"], None if author.get("bot") or not uid else uid)
    if changed:
        AUTHORS.write()


def on_response(req, data):
    if req.method == "GET" and MESSAGE_LISTS.match(req.wyzcord_path):
        note_authors(data)
    opened = profile_lines.opened(req, data)
    if opened:
        watched[opened[0]] = True
        while len(watched) > profile_lines.KEEP:
            watched.pop(next(iter(watched)))
        show(opened[0])
    return False


def on_dispatch(event, data):
    if event in ("MESSAGE_CREATE", "MESSAGE_UPDATE"):
        note_authors(data)
    if event in ("READY", "READY_SUPPLEMENTAL", "GUILD_CREATE", "VOICE_STATE_UPDATE", "CALL_CREATE", "CALL_UPDATE", "CALL_DELETE") and isinstance(data, dict):
        remember_users(data)
        for uid in list(watched):
            if event != "VOICE_STATE_UPDATE" or uid == str(data.get("user_id")):
                show(uid)
    if event in VOICE_EVENTS:
        write_marks()
    return False


def _fetch_hover(target):
    _, dm_by_cid = _dm_maps()
    uid = dm_by_cid.get(target, target)
    place = wyzcord_guilds.voice_of(uid)
    if not place:
        return
    gid, cid = place
    if gid and not wyzcord_guilds.guild_name(gid):
        wyzcord_guilds.guild_name(gid, ask=True)
    if cid and not wyzcord_guilds.channel_name(cid):
        wyzcord_guilds.channel_name(cid, ask=True)
    write_marks(force=True)


def on_command(args):
    if args == "marks":
        write_marks()
    elif isinstance(args, str) and args.startswith("hover "):
        target = args[6:].strip()
        if target:
            t = threading.Thread(target=_fetch_hover, args=(target,), daemon=True)
            t.start()


def menu_voice(uid, gid):
    person = users.get(uid) or known_user(uid) or {}
    name = person.get("global_name") or person.get("username") or "That person"
    place = wyzcord_guilds.voice_of(uid)
    if place is None:
        return f"{name} isn't in a voice channel that wyzcord has seen."
    server, cid = place
    if server is None:
        return f"{name} is in a call in a DM or group."
    return "{} is in {} on {}.".format(
        name,
        wyzcord_guilds.channel_name(cid, ask=True) or "a voice channel",
        wyzcord_guilds.guild_name(server, ask=True) or "a server",
    )


write_marks()
user_menu(NAME, "find", "Find Voice Channel", menu_voice)
