# SPDX-License-Identifier: GPL-3.0-or-later
# Based on Equicord's VoiceRejoin plugin (omaw, keircn).
"""Rejoins your previous DM or Server voice channel automatically when restarting Discord."""

import json
import threading
import time

import injector
import logins
import paths
import wyzcord_guilds
from files import write_atomic
from logs import log
from wyzcord_api import connection_data, define_settings, my_id

NAME = "VoiceRejoin"
DESCRIPTION = "Rejoins DM/Server call automatically when restarting Discord."
CATEGORY = "Voice"
NATIVE = False
RESTART_NEEDED = False

STORAGE_FILE = "voice-rejoin.json"

_lock = threading.Lock()
_timers = {}  # account_id -> threading.Timer
_dm_channels = set()
_channel_occupants = {}  # channel_id -> set[user_id]
_active_sessions = {}  # account_id -> dict (current live voice state)


class Here:
    session = None
    self_id = None
    flow = None
    last_touch = 0.0


SETTINGS = define_settings(
    NAME,
    {
        "rejoinDelay": {
            "type": "select",
            "label": "Rejoin Delay (seconds)",
            "description": "Delay before rejoining the previous voice channel after Discord starts",
            "options": [(str(i), f"{i}s") for i in range(1, 11)],
            "default": "2",
        },
        "rejoinTimeout": {
            "type": "select",
            "label": "Rejoin Timeout (seconds)",
            "description": "Don't attempt to rejoin after this many seconds have passed since disconnecting",
            "options": [(str(i), f"{i}s") for i in (5, 10, 15, 20, 30, 45, 60, 90, 120)],
            "default": "30",
        },
        "preventReconnectIfCallEnded": {
            "type": "select",
            "label": "Prevent reconnect if call ended",
            "description": "Do not reconnect if the call has ended or the voice channel is empty",
            "options": [
                ("none", "None"),
                ("dms", "DMs only"),
                ("servers", "Servers only"),
                ("both", "DMs and Servers"),
            ],
            "default": "both",
        },
        "applyOnlyToDms": {
            "type": "bool",
            "label": "Only apply to DMs",
            "description": "Only automatically rejoin DM and group DM calls",
            "default": False,
        },
    },
)


def _storage_path():
    return paths.config_dir() / STORAGE_FILE


