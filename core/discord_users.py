# SPDX-License-Identifier: GPL-3.0-or-later
"""Looking up people by id. Discord refuses GET /users/{id} to user accounts (403), so find_user() uses what the proxy
has seen, else the profile, as Phoenix does."""

import collections
import re
import threading
import time

import discord_api

KEEP = 5000  # people
KEEP_MEMBERS = 500
MEMBER_AGE = 600.0  # seconds a member's record from a profile counts as fresh
FIELDS = ("id", "username", "global_name", "discriminator", "avatar", "banner", "bot", "avatar_decoration_data")
LOOKS = ("display_name_styles", "primary_guild", "clan", "public_flags")  # only for without_style()
ANSWERS = re.compile(
    r"^/users/(\d+|@me)/profile$|^/channels/\d+/messages(/\d+|/pins)?$"
    r"|^/guilds/\d+/members(/\d+|/search)?$|^/users/@me/(relationships|channels)$"
)

PROFILE = re.compile(r"^/users/(\d+)/profile$")

_people = collections.OrderedDict()
_members = collections.OrderedDict()  # (user id, server id) -> (time, record)
_lock = threading.Lock()
_me = {}


def _keep(u):
    uid = str(u.get("id") or "")
    if not uid.isdigit() or not u.get("username"):
        return
    rec = {k: u[k] for k in FIELDS + LOOKS if k in u}
    rec["id"] = uid
    with _lock:
        old = _people.pop(uid, {})
        _people[uid] = {**old, **rec}
        while len(_people) > KEEP:
            _people.popitem(last=False)


def learn(node):
    """Every user anywhere inside node."""
    stack = [node]
    while stack:
        n = stack.pop()
        if isinstance(n, dict):
            if "username" in n and "id" in n:
                _keep(n)
            stack.extend(v for v in n.values() if isinstance(v, (dict, list)))
        elif isinstance(n, list):
            stack.extend(v for v in n if isinstance(v, (dict, list)))


def _keep_member(uid, data):
    member, there = data.get("guild_member"), data.get("guild_member_profile")
    gid = there.get("guild_id") if isinstance(there, dict) else None
    if gid and isinstance(member, dict):
        with _lock:
            _members.pop((uid, str(gid)), None)
            _members[uid, str(gid)] = (time.monotonic(), dict(member))
            while len(_members) > KEEP_MEMBERS:
                _members.popitem(last=False)


def _member_changed(event, d):
    user = d.get("user")
    key = (str(user.get("id")), str(d.get("guild_id"))) if isinstance(user, dict) else None
    with _lock:
        if key not in _members:
            return
        if event == "GUILD_MEMBER_REMOVE":
            del _members[key]
        else:
            at, member = _members[key]
            _members[key] = (at, {**member, **{k: v for k, v in d.items() if k not in ("guild_id", "user")}})


def on_dispatch(event, d):
    if event == "READY" and isinstance(d, dict) and isinstance(d.get("user"), dict):
        _me.clear()
        _me.update(d["user"])
    if event in ("GUILD_MEMBER_UPDATE", "GUILD_MEMBER_REMOVE") and isinstance(d, dict):
        _member_changed(event, d)
    learn(d)


def on_answer(path, data):
    """path is without /api/vN."""
    if ANSWERS.match(path or ""):
        learn(data)
    m = PROFILE.match(path or "")
    if m and isinstance(data, dict):
        _keep_member(m.group(1), data)


def known_user(uid):
    """Never asks Discord."""
    uid = str(uid)
    if _me.get("id") == uid:
        return {k: _me[k] for k in FIELDS if k in _me}
    with _lock:
        rec = _people.get(uid)
        return {k: rec[k] for k in FIELDS if k in rec} if rec else None


def without_style(uids):
    """Those of them whose name has no style of its own, for introduce()."""
    with _lock:
        found = [_people[uid] for uid in uids if uid in _people]
        return [dict(u) for u in found if "display_name_styles" in u and not u["display_name_styles"]]


def fetch_profile(uid, guild_id=None):
    """(status, answer)"""
    path = f"/users/{uid}/profile" + (f"?guild_id={guild_id}" if guild_id else "")
    status, data = discord_api.api("GET", path)
    if status == 200 and isinstance(data, dict):
        learn(data.get("user"))
    return status, data


def find_user(uid, guild_id=None):
    """(user or None, status, answer). 403 or 404: Discord won't show them to you."""
    rec = known_user(uid)
    if rec:
        return rec, 200, None
    status, data = fetch_profile(uid, guild_id)
    if status == 200 and isinstance(data, dict) and isinstance(data.get("user"), dict):
        return data["user"], status, data
    return None, status, data


def find_member(uid, guild_id):
    """(their record in that server or None, status), from their profile: the one Phoenix just opened, else asked for as
    it does. None with 200: they aren't in that server."""
    uid, guild_id = str(uid), str(guild_id)
    with _lock:
        at, member = _members.get((uid, guild_id), (0, None))
    if member is not None and time.monotonic() - at < MEMBER_AGE:
        return dict(member), 200
    status, data = fetch_profile(uid, guild_id)
    member = data.get("guild_member") if status == 200 and isinstance(data, dict) else None
    if not isinstance(member, dict):
        return None, status
    _keep_member(uid, {"guild_member": member, "guild_member_profile": {"guild_id": guild_id}})
    return dict(member), 200


def reset():
    with _lock:
        _people.clear()
        _members.clear()
    _me.clear()
