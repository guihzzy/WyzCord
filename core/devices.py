# SPDX-License-Identifier: GPL-3.0-or-later
"""Your friends, and the devices people are online on. Discord says most of it once, in READY, so it is noted also
while no plugin needs it: one that is switched on later can catch up."""

import logins

online = {}  # user id -> {"desktop": "online", ...}, without those who are offline
friends = set()  # user ids
sessions = []  # your own, as Discord sent them


def reset():
    online.clear()
    friends.clear()
    sessions.clear()


def _dicts(items):
    return [i for i in items if isinstance(i, dict)] if isinstance(items, list) else []


def _note(presence, user=None):
    user = presence.get("user") or user
    uid = presence.get("user_id") or (user.get("id") if isinstance(user, dict) else None)
    status = presence.get("client_status")
    if not uid or not isinstance(status, dict):
        return
    if status:
        online[str(uid)] = dict(status)
    else:
        online.pop(str(uid), None)


def _merged(d):
    merged = d.get("merged_presences")
    if isinstance(merged, dict):
        for people in (merged.get("friends"), *(merged.get("guilds") or [])):
            for presence in _dicts(people):
                _note(presence)


def _friend(d):
    uid = str(d.get("user_id") or d.get("id"))
    (friends.add if d.get("type") == 1 else friends.discard)(uid)


def on_dispatch(event, d):
    if event == "SESSIONS_REPLACE":
        sessions[:] = _dicts(d)
    if not isinstance(d, dict):
        return
    if event == "PRESENCE_UPDATE":
        _note(d)
    elif event == "GUILD_MEMBER_LIST_UPDATE":
        for op in _dicts(d.get("ops")):
            for item in _dicts([op.get("item"), *(op.get("items") or [])]):
                member = item.get("member")
                if isinstance(member, dict) and isinstance(member.get("presence"), dict):
                    _note(member["presence"], member.get("user"))
    elif event == "READY":
        if len(logins.connected_accounts()) < 2:
            reset()
        sessions[:] = _dicts(d.get("sessions"))
        for r in _dicts(d.get("relationships")):
            _friend(r)
        _merged(d)
    elif event == "READY_SUPPLEMENTAL":
        _merged(d)
    elif event == "GUILD_MEMBERS_CHUNK":
        for presence in _dicts(d.get("presences")):
            _note(presence)
    elif event in ("RELATIONSHIP_ADD", "RELATIONSHIP_REMOVE"):
        _friend(d if event == "RELATIONSHIP_ADD" else dict(d, type=0))