def _load_all():
    try:
        raw = json.loads(_storage_path().read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_all(data):
    try:
        write_atomic(_storage_path(), json.dumps(data, indent=2, ensure_ascii=False))
    except OSError:
        pass


def _get_saved(account_id):
    with _lock:
        return _load_all().get(str(account_id))


def _set_saved(account_id, session):
    with _lock:
        data = _load_all()
        data[str(account_id)] = session
        _save_all(data)


def _delete_saved(account_id):
    with _lock:
        data = _load_all()
        if str(account_id) in data:
            del data[str(account_id)]
            _save_all(data)


def _is_dm_channel(channel_id, guild_id=None):
    if not guild_id:
        return True
    s = str(channel_id)
    if s in _dm_channels:
        return True
    ch = wyzcord_guilds.channel(s) if hasattr(wyzcord_guilds, "channel") else None
    return isinstance(ch, dict) and ch.get("type") in (1, 3)


def _record_guild_voice_states(g):
    if not isinstance(g, dict):
        return
    for vs in g.get("voice_states") or ():
        if isinstance(vs, dict) and vs.get("channel_id") and vs.get("user_id"):
            cid, uid = str(vs["channel_id"]), str(vs["user_id"])
            _channel_occupants.setdefault(cid, set()).add(uid)


def _is_self_in_voice(me_id):
    if not me_id:
        return False
    me = str(me_id)
    return any(me in occ for occ in _channel_occupants.values())


def _should_skip_empty(session, me_id):
    mode = SETTINGS.store.preventReconnectIfCallEnded
    if mode == "none":
        return False
    is_dm = bool(session.get("isDm"))
    if mode == "dms" and not is_dm:
        return False
    if mode == "servers" and is_dm:
        return False
    cid = str(session.get("channelId") or "")
    me = str(me_id or "")
    others = {uid for uid in _channel_occupants.get(cid, ()) if uid != me}
    return len(others) == 0


def _cancel_timer(account_id):
    t = _timers.pop(str(account_id), None)
    if t is not None:
        t.cancel()


def _send_rejoin(account_id, target_flow, payload_d):
    def _inject():
        flow = target_flow
        if flow not in injector.GATEWAYS:
            # Find an open gateway flow for this account if the original reference changed
            for conn in logins.open_connections():
                if str(conn.get("account") or "") == str(account_id) and conn.get("flow") in injector.GATEWAYS:
                    flow = conn["flow"]
                    break
            else:
                return
        try:
            injector.inject(flow, False, injector.compact({"op": 4, "d": payload_d}), True)
            log.info("VoiceRejoin: rejoining channel %s for account %s", payload_d.get("channel_id"), account_id)
        except Exception:
            log.exception("VoiceRejoin: failed to send voice state update")

    injector.on_loop(_inject)


def _attempt_rejoin(account_id, flow, saved):
    _timers.pop(str(account_id), None)
    latest = _get_saved(account_id) or saved
    if not latest or not latest.get("channelId"):
        return
    timeout = float(SETTINGS.store.rejoinTimeout or 30)
    age_sec = (time.time() * 1000.0 - float(latest.get("savedAt") or 0)) / 1000.0
    if age_sec > timeout:
        _delete_saved(account_id)
        return
    if SETTINGS.store.applyOnlyToDms and not latest.get("isDm"):
        _delete_saved(account_id)
        return
    if _is_self_in_voice(account_id) or _should_skip_empty(latest, account_id):
        _delete_saved(account_id)
        return
    _delete_saved(account_id)
    _send_rejoin(
        account_id,
        flow,
        {
            "guild_id": latest.get("guildId"),
            "channel_id": str(latest["channelId"]),
            "self_mute": bool(latest.get("selfMute")),
            "self_deaf": bool(latest.get("selfDeaf")),
            "self_video": False,
        },
    )


EVENTS = ("READY", "GUILD_CREATE", "CALL_CREATE", "VOICE_STATE_UPDATE")


def on_send(op, _d):
    """Refresh savedAt periodically while connected so long calls still rejoin after restart."""
    if op not in (1, 3, 40):
        return False
    here = connection_data(Here)
    me = here.self_id or (str(my_id()) if my_id() else None)
    if not me or me not in _active_sessions:
        return False
    now = time.monotonic()
    if now - here.last_touch >= 10.0:
        here.last_touch = now
        sess = dict(_active_sessions[me], savedAt=int(time.time() * 1000))
        _active_sessions[me] = sess
        _set_saved(me, sess)
    return False


def on_dispatch(event, data):
    if not isinstance(data, dict):
        return False
    here = connection_data(Here)
    conn = getattr(logins._now, "connection", None)
    if isinstance(conn, dict) and conn.get("flow") is not None:
        here.flow = conn["flow"]

    if event == "READY":
        here.session = data.get("session_id")
        u = data.get("user") or {}
        if isinstance(u, dict) and u.get("id"):
            here.self_id = str(u["id"])
        me = here.self_id or (str(my_id()) if my_id() else None)
        for ch in data.get("private_channels") or ():
            if isinstance(ch, dict) and ch.get("id"):
                _dm_channels.add(str(ch["id"]))
        for g in data.get("guilds") or ():
            _record_guild_voice_states(g)
        if not me:
            return False
        _cancel_timer(me)
        saved = _get_saved(me)
        if not saved or not saved.get("channelId"):
            return False
        timeout = float(SETTINGS.store.rejoinTimeout or 30)
        age_sec = (time.time() * 1000.0 - float(saved.get("savedAt") or 0)) / 1000.0
        if age_sec > timeout:
            _delete_saved(me)
            return False
        if SETTINGS.store.applyOnlyToDms and not saved.get("isDm"):
            _delete_saved(me)
            return False
        delay = max(0.0, float(SETTINGS.store.rejoinDelay or 2))
        t = threading.Timer(delay, _attempt_rejoin, args=(me, here.flow, saved))
        t.daemon = True
        _timers[me] = t
        t.start()
        return False

    if event == "GUILD_CREATE":
        _record_guild_voice_states(data)
        return False

    if event == "CALL_CREATE":
        cid = data.get("channel_id")
        if cid:
            _dm_channels.add(str(cid))
            _record_guild_voice_states({"voice_states": data.get("voice_states") or []})
        return False

    if event == "VOICE_STATE_UPDATE":
        uid = data.get("user_id")
        if not uid:
            return False
        uid = str(uid)
        for occ in _channel_occupants.values():
            occ.discard(uid)
        cid = data.get("channel_id")
        if cid:
            _channel_occupants.setdefault(str(cid), set()).add(uid)

        me = here.self_id or (str(my_id()) if my_id() else None)
        is_my_session = (not here.session) or (data.get("session_id") == here.session)
        if me and uid == me and is_my_session:
            if cid:
                gid = str(data["guild_id"]) if data.get("guild_id") else None
                is_dm = _is_dm_channel(cid, gid)
                if not SETTINGS.store.applyOnlyToDms or is_dm:
                    session = {
                        "guildId": gid,
                        "channelId": str(cid),
                        "isDm": is_dm,
                        "savedAt": int(time.time() * 1000),
                        "selfMute": bool(data.get("self_mute")),
                        "selfDeaf": bool(data.get("self_deaf")),
                    }
                    _active_sessions[me] = session
                    here.last_touch = time.monotonic()
                    _set_saved(me, session)
            else:
                _active_sessions.pop(me, None)
                _delete_saved(me)
        return False

    return False
